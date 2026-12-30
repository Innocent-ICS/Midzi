import time
import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods

from .access import display_profile, membership_for, profiles_for
from .forms import ProfileForm, RegistrationForm, WorkspaceForm
from .models import Membership, Person, ProfileRevision, Relationship
from .navigation import immediate_for, return_context, safe_profiles, public_person
from django.core.paginator import Paginator


def stewardship(request, workspace_id, *, lock=False):
    return membership_for(request, workspace_id, steward=True, lock=lock).workspace


@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def register(request):
    joining = (request.POST.get("next") if request.method == "POST" else request.GET.get("next")) == reverse("join")
    if request.user.is_authenticated:
        return redirect("join" if joining else "home")
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        email = form.cleaned_data["email"]
        try:
            with transaction.atomic():
                account = get_user_model().objects.create_user(
                    username=email, email=email, password=form.cleaned_data["password"])
        except IntegrityError:
            if not get_user_model().objects.filter(username=email).exists():
                raise
            form.add_error("email", "This email is already registered. Sign in instead.")
        else:
            login(request, account)
            return redirect("join" if joining else "new-workspace")
    return render(request, "auth.html", {"form": form, "registering": True,
                                        "next": reverse("join") if joining else ""})


@login_required
@require_GET
def home(request):
    memberships = Membership.objects.filter(
        account=request.user, active=True, role__in=Membership.Role.values
    ).select_related("workspace").order_by("-workspace__created_at")
    if not memberships:
        return redirect("new-workspace")
    return render(request, "home.html", {"memberships": memberships})


@login_required
@require_http_methods(["GET", "POST"])
def new_workspace(request):
    form = WorkspaceForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            workspace = form.save()
            Membership.objects.create(workspace=workspace, account=request.user,
                                      role=Membership.Role.STEWARD)
        return redirect(workspace)
    return render(request, "new_workspace.html", {
        "form": form, "returning": Membership.objects.filter(
            account=request.user, active=True, role__in=Membership.Role.values).exists()
    })


@login_required
@require_GET
def workspace(request, workspace_id):
    member = membership_for(request, workspace_id)
    records = safe_profiles(member,steward_workspace=True).order_by("name", "person_id")
    pages=Paginator(records,40)
    page=pages.get_page(request.GET.get("page",1))
    profiles = [{**public_person(row),"birth_summary":("Born "+row["nav_birth"]) if row["nav_birth"] and row["nav_birth"]!="Date unknown" else "Birth year unknown","death_summary":("Died "+row["nav_death"]) if row["nav_death"] and row["nav_death"]!="Date unknown" else ""} for row in page]
    return render(request, "workspace.html", {
        "workspace": member.workspace, "profiles": profiles, "member": member, "page":page, "total_profiles":pages.count,
    })


@login_required
@require_GET
def profile(request, workspace_id, person_id):
    member = membership_for(request, workspace_id)
    row = get_object_or_404(profiles_for(member), person_id=person_id)
    from .navigation import parse_state
    from .historical import parse_history,view_member,read_issue,HistoryLimit
    state=parse_state(request.GET,member)
    if parse_history(request.GET)[1]:return read_issue(request,member,state,"Profile history",invalid=True)
    viewer=view_member(member,state)
    try:return _profile(request,workspace_id,person_id,member,viewer,row,state)
    except HistoryLimit:return read_issue(request,member,state,"Profile history",limit=True)


def _profile(request,workspace_id,person_id,member,viewer,row,term_state):
    from .historical import dated_events,controls_context,snapshot,history_scope
    from .comparison_views import return_to_comparison
    from .map_views import return_to_map
    from .place_projection import places_for
    from urllib.parse import urlencode
    historical=history_scope(viewer)
    status=None
    unavailable=False
    if historical:
        person=snapshot(viewer).people.get(person_id)
        unavailable=not person or not person.presence.visible(historical.show_uncertain)
        if not unavailable:
            status=public_person(safe_profiles(viewer).get(person_id=person_id))
    relatives,_ = immediate_for(viewer,person_id) if not unavailable else ([],False)
    from .life_accounts import timeline_for
    timeline=timeline_for(member,person_id,row.status if member.is_steward else row["status"])
    from .stories import stories_for
    shared_stories=stories_for(member,person_id)
    record=display_profile(row,member)
    avatar=public_person(get_object_or_404(safe_profiles(member),person_id=person_id))
    shared_details=dict(record.shared if member.is_steward else record["shared"])
    for item in timeline:
        if item["kind"] in ("Birth","Death") and (not member.is_steward or item["shared"]):
            shared_details={item["kind"] if key==item["kind"]+" year" else key: item["date"]+" · See life timeline" if key==item["kind"]+" year" else value for key,value in shared_details.items()}
    timeline=dated_events(viewer,sorted(timeline+[{**entry,"kind":"Family story","story":True} for entry in shared_stories],key=lambda r:r["sort"])) if not unavailable else []
    from .term_scope import scope_for
    from .group_terms import scope_for as group_scope_for
    from .selections import find_revision,result_for
    selection=find_revision(member,term_state.get("selection"))
    if request.GET.get("selection") and not selection:raise Http404
    from .groups import find_group,result_for as group_result_for
    group=find_group(member,term_state.get("group"))
    if request.GET.get("group") and not group or (group and selection):raise Http404
    combined=group_result_for(viewer,group) if group else None
    group_families=next((m["families"] for m in combined["members"] if m["person"]["id"]==person_id),[]) if combined is not None else []
    if group:term_state.pop("edition",None)
    selected=result_for(viewer,selection) if selection else None
    in_selection=any(m["person"]["id"]==person_id for m in selected["members"]) if selected is not None else True
    terms=group_scope_for(viewer,group,combined,term_state,person_id) if group else scope_for(viewer,term_state,person_id,selection_result=selected)
    if (group or terms.get("edition")) and not term_state["focus"]:term_state["focus"]=terms["focus_id"]
    if historical and not term_state["focus"]:term_state["focus"]=str(person_id)
    origin={**{k:v for k,v in request.GET.dict().items() if k not in ("year","uncertain","clear_year")},**term_state}
    term_labels=terms["labels"].get(str(person_id),[])
    for term in term_labels if historical else []:
        proof_state={**term_state,"focus":terms["focus_id"]}
        if term.get("family_id"):proof_state.update(family=term["family_id"],edition=term["edition_id"])
        term["proof_url"]=reverse("term-publication",args=[workspace_id,term["id"]])+"?"+urlencode(proof_state)+"#match-"+str(person_id)
    return render(request, "profile.html", {
        "workspace":member.workspace,"record":record,"shared_details":shared_details,"avatar_person":avatar,
        "member":member,"relatives":relatives,"timeline":timeline,"places":places_for(viewer,person_id=person_id,include_archived=member.is_steward and not historical) if not unavailable else [],"group_revision":group,"group_families":group_families,"group_incomplete":bool(combined is not None and not combined["connected"]),"selection_revision":selection,"in_selection":in_selection,"term_scope":terms,"term_labels":terms["labels"].get(str(person_id),[]),"state":term_state,"historical_status":status,"historical_unavailable":unavailable,**controls_context(term_state),**return_context(member,origin),
        **return_to_comparison(member,request.GET),**return_to_map(member,request.GET),
    })


def current_preview(request, workspace, operation):
    # Session content is held on the server. A new review supersedes the previous one.
    draft = request.session.get("profile_preview")
    if (draft and draft["workspace"] == str(workspace.pk)
            and draft["operation"] == str(operation)
            and draft["author"] == request.user.pk
            and draft["expires"] > time.time()):
        return draft["fields"]
    return None


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET", "POST"])
def new_person(request, workspace_id):
    workspace = stewardship(request, workspace_id)
    initial = current_preview(request, workspace, request.GET.get("edit"))
    if initial and initial["placeholder"]:
        initial = {**initial, "name": ""}
    form = ProfileForm(request.POST if request.method == "POST" else None, initial=initial)
    if form.is_valid():
        operation = uuid.uuid4()
        request.session["profile_preview"] = {
            "workspace": str(workspace.pk), "operation": str(operation),
            "author": request.user.pk, "fields": form.cleaned_data, "expires": time.time() + 1800,
        }
        return redirect("review", workspace.pk, operation)
    return render(request, "person_form.html", {"workspace": workspace, "form": form})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def review(request, workspace_id, operation):
    workspace = stewardship(request, workspace_id, lock=request.method == "POST")
    published = Person.objects.filter(workspace=workspace, operation=operation,
                                      revisions__author=request.user, revisions__number=1).first()
    if published:
        return redirect(published)
    fields = current_preview(request, workspace, operation)
    if fields is None:
        return render(request, "expired.html", {"workspace": workspace}, status=409)

    record = ProfileRevision(**fields, author=request.user, number=1)
    error = ""
    if request.method == "POST":
        if request.POST.get("action") == "cancel":
            del request.session["profile_preview"]
            return redirect(workspace)
        if request.POST.get("action") != "confirm":
            error = "Confirm the profile to continue."
        elif record.inconsistent and request.POST.get("acknowledge") != "on":
            error = "Check the years or confirm that you want to keep the discrepancy."
        else:
            record.person = Person.objects.create(workspace=workspace, operation=operation)
            record.save()
            del request.session["profile_preview"]
            messages.success(request, "Profile saved")
            return redirect(record.person)

    return render(request, "profile.html", {
        "workspace": workspace, "record": record, "operation": operation, "error": error,
    })
