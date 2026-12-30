from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from .access import (AccessConflict, DeliveryError, accept, change_membership, issue,
                     membership_for)
from .forms import InvitationForm, JoinForm
from .models import Invitation, Membership

MAIL_ERROR = "We couldn’t send this invitation. Check the address and try again."


def origin(request):
    return settings.INVITATION_ORIGIN or request.build_absolute_uri("/").rstrip("/")


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def manage(request, workspace_id):
    workspace = membership_for(request, workspace_id, steward=True,
                               lock=request.method == "POST").workspace
    form = InvitationForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            issue(workspace, request.user, form.cleaned_data["email"], origin(request))
        except AccessConflict as exc:
            form.add_error("email", str(exc))
        except DeliveryError:
            form.add_error("email", MAIL_ERROR)
        else:
            messages.success(request, "Invitation sent")
            return redirect("access", workspace.pk)
    members = list(Membership.objects.filter(workspace=workspace, active=True).select_related(
        "account").order_by("-role", "account__username"))
    sole_steward = sum(member.is_steward for member in members) == 1
    return render(request, "access.html", {
        "workspace": workspace, "form": form, "members": members, "sole_steward": sole_steward,
        "invitations": Invitation.objects.filter(workspace=workspace).order_by("-created_at"),
        "local_mail": settings.EMAIL_BACKEND == "django.core.mail.backends.filebased.EmailBackend",
    })


@login_required
@require_POST
@transaction.atomic
def invitation_action(request, workspace_id, invitation_id, action):
    workspace = membership_for(request, workspace_id, steward=True, lock=True).workspace
    invitation = get_object_or_404(Invitation, workspace=workspace, pk=invitation_id)
    if not invitation.open:
        messages.error(request, "This invitation has already changed.")
    elif action == "withdraw":
        invitation.withdrawn_at = timezone.now()
        invitation.save(update_fields=["withdrawn_at"])
        messages.success(request, "Invitation withdrawn")
    elif action == "resend":
        try:
            issue(workspace, request.user, invitation.recipient, origin(request), replacing=invitation)
        except AccessConflict as exc:
            messages.error(request, str(exc))
        except DeliveryError:
            messages.error(request, MAIL_ERROR)
        else:
            messages.success(request, "New invitation sent. The previous code is no longer valid.")
    else:
        raise Http404
    return redirect("access", workspace.pk)


@sensitive_post_parameters("code")
@login_required
@require_http_methods(["GET", "POST"])
def join(request):
    form = JoinForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        workspace = accept(request.user, form.cleaned_data["code"])
        if workspace:
            return redirect(workspace)
        form.add_error("code", "Invitation unavailable. Use the latest code and the account that received it.")
    return render(request, "join.html", {"form": form})


CHANGES = {
    "promote": ("Make steward", "They’ll see private years, sources and notes. They can approve changes and manage everyone’s access."),
    "demote": ("Make relative", "They’ll keep access to shared profiles and lose access to private details and member settings."),
    "remove": ("Remove access", "They’ll lose access to this workspace on their next request. Their family records will stay here."),
}


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def member_action(request, workspace_id, member_id, action):
    if action not in CHANGES:
        raise Http404
    workspace = membership_for(request, workspace_id, steward=True,
                               lock=request.method == "POST").workspace
    target = get_object_or_404(Membership.objects.select_related("account"),
                               pk=member_id, workspace=workspace, active=True)
    label, description = CHANGES[action]
    context = {"workspace": workspace, "target": target, "label": label, "description": description}
    if request.method == "POST":
        try:
            change_membership(target, action, request.POST.get("version"))
        except AccessConflict as exc:
            return render(request, "member_action.html", {**context, "error": str(exc)}, status=409)
        if target.account_id == request.user.pk:
            return redirect("home" if not target.active else workspace)
        messages.success(request, "Access removed" if action == "remove" else "Role updated")
        return redirect("access", workspace.pk)
    return render(request, "member_action.html", context)
