"""AC-602: filtered exact route and term proofs never widen the visible network."""
import uuid
from django.test import TestCase
from . import test_r6_network as network,test_r5_group_controls as controls
from .models import FamilyGroup,Relationship,TermPublication,FamilySelectionRevision

class NetworkControlTests(TestCase):
    setUp=network.NetworkTests.setUp
    link=network.NetworkTests.link
    family=network.NetworkTests.family
    prepare=network.NetworkTests.prepare
    chosen=network.NetworkTests.chosen
    confirm=network.NetworkTests.confirm
    parent=network.NetworkTests.parent
    payload=controls.GroupControlsTests.payload
    edition=controls.GroupControlsTests.edition
    save_draft=controls.GroupControlsTests.save_draft
    submit=controls.GroupControlsTests.submit
    approve=controls.GroupControlsTests.approve
    def test_filtered_paths_choose_exact_parallel_edge_and_stale_id(self):
        a=self.parent("a","shared",basis="birth",basis_shared=True,shared=True)
        b=self.parent("a","shared",basis="adoptive",basis_shared=True,shared=True)
        hidden=self.parent("b","shared",basis="adoptive",basis_shared=False,shared=True)
        q={"view":"network","focus":self.people["shared"].pk,"depth":2,"net_from":self.people["shared"].pk,"net_to":self.people["a"].pk}
        r=self.relative.get(self.base+"tree/",q);self.assertEqual(r.status_code,200)
        routes=r.context["network_controls"]["routes"]
        direct=[x for x in routes if len(x["steps"])==1]
        self.assertEqual({x["steps"][0]["id"] for x in direct},{str(a.pk),str(b.pk)})
        alternate=next(x for x in direct if x["steps"][0]["id"]==str(b.pk))
        chosen=self.relative.get(self.base+"tree/",{**q,"net_route":alternate["token"]})
        self.assertEqual(chosen.context["graph"]["highlight"]["edges"],[str(b.pk)])
        filtered=self.relative.get(self.base+"tree/",{**q,"net_types":"birth","net_route":alternate["token"]})
        self.assertEqual({e["id"] for e in filtered.context["graph"]["edges"]},{str(a.pk)})
        self.assertEqual(filtered.context["graph"]["highlight"]["edges"],[])
        self.assertContains(filtered,"Selected route is no longer available")
        self.assertNotContains(filtered,str(hidden.pk))
        none=self.relative.get(self.base+"tree/",{**q,"net_types":"care"})
        self.assertEqual(none.context["network_controls"]["routes"],[])
        self.assertContains(none,"No route in the displayed")
    def test_filtered_group_term_proof_remains_original_family_and_exact_edition(self):
        a=self.parent("a","shared",basis="birth",basis_shared=True,shared=True)
        b=self.parent("b","shared",basis="birth",basis_shared=True,shared=True)
        va=self.edition("Fictional A","A meaning","Variant A");vb=self.edition("Fictional B","B meaning","Variant B")
        url,r=self.prepare([self.a,self.b])
        self.client.post(url,{"action":"preview","joins":[self.chosen(r,"relationship",self.ab.pk)],f"edition_{self.a.pk}":va.pk,f"edition_{self.b.pk}":vb.pk})
        self.confirm(url);group=FamilyGroup.objects.get()
        p=va.versions.get()
        q={"view":"network","group":group.pk,"focus":self.people["shared"].pk,"net_term":p.pk,"net_family":self.a.pk,"net_target":self.people["a"].pk}
        r=self.relative.get(self.base+"tree/",q)
        self.assertEqual(r.context["graph"]["highlight"]["edges"],[str(a.pk)])
        self.assertNotIn(str(b.pk),r.context["graph"]["highlight"]["edges"])
        bad=self.relative.get(self.base+"tree/",{**q,"net_family":self.b.pk})
        self.assertEqual(bad.context["graph"]["highlight"]["edges"],[])
        self.assertContains(bad,"Term evidence is unavailable")
        filtered=self.relative.get(self.base+"tree/",{**q,"net_types":"care"})
        self.assertEqual(filtered.context["graph"]["highlight"]["edges"],[])
        self.assertContains(filtered,"No complete route for this term in the displayed")
        self.assertContains(filtered,"selected join hidden")
        group.refresh_from_db();self.assertEqual(group.revisions.count(),1)
    def test_route_budget_and_selected_join_not_substituted(self):
        from .network_controls import routes_for
        graph={"focus":"a","nodes":[{"id":x,"name":x} for x in "abc"],"edges":[{"id":f"e{i}","from":a,"to":b,"kind":"parentage","label":"Parentage"} for i,(a,b) in enumerate([("a","b"),("b","c"),("a","c")])],"bounded":False}
        r=routes_for(graph,"a","c",state_limit=1)
        self.assertTrue(r["limited"])
    def test_two_parent_witnesses_must_both_be_visible(self):
        parents=[self.parent(a,b,basis=basis,basis_shared=True,shared=True) for a,b,basis in (
            ("a","shared","birth"),("a","same_a","birth"),("b","shared","adoptive"),("b","same_a","adoptive"))]
        draft=self.save_draft([[{"go":"sibling","shared_parents":2}]],bases=["birth","adoptive"],label="Reviewed siblings",meaning="Two recorded shared parents")
        self.approve(self.submit(draft))
        from .models import VocabularyEdition
        edition=VocabularyEdition.objects.get();p=edition.versions.get()
        q={"view":"network","focus":self.people["shared"].pk,"depth":2,"edition":edition.pk,
            "net_term":p.pk,"net_target":self.people["same_a"].pk}
        r=self.relative.get(self.base+"tree/",q);self.assertEqual(r.status_code,200)
        h=r.context["graph"]["highlight"]
        self.assertEqual(len(h["edges"]),2)
        self.assertEqual(set(h["edges"]+h["witness_edges"]),{str(p.pk) for p in parents})
        self.assertEqual(len(h["witness_people"]),4)
        filtered=self.relative.get(self.base+"tree/",{**q,"net_types":"birth"})
        self.assertEqual(filtered.context["graph"]["highlight"]["edges"],[])
        self.assertContains(filtered,"No complete route for this term in the displayed")
    def test_reviewed_direct_inclusion_is_not_a_route(self):
        from .models import TermException,VocabularyEdition
        draft=self.save_draft([[{"go":"parent"}]])
        e=self.relative.post(draft+"exceptions/new/",{"version":1,"focus":self.people["shared"].pk,"target":self.people["same_a"].pk,
            "effect":"include","source":"Fictional direct evidence","reason":"Fictional direct kinship decision"})
        self.assertEqual(e.status_code,302)
        self.assertEqual(self.client.post(e.url,{"action":"approve"}).status_code,302)
        self.approve(self.submit(draft,exceptions=[TermException.objects.get().pk]))
        edition=VocabularyEdition.objects.get();pub=edition.versions.get()
        r=self.relative.get(self.base+"tree/",{"view":"network","selection":self.a.pk,"focus":self.people["shared"].pk,
            "edition":edition.pk,"net_term":pub.pk,"net_target":self.people["same_a"].pk,"net_types":""})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,"Reviewed direct inclusion. This is not a relationship route.")
        self.assertEqual(r.context["graph"]["highlight"]["kind"],"direct")
        self.assertEqual(r.context["graph"]["highlight"]["edges"],[])
        self.assertEqual(r.context["graph"]["highlight"]["people"],[str(self.people["same_a"].pk)])
