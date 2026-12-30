"""MID-103–104 acceptance examples: pending state before accepted publication."""
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from .models import Membership, Person, ProfileRevision, Workspace

@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ContributionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("owner@example.test")
        self.author = User.objects.create_user("author@example.test")
        self.other = User.objects.create_user("other@example.test")
        self.second = User.objects.create_user("second@example.test")
        self.client.force_login(self.owner)
        self.base = self.client.post("/workspaces/new/", {"name": "Fictional family"}).url
        self.workspace = Workspace.objects.get()
        for account, role in [(self.author, "relative"), (self.other, "relative"), (self.second, "steward")]:
            Membership.objects.create(workspace=self.workspace, account=account, role=role)
        self.relative = Client(); self.relative.force_login(self.author)
        self.another = Client(); self.another.force_login(self.other)
        self.reviewer = Client(); self.reviewer.force_login(self.second)
        self.tariro = self.person("Tariro")

    def person(self, name):
        preview = self.client.post(self.base + "people/new/", {"name": name}).url
        result = self.client.post(preview, {"action": "confirm"}).url
        return Person.objects.get(pk=result.rstrip("/").split("/")[-1])

    def propose(self, **overrides):
        from .models import Proposal
        payload = {"operation": str(uuid4()), "kind": "linked_new", "anchor": str(self.tariro.pk),
                   "direction": "parent", "parent_role": "mother", "basis": "birth",
                   "name": "Rudo", "status": "unknown", "birth_year": 1970,
                   "source": "Oral account", "private_note": "Private evidence"}
        payload.update(overrides)
        response = self.relative.post(self.base + "proposals/new/", payload)
        self.assertEqual(response.status_code, 302, response.content[:300])
        return Proposal.objects.latest("created_at")

    def url(self, proposal):
        return self.base + f"proposals/{proposal.pk}/"

    def decision(self, proposal, action, client=None, version=None, **extra):
        return (client or self.client).post(self.url(proposal) + "review/", {
            "action": action, "version": proposal.version if version is None else version,
            "reason": "Please clarify the account" if action in ("return","decline") else "",
            "share_link": "on", **extra,
        })

    def test_ac105_pending_receipt_and_scoped_review(self):
        from .models import Relationship
        p = self.propose()
        self.assertContains(self.relative.get(self.url(p)), "Pending")
        self.assertNotContains(self.relative.get(self.url(p)), "Private evidence")
        self.assertNotContains(self.another.get(self.base), "Rudo")
        self.assertEqual(self.another.get(self.url(p)).status_code, 404)
        self.assertContains(self.client.get(self.url(p)), "Private evidence")
        self.assertContains(self.client.get(self.url(p)), "Rudo")
        self.assertEqual(self.decision(p, "approve", client=self.relative).status_code, 404)
        self.assertEqual(Person.objects.count(), 1)
        self.assertFalse(Relationship.objects.exists())

    def test_ac106_return_resubmit_decline_and_withdraw(self):
        from .models import ProposalRevision
        p = self.propose()
        self.assertEqual(self.decision(p, "return").status_code, 302)
        self.assertContains(self.relative.get(self.url(p)), "Please clarify the account")
        p.refresh_from_db()
        r = self.relative.post(self.url(p) + "edit/", {"kind": "linked_new", "version": p.version,
            "anchor": str(self.tariro.pk), "direction": "parent", "parent_role": "mother",
            "basis": "birth", "name": "Rudo corrected", "source": "Second account"})
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.status, "pending")
        self.assertEqual(ProposalRevision.objects.filter(proposal=p).count(), 2)
        self.assertEqual(self.decision(p, "decline").status_code, 302)
        self.assertContains(self.relative.get(self.url(p)), "Declined")
        self.assertEqual(Person.objects.count(), 1)
        separate = self.propose()
        self.assertEqual(self.relative.post(self.url(separate) + "withdraw/", {"version": separate.version}).status_code, 302)
        self.assertEqual(self.decision(separate, "approve").status_code, 409)
        self.assertEqual(Person.objects.count(), 1)

    def test_ac107_atomic_and_idempotent(self):
        from .models import Relationship, ProposalDecision
        p = self.propose()
        self.assertEqual(self.decision(p, "approve").status_code, 302)
        self.assertEqual(self.decision(p, "approve").status_code, 302)
        self.assertEqual(Person.objects.count(), 2)
        self.assertEqual(Relationship.objects.count(), 1)
        self.assertEqual(ProposalDecision.objects.filter(proposal=p, action="approve").count(), 1)
        self.assertContains(self.another.get(self.base), "Rudo")
        self.assertNotContains(self.another.get(self.base), "1970")
        self.assertEqual(Relationship.objects.get().to_person_id, self.tariro.pk)

    def test_ac108_stale_revision_and_terminal_decision(self):
        from .models import Proposal
        p = self.propose()
        correction = self.propose(kind="correction", anchor=str(self.tariro.pk),
            name="Tariro revised", aliases="Tari", source="Correction")
        self.assertEqual(self.decision(correction, "approve").status_code, 302)
        self.assertEqual(self.decision(p, "approve").status_code, 409)
        p.refresh_from_db()
        self.assertEqual(p.status, Proposal.Status.STALE)
        self.assertContains(self.another.get(self.base), "Tariro revised")
        self.assertEqual(self.decision(correction, "decline", client=self.reviewer).status_code, 409)
        self.assertEqual(Person.objects.count(), 1)

    def test_ac109_cycle_duplicate_and_rollback(self):
        from .models import Relationship
        p = self.propose()
        self.assertEqual(self.decision(p, "approve").status_code, 302)
        rudo = Relationship.objects.get().from_person
        duplicate = self.propose(kind="linked_existing", existing=str(rudo.pk))
        self.assertEqual(self.decision(duplicate, "approve").status_code, 409)
        cycle = self.propose(kind="linked_existing", existing=str(rudo.pk),
                             direction="child", parent_role="unspecified")
        self.assertEqual(self.decision(cycle, "approve").status_code, 409)
        next_proposal = self.propose()
        with patch("families.contributions.Relationship.objects.create", side_effect=RuntimeError("forced test rollback")):
            self.assertEqual(self.decision(next_proposal, "approve").status_code, 409)
        self.assertEqual(Person.objects.count(), 2)
        self.assertEqual(Relationship.objects.count(), 1)
        next_proposal.refresh_from_db()
        self.assertEqual(next_proposal.status, "pending")


    def test_ac109_invalid_endpoints_and_idempotent_submission(self):
        from .models import Proposal
        op = str(uuid4())
        p = self.propose(operation=op)
        again = self.propose(operation=op)
        self.assertEqual(p.pk, again.pk)
        self.assertEqual(Proposal.objects.count(), 1)
        payload = {"operation":str(uuid4()),"kind":"linked_existing",
                   "direction":"parent","anchor":str(self.tariro.pk),
                   "existing":str(self.tariro.pk),"basis":"birth","source":"Test"}
        self.assertContains(self.relative.post(self.base + "proposals/new/",payload), "Select two different people")
        payload["existing"] = str(uuid4())
        self.assertEqual(self.relative.post(self.base + "proposals/new/",payload).status_code,200)
        self.assertEqual(Proposal.objects.count(),1)

    def test_ac104_relationship_visibility_both_roles(self):
        from .models import Relationship
        p = self.propose()
        self.assertEqual(self.decision(p,"approve",share_link="").status_code,302)
        profile = self.tariro.get_absolute_url()
        self.assertNotContains(self.relative.get(profile),"Rudo")
        self.assertContains(self.client.get(profile),"Rudo")
        self.assertContains(self.client.get(profile),"Oral account")
        visible = self.propose(name="Chipo")
        self.assertEqual(self.decision(visible,"approve").status_code,302)
        self.assertContains(self.relative.get(profile),"Chipo")
        self.assertNotContains(self.relative.get(profile),"Oral account")
        self.assertNotContains(self.relative.get(profile),"mother")
        self.assertEqual(Relationship.objects.count(),2)


    def test_ac105_recorded_year_discrepancy_requires_two_acknowledgements(self):
        from .models import Proposal
        payload = {"operation":str(uuid4()),"kind":"new","name":"Uncertain account",
                   "status":"deceased","birth_year":1990,"death_year":1980,"source":"Oral memory"}
        self.assertContains(self.relative.post(self.base+"proposals/new/",payload),"acknowledge the discrepancy")
        self.assertFalse(Proposal.objects.exists())
        payload["acknowledge_years"] = "on"
        self.assertEqual(self.relative.post(self.base+"proposals/new/",payload).status_code,302)
        p = Proposal.objects.get()
        self.assertEqual(self.decision(p,"approve").status_code,409)
        self.assertEqual(self.decision(p,"approve",acknowledge_years="on").status_code,302)
        self.assertTrue(ProfileRevision.objects.get(name="Uncertain account").inconsistent)

    def test_ac102_revocation_and_workspace_scope(self):
        p = self.propose()
        other_workspace = Workspace.objects.create(name="Separate fictional workspace")
        Membership.objects.create(workspace=other_workspace,account=self.owner,role="steward")
        other_url = other_workspace.get_absolute_url()+f"proposals/{p.pk}/"
        self.assertEqual(self.client.get(other_url).status_code,404)
        Membership.objects.filter(workspace=self.workspace,account=self.author).update(active=False)
        self.assertEqual(self.relative.get(self.url(p)).status_code,404)
        self.assertEqual(self.decision(p,"approve").status_code,409)
        self.assertEqual(Person.objects.count(),1)

    def test_ac111_explicit_marriage_published_and_broad_only(self):
        from .models import Relationship
        partner=self.person("Farai")
        proposal=self.propose(kind="linked_existing",existing=str(partner.pk),direction="partner",
                              union_kind="marriage",source="Private wedding account")
        self.assertEqual(self.decision(proposal,"approve").status_code,302)
        relationship=Relationship.objects.get()
        self.assertEqual(relationship.union_kind,"marriage")
        self.assertEqual(relationship.parent_role,"")
        self.assertEqual(relationship.basis,"")
        page=self.relative.get(self.tariro.get_absolute_url())
        self.assertContains(page,"Spouse")
        self.assertNotContains(page,"Private wedding account")
        evidence=self.relative.get(self.base+f"relationships/{relationship.pk}/")
        self.assertContains(evidence,"Marriage")
        self.assertNotContains(evidence,"Private wedding account")
