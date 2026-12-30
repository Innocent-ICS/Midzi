"""Review-first life accounts; the family projection never exposes raw evidence."""
from datetime import date
import time
import uuid
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F
from django.db.models.functions import ExtractYear
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .access import membership_for
from .forms import PlainLabels
from .models import LifeClaim, LifeDecision, LifeEvent, Person, ProfileRevision


class AccountForm(PlainLabels,forms.Form):
    event=forms.ModelChoiceField(queryset=LifeEvent.objects.none(),required=False,label="Which event?",empty_label="New life event")
    kind=forms.ChoiceField(choices=LifeEvent.Kind.choices,label="Event type")
    precision=forms.ChoiceField(choices=LifeClaim.Precision.choices,label="How precise is the date?")
    wording=forms.CharField(max_length=300,label="Original date wording",help_text="Keep it as the source described it, including uncertainty.")
    start_year=forms.IntegerField(min_value=1,max_value=9999,required=False,label="Year / earliest year")
    end_year=forms.IntegerField(min_value=1,max_value=9999,required=False,label="Latest year")
    exact_day=forms.DateField(required=False,label="Exact date (only when known)",widget=forms.DateInput(attrs={"type":"date"}))
    source=forms.CharField(max_length=500,required=False,label="Private source / attribution",widget=forms.Textarea(attrs={"rows":2}))
    reason=forms.CharField(max_length=500,label="Reason for preferring this account",widget=forms.Textarea(attrs={"rows":2}))
    share=forms.BooleanField(required=False,label="Share only the reviewed event type and year-level date with family")

    def __init__(self, *args, person, **kwargs):
        super().__init__(*args,**kwargs)
        self.fields["event"].queryset=LifeEvent.objects.filter(person=person).prefetch_related("decisions__preferred")
        self.fields["event"].label_from_instance=lambda event: event.get_kind_display()+" · "+next((d.preferred.wording for d in event.decisions.all() if d.version==event.version), "Date unknown")
        self.person=person

    def clean(self):
        d=super().clean()
        event=d.get("event")
        if event and d.get("kind")!=event.kind:
            self.add_error("kind","Choose the same event type as the existing occurrence.")
        if not event and d.get("kind") in ("birth","death") and LifeEvent.objects.filter(person=self.person,kind=d["kind"]).exists():
            self.add_error("event","Add the competing account to the existing birth or death event.")
        precision=d.get("precision")
        a,b,day=d.get("start_year"),d.get("end_year"),d.get("exact_day")
        if precision=="day":
            if not day or a or b:self.add_error("exact_day","Supply only the exact date.")
        elif precision in ("year","approximate"):
            if not a or b or day:self.add_error("start_year","Supply one year only.")
        elif precision=="range":
            if not a or not b or b<a or day:self.add_error("end_year","Supply earliest and latest years in order, without an exact date.")
        elif precision=="unknown" and (a or b or day):
            self.add_error("precision","An unknown date has no numeric date.")
        if any(y and y>date.today().year for y in (a,b)) or (day and day>date.today()):
            self.add_error("precision","Life accounts record events up to the present.")
        return d


def label_date(claim):
    if claim.precision=="unknown":return "Date unknown"
    if claim.precision=="approximate":return f"Around {claim.start_year}"
    if claim.precision=="range":return f"Between {claim.start_year} and {claim.end_year}"
    return str(claim.exact_day.year if claim.precision=="day" else claim.start_year)


def uncertain(claim):
    return claim.precision in ("unknown","approximate","range")


def allowed_shared(kind,status):
    return kind not in ("birth","death") or status==ProfileRevision.Status.DECEASED


def timeline_for(member,person_id,status,*,event_id=None):
    # Select only reviewed permitted date columns for relatives.
    rows=LifeDecision.objects.filter(event__person_id=person_id,event__person__workspace=member.workspace,
        event__person__archived_at__isnull=True,version=F("event__version"),preferred__event_id=F("event_id"))
    if event_id is not None:rows=rows.filter(event_id=event_id)
    from .temporal import DateEvidence
    if not member.is_steward:
        rows=rows.filter(shared=True)
        if status!=ProfileRevision.Status.DECEASED:rows=rows.exclude(event__kind__in=["birth","death"])
        entries=[]
        for r in rows.annotate(day_year=ExtractYear("preferred__exact_day")).values("event_id","event__kind","preferred__precision","preferred__start_year","preferred__end_year","day_year"):
            c=LifeClaim(precision="year" if r["preferred__precision"]=="day" else r["preferred__precision"],start_year=r["preferred__start_year"] or r["day_year"],end_year=r["preferred__end_year"])
            entries.append({"id":r["event_id"],"kind":LifeEvent.Kind(r["event__kind"]).label,"date":label_date(c),"date_evidence":DateEvidence(c.precision,c.start_year,c.end_year),"uncertain":uncertain(c),
                "sort":(c.start_year or (c.exact_day.year if c.exact_day else 99999))})
        return sorted(entries,key=lambda e:e["sort"])
    entries=[]
    for r in rows.select_related("event","preferred").prefetch_related("event__claims__author","event__decisions__actor","event__decisions__preferred"):
        c=r.preferred
        entries.append({"id":r.event_id,"kind":r.event.get_kind_display(),"date":label_date(c),"date_evidence":DateEvidence(c.precision,c.exact_day.year if c.exact_day else c.start_year,c.end_year),"uncertain":uncertain(c),
            "shared":r.shared and allowed_shared(r.event.kind,status),"claims":r.event.claims.all(),"decisions":r.event.decisions.all(),
            "preferred_id":c.pk,"sort":(c.start_year or (c.exact_day.year if c.exact_day else 99999))})
    return sorted(entries,key=lambda e:e["sort"])


def current_person(member,person_id):
    p=get_object_or_404(Person,pk=person_id,workspace=member.workspace,archived_at=None)
    profile=p.revisions.order_by("-number").first()
    if profile is None:raise Http404
    return p,profile


def context(member,p,profile,**kwargs):
    return {"workspace":member.workspace,"person":p,"profile":profile,**kwargs}


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
def prepare(request,workspace_id,person_id):
    member=membership_for(request,workspace_id,steward=True)
    p,profile=current_person(member,person_id)
    initial={}
    if request.GET.get("event"):
        try:event=get_object_or_404(LifeEvent,pk=uuid.UUID(request.GET["event"]),person=p)
        except ValueError:raise Http404
        initial={"event":event.pk,"kind":event.kind}
    form=AccountForm(request.POST if request.method=="POST" else None,person=p,initial=initial)
    if request.method=="POST" and form.is_valid():
        d=form.cleaned_data;event=d["event"]
        r={"operation":str(uuid.uuid4()),"actor":request.user.pk,"workspace":str(member.workspace_id),"person":str(p.pk),
           "revision":profile.number,"lifecycle":p.lifecycle_version,"event":str(event.pk) if event else None,
           "version":event.version if event else 0,"expires":time.time()+1800,
           "claim":None,"kind":d["kind"],"precision":d["precision"],"wording":d["wording"],"source":d["source"] or "Unknown",
           "start_year":d["start_year"],"end_year":d["end_year"],"exact_day":d["exact_day"].isoformat() if d["exact_day"] else None,
           "reason":d["reason"],"share":d["share"] and allowed_shared(d["kind"],profile.status)}
        request.session["life_preview"]=r
        return redirect("life-review",workspace_id=workspace_id,person_id=p.pk,operation=r["operation"])
    return render(request,"life_form.html",context(member,p,profile,form=form),status=400 if request.method=="POST" else 200)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,person_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    p,profile=current_person(member,person_id)
    if request.method=="POST" and LifeDecision.objects.filter(operation=operation,event__person=p,actor=request.user).exists():
        return redirect(p)
    d=request.session.get("life_preview")
    if not d or (d["workspace"],d["person"],d["operation"],d["actor"])!=(str(workspace_id),str(p.pk),str(operation),request.user.pk) or d["expires"]<=time.time():
        raise Http404
    event=get_object_or_404(LifeEvent,pk=d["event"],person=p) if d["event"] else None
    duplicate=not event and d["kind"] in ("birth","death") and LifeEvent.objects.filter(person=p,kind=d["kind"]).exists()
    stale=(duplicate or p.lifecycle_version!=d["lifecycle"] or profile.number!=d["revision"] or (event and event.version!=d["version"]))
    if request.method=="POST":
        if request.POST.get("action")=="cancel":
            request.session.pop("life_preview",None)
            return redirect(p)
        if not stale and request.POST.get("action")=="confirm":
            if event:
                event.version+=1
                event.save(update_fields=["version"])
            else:
                event=LifeEvent.objects.create(person=p,kind=d["kind"])
            c=(get_object_or_404(LifeClaim,pk=d["claim"],event=event) if d.get("claim") else LifeClaim.objects.create(event=event,author=request.user,**{k:d[k] for k in ("precision","wording","source","start_year","end_year","exact_day")}))
            LifeDecision.objects.create(event=event,preferred=c,version=event.version,operation=operation,actor=request.user,
                                        shared=d["share"],reason=d["reason"])
            request.session.pop("life_preview",None)
            messages.success(request,"Life account saved. Earlier accounts are preserved.")
            return redirect(p)
    c=LifeClaim(precision=d["precision"],start_year=d["start_year"],end_year=d["end_year"],
        exact_day=date.fromisoformat(d["exact_day"]) if d["exact_day"] else None)
    return render(request,"life_review.html",context(member,p,profile,draft=d,kind=LifeEvent.Kind(d["kind"]).label,
        date_label=label_date(c),event=event,stale=stale),status=409 if stale else (400 if request.method=="POST" else 200))


class PreferenceForm(PlainLabels,forms.Form):
    claim=forms.ModelChoiceField(queryset=LifeClaim.objects.none(),label="Preferred account")
    reason=forms.CharField(max_length=500,label="Reason for preferring this account",widget=forms.Textarea(attrs={"rows":2}))
    share=forms.BooleanField(required=False,label="Share only the reviewed event type and year-level date with family")

    def __init__(self,*args,event,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["claim"].queryset=event.claims.order_by("created_at")
        self.fields["claim"].label_from_instance=lambda claim:claim.wording+" · "+claim.source


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
def prefer(request,workspace_id,person_id,event_id):
    member=membership_for(request,workspace_id,steward=True)
    p,profile=current_person(member,person_id)
    event=get_object_or_404(LifeEvent,pk=event_id,person=p)
    current=event.decisions.get(version=event.version)
    form=PreferenceForm(request.POST if request.method=="POST" else None,event=event,
                        initial={"claim":current.preferred_id,"share":current.shared})
    if request.method=="POST" and form.is_valid():
        d=form.cleaned_data;c=d["claim"]
        request.session["life_preview"]={
            "operation":str(uuid.uuid4()),"actor":request.user.pk,"workspace":str(member.workspace_id),"person":str(p.pk),
            "revision":profile.number,"lifecycle":p.lifecycle_version,"event":str(event.pk),"version":event.version,"expires":time.time()+1800,
            "claim":str(c.pk),"kind":event.kind,"precision":c.precision,"wording":c.wording,"source":c.source,
            "start_year":c.start_year,"end_year":c.end_year,"exact_day":c.exact_day.isoformat() if c.exact_day else None,
            "reason":d["reason"],"share":d["share"] and allowed_shared(event.kind,profile.status)}
        return redirect("life-review",workspace_id=workspace_id,person_id=p.pk,operation=request.session["life_preview"]["operation"])
    return render(request,"life_form.html",context(member,p,profile,form=form,prefer=True),status=400 if request.method=="POST" else 200)


@login_required
@require_http_methods(["GET"])
def event_detail(request,workspace_id,person_id,event_id):
    from .access import profiles_for
    from .navigation import return_context,parse_state
    from .historical import parse_history,controls_context
    from urllib.parse import urlencode
    member=membership_for(request,workspace_id)
    row=get_object_or_404(profiles_for(member),person_id=person_id)
    status=row.status if member.is_steward else row["status"]
    entries=timeline_for(member,person_id,status,event_id=event_id)
    if not entries:raise Http404
    item=entries[0]
    state=parse_state(request.GET,member)
    if "year" in state:
        from .temporal import occurred
        item["historical_state"]=occurred(state["year"],item["date_evidence"]).value
    returns=return_context(member,request.GET)
    return render(request,"life_event.html",{"workspace":member.workspace,"member":member,"item":item,
        "record":{"person_id":person_id},"state":state,"source_query":returns["evidence_query"],**controls_context(state),**returns})
