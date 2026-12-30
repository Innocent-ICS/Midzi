"""Reviewed irreversible erasure of a scoped life occurrence, story or portrait."""
import hashlib
import json
import uuid
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from django.core import signing
from .access import membership_for
from .models import LifeEvent,FamilyStory,PortraitAsset,PortraitDecision,ErasureReceipt,Person
from .portraits import current,version


def target(member,kind,pk):
    if kind=="life":return get_object_or_404(LifeEvent,pk=pk,person__workspace=member.workspace)
    if kind=="story":return get_object_or_404(FamilyStory,pk=pk,workspace=member.workspace)
    if kind=="portrait":return get_object_or_404(PortraitAsset.objects.defer("image"),pk=pk,person__workspace=member.workspace)
    raise Http404


def preview(kind,obj):
    if kind=="life":
        data={"version":obj.version,"claims":list(obj.claims.order_by("pk").values_list("pk",flat=True)),
              "decisions":list(obj.decisions.order_by("pk").values_list("pk",flat=True)),"lifecycle":obj.person.lifecycle_version}
        subject=obj.person
        counts=[("Life occurrence",1),("Claims and original sources",len(data["claims"])),("Preference decisions",len(data["decisions"]))]
        people=1
    elif kind=="story":
        data={"version":obj.version,"revision":obj.revision_number,"revisions":list(obj.revisions.order_by("pk").values_list("pk",flat=True))}
        from .models import StoryParticipant,StoryPlace
        participants=StoryParticipant.objects.filter(revision__story=obj)
        places=StoryPlace.objects.filter(revision__story=obj)
        data.update(participants=list(participants.order_by("pk").values_list("pk","person_id","person__lifecycle_version")),
                    places=list(places.order_by("pk").values_list("pk",flat=True)),decisions=list(obj.decisions.order_by("pk").values_list("pk",flat=True)))
        subject=None;people=participants.values("person_id").distinct().count()
        counts=[("Story",1),("Narrative revisions and sources",len(data["revisions"])),("Participant links",len(data["participants"])),("Place references",len(data["places"])),("Review decisions",len(data["decisions"]))]
    else:
        subject=obj.person;people=1;latest=current(subject)
        data={"digest":obj.sha256,"status":obj.status,"lifecycle":subject.lifecycle_version,
              "version":version(subject),"decisions":list(obj.decisions.order_by("pk").values_list("pk",flat=True))}
        counts=[("Portrait image and attribution",1),("Decisions whose reference and private reason will be cleared",len(data["decisions"]))]
        if latest and latest.portrait_id==obj.pk:counts.append(("New removal decision",1))
    fingerprint=hashlib.sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()
    return subject,counts,people,fingerprint


def erase(kind,obj,actor):
    if kind=="life":
        obj.decisions.all().delete();obj.claims.all().delete();obj.delete()
    elif kind=="story":
        obj.decisions.all().delete();obj.delete()
    else:
        person=obj.person;latest=current(person)
        obj.decisions.update(portrait=None,reason="Portrait erased")
        if latest and latest.portrait_id==obj.pk:
            PortraitDecision.objects.create(person=person,portrait=None,version=latest.version+1,actor=actor,reason="Portrait erased")
        obj.delete()


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review_erasure(request,workspace_id,kind,record_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        try:
            signed=signing.loads(request.POST.get("operation",""),salt="midzi-erasure-v1",max_age=900)
            if signed["owner"]!=request.user.pk or signed["workspace"]!=str(workspace_id) or signed["kind"]!=kind or signed["record"]!=str(record_id):raise ValueError()
            operation=uuid.UUID(signed["operation"])
        except (signing.BadSignature,KeyError,TypeError,ValueError):raise Http404
        prior=ErasureReceipt.objects.filter(operation=operation,workspace=member.workspace,actor=request.user).first()
        if prior:return redirect(member.workspace)
    obj=target(member,kind,record_id)
    subject,counts,people,fingerprint=preview(kind,obj)
    if subject:
        affected=[subject]
        description=obj.get_kind_display() if kind=="life" else "Portrait · "+str(obj.logical_id)[:8]
    else:
        affected=list(Person.objects.filter(story_participation__revision__story=obj,workspace=member.workspace).distinct())
        description=obj.revisions.order_by("-number").values_list("title",flat=True).first() or "Story"
    names=[]
    for person in affected:
        latest=person.revisions.order_by("-number").first()
        names.append({"name":latest.name if latest else "Recorded person","ref":str(person.logical_id)[:8]})
    def context(operation,error=None):
        return {"workspace":member.workspace,"kind":kind,"counts":counts,"people":people,"names":names,"description":description,"operation":operation,"error":error}
    new_token=signing.dumps({"owner":request.user.pk,"workspace":str(workspace_id),"kind":kind,"record":str(record_id),"fingerprint":fingerprint,"operation":str(uuid.uuid4())},salt="midzi-erasure-v1")
    if request.method=="GET":return render(request,"erase.html",context(new_token))
    if signed["fingerprint"]!=fingerprint:
        return render(request,"erase.html",context(new_token,"The record changed. Review the new impact before confirming."),status=409)
    if request.POST.get("acknowledge","").strip()!="ERASE":
        return render(request,"erase.html",context(new_token,"Type ERASE to confirm permanent removal."),status=400)
    logical_id=obj.logical_id
    physical_id=obj.pk
    erase(kind,obj,request.user)
    ErasureReceipt.objects.create(workspace=member.workspace,operation=operation,kind=kind,target_logical_id=logical_id,target_record_id=physical_id,subject=subject,actor=request.user)
    messages.success(request,"Record erased from this workspace. Earlier copies cannot be recalled.")
    return redirect(member.workspace)
