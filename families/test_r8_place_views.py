"""AC-801: review distinct places and preserve source/visibility."""
from django.test import TestCase
from . import test_r3_relationships as r3
from .models import ProfileRevision,PlaceRecord,PlaceRevision
from urllib.parse import urlencode

class PlaceViewTests(TestCase):
    setUp=r3.R3RelationshipTests.setUp
    confirm=r3.R3RelationshipTests.confirm

    def form(self,p,kind,**values):
        data={"kind":kind,"original":"Fictional private address","private_lat":"-17.825165","private_lon":"31.033510",
              "start_precision":"day","start_day":"1970-03-07","start_wording":"7 March 1970",
              "end_precision":"unknown","end_state":"unknown","source":"Private fictional witness",
              "precision":"area","country":"Zimbabwe","area":"Harare","public_lat":"-17.8","public_lon":"31.0","confirmed_area":"on",**values}
        return self.client.post(p.get_absolute_url()+"places/new/",data)

    def test_distinct_purposes_and_current_status_guard(self):
        p=self.people[1]
        self.assertEqual(self.form(p,"burial").status_code,400)
        self.assertEqual(PlaceRecord.objects.count(),0)
        ProfileRevision.objects.filter(person=p).update(status="deceased",birth_year=1930,death_year=2000)
        for kind,area,country in (("residence","Harare","Zimbabwe"),("death","Johannesburg","South Africa"),("burial","Mutare","Zimbabwe"),("memorial","Bulawayo","Zimbabwe")):
            response=self.form(p,kind,area=area,country=country,public_lat="",public_lon="",confirmed_area="")
            self.assertEqual(response.status_code,302,response.content[:300])
            self.confirm(response.url);self.confirm(response.url)
        self.assertEqual(PlaceRecord.objects.count(),4)
        page=self.relative.get(p.get_absolute_url())
        for area in ("Harare","Johannesburg","Mutare","Bulawayo"):self.assertContains(page,area)
        for private in ("Fictional private address","Private fictional witness","1970-03-07","-17.825165"):self.assertNotContains(page,private)
        self.assertEqual(set(PlaceRecord.objects.values_list("kind",flat=True)),{"residence","death","burial","memorial"})
        ProfileRevision.objects.filter(person=p).update(status="unknown",death_year=None)
        page=self.relative.get(p.get_absolute_url())
        self.assertNotContains(page,"Mutare");self.assertNotContains(page,"Johannesburg")
        self.assertContains(page,"Harare")
        self.assertContains(self.client.get(p.get_absolute_url()),"Needs review")

    def test_stale_review_and_private_latest(self):
        p=self.people[0]
        response=self.form(p,"residence")
        self.assertEqual(response.status_code,302)
        ProfileRevision.objects.create(person=p,number=2,author=self.owner,name="Aunt",status="unknown")
        self.assertEqual(self.client.post(response.url,{"action":"confirm"}).status_code,409)
        self.assertEqual(PlaceRecord.objects.count(),0)
        response=self.form(p,"residence")
        self.confirm(response.url)
        place=PlaceRecord.objects.get()
        detail=p.get_absolute_url()+f"places/{place.pk}/"
        self.assertContains(self.relative.get(detail),"Harare")
        self.assertNotContains(self.relative.get(detail),"Private fictional witness")
        self.assertContains(self.client.get(detail),"Private fictional witness")
        self.assertEqual(self.relative.get(detail+"edit/").status_code,404)
        self.assertEqual(self.relative.post(response.url,{"action":"confirm"}).status_code,404)
        post={"kind":"residence","original":"Private corrected place","start_precision":"year","start_low":1971,"end_state":"unknown","end_precision":"unknown","precision":"private","source":"Fictional correction"}
        r=self.client.post(detail+"edit/",post)
        self.assertEqual(r.status_code,302,r.content[:200]);self.confirm(r.url)
        self.assertEqual(PlaceRevision.objects.count(),2)
        self.assertEqual(self.relative.get(detail).status_code,404)
        self.assertNotContains(self.relative.get(p.get_absolute_url()),"Harare")
        self.assertContains(self.client.get(detail),"Private corrected place")
        self.assertEqual(self.client.post(self.base+"backup/",{"action":"download"}).json()["version"],7)

    def test_residences_do_not_follow_death_or_memorial_and_archive_is_private(self):
        from .place_projection import places_for
        from .models import Membership
        from .historical import with_history
        p=self.people[0]
        ProfileRevision.objects.filter(person=p).update(status="deceased",birth_year=1940,death_year=2005)
        for kind,area,extra in (("residence","Harare",{"end_state":"ended","end_precision":"year","end_low":1990}),
                                ("death","Johannesburg",{}),("burial","Mutare",{}),("memorial","Bulawayo",{})):
            self.confirm(self.form(p,kind,area=area,public_lat="",public_lon="",confirmed_area="",**extra).url)
        m=Membership.objects.get(workspace=self.w,account=self.reader)
        rows=places_for(m,person_id=p.pk)
        residences=[r for r in rows if r["kind"]=="residence"]
        self.assertEqual(len(residences),1)
        self.assertEqual(residences[0]["state"],"Last shared residence")
        self.assertEqual(residences[0]["location"],"Harare, Zimbabwe")
        dated=places_for(with_history(m,1980,True),person_id=p.pk)
        self.assertEqual(next(r for r in dated if r["kind"]=="residence")["state"],"Active at selected year")
        early=places_for(with_history(m,1969,True),person_id=p.pk)
        self.assertEqual(early,[])
        place=PlaceRecord.objects.get(person=p,kind="residence")
        detail=p.get_absolute_url()+f"places/{place.pk}/"
        r=self.client.post(detail+"archive/",{"reason":"Fictional archive"})
        self.confirm(r.url)
        self.assertEqual(place.revisions.count(),2)
        self.assertEqual(self.relative.get(detail).status_code,404)
        self.assertContains(self.client.get(detail),"Archived")
        self.assertNotContains(self.relative.get(p.get_absolute_url()),"Harare")
        self.assertContains(self.client.get(p.get_absolute_url()),"Archived")
