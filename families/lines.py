"""Reviewed family-head designations and explicit parent-role/basis disclosure."""
import time,uuid
from datetime import date
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods,require_GET
from .access import membership_for
from .contribution_forms import choices_for
from .contributions import latest_record,version_map,ReviewConflict
from .forms import PlainLabels
from .models import HeadDesignation,Relationship,RelationshipContextRevision

SESSION="r3_line_review"

def heads_for(member,archived=False,*,historical=True):
    q=HeadDesignation.objects.filter(workspace=member.workspace,person__workspace=member.workspace)
    if not archived:q=q.filter(archived_at=None,person__archived_at=None)
    if not member.is_steward:q=q.filter(shared=True).defer("source","recorded_by","origin_actor","operation","archive_operation","archive_reason","archived_by","origin_archived_actor","created_at")
    if historical and not archived:
        from .historical import filter_records
        q=filter_records(member,q,"heads")
    return q

def period_label(start,end):
    if start is None and end is None:return "Dates not recorded"
    return f"{start or 'Start unknown'} – {end or 'End unknown'}"

class HeadForm(PlainLabels,forms.Form):
    person=forms.ChoiceField(label="Designated family head",choices=())
    start_year=forms.IntegerField(label="Start year (if known)",min_value=1,max_value=date.today().year,required=False)
    end_year=forms.IntegerField(label="End year (if known)",min_value=1,max_value=date.today().year,required=False)
    source=forms.CharField(label="Source or reason (private)",max_length=300)
    shared=forms.BooleanField(label="Share designation and recorded years with family",required=False)
    def __init__(self,*args,member,**kwargs):
        super().__init__(*args,**kwargs);self.fields["person"].choices=[("", "Choose a person"),*choices_for(member)]
    def clean(self):
        d=super().clean()
        if d.get("start_year") and d.get("end_year") and d["end_year"]<d["start_year"]:self.add_error("end_year","End cannot precede start.")
        return d

class DisclosureForm(PlainLabels,forms.Form):
    role_shared=forms.BooleanField(label="Share the recorded parent role",required=False)
    basis_shared=forms.BooleanField(label="Share the recorded parentage basis",required=False)
    source=forms.CharField(label="Review reason (private, optional)",max_length=300,required=False)

class ArchiveHeadForm(PlainLabels,forms.Form):
    source=forms.CharField(label="Reason (private)",max_length=300)

def stash(request,member,kind,data,bases,target=None,version=None):
    op=str(uuid.uuid4())
    request.session[SESSION]={"id":op,"owner":request.user.pk,"workspace":str(member.workspace_id),"kind":kind,
        "data":data,"bases":bases,"target":str(target) if target else None,"version":version,"expires":time.time()+900}
    return redirect("line-review",member.workspace_id,op)

def link_for(member,ident):
    return get_object_or_404(Relationship,workspace=member.workspace,pk=ident,kind="parentage",shared=True,archived_at=None,
        from_person__workspace=member.workspace,to_person__workspace=member.workspace,from_person__archived_at=None,to_person__archived_at=None)

def link_bases(member,link):
    return version_map(member.workspace,{"anchor":str(link.from_person_id),"existing":str(link.to_person_id)})

def head_bases(member,person):
    return version_map(member.workspace,{"anchor":str(person)})

def check_head(member,data):
    bases=head_bases(member,data["person"])
    if heads_for(member,archived=True).filter(person_id=data["person"],start_year=data["start_year"],end_year=data["end_year"],archived_at=None).exists():
        raise ReviewConflict("This designation already exists. Inspect the recorded designation.")
    return bases

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def head_new(request,workspace_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    form=HeadForm(request.POST if request.method=="POST" else None,member=member)
    if request.method=="POST" and form.is_valid():
        try:return stash(request,member,"head",form.cleaned_data,check_head(member,form.cleaned_data))
        except ReviewConflict as exc:form.add_error(None,str(exc))
    return render(request,"line_form.html",{"workspace":member.workspace,"form":form,"title":"Designate a family head",
        "intro":"Record the family’s recognition, not a new descent link. Dates are optional."},status=400 if request.method=="POST" else 200)

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def disclosure(request,workspace_id,relationship_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    link=link_for(member,relationship_id)
    form=DisclosureForm(request.POST if request.method=="POST" else None,initial={"role_shared":link.role_shared,"basis_shared":link.basis_shared})
    if request.method=="POST" and form.is_valid():
        return stash(request,member,"disclosure",form.cleaned_data,link_bases(member,link),link.pk,link.version)
    return render(request,"line_form.html",{"workspace":member.workspace,"form":form,"title":"Review lineage visibility",
        "intro":f"Recorded role: {link.parent_role or 'Unspecified'}. Recorded basis: {link.basis or 'Unspecified'}. Original evidence stays private."},status=400 if request.method=="POST" else 200)

@login_required
@require_GET
def head_detail(request,workspace_id,head_id):
    member=membership_for(request,workspace_id)
    head=get_object_or_404(heads_for(member,archived=member.is_steward),pk=head_id)
    from .navigation import safe_profiles,public_person,return_context
    from .historical import evidence_state
    row=safe_profiles(member).filter(person_id=head.person_id).first()
    if not row:raise Http404
    return render(request,"head_detail.html",{"workspace":member.workspace,"member":member,"head":head,"person":public_person(row),"period":period_label(head.start_year,head.end_year),**evidence_state(member,request.GET,"heads",head.pk),**return_context(member,request.GET)})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def head_archive(request,workspace_id,head_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    head=get_object_or_404(heads_for(member),pk=head_id)
    form=ArchiveHeadForm(request.POST if request.method=="POST" else None)
    if request.method=="POST" and form.is_valid():
        return stash(request,member,"archive",form.cleaned_data,head_bases(member,head.person_id),head.pk)
    return render(request,"line_form.html",{"workspace":member.workspace,"form":form,"title":"Archive designation",
        "intro":"The source and previous designation stay in steward history. No person or family relationship is removed."},status=400 if request.method=="POST" else 200)

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        existing=HeadDesignation.objects.filter(workspace=member.workspace,operation=operation,recorded_by=request.user).first() or HeadDesignation.objects.filter(workspace=member.workspace,archive_operation=operation,archived_by=request.user).first()
        if existing:return redirect("head-detail",workspace_id,existing.pk)
        revision=RelationshipContextRevision.objects.filter(relationship__workspace=member.workspace,operation=operation,actor=request.user).first()
        if revision:return redirect("relationship",workspace_id,revision.relationship_id)
    draft=request.session.get(SESSION)
    if not draft or draft["id"]!=str(operation) or draft["workspace"]!=str(workspace_id) or draft["owner"]!=request.user.pk or draft["expires"]<time.time():raise Http404
    data=draft["data"];kind=draft["kind"]
    try:
        if kind=="head":
            bases=check_head(member,data);person=latest_record(member.workspace,data["person"])
            title="Review family head";summary=f"{person.name} · {period_label(data['start_year'],data['end_year'])}"
            visibility="Shared designation and recorded years" if data["shared"] else "Stewards only"
        elif kind=="disclosure":
            link=link_for(member,draft["target"]);bases=link_bases(member,link)
            if link.version!=draft["version"]:raise ReviewConflict("The relationship changed. Prepare a fresh review.")
            title="Review lineage visibility";summary=f"{latest_record(member.workspace,link.from_person_id).name} → {latest_record(member.workspace,link.to_person_id).name}"
            visibility=f"Role: {link.parent_role or 'Unspecified'}" if data["role_shared"] else "Role stays private"
            visibility+=" · "+(f"Basis: {link.basis or 'Unspecified'}" if data["basis_shared"] else "Basis stays private")
        else:
            head=get_object_or_404(heads_for(member,archived=True),pk=draft["target"])
            if head.archived_at:raise ReviewConflict("The designation was already archived.")
            bases=head_bases(member,head.person_id);title="Review archival"
            summary=f"{latest_record(member.workspace,head.person_id).name} · {period_label(head.start_year,head.end_year)}"
            visibility="Remove from family-head views; preserve private history."
        if bases!=draft["bases"]:raise ReviewConflict("A person changed. Prepare a fresh review.")
        if request.method=="POST":
            if request.POST.get("action")=="cancel":request.session.pop(SESSION,None);return redirect(member.workspace)
            if request.POST.get("action")!="confirm":raise Http404
            if kind=="head":
                head=HeadDesignation.objects.create(workspace=member.workspace,person_id=data["person"],recorded_by=request.user,operation=operation,**{k:data[k] for k in ("start_year","end_year","source","shared")})
                result=redirect("head-detail",workspace_id,head.pk)
            elif kind=="disclosure":
                fields=("role_shared","basis_shared");before={k:getattr(link,k) for k in fields};after={k:data[k] for k in fields}
                for k,v in after.items():setattr(link,k,v)
                link.extended=True;link.version+=1;link.save(update_fields=[*fields,"extended","version"])
                RelationshipContextRevision.objects.create(relationship=link,actor=request.user,operation=operation,version=link.version,before=before,after=after,source=data["source"] or "Lineage visibility review")
                result=redirect("relationship",workspace_id,link.pk)
            else:
                head.archived_at=timezone.now();head.archived_by=request.user;head.archive_operation=operation;head.archive_reason=data["source"]
                head.save(update_fields=["archived_at","archived_by","archive_operation","archive_reason"])
                result=redirect("head-detail",workspace_id,head.pk)
            request.session.pop(SESSION,None);return result
    except ReviewConflict as exc:
        return render(request,"connection_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    return render(request,"line_review.html",{"workspace":member.workspace,"title":title,"summary":summary,"visibility":visibility,"source":data["source"]})
