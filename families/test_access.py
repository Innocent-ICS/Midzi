"""MID-102. Invitations must work only for their recipient and their workspace."""
from datetime import timedelta
import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Membership, ProfileRevision, Workspace


def account(name):
    address = name + "@example.test"
    return get_user_model().objects.create_user(username=address, email=address)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AccessTests(TestCase):
    def setUp(self):
        self.owner = account("owner")
        self.family = account("relative")
        self.other = account("outsider")
        self.client.force_login(self.owner)
        self.base = self.client.post("/workspaces/new/", {"name": "Moyo archive"}).url
        self.workspace = Workspace.objects.get()
        self.access = self.base + "access/"
        self.guest = Client()
        self.guest.force_login(self.family)

    def invite(self):
        response = self.client.post(self.access, {"email": "RELATIVE@example.test"})
        self.assertEqual(response.status_code, 302)
        message = mail.outbox[-1]
        self.assertEqual(message.to, [self.family.email])
        self.assertNotIn(self.workspace.name, message.body + message.subject)
        self.assertIn("/join/", message.body)
        code = re.search(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}", message.body)[0]
        self.assertNotContains(self.client.get(self.access), code)
        return code

    def accept(self, code):
        return self.guest.post("/join/", {"code": code})

    def refuse(self, code):
        result = self.accept(code)
        self.assertContains(result, "Invitation unavailable")
        self.assertNotContains(result, self.workspace.name)
        self.assertNotContains(result, code)

    def member(self):
        return Membership.objects.get(account=self.family, workspace=self.workspace)

    def change_url(self, member, action):
        return self.access + f"members/{member.pk}/{action}/"

    def change(self, member, action):
        return self.client.post(self.change_url(member, action), {"version": member.version})

    def test_ac103_intended_recipient_single_use_and_revocation(self):
        code = self.invite()
        self.assertEqual(self.guest.get(self.base).status_code, 404)
        self.guest.force_login(self.other)
        self.refuse(code)
        self.guest.force_login(self.family)
        self.assertRedirects(self.accept(code.lower().replace("-", " ")), self.base)
        self.refuse(code)
        self.assertEqual(self.member().role, "relative")
        self.assertContains(self.client.get(self.access), "Accepted")
        self.assertEqual(self.change(self.member(), "remove").status_code, 302)
        self.assertEqual(self.guest.get(self.base).status_code, 404)
        self.assertEqual(self.guest.post(self.base + "people/new/", {"name": "Rudo"}).status_code, 404)
        self.refuse(code)
        self.assertFalse(self.member().active)

    def test_ac103_expired_and_withdrawn(self):
        from .models import Invitation

        code = self.invite()
        invite = Invitation.objects.get()
        self.client.post(self.access + f"invitations/{invite.pk}/withdraw/")
        self.refuse(code)
        self.assertContains(self.client.get(self.access), "Withdrawn")
        code = self.invite()
        Invitation.objects.filter(withdrawn_at=None).update(expires_at=timezone.now())
        self.assertContains(self.client.get(self.access), "Expired")
        self.refuse(code)
        self.assertEqual(Membership.objects.count(), 1)

    def test_ac118_resend_mail_failure_and_duplicate(self):
        from .models import Invitation

        with patch("django.core.mail.message.EmailMessage.send", side_effect=OSError):
            self.assertContains(self.client.post(self.access, {"email": self.family.email}),
                                "couldn’t send")
        self.assertFalse(Invitation.objects.exists())
        old = self.invite()
        self.client.post(self.access, {"email": self.family.email})
        self.assertEqual(len(mail.outbox), 1)
        url = self.access + f"invitations/{Invitation.objects.get().pk}/resend/"
        with patch("django.core.mail.message.EmailMessage.send", return_value=0):
            self.client.post(url)
        self.assertIsNone(Invitation.objects.get().withdrawn_at)
        self.client.post(url)
        self.assertEqual(len(mail.outbox), 2)
        self.refuse(old)
        fresh = re.search(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}", mail.outbox[-1].body)[0]
        self.assertEqual(self.accept(fresh).status_code, 302)
        self.client.post(self.access, {"email": self.family.email})
        self.assertEqual(len(mail.outbox), 2)

    def test_ac104_no_private_data_in_relative_views(self):
        paths = {}
        for status in ("living", "unknown", "deceased"):
            review = self.client.post(self.base + "people/new/", {
                "name": "Rudo " + status, "aliases": "Mai Rudo", "status": status,
                "birth_year": 1942 if status == "deceased" else 1983,
                "death_year": 2001 if status == "deceased" else "",
                "source": "Original interview", "private_note": "Steward notebook",
            }).url
            paths[status] = self.client.post(review, {"action": "confirm"}).url
        self.accept(self.invite())
        for url in [self.base, *paths.values()]:
            response = self.guest.get(url)
            self.assertContains(response, "Rudo")
            self.assertIn("no-store", response["Cache-Control"])
            for private in ("1983", "Steward notebook", "Original interview", self.owner.email,
                            "Revision 1", "Stewards only", "Manage access", "Add a person"):
                self.assertNotContains(response, private)
        self.assertContains(self.guest.get(paths["living"]), "Mai Rudo")
        self.assertContains(self.guest.get(paths["deceased"]), "1942")
        self.assertContains(self.guest.get(paths["deceased"]), "2001")
        self.assertContains(self.client.get(paths["living"]), "1983")
        self.assertContains(self.client.get(paths["living"]), "Original interview")
        self.assertEqual(self.guest.get(self.access).status_code, 404)
        self.assertEqual(self.guest.post(self.access, {"email": self.other.email}).status_code, 404)
        self.assertEqual(self.guest.get(self.base + "people/new/").status_code, 404)
        self.assertEqual(ProfileRevision.objects.count(), 3)
        self.assertEqual(len(mail.outbox), 1)

    def test_ac104_last_steward_and_workspace_boundaries(self):
        owner = Membership.objects.get()
        for action in ("demote", "remove"):
            self.assertEqual(self.change(owner, action).status_code, 409)
        owner.refresh_from_db()
        self.assertTrue(owner.active)
        self.assertEqual(owner.role, "steward")
        other_base = self.client.post("/workspaces/new/", {"name": "Separate family"}).url
        other_member = Membership.objects.get(workspace__name="Separate family")
        self.assertEqual(self.change(other_member, "remove").status_code, 404)
        self.assertEqual(self.client.get(other_base).status_code, 200)
        self.invite()
        from .models import Invitation
        action = f"access/invitations/{Invitation.objects.get().pk}/withdraw/"
        self.assertEqual(self.client.post(other_base + action).status_code, 404)
        self.assertEqual(self.client.get(self.base + action).status_code, 405)
        self.assertIsNone(Invitation.objects.get().withdrawn_at)

    def test_ac119_changes_apply_to_existing_sessions_and_stale_forms(self):
        self.accept(self.invite())
        member = self.member()
        self.assertEqual(self.guest.post(self.change_url(member, "promote"),
                                         {"version": member.version}).status_code, 404)
        self.assertEqual(self.change(member, "promote").status_code, 302)
        self.assertEqual(self.guest.get(self.access).status_code, 200)
        self.assertEqual(self.change(member, "remove").status_code, 409)
        self.change(self.member(), "demote")
        self.assertEqual(self.guest.get(self.access).status_code, 404)
        self.assertEqual(self.guest.get(self.base).status_code, 200)
        self.change(self.member(), "promote")
        self.change(self.member(), "remove")
        self.assertEqual(self.guest.get(self.base).status_code, 404)
        self.assertEqual(self.accept(self.invite()).status_code, 302)
        self.assertEqual(self.member().pk, member.pk)
        self.assertEqual(self.member().role, "relative")
        self.assertEqual(self.change(member, "promote").status_code, 409)
