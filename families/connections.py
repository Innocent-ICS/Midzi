"""R3: explicit relationship recording, bounded review and visibility."""
import time
import uuid
from datetime import date
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError,transaction
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .contribution_forms import choices_for,PARENT_ROLES
from .contributions import check_link,version_map,ReviewConflict,latest_record
from .forms import PlainLabels
from .models import Relationship,RelationshipContextRevision

SESSION="r3_connection_preview"
KINDS=[("adoption","Adoption"),("care","Care"),("union","Union period"),("recognized","Family-recognized relationship")]
DIRECTION=[("out","Anchor is parent / carer"),("in","Other person is parent / carer")]


class ConnectionForm(PlainLabels,forms.Form):
    anchor=forms.ChoiceField(label="First person",choices=())
    other=forms.ChoiceField(label="Second person",choices=())
    kind=forms.ChoiceField(label="Type of relationship",choices=KINDS)
    direction=forms.ChoiceField(label="Direction (adoption or care)",choices=DIRECTION,initial="out",required=False)
    parent_role=forms.ChoiceField(label="Reported role of adoptive parent",choices=PARENT_ROLES,required=False)
    adoption_origin=forms.ChoiceField(label="Reported adoption origin (private)",choices=[("", "Not recorded"),*Relationship._meta.get_field("adoption_origin").choices],required=False)
    care_kind=forms.ChoiceField(label="Reported type of care (private)",choices=[("", "Not applicable"),*Relationship._meta.get_field("care_kind").choices],required=False)
    union_kind=forms.ChoiceField(label="Union type",choices=[("", "Not applicable"),("marriage","Marriage"),("partnership","Other partnership")],required=False)
    start_year=forms.IntegerField(label="Start year (if known)",min_value=1,max_value=date.today().year,required=False)
    end_year=forms.IntegerField(label="End year (if known)",min_value=1,max_value=date.today().year,required=False)
    end_state=forms.ChoiceField(label="End status",choices=Relationship._meta.get_field("end_state").choices,initial="unknown",required=False)
    recognized_label=forms.CharField(label="Original family term (private)",max_length=120,required=False)
    recognition_scope=forms.CharField(label="Recognition scope (private)",max_length=300,required=False,widget=forms.Textarea(attrs={"rows":2}))
    source=forms.CharField(label="Original source (private)",max_length=300,required=False)
    private_context=forms.CharField(label="Reported details (private)",max_length=500,required=False,widget=forms.Textarea(attrs={"rows":2}))
    shared=forms.BooleanField(label="Share the broad relationship with family",required=False)
    basis_shared=forms.BooleanField(label="Also share adoptive parentage basis",required=False)
    period_shared=forms.BooleanField(label="Also share year-level period and end status",required=False)
    public_context=forms.CharField(label="Separate reviewed public description (optional)",max_length=300,required=False,widget=forms.Textarea(attrs={"rows":2}),help_text="Only use information safe for family members.")

    def __init__(self,*args,member,**kwargs):
        super().__init__(*args,**kwargs);options=[("", "Select a person"),*choices_for(member)]
        self.fields["anchor"].choices=self.fields["other"].choices=options

    def clean(self):
        d=super().clean();kind=d.get("kind")
        if not kind:return d
        if d.get("anchor")==d.get("other"):self.add_error("other","Choose two different people.")
        if kind in ("adoption","care") and not d.get("direction"):self.add_error("direction","Choose the direction explicitly.")
        if kind=="care" and not d.get("care_kind"):self.add_error("care_kind","Choose the reported care type.")
        if kind=="union" and not d.get("union_kind"):self.add_error("union_kind","Choose the union type explicitly.")
        if kind=="recognized":
            if not d.get("recognized_label"):self.add_error("recognized_label","Record the family’s own term.")
            if not d.get("recognition_scope"):self.add_error("recognition_scope","Describe the scope of the recognition.")
        if kind not in ("union","care"):
            d.update(start_year=None,end_year=None,end_state="unknown",period_shared=False)
        else:
            end=d.get("end_year");start=d.get("start_year");state=d.get("end_state") or "unknown"
            if end is not None and state!="ended":self.add_error("end_state","A recorded end year requires Ended.")
            if end is not None and start is not None and end<start:self.add_error("end_year","End cannot precede start.")
            d["end_state"]=state
        if kind!="adoption":d.update(adoption_origin="",parent_role="",basis_shared=False)
        else:d.update(adoption_origin=d.get("adoption_origin") or "unknown",parent_role=d.get("parent_role") or "unspecified")
        if kind!="care":d["care_kind"]=""
        if kind!="union":d["union_kind"]=""
        if kind!="recognized":d.update(recognized_label="",recognition_scope="")
        if not d.get("shared"):d.update(period_shared=False,basis_shared=False,public_context="")
        d["source"]=d.get("source") or "Unknown"
        return d


def typed(data):
    a,b=uuid.UUID(data["anchor"]),uuid.UUID(data["other"])
    kind=data["kind"]
    if kind in ("union","recognized"):
        a,b=sorted((a,b))
    elif data["direction"]=="in":
        a,b=b,a
    link_kind={"adoption":"parentage","care":"care","union":"partnership","recognized":"recognized"}[kind]
    period=(f"{data.get('start_year') or '?'}:{data.get('end_year') or '?'}:{data['end_state']}")
    key=("union:"+period) if kind=="union" else ("care:"+data["care_kind"]+":"+period) if kind=="care" else ""
    return {"from_person_id":a,"to_person_id":b,"kind":link_kind,"period_key":key,"basis":"adoptive" if kind=="adoption" else "",
            **{k:data[k] for k in ("parent_role","adoption_origin","care_kind","union_kind","start_year","end_year","end_state","recognized_label",
                                   "recognition_scope","private_context","source","shared","basis_shared","period_shared","public_context")}}


def check(member,data,excluding=None):
    values=typed(data)
    check_link(member.workspace,values["from_person_id"],values["to_person_id"],values["kind"],values["parent_role"],values["basis"],
        excluding=excluding,period_key=values["period_key"],start_year=values["start_year"],end_year=values["end_year"],end_state=values["end_state"])
    return version_map(member.workspace,{"anchor":data["anchor"],"existing":data["other"]})


def period_label(start,end,state):
    return f"{start if start is not None else 'Start year unknown'} – {end if end is not None else {'ongoing':'Ongoing','ended':'End year unknown (ended)','unknown':'End status unknown'}[state]}"


def preview_context(member,data,operation,error=None,editing=False):
    values=typed(data)
    first=latest_record(member.workspace,values["from_person_id"])
    second=latest_record(member.workspace,values["to_person_id"])
    kind=dict(KINDS)[data["kind"]]
    shared_type={"adoption":"Parentage","care":"Care","union":"Marriage" if data["union_kind"]=="marriage" else "Partnership","recognized":"Recognized relationship"}[data["kind"]]
    return {"workspace":member.workspace,"kind":kind,"shared_type":shared_type,"data":data,"first":first.name,"second":second.name,
            "period":period_label(data["start_year"],data["end_year"],data["end_state"]) if data["kind"] in ("union","care") else "",
            "operation":operation,"error":error,"editing":editing}


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    initial={"anchor":request.GET.get("anchor",""),"direction":"out","end_state":"unknown","parent_role":"unspecified"}
    form=ConnectionForm(request.POST if request.method=="POST" else None,member=member,initial=initial)
    if request.method=="POST" and form.is_valid():
        data=form.cleaned_data
        try:bases=check(member,data)
        except ReviewConflict as exc:
            form.add_error(None,str(exc))
            return render(request,"connection_form.html",{"workspace":member.workspace,"form":form},status=409)
        op=str(uuid.uuid4())
        request.session[SESSION]={"operation":op,"owner":request.user.pk,"workspace":str(workspace_id),"data":data,"bases":bases,"expires":time.time()+900}
        return redirect("connection-review",workspace_id,op)
    return render(request,"connection_form.html",{"workspace":member.workspace,"form":form},status=400 if request.method=="POST" else 200)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        revised=RelationshipContextRevision.objects.filter(relationship__workspace=member.workspace,operation=operation,actor=request.user).first()
        if revised:return redirect("relationship",workspace_id,revised.relationship_id)
        existing=Relationship.objects.filter(workspace=member.workspace,operation=operation,recorded_by=request.user).first()
        if existing:return redirect("relationship",workspace_id,existing.pk)
    draft=request.session.get(SESSION)
    if not draft or draft.get("operation")!=str(operation) or draft.get("owner")!=request.user.pk or draft.get("workspace")!=str(workspace_id) or draft.get("expires",0)<time.time():raise Http404
    data=draft["data"]
    try:
        editing=draft.get("editing")
        ctx=preview_context(member,data,operation,editing=editing)
        if request.method=="POST":
            if request.POST.get("action")=="cancel":
                request.session.pop(SESSION,None);return redirect(member.workspace)
            if request.POST.get("action")!="confirm":raise Http404
            target=None
            if editing:
                target=get_object_or_404(Relationship,workspace=member.workspace,pk=editing,archived_at=None,from_person__workspace=member.workspace,to_person__workspace=member.workspace)
                if target.version!=draft["version"]:raise ReviewConflict("The relationship changed. Prepare a fresh review.")
            if check(member,data,excluding=target.pk if target else None)!=draft["bases"]:raise ReviewConflict("An endpoint changed. Prepare a fresh relationship review.")
            try:
                with transaction.atomic():
                    if target:
                        values=typed(data)
                        fields=("adoption_origin","basis_shared","private_context","public_context") if data["kind"]=="adoption" else ("union_kind","period_key","start_year","end_year","end_state","period_shared","private_context","public_context")
                        before={k:getattr(target,k) for k in fields};after={k:values[k] for k in fields}
                        for k,v in after.items():setattr(target,k,v)
                        target.extended=True;target.version+=1
                        target.save(update_fields=[*fields,"extended","version"])
                        RelationshipContextRevision.objects.create(relationship=target,actor=request.user,operation=operation,version=target.version,before=before,after=after,source=data["source"])
                        link=target
                    else:
                        link=Relationship.objects.create(workspace=member.workspace,extended=True,operation=operation,recorded_by=request.user,**typed(data))
            except IntegrityError as exc:raise ReviewConflict("The relationship changed or already exists. Review again.") from exc
            request.session.pop(SESSION,None)
            return redirect("relationship",workspace_id,link.pk)
    except ReviewConflict as exc:
        return render(request,"connection_conflict.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    return render(request,"connection_review.html",ctx)

class ContextForm(PlainLabels,forms.Form):
    adoption_origin=ConnectionForm.base_fields["adoption_origin"]
    basis_shared=ConnectionForm.base_fields["basis_shared"]
    union_kind=ConnectionForm.base_fields["union_kind"]
    start_year=ConnectionForm.base_fields["start_year"]
    end_year=ConnectionForm.base_fields["end_year"]
    end_state=ConnectionForm.base_fields["end_state"]
    period_shared=ConnectionForm.base_fields["period_shared"]
    private_context=ConnectionForm.base_fields["private_context"]
    source=ConnectionForm.base_fields["source"]
    public_context=ConnectionForm.base_fields["public_context"]

    def __init__(self,*args,link,**kwargs):
        super().__init__(*args,**kwargs)
        self.link=link
        if link.kind=="parentage":
            for k in ("union_kind","start_year","end_year","end_state","period_shared"):self.fields.pop(k)
        else:
            self.fields.pop("adoption_origin");self.fields.pop("basis_shared")
            self.fields["union_kind"].required=True
        if not link.shared:
            for k in ("basis_shared","period_shared","public_context"):self.fields.pop(k,None)

    def clean(self):
        data=super().clean()
        if self.link.kind=="partnership":
            start,end,state=data.get("start_year"),data.get("end_year"),data.get("end_state") or "unknown"
            if end is not None and state!="ended":self.add_error("end_state","Select Ended for a recorded end year.")
            if end is not None and start is not None and end<start:self.add_error("end_year","End cannot precede start.")
        return data


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def amend(request,workspace_id,relationship_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    link=get_object_or_404(Relationship,workspace=member.workspace,pk=relationship_id,archived_at=None,
                           from_person__archived_at=None,to_person__archived_at=None,from_person__workspace=member.workspace,to_person__workspace=member.workspace)
    if not (link.kind=="partnership" or (link.kind=="parentage" and link.basis=="adoptive")):raise Http404
    kind="adoption" if link.kind=="parentage" else "union"
    initial={k:getattr(link,k) for k in ("adoption_origin","basis_shared","union_kind","start_year","end_year","end_state","period_shared","private_context","public_context")}
    form=ContextForm(request.POST if request.method=="POST" else None,link=link,initial=initial)
    if request.method=="POST" and form.is_valid():
        c=form.cleaned_data
        data={"anchor":str(link.from_person_id),"other":str(link.to_person_id),"kind":kind,"direction":"out",
              "parent_role":link.parent_role if kind=="adoption" else "","adoption_origin":c.get("adoption_origin") or "unknown" if kind=="adoption" else "",
              "care_kind":"","union_kind":c.get("union_kind",""),"start_year":c.get("start_year"),"end_year":c.get("end_year"),
              "end_state":c.get("end_state") or "unknown","recognized_label":"","recognition_scope":"","private_context":c["private_context"],
              "source":c["source"] or "Unknown","shared":link.shared,"basis_shared":c.get("basis_shared",False),
              "period_shared":c.get("period_shared",False),"public_context":c.get("public_context","")}
        try:bases=check(member,data,excluding=link.pk)
        except ReviewConflict as exc:
            form.add_error(None,str(exc))
            return render(request,"connection_form.html",{"workspace":member.workspace,"form":form,"editing":True},status=409)
        op=str(uuid.uuid4())
        request.session[SESSION]={"operation":op,"owner":request.user.pk,"workspace":str(workspace_id),"editing":str(link.pk),"version":link.version,"data":data,"bases":bases,"expires":time.time()+900}
        return redirect("connection-review",workspace_id,op)
    return render(request,"connection_form.html",{"workspace":member.workspace,"form":form,"editing":True},status=400 if request.method=="POST" else 200)
