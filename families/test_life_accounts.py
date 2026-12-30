"""AC-201/202: synthetic accounts and reviewed member-safe event projections."""
import uuid
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from .models import Membership, Person, ProfileRevision, Workspace

class LifeAccountTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.owner=User.objects.create_user("life-owner@example.test")
        self.reader=User.objects.create_user("life-reader@example.test")
        self.workspace=Workspace.objects.create(name="Fictional accounts")
        Membership.objects.create(workspace=self.workspace,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.workspace,account=self.reader,role="relative")
        self.person=Person.objects.create(workspace=self.workspace,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=self.person,number=1,author=self.owner,name="Fictional ancestor",status="deceased")
        self.client.force_login(self.owner)
        self.relative=Client(); self.relative.force_login(self.reader)
        self.url=self.person.get_absolute_url()+"life/"

    def draft(self, **data):
        res=self.client.post(self.url, {"kind":"birth","precision":"year","start_year":"1942",
            "wording":"1942","source":"Fictional register","share":"on","reason":"First recorded account",**data})
        self.assertEqual(res.status_code,302,res.content[:500])
        return res.url

    def confirm(self,url):
        return self.client.post(url,{"action":"confirm"})

    def test_ac201_competing_claims_and_preference(self):
        from .models import LifeEvent,LifeClaim,LifeDecision
        preview=self.draft()
        self.assertEqual(LifeEvent.objects.count(),0)
        self.assertEqual(self.confirm(preview).status_code,302)
        self.assertEqual(self.confirm(preview).status_code,302)
        event=LifeEvent.objects.get()
        second=self.draft(event=str(event.pk),precision="approximate",start_year="1944",
            wording="around 1944",source="Fictional oral estimate",reason="Narrator recalled it")
        self.assertEqual(self.confirm(second).status_code,302)
        self.assertEqual(LifeClaim.objects.count(),2)
        self.assertEqual(LifeDecision.objects.count(),2)
        owner=self.client.get(self.person.get_absolute_url())
        for value in ("1942","around 1944","Fictional register","Fictional oral estimate","Narrator recalled it"):
            self.assertContains(owner,value)
        relative=self.relative.get(self.person.get_absolute_url())
        self.assertContains(relative,"Around 1944")
        self.assertNotContains(relative,"Fictional oral estimate")
        self.assertNotContains(relative,"Narrator recalled it")
        self.assertNotContains(relative,"1942")
        self.assertNotContains(relative,"January")
        self.assertEqual(self.relative.get(self.url).status_code,404)
        archive=self.client.post(self.workspace.get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(archive.status_code,200)
        import json
        doc=json.loads(archive.content)
        self.assertEqual(doc["version"],2)
        self.assertEqual(len(doc["payload"]["r2"]["life_events"][0]["claims"]),2)

    def test_ac202_range_unknown_and_stale(self):
        from .models import LifeEvent,LifeClaim
        a=self.draft(kind="move",precision="range",start_year="1960",end_year="1963",wording="between 1960 and 1963")
        self.assertEqual(self.confirm(a).status_code,302)
        b=self.draft(kind="education",precision="unknown",start_year="",wording="Date not remembered")
        self.assertEqual(self.confirm(b).status_code,302)
        relative=self.relative.get(self.person.get_absolute_url())
        self.assertContains(relative,"Between 1960 and 1963")
        self.assertContains(relative,"Date unknown")
        self.assertContains(relative,"Order uncertain")
        self.assertNotContains(relative,"Date not remembered")
        c=self.draft(kind="move",precision="year",start_year="1964",wording="1964")
        ProfileRevision.objects.create(person=self.person,number=2,author=self.owner,name="Fictional ancestor",status="unknown")
        self.assertEqual(self.confirm(c).status_code,409)
        self.assertEqual(LifeEvent.objects.count(),2)
        self.assertEqual(LifeClaim.objects.count(),2)
        bad=self.client.post(self.url,{"kind":"move","precision":"range","start_year":1963,"end_year":1960,"wording":"invalid","reason":"Example"})
        self.assertEqual(bad.status_code,400)

    def test_prior_claim_can_be_preferred_without_rewriting(self):
        from .models import LifeEvent,LifeClaim,LifeDecision
        first=self.draft()
        self.assertEqual(self.confirm(first).status_code,302)
        event=LifeEvent.objects.get()
        original=LifeClaim.objects.get()
        self.assertEqual(self.confirm(self.draft(event=str(event.pk),precision="approximate",start_year="1944",wording="about 1944")).status_code,302)
        url=self.url+f"prefer/{event.pk}/"
        response=self.client.post(url,{"claim":str(original.pk),"reason":"Register was rechecked","share":"on"})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.confirm(response.url).status_code,302)
        self.assertEqual(LifeClaim.objects.count(),2)
        self.assertEqual(LifeDecision.objects.count(),3)
        relative=self.relative.get(self.person.get_absolute_url())
        self.assertContains(relative,"1942")
        self.assertNotContains(relative,"Around 1944")

    def test_exact_and_living_birth_are_not_disclosed(self):
        first=self.draft(precision="day",start_year="",exact_day="1942-04-05",wording="5 April 1942")
        self.assertEqual(self.confirm(first).status_code,302)
        relative=self.relative.get(self.person.get_absolute_url())
        self.assertContains(relative,"1942")
        self.assertNotContains(relative,"April")
        self.assertNotContains(relative,"1942-04-05")
        ProfileRevision.objects.create(person=self.person,number=2,author=self.owner,name="Fictional ancestor",status="unknown")
        self.assertNotContains(self.relative.get(self.person.get_absolute_url()),"1942")
        self.assertContains(self.client.get(self.person.get_absolute_url()),"5 April 1942")

    def test_directory_tree_use_current_shared_preference(self):
        from .models import LifeEvent, LifeClaim
        ProfileRevision.objects.filter(person=self.person).update(birth_year=1940)
        self.assertEqual(self.confirm(self.draft(precision="approximate",start_year="1944",wording="about 1944")).status_code,302)
        for client in (self.relative,self.client):
            for path in ("","directory/","tree/"):
                page=client.get(self.workspace.get_absolute_url()+path)
                self.assertContains(page,"Around 1944")
                self.assertNotContains(page,"1940")
                self.assertNotContains(page,"Fictional register")
        event=LifeEvent.objects.get()
        claim=LifeClaim.objects.get()
        response=self.client.post(self.url+f"prefer/{event.pk}/",{"claim":claim.pk,"reason":"Keep date private"})
        self.assertEqual(self.confirm(response.url).status_code,302)
        for path in ("","directory/","tree/"):
            page=self.relative.get(self.workspace.get_absolute_url()+path)
            self.assertNotContains(page,"1944")
            self.assertContains(page,"1940")
