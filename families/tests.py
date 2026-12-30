"""MID-101 public, stewardship and isolation contracts. Only fictional records."""
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class FirstProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.steward = get_user_model().objects.create_user(username="one@example.test")
        cls.other = get_user_model().objects.create_user(username="two@example.test")

    def setUp(self):
        self.client.force_login(self.steward)
        self.base = self.client.post("/workspaces/new/", {"name": "Example family"}).url
        self.new = self.base + "people/new/"

    def preview(self, **fields):
        return self.client.post(self.new, fields).url

    def test_ac101_named_profile_requires_confirmation_then_survives_new_session(self):
        from .models import Membership, Person, ProfileRevision

        self.assertEqual(Membership.objects.get().role, "steward")
        self.assertContains(self.client.get(self.base), "Add a person")
        self.assertContains(self.client.post(self.new, {"name": "  "}), "Enter a name")
        review = self.preview(name="Tariro")
        self.assertContains(self.client.get(review), "Tariro")
        self.assertFalse(Person.objects.exists())
        saved = self.client.post(review, {"action": "confirm", "name": "Substituted"})
        self.assertEqual(self.client.post(review, {"action": "confirm"}).url, saved.url)
        revision = ProfileRevision.objects.get()
        self.assertEqual((revision.number, revision.author), (1, self.steward))
        self.assertEqual(revision.name, "Tariro")
        self.assertIsNone(revision.birth_year)
        self.assertIn(str(Person.objects.get().pk), saved.url)
        self.client.logout()
        self.client.force_login(self.steward)
        page = self.client.get(saved.url)
        self.assertContains(page, "Tariro")
        self.assertContains(page, "Unknown", count=None)
        self.assertContains(page, "avatar")
        self.assertIn("no-store", page["Cache-Control"])

    def test_ac101_placeholder_and_date_validation(self):
        page = self.client.post(self.new, {"name": "Rudo", "birth_year": "nineteen"})
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.context["form"].errors.get("birth_year"))
        review = self.preview(placeholder="on")
        self.assertContains(self.client.get(review), "Unnamed person")
        self.assertContains(self.client.post(review, {"action": "confirm"}, follow=True),
                            "Unnamed person")

    def test_ac101_cancel_and_replaced_preview_cannot_publish(self):
        from .models import Person

        older = self.preview(name="Tariro")
        current = self.preview(name="Rudo")
        self.assertEqual(self.client.post(older, {"action": "confirm"}).status_code, 409)
        self.client.post(current, {"action": "cancel"})
        self.assertEqual(self.client.post(current, {"action": "confirm"}).status_code, 409)
        self.assertFalse(Person.objects.exists())

    def test_ac101_workspace_and_membership_are_atomic(self):
        from .models import Workspace

        with patch("families.models.Membership.save", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                self.client.post("/workspaces/new/", {"name": "Never visible"})
        self.assertEqual(Workspace.objects.count(), 1)

    def test_ac102_workspace_scope_for_all_available_endpoints(self):
        from .models import Person

        url = self.preview(name="Private profile", private_note="Confidential")
        profile = self.client.post(url, {"action": "confirm"}).url
        pending = self.preview(name="Private draft")
        self.client.force_login(self.other)
        own = self.client.post("/workspaces/new/", {"name": "Other workspace"}).url
        self.assertNotContains(self.client.get("/"), "Example family")
        for path in (self.base, profile, pending, self.new, profile.replace(self.base, own)):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 404)
            self.assertNotIn(b"Private", response.content)
        self.assertEqual(self.client.post(self.new, {"name": "Invalid"}).status_code, 404)
        self.assertEqual(self.client.post(pending, {"action": "confirm"}).status_code, 404)
        self.assertEqual(self.client.get(own + "people/" + str(uuid.uuid4()) + "/").status_code, 404)
        self.client.logout()
        for path in (self.base, profile, pending, self.new):
            self.assertTrue(self.client.get(path).url.startswith("/sign-in/"))
            self.assertTrue(self.client.post(path).url.startswith("/sign-in/"))
        self.assertEqual(Person.objects.count(), 1)

    def test_ac102_role_change_during_review(self):
        from .models import Membership, Person

        review = self.preview(name="Tariro")
        Membership.objects.update(role="relative")
        self.assertEqual(self.client.post(review, {"action": "confirm"}).status_code, 404)
        self.assertFalse(Person.objects.exists())

    def test_ac102_csrf_on_workspace_creation(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.steward)
        self.assertEqual(browser.post("/workspaces/new/", {"name": "Example"}).status_code, 403)

    def test_ac116_manifest_and_public_worker(self):
        manifest = self.client.get("/manifest.webmanifest").json()
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/")
        self.assertTrue({"192x192", "512x512"} <= {i["sizes"] for i in manifest["icons"]})
        self.assertContains(Client().get("/sw.js"), "offline")

    def test_ac101_discrepancy_needs_confirmation_and_preserves_source(self):
        from .models import Person, ProfileRevision

        review = self.preview(name="Rudo", birth_year=1942, death_year=1940,
                              status="deceased", source="Oral account", private_note="Check date")
        self.assertContains(self.client.post(review, {"action": "confirm"}), "discrepancy")
        self.assertFalse(Person.objects.exists())
        self.client.post(review, {"action": "confirm", "acknowledge": "on"})
        revision = ProfileRevision.objects.get()
        self.assertTrue(revision.inconsistent)
        self.assertEqual(revision.shared["Death year"], 1940)
        self.assertEqual(revision.private, {"Source": "Oral account", "Private note": "Check date"})

    def test_ac101_failed_revision_rolls_back_and_can_be_retried(self):
        from .models import Person

        review = self.preview(name="Tariro")
        with patch("families.models.ProfileRevision.save", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                self.client.post(review, {"action": "confirm"})
        self.assertFalse(Person.objects.exists())
        self.assertEqual(self.client.post(review, {"action": "confirm"}).status_code, 302)
        self.assertEqual(Person.objects.count(), 1)

    def test_ac101_login_registration_and_case_insensitive_email(self):
        self.client.logout()
        fields = {"email": "First@EXAMPLE.test", "password": "dummy-test-phrase-164"}
        self.assertRedirects(self.client.post("/register/", fields), "/workspaces/new/")
        self.client.post("/sign-out/")
        self.assertContains(self.client.post("/register/", fields), "already registered")
        self.assertContains(self.client.post("/sign-in/", {
            "username": fields["email"], "password": "incorrect"}), "Check your email")
        self.assertEqual(self.client.post("/sign-in/", {
            "username": fields["email"], "password": fields["password"]}).status_code, 302)
