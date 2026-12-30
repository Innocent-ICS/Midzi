"""Reviewed effective dates. No older evidence or graph writes are overwritten."""
import time
import uuid
from datetime import date
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .access import membership_for
from .contributions import latest_record,version_map,ReviewConflict
from .forms import PlainLabels
from .models import Relationship, RelationshipTimingRevision, LifeClaim
from .temporal import DateEvidence

SESSION="r7_timing_preview"
PRECISIONS=LifeClaim.Precision.choices


def allowed(link):
    return link.kind in ("care","partnership","recognized") or (link.kind=="parentage" and link.basis!="birth")


def has_end(link):
    return link.kind in ("care","partnership")


def empty_date():
    return {"precision":"unknown","low":None,"high":None,"day":None,"wording":""}


def validate_date(value):
    """Canonical schema used by the review form and future portable archive."""
    if type(value) is not dict or set(value)!=set(empty_date()):
        raise ValueError("Invalid date account.")
    p,low,high,day,wording=(value[k] for k in ("precision","low","high","day","wording"))
    def valid_year(y):return type(y) is int and 1<=y<=9999
    if type(wording) is not str or len(wording)>300:
        raise ValueError("Invalid original date wording.")
    if p=="unknown":
        if any(x is not None for x in (low,high,day)):raise ValueError("Unknown dates cannot contain a specific date.")
    elif p=="day":
        if type(day) is not str or date.fromisoformat(day).isoformat()!=day or date.fromisoformat(day).year!=low or not valid_year(low) or high is not None:
            raise ValueError("Record a valid exact day.")
    elif p in ("year","approximate"):
        if not valid_year(low) or high is not None or day is not None:raise ValueError("Record one year.")
    elif p=="range":
        if not valid_year(low) or not valid_year(high) or low>high or day is not None:raise ValueError("Record a valid range of years.")
    else:raise ValueError("Choose date precision.")
    return value


def validate_interval(start,end,state,*,interval):
    if state not in ("unknown","ongoing","ended"):
        raise ValueError("Choose a valid end status.")
    if not interval and (end!=empty_date() or state!="unknown"):
        raise ValueError("This relationship has no end account.")
    if end["precision"]!="unknown" and state!="ended":
        raise ValueError("A recorded end date requires Ended.")
    if start["precision"] in ("day","year","range") and end["precision"] in ("day","year","range"):
        if start["low"]>(end["high"] or end["low"]):
            raise ValueError("End cannot precede start.")
        if start["day"] and end["day"] and end["day"]<start["day"]:
            raise ValueError("End cannot precede start.")


def evidence(value):
    return DateEvidence(value["precision"],value["low"],value["high"])


def safe_date(value):
    return {"precision":value["precision"],"low":value["low"],"high":value["high"]}


def label(value):
    p=value["precision"];low=value["low"]
    if p=="range":return f"Between {low} and {value['high']}"
    if p=="approximate":return f"Around {low}"
    if p in ("day","year"):return str(low)
    return "Date unknown"


def timing_label(timing, *, interval):
    start=label(timing["start"])
    if not interval:return start
    end=label(timing["end"])
    if timing["end"]["precision"]=="unknown":
        end={"ongoing":"Ongoing","ended":"End date unknown (ended)","unknown":"End status unknown"}[timing["end_state"]]
    return f"{start} – {end}"


def permitted_timing(member,link):
    """Select latest revision before its permission. No source/wording/day travels."""
    if link.workspace_id!=member.workspace_id or not member.active or (not member.is_steward and not link.shared):
        return None
    q=RelationshipTimingRevision.objects.filter(relationship=link)
    latest=q.order_by("-version").values("pk")[:1]
    q=q.filter(pk__in=latest)
    if not member.is_steward:q=q.filter(shared=True)
    row=q.values("start","end","end_state").first()
    if row:
        return {"start":safe_date(row["start"]),"end":safe_date(row["end"]),"end_state":row["end_state"]}
    return None


def link_for(member,ident):
    link=get_object_or_404(Relationship,workspace=member.workspace,pk=ident,archived_at=None,
        from_person__workspace=member.workspace,to_person__workspace=member.workspace,
        from_person__archived_at=None,to_person__archived_at=None)
    if not allowed(link):raise Http404
    return link


def state_for(member,link):
    return {"link_version":link.version,
        "timing_version":link.timing_revisions.order_by("-version").values_list("version",flat=True).first() or 0,
        "bases":version_map(member.workspace,{"anchor":str(link.from_person_id),"existing":str(link.to_person_id)})}


def initial_for(link):
    last=link.timing_revisions.order_by("-version").first()
    values={"shared":last.shared if last else link.period_shared,"end_state":last.end_state if last else link.end_state}
    for side in ("start","end"):
        raw=getattr(last,side) if last else {**empty_date(),"precision":"year" if getattr(link,side+"_year") else "unknown","low":getattr(link,side+"_year")}
        for k in ("precision","low","high","day","wording"):values[f"{side}_{k}"]=raw[k]
    return values


class TimingForm(PlainLabels,forms.Form):
    start_precision=forms.ChoiceField(label="Effective start precision",choices=PRECISIONS)
    start_day=forms.DateField(label="Exact start day",required=False,widget=forms.DateInput(attrs={"type":"date"}))
    start_low=forms.IntegerField(label="Start year / first possible year",min_value=1,max_value=9999,required=False)
    start_high=forms.IntegerField(label="Last possible start year (range only)",min_value=1,max_value=9999,required=False)
    start_wording=forms.CharField(label="Original start wording (private)",max_length=300,required=False)
    end_state=forms.ChoiceField(label="End status",choices=Relationship._meta.get_field("end_state").choices)
    end_precision=forms.ChoiceField(label="End date precision",choices=PRECISIONS)
    end_day=forms.DateField(label="Exact end day",required=False,widget=forms.DateInput(attrs={"type":"date"}))
    end_low=forms.IntegerField(label="End year / first possible year",min_value=1,max_value=9999,required=False)
    end_high=forms.IntegerField(label="Last possible end year (range only)",min_value=1,max_value=9999,required=False)
    end_wording=forms.CharField(label="Original end wording (private)",max_length=300,required=False)
    source=forms.CharField(label="Source or reason (private)",max_length=500,widget=forms.Textarea(attrs={"rows":3}))
    shared=forms.BooleanField(label="Share the effective years and uncertainty with family",required=False,
        help_text="The original wording, exact days and source stay private.")
    def __init__(self,*args,link,**kwargs):
        super().__init__(*args,**kwargs);self.link=link
        if not has_end(link):
            for key in list(self.fields):
                if key.startswith("end_"):self.fields.pop(key)
        if not link.shared:self.fields.pop("shared")

    def clean(self):
        data=super().clean()
        if self.errors:return data
        def normalized(side):
            p=data[f"{side}_precision"]
            day=data.get(f"{side}_day")
            low=data.get(f"{side}_low");high=data.get(f"{side}_high")
            # Keep date fields coherent; refuse rather than silently ignore extras.
            if p=="day" and day:
                if low is not None and low!=day.year:raise ValueError("Exact day and year disagree.")
                low=day.year
            row={"precision":p,"low":low,"high":high,"day":day.isoformat() if day else None,"wording":data.get(f"{side}_wording","")}
            return validate_date(row)
        try:
            start=normalized("start");end=normalized("end") if has_end(self.link) else empty_date()
            state=data.get("end_state","unknown")
            validate_interval(start,end,state,interval=has_end(self.link))
            data["account"]={"start":start,"end":end,"end_state":state,"shared":bool(data.get("shared")) and self.link.shared,"source":data["source"]}
        except ValueError as exc:
            raise forms.ValidationError(str(exc))
        return data


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,relationship_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    link=link_for(member,relationship_id)
    form=TimingForm(request.POST if request.method=="POST" else None,link=link,initial=initial_for(link))
    if request.method=="POST" and form.is_valid():
        try:
            state=state_for(member,link)
        except ReviewConflict as exc:
            form.add_error(None,str(exc))
        else:
            op=str(uuid.uuid4())
            request.session[SESSION]={"id":op,"owner":request.user.pk,"workspace":str(workspace_id),
                "link":str(link.pk),"state":state,"data":form.cleaned_data["account"],"expires":time.time()+900}
            return redirect("timing-review",workspace_id,op)
    return render(request,"timing_form.html",{"workspace":member.workspace,"form":form,"relationship":link,"interval":has_end(link),"title":"Record effective dates",
        "intro":"Record when this relationship became effective, not when it was entered in Midzi. Use uncertain dates rather than guessing. Only a reviewed account affects historical views."},status=400 if request.method=="POST" else 200)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        receipt=RelationshipTimingRevision.objects.filter(relationship__workspace=member.workspace,operation=operation,actor=request.user).first()
        if receipt:return redirect("relationship",workspace_id,receipt.relationship_id)
    draft=request.session.get(SESSION)
    if not draft or draft.get("id")!=str(operation) or draft.get("owner")!=request.user.pk or draft.get("workspace")!=str(workspace_id) or draft.get("expires",0)<time.time():raise Http404
    link=link_for(member,draft["link"])
    data=draft["data"]
    try:
        if state_for(member,link)!=draft["state"]:raise ReviewConflict("The relationship or its evidence changed. Prepare a fresh review.")
        if request.method=="POST":
            action=request.POST.get("action")
            if action=="cancel":
                request.session.pop(SESSION,None);return redirect("relationship",workspace_id,link.pk)
            if action!="confirm":raise Http404
            RelationshipTimingRevision.objects.create(relationship=link,version=draft["state"]["timing_version"]+1,
                operation=operation,actor=request.user,**data)
            request.session.pop(SESSION,None)
            return redirect("relationship",workspace_id,link.pk)
    except ReviewConflict as exc:
        return render(request,"connection_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    prior=link.timing_revisions.order_by("-version").first()
    return render(request,"timing_review.html",{"workspace":member.workspace,"relationship":link,"data":data,"interval":has_end(link),"prior":prior,"title":"Review effective dates",
        "summary":f"{latest_record(member.workspace,link.from_person_id).name} · {latest_record(member.workspace,link.to_person_id).name} · {timing_label(data,interval=has_end(link))}",
        "visibility":"Share only year-level dates and uncertainty." if data["shared"] else "Stewards only.",
        "source":data["source"]})
