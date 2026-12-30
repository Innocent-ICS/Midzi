"""Review-first named family selection revisions and current permitted projections."""
import hashlib,json,time,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import OuterRef,Subquery
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .forms import PlainLabels
from .models import FamilySelection,FamilySelectionRevision
from .navigation import public_person,safe_profiles,MAX_NODES,MAX_EDGES
from .lines import heads_for,period_label
from .selection_engine import DIRECTIONS,DEPTHS,BASES,ROLES,ORIGINS,normalize,evaluate,trace
from .publications import shared_member

SESSION="family_selection_review"
PAGE_SIZE=30

def visible_revisions(member):
    latest=FamilySelectionRevision.objects.filter(selection_id=OuterRef("selection_id")).order_by("-version").values("version")[:1]
    rows=FamilySelectionRevision.objects.filter(selection__workspace=member.workspace,version=Subquery(latest)).select_related("selection")
    if not member.is_steward:rows=rows.filter(shared=True).defer("source","actor","origin_actor","operation")
    return rows

def find_revision(member,ident):
    try:ident=uuid.UUID(str(ident))
    except (ValueError,TypeError,AttributeError):return None
    return visible_revisions(member).filter(selection_id=ident).first()

def result_for(member,revision):
    return evaluate(shared_member(member) if revision.shared else member,revision.recipe)

def policy_summary(recipe,result):
    names={str(k):v["name"] for k,v in result["names"].items()}
    return {"root":names.get(recipe["root"],"Unavailable" if recipe["root"] else "Manual family"),
        "direction":dict(DIRECTIONS)[recipe["direction"]],"depth":"All reachable (bounded)" if recipe["depth"] is None else recipe["depth"],
        "bases":", ".join(dict(BASES)[k] for k in recipe["bases"]),"role":dict(ROLES)[recipe["role"]],
        "origins":", ".join(dict(ORIGINS)[k] for k in recipe["origins"]),"care":recipe["care"],"partners":recipe["partners"],
        "includes":[names.get(k,"Unavailable") for k in recipe["includes"]],"excludes":[names.get(k,"Unavailable") for k in recipe["excludes"]]}

def signature(result):
    value={k:result[k] for k in ("members","edges","limited","unavailable","missing_explicit")}
    value["witnesses"]={d:{str(k):v for k,v in rows.items()} for d,rows in result["walks"].items()}
    return hashlib.sha256(json.dumps(value,sort_keys=True,default=str,separators=(",",":")).encode()).hexdigest()

class SelectionForm(PlainLabels,forms.Form):
    name=forms.CharField(label="Family name",max_length=100)
    root=forms.ChoiceField(label="Root person",choices=(),required=False)
    head=forms.ChoiceField(label="Or choose a designated head as root",choices=(),required=False)
    direction=forms.ChoiceField(label="Direction",choices=DIRECTIONS)
    depth=forms.ChoiceField(label="Generation depth",choices=DEPTHS)
    bases=forms.MultipleChoiceField(label="Eligible parentage bases",choices=BASES,widget=forms.CheckboxSelectMultiple)
    role=forms.ChoiceField(label="Parent role",choices=ROLES,required=False)
    origins=forms.MultipleChoiceField(label="Reported adoption origins",choices=ORIGINS,widget=forms.CheckboxSelectMultiple)
    care=forms.BooleanField(label="Include directed care",required=False)
    partners=forms.BooleanField(label="Include one-hop partners",required=False)
    includes=forms.MultipleChoiceField(label="Explicit inclusions (optional)",choices=(),required=False,widget=forms.SelectMultiple(attrs={"size":5}))
    excludes=forms.MultipleChoiceField(label="Explicit exclusions (optional)",choices=(),required=False,widget=forms.SelectMultiple(attrs={"size":5}))
    shared=forms.BooleanField(label="Share this family selection with relatives",required=False)
    source=forms.CharField(label="Reason (private)",max_length=300,widget=forms.Textarea(attrs={"rows":2}))
    version=forms.IntegerField(min_value=1,widget=forms.HiddenInput,required=False)
    def __init__(self,*args,member,**kwargs):
        super().__init__(*args,**kwargs);self.member=member
        people=list(map(public_person,safe_profiles(member).order_by("name","person_id")))
        names={p["id"]:p for p in people}
        choices=[(str(p["id"]),p["name"]+" · "+p["reference"]) for p in people]
        self.fields["root"].choices=[("","Choose a person"),*choices]
        self.fields["includes"].choices=self.fields["excludes"].choices=choices
        self.heads={str(h.pk):h for h in heads_for(member).order_by("start_year","pk")[:200] if h.person_id in names}
        self.fields["head"].choices=[("","No designated head"),*((k,names[h.person_id]["name"]+" · "+period_label(h.start_year,h.end_year)) for k,h in self.heads.items())]
    def clean(self):
        d=super().clean()
        if self.errors:return d
        head=self.heads.get(d.get("head"))
        root=d["root"]
        if head:
            if root and root!=str(head.person_id):self.add_error("root","Choose the root person or the designated head, not different people.")
            root=str(head.person_id)
        if d["direction"]=="manual" and (root or head):
            self.add_error("root","Clear the root for a manual family.")
        elif d["direction"]!="manual" and not root:self.add_error("root","Choose a root person or designated head.")
        if self.errors:return d
        try:d["recipe"]=normalize({"root":root or None,"direction":d["direction"],"depth":None if d["depth"]=="all" else int(d["depth"]),
            "bases":d["bases"],"role":d["role"],"origins":d["origins"],"care":d["care"],"partners":d["partners"],"includes":d["includes"],"excludes":d["excludes"]})
        except (TypeError,ValueError) as e:self.add_error(None,str(e))
        return d

@login_required
@require_GET
def index(request,workspace_id):
    member=membership_for(request,workspace_id)
    page=Paginator(visible_revisions(member).order_by("name","selection_id"),PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request,"selections.html",{"workspace":member.workspace,"member":member,"page":page})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def prepare(request,workspace_id,selection_id=None):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    current=find_revision(member,selection_id) if selection_id else None
    if selection_id and not current:raise Http404
    initial={"direction":"descendants","depth":"2","bases":["all"],"origins":["all"]}
    if current:
        initial={**current.recipe,"depth":"all" if current.recipe["depth"] is None else str(current.recipe["depth"]),
            "name":current.name,"source":current.source,"shared":current.shared,"version":current.version}
    saved=request.session.get(SESSION)
    if saved and request.GET.get("review")==saved["id"] and saved["workspace"]==str(workspace_id) and saved["owner"]==request.user.pk and saved["selection"]==(str(selection_id) if selection_id else None) and saved["expires"]>=time.time():
        initial={**saved["recipe"],"depth":"all" if saved["recipe"]["depth"] is None else str(saved["recipe"]["depth"]),
            "name":saved["name"],"source":saved["source"],"shared":saved["shared"],"version":current.version if current else None}
    elif request.GET.get("root") and not current:initial["root"]=request.GET["root"]
    form=SelectionForm(request.POST if request.method=="POST" else None,member=member,initial=initial)
    status=200
    if request.method=="POST":
        status=400
        if form.is_valid():
            d=form.cleaned_data
            if current and d.get("version")!=current.version:
                form.add_error(None,"The family selection changed. Reopen it before reviewing.");status=409
            else:
                result=evaluate(shared_member(member) if d["shared"] else member,d["recipe"])
                op=str(uuid.uuid4())
                request.session[SESSION]={"id":op,"workspace":str(workspace_id),"owner":request.user.pk,
                    "selection":str(selection_id) if selection_id else None,"version":current.version if current else 0,
                    "name":d["name"],"recipe":d["recipe"],"shared":d["shared"],"source":d["source"],"head":d["head"],"signature":signature(result),"expires":time.time()+900}
                return redirect("selection-review",workspace_id,op)
    return render(request,"selection_form.html",{"workspace":member.workspace,"form":form,"current":current},status=status)

@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def review(request,workspace_id,operation):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="POST":
        existing=FamilySelectionRevision.objects.filter(selection__workspace=member.workspace,operation=operation,actor=request.user).first()
        if existing:return redirect("selection-detail",workspace_id,existing.selection_id)
    d=request.session.get(SESSION)
    if not d or d["id"]!=str(operation) or d["workspace"]!=str(workspace_id) or d["owner"]!=request.user.pk or d["expires"]<time.time():raise Http404
    current=find_revision(member,d["selection"]) if d["selection"] else None
    result=evaluate(shared_member(member) if d["shared"] else member,d["recipe"])
    conflict=(current.version if current else 0)!=d["version"] or (d["selection"] and not current)
    if d["head"] and not heads_for(member).filter(pk=d["head"],person_id=d["recipe"]["root"]).exists():conflict=True
    if signature(result)!=d["signature"]:conflict=True
    # Paginate normal display, but confirm the exact computed result signature.
    page=Paginator(result["members"],PAGE_SIZE).get_page(request.GET.get("page"))
    context={"workspace":member.workspace,"draft":d,"current":current,"result":result,"page":page,"operation":operation,"policy":policy_summary(d["recipe"],result)}
    if conflict:context["error"]="The selection or recorded evidence changed. Prepare a fresh review."
    elif result["limited"] or result["unavailable"] or result["missing_explicit"]:
        context["error"]="The preview is incomplete or a selected record is unavailable. Refine the recipe before saving."
    if request.method=="POST":
        if request.POST.get("action")=="cancel":
            request.session.pop(SESSION,None)
            return redirect("selection-edit",workspace_id,current.selection_id) if current else redirect("selection-new",workspace_id)
        if request.POST.get("action")!="confirm":raise Http404
        if context.get("error"):return render(request,"selection_review.html",context,status=409)
        selection=current.selection if current else FamilySelection.objects.create(workspace=member.workspace)
        FamilySelectionRevision.objects.create(selection=selection,version=d["version"]+1,name=d["name"],recipe=d["recipe"],shared=d["shared"],
            source=d["source"],actor=request.user,operation=operation)
        request.session.pop(SESSION,None)
        return redirect("selection-detail",workspace_id,selection.pk)
    return render(request,"selection_review.html",context,status=409 if conflict else 200)

@login_required
@require_GET
def detail(request,workspace_id,selection_id):
    member=membership_for(request,workspace_id)
    current=find_revision(member,selection_id)
    if not current:raise Http404
    from .historical import saved_scope_state,parse_history,view_member,read_issue,HistoryLimit
    state=saved_scope_state(member,request.GET,"selection",selection_id)
    if parse_history(request.GET)[1]:return read_issue(request,member,state,current.name,invalid=True)
    viewer=view_member(member,state)
    try:return _detail(request,viewer,current,state)
    except HistoryLimit:return read_issue(request,member,state,current.name,limit=True)


def _detail(request,member,current,state):
    from .historical import controls_context
    from urllib.parse import urlencode
    result=result_for(member,current)
    page=Paginator(result["members"],PAGE_SIZE).get_page(request.GET.get("page"))
    witness=[]
    try:
        if request.GET.get("trace"):witness=trace(result,uuid.UUID(request.GET["trace"]))
    except ValueError:pass
    history=current.selection.revisions.select_related("actor").order_by("-version")[:100] if member.is_steward else []
    ids={str(m["person"]["id"]) for m in result["members"]}
    focus_id=state.get("focus") or (current.recipe["root"] if current.recipe["root"] and ("year" in state or current.recipe["root"] in ids) else str(result["members"][0]["person"]["id"]) if result["members"] else "")
    if focus_id:state["focus"]=focus_id
    detail_query=urlencode(state)
    # Use the exact requested origin when switching date, never a replacement.
    control_state={**state,"page":page.number}
    if request.GET.get("trace"):
        try:control_state["trace"]=str(uuid.UUID(request.GET["trace"]))
        except ValueError:pass
    return render(request,"selection_detail.html",{"workspace":member.workspace,"member":member,"current":current,"result":result,"page":page,"witness":witness,"history":history,"focus_id":focus_id,"policy":policy_summary(current.recipe,result),"state":state,"detail_query":detail_query,**controls_context(control_state)})

def project(result,focus):
    """The bounded canvas is a projection of the selection, not a membership test."""
    all_members=result["members"]
    selected=[m for m in all_members if m["person"]["id"]==focus]
    selected.extend(m for m in all_members if m["person"]["id"]!=focus)
    selected=selected[:MAX_NODES];ids={str(m["person"]["id"]) for m in selected}
    nodes=[{**{k:(str(m["person"][k]) if k=="id" else m["person"][k]) for k in ("id","name","aliases","status","initials","years","reference","portrait_url","historical_presence","historical_death") if k in m["person"]},
            "generation":m["generation"],"roles":m["reasons"]} for m in selected]
    edges=[{"id":e["id"],"from":e["from"],"to":e["to"],"kind":e["kind"],"label":"Marriage" if e["kind"]=="partnership" and e["label"]=="Spouse" else {"parentage":"Parentage","partnership":"Partnership","care":"Care"}[e["kind"]],**({"uncertain":e["uncertain"]} if "uncertain" in e else {})} for e in result["edges"] if e["from"] in ids and e["to"] in ids]
    return {"focus":str(focus),"nodes":nodes,"edges":edges[:MAX_EDGES],"bounded":result["limited"] or result["unavailable"] or result["missing_explicit"] or len(all_members)>MAX_NODES or len(edges)>MAX_EDGES,
        "depth":0,"max_depth":0}
