"""Steward review-first full correction, archive/unlink and restoration."""
import hashlib
import json
import time
import uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError,transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .contributions import PROFILE_FIELDS,ReviewConflict,check_link
from .forms import PlainLabels,ProfileForm
from .models import Person,ProfileRevision,Relationship,RecordChange

LABELS={"correct":"Correct profile","restore-revision":"Restore earlier profile",
        "archive-person":"Archive person","restore-person":"Restore person",
        "unlink":"Unlink relationship","restore-link":"Restore relationship"}
PROFILE_ACTIONS={"correct","restore-revision"}
PERSON_ACTIONS=PROFILE_ACTIONS|{"archive-person","restore-person"}
LINK_ACTIONS={"unlink","restore-link"}
SESSION="record_change_preview"
CONFIRM_LABELS={"correct":"Confirm correction","restore-revision":"Confirm revision restore",
                "archive-person":"Confirm archive","restore-person":"Confirm restore",
                "unlink":"Confirm unlink","restore-link":"Confirm relationship restore"}


class ReasonForm(PlainLabels,forms.Form):
    reason=forms.CharField(label="Reason for this change",max_length=500,widget=forms.Textarea(attrs={"rows":3}))


class CorrectionForm(ProfileForm):
    reason=ReasonForm.base_fields["reason"]


def latest(person):
    record=person.revisions.order_by("-number").first()
    if record is None:raise Http404
    return record


def facts(record):
    return {key:getattr(record,key) for key in PROFILE_FIELDS}


def target_for(workspace,action,ident):
    if action in PERSON_ACTIONS:
        return get_object_or_404(Person,workspace=workspace,pk=ident)
    if action in LINK_ACTIONS:
        return get_object_or_404(Relationship.objects.select_related("from_person","to_person"),
                                 workspace=workspace,pk=ident,from_person__workspace=workspace,to_person__workspace=workspace)
    raise Http404


def permitted_action(action,target):
    if action in PROFILE_ACTIONS or action=="archive-person":
        if target.archived_at:raise ReviewConflict("Restore this person before editing or archiving again.")
    if action=="restore-person" and not target.archived_at:
        raise ReviewConflict("This person is already active.")
    if action=="unlink" and target.archived_at:
        raise ReviewConflict("This relationship is already unlinked.")
    if action=="restore-link":
        if not target.archived_at:raise ReviewConflict("This relationship is already active.")
        if target.from_person.archived_at or target.to_person.archived_at:
            raise ReviewConflict("Restore both people before restoring this relationship.")
        check_link(target.workspace,target.from_person_id,target.to_person_id,target.kind,target.parent_role,target.basis,excluding=target.pk,period_key=target.period_key if target.extended or target.kind=="partnership" else None,start_year=target.start_year,end_year=target.end_year,end_state=target.end_state,allow_legacy_undated=not target.extended)


def impacts(action,target):
    if action in PROFILE_ACTIONS:return []
    if action in LINK_ACTIONS:
        return [{"id":str(target.pk),"name":f"{latest(target.from_person).name} {'→' if target.kind in ('parentage','care') else '↔'} {latest(target.to_person).name}",
                 "version":target.version,"archived":bool(target.archived_at),
                 "endpoints":[target.from_person.lifecycle_version,target.to_person.lifecycle_version]}]
    rows=Relationship.objects.filter(workspace=target.workspace).filter(Q(from_person=target)|Q(to_person=target)).select_related("from_person","to_person").order_by("pk")
    result=[]
    for r in rows:
        other=r.to_person if r.from_person_id==target.pk else r.from_person
        record=latest(other)
        result.append({"id":str(r.pk),"name":record.name if record else "Unnamed person",
            "version":r.version,"archived":bool(r.archived_at),
            "endpoints":[r.from_person.lifecycle_version,r.to_person.lifecycle_version],
            "other_archived":bool(other.archived_at)})
    return result


def fingerprint(action,target,affected):
    if action in PERSON_ACTIONS:
        current=latest(target)
        data={"lifecycle":target.lifecycle_version,"archived":bool(target.archived_at),"head":current.number if current else 0}
    else:data={"version":target.version,"archived":bool(target.archived_at)}
    data["affected"]=[{k:v for k,v in item.items() if k!="name"} for item in affected]
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def destination(workspace,action,target):
    if action in ("archive-person","unlink"):return redirect("archive",workspace.pk)
    if action=="restore-link":return redirect("relationship",workspace.pk,target.pk)
    return redirect("profile",workspace.pk,target.pk)


@login_required
@require_GET
def archive(request,workspace_id):
    member=membership_for(request,workspace_id,steward=True)
    people=[{"person":p,"record":latest(p)} for p in Person.objects.filter(workspace=member.workspace,archived_at__isnull=False).order_by("-archived_at")]
    links=[{"link":r,"left":latest(r.from_person),"right":latest(r.to_person),"last_change":r.record_changes.select_related("actor").order_by("-created_at").first()} for r in Relationship.objects.filter(
        workspace=member.workspace,archived_at__isnull=False).select_related("from_person","to_person").order_by("-archived_at")]
    return render(request,"archive.html",{"workspace":member.workspace,"people":people,"links":links})


@login_required
@require_GET
def history(request,workspace_id,person_id):
    member=membership_for(request,workspace_id,steward=True)
    person=get_object_or_404(Person,workspace=member.workspace,pk=person_id)
    return render(request,"record_history.html",{"workspace":member.workspace,"person":person,
           "current":latest(person),"revisions":person.revisions.select_related("author","approved_by").order_by("-number"),
           "changes":person.record_changes.select_related("actor").order_by("-created_at")})


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,action,target_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    target=target_for(member.workspace,action,target_id)
    current=latest(target) if action in PERSON_ACTIONS else None
    affected=impacts(action,target)
    try:permitted_action(action,target)
    except ReviewConflict as exc:
        return render(request,"record_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    if action=="correct":
        form=CorrectionForm(request.POST if request.method=="POST" else None,initial=facts(current))
    else:form=ReasonForm(request.POST if request.method=="POST" else None)
    previous=None
    if action=="restore-revision":
        try:number=int(request.POST.get("revision") if request.method=="POST" else request.GET.get("revision",""))
        except (TypeError,ValueError):raise Http404
        previous=get_object_or_404(target.revisions,number=number)
        if previous.pk==current.pk:
            return render(request,"record_conflict.html",{"workspace":member.workspace,"error":"This is the current profile."},status=409)
    if form.is_valid():
        payload={key:form.cleaned_data[key] for key in PROFILE_FIELDS} if action=="correct" else (facts(previous) if previous else None)
        operation=str(uuid.uuid4())
        request.session[SESSION]={"operation":operation,"author":request.user.pk,"workspace":str(workspace_id),
            "action":action,"target":str(target_id),"reason":form.cleaned_data["reason"],"fingerprint":fingerprint(action,target,affected),
            "fields":payload,"restored_from":previous.number if previous else None,"expires":time.time()+1800}
        return redirect("record-review",workspace_id,operation)
    return render(request,"record_prepare.html",{"workspace":member.workspace,"label":LABELS[action],"action":action,
        "target":target,"current":current,"affected":affected,"previous":previous,"form":form})


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    existing=RecordChange.objects.filter(workspace=member.workspace,operation=operation,actor=request.user).first()
    if existing:
        target=existing.person or existing.relationship
        return destination(member.workspace,existing.action,target)
    draft=request.session.get(SESSION)
    if (not draft or draft.get("workspace")!=str(workspace_id) or draft.get("operation")!=str(operation)
        or draft.get("author")!=request.user.pk or draft.get("expires",0)<time.time()):
        return render(request,"record_conflict.html",{"workspace":member.workspace,"error":"This review has expired. Open a fresh review."},status=409)
    action=draft["action"]
    target=target_for(member.workspace,action,draft["target"])
    affected=impacts(action,target)
    current=latest(target) if action in PERSON_ACTIONS else None
    proposed=ProfileRevision(**draft["fields"]) if draft["fields"] else None
    changed=[]
    if proposed:
        for key in PROFILE_FIELDS:
            before,after=getattr(current,key),getattr(proposed,key)
            if before!=after:
                changed.append({"field":key.replace("_"," ").capitalize(),"before":before,"after":after})
    context={"workspace":member.workspace,"action":action,"label":LABELS[action],"confirm_label":CONFIRM_LABELS[action],"target":target,
             "changed":changed,"visibility_changed":bool(proposed and set(current.shared)!=set(proposed.shared)),
             "current":current,"proposed":proposed,"affected":affected,"reason":draft["reason"],"restored_from":draft["restored_from"]}
    def conflict(message):
        return render(request,"record_conflict.html",{"workspace":member.workspace,"error":message},status=409)
    if draft["fingerprint"]!=fingerprint(action,target,affected):
        return conflict("The record or its connections changed. Open a fresh review; nothing was saved.")
    try:permitted_action(action,target)
    except ReviewConflict as exc:return conflict(str(exc))
    if request.method=="GET":return render(request,"record_review.html",context)
    if request.POST.get("action")=="cancel":
        del request.session[SESSION]
        return redirect(member.workspace)
    if request.POST.get("action")!="confirm":return conflict("Confirm the reviewed change to continue.")
    if proposed and proposed.inconsistent and request.POST.get("acknowledge")!="on":
        return render(request,"record_review.html",{**context,"error":"Acknowledge the recorded year discrepancy."},status=409)
    try:
        with transaction.atomic():
            before=after=None
            if action in PROFILE_ACTIONS:
                before=current.number;after=before+1
                proposed.person=target;proposed.number=after;proposed.author=request.user;proposed.approved_by=request.user
                proposed.save()
            elif action in ("archive-person","restore-person"):
                target.archived_at=timezone.now() if action=="archive-person" else None
                target.lifecycle_version+=1
                target.save(update_fields=["archived_at","lifecycle_version"])
            else:
                target.archived_at=timezone.now() if action=="unlink" else None
                target.version+=1
                target.save(update_fields=["archived_at","version"])
            reason=draft["reason"]
            if action=="restore-revision":reason=f"Restore revision {draft['restored_from']}: {reason}"[:500]
            RecordChange.objects.create(workspace=member.workspace,operation=operation,actor=request.user,action=action,
                reason=reason,person=target if action in PERSON_ACTIONS else None,
                relationship=target if action in LINK_ACTIONS else None,before_revision=before,after_revision=after)
    except (DatabaseError,RuntimeError):
        return conflict("The change could not be saved. Nothing was changed; review it again.")
    del request.session[SESSION]
    return destination(member.workspace,action,target)
