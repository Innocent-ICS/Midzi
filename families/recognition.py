"""Reviewed, workspace-specific recognition predicates."""
import time,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import OuterRef,Subquery
from django.shortcuts import get_object_or_404,redirect,render
from django.http import Http404
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .access import membership_for
from .navigation import permitted_links
from .contributions import version_map,latest_record,ReviewConflict
from .models import RecognitionType,RecognitionRevision
from .forms import PlainLabels

SESSION="recognition_type_preview"

def current_rows(member):
    latest=RecognitionRevision.objects.filter(relationship_id=OuterRef("relationship_id")).order_by("-version").values("version")[:1]
    rows=RecognitionRevision.objects.filter(relationship__in=permitted_links(member).filter(kind="recognized").values("pk"),
        recognition_type__workspace=member.workspace,version=Subquery(latest))
    if not member.is_steward:rows=rows.filter(shared=True)
    return rows

def options_for(member):
    return [{"id":str(i),"name":name} for i,name in current_rows(member).order_by("recognition_type__name","recognition_type__logical_id").values_list("recognition_type__logical_id","recognition_type__name").distinct()]

def permits_type(member,edge_id,logical_id):
    return current_rows(member).filter(relationship_id=edge_id,recognition_type__logical_id=logical_id).exists()

class RecognitionForm(PlainLabels,forms.Form):
    type_name=forms.CharField(label="Family recognition category",max_length=100)
    source=forms.CharField(label="Source or reason (private)",max_length=300)
    shared=forms.BooleanField(label="Allow this recognition category to be used in shared family term definitions",required=False)
    def clean_type_name(self):
        value=" ".join(self.cleaned_data["type_name"].split())
        if not value or len(value.casefold())>200:raise forms.ValidationError("Enter a category name.")
        return value

def link_for(member,relationship_id):
    return get_object_or_404(permitted_links(member),pk=relationship_id,kind="recognized")
def latest(link):return RecognitionRevision.objects.filter(relationship=link).select_related("recognition_type").order_by("-version").first()
def bases(member,link):return version_map(member.workspace,{"anchor":str(link.from_person_id),"existing":str(link.to_person_id)})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,relationship_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    link=link_for(member,relationship_id);current=latest(link)
    form=RecognitionForm(request.POST if request.method=="POST" else None,initial={"type_name":current.recognition_type.name if current else "","shared":current.shared if current else False})
    if request.method=="POST" and form.is_valid():
        data=form.cleaned_data
        if data["shared"] and not link.shared:form.add_error("shared","Share the broad relationship before sharing a category.")
        else:
            op=str(uuid.uuid4())
            request.session[SESSION]={"id":op,"owner":request.user.pk,"workspace":str(workspace_id),"link":str(link.pk),"version":current.version if current else 0,
                "link_version":link.version,"bases":bases(member,link),"data":data,"expires":time.time()+900}
            return redirect("recognition-review",workspace_id,op)
    return render(request,"recognition_form.html",{"workspace":member.workspace,"link":link,"form":form,
        "history":link.recognition_revisions.select_related("recognition_type","actor").order_by("-version")[:100]},status=400 if request.method=="POST" else 200)

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        existing=RecognitionRevision.objects.filter(relationship__workspace=member.workspace,operation=operation,actor=request.user).first()
        if existing:return redirect("relationship",workspace_id,existing.relationship_id)
    draft=request.session.get(SESSION)
    if not draft or draft["id"]!=str(operation) or draft["owner"]!=request.user.pk or draft["workspace"]!=str(workspace_id) or draft["expires"]<time.time():raise Http404
    link=link_for(member,draft["link"]);current=latest(link)
    try:
        if link.version!=draft["link_version"] or (current.version if current else 0)!=draft["version"] or bases(member,link)!=draft["bases"]:
            raise ReviewConflict("Recognition or endpoint changed. Prepare a fresh review.")
        data=draft["data"]
        if data["shared"] and not link.shared:raise ReviewConflict("The broad relationship must be shared first.")
        if request.method=="POST":
            if request.POST.get("action")=="cancel":request.session.pop(SESSION,None);return redirect("relationship",workspace_id,link.pk)
            if request.POST.get("action")!="confirm":raise Http404
            typ,_=RecognitionType.objects.get_or_create(workspace=member.workspace,normalized_name=data["type_name"].casefold(),defaults={"name":data["type_name"]})
            RecognitionRevision.objects.create(relationship=link,recognition_type=typ,shared=data["shared"],source=data["source"],version=draft["version"]+1,operation=operation,actor=request.user)
            request.session.pop(SESSION,None);return redirect("relationship",workspace_id,link.pk)
    except ReviewConflict as exc:return render(request,"connection_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    return render(request,"recognition_review.html",{"workspace":member.workspace,"link":link,"data":data,"current":current,
        "from_name":latest_record(member.workspace,link.from_person_id).name,"to_name":latest_record(member.workspace,link.to_person_id).name})
