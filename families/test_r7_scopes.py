"""AC-702: exact dated saved family membership and pinned publication proofs."""
import uuid
from urllib.parse import parse_qs,urlparse
from django.test import TestCase
from . import test_r5_group_controls as gc
from .models import ProfileRevision,Relationship,RelationshipTimingRevision,FamilyGroup,VocabularyEdition,FamilySelectionRevision


class HistoricalScopeTests(TestCase):
    setUp=gc.GroupControlsTests.setUp
    link=gc.GroupControlsTests.link
    family=gc.GroupControlsTests.family
    prepare=gc.GroupControlsTests.prepare
    chosen=gc.GroupControlsTests.chosen
    confirm=gc.GroupControlsTests.confirm
    save_draft=gc.GroupControlsTests.save_draft
    submit=gc.GroupControlsTests.submit
    approve=gc.GroupControlsTests.approve
    payload=gc.GroupControlsTests.payload

    def scenario(self):
        ProfileRevision.objects.filter(person__workspace=self.w).update(status="deceased",birth_year=1950,death_year=2020)
        a=self.people["a"];child=self.people["shared"]
        edge=Relationship.objects.create(workspace=self.w,from_person=a,to_person=child,kind="parentage",basis="adoptive",basis_shared=True,shared=True)
        RelationshipTimingRevision.objects.create(relationship=edge,version=1,operation=uuid.uuid4(),actor=self.owner,shared=True,
            source="Private fictional timing",start={"precision":"range","low":1989,"high":1991,"day":None,"wording":"Private oral source"},
            end={"precision":"unknown","low":None,"high":None,"day":None,"wording":""},end_state="unknown")
        recipe={"root":str(child.pk),"direction":"ancestors","depth":1,"bases":["adoptive"],"role":"","origins":["all"],"care":False,"partners":False,"includes":[],"excludes":[]}
        FamilySelectionRevision.objects.filter(selection=self.a).update(recipe=recipe)
        b=self.family("Explicit branch",["a"])
        draft=self.save_draft([[{"go":"parent"}]],bases=["adoptive"])
        self.approve(self.submit(draft))
        edition=VocabularyEdition.objects.get()
        url,r=self.prepare([self.a,b])
        self.client.post(url,{"action":"preview","joins":[self.chosen(r,"person",a.pk)],f"edition_{self.a.pk}":edition.pk})
        self.confirm(url)
        return FamilyGroup.objects.get(),edition,a,child,edge

    def test_group_and_saved_family_view_preserve_uncertain_selected_membership(self):
        group,edition,a,child,edge=self.scenario()
        q={"year":1990,"uncertain":"show","focus":child.pk,"z":1.2,"x":18}
        path=self.base+f"groups/{group.pk}/"
        r=self.relative.get(path,q)
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.context["result"]["joins"][0]["valid"])
        self.assertTrue(r.context["result"]["joins"][0]["uncertain"])
        self.assertContains(r,"Date uncertain")
        self.assertContains(r,"End of 1990")
        hidden=self.relative.get(path,{**q,"uncertain":"hide"})
        self.assertFalse(hidden.context["result"]["joins"][0]["valid"])
        self.assertContains(hidden,"No replacement")
        selection=self.relative.get(self.base+f"selections/{self.a.pk}/",q)
        members={m["person"]["id"]:m for m in selection.context["result"]["members"]}
        self.assertTrue(members[a.pk]["uncertain_membership"])
        self.assertContains(selection,"Recorded membership evidence uncertain")
        hidden=self.relative.get(self.base+f"selections/{self.a.pk}/",{**q,"uncertain":"hide"})
        self.assertNotIn(a.pk,{m["person"]["id"] for m in hidden.context["result"]["members"]})
        self.assertEqual(group.revisions.count(),1)

    def test_pinned_publication_proof_keeps_exact_scope_and_year(self):
        group,edition,a,child,edge=self.scenario()
        pub=edition.versions.get()
        q={"group":group.pk,"family":self.a.pk,"edition":edition.pk,"focus":child.pk,"year":1990,"uncertain":"show","z":1.2}
        path=self.base+f"terms/published/{pub.pk}/"
        r=self.relative.get(path,q)
        self.assertEqual(r.status_code,200)
        self.assertEqual({m["person"]["id"] for m in r.context["result"]["matches"]},{a.pk})
        self.assertTrue(r.context["result"]["matches"][0]["proofs"][0]["uncertain"])
        self.assertContains(r,"Date uncertain")
        self.assertContains(r,"End of 1990")
        self.assertNotContains(r,"Private fictional timing")
        hidden=self.relative.get(path,{**q,"uncertain":"hide"})
        self.assertEqual(hidden.context["result"]["matches"],[])
        self.assertEqual(hidden.context["state"]["group"],str(group.pk))
        self.assertEqual(hidden.context["state"]["edition"],str(edition.pk))
        self.assertEqual(hidden.context["state"]["focus"],str(child.pk))
        tree=self.relative.get(self.base+"tree/",q)
        label=next(n for n in tree.context["graph"]["nodes"] if n["id"]==str(a.pk))["term_labels"][0]
        self.assertTrue(label["uncertain"])
        self.assertEqual(self.relative.get(path,{**q,"family":self.b.pk}).status_code,404)

    def test_dated_profile_uses_same_pinned_proof(self):
        group,edition,a,child,edge=self.scenario()
        q={"group":group.pk,"focus":child.pk,"year":1990,"uncertain":"show","z":1.3,"x":12}
        r=self.relative.get(a.get_absolute_url(),q)
        label=r.context["term_labels"][0]
        self.assertTrue(label["uncertain"])
        url=label["proof_url"]
        query=parse_qs(urlparse(url).query)
        self.assertEqual(query["year"],["1990"])
        self.assertEqual(query["family"],[str(self.a.pk)])
        self.assertEqual(query["edition"],[str(edition.pk)])
        self.assertEqual(query["z"],["1.3"])
        self.assertContains(r,"Why this term?")
        hidden=self.relative.get(a.get_absolute_url(),{**q,"uncertain":"hide"})
        self.assertEqual(hidden.context["term_labels"],[])

    def test_comparison_uses_exact_group_and_selection_scope(self):
        from urllib.parse import parse_qs,urlparse
        group,edition,a,child,edge=self.scenario()
        q={"compare_from":1988,"compare_to":1991,"compare_uncertain":"show","group":group.pk,
            "family":self.a.pk,"edition":edition.pk,"focus":child.pk,"z":1.3,"x":12.0}
        r=self.relative.get(self.base+"compare/",q)
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.context["result"]["notes"])
        row=next(x for x in r.context["page"] if x["id"]==edge.pk)
        self.assertEqual(row["category"],"definite")
        source=self.relative.get(row["url"])
        self.assertEqual(source.status_code,200)
        back=parse_qs(urlparse(source.context["return_comparison"]).query)
        for key,v in q.items():self.assertEqual(back[key],[str(v)])
        self.assertNotContains(source,"Private fictional timing")
        self.assertEqual(self.relative.get(self.base+"compare/",{**q,"edition":uuid.uuid4()}).status_code,404)
        self.assertEqual(self.relative.get(self.base+"compare/",{**q,"family":uuid.uuid4()}).status_code,404)

    def test_map_term_uses_pinned_exact_group_family_and_year(self):
        from .models import PlaceRecord,PlaceRevision
        from .relationship_timing import empty_date
        group,edition,a,child,edge=self.scenario()
        for person in (a,child):
            place=PlaceRecord.objects.create(person=person,kind="move")
            PlaceRevision.objects.create(place=place,version=1,operation=uuid.uuid4(),actor=self.owner,
                original="Private fictional locality",start={**empty_date(),"precision":"year","low":1980},
                end=empty_date(),source="Private fictional place source",precision="area",country="Zimbabwe",
                area="Harare",public_lat="-17.8",public_lon="31.0",confirmed_area=True)
        pub=edition.versions.get()
        q={"map_scope":"group:"+str(group.pk),"map_ref":child.pk,"map_term":f"{self.a.pk}:{edition.pk}:{pub.pk}",
            "year":1991,"uncertain":"show","map_zoom":4,"map_lat":-18,"map_lon":31}
        r=self.relative.get(self.base+"map/",q)
        self.assertEqual(r.status_code,200)
        self.assertEqual({row["person_id"] for row in r.context["map_result"]["rows"]},{a.pk})
        self.assertNotContains(r,"Private fictional locality")
        row=r.context["map_result"]["rows"][0]
        tree=self.relative.get(row["tree_url"])
        self.assertEqual(tree.status_code,200)
        self.assertEqual(tree.context["state"]["focus"],str(a.pk))
        self.assertEqual(tree.context["state"]["year"],1991)
        back=parse_qs(urlparse(tree.context["return_map"]).query)
        self.assertEqual(back["map_term"],[q["map_term"]])
        self.assertEqual(back["map_zoom"],["4.0"])
        self.assertEqual(self.relative.get(self.base+"map/",{**q,"year":1988}).context["map_result"]["total"],0)
        uncertain=self.relative.get(self.base+"map/",{**q,"year":1990})
        self.assertTrue(uncertain.context["map_result"]["rows"][0]["scope_uncertain"])
        self.assertEqual(self.relative.get(self.base+"map/",{**q,"year":1990,"uncertain":"hide"}).context["map_result"]["total"],0)
        self.assertEqual(self.relative.get(self.base+"map/",{**q,"map_term":f"{self.b.pk}:{edition.pk}:{pub.pk}"}).status_code,404)
