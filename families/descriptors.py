"""Review-first, privately sourced reported descriptors."""
import time,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import OuterRef,Subquery
from django.http import Http404
from django.shortcuts import redirect,render,get_object_or_404
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .models import PersonDescriptorRevision,Person
from .access import membership_for
from .contributions import latest_record,version_map,ReviewConflict
from .forms import PlainLabels

SESSION="descriptor_preview"

def current_descriptor(member,person_id):
    rows=PersonDescriptorRevision.objects.filter(person__workspace=member.workspace,person__archived_at=None,person_id=person_id,kind="sex")
    latest=rows.order_by("-version").values("version")[:1]
    rows=rows.filter(version=Subquery(latest))
    if not member.is_steward:
        # Determine latest revision before filtering visibility, never resurrect a previously shared value.
        rows=rows.filter(shared=True)
    return rows.values_list("value",flat=True).first()

class DescriptorForm(PlainLabels,forms.Form):
    value=forms.ChoiceField(label="Reported sex descriptor",choices=PersonDescriptorRevision._meta.get_field("value").choices)
    source=forms.CharField(label="Source or reason (private)",max_length=300)
    shared=forms.BooleanField(label="Allow this reported descriptor to be used in shared family term definitions",required=False)

def descriptor_for(member,person):
    return PersonDescriptorRevision.objects.filter(person=person,person__workspace=member.workspace,kind="sex").order_by("-version").first()

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,person_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    person=get_object_or_404(Person,workspace=member.workspace,pk=person_id,archived_at=None)
    current=descriptor_for(member,person)
    form=DescriptorForm(request.POST if request.method=="POST" else None,initial={"value":current.value if current else "unknown","shared":current.shared if current else False})
    if request.method=="POST" and form.is_valid():
        op=str(uuid.uuid4())
        request.session[SESSION]={"operation":op,"owner":request.user.pk,"workspace":str(workspace_id),"person":str(person_id),
            "data":form.cleaned_data,"bases":version_map(member.workspace,{"anchor":str(person_id)}),"version":current.version if current else 0,"expires":time.time()+900}
        return redirect("descriptor-review",workspace_id,op)
    return render(request,"descriptor.html",{"workspace":member.workspace,"person":latest_record(member.workspace,person_id),"form":form,
        "history":person.descriptor_revisions.filter(kind="sex").select_related("actor").order_by("-version")[:100]},status=400 if request.method=="POST" else 200)

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        existing=PersonDescriptorRevision.objects.filter(person__workspace=member.workspace,operation=operation,actor=request.user).first()
        if existing:return redirect("profile",workspace_id,existing.person_id)
    draft=request.session.get(SESSION)
    if not draft or draft["operation"]!=str(operation) or draft["owner"]!=request.user.pk or draft["workspace"]!=str(workspace_id) or draft["expires"]<time.time():raise Http404
    person=get_object_or_404(Person,workspace=member.workspace,pk=draft["person"],archived_at=None)
    current=descriptor_for(member,person)
    try:
        if version_map(member.workspace,{"anchor":str(person.pk)})!=draft["bases"] or (current.version if current else 0)!=draft["version"]:
            raise ReviewConflict("The person or descriptor changed. Prepare a fresh review.")
        if request.method=="POST":
            if request.POST.get("action")=="cancel":request.session.pop(SESSION,None);return redirect("profile",workspace_id,person.pk)
            if request.POST.get("action")!="confirm":raise Http404
            PersonDescriptorRevision.objects.create(person=person,version=draft["version"]+1,actor=request.user,operation=operation,**draft["data"])
            request.session.pop(SESSION,None);return redirect("profile",workspace_id,person.pk)
    except ReviewConflict as exc:
        return render(request,"connection_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    return render(request,"descriptor_review.html",{"workspace":member.workspace,"person":latest_record(member.workspace,person.pk),"data":draft["data"],"current":current})
