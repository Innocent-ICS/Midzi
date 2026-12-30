"""Membership, invitation and field-level policies shared by the workspace views."""
from datetime import timedelta
import hashlib
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Case, OuterRef, Subquery, When
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from .models import Invitation, Membership, ProfileRevision, Workspace


def membership_for(request, workspace_id, *, steward=False, lock=False):
    # Use the same workspace lock for access changes and publication. Recheck
    # the caller after taking the lock, before acting on any prior form.
    if lock:
        get_object_or_404(Workspace.objects.select_for_update(), pk=workspace_id)
    visible = Membership.objects.select_related("workspace").filter(
        account=request.user, active=True, role__in=Membership.Role.values,
    )
    if steward:
        visible = visible.filter(role=Membership.Role.STEWARD)
    return get_object_or_404(visible, workspace_id=workspace_id)


def profiles_for(member):
    """Use the latest accepted revision; never select unshared columns for relatives."""
    latest = ProfileRevision.objects.filter(person_id=OuterRef("person_id")).order_by("-number").values("number")[:1]
    records = ProfileRevision.objects.filter(person__workspace=member.workspace, person__archived_at__isnull=True, number=Subquery(latest))
    if member.is_steward:
        return records.select_related("author", "approved_by", "person")
    deceased = ProfileRevision.Status.DECEASED
    return records.values(
        "person_id", "person__logical_id", "name", "placeholder", "aliases", "status",
        shared_birth=Case(When(status=deceased, then="birth_year")),
        shared_death=Case(When(status=deceased, then="death_year")),
    )


def display_profile(row, member):
    """Use the same family projection for previews, lists and profile details."""
    if member.is_steward:
        return row
    facts = ProfileRevision(
        name=row["name"], placeholder=row["placeholder"], aliases=row["aliases"],
        status=row["status"], birth_year=row["shared_birth"], death_year=row["shared_death"],
    )
    return {
        "person_id": row["person_id"], "logical_id": row["person__logical_id"], "name": facts.name, "initials": facts.initials,
        "shared": facts.shared, "life_status": facts.get_status_display(),
        "birth_year": facts.birth_year, "death_year": facts.death_year,
    }


class AccessConflict(Exception):
    """Safe feedback for a steward when a change is no longer valid."""


class DeliveryError(Exception):
    """An invitation must not become active after a reported delivery failure."""


def digest(code):
    normalized = "".join(code.split()).replace("-", "").upper()
    return hashlib.sha256(normalized.encode()).hexdigest()


@transaction.atomic
def issue(workspace, issuer, email, origin, *, replacing=None):
    """Caller holds the workspace lock. A savepoint restores the old code on failure."""
    if Membership.objects.filter(workspace=workspace, active=True,
                                 account__username=email).exists():
        raise AccessConflict("This person already has access.")
    now = timezone.now()
    previous = Invitation.objects.filter(
        workspace=workspace, recipient=email, accepted_at=None, withdrawn_at=None,
    ).first()
    if replacing and previous != replacing:
        raise AccessConflict("This invitation has already changed. Refresh and try again.")
    if previous:
        if not replacing and previous.expires_at > now:
            raise AccessConflict("An invitation is already pending. Use Resend to replace it.")
        previous.withdrawn_at = now
        previous.save(update_fields=["withdrawn_at"])

    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(5))
    Invitation.objects.create(
        workspace=workspace, recipient=email, issued_by=issuer,
        code_digest=digest(code), expires_at=now + timedelta(days=7),
    )
    body = (
        "You have been invited to join a private family workspace on Midzi.\n\n"
        f"Sign in or create an account with this email address at {origin}{reverse('join')}\n"
        "Enter this invitation code to join as a relative.\n\n"
        f"{code}\n\n"
        "The code expires in seven days. Keep it private. "
        "If you did not expect this invitation, you can ignore this email."
    )
    try:
        sent = send_mail("Your Midzi invitation", body, settings.DEFAULT_FROM_EMAIL, [email])
    except OSError as exc:
        raise DeliveryError from exc
    if sent != 1:
        raise DeliveryError


@transaction.atomic
def accept(account, code):
    pending = Invitation.objects.filter(
        recipient=account.username, code_digest=digest(code), accepted_at=None, withdrawn_at=None,
    )
    workspace_id = pending.values_list("workspace_id", flat=True).first()
    if not workspace_id:
        return None
    # Accept, replace and withdraw all serialize on the workspace, then
    # re-read the invitation. An earlier code lookup cannot authorize a change.
    workspace = Workspace.objects.select_for_update().filter(pk=workspace_id).first()
    now = timezone.now()
    invitation = pending.filter(workspace=workspace, expires_at__gt=now).first()
    if not invitation:
        return None
    member, created = Membership.objects.get_or_create(
        workspace=workspace, account=account, defaults={"role": Membership.Role.RELATIVE},
    )
    if not created:
        if member.active:
            return None
        member.active = True
        member.role = Membership.Role.RELATIVE
        member.version += 1
        member.save(update_fields=["active", "role", "version"])
    invitation.accepted_at = now
    invitation.accepted_by = account
    invitation.save(update_fields=["accepted_at", "accepted_by"])
    return workspace


def change_membership(target, action, version):
    """Require a current confirmation and the workspace lock held by the caller."""
    if str(target.version) != version:
        raise AccessConflict("Access has changed. Review the current members before trying again.")
    if action in ("demote", "remove") and target.is_steward:
        another = Membership.objects.filter(
            workspace=target.workspace, active=True, role=Membership.Role.STEWARD,
        ).exclude(pk=target.pk)
        if not another.exists():
            raise AccessConflict("Keep at least one steward. Make another member a steward first.")
    if action == "remove":
        target.active = False
    elif action == "demote" and target.is_steward:
        target.role = Membership.Role.RELATIVE
    elif action == "promote" and target.role == Membership.Role.RELATIVE:
        target.role = Membership.Role.STEWARD
    else:
        raise AccessConflict("This member’s role has changed. Review their access again.")
    target.version += 1
    target.save(update_fields=["active", "role", "version"])
