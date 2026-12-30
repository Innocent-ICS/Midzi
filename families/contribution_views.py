"""Member-scoped contribution UI and steward-only publication."""
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from .access import membership_for, profiles_for, display_profile
from .contribution_forms import KINDS, DIRECTIONS, PARENT_ROLES, BASES, ProposalForm, choices_for
from .contributions import ReviewConflict, latest_record, proposed_profile, publish, record_transition, revision, revision_number,normalized_bases, store_revision, version_map
from .models import ProfileRevision, Proposal

KIND_NAMES = dict(KINDS)
DIRECTION_NAMES = dict(DIRECTIONS)


def scope(member):
    rows = Proposal.objects.filter(workspace=member.workspace)
    return rows if member.is_steward else rows.filter(author=member.account,origin_author="")


def safe_summary(row):
    data = revision(row).payload
    label = KIND_NAMES[data["kind"]]
    if data.get("name"):
        label += " · " + data["name"]
    return {"id": row.pk, "status": row.get_status_display(), "created_at": row.created_at, "label":label}


def detail_context(member, proposal):
    context = {"workspace":member.workspace, "member":member, "proposal":proposal,
               "is_author": proposal.author_id == member.account_id}
    if member.is_steward:
        rev = revision(proposal)
        data = rev.payload
        view = proposed_profile(member.workspace,data,rev.base_revisions)
        names = {"anchor": "", "existing": ""}
        for key in ("anchor","existing"):
            if data.get(key):
                try:
                    names[key] = latest_record(member.workspace,data[key]).name
                except ReviewConflict:
                    names[key] = "No longer available"
        context.update(kind_name=KIND_NAMES[data["kind"]], submitted_by=rev.author_label,
                       proposed=view, names=names, direction=DIRECTION_NAMES.get(data.get("direction")),
                       role=dict(PARENT_ROLES).get(data.get("parent_role"),""), basis=dict(BASES).get(data.get("basis"),""), source=data.get("source"),
                       linked=data["kind"].startswith("linked"), union_label={"marriage":"Marriage","partnership":"Other partnership"}.get(data.get("union_kind"),""), history=proposal.revisions.order_by("number"),
                       decisions=proposal.decisions.order_by("version"), current_revision=rev.number,
                       is_pending=proposal.status == Proposal.Status.PENDING)
        if data["kind"] == "correction":
            context["old"] = get_object_or_404(ProfileRevision,person__workspace=member.workspace,
                person_id=data["anchor"],number=revision_number(rev.base_revisions[data["anchor"]]))
    # Relative receipts get no payload or evidence, including their private submitted notes.
    return context


@login_required
@require_GET
def proposals(request, workspace_id):
    member = membership_for(request,workspace_id)
    return render(request,"proposals.html",{
        "workspace":member.workspace, "member":member,
        "proposals":[safe_summary(row) for row in scope(member).order_by("-created_at")],
    })


def form_context(member, form, kind, proposal=None, query="", anchor=""):
    matches = []
    if query:
        for ident,label in choices_for(member):
            if query.casefold() in label.casefold():
                matches.append((ident,label))
    return {"workspace":member.workspace, "member":member, "form":form, "kind":kind,
            "kinds":KINDS, "proposal":proposal, "query":query, "matches":matches[:30],
            "anchor":anchor}


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def new_proposal(request, workspace_id):
    member = membership_for(request,workspace_id,lock=request.method == "POST")
    data = request.POST if request.method == "POST" else request.GET
    kind = data.get("kind","new")
    if kind not in KIND_NAMES:
        raise Http404
    initial = {"anchor":data.get("anchor",""), "existing":data.get("existing","")}
    if request.method == "GET" and kind == "correction" and initial["anchor"] in dict(choices_for(member)):
        row = get_object_or_404(profiles_for(member), person_id=initial["anchor"])
        visible = display_profile(row,member)
        initial.update(name=visible.name if member.is_steward else visible["name"],
                       aliases=visible.aliases if member.is_steward else visible["shared"].get("Also known as",""))
    searching=request.method == "POST" and request.POST.get("search_existing") == "1"
    form = ProposalForm(request.POST if request.method == "POST" and not searching else None,
                        member=member,kind=kind,initial=initial)
    if form.is_valid():
        operation = form.cleaned_data["operation"]
        existing = Proposal.objects.filter(pk=operation).first()
        if existing:
            if existing.workspace_id != member.workspace_id or existing.author_id != request.user.pk:
                raise Http404
            return redirect("proposal",member.workspace_id,existing.pk)
        try:
            with transaction.atomic():
                proposal = Proposal.objects.create(pk=operation,workspace=member.workspace,author=request.user)
                store_revision(proposal, request.user,form.cleaned_data)
        except ReviewConflict as exc:
            form.add_error(None,str(exc))
        except DatabaseError:
            form.add_error(None,"Nothing was submitted. Try again.")
        else:
            return redirect("proposal",member.workspace_id,proposal.pk)
    return render(request,"proposal_form.html",form_context(member,form,kind,query=request.POST.get("q","")[:100] if searching else "",
                                                             anchor=data.get("anchor","")))


@login_required
@require_GET
def proposal_detail(request,workspace_id,proposal_id):
    member = membership_for(request,workspace_id)
    proposal = get_object_or_404(scope(member),pk=proposal_id)
    return render(request,"proposal.html",detail_context(member,proposal))


def conflict(request,member,proposal,message):
    return render(request,"proposal.html",{**detail_context(member,proposal),"error":message},status=409)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def revise(request,workspace_id,proposal_id):
    member = membership_for(request,workspace_id,lock=request.method == "POST")
    proposal = get_object_or_404(scope(member), pk=proposal_id, author=request.user)
    if not proposal.revisable:
        return conflict(request,member,proposal,"This proposal is not ready for revision.")
    rev = revision(proposal)
    kind = rev.payload["kind"]
    form = ProposalForm(request.POST if request.method == "POST" else None,member=member,kind=kind,
                        revising=True,initial=rev.payload.copy())
    if request.method == "POST":
        if request.POST.get("version") != str(proposal.version):
            return conflict(request,member,proposal,"This proposal changed. Review it again.")
        if form.is_valid():
            if form.cleaned_data["kind"] != kind:
                form.add_error(None,"Keep the same proposal type or start a new proposal.")
            else:
                try:
                    with transaction.atomic():
                        proposal.revision_number += 1
                        store_revision(proposal,request.user,form.cleaned_data)
                        record_transition(proposal,request.user,"resubmit","",Proposal.Status.PENDING)
                except ReviewConflict as exc:
                    proposal.refresh_from_db()
                    form.add_error(None,str(exc))
                else:
                    return redirect("proposal",workspace_id,proposal_id)
    return render(request,"proposal_form.html",form_context(member,form,kind,proposal=proposal))


@sensitive_post_parameters()
@login_required
@require_POST
@transaction.atomic
def withdraw(request,workspace_id,proposal_id):
    member = membership_for(request,workspace_id,lock=True)
    proposal = get_object_or_404(scope(member),pk=proposal_id,author=request.user)
    if proposal.status == Proposal.Status.WITHDRAWN:
        return redirect("proposal",workspace_id,proposal_id)
    if not proposal.withdrawable or request.POST.get("version") != str(proposal.version):
        return conflict(request,member,proposal,"This proposal has changed and cannot be withdrawn.")
    record_transition(proposal,request.user,"withdraw","",Proposal.Status.WITHDRAWN)
    return redirect("proposal",workspace_id,proposal_id)


@sensitive_post_parameters()
@login_required
@require_POST
@transaction.atomic
def review(request,workspace_id,proposal_id):
    member = membership_for(request,workspace_id,steward=True,lock=True)
    proposal = get_object_or_404(scope(member),pk=proposal_id)
    action = request.POST.get("action")
    if action == "approve" and proposal.status == Proposal.Status.APPROVED:
        return redirect("proposal",workspace_id,proposal_id)
    if proposal.status != Proposal.Status.PENDING or request.POST.get("version") != str(proposal.version):
        return conflict(request,member,proposal,"This review is no longer current. Refresh before deciding.")
    if action in ("return","decline"):
        reason = request.POST.get("reason","").strip()
        if not reason or len(reason)>500:
            return conflict(request,member,proposal,"Give the contributor a short, safe reason (up to 500 characters).")
        record_transition(proposal,request.user,action,reason,
                          Proposal.Status.RETURNED if action == "return" else Proposal.Status.DECLINED)
        return redirect("proposal",workspace_id,proposal_id)
    if action != "approve":
        return conflict(request,member,proposal,"Choose a review decision.")
    rev = revision(proposal)
    try:
        fresh = version_map(member.workspace,rev.payload) == normalized_bases(rev.base_revisions)
    except ReviewConflict:
        fresh = False
    if not fresh:
        record_transition(proposal,request.user,"stale","A referenced profile changed. Please review and resubmit.",Proposal.Status.STALE)
        return conflict(request,member,proposal,"A referenced profile changed. The accepted tree is unchanged.")
    candidate = proposed_profile(member.workspace,rev.payload,rev.base_revisions)
    if candidate and candidate.inconsistent and request.POST.get("acknowledge_years") != "on":
        return conflict(request,member,proposal,"Confirm that you intend to retain the recorded year discrepancy.")
    try:
        publish(proposal,request.user,request.POST.get("share_link") == "on")
    except ReviewConflict as exc:
        proposal.refresh_from_db()
        return conflict(request,member,proposal,str(exc))
    except (DatabaseError,RuntimeError):
        proposal.refresh_from_db()
        return conflict(request,member,proposal,"Nothing was published. Check the proposal and try again.")
    return redirect("proposal",workspace_id,proposal_id)
