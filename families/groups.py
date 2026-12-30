"""Review and confirm exact joins; each family retains its own recipe and identity."""
import hashlib,json,time,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import OuterRef,Subquery
from django.http import Http404
from django.shortcuts import redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .forms import PlainLabels
from .models import FamilyGroup,FamilyGroupRevision
from .selections import visible_revisions
from .term_scope import edition_for,edition_options
from .group_engine import normalize_families,normalize_joins,evaluate,token,MAX_FAMILIES,MAX_JOINS

SESSION="family_group_review"
PAGE_SIZE=30

def latest_groups(member):
    latest=FamilyGroupRevision.objects.filter(group_id=OuterRef("group_id")).order_by("-version").values("version")[:1]
    rows=FamilyGroupRevision.objects.filter(group__workspace=member.workspace,version=Subquery(latest)).select_related("group")
    if not member.is_steward:rows=rows.filter(shared=True).defer("source","actor","origin_actor","operation")
    return rows

def visible_groups(member):
    return latest_groups(member).filter(archived=False)

def find_group(member,ident):
    try:ident=uuid.UUID(str(ident))
    except (ValueError,TypeError,AttributeError):return None
    return visible_groups(member).filter(group_id=ident).first()

def result_for(member,revision):
    return evaluate(member,revision.recipe["families"],revision.recipe["joins"],shared=revision.shared)

def signature(result):
    # Join choice changes the view but not the available membership/eligibility evidence.
    payload={"families":result["families"],"members":[{k:v for k,v in m.items() if k!="join_person"} for m in result["members"]],
        "candidates":result["candidates"],"edges":[{k:v for k,v in e.items() if k not in ("selected_join","additional_cross_link")} for e in result["edges"]],
        "family_edges":{k:[e["id"] for e in v["edges"]] for k,v in result["family_scopes"].items()},"partial":result["partial"],"missing":result["missing"]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,default=str,separators=(",",":")).encode()).hexdigest()

class GroupForm(PlainLabels,forms.Form):
    name=forms.CharField(label="Combined family name",max_length=100)
    families=forms.MultipleChoiceField(label="Saved families",choices=(),widget=forms.SelectMultiple(attrs={"size":6}))
    shared=forms.BooleanField(label="Share this combined view with relatives",required=False)
    source=forms.CharField(label="Reason (private)",max_length=300,widget=forms.Textarea(attrs={"rows":2}))
    version=forms.IntegerField(min_value=1,required=False,widget=forms.HiddenInput)
    def __init__(self,*args,member,**kwargs):
        super().__init__(*args,**kwargs)
        self.options={str(r.selection_id):r for r in visible_revisions(member).order_by("name","selection_id")}
        self.fields["families"].choices=[(pk,f'{r.name} · {"Shared" if r.shared else "Private"} · v{r.version} · {pk[:8]}') for pk,r in self.options.items()]
    def clean(self):
        d=super().clean()
        if self.errors:return d
        try:d["families"]=normalize_families(d["families"])
        except ValueError as exc:self.add_error("families",str(exc));return d
        if d["shared"] and any(not self.options[k].shared for k in d["families"]):
            self.add_error("families","A shared combined view can contain only shared saved families.")
        return d

@login_required
@require_GET
def index(request,workspace_id):
    member=membership_for(request,workspace_id)
    page=Paginator(visible_groups(member).order_by("name","group_id"),PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request,"groups.html",{"workspace":member.workspace,"member":member,"page":page,"archived":latest_groups(member).filter(archived=True).order_by("name")[:100] if member.is_steward else []})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,group_id=None):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    current=find_group(member,group_id) if group_id else None
    if group_id and not current:raise Http404
    initial={}
    if current:initial={"name":current.name,"families":current.recipe["families"],"shared":current.shared,"source":current.source,"version":current.version}
    saved=request.session.get(SESSION)
    if saved and request.GET.get("review")==saved["id"] and saved["workspace"]==str(workspace_id) and saved["owner"]==request.user.pk and saved["group"]==(str(group_id) if group_id else None) and saved["expires"]>=time.time():
        initial={**{k:saved[k] for k in ("name","families","source","shared")},"version":current.version if current else None}
    form=GroupForm(request.POST if request.method=="POST" else None,member=member,initial=initial)
    status=200
    if request.method=="POST":
        status=400
        if form.is_valid():
            data=form.cleaned_data
            if current and data.get("version")!=current.version:
                form.add_error(None,"The combined view changed. Reopen it before review.");status=409
            else:
                result=evaluate(member,data["families"],[],shared=data["shared"])
                op=str(uuid.uuid4())
                previous=[j for j in current.recipe["joins"] if j["a"] in data["families"] and j["b"] in data["families"]] if current else []
                request.session[SESSION]={"id":op,"workspace":str(workspace_id),"owner":request.user.pk,"group":str(group_id) if group_id else None,
                    "version":current.version if current else 0,"name":data["name"],"families":data["families"],"source":data["source"],"shared":data["shared"],
                    "editions":{k:v for k,v in current.recipe.get("editions",{}).items() if k in data["families"]} if current else {},
                    "joins":previous,"signature":signature(result),"previewed":False,"expires":time.time()+900}
                return redirect("group-review",workspace_id,op)
    return render(request,"group_form.html",{"workspace":member.workspace,"form":form,"current":current},status=status)

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        complete=FamilyGroupRevision.objects.filter(group__workspace=member.workspace,operation=operation,actor=request.user).first()
        if complete:return redirect("group-detail",workspace_id,complete.group_id)
    d=request.session.get(SESSION)
    if not d or d["id"]!=str(operation) or d["workspace"]!=str(workspace_id) or d["owner"]!=request.user.pk or d["expires"]<time.time():raise Http404
    current=find_group(member,d["group"]) if d["group"] else None
    result=evaluate(member,d["families"],d["joins"],shared=d["shared"])
    conflict=(current.version if current else 0)!=d["version"] or (d["group"] and not current) or signature(result)!=d["signature"]
    error=None;status=200
    if conflict:error="The family scopes or recorded evidence changed. Prepare a fresh review.";status=409
    elif result["partial"] or result["missing"]:error="One or more selected families are unavailable or incomplete. Refine the selection."
    if request.method=="POST":
        action=request.POST.get("action")
        if action=="cancel":
            request.session.pop(SESSION,None)
            return redirect("group-edit",workspace_id,current.group_id) if current else redirect("group-new",workspace_id)
        if action=="preview" and not error:
            try:
                joins=normalize_joins(request.POST.getlist("joins"),d["families"])
                available={c["token"] for c in result["candidates"]}
                if any(token(j) not in available for j in joins):raise ValueError("Choose only the exact eligible joins shown.")
                editions={}
                for family in d["families"]:
                    value=request.POST.get("edition_"+family,"")
                    if value:
                        edition=edition_for(member,value)
                        if not edition:raise ValueError("Choose an available vocabulary edition.")
                        editions[family]=str(edition.pk)
                if any(k.startswith("edition_") and k[8:] not in d["families"] for k in request.POST):raise ValueError("Choose editions only for selected families.")
            except ValueError as exc:error=str(exc);status=400
            else:
                result=evaluate(member,d["families"],joins,shared=d["shared"])
                if signature(result)!=d["signature"]:
                    error="The family scopes or recorded evidence changed. Prepare a fresh review.";status=409
                else:
                    d["joins"]=joins;d["editions"]=editions;d["previewed"]=True;request.session[SESSION]=d
        elif action=="confirm":
            if not error and (not d["previewed"] or not result["connected"]):
                error="Preview a connected set of explicit joins before confirming.";status=409
            if not error and any(not edition_for(member,v) for v in d.get("editions",{}).values()):
                error="A chosen vocabulary edition is unavailable. Review again."
            if not error:
                group=current.group if current else FamilyGroup.objects.create(workspace=member.workspace)
                FamilyGroupRevision.objects.create(group=group,version=d["version"]+1,name=d["name"],shared=d["shared"],source=d["source"],actor=request.user,operation=operation,
                    recipe={"families":d["families"],"joins":d["joins"],"family_versions":{f["id"]:f["version"] for f in result["families"]},"editions":d.get("editions",{})})
                request.session.pop(SESSION,None)
                return redirect("group-detail",workspace_id,group.pk)
            status=409
        elif action!="preview":raise Http404
    selected={token(j) for j in d["joins"]}
    candidates=[{**c,"selected":c["token"] in selected} for c in result["candidates"]]
    options=edition_options(member)
    pinned=d.get("editions",{})
    for f in result["families"]:
        e=edition_for(member,pinned.get(f["id"]))
        if e and e not in options:options.append(e)
        f["edition_id"]=str(e.pk) if e else ""
        f["edition"]=e
    context={"edition_options":options,"workspace":member.workspace,"draft":d,"current":current,"result":result,"candidates":candidates,
        "operation":operation,"page":Paginator(result["members"],PAGE_SIZE).get_page(request.GET.get("page")),"error":error,"conflict":conflict,
        "can_confirm":bool(d["previewed"] and result["connected"] and not error)}
    return render(request,"group_review.html",context,status=status)

@login_required
@require_GET
def detail(request,workspace_id,group_id):
    member=membership_for(request,workspace_id)
    current=find_group(member,group_id)
    if not current and member.is_steward:
        current=latest_groups(member).filter(group_id=group_id,archived=True).first()
        if current:
            return render(request,"group_archived.html",{"workspace":member.workspace,"current":current,"history":current.group.revisions.select_related("actor").order_by("-version")[:100]})
    if not current:raise Http404
    from .historical import saved_scope_state,parse_history,view_member,read_issue,HistoryLimit
    state=saved_scope_state(member,request.GET,"group",group_id)
    if parse_history(request.GET)[1]:return read_issue(request,member,state,current.name,invalid=True)
    viewer=view_member(member,state)
    try:return _detail(request,viewer,current,state)
    except HistoryLimit:return read_issue(request,member,state,current.name,limit=True)


def _detail(request,member,current,state):
    from .historical import controls_context
    from urllib.parse import urlencode
    result=result_for(member,current)
    for f in result["families"]:f["edition"]=edition_for(member,current.recipe.get("editions",{}).get(f["id"]))
    page=Paginator(result["members"],PAGE_SIZE).get_page(request.GET.get("page"))
    links=Paginator(result["additional_links"],PAGE_SIZE).get_page(request.GET.get("links_page"))
    history=current.group.revisions.select_related("actor").order_by("-version")[:100] if member.is_steward else []
    return render(request,"group_detail.html",{"workspace":member.workspace,"member":member,"current":current,"result":result,"page":page,"links_page":links,"history":history,"state":state,"detail_query":urlencode(state),**controls_context({**state,"page":page.number,"links_page":links.number})})


UNGROUP_SESSION="family_group_ungroup"

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def ungroup(request,workspace_id,group_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        try:operation=uuid.UUID(request.POST.get("operation",""))
        except ValueError:raise Http404
        if FamilyGroupRevision.objects.filter(group__workspace=member.workspace,group_id=group_id,operation=operation,actor=request.user,archived=True).exists():
            return redirect("group-detail",workspace_id,group_id)
    current=find_group(member,group_id)
    if not current:raise Http404
    error=None;status=200
    if request.method=="GET":
        operation=uuid.uuid4()
        request.session[UNGROUP_SESSION]={"id":str(operation),"group":str(group_id),"workspace":str(workspace_id),"owner":request.user.pk,"version":current.version,"expires":time.time()+900}
    else:
        d=request.session.get(UNGROUP_SESSION,{})
        if d.get("id")!=str(operation) or d.get("group")!=str(group_id) or d.get("workspace")!=str(workspace_id) or d.get("owner")!=request.user.pk or d.get("expires",0)<time.time():raise Http404
        if d["version"]!=current.version or request.POST.get("version")!=str(current.version):
            error="The combined view changed. Open a fresh ungroup review.";status=409
        elif request.POST.get("action")!="confirm":raise Http404
        else:
            source=request.POST.get("source","").strip()
            if not source or len(source)>300:error="Enter a brief review reason.";status=400
            else:
                FamilyGroupRevision.objects.create(group=current.group,version=current.version+1,name=current.name,recipe=current.recipe,shared=False,archived=True,
                    source=source,actor=request.user,operation=operation)
                request.session.pop(UNGROUP_SESSION,None)
                return redirect("group-detail",workspace_id,group_id)
    return render(request,"group_ungroup.html",{"workspace":member.workspace,"current":current,"operation":operation,"error":error,"result":result_for(member,current)},status=status)
