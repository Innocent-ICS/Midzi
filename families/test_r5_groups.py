"""AC-503/504: join exact identities or recorded links, not lookalike names."""
import uuid
from django.contrib.auth import get_user_model
from django.test import Client,TestCase
from django.utils import timezone
from .models import Membership,Workspace,Person,ProfileRevision,Relationship,FamilySelection,FamilySelectionRevision

class FamilyGroupTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("groups-owner@example.test")
        self.reader=get_user_model().objects.create_user("groups-relative@example.test")
        self.w=Workspace.objects.create(name="Fictional groups")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.reader,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.people={}
        for key,name in (("a","Alpha"),("b","Beta"),("c","Gamma"),("same_a","Same name"),("same_b","Same name"),("shared","Shared person")):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4());self.people[key]=p
            ProfileRevision.objects.create(person=p,author=self.owner,number=1,name=name)
        self.ab=self.link("a","b");self.bc=self.link("b","c");self.ac=self.link("a","c")
        self.a=self.family("Family A",["a","same_a","shared"])
        self.b=self.family("Family B",["b","same_b","shared"])
        self.c=self.family("Family C",["c"])
        self.base=self.w.get_absolute_url()
    def link(self,a,b,shared=True):
        one,two=sorted([self.people[a],self.people[b]],key=lambda p:p.pk)
        return Relationship.objects.create(workspace=self.w,from_person=one,to_person=two,kind="partnership",union_kind="marriage",
            period_key="union:?:?:unknown",extended=True,recorded_by=self.owner,shared=shared,source="Private fictional marriage evidence")
    def family(self,name,members,shared=True):
        family=FamilySelection.objects.create(workspace=self.w)
        FamilySelectionRevision.objects.create(selection=family,version=1,name=name,recipe={"root":None,"direction":"manual","depth":2,"bases":["all"],"role":"",
            "origins":["all"],"care":False,"partners":False,"includes":sorted(str(self.people[p].pk) for p in members),"excludes":[]},
            source="Private fictional family note",shared=shared,actor=self.owner,operation=uuid.uuid4())
        return family
    def prepare(self,families,shared=True):
        r=self.client.post(self.base+"groups/new/",{"name":"Fictional combined view","families":[p.pk for p in families],"shared":"on" if shared else "",
            "source":"Private fictional group review"})
        self.assertEqual(r.status_code,302,r.content[:250])
        review=self.client.get(r.url);self.assertEqual(review.status_code,200)
        return r.url,review
    def chosen(self,r,kind,evidence):
        return next(c["token"] for c in r.context["result"]["candidates"] if c["kind"]==kind and c["evidence"]==str(evidence))
    def preview(self,url,tokens):return self.client.post(url,{"action":"preview","joins":tokens})
    def confirm(self,url):
        r=self.client.post(url,{"action":"confirm"});self.assertEqual(r.status_code,302,r.content[:250]);return r.url
    def test_ac503_shared_identity_singular_profile_and_badges(self):
        from .models import FamilyGroup,FamilyGroupRevision
        url,r=self.prepare([self.a,self.b])
        candidates=r.context["result"]["candidates"]
        self.assertEqual([c["evidence"] for c in candidates if c["kind"]=="person"],[str(self.people["shared"].pk)])
        forged="|".join([*sorted([str(self.a.pk),str(self.b.pk)]),"person",str(self.people["same_a"].pk)])
        self.assertEqual(self.preview(url,[forged]).status_code,400)
        token=self.chosen(r,"person",self.people["shared"].pk)
        reviewed=self.preview(url,[token]);self.assertEqual(reviewed.status_code,200)
        self.assertTrue(reviewed.context["result"]["connected"])
        detail=self.confirm(url)
        self.assertEqual(self.confirm(url),detail)
        result=self.relative.get(detail).context["result"];self.assertEqual(len(result["members"]),5)
        person=next(m for m in result["members"] if m["person"]["id"]==self.people["shared"].pk)
        self.assertEqual({f["name"] for f in person["families"]},{"Family A","Family B"})
        self.assertEqual(len([m for m in result["members"] if m["person"]["name"]=="Same name"]),2)
        self.assertEqual(FamilyGroupRevision.objects.count(),1)
        tree=self.relative.get(self.base+"tree/",{"group":FamilyGroup.objects.get().pk})
        self.assertEqual(len(tree.context["graph"]["nodes"]),5)
        self.assertEqual(len([n for n in tree.context["graph"]["nodes"] if n.get("group_join_person")]),1)
        self.assertEqual(Person.objects.filter(workspace=self.w).count(),6)
        self.assertNotContains(self.relative.get(detail),"Private fictional group review")
    def test_ac504_two_exact_joins_needed_and_other_links_distinct(self):
        from .models import FamilyGroup
        url,r=self.prepare([self.a,self.b,self.c])
        ab=self.chosen(r,"relationship",self.ab.pk);bc=self.chosen(r,"relationship",self.bc.pk)
        review=self.preview(url,[ab]);self.assertFalse(review.context["result"]["connected"])
        self.assertEqual(self.client.post(url,{"action":"confirm"}).status_code,409)
        self.assertEqual(FamilyGroup.objects.count(),0)
        review=self.preview(url,[ab,bc]);self.assertTrue(review.context["result"]["connected"])
        self.assertEqual({j["evidence"] for j in review.context["result"]["joins"] if j["valid"]},{str(self.ab.pk),str(self.bc.pk)})
        self.assertIn(str(self.ac.pk),{e["id"] for e in review.context["result"]["additional_links"]})
        detail=self.confirm(url);self.assertEqual(self.relative.get(detail).status_code,200)
        self.assertEqual(Relationship.objects.filter(workspace=self.w).count(),3)
    def test_stale_and_private_group_permission(self):
        from .models import FamilyGroup
        url,r=self.prepare([self.a,self.b])
        token=self.chosen(r,"relationship",self.ab.pk)
        self.preview(url,[token])
        self.ab.archived_at=timezone.now();self.ab.save(update_fields=["archived_at"])
        self.assertEqual(self.client.post(url,{"action":"confirm"}).status_code,409)
        self.assertEqual(FamilyGroup.objects.count(),0)
        private=self.family("Private Family",["c"],False)
        invalid=self.client.post(self.base+"groups/new/",{"name":"Bad group","families":[self.a.pk,private.pk],"shared":"on","source":"Fictional review"})
        self.assertEqual(invalid.status_code,400)
        url,r=self.prepare([self.a,private],shared=False)
        self.preview(url,[self.chosen(r,"relationship",self.ac.pk)])
        self.assertEqual(self.relative.get(self.confirm(url)).status_code,404)
    def test_current_group_does_not_substitute_when_chosen_join_is_unavailable(self):
        url,r=self.prepare([self.a,self.b,self.c])
        self.preview(url,[self.chosen(r,"relationship",self.ab.pk),self.chosen(r,"relationship",self.bc.pk)])
        detail=self.confirm(url)
        self.bc.archived_at=timezone.now();self.bc.save(update_fields=["archived_at"])
        after=self.relative.get(detail)
        self.assertEqual(after.status_code,200)
        self.assertFalse(after.context["result"]["connected"])
        self.assertEqual(len([j for j in after.context["result"]["joins"] if j["valid"]]),1)
        self.assertIn(str(self.ac.pk),{e["id"] for e in after.context["result"]["additional_links"]})
        self.assertContains(after,"No replacement join is inferred")
        # A newer private family revision hides its name and membership in a shared group.
        prior=self.c.revisions.get(version=1)
        FamilySelectionRevision.objects.create(selection=self.c,version=2,name="Private unseen new name",recipe=prior.recipe,shared=False,
            source="Private note",actor=self.owner,operation=uuid.uuid4())
        after=self.relative.get(detail)
        self.assertNotContains(after,"Private unseen new name")
        self.assertNotContains(after,"Gamma")
        self.assertTrue(after.context["result"]["missing"])
    def test_combined_canvas_parentage_layout_uses_actual_links_only(self):
        from .models import FamilyGroup
        for key in ("a","b"):
            Relationship.objects.create(workspace=self.w,from_person=self.people[key],to_person=self.people["shared"],kind="parentage",
                basis="birth",shared=True,basis_shared=True,source="Fictional parentage",extended=True,recorded_by=self.owner)
        url,r=self.prepare([self.a,self.b])
        self.preview(url,[self.chosen(r,"person",self.people["shared"].pk)]);self.confirm(url)
        r=self.relative.get(self.base+"tree/",{"group":FamilyGroup.objects.get().pk})
        graph=r.context["graph"];nodes={n["name"]:n for n in graph["nodes"] if n["name"]!="Same name"}
        self.assertGreater(nodes["Shared person"]["generation"],nodes["Alpha"]["generation"])
        self.assertGreater(nodes["Shared person"]["generation"],nodes["Beta"]["generation"])
        self.assertEqual(len(graph["nodes"]),5)
