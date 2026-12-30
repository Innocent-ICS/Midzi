"""Steward reviewed place evidence, with scope-preserving private and shared reads."""
import time,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods,require_GET
from .access import membership_for,profiles_for
from .models import PlaceRecord,PlaceRevision,LifeClaim,Person
from .forms import PlainLabels
from .contributions import version_map,ReviewConflict
from .relationship_timing import empty_date,label
from .place_policy import normalize_place,KINDS,PRECISIONS,FIELDS
from .place_projection import places_for,latest_rows
from .navigation import return_context

SESSION="place_review"

class PlaceForm(PlainLabels,forms.Form):
    kind=forms.ChoiceField(label="Place purpose",choices=KINDS)
    original=forms.CharField(label="Original place or locality (private)",max_length=300)
    private_lat=forms.CharField(label="Private latitude",required=False,max_length=16)
    private_lon=forms.CharField(label="Private longitude",required=False,max_length=16)
    start_precision=forms.ChoiceField(label="Date precision",choices=LifeClaim.Precision.choices)
    start_day=forms.DateField(label="Exact date (private)",required=False,widget=forms.DateInput(attrs={"type":"date"}))
    start_low=forms.IntegerField(label="Year / earliest year",required=False,min_value=1,max_value=9999)
    start_high=forms.IntegerField(label="Latest year (range only)",required=False,min_value=1,max_value=9999)
    start_wording=forms.CharField(label="Original date wording (private)",required=False,max_length=300)
    end_state=forms.ChoiceField(label="Residence end status",choices=[("unknown","Unknown"),("ongoing","Ongoing"),("ended","Ended")],required=False)
    end_precision=forms.ChoiceField(label="End date precision",choices=LifeClaim.Precision.choices,required=False)
    end_day=forms.DateField(label="Exact end date (private)",required=False,widget=forms.DateInput(attrs={"type":"date"}))
    end_low=forms.IntegerField(label="End year / earliest year",required=False,min_value=1,max_value=9999)
    end_high=forms.IntegerField(label="Latest end year (range only)",required=False,min_value=1,max_value=9999)
    end_wording=forms.CharField(label="Original end wording (private)",required=False,max_length=300)
    source=forms.CharField(label="Source or reason (private)",max_length=500,widget=forms.Textarea(attrs={"rows":3}))
    precision=forms.ChoiceField(label="Share with family",choices=PRECISIONS)
    country=forms.CharField(label="Shared country",max_length=100,required=False)
    area=forms.CharField(label="Shared broad area",max_length=150,required=False)
    public_lat=forms.CharField(label="Broad area latitude (optional)",max_length=16,required=False)
    public_lon=forms.CharField(label="Broad area longitude (optional)",max_length=16,required=False)
    confirmed_area=forms.BooleanField(label="I confirm these coordinates represent a broad area, not an address or grave",required=False)
    def __init__(self,*args,profile,place=None,**kwargs):
        super().__init__(*args,**kwargs);self.profile=profile;self.place=place
        if place:self.fields["kind"].disabled=True;self.fields["kind"].initial=place.kind
    def clean(self):
        data=super().clean()
        if self.errors:return data
        try:
            def normalized(side):
                low=data.get(side+"_low");day=data.get(side+"_day")
                if day:
                    if low is not None and low!=day.year:raise ValueError("Date and year disagree.")
                    low=day.year
                return {"precision":data.get(side+"_precision") or "unknown","low":low,"high":data.get(side+"_high"),
                        "day":day.isoformat() if day else None,"wording":data.get(side+"_wording","")}
            raw={k:data.get(k) for k in FIELDS if k not in ("start","end","end_state")}
            raw.update(start=normalized("start"),end=normalized("end"),end_state=data.get("end_state") or "unknown")
            data["account"]=normalize_place(data["kind"],self.profile.status,raw)
        except ValueError as exc:raise forms.ValidationError(str(exc))
        return data


def person_for(member,person_id):
    row=get_object_or_404(profiles_for(member),person_id=person_id)
    return row


def place_for(member,person_id,place_id):
    return get_object_or_404(PlaceRecord,person_id=person_id,person__workspace=member.workspace,
        person__archived_at__isnull=True,pk=place_id)


def latest(place):
    return place.revisions.order_by("-version").first() if place else None


def revision_state(member,person_id,prior):
    return {"person":version_map(member.workspace,{"anchor":str(person_id)}),"version":prior.version if prior else 0}


def initial_for(place,prior):
    if not prior:return {"kind":"residence","start_precision":"unknown","end_precision":"unknown","end_state":"unknown","precision":"private"}
    result={k:getattr(prior,k) for k in FIELDS if k not in ("start","end")}
    for side in ("start","end"):
        result.update({side+"_"+k:v for k,v in getattr(prior,side).items()})
    result["kind"]=place.kind
    return result


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,person_id,place_id=None):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    profile=person_for(member,person_id)
    place=place_for(member,person_id,place_id) if place_id else None;prior=latest(place)
    if place and (not prior or prior.archived):raise Http404
    form=PlaceForm(request.POST if request.method=="POST" else None,profile=profile,place=place,initial=initial_for(place,prior))
    if request.method=="POST" and form.is_valid():
        op=str(uuid.uuid4())
        request.session[SESSION]={"id":op,"owner":request.user.pk,"workspace":str(workspace_id),"person":str(person_id),
            "place":str(place.pk) if place else None,"kind":form.cleaned_data["kind"],"state":revision_state(member,person_id,prior),
            "data":form.cleaned_data["account"],"expires":time.time()+900,"archived":False}
        return redirect("place-review",workspace_id,op)
    return render(request,"place_form.html",{"workspace":member.workspace,"member":member,"person":profile.person,"profile":profile,
        "place":place,"form":form},status=400 if request.method=="POST" else 200)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def archive(request,workspace_id,person_id,place_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    profile=person_for(member,person_id);place=place_for(member,person_id,place_id);prior=latest(place)
    if not prior or prior.archived:raise Http404
    form=ArchiveForm(request.POST if request.method=="POST" else None)
    if request.method=="POST" and form.is_valid():
        op=str(uuid.uuid4());data={k:getattr(prior,k) for k in FIELDS};data["source"]=form.cleaned_data["reason"]
        request.session[SESSION]={"id":op,"owner":request.user.pk,"workspace":str(workspace_id),"person":str(person_id),
            "place":str(place.pk),"kind":place.kind,"state":revision_state(member,person_id,prior),"data":data,
            "expires":time.time()+900,"archived":True}
        return redirect("place-review",workspace_id,op)
    return render(request,"place_archive.html",{"workspace":member.workspace,"person":profile.person,"place":place,"form":form},
        status=400 if request.method=="POST" else 200)

class ArchiveForm(PlainLabels,forms.Form):
    reason=forms.CharField(label="Reason (private)",max_length=500,widget=forms.Textarea(attrs={"rows":3}))


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        receipt=PlaceRevision.objects.filter(place__person__workspace=member.workspace,operation=operation,actor=request.user).first()
        if receipt:return redirect("place-detail",workspace_id,receipt.place.person_id,receipt.place_id)
    draft=request.session.get(SESSION)
    if not draft or draft.get("id")!=str(operation) or draft.get("owner")!=request.user.pk or draft.get("workspace")!=str(workspace_id) or draft.get("expires",0)<time.time():raise Http404
    profile=person_for(member,draft["person"])
    place=place_for(member,draft["person"],draft["place"]) if draft["place"] else None;prior=latest(place)
    try:
        if revision_state(member,draft["person"],prior)!=draft["state"] or (prior and prior.archived):raise ReviewConflict("This person or place changed. Prepare a fresh review.")
        data=draft["data"]
        # Archiving a previously accepted but inconsistent death/burial is permitted.
        if not draft["archived"]:data=normalize_place(draft["kind"],profile.status,data)
        if request.method=="POST":
            action=request.POST.get("action")
            if action=="cancel":
                request.session.pop(SESSION,None);return redirect(profile.person)
            if action!="confirm":raise Http404
            if place is None:place=PlaceRecord.objects.create(person=profile.person,kind=draft["kind"])
            PlaceRevision.objects.create(place=place,version=draft["state"]["version"]+1,operation=operation,actor=request.user,archived=draft["archived"],**data)
            request.session.pop(SESSION,None)
            return redirect("place-detail",workspace_id,profile.person_id,place.pk)
    except (ReviewConflict,ValueError) as exc:
        return render(request,"connection_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    return render(request,"place_review.html",{"workspace":member.workspace,"member":member,"person":profile.person,"profile":profile,
        "data":data,"prior":prior,"kind":dict(KINDS)[draft["kind"]],"archiving":draft["archived"],"start_label":label(data["start"]),
        "end_label":label(data["end"]),"residence":draft["kind"]=="residence"})


@login_required
@require_GET
def detail(request,workspace_id,person_id,place_id):
    member=membership_for(request,workspace_id);person_for(member,person_id)
    records=places_for(member,person_id=person_id,place_id=place_id,include_archived=member.is_steward)
    if not records:raise Http404
    person=get_object_or_404(Person,pk=person_id,workspace=member.workspace,archived_at__isnull=True)
    context={"workspace":member.workspace,"member":member,"person":person,"record":records[0],**return_context(member,request.GET)}
    from .historical import parse_history,view_member,HistoryLimit
    state,invalid=parse_history(request.GET)
    if invalid:context["history_issue"]="Choose a valid year; current evidence only."
    elif state:
        context["history_year"]=state["year"]
        try:
            dated=places_for(view_member(member,state),person_id=person_id,place_id=place_id,include_archived=member.is_steward)
            context["dated_place"]=dated[0] if dated else None
        except HistoryLimit:context["history_issue"]="Historical evidence limit reached; current evidence only."
    if member.is_steward:
        place=place_for(member,person_id,place_id)
        context["history"]=place.revisions.select_related("actor").order_by("-version")
    return render(request,"place_detail.html",context)
