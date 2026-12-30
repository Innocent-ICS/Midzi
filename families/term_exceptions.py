"""Author requests and steward decisions bound to exact private term versions."""
import hashlib,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction,IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .archives import canonical
from .contributions import version_map,ReviewConflict
from .models import TermDraft,TermException,Membership
from .navigation import safe_profiles,public_person
from .forms import PlainLabels
from .term_rules import normalize_rules

RULE_FIELDS=("vocabulary","language","label","meaning")
def snapshot(data):
    value=lambda k:getattr(data,k) if isinstance(data,TermDraft) else data[k]
    b,bases,defs,disabled,_=normalize_rules(value("branches"),value("bases"),value("definitions"),value("disabled_branches"))
    return {**{k:value(k) for k in RULE_FIELDS},"branches":b,"bases":bases,"definitions":defs,"disabled_branches":disabled}
def digest(value):return hashlib.sha256(canonical(value)).hexdigest()

def apply_reviewed(member,draft,data,result):
    if not draft or data.get("version")!=draft.version or result.get("unavailable"):return result
    current=snapshot(data)
    if digest(current)!=digest(snapshot(draft)):return result
    focus=data["focus"]
    exceptions=list(TermException.objects.filter(workspace=member.workspace,draft=draft,category_ref=draft.pk,draft_version=draft.version,
        rule_digest=digest(current),focus_id=focus,status="approved",focus__workspace=member.workspace,
        focus__archived_at=None,target__workspace=member.workspace,target__archived_at=None).order_by("created_at","pk").values("pk","target_id","effect")[:301])
    if len(exceptions)>300:
        result["limited"]=True
        result["exception_limited"]=True
        # Do not report uncertain matches as approved when exclusions may be outside the bound.
        result["matches"]=[]
        return result
    targets={e["target_id"] for e in exceptions}
    people={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=targets))}
    matches={m["person"]["id"]:m for m in result["matches"]}
    by_target={}
    for e in exceptions:by_target.setdefault(e["target_id"],[]).append(e)
    excluded=[]
    for target,evidence in by_target.items():
        if target not in people:continue
        exclusion=[e for e in evidence if e["effect"]=="exclude"]
        if exclusion:
            matches.pop(target,None)
            excluded.append({"person":people[target],"exceptions":[{"id":str(e["pk"]),"effect":"exclude"} for e in exclusion]})
        else:
            match=matches.setdefault(target,{"person":people[target],"proofs":[]})
            match["exceptions"]=[{"id":str(e["pk"]),"effect":"include"} for e in evidence if e["effect"]=="include"]
    result["matches"]=sorted(matches.values(),key=lambda p:(p["person"]["name"].casefold(),str(p["person"]["id"])))
    result["excluded"]=sorted(excluded,key=lambda p:(p["person"]["name"].casefold(),str(p["person"]["id"])))
    return result

class ExceptionForm(PlainLabels,forms.Form):
    operation=forms.UUIDField(required=False,widget=forms.HiddenInput)
    version=forms.IntegerField(min_value=1,widget=forms.HiddenInput)
    focus=forms.ChoiceField(label="From the perspective of",choices=())
    target=forms.ChoiceField(label="Person covered by this exception",choices=())
    effect=forms.ChoiceField(label="Exception",choices=[("include","Include this person"),("exclude","Exclude this person")])
    source=forms.CharField(label="Source (private)",max_length=300)
    reason=forms.CharField(label="Reason (private)",max_length=300,widget=forms.Textarea(attrs={"rows":2}))
    def __init__(self,*args,member,**kwargs):
        super().__init__(*args,**kwargs)
        opts=[("", "Choose a person"),*((str(p["id"]),f'{p["name"]} · {p["reference"]}') for p in map(public_person,safe_profiles(member).order_by("name","person_id")))]
        self.fields["focus"].choices=self.fields["target"].choices=opts
    def clean(self):
        d=super().clean()
        if d.get("focus") and d["focus"]==d.get("target"):self.add_error("target","Choose someone other than the focus.")
        return d

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def request_exception(request,workspace_id,draft_id):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    draft=get_object_or_404(TermDraft,workspace=member.workspace,author=request.user,pk=draft_id)
    form=ExceptionForm(request.POST if request.method=="POST" else None,member=member,
        initial={"operation":uuid.uuid4(),"focus":str(draft.focus_id),"version":draft.version})
    if request.method=="POST" and form.is_valid():
        data=form.cleaned_data
        try:
            if data["version"]!=draft.version:raise ReviewConflict("The draft revision changed.")
            current=snapshot(draft);versions=version_map(member.workspace,{"anchor":data["focus"],"existing":data["target"]})
            op=data["operation"] or uuid.uuid4()
            existing=TermException.objects.filter(workspace=member.workspace,author=request.user,operation=op,draft=draft).first()
            if existing:return redirect("term-exception",workspace_id,existing.pk)
            if TermException.objects.filter(workspace=member.workspace,draft=draft,draft_version=draft.version,focus_id=data["focus"],target_id=data["target"],
                effect=data["effect"],status__in=("pending","approved")).exists():
                form.add_error(None,"An exception for this version, focus and person with that effect is already recorded.")
            else:
                with transaction.atomic():
                    e=TermException.objects.create(workspace=member.workspace,draft=draft,category_ref=draft.pk,draft_version=draft.version,rule_snapshot=current,
                        rule_digest=digest(current),focus_id=data["focus"],target_id=data["target"],effect=data["effect"],source=data["source"],reason=data["reason"],
                        base_versions=versions,author=request.user,operation=op)
                return redirect("term-exception",workspace_id,e.pk)
        except (ReviewConflict,IntegrityError):form.add_error(None,"The exception could not be submitted. Reopen the draft and try again.")
    return render(request,"term_exception_form.html",{"workspace":member.workspace,"draft":draft,"form":form},status=400 if request.method=="POST" else 200)

@login_required
@require_GET
def queue(request,workspace_id):
    member=membership_for(request,workspace_id,steward=True)
    items=TermException.objects.filter(workspace=member.workspace,status="pending").select_related("author").order_by("created_at")[:100]
    return render(request,"term_exception_queue.html",{"workspace":member.workspace,"items":items,"history":TermException.objects.filter(workspace=member.workspace,status="approved").order_by("-reviewed_at")[:100]})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def detail(request,workspace_id,exception_id):
    member=membership_for(request,workspace_id,steward=request.method=="POST",lock=request.method=="POST")
    items=TermException.objects.filter(workspace=member.workspace,focus__workspace=member.workspace,target__workspace=member.workspace).select_related("draft","author","reviewer")
    if not member.is_steward:items=items.filter(author=request.user)
    e=get_object_or_404(items,pk=exception_id)
    if not member.is_steward and (e.focus.archived_at or e.target.archived_at):raise Http404
    from .contributions import latest_record
    people={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=[e.focus_id,e.target_id]))}
    context={"workspace":member.workspace,"member":member,"exception":e,"focus":people.get(e.focus_id),"target":people.get(e.target_id)}
    if member.is_steward:
        from .recognition import options_for
        from .term_engine import evaluate
        s=e.rule_snapshot
        _,_,_,_,expanded=normalize_rules(s["branches"],s["bases"],s["definitions"],s["disabled_branches"])
        names={item["id"]:item["name"] for item in options_for(member)}
        context["expanded_routes"]=[{"number":i,"steps":[{"label":step["go"].replace("_"," ").capitalize(),"role":step["role"],"sex":step["sex"],
            "recognition":names.get(step["recognition"],"Unavailable category") if step["recognition"] else "",
            "parents":step["shared_parents"] if step["go"]=="sibling" else None} for step in seq]} for i,seq in expanded]
        author_member=Membership.objects.filter(workspace=member.workspace,account=e.author,active=True).first()
        if author_member and context["focus"] and context["target"]:
            snap=e.rule_snapshot
            preview=evaluate(author_member,e.focus_id,snap["branches"],snap["bases"],snap["definitions"],snap["disabled_branches"])
            context["target_preview"]="Incomplete" if preview["limited"] else "Matches the recorded rule" if any(m["person"]["id"]==e.target_id for m in preview["matches"]) else "Does not match the recorded rule"
    if request.method=="POST":
        action=request.POST.get("action")
        if action not in ("approve","decline"):raise Http404
        if e.status!="pending":
            if e.status=={"approve":"approved","decline":"declined"}[action] and e.reviewer_id==request.user.pk:return redirect("term-exception",workspace_id,e.pk)
            raise Http404
        reason=request.POST.get("review_reason","").strip()
        if len(reason)>300:context["error"]="Keep the review reason under 300 characters.";return render(request,"term_exception.html",context,status=400)
        if action=="approve":
            try:
                if not e.draft or e.draft.workspace_id!=member.workspace_id or e.draft.version!=e.draft_version or digest(snapshot(e.draft))!=e.rule_digest:
                    raise ReviewConflict("The rule revision changed. Request a new exception for the revised definition.")
                if not Membership.objects.filter(workspace=member.workspace,account=e.author,active=True).exists():
                    raise ReviewConflict("The author no longer has family access.")
                if version_map(member.workspace,{"anchor":str(e.focus_id),"existing":str(e.target_id)})!=e.base_versions:
                    raise ReviewConflict("A selected person changed. Request a fresh exception.")
            except ReviewConflict as exc:
                context["error"]=str(exc);return render(request,"term_exception.html",context,status=409)
        e.status="approved" if action=="approve" else "declined";e.reviewer=request.user;e.review_reason=reason;e.reviewed_at=timezone.now()
        e.save(update_fields=["status","reviewer","review_reason","reviewed_at"])
        return redirect("term-exception",workspace_id,e.pk)
    return render(request,"term_exception.html",context)
