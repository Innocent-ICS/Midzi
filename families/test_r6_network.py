"""AC-601: one identity, exact parallel relationships, scoped responsive network."""
import uuid
from urllib.parse import parse_qs,urlparse
from django.test import TestCase
from .models import FamilyGroup,Relationship
from . import test_r5_groups as groups

class NetworkTests(TestCase):
    setUp=groups.FamilyGroupTests.setUp
    link=groups.FamilyGroupTests.link
    family=groups.FamilyGroupTests.family
    prepare=groups.FamilyGroupTests.prepare
    chosen=groups.FamilyGroupTests.chosen
    confirm=groups.FamilyGroupTests.confirm
    def parent(self,a,b,**kw):
        return Relationship.objects.create(workspace=self.w,from_person=self.people[a],to_person=self.people[b],kind="parentage",
            source="Private fictional source",extended=True,recorded_by=self.owner,**kw)
    def test_network_dedup_parallel_links_and_permission(self):
        for a,b in (("c","a"),("c","b"),("a","shared"),("b","shared")):
            self.parent(a,b,basis="birth",basis_shared=True,shared=True)
        adopt=self.parent("a","shared",basis="adoptive",shared=True,basis_shared=True)
        care=Relationship.objects.create(workspace=self.w,from_person=self.people["a"],to_person=self.people["shared"],kind="care",care_kind="informal",
            period_key="care:informal:?:?:unknown",source="Private fictional care",extended=True,recorded_by=self.owner,shared=True)
        hidden=self.parent("same_a","shared",basis="birth",shared=False)
        r=self.relative.get(self.base+"tree/",{"view":"network","focus":self.people["shared"].pk,"depth":2})
        self.assertEqual(r.status_code,200);self.assertContains(r,"Family network")
        graph=r.context["graph"]
        self.assertEqual(len({n["id"] for n in graph["nodes"]}),len(graph["nodes"]))
        self.assertEqual(len([n for n in graph["nodes"] if n["name"]=="Gamma"]),1)
        edges={e["id"]:e for e in graph["edges"]}
        self.assertIn(str(care.pk),edges);self.assertEqual(edges[str(adopt.pk)]["basis"],"Adoptive")
        self.assertNotIn(str(hidden.pk),edges)
        self.assertNotContains(r,"Private fictional source")
        self.assertNotContains(r,str(hidden.pk))
        self.assertEqual(len(r.context["network_edges"]),len(graph["edges"]))
    def test_network_scope_preserves_selected_join(self):
        url,r=self.prepare([self.a,self.b])
        self.client.post(url,{"action":"preview","joins":[self.chosen(r,"relationship",self.ab.pk)]})
        self.confirm(url);g=FamilyGroup.objects.get()
        r=self.relative.get(self.base+"tree/",{"view":"network","group":g.pk,"focus":self.people["a"].pk})
        graph=r.context["graph"]
        self.assertEqual({n["name"] for n in graph["nodes"]},{"Alpha","Beta","Same name","Shared person"})
        self.assertEqual([e["id"] for e in graph["edges"] if e["selected_join"]],[str(self.ab.pk)])
        self.assertNotIn(str(self.ac.pk),{e["id"] for e in graph["edges"]})
        s=self.relative.get(self.base+"tree/",{"view":"network","selection":self.a.pk,"focus":self.people["a"].pk})
        self.assertEqual({n["name"] for n in s.context["graph"]["nodes"]},{"Alpha","Shared person","Same name"})
    def test_return_preserves_tree_camera_and_focus(self):
        q={"view":"network","focus":self.people["b"].pk,"depth":2,"z":1.1,"x":9,"y":2,
           "tree_focus":self.people["a"].pk,"tree_depth":3,"tree_z":1.5,"tree_x":54,"tree_y":-31,"tree_mode":"fathers","tree_basis":"birth"}
        r=self.relative.get(self.base+"tree/",q)
        state=parse_qs(r.context["network_return_query"])
        self.assertEqual(state["focus"],[str(self.people["a"].pk)])
        self.assertEqual(state["depth"],["3"]);self.assertEqual(state["z"],["1.5"])
        self.assertEqual(state["mode"],["fathers"]);self.assertEqual(state["basis"],["birth"])
        p=self.relative.get(self.base+f'people/{self.people["b"].pk}/',q)
        self.assertEqual(parse_qs(urlparse(p.context["return_tree"]).query)["view"],["network"])
