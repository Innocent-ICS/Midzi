"""Review-bound shared vocabulary editions. Never infer relationships or silently publish."""
import hashlib,json,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods,require_POST
from .access import membership_for
from .models import Membership,TermDraft,TermException,TermVocabulary,TermCategory,TermPublication,VocabularyEdition
from .navigation import public_person,safe_profiles
from .term_engine import evaluate
from .term_exceptions import snapshot,digest
from .forms import PlainLabels

MAX_CATEGORIES=32
MAX_EXCEPTIONS=100

def scope_name(value):return " ".join(value.split()).casefold()

def shared_member(member):
    # Published terms use exactly the relative projection even for stewards.
    viewer=Membership(workspace=member.workspace,account_id=member.account_id,active=True,role=Membership.Role.RELATIVE)
    if hasattr(member,"history_scope"):viewer.history_scope=member.history_scope
    return viewer

def latest(category):
    return TermPublication.objects.filter(category=category,status="approved",workspace=category.vocabulary.workspace).order_by("-number").first() if category else None

def current_edition(vocabulary):
    return vocabulary.editions.order_by("-number").first()

def selected_exceptions(publication):
    return publication.exceptions.filter(workspace=publication.workspace,status="approved",draft_version=publication.draft_version,
        category_ref=publication.draft_ref,rule_digest=publication.rule_digest,focus__workspace=publication.workspace,target__workspace=publication.workspace,
        focus__archived_at=None,target__archived_at=None).order_by("created_at","pk")

def published_result(member,publication,focus,*,limits=None,allowed_people=None,allowed_edges=None):
    shared=shared_member(member);data=publication.rule_snapshot
    result=evaluate(shared,focus,data["branches"],data["bases"],data["definitions"],data["disabled_branches"],limits=limits,allowed_people=allowed_people,allowed_edges=allowed_edges)
    if result["unavailable"]:return result
    selected=selected_exceptions(publication).filter(focus_id=focus)
    if allowed_people is not None:selected=selected.filter(target_id__in=allowed_people)
    exceptions=list(selected.values("target_id","effect","pk")[:MAX_EXCEPTIONS+1])
    if len(exceptions)>MAX_EXCEPTIONS:
        result.update(limited=True,matches=[]);return result
    names={p["id"]:p for p in map(public_person,safe_profiles(shared).filter(person_id__in={e["target_id"] for e in exceptions}))}
    matches={m["person"]["id"]:m for m in result["matches"]};excluded=[]
    for e in exceptions:
        target=e["target_id"]
        if target not in names:continue
        if e["effect"]=="exclude":
            matches.pop(target,None);excluded.append({"person":names[target]})
        elif not any(x["target_id"]==target and x["effect"]=="exclude" for x in exceptions):
            match=matches.setdefault(target,{"person":names[target],"proofs":[]})
            match["direct_inclusion"]=True
    result["matches"]=sorted(matches.values(),key=lambda m:(m["person"]["name"].casefold(),str(m["person"]["id"])))
    result["excluded"]=excluded
    return mark_scope_uncertainty(shared,result,focus=focus)

def mark_scope_uncertainty(member,result,scope=None,focus=None):
    from .historical import history_scope
    if not history_scope(member):return result
    uncertain={str(m["person"]["id"]):m.get("uncertain_membership",False) for m in scope["members"]} if scope else {}
    focused=safe_profiles(shared_member(member)).filter(person_id=focus).first() if focus else None
    focus_uncertain=uncertain.get(str(focus),False) or bool(focused and focused.get("historical_presence")=="uncertain")
    for match in result["matches"]:
        target=match["person"]
        dependent=focus_uncertain or uncertain.get(str(target["id"]),False) or target.get("historical_presence")=="uncertain"
        for proof in match["proofs"]:
            proof["uncertain"]=bool(proof.get("uncertain") or dependent or
                any(uncertain.get(str(p["id"]),False) for p in proof["people"]) or
                any(uncertain.get(str(p["id"]),False) for t in proof["tests"] for p in t["shared_parents"]))
        if match.get("direct_inclusion"):match["direct_uncertain"]=bool(dependent)
        certain_direct=match.get("direct_inclusion") and not match.get("direct_uncertain")
        match["uncertain"]=not certain_direct and all(p.get("uncertain",False) for p in match["proofs"])
    return result


def exact_exceptions(member,draft,rule_hash):
    return TermException.objects.filter(workspace=member.workspace,draft=draft,category_ref=draft.pk,draft_version=draft.version,
        rule_digest=rule_hash,status="approved",focus__workspace=member.workspace,target__workspace=member.workspace,
        focus__archived_at=None,target__archived_at=None)

class PublicationForm(PlainLabels,forms.Form):
    version=forms.IntegerField(min_value=1,widget=forms.HiddenInput)
    change_note=forms.CharField(label="What changed and why?",max_length=300,widget=forms.Textarea(attrs={"rows":3}))
    exceptions=forms.MultipleChoiceField(label="Share these reviewed exceptions (optional)",required=False,widget=forms.CheckboxSelectMultiple,choices=())
    def __init__(self,*args,member,draft,**kwargs):
        super().__init__(*args,**kwargs)
        # Do not expose private reasons or sources in public definition.
        choices=[]
        for e in exact_exceptions(member,draft,digest(snapshot(draft))).select_related("focus","target")[:MAX_EXCEPTIONS]:
            names={p["id"]:p["name"] for p in map(public_person,safe_profiles(member).filter(person_id__in=[e.focus_id,e.target_id]))}
            if e.focus_id in names and e.target_id in names:
                choices.append((str(e.pk),f"{e.get_effect_display()} {names[e.target_id]} from {names[e.focus_id]}'s perspective"))
        self.fields["exceptions"].choices=choices

def draft_current(draft):
    return draft.category_id is None or (latest(draft.category) and latest(draft.category).pk==draft.base_publication_id)

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def submit(request,workspace_id,draft_id):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    draft=get_object_or_404(TermDraft,workspace=member.workspace,author=request.user,pk=draft_id)
    rule=snapshot(draft);rule_hash=digest(rule)
    form=PublicationForm(request.POST or None,member=member,draft=draft,initial={"version":draft.version})
    status=200
    if request.method=="POST":
        status=400
        if form.is_valid():
            data=form.cleaned_data
            if draft.version!=data["version"] or not draft_current(draft):
                form.add_error(None,"This draft or its published base changed. Open the current version and prepare a fresh draft.");status=409
            elif len(scope_name(draft.vocabulary))>200 or len(scope_name(draft.language))>160:
                form.add_error(None,"The vocabulary or language name is too long when normalized.")
            elif draft.category_id and (scope_name(draft.vocabulary)!=draft.category.vocabulary.normalized_name or scope_name(draft.language)!=draft.category.vocabulary.normalized_language):
                form.add_error(None,"A revision must remain in the same vocabulary and language. Create a new term for another vocabulary.")
            elif not safe_profiles(member).filter(person_id=draft.focus_id).exists():
                form.add_error(None,"Choose an available review focus.")
            else:
                previous=TermPublication.objects.filter(workspace=member.workspace,draft=draft,draft_version=draft.version,status="pending").first()
                if previous:return redirect("term-publication",workspace_id,previous.pk)
                p=TermPublication.objects.create(workspace=member.workspace,category=draft.category,draft=draft,draft_ref=draft.pk,draft_version=draft.version,
                    base_publication=draft.base_publication,derived_from=draft.derived_from,rule_snapshot=rule,rule_digest=rule_hash,focus=draft.focus,
                    change_note=data["change_note"],author=request.user)
                p.exceptions.set(exact_exceptions(member,draft,rule_hash).filter(pk__in=data["exceptions"]))
                return redirect("term-publication",workspace_id,p.pk)
    return render(request,"term_publish_form.html",{"workspace":member.workspace,"draft":draft,"form":form},status=status)

def review_hash(p,result,selected):
    # Exact visible evidence, not hidden records. Recompute on confirm.
    return hashlib.sha256(json.dumps({"rule":p.rule_digest,"focus":str(p.focus_id),"base":str(p.base_publication_id),
        "result":result,"exceptions":[str(e.pk) for e in selected],"note":p.change_note},sort_keys=True,default=str,separators=(",",":")).encode()).hexdigest()

def validate_submission(p):
    draft=p.draft
    if not draft or draft.workspace_id!=p.workspace_id or draft.author_id!=p.author_id or draft.version!=p.draft_version or digest(snapshot(draft))!=p.rule_digest or draft.focus_id!=p.focus_id:
        return "The private draft changed. Ask the author to submit a fresh review."
    if draft.category_id!=p.category_id or draft.base_publication_id!=p.base_publication_id or not draft_current(draft):
        return "A newer definition was published. Prepare a fresh revision from the current version."
    if not Membership.objects.filter(workspace=p.workspace,account=p.author,active=True).exists():
        return "The author no longer has access."
    if selected_exceptions(p).count()!=p.exceptions.count():
        return "The selected exception evidence changed. Submit a fresh version."
    return ""

@login_required
@require_GET
def queue(request,workspace_id):
    member=membership_for(request,workspace_id,steward=True)
    requests=TermPublication.objects.filter(workspace=member.workspace,status="pending").order_by("created_at")[:100]
    return render(request,"term_publication_queue.html",{"workspace":member.workspace,"requests":requests})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def detail(request,workspace_id,publication_id):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    p=get_object_or_404(TermPublication,workspace=member.workspace,pk=publication_id)
    if p.status!="approved" and not member.is_steward and p.author_id!=request.user.pk:raise Http404
    from .historical import parse_history,origin_state,view_member,read_issue,HistoryLimit
    state={}
    if p.status=="approved" and request.method=="GET":
        state={**origin_state(member,request.GET),**parse_history(request.GET)[0]}
        if parse_history(request.GET)[1]:return read_issue(request,member,state,"Family term",invalid=True)
        viewer=view_member(member,state)
        try:return _detail(request,workspace_id,viewer,p,state)
        except HistoryLimit:return read_issue(request,member,state,"Family term",limit=True)
    return _detail(request,workspace_id,member,p,state)


def _detail(request,workspace_id,member,p,state):
    from .historical import controls_context,history_scope
    from urllib.parse import urlencode
    focus=p.focus_id
    if p.status=="approved" and request.method=="GET" and request.GET.get("focus"):
        try:focus=uuid.UUID(request.GET["focus"])
        except ValueError:focus=None
    scope=None;group_proof=None;allowed_people=allowed_edges=None
    if p.status=="approved" and request.method=="GET" and request.GET.get("group"):
        from .groups import find_group,result_for as group_result_for
        from .group_terms import family_scope
        group=find_group(member,request.GET["group"])
        if not group or request.GET.get("selection"):raise Http404
        combined=group_result_for(member,group)
        family=request.GET.get("family","")
        scoped,edition=family_scope(member,group,combined,family)
        if not scoped or not edition or str(edition.pk)!=request.GET.get("edition") or not edition.versions.filter(pk=p.pk).exists():raise Http404
        allowed_people={m["person"]["id"] for m in scoped["members"]}
        allowed_edges={e["id"] for e in scoped["edges"]}
        if focus not in allowed_people and not history_scope(member):focus=None
        state.update(group=str(group.group_id),family=family,edition=str(edition.pk))
        group_proof={"group":group,"family":next(f for f in combined["families"] if f["id"]==family),"edition":edition}
    elif p.status=="approved" and request.method=="GET" and request.GET.get("selection"):
        from .selections import find_revision,result_for
        scope=find_revision(member,request.GET["selection"])
        if not scope:raise Http404
        scoped=result_for(member,scope)
        allowed_people={m["person"]["id"] for m in scoped["members"]}
        allowed_edges={e["id"] for e in scoped["edges"]}
        state["selection"]=str(scope.selection_id)
    result=published_result(member,p,focus,allowed_people=allowed_people,allowed_edges=allowed_edges)
    if scope or group_proof:mark_scope_uncertainty(member,result,scoped,focus)
    if (scope or group_proof) and (scoped["limited"] or scoped["unavailable"] or scoped["missing_explicit"]):result["limited"]=True
    selected=list(p.exceptions.filter(workspace=member.workspace,status="approved").order_by("created_at","pk")[:MAX_EXCEPTIONS+1]) if member.is_steward else []
    current_hash=review_hash(p,result,selected)
    context={"workspace":member.workspace,"member":member,"publication":p,"result":result,"review_digest":current_hash,
        "selected":selected,"group_proof":group_proof,"selection_revision":scope,"focus_options":list(map(public_person,safe_profiles(shared_member(member)).filter(person_id__in=allowed_people).order_by("name","person_id") if allowed_people is not None else safe_profiles(shared_member(member)).order_by("name","person_id"))),"focus_id":str(focus)}
    if p.status=="approved" and request.method=="GET":
        if focus:state["focus"]=str(focus)
        context.update(state=state,detail_query=urlencode(state),**controls_context(state),focus_unavailable=bool(focus and not any(str(x["id"])==str(focus) for x in context["focus_options"])))
    from .term_rules import normalize_rules
    from .term_engine import STEPS
    from .recognition import options_for
    data=p.rule_snapshot
    _,_,_,_,expanded=normalize_rules(data["branches"],data["bases"],data["definitions"],data["disabled_branches"])
    names={t["id"]:t["name"] for t in options_for(shared_member(member))}
    context["expanded_routes"]=[{"number":i,"steps":[{"label":dict(STEPS)[step["go"]],"role":step["role"],"sex":step["sex"],
        "parents":step["shared_parents"] if step["go"]=="sibling" else None,"recognition":names.get(step["recognition"],"Unavailable shared category") if step["recognition"] else ""} for step in seq]} for i,seq in expanded]
    people={q["id"]:q["name"] for q in map(public_person,safe_profiles(shared_member(member)).filter(person_id__in={ident for e in selected for ident in (e.focus_id,e.target_id)}))}
    context["selected_rows"]=[{"id":e.pk,"effect":e.get_effect_display(),"focus":people.get(e.focus_id,"Unavailable"),"target":people.get(e.target_id,"Unavailable")} for e in selected]
    if request.method=="POST":
        action=request.POST.get("action")
        if action=="withdraw" and p.status=="pending" and p.author_id==request.user.pk:
            p.status="withdrawn";p.save(update_fields=["status"]);return redirect("term-publication",workspace_id,p.pk)
        if not member.is_steward or action not in ("approve","decline"):raise Http404
        if p.status!="pending":
            if p.reviewer_id==request.user.pk and p.status=={"approve":"approved","decline":"declined"}[action]:return redirect("term-publication",workspace_id,p.pk)
            raise Http404
        reason=request.POST.get("review_reason","").strip()
        if len(reason)>300:context["error"]="Keep the review note under 300 characters.";return render(request,"term_publication.html",context,status=400)
        if action=="approve":
            error=validate_submission(p)
            if not error and (result["limited"] or result["unavailable"]):error="The shared preview is incomplete. Refine the rule or choose an available focus."
            if not error and request.POST.get("review_digest")!=current_hash:error="The shared preview changed. Review the current result and confirm again."
            if error:
                context["error"]=error;return render(request,"term_publication.html",context,status=409)
            data=p.rule_snapshot
            if p.category_id:vocab=p.category.vocabulary
            else:
                vocab,_=TermVocabulary.objects.get_or_create(workspace=member.workspace,normalized_name=scope_name(data["vocabulary"]),
                    normalized_language=scope_name(data["language"]),defaults={"name":data["vocabulary"],"language":data["language"]})
                if vocab.categories.count()>=MAX_CATEGORIES:
                    context["error"]="This vocabulary has reached the current category limit. Use another vocabulary.";return render(request,"term_publication.html",context,status=409)
                p.category=TermCategory.objects.create(vocabulary=vocab)
            old=latest(p.category)
            p.number=(old.number if old else 0)+1;p.status="approved";p.review_digest=current_hash
            p.reviewer=request.user;p.review_reason=reason;p.reviewed_at=timezone.now();p.save()
            prior=current_edition(vocab)
            versions=list(prior.versions.exclude(category=p.category)) if prior else []
            edition=VocabularyEdition.objects.create(vocabulary=vocab,number=(prior.number if prior else 0)+1,changed_version=p)
            edition.versions.set(versions+[p])
            p.draft.category=p.category;p.draft.base_publication=p;p.draft.save(update_fields=["category","base_publication"])
        else:
            p.status="declined";p.reviewer=request.user;p.review_reason=reason;p.reviewed_at=timezone.now();p.save()
        return redirect("term-publication",workspace_id,p.pk)
    return render(request,"term_publication.html",context)

@login_required
@require_POST
@transaction.atomic
def revise(request,workspace_id,publication_id):
    member=membership_for(request,workspace_id,lock=True)
    p=get_object_or_404(TermPublication,workspace=member.workspace,pk=publication_id,status="approved")
    base=latest(p.category)
    if not base:raise Http404
    try:focus=uuid.UUID(request.POST["focus"]) if request.POST.get("focus") else p.focus_id
    except (TypeError,ValueError):raise Http404
    if not safe_profiles(member).filter(person_id=focus).exists():raise Http404
    d=TermDraft.objects.create(workspace=member.workspace,author=request.user,operation=uuid.uuid4(),focus_id=focus,
        category=p.category,base_publication=base,derived_from=p,**p.rule_snapshot)
    return redirect("term-edit",workspace_id,d.pk)
