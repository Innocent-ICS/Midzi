"""AC-802/803: one permission-scoped map/list with exact coincident identities."""
from django.test import TestCase
from . import test_r8_place_views as v
from .models import PlaceRecord,ProfileRevision,Membership
from urllib.parse import parse_qs,urlparse

class MapTests(TestCase):
    setUp=v.PlaceViewTests.setUp
    confirm=v.PlaceViewTests.confirm
    form=v.PlaceViewTests.form

    def seed_places(self):
        a,b,c,*_=self.people
        ProfileRevision.objects.filter(person__in=[a,b,c]).update(status="deceased",birth_year=1940,death_year=2005)
        for person in (a,b):
            self.confirm(self.form(person,"residence",end_state="ended",end_precision="year",end_low=2000).url)
        self.confirm(self.form(c,"memorial",area="Fictional historic locality",public_lat="",public_lon="",confirmed_area="").url)
        self.confirm(self.form(c,"burial",precision="private",country="",area="",public_lat="",public_lon="",confirmed_area="").url)
        return a,b,c

    def test_coincident_and_unmapped_search_and_return(self):
        a,b,c=self.seed_places()
        m=Membership.objects.get(workspace=self.w,account=self.reader)
        url=self.base+"map/"
        query={"map":"1","year":1980,"uncertain":"show","map_layer":"all","map_lat":-18.0,"map_lon":31.0,"map_zoom":4.0,
               "focus":a.pk,"z":1.3,"x":12.0,"depth":2}
        r=self.relative.get(url,query)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.context["map_result"]["total"],3)
        self.assertEqual(r.context["map_result"]["unmapped"],1)
        self.assertEqual(len(r.context["map_result"]["clusters"]),1)
        self.assertEqual(r.context["map_result"]["clusters"][0]["people"],2)
        self.assertNotContains(r,"Fictional private address")
        self.assertNotContains(r,"-17.825165")
        self.assertNotContains(r,"Private fictional witness")
        row=next(x for x in r.context["page"] if x["person_id"]==a.pk)
        evidence=self.relative.get(row["place_url"])
        self.assertEqual(evidence.status_code,200)
        back=parse_qs(urlparse(evidence.context["return_map"]).query)
        for key,value in query.items():self.assertEqual(back[key],[str(value)])
        response=self.relative.post(url,{**query,"q":"historic"})
        self.assertEqual(response.context["map_result"]["total"],1)
        self.assertEqual(response.context["map_result"]["unmapped"],1)
        self.assertEqual(response.context["map_result"]["clusters"],[])
        self.assertNotIn("historic",response.context["map_query"])

    def test_layers_and_uncertain_and_archive_suppression(self):
        a,b,c=self.seed_places()
        url=self.base+"map/"
        self.assertEqual(self.relative.get(url,{"year":1969,"map_layer":"all"}).context["map_result"]["total"],0)
        self.assertEqual(self.relative.get(url,{"year":1980,"map_layer":"residence_active"}).context["map_result"]["total"],2)
        self.assertEqual(self.relative.get(url,{"year":2001,"map_layer":"residence_history"}).context["map_result"]["total"],2)
        self.assertEqual(self.relative.get(url,{"year":1980,"map_layer":"burial"}).context["map_result"]["total"],0)
        self.assertEqual(self.relative.get(url,{"map_scope":"selection:00000000-0000-0000-0000-000000000000"}).status_code,404)
