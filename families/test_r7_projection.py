"""AC-701/702: shared, dated primitive projections drive all graph traversals."""
import uuid
from django.test import TestCase
from . import test_r3_relationships as r3
from .models import Membership,ProfileRevision,Relationship,HeadDesignation,LifeEvent,LifeClaim,LifeDecision
from .historical import with_history,snapshot
from .navigation import safe_profiles,permitted_links,public_person,graph_links
from .paths import eligible_links,find_paths
from .publications import shared_member
from .lines import heads_for


class HistoricalProjectionTests(TestCase):
    setUp=r3.R3RelationshipTests.setUp
    prepare=r3.R3RelationshipTests.prepare
    confirm=r3.R3RelationshipTests.confirm

    def setup_history(self):
        aunt,child,birth,adoptive,partner,_=self.people
        for p,start,end in ((aunt,1955,2020),(child,1980,2001),(birth,1950,2020),(adoptive,1952,2020),(partner,1953,2020)):
            ProfileRevision.objects.filter(person=p).update(status="deceased",birth_year=start,death_year=end)
        self.confirm(self.prepare(aunt,child,"care",care_kind="informal",start_year=1980,end_year=1990,end_state="ended",period_shared="on"))
        self.confirm(self.prepare(adoptive,child,"adoption",basis_shared="on"))
        self.care=Relationship.objects.get(kind="care")
        self.adopt=Relationship.objects.get(basis="adoptive")
        response=self.client.post(self.base+f"relationships/{self.adopt.pk}/timing/",{
            "start_precision":"year","start_low":1990,"start_wording":"1990","source":"Fictional adoption account","shared":"on"})
        self.assertEqual(response.status_code,302)
        self.confirm(response.url)
        self.birth=Relationship.objects.create(workspace=self.w,from_person=birth,to_person=child,kind="parentage",basis="birth",basis_shared=True,shared=True)
        return child,aunt,adoptive

    def scope(self,year,uncertain=False,steward=False):
        return with_history(Membership.objects.get(account=self.owner if steward else self.reader,workspace=self.w),year,uncertain)

    def test_birth_care_adoption_death_share_same_cutoff(self):
        child,aunt,adoptive=self.setup_history()
        for year,exists,care,adoption,death in ((1979,False,False,False,None),(1989,True,True,False,"excluded"),
            (1990,True,False,True,"excluded"),(2001,True,False,True,"included")):
            with self.subTest(year=year):
                member=self.scope(year)
                p=safe_profiles(member).filter(person_id=child.pk).first()
                self.assertEqual(p is not None,exists)
                if p:self.assertEqual(public_person(p)["historical_death"],death)
                eligible=set(eligible_links(member,("parentage","care")).values_list("pk",flat=True))
                self.assertEqual(self.care.pk in eligible,care)
                self.assertEqual(self.adopt.pk in eligible,adoption)
                self.assertEqual(self.birth.pk in eligible,exists)
                self.assertEqual(self.care.pk in set(graph_links(member).values_list("pk",flat=True)),care)
        # Current graph remains unchanged, and no date selection writes a record.
        self.assertEqual(Relationship.objects.count(),3)

    def test_hidden_birth_and_previous_shared_preference(self):
        child,_,_=self.setup_history()
        event=LifeEvent.objects.create(person=child,kind="birth")
        def claim(year,version,shared):
            c=LifeClaim.objects.create(event=event,precision="year",start_year=year,wording=str(year),author=self.owner,source="Private fictional")
            LifeDecision.objects.create(event=event,preferred=c,version=version,shared=shared,reason="Fictional",actor=self.owner,operation=uuid.uuid4())
            LifeEvent.objects.filter(pk=event.pk).update(version=version)
        claim(1970,1,True)
        self.assertTrue(safe_profiles(self.scope(1975)).filter(person_id=child.pk).exists())
        claim(1960,2,False)
        # Only independently visible legacy 1980 remains, not private 1960 or old shared 1970.
        self.assertFalse(safe_profiles(self.scope(1975,True)).filter(person_id=child.pk).exists())
        ProfileRevision.objects.filter(person=child).update(status="living")
        for year in (1950,2000):
            m=self.scope(year,True)
            p=public_person(safe_profiles(m).get(person_id=child.pk))
            self.assertEqual(p["historical_presence"],"uncertain")
            self.assertEqual(p["historical_death"],"uncertain")
            self.assertEqual(p["years"],"")
            self.assertFalse(safe_profiles(self.scope(year)).filter(person_id=child.pk).exists())

    def test_shared_projection_keeps_scope_and_withholds_private_timing(self):
        child,_,adoptive=self.setup_history()
        response=self.client.post(self.base+f"relationships/{self.adopt.pk}/timing/",{
            "start_precision":"year","start_low":1995,"source":"Private second account"})
        self.confirm(response.url)
        steward=self.scope(1992,False,True)
        self.assertFalse(eligible_links(steward,("parentage",)).filter(pk=self.adopt.pk).exists())
        viewer=shared_member(steward)
        self.assertEqual(viewer.history_scope.year,1992)
        self.assertFalse(eligible_links(viewer,("parentage",)).filter(pk=self.adopt.pk).exists())
        viewer=self.scope(1992,True)
        e=eligible_links(viewer,("parentage",)).get(pk=self.adopt.pk)
        self.assertTrue(e.history_uncertain)
        outcome=find_paths(viewer,child.pk,adoptive.pk,1,("parentage",))
        self.assertEqual(outcome["status"],"found")
        self.assertTrue(outcome["paths"][0]["steps"][0]["uncertain"])

    def test_ended_union_before_end_and_uncertain_union_range(self):
        self.setup_history()
        a,_,_,_,b,_=self.people
        self.confirm(self.prepare(a,b,"union",union_kind="marriage",start_year=1980,end_year=1990,end_state="ended",period_shared="on"))
        union=Relationship.objects.get(kind="partnership")
        self.assertTrue(eligible_links(self.scope(1989),("marriage",)).filter(pk=union.pk).exists())
        self.assertFalse(eligible_links(self.scope(1990,True),("marriage",)).filter(pk=union.pk).exists())
        response=self.client.post(self.base+f"relationships/{union.pk}/timing/",{
            "start_precision":"year","start_low":1980,"end_state":"ended","end_precision":"range","end_low":1988,"end_high":1992,"source":"Fictional uncertain ending","shared":"on"})
        self.confirm(response.url)
        self.assertFalse(eligible_links(self.scope(1989),("marriage",)).filter(pk=union.pk).exists())
        self.assertTrue(eligible_links(self.scope(1989,True),("marriage",)).get(pk=union.pk).history_uncertain)
        self.assertTrue(eligible_links(self.scope(1987),("marriage",)).filter(pk=union.pk).exists())
        self.assertFalse(eligible_links(self.scope(1992,True),("marriage",)).filter(pk=union.pk).exists())

    def test_heads_only_active_and_unknown_end_uncertain(self):
        self.setup_history()
        a,_,b,c,*_=self.people
        for person,start,end in ((a,1970,1990),(b,1990,2000),(c,1970,None)):
            HeadDesignation.objects.create(workspace=self.w,person=person,start_year=start,end_year=end,source="Fictional designation",
                shared=True,recorded_by=self.owner,operation=uuid.uuid4())
        self.assertEqual(set(heads_for(self.scope(1989)).values_list("person_id",flat=True)),{a.pk})
        self.assertEqual(set(heads_for(self.scope(1990)).values_list("person_id",flat=True)),{b.pk})
        self.assertTrue(heads_for(self.scope(1990,True)).get(person=c).history_uncertain)

    def test_exact_group_join_and_term_dependency_share_uncertainty(self):
        child,aunt,adoptive=self.setup_history()
        from .models import FamilySelection,FamilySelectionRevision
        from .group_engine import evaluate as group_evaluate,project as group_project
        from .term_engine import evaluate as term_evaluate
        from .network_graph import full
        def family(person,name):
            f=FamilySelection.objects.create(workspace=self.w)
            FamilySelectionRevision.objects.create(selection=f,version=1,name=name,recipe={"root":None,"direction":"manual","depth":2,"bases":["all"],"role":"","origins":["all"],"care":False,"partners":False,"includes":[str(person.pk)],"excludes":[]},
                shared=True,source="Fictional",actor=self.owner,operation=uuid.uuid4())
            return f
        families=sorted(str(f.pk) for f in (family(child,"Child family"),family(adoptive,"Adoptive family")))
        joins=[{"a":families[0],"b":families[1],"kind":"relationship","evidence":str(self.adopt.pk)}]
        # Replace date with bounded uncertainty, no graph mutation.
        r=self.client.post(self.base+f"relationships/{self.adopt.pk}/timing/",{
            "start_precision":"range","start_low":1989,"start_high":1991,"source":"Fictional range","shared":"on"})
        self.confirm(r.url)
        for year,show,valid,uncertain in ((1988,True,False,False),(1990,False,False,False),(1990,True,True,True),(1991,False,True,False)):
            with self.subTest(year=year,show=show):
                member=self.scope(year,show,True)
                g=group_evaluate(member,families,joins,shared=True)
                self.assertEqual(g["joins"][0]["valid"],valid)
                if valid:
                    self.assertEqual(g["joins"][0]["uncertain"],uncertain)
                    edge=next(e for e in group_project(g,child.pk)["edges"] if e["id"]==str(self.adopt.pk))
                    self.assertEqual(edge["uncertain"],uncertain)
                term=term_evaluate(shared_member(member),child.pk,[[{"go":"parent"}]],["adoptive"])
                found=[m for m in term["matches"] if m["person"]["id"]==adoptive.pk]
                self.assertEqual(bool(found),valid)
                if valid:self.assertEqual(found[0]["proofs"][0]["uncertain"],uncertain)
                edges={e["id"]:e for e in full(shared_member(member),child.pk,2)["edges"]}
                self.assertEqual(str(self.adopt.pk) in edges,valid)
                if valid:self.assertEqual(edges[str(self.adopt.pk)]["uncertain"],uncertain)

    def test_reference_scope_1000_people_and_1500_links_scan_once(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from .models import Person
        people=[Person(workspace=self.w,operation=uuid.uuid4()) for _ in range(1000)]
        Person.objects.bulk_create(people)
        ProfileRevision.objects.bulk_create([ProfileRevision(person=p,number=1,author=self.owner,
            name=f"Fictional {i}",status="deceased",birth_year=1900,death_year=2000) for i,p in enumerate(people)])
        edges=[Relationship(workspace=self.w,from_person=people[i],to_person=people[i+1],
                 kind="parentage",basis="birth",basis_shared=True,shared=True) for i in range(999)]
        edges.extend(Relationship(workspace=self.w,from_person=people[i],to_person=people[i+2],
                 kind="parentage",basis="birth",basis_shared=True,shared=True) for i in range(501))
        Relationship.objects.bulk_create(edges)
        member=self.scope(1950,False)
        with CaptureQueriesContext(connection) as captured:
            self.assertEqual(safe_profiles(member).count(),1000)
            self.assertEqual(eligible_links(member,("parentage",)).count(),1500)
            self.assertEqual(safe_profiles(member).count(),1000)
            self.assertEqual(eligible_links(member,("parentage",)).count(),1500)
        self.assertLessEqual(len(captured),10)
        # Reuse the exact request scope when a steward switches to shared facts.
        self.assertIs(snapshot(member),snapshot(shared_member(member)))

    def test_scope_limits_fail_explicitly_not_partial(self):
        from unittest.mock import patch
        from .historical import HistoryLimit
        self.setup_history()
        with patch("families.historical.MAX_PEOPLE",1):
            with self.assertRaises(HistoryLimit):safe_profiles(self.scope(1990))

    def test_tree_year_controls_keep_focus_and_camera(self):
        from urllib.parse import parse_qs,urlparse
        child,aunt,adoptive=self.setup_history()
        q={"focus":child.pk,"depth":2,"year":1989,"uncertain":"hide","z":1.2,"x":18,"y":-23}
        r=self.relative.get(self.base+"tree/",q)
        self.assertEqual(r.status_code,200)
        self.assertContains(r,"End of 1989")
        self.assertIn(str(self.care.pk),{e["id"] for e in r.context["graph"]["edges"]})
        self.assertNotIn(str(self.adopt.pk),{e["id"] for e in r.context["graph"]["edges"]})
        state=parse_qs(r.context["network_switch_query"])
        self.assertEqual(state["year"],["1989"]);self.assertEqual(state["tree_z"],["1.2"])
        # QueryDict from a scalar dict is enough to exercise the server switch.
        net=self.relative.get(self.base+"tree/",{k:v[0] for k,v in state.items()})
        self.assertEqual(net.status_code,200)
        original=parse_qs(net.context["network_return_query"])
        self.assertEqual(original["year"],["1989"])
        self.assertEqual(original["z"],["1.2"])
        profile=self.relative.get(child.get_absolute_url(),q)
        back=parse_qs(urlparse(profile.context["return_tree"]).query)
        self.assertEqual(back["year"],["1989"])
        absent=self.relative.get(self.base+"tree/",{**q,"year":1979})
        self.assertContains(absent,"Focus unavailable in 1979")
        self.assertIsNone(absent.context.get("graph"))
        self.assertEqual(absent.context["state"]["focus"],str(child.pk))
        later=self.relative.get(self.base+"tree/",{**q,"year":2001})
        self.assertContains(later,"Deceased by this year")
        self.assertIn(str(self.adopt.pk),{e["id"] for e in later.context["graph"]["edges"]})
        self.assertEqual(next(e["label"] for e in later.context["graph"]["edges"] if e["id"]==str(self.adopt.pk)),"Adoptive parentage")
        invalid=self.relative.get(self.base+"tree/",{**q,"year":"unknown"})
        self.assertContains(invalid,"Choose a valid year",status_code=400)
        self.assertIsNone(invalid.context.get("graph"))

    def test_historical_limit_has_clear_usable_state(self):
        from unittest.mock import patch
        child,_,_=self.setup_history()
        with patch("families.historical.MAX_PEOPLE",1):
            r=self.relative.get(self.base+"tree/",{"focus":child.pk,"year":1990})
        self.assertContains(r,"Historical view is too large",status_code=200)
        self.assertIsNone(r.context.get("graph"))

    def test_search_and_family_lists_respect_year_and_return_exact_origin(self):
        from urllib.parse import parse_qs,urlparse
        child,aunt,adoptive=self.setup_history()
        q={"focus":child.pk,"depth":2,"z":1.29,"x":11,"y":-19,"year":1979,"uncertain":"show"}
        directory=self.relative.post(self.base+"directory/",{**q,"q":"Child"})
        self.assertEqual(directory.status_code,200)
        self.assertEqual(directory.context["page"].paginator.count,0)
        self.assertEqual(directory.context["state"]["focus"],str(child.pk))
        back=parse_qs(urlparse(directory.context["return_tree"]).query)
        self.assertEqual(back["year"],["1979"])
        self.assertEqual(back["z"],["1.29"])
        self.assertNotIn("q",back)
        cleared=self.relative.post(self.base+"directory/",{**q,"q":"Child","clear_year":"1"})
        self.assertEqual(cleared.context["page"].paginator.count,1)
        for year,expected in ((1989,aunt),(1990,adoptive)):
            r=self.relative.get(self.base+"family-list/",{**q,"year":year,"family_focus":child.pk,"family_links":"parentage,care"})
            self.assertEqual(r.status_code,200)
            self.assertIn(expected.pk,{p["id"] for p in r.context["records"]})
            self.assertNotIn((adoptive if year==1989 else aunt).pk,{p["id"] for p in r.context["records"]})
            link=next(p["path_url"] for p in r.context["records"] if p["id"]==expected.pk)
            self.assertEqual(parse_qs(urlparse(link).query)["year"],[str(year)])
            self.assertEqual(parse_qs(urlparse(link).query)["z"],["1.29"])
        missing=self.relative.get(self.base+"family-list/",{**q,"family_focus":child.pk})
        self.assertContains(missing,"Focus unavailable in 1979")
        self.assertNotContains(missing,"Birth parent")

    def test_paths_and_inspection_retain_historical_scope(self):
        from urllib.parse import parse_qs,urlparse
        child,aunt,adoptive=self.setup_history()
        q={"path_from":child.pk,"path_to":aunt.pk,"path_links":"care","path_depth":2,
           "year":1989,"uncertain":"hide","focus":child.pk,"depth":2,"z":1.3,"x":-25}
        r=self.relative.get(self.base+"paths/",q)
        self.assertEqual(r.context["result"]["status"],"found")
        self.assertEqual(r.context["result"]["paths"][0]["steps"][0]["id"],str(self.care.pk))
        self.assertEqual(parse_qs(r.context["reverse_query"])["year"],["1989"])
        self.assertEqual(parse_qs(r.context["path_query"])["z"],["1.3"])
        evidence=self.relative.get(self.base+f"relationships/{self.care.pk}/",q)
        back=parse_qs(urlparse(evidence.context["return_path"]).query)
        self.assertEqual(back["year"],["1989"])
        self.assertEqual(back["x"],["-25.0"])
        r=self.relative.get(self.base+"paths/",{**q,"year":1990})
        self.assertEqual(r.context["result"]["status"],"no_path")
        r=self.relative.get(self.base+"paths/",{**q,"year":1979})
        self.assertEqual(r.context["result"]["status"],"unavailable")
        self.assertContains(r,"Person unavailable")

    def test_dated_profile_timeline_and_current_source_visibility(self):
        child,aunt,adoptive=self.setup_history()
        def event(kind,precision,start=None,end=None,shared=True,wording="Private fictional wording"):
            e=LifeEvent.objects.create(person=child,kind=kind)
            c=LifeClaim.objects.create(event=e,precision=precision,start_year=start,end_year=end,wording=wording,author=self.owner,source="Private fictional source")
            LifeDecision.objects.create(event=e,preferred=c,version=1,shared=shared,reason="Private fictional reason",actor=self.owner,operation=uuid.uuid4())
            return e
        move=event("move","approximate",1987)
        future=event("education","year",1993)
        bounded=event("work","range",1987,1991)
        private=event("other","year",1982,shared=False)
        q={"year":1989,"uncertain":"show","focus":child.pk,"depth":2,"z":1.21,"x":25}
        r=self.relative.get(child.get_absolute_url(),q)
        self.assertContains(r,"Living at this date")
        self.assertEqual({x["id"] for x in r.context["timeline"]},{move.pk,bounded.pk})
        self.assertTrue(all(x["historical_uncertain"] for x in r.context["timeline"]))
        self.assertNotContains(r,"Private fictional source")
        self.assertNotContains(r,"1993")
        self.assertEqual({x["id"] for x in r.context["relatives"]},{aunt.pk,self.people[2].pk})
        hidden=self.relative.get(child.get_absolute_url(),{**q,"uncertain":"hide"})
        self.assertEqual(hidden.context["timeline"],[])
        later=self.relative.get(child.get_absolute_url(),{**q,"year":1993,"uncertain":"hide"})
        self.assertEqual({x["id"] for x in later.context["timeline"]},{future.pk,bounded.pk})
        self.assertNotIn(aunt.pk,{x["id"] for x in later.context["relatives"]})
        # A current authorized source can be inspected even outside its selected year.
        source=self.relative.get(child.get_absolute_url()+f"life/event/{future.pk}/",q)
        self.assertEqual(source.status_code,200)
        self.assertContains(source,"1993")
        self.assertNotContains(source,"Private fictional reason")
        self.assertEqual(self.relative.get(child.get_absolute_url()+f"life/event/{private.pk}/",q).status_code,404)
        owner=self.client.get(child.get_absolute_url()+f"life/event/{future.pk}/",q)
        self.assertContains(owner,"Private fictional source")
        from urllib.parse import parse_qs,urlparse
        self.assertEqual(parse_qs(urlparse(source.context["return_tree"]).query)["year"],["1989"])
        absent=self.relative.get(child.get_absolute_url(),{**q,"year":1979})
        self.assertContains(absent,"Not in this dated view")
        self.assertEqual(absent.context["relatives"],[])
        self.assertEqual(absent.context["timeline"],[])

    def test_head_and_link_evidence_remain_current_authorized_with_dated_return(self):
        child,aunt,adoptive=self.setup_history()
        h=HeadDesignation.objects.create(workspace=self.w,person=aunt,start_year=1970,end_year=1990,shared=True,
          source="Private fictional designation",recorded_by=self.owner,operation=uuid.uuid4())
        q={"year":1990,"uncertain":"hide","focus":child.pk,"z":1.2,"x":31,"mode":"heads"}
        head=self.relative.get(self.base+f"heads/{h.pk}/",q)
        self.assertContains(head,"Not in this dated view")
        self.assertNotContains(head,"Private fictional designation")
        self.assertIn("year=1990",head.context["return_tree"])
        link=self.relative.get(self.base+f"relationships/{self.care.pk}/",q)
        self.assertContains(link,"Not in this dated view")
        self.assertIn("year=1990",link.context["return_tree"])
