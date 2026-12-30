"""Proposal state and atomic publication. All writes run under the workspace lock."""
import uuid
from collections import defaultdict
from django.db import transaction
from django.db.models import Max
from .models import Membership, Person, ProfileRevision, Proposal, ProposalRevision, ProposalDecision, Relationship

PROFILE_FIELDS = ("name","placeholder","aliases","status","birth_year","death_year","source","private_note")


class ReviewConflict(Exception):
    pass


def version_map(workspace, data):
    ids = {str(data[k]) for k in ("anchor","existing") if data.get(k)}
    result = {str(row["person_id"]): {"revision":row["latest"],"lifecycle":row["person__lifecycle_version"]} for row in ProfileRevision.objects.filter(
        person__workspace=workspace, person__archived_at__isnull=True,person_id__in=ids).values("person_id","person__lifecycle_version").annotate(latest=Max("number"))}
    if result.keys() != ids:
        raise ReviewConflict("A selected person is no longer available. Choose again.")
    return result


def revision_number(value):
    return value["revision"] if isinstance(value,dict) else value


def normalized_bases(bases):
    return {key: value if isinstance(value,dict) else {"revision":value,"lifecycle":1} for key,value in bases.items()}


def revision(proposal):
    return proposal.revisions.get(number=proposal.revision_number)


def store_revision(proposal, actor, data):
    payload = {key: val for key, val in data.items() if key != "operation"}
    return ProposalRevision.objects.create(proposal=proposal, number=proposal.revision_number, author=actor,
        payload=payload, base_revisions=version_map(proposal.workspace, payload))


def record_transition(proposal, actor, action, reason, status):
    proposal.version += 1
    proposal.status = status
    proposal.reason = reason
    proposal.save(update_fields=["version","status","reason","revision_number"])
    ProposalDecision.objects.create(proposal=proposal, actor=actor, action=action, version=proposal.version, reason=reason)


def latest_record(workspace, ident):
    record = ProfileRevision.objects.filter(person__workspace=workspace,person__archived_at__isnull=True, person_id=ident).order_by("-number").first()
    if record is None:
        raise ReviewConflict("A selected person is no longer available. Ask for a revised proposal.")
    return record


def proposed_profile(workspace, data, base_revisions=None):
    if data["kind"] in ("new","linked_new"):
        return ProfileRevision(**{k:data[k] for k in PROFILE_FIELDS})
    if data["kind"] == "correction":
        base = (ProfileRevision.objects.get(person__workspace=workspace,person_id=data["anchor"],
                                            number=revision_number(base_revisions[data["anchor"]]))
                if base_revisions else latest_record(workspace, data["anchor"]))
        fields = {k:getattr(base,k) for k in PROFILE_FIELDS}
        fields.update(name=data["name"], aliases=data.get("aliases",""), source=data["source"], placeholder=False)
        return ProfileRevision(**fields)
    return None


def check_link(workspace, start, end, kind, role, basis, excluding=None, *, period_key=None, start_year=None, end_year=None, end_state="unknown", allow_legacy_undated=False):
    if start == end:
        raise ReviewConflict("A person cannot be linked to themselves.")
    matches=Relationship.objects.filter(workspace=workspace,from_person_id=start,to_person_id=end,
        kind=kind,parent_role=role,basis=basis).exclude(pk=excluding)
    if (period_key is None and matches.exists()) or (period_key is not None and matches.filter(period_key=period_key).exists()):
        raise ReviewConflict("That relationship is already recorded. Restore it from the archive if it was unlinked.")
    if kind==Relationship.Kind.PARTNERSHIP and period_key is not None:
        if start_year is None and matches.exists() and not allow_legacy_undated:
            raise ReviewConflict("Record a distinct start year before adding another union period.")
        if start_year is not None:
            for other in matches.filter(archived_at__isnull=True):
                if other.start_year is None:
                    continue  # An undated legacy account has uncertain ordering.
                if start_year==other.start_year:
                    raise ReviewConflict("A union already starts in that year. Distinct periods need clearer dates.")
                a_end=end_year if end_state=="ended" and end_year else (9999 if end_state=="ongoing" else None)
                b_end=other.end_year if other.end_state=="ended" and other.end_year else (9999 if other.end_state=="ongoing" else None)
                # Reject only established overlaps, including an ongoing period
                # crossing the other's known start. Unknown bounds imply uncertainty.
                if ((start_year<other.start_year and a_end is not None and a_end>=other.start_year) or
                    (other.start_year<start_year and b_end is not None and b_end>=start_year)):
                    raise ReviewConflict("These union periods overlap. Review the recorded years and end state.")
    if kind == Relationship.Kind.PARENTAGE:
        adjacency = defaultdict(set)
        for parent, child in Relationship.objects.filter(workspace=workspace, kind=kind,archived_at__isnull=True).exclude(pk=excluding).values_list("from_person_id","to_person_id"):
            adjacency[parent].add(child)
        seen, queue = set(), [end]
        while queue:
            person = queue.pop()
            if person == start:
                raise ReviewConflict("This parentage would create a cycle. Review the direction or endpoints.")
            if person not in seen:
                seen.add(person)
                queue.extend(adjacency[person] - seen)


@transaction.atomic
def publish(proposal, actor, share_link):
    """A savepoint allows safe recovery messaging while rolling back every partial write."""
    rev = revision(proposal)
    data, workspace = rev.payload, proposal.workspace
    if not Membership.objects.filter(workspace=workspace, account=proposal.author, active=True).exists():
        raise ReviewConflict("The contributor no longer has access. Return or decline this proposal.")
    if version_map(workspace, data) != normalized_bases(rev.base_revisions):
        raise ReviewConflict("A referenced profile changed. Return for a fresh review.")
    kind = data["kind"]
    profile = proposed_profile(workspace, data)
    if profile:
        if kind == "correction":
            current = latest_record(workspace, data["anchor"])
            profile.person_id, profile.number = current.person_id, current.number + 1
        else:
            profile.person = Person.objects.create(workspace=workspace, operation=proposal.pk)
            profile.number = 1
        profile.author = proposal.author
        profile.approved_by = actor
        profile.proposal = proposal
        profile.save()
    if kind.startswith("linked"):
        anchor = uuid.UUID(data["anchor"])
        other = profile.person_id if kind == "linked_new" else uuid.UUID(data["existing"])
        # Scope and existence checked against current accepted revisions; no inference from names.
        latest_record(workspace, anchor)
        if kind == "linked_existing":
            latest_record(workspace, other)
        direction = data["direction"]
        role, basis = data["parent_role"], data["basis"]
        if direction == "partner":
            start,end = sorted((anchor,other))
            link_kind = Relationship.Kind.PARTNERSHIP
        else:
            start,end = (other,anchor) if direction == "parent" else (anchor,other)
            link_kind = Relationship.Kind.PARENTAGE
        check_link(workspace,start,end,link_kind,role,basis)
        Relationship.objects.create(workspace=workspace, from_person_id=start, to_person_id=end,
            kind=link_kind, union_kind=data.get("union_kind",""), parent_role=role, basis=basis, source=data["source"],
            shared=share_link, proposal=proposal)
    record_transition(proposal, actor, "approve", "", Proposal.Status.APPROVED)
