"""AC-203: one fictional approved account, several profiles, safe attributed excerpt."""
import uuid
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from .models import Membership, Person, ProfileRevision, Workspace

class StoryTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("story-steward@example.test")
        self.writer=get_user_model().objects.create_user("story-writer@example.test")
        self.reader=get_user_model().objects.create_user("story-reader@example.test")
        self.w=Workspace.objects.create(name="Fictional story family")
        for account,role in [(self.owner,"steward"),(self.writer,"relative"),(self.reader,"relative")]:
            Membership.objects.create(workspace=self.w,account=account,role=role)
        self.client.force_login(self.owner)
        self.relative=Client();self.relative.force_login(self.writer)
        self.other=Client();self.other.force_login(self.reader)
        self.people=[]
        for name in ("Rudo","Simba"):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name,status="deceased")
            self.people.append(p)
        self.stories=self.w.get_absolute_url()+"stories/"

    def payload(self,**overrides):
        return dict(operation=str(uuid.uuid4()),participants=[str(p.pk) for p in self.people],
            title="Private story title",narrative="Fictional confidential account",narrator="Fictional private narrator",
            source="Private fictional citation",language="Shona",wording="in 1970",precision="year",start_year=1970,
            recorded_year=2024,places="Fictional private Place A\nFictional private Place B") | overrides

    def submit(self,**overrides):
        payload=self.payload()
        payload.update(overrides)
        res=self.relative.post(self.stories+"new/",payload)
        self.assertEqual(res.status_code,302,res.content[:500])
        return res.url

    def approve(self,url,**overrides):
        payload=dict(action="approve",version=1,title="A family move",excerpt="The family moved together.",
            attribution="Family oral history",places="Zimbabwe",reason="Reviewed safe account")
        payload.update(overrides)
        return self.client.post(url+"review/",payload)

    def test_ac203_approved_story_appears_on_both_profiles(self):
        url=self.submit()
        self.assertEqual(self.other.get(url).status_code,404)
        self.assertNotContains(self.relative.get(url),"Fictional confidential account")
        self.assertContains(self.client.get(url),"Fictional confidential account")
        self.assertContains(self.client.get(url),"Fictional private Place B")
        self.assertEqual(self.approve(url).status_code,302)
        self.assertEqual(self.approve(url).status_code,302)
        for p in self.people:
            page=self.other.get(p.get_absolute_url())
            self.assertContains(page,"A family move")
            self.assertContains(page,"1970")
            self.assertContains(page,url)
            self.assertNotContains(page,"Fictional private")
        public=self.other.get(url)
        for value in ("A family move","The family moved together.","Family oral history","1970","2024","Zimbabwe"):
            self.assertContains(public,value)
        for value in ("Fictional confidential account","Fictional private narrator","Private fictional citation","story-writer@example.test","Private story title"):
            self.assertNotContains(public,value)
        archive=self.client.post(self.w.get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(archive.status_code,200)
        import json
        doc=json.loads(archive.content)
        self.assertEqual(doc["version"],2)
        self.assertEqual(doc["payload"]["r2"]["stories"][0]["revisions"][0]["narrative"],"Fictional confidential account")

    def test_stale_review_and_foreign_participant(self):
        foreign=Workspace.objects.create(name="Other family")
        outsider=Person.objects.create(workspace=foreign,operation=uuid.uuid4())
        self.assertEqual(self.relative.post(self.stories+"new/",self.payload(participants=[str(outsider.pk)])).status_code,400)
        url=self.submit()
        ProfileRevision.objects.create(person=self.people[0],number=2,author=self.owner,name="Rudo revised",status="deceased")
        self.assertEqual(self.approve(url).status_code,409)
        self.assertEqual(self.other.get(url).status_code,404)
        self.assertEqual(self.relative.post(url+"review/",{"action":"approve","version":1}).status_code,404)

    def test_archive_participant_hides_approved_story_from_every_member_view(self):
        from django.utils import timezone
        url=self.submit()
        self.assertEqual(self.approve(url).status_code,302)
        self.people[1].archived_at=timezone.now();self.people[1].save(update_fields=["archived_at"])
        self.assertEqual(self.other.get(url).status_code,404)
        self.assertNotContains(self.other.get(self.people[0].get_absolute_url()),"A family move")
        self.assertContains(self.client.get(url),"Fictional confidential account")

    def test_revision_after_return_and_retry_preserves_original(self):
        from .models import FamilyStory,StoryRevision,StoryDecision
        url=self.submit()
        self.assertEqual(self.client.post(url+"review/",{"action":"return","version":1,"reason":"Clarify the account"}).status_code,302)
        self.assertContains(self.relative.get(url),"Clarify the account")
        response=self.relative.post(url+"revise/",{**self.payload(narrative="Revised fictional account"),"version":2})
        self.assertEqual(response.status_code,302)
        story=FamilyStory.objects.get()
        self.assertEqual(story.revision_number,2)
        self.assertEqual(StoryRevision.objects.count(),2)
        self.assertEqual(StoryRevision.objects.get(number=1).narrative,"Fictional confidential account")
        self.assertEqual(self.approve(url,version=1).status_code,409)
        self.assertEqual(self.approve(url,version=3).status_code,302)
        self.assertEqual(StoryDecision.objects.count(),3)
        self.assertContains(self.client.get(url),"Fictional confidential account")
        self.assertNotContains(self.other.get(url),"Revised fictional account")

    def test_steward_demotion_revocation_and_atomic_failure(self):
        from unittest.mock import patch
        from django.db import IntegrityError
        from .models import FamilyStory,StoryDecision
        url=self.submit()
        with patch("families.stories.StoryDecision.objects.create",side_effect=IntegrityError("synthetic")):
            with self.assertRaises(IntegrityError):self.approve(url)
        self.assertEqual(FamilyStory.objects.get().status,"pending")
        self.assertEqual(StoryDecision.objects.count(),0)
        self.assertEqual(self.approve(url).status_code,302)
        Membership.objects.filter(workspace=self.w,account=self.reader).update(active=False)
        self.assertEqual(self.other.get(url).status_code,404)
        Membership.objects.filter(workspace=self.w,account=self.owner).update(role="relative")
        self.assertNotContains(self.client.get(url),"Fictional confidential account")
