import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Workspace(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lineage_id = models.UUIDField(default=uuid.uuid4, editable=False)
    restore_operation = models.UUIDField(null=True, unique=True, editable=False)
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def get_absolute_url(self):
        return reverse("workspace", args=[self.pk])


class Membership(models.Model):
    class Role(models.TextChoices):
        STEWARD = "steward", "Steward"
        RELATIVE = "relative", "Relative"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=12, choices=Role.choices)
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)

    @property
    def is_steward(self):
        return self.active and self.role == self.Role.STEWARD

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account", "workspace"], name="unique_membership")
        ]


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    recipient = models.EmailField(max_length=150)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  related_name="issued_invitations")
    code_digest = models.CharField(max_length=64, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    withdrawn_at = models.DateTimeField(null=True)
    accepted_at = models.DateTimeField(null=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="accepted_invitations", null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "recipient"],
                condition=models.Q(accepted_at=None, withdrawn_at=None),
                name="one_open_invitation",
            ),
            models.CheckConstraint(
                condition=(models.Q(accepted_at=None, accepted_by=None) |
                           models.Q(accepted_at__isnull=False, accepted_by__isnull=False,
                                    withdrawn_at=None)),
                name="consistent_invitation_decision",
            ),
        ]

    @property
    def status(self):
        if self.accepted_at:
            return "Accepted"
        if self.withdrawn_at and self.withdrawn_at < self.expires_at:
            return "Withdrawn"
        return "Expired" if self.expires_at <= timezone.now() else "Pending"

    @property
    def open(self):
        return not (self.withdrawn_at or self.accepted_at)


class Person(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4, editable=False)
    archived_at = models.DateTimeField(null=True, blank=True)
    lifecycle_version = models.PositiveIntegerField(default=1)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    operation = models.UUIDField(unique=True, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_person_logical")]

    def get_absolute_url(self):
        return reverse("profile", args=[self.workspace_id, self.pk])


class ProfileRevision(models.Model):
    """Each accepted revision is a complete snapshot with one source at MID-101."""
    class Status(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        LIVING = "living", "Living"
        DECEASED = "deceased", "Deceased"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="revisions")
    number = models.PositiveIntegerField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    approved_at = models.DateTimeField(auto_now_add=True)
    origin_author = models.CharField(max_length=254, blank=True)
    origin_approver = models.CharField(max_length=254, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
                                    related_name="approved_profile_revisions")
    proposal = models.ForeignKey("Proposal", on_delete=models.PROTECT, null=True,
                                 related_name="published_profiles")
    name = models.CharField(max_length=120)
    placeholder = models.BooleanField(default=False)
    aliases = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.UNKNOWN)
    birth_year = models.PositiveSmallIntegerField(null=True, blank=True)
    death_year = models.PositiveSmallIntegerField(null=True, blank=True)
    source = models.CharField(max_length=300, blank=True, default="Unknown")
    private_note = models.TextField(max_length=2000, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["person", "number"], name="unique_revision")
        ]

    @property
    def author_label(self):
        return self.origin_author or self.author.email or self.author.username

    @property
    def approver_label(self):
        actor=self.approved_by or self.author
        return self.origin_approver or actor.email or actor.username

    @property
    def initials(self):
        if self.placeholder:
            return "?"
        parts = self.name.split()
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()

    @property
    def shared(self):
        """The exact member projection used in the steward's review."""
        fields = {"Life status": self.get_status_display()}
        if self.aliases:
            fields["Also known as"] = self.aliases
        if self.status == self.Status.DECEASED:
            fields.update({"Birth year": self.birth_year, "Death year": self.death_year})
        return fields

    @property
    def private(self):
        fields = {}
        if self.status != self.Status.DECEASED:
            fields["Birth year"] = self.birth_year
        fields["Source"] = self.source
        if self.private_note:
            fields["Private note"] = self.private_note
        return fields

    @property
    def inconsistent(self):
        return self.death_year and self.birth_year and self.death_year < self.birth_year


class Proposal(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RETURNED = "returned", "Returned"
        STALE = "stale", "Stale"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        APPROVED = "approved", "Approved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                               related_name="family_proposals")
    origin_author = models.CharField(max_length=254, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    version = models.PositiveIntegerField(default=1)
    revision_number = models.PositiveIntegerField(default=1)
    reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_proposal_logical")]

    @property
    def author_label(self):
        return self.origin_author or self.author.email or self.author.username

    @property
    def revisable(self):
        return self.status in (self.Status.RETURNED, self.Status.STALE)

    @property
    def withdrawable(self):
        return self.status in (self.Status.PENDING, self.Status.RETURNED, self.Status.STALE)


class ProposalRevision(models.Model):
    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="revisions")
    number = models.PositiveIntegerField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    origin_author = models.CharField(max_length=254, blank=True)
    payload = models.JSONField()
    base_revisions = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def author_label(self):
        return self.origin_author or self.author.email or self.author.username

    class Meta:
        constraints = [models.UniqueConstraint(fields=["proposal", "number"], name="unique_proposal_revision")]


class ProposalDecision(models.Model):
    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="decisions")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254, blank=True)
    action = models.CharField(max_length=16)
    version = models.PositiveIntegerField()
    reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.email or self.actor.username

    class Meta:
        constraints = [models.UniqueConstraint(fields=["proposal", "version"], name="unique_proposal_decision")]


class Relationship(models.Model):
    class Kind(models.TextChoices):
        PARENTAGE = "parentage", "Parent"
        PARTNERSHIP = "partnership", "Partner"
        CARE = "care", "Care"
        RECOGNIZED = "recognized", "Recognized relationship"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4, editable=False)
    archived_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    from_person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="outgoing_relationships")
    to_person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="incoming_relationships")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    union_kind = models.CharField(max_length=16, blank=True, choices=[("marriage","Marriage"),("partnership","Other partnership")])
    parent_role = models.CharField(max_length=24, blank=True)
    basis = models.CharField(max_length=24, blank=True)
    shared = models.BooleanField(default=False)
    source = models.CharField(max_length=300, default="Unknown")
    proposal = models.OneToOneField(Proposal, on_delete=models.PROTECT, null=True)
    extended = models.BooleanField(default=False)
    operation = models.UUIDField(unique=True,null=True,editable=False)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="recorded_extended_relationships")
    origin_recorded_by = models.CharField(max_length=254,blank=True)
    period_key = models.CharField(max_length=80,blank=True,default="")
    start_year = models.PositiveSmallIntegerField(null=True,blank=True)
    end_year = models.PositiveSmallIntegerField(null=True,blank=True)
    end_state = models.CharField(max_length=12,choices=[("unknown","Unknown"),("ongoing","Ongoing"),("ended","Ended")],default="unknown")
    period_shared = models.BooleanField(default=False)
    basis_shared = models.BooleanField(default=False)
    role_shared = models.BooleanField(default=False)
    adoption_origin = models.CharField(max_length=12,blank=True,choices=[("within","Within family"),("outside","Outside family"),("unknown","Unknown")])
    care_kind = models.CharField(max_length=16,blank=True,choices=[("fostering","Fostering"),("guardianship","Guardianship"),("informal","Informal care"),("other","Other care")])
    private_context = models.CharField(max_length=500,blank=True)
    recognized_label = models.CharField(max_length=120,blank=True)
    recognition_scope = models.CharField(max_length=300,blank=True)
    public_context = models.CharField(max_length=300,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_relationship_logical"),
            models.CheckConstraint(condition=~models.Q(from_person=models.F("to_person")),
                                   name="relationship_not_self"),
            models.UniqueConstraint(fields=["workspace", "from_person", "to_person", "kind",
                                            "parent_role", "basis","period_key"], name="unique_relationship_period_assertion"),
        ]

class RelationshipContextRevision(models.Model):
    """Attributable changes to recorded context; original proposal/source stays intact."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    operation = models.UUIDField(unique=True,editable=False)
    relationship = models.ForeignKey(Relationship,on_delete=models.PROTECT,related_name="context_revisions")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    version = models.PositiveIntegerField()
    before = models.JSONField()
    after = models.JSONField()
    source = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.username

    class Meta:
        constraints=[models.UniqueConstraint(fields=["relationship","version"],name="unique_relationship_context_version"),
                     models.UniqueConstraint(fields=["relationship","logical_id"],name="unique_relationship_context_logical")]


class RecordChange(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    operation = models.UUIDField(unique=True,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE)
    person = models.ForeignKey(Person,on_delete=models.PROTECT,null=True,related_name="record_changes")
    relationship = models.ForeignKey(Relationship,on_delete=models.PROTECT,null=True,related_name="record_changes")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    action = models.CharField(max_length=24)
    reason = models.CharField(max_length=500)
    before_revision = models.PositiveIntegerField(null=True)
    after_revision = models.PositiveIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def action_label(self):
        return self.action.replace("-"," ").capitalize()

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.email or self.actor.username

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_change_logical"),
            models.CheckConstraint(condition=(models.Q(person__isnull=False,relationship__isnull=True)|
                models.Q(person__isnull=True,relationship__isnull=False)),name="change_one_target"),
        ]


class LifeEvent(models.Model):
    """One occurrence, with independently preserved accounts of its date."""
    class Kind(models.TextChoices):
        BIRTH = "birth", "Birth"
        DEATH = "death", "Death"
        MOVE = "move", "Move"
        EDUCATION = "education", "Education"
        WORK = "work", "Work"
        OTHER = "other", "Other life event"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4, editable=False)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="life_events")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "logical_id"], name="unique_life_event_logical")]


class LifeClaim(models.Model):
    class Precision(models.TextChoices):
        DAY = "day", "Exact day"
        YEAR = "year", "Year"
        RANGE = "range", "Between years"
        APPROXIMATE = "approximate", "Approximate year"
        UNKNOWN = "unknown", "Unknown"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4, editable=False)
    event = models.ForeignKey(LifeEvent, on_delete=models.PROTECT, related_name="claims")
    precision = models.CharField(max_length=12, choices=Precision.choices)
    wording = models.CharField(max_length=300)
    start_year = models.PositiveSmallIntegerField(null=True)
    end_year = models.PositiveSmallIntegerField(null=True)
    exact_day = models.DateField(null=True)
    source = models.CharField(max_length=500, default="Unknown")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    origin_author = models.CharField(max_length=254,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def author_label(self):
        return self.origin_author or self.author.username

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event","logical_id"],name="unique_life_claim_logical")]


class LifeDecision(models.Model):
    """Every selection or publication decision retains the old decision."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4, editable=False)
    operation = models.UUIDField(unique=True, editable=False)
    event = models.ForeignKey(LifeEvent, on_delete=models.PROTECT, related_name="decisions")
    preferred = models.ForeignKey(LifeClaim, on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    shared = models.BooleanField(default=False)
    reason = models.CharField(max_length=500)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.username

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event","version"],name="unique_life_decision_version")]


class FamilyStory(models.Model):
    """One story has an identity independent of people, proposals and accounts."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE,related_name="stories")
    author = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_author = models.CharField(max_length=254,blank=True)
    status = models.CharField(max_length=12,choices=Proposal.Status.choices,default=Proposal.Status.PENDING)
    version = models.PositiveIntegerField(default=1)
    revision_number = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_story_logical")]


class StoryRevision(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    story = models.ForeignKey(FamilyStory,on_delete=models.CASCADE,related_name="revisions")
    number = models.PositiveIntegerField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_author = models.CharField(max_length=254,blank=True)
    title = models.CharField(max_length=150)
    narrative = models.TextField(max_length=8000)
    narrator = models.CharField(max_length=200,blank=True)
    source = models.CharField(max_length=500,blank=True)
    language = models.CharField(max_length=80,blank=True)
    wording = models.CharField(max_length=300)
    precision = models.CharField(max_length=12,choices=LifeClaim.Precision.choices)
    start_year = models.PositiveSmallIntegerField(null=True)
    end_year = models.PositiveSmallIntegerField(null=True)
    recorded_year = models.PositiveSmallIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def author_label(self):
        return self.origin_author or self.author.email or self.author.username

    class Meta:
        constraints=[models.UniqueConstraint(fields=["story","number"],name="unique_story_revision"),
                     models.UniqueConstraint(fields=["story","logical_id"],name="unique_story_revision_logical")]


class StoryParticipant(models.Model):
    revision = models.ForeignKey(StoryRevision,on_delete=models.CASCADE,related_name="participants")
    person = models.ForeignKey(Person,on_delete=models.PROTECT,related_name="story_participation")
    base_revision = models.PositiveIntegerField()
    base_lifecycle = models.PositiveIntegerField()

    class Meta:
        constraints=[models.UniqueConstraint(fields=["revision","person"],name="unique_story_participant")]


class StoryPlace(models.Model):
    """A private, source-specific place reference; not an inferred geolocation."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    revision = models.ForeignKey(StoryRevision,on_delete=models.CASCADE,related_name="places")
    position = models.PositiveSmallIntegerField()
    wording = models.CharField(max_length=200)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["revision","position"],name="unique_story_place_position"),
                     models.UniqueConstraint(fields=["revision","logical_id"],name="unique_story_place_logical")]


class StoryDecision(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    story = models.ForeignKey(FamilyStory,on_delete=models.CASCADE,related_name="decisions")
    revision = models.ForeignKey(StoryRevision,on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    action = models.CharField(max_length=16)
    reason = models.CharField(max_length=500,blank=True)
    title = models.CharField(max_length=150,blank=True)
    excerpt = models.TextField(max_length=2000,blank=True)
    attribution = models.CharField(max_length=200,blank=True)
    places = models.CharField(max_length=300,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.username

    class Meta:
        constraints=[models.UniqueConstraint(fields=["story","version"],name="unique_story_decision_version"),
                     models.UniqueConstraint(fields=["story","logical_id"],name="unique_story_decision_logical")]


class PortraitAsset(models.Model):
    """Only a normalized, metadata-free still image is retained."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    person = models.ForeignKey(Person,on_delete=models.PROTECT,related_name="portrait_assets")
    author = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="proposed_portraits")
    origin_author = models.CharField(max_length=254,blank=True)
    image = models.BinaryField()
    sha256 = models.CharField(max_length=64)
    size = models.PositiveSmallIntegerField()
    source = models.CharField(max_length=500,blank=True)
    status = models.CharField(max_length=12,choices=Proposal.Status.choices,default=Proposal.Status.PENDING)
    base_version = models.PositiveIntegerField(default=0)
    base_lifecycle = models.PositiveIntegerField()
    review_reason = models.CharField(max_length=500,blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,related_name="reviewed_portraits")
    origin_reviewer = models.CharField(max_length=254,blank=True)
    reviewed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["person","logical_id"],name="unique_portrait_logical")]


class PortraitDecision(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    person = models.ForeignKey(Person,on_delete=models.PROTECT,related_name="portrait_decisions")
    portrait = models.ForeignKey(PortraitAsset,on_delete=models.PROTECT,null=True,related_name="decisions")
    version = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["person","version"],name="unique_portrait_decision_version"),
                     models.UniqueConstraint(fields=["person","logical_id"],name="unique_portrait_decision_logical")]

class ErasureReceipt(models.Model):
    """Content-free receipt; no erased words, source data or media."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    operation = models.UUIDField(unique=True,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE)
    kind = models.CharField(max_length=12,choices=[("story","Story"),("life","Life occurrence"),("portrait","Portrait")])
    target_logical_id = models.UUIDField()
    target_record_id = models.UUIDField(null=True,editable=False)
    # Subject scopes per-person logical identity without personal content.
    subject = models.ForeignKey(Person,on_delete=models.PROTECT,null=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_erasure_logical")]

class HeadDesignation(models.Model):
    """Family-scoped role; never an ancestry edge."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE)
    person = models.ForeignKey(Person,on_delete=models.PROTECT)
    start_year = models.PositiveSmallIntegerField(null=True,blank=True)
    end_year = models.PositiveSmallIntegerField(null=True,blank=True)
    source = models.CharField(max_length=300)
    shared = models.BooleanField(default=False)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="recorded_heads")
    origin_actor = models.CharField(max_length=254,blank=True)
    operation = models.UUIDField(unique=True,editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    archived_at = models.DateTimeField(null=True,blank=True)
    archived_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="archived_heads",null=True)
    origin_archived_actor = models.CharField(max_length=254,blank=True)
    archive_operation = models.UUIDField(unique=True,null=True,editable=False)
    archive_reason = models.CharField(max_length=300,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_head_logical"),
            models.CheckConstraint(condition=models.Q(start_year__isnull=True)|models.Q(end_year__isnull=True)|models.Q(start_year__lte=models.F("end_year")),name="head_period_order")]

class PersonDescriptorRevision(models.Model):
    """Explicit reported descriptor, separately reviewed from names and parent roles."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    person = models.ForeignKey(Person,on_delete=models.PROTECT,related_name="descriptor_revisions")
    kind = models.CharField(max_length=12,choices=[("sex","Reported sex")],default="sex")
    value = models.CharField(max_length=12,choices=[("male","Male"),("female","Female"),("other","Other"),("unknown","Unknown")])
    shared = models.BooleanField(default=False)
    source = models.CharField(max_length=300)
    version = models.PositiveIntegerField()
    operation = models.UUIDField(unique=True,editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["person","kind","version"],name="unique_descriptor_version"),
                     models.UniqueConstraint(fields=["person","logical_id"],name="unique_descriptor_logical")]

class TermDraft(models.Model):
    """Private author's editable definition, never an approved vocabulary version."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    operation = models.UUIDField(unique=True,editable=False)
    vocabulary = models.CharField(max_length=100)
    language = models.CharField(max_length=80,blank=True)
    label = models.CharField(max_length=80)
    meaning = models.CharField(max_length=300)
    bases = models.JSONField(default=list)
    branches = models.JSONField(default=list)
    definitions = models.JSONField(default=list)
    disabled_branches = models.JSONField(default=list)
    focus = models.ForeignKey(Person,on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)
    category = models.ForeignKey("TermCategory",on_delete=models.PROTECT,null=True,blank=True)
    base_publication = models.ForeignKey("TermPublication",on_delete=models.PROTECT,null=True,blank=True,related_name="+")
    derived_from = models.ForeignKey("TermPublication",on_delete=models.PROTECT,null=True,blank=True,related_name="+")

class RecognitionType(models.Model):
    """Workspace-specific typed recognition. Not inferred from private free-text labels."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    normalized_name = models.CharField(max_length=200)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","normalized_name"],name="unique_recognition_name"),
                     models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_recognition_type_logical")]

class RecognitionRevision(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    relationship = models.ForeignKey(Relationship,on_delete=models.PROTECT,related_name="recognition_revisions")
    recognition_type = models.ForeignKey(RecognitionType,on_delete=models.PROTECT)
    shared = models.BooleanField(default=False)
    source = models.CharField(max_length=300)
    version = models.PositiveIntegerField()
    operation = models.UUIDField(unique=True,editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["relationship","version"],name="unique_recognition_revision_version"),
                     models.UniqueConstraint(fields=["relationship","logical_id"],name="unique_recognition_revision_logical")]

class TermException(models.Model):
    """Version-bound explicit exception requested privately, reviewed separately."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    operation = models.UUIDField(unique=True,editable=False)
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE)
    draft = models.ForeignKey(TermDraft,on_delete=models.PROTECT,null=True,related_name="exception_requests")
    category_ref = models.UUIDField()
    draft_version = models.PositiveIntegerField()
    rule_snapshot = models.JSONField()
    rule_digest = models.CharField(max_length=64)
    focus = models.ForeignKey(Person,on_delete=models.PROTECT,related_name="term_exception_focus")
    target = models.ForeignKey(Person,on_delete=models.PROTECT,related_name="term_exception_target")
    effect = models.CharField(max_length=12,choices=[("include","Include"),("exclude","Exclude")])
    source = models.CharField(max_length=300)
    reason = models.CharField(max_length=300)
    base_versions = models.JSONField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="authored_term_exceptions")
    origin_author = models.CharField(max_length=254,blank=True)
    status = models.CharField(max_length=12,choices=[("pending","Pending"),("approved","Approved"),("declined","Declined")],default="pending")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="reviewed_term_exceptions",null=True)
    origin_reviewer = models.CharField(max_length=254,blank=True)
    review_reason = models.CharField(max_length=300,blank=True)
    reviewed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_term_exception_logical"),
                     models.CheckConstraint(condition=~models.Q(focus=models.F("target")),name="term_exception_not_self")]

class TermVocabulary(models.Model):
    """A family-owned vocabulary; editions attach immutable category versions."""
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    workspace=models.ForeignKey(Workspace,on_delete=models.CASCADE)
    name=models.CharField(max_length=100)
    language=models.CharField(max_length=80,blank=True)
    normalized_name=models.CharField(max_length=200)
    normalized_language=models.CharField(max_length=160,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","normalized_name","normalized_language"],name="unique_vocabulary_scope"),
                     models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_vocabulary_logical")]

class TermCategory(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    vocabulary=models.ForeignKey(TermVocabulary,on_delete=models.CASCADE,related_name="categories")
    class Meta:
        constraints=[models.UniqueConstraint(fields=["vocabulary","logical_id"],name="unique_category_logical")]

class TermPublication(models.Model):
    """A submitted exact rule; approved rows become immutable numbered versions."""
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    workspace=models.ForeignKey(Workspace,on_delete=models.CASCADE)
    category=models.ForeignKey(TermCategory,on_delete=models.PROTECT,null=True,related_name="publications")
    draft=models.ForeignKey(TermDraft,on_delete=models.PROTECT,null=True,related_name="publication_requests")
    draft_ref=models.UUIDField()
    draft_version=models.PositiveIntegerField()
    base_publication=models.ForeignKey("self",on_delete=models.PROTECT,null=True,related_name="+")
    derived_from=models.ForeignKey("self",on_delete=models.PROTECT,null=True,related_name="+")
    rule_snapshot=models.JSONField()
    rule_digest=models.CharField(max_length=64)
    focus=models.ForeignKey(Person,on_delete=models.PROTECT,related_name="term_publication_focus")
    exceptions=models.ManyToManyField(TermException,blank=True,related_name="published_versions")
    change_note=models.CharField(max_length=300)
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="term_publications_authored")
    origin_author=models.CharField(max_length=254,blank=True)
    reviewer=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,related_name="term_publications_reviewed")
    origin_reviewer=models.CharField(max_length=254,blank=True)
    review_reason=models.CharField(max_length=300,blank=True)
    review_digest=models.CharField(max_length=64,blank=True)
    status=models.CharField(max_length=12,choices=[("pending","Pending"),("approved","Published"),("declined","Declined"),("withdrawn","Withdrawn")],default="pending")
    number=models.PositiveIntegerField(null=True)
    created_at=models.DateTimeField(auto_now_add=True)
    reviewed_at=models.DateTimeField(null=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_publication_logical"),
                     models.UniqueConstraint(fields=["category","number"],name="unique_category_version"),
                     models.CheckConstraint(condition=(models.Q(status="approved",category__isnull=False,number__isnull=False,reviewer__isnull=False,reviewed_at__isnull=False)|~models.Q(status="approved")&models.Q(number__isnull=True)),name="publication_number_on_approval")]

class VocabularyEdition(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    vocabulary=models.ForeignKey(TermVocabulary,on_delete=models.CASCADE,related_name="editions")
    number=models.PositiveIntegerField()
    changed_version=models.OneToOneField(TermPublication,on_delete=models.PROTECT,related_name="edition_created")
    versions=models.ManyToManyField(TermPublication,related_name="editions")
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["vocabulary","number"],name="unique_vocabulary_edition"),
                     models.UniqueConstraint(fields=["vocabulary","logical_id"],name="unique_vocabulary_edition_logical")]

class FamilySelection(models.Model):
    """Stable named family view, never a copy of any underlying person."""
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    workspace=models.ForeignKey(Workspace,on_delete=models.CASCADE,related_name="family_selections")
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_family_selection_logical")]

class FamilySelectionRevision(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    selection=models.ForeignKey(FamilySelection,on_delete=models.CASCADE,related_name="revisions")
    version=models.PositiveIntegerField()
    name=models.CharField(max_length=100)
    recipe=models.JSONField()
    shared=models.BooleanField(default=False)
    source=models.CharField(max_length=300)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor=models.CharField(max_length=254,blank=True)
    operation=models.UUIDField(unique=True,editable=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["selection","version"],name="unique_selection_version"),
                     models.UniqueConstraint(fields=["selection","logical_id"],name="unique_selection_revision_logical")]

class FamilyGroup(models.Model):
    """A stable combined view; family and person identities remain independent."""
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    workspace=models.ForeignKey(Workspace,on_delete=models.CASCADE,related_name="family_groups")
    class Meta:
        constraints=[models.UniqueConstraint(fields=["workspace","logical_id"],name="unique_family_group_logical")]

class FamilyGroupRevision(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    group=models.ForeignKey(FamilyGroup,on_delete=models.CASCADE,related_name="revisions")
    archived=models.BooleanField(default=False)
    version=models.PositiveIntegerField()
    name=models.CharField(max_length=100)
    recipe=models.JSONField()
    shared=models.BooleanField(default=False)
    source=models.CharField(max_length=300)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor=models.CharField(max_length=254,blank=True)
    operation=models.UUIDField(unique=True,editable=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["group","version"],name="unique_group_version"),
                     models.UniqueConstraint(fields=["group","logical_id"],name="unique_group_revision_logical")]


class RelationshipTimingRevision(models.Model):
    """An accepted effective-time account, independent of the original link."""
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id = models.UUIDField(default=uuid.uuid4,editable=False)
    operation = models.UUIDField(unique=True,editable=False)
    relationship = models.ForeignKey(Relationship,on_delete=models.PROTECT,related_name="timing_revisions")
    version = models.PositiveIntegerField()
    start = models.JSONField()
    end = models.JSONField()
    end_state = models.CharField(max_length=12,choices=[("unknown","Unknown"),("ongoing","Ongoing"),("ended","Ended")],default="unknown")
    shared = models.BooleanField(default=False)
    source = models.CharField(max_length=500)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor = models.CharField(max_length=254,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.username

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["relationship","version"],name="unique_timing_version"),
            models.UniqueConstraint(fields=["relationship","logical_id"],name="unique_timing_logical"),
        ]


class PlaceRecord(models.Model):
    """One independently recorded place occurrence, never inferred from another."""
    class Kind(models.TextChoices):
        RESIDENCE="residence","Residence"
        MOVE="move","Move"
        DEATH="death","Death place"
        BURIAL="burial","Burial place"
        MEMORIAL="memorial","Memorial"

    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    person=models.ForeignKey(Person,on_delete=models.PROTECT,related_name="place_records")
    kind=models.CharField(max_length=12,choices=Kind.choices)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["person","logical_id"],name="unique_place_logical")]


class PlaceRevision(models.Model):
    """Review history, with separately stored broad fields and no derived public pin."""
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    logical_id=models.UUIDField(default=uuid.uuid4,editable=False)
    operation=models.UUIDField(unique=True,editable=False)
    place=models.ForeignKey(PlaceRecord,on_delete=models.PROTECT,related_name="revisions")
    version=models.PositiveIntegerField()
    original=models.CharField(max_length=300)
    private_lat=models.CharField(max_length=16,null=True,blank=True)
    private_lon=models.CharField(max_length=16,null=True,blank=True)
    start=models.JSONField()
    end=models.JSONField()
    end_state=models.CharField(max_length=12,choices=[("unknown","Unknown"),("ongoing","Ongoing"),("ended","Ended")],default="unknown")
    precision=models.CharField(max_length=12,choices=[("private","Stewards only"),("country","Country only"),("area","Broad area")],default="private")
    country=models.CharField(max_length=100,blank=True)
    area=models.CharField(max_length=150,blank=True)
    public_lat=models.CharField(max_length=16,null=True,blank=True)
    public_lon=models.CharField(max_length=16,null=True,blank=True)
    confirmed_area=models.BooleanField(default=False)
    source=models.CharField(max_length=500)
    archived=models.BooleanField(default=False)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    origin_actor=models.CharField(max_length=254,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)

    @property
    def actor_label(self):
        return self.origin_actor or self.actor.username

    class Meta:
        constraints=[
            models.UniqueConstraint(fields=["place","version"],name="unique_place_version"),
            models.UniqueConstraint(fields=["place","logical_id"],name="unique_place_revision_logical"),
        ]
