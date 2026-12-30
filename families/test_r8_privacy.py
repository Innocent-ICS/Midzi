"""AC-804: shared views select only permission-approved location evidence."""
from django.test import TestCase,Client
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from . import test_r8_place_views as v
from .models import PlaceRecord,PlaceRevision,Membership,ProfileRevision,Workspace
from .place_projection import places_for

class PlacePrivacyTests(TestCase):
    setUp=v.PlaceViewTests.setUp
    confirm=v.PlaceViewTests.confirm
    form=v.PlaceViewTests.form

    def test_projection_never_selects_raw_fields_and_correction_withdraws(self):
        p=self.people[0]
        response=self.form(p,"residence")
        self.confirm(response.url)
        place=PlaceRecord.objects.get()
        member=Membership.objects.get(workspace=self.w,account=self.reader)
        with CaptureQueriesContext(connection) as captured:
            rows=places_for(member,person_id=p.pk)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["location"],"Harare, Zimbabwe")
        self.assertEqual(rows[0]["start"],{"precision":"year","low":1970,"high":None})
        self.assertEqual(rows[0]["public_lat"],"-17.8")
        sql=" ".join(x["sql"] for x in captured.captured_queries).lower()
        for field in ('"original"','"private_lat"','"private_lon"','"source"','."day"','."wording"'):
            self.assertNotIn(field,sql)
        for client in (self.client,self.relative):
            response=client.get(self.base+"map/")
            for secret in ("Fictional private address","Private fictional witness","1970-03-07","-17.825165","31.033510"):
                self.assertNotContains(response,secret)
            self.assertContains(response,"Harare")
        detail=p.get_absolute_url()+f"places/{place.pk}/"
        self.assertContains(self.client.get(detail),"Fictional private address")
        self.assertContains(self.client.get(detail),"-17.825165")
        self.assertNotContains(self.relative.get(detail),"-17.825165")
        edit=self.client.post(detail+"edit/",{"kind":"residence","original":"Fictional private new wording","start_precision":"year","start_low":1971,"end_state":"unknown","end_precision":"unknown","source":"Fictional correction","precision":"private"})
        self.confirm(edit.url)
        self.assertEqual(self.relative.get(detail).status_code,404)
        self.assertNotContains(self.relative.get(p.get_absolute_url()),"Harare")
        self.assertEqual(self.relative.get(self.base+"map/").context["map_result"]["total"],0)

    def test_country_only_and_invalid_stored_point_fail_closed(self):
        a,b,*_=self.people
        self.confirm(self.form(a,"residence",precision="country",country="Zimbabwe",area="",public_lat="",public_lon="",confirmed_area="").url)
        self.confirm(self.form(b,"residence").url)
        place=PlaceRecord.objects.get(person=b)
        # Defensive storage inconsistency: a precise coordinate cannot become a broad pin.
        PlaceRevision.objects.filter(place=place).update(public_lat="-17.825165",public_lon="31.033510")
        r=self.relative.get(self.base+"map/")
        self.assertEqual(r.context["map_result"]["total"],2)
        self.assertEqual(r.context["map_result"]["unmapped"],2)
        self.assertEqual(r.context["map_result"]["clusters"],[])
        self.assertNotContains(r,"-17.825165")
        self.assertNotContains(self.relative.get(b.get_absolute_url()+f"places/{place.pk}/"),"-17.825165")

    def test_revocation_and_outside_scope(self):
        p=self.people[0]
        self.confirm(self.form(p,"residence").url)
        place=PlaceRecord.objects.get()
        detail=p.get_absolute_url()+f"places/{place.pk}/"
        outsider=Client();outsider.force_login(get_user_model().objects.create_user("outside-place@example.test"))
        for path in (self.base+"map/",p.get_absolute_url(),detail):
            self.assertEqual(outsider.get(path).status_code,404)
        Membership.objects.filter(workspace=self.w,account=self.reader).update(active=False)
        for path in (self.base+"map/",p.get_absolute_url(),detail):
            self.assertEqual(self.relative.get(path).status_code,404)
        other=Workspace.objects.create(name="Fictional other")
        self.assertEqual(self.client.get(other.get_absolute_url()+"map/").status_code,404)
