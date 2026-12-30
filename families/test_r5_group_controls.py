"""AC-505: independent pinned terms and review-first ungroup."""
import json,uuid
from django.test import TestCase
from . import test_r5_groups as groups
from . import test_r4_publication as publication
from .models import FamilyGroup,FamilyGroupRevision,FamilySelectionRevision,Relationship,TermPublication,VocabularyEdition,Person

class GroupControlsTests(TestCase):
    setUp=groups.FamilyGroupTests.setUp
    link=groups.FamilyGroupTests.link
    family=groups.FamilyGroupTests.family
    prepare=groups.FamilyGroupTests.prepare
    chosen=groups.FamilyGroupTests.chosen
    confirm=groups.FamilyGroupTests.confirm
    save_draft=publication.PublicationTests.save_draft
    submit=publication.PublicationTests.submit
    approve=publication.PublicationTests.approve
    def payload(self,routes,**kw):
        return {"vocabulary":"Fictional A","language":"Variant A","label":"Shared word","meaning":"A meaning","focus":self.people["shared"].pk,"bases":["birth"],"branches":json.dumps(routes),"action":"save",**kw}
    def edition(self,name,meaning,language):
        draft=self.save_draft([[{"go":"parent"}]],vocabulary=name,meaning=meaning,language=language)
        self.approve(self.submit(draft))
        return VocabularyEdition.objects.get(vocabulary__name=name)
    def test_pinned_distinct_scopes_and_proofs(self):
        # Both families contain the focus and only one of its two parents.
        for key in ("a","b"):
            Relationship.objects.create(workspace=self.w,from_person=self.people[key],to_person=self.people["shared"],kind="parentage",
                basis="birth",basis_shared=True,shared=True,source="Fictional parentage",extended=True,recorded_by=self.owner)
        a=self.edition("Fictional A","A meaning","Variant A")
        b=self.edition("Fictional B","B meaning","Variant B")
        url,r=self.prepare([self.a,self.b])
        token=self.chosen(r,"person",self.people["shared"].pk)
        data={"action":"preview","joins":[token],f"edition_{self.a.pk}":str(a.pk),f"edition_{self.b.pk}":str(b.pk)}
        self.assertEqual(self.client.post(url,data).status_code,200)
        self.confirm(url)
        group=FamilyGroup.objects.get()
        self.assertEqual(group.revisions.get().recipe["editions"],{str(self.a.pk):str(a.pk),str(self.b.pk):str(b.pk)})
        query={"group":group.pk,"focus":self.people["shared"].pk,"edition":b.pk}
        tree=self.relative.get(self.base+"tree/",query)
        self.assertEqual(tree.status_code,200)
        by_name={n["name"]:n["term_labels"] for n in tree.context["graph"]["nodes"]}
        self.assertEqual([(x["family"],x["meaning"]) for x in by_name["Alpha"]],[("Family A","A meaning")])
        self.assertEqual([(x["family"],x["meaning"]) for x in by_name["Beta"]],[("Family B","B meaning")])
        directory=self.relative.get(self.base+"directory/",query)
        self.assertEqual({n["name"]:n["term_labels"] for n in directory.context["records"] if n["term_labels"]},{"Alpha":by_name["Alpha"],"Beta":by_name["Beta"]})
        profile=self.relative.get(self.base+f'people/{self.people["a"].pk}/',query)
        label=profile.context["term_labels"][0]
        self.assertContains(profile,"Family A · Variant A · Edition 1")
        proof=self.relative.get(self.base+f'terms/published/{label["id"]}/',{"group":group.pk,"family":self.a.pk,"edition":a.pk,"focus":self.people["shared"].pk})
        self.assertEqual({m["person"]["name"] for m in proof.context["result"]["matches"]},{"Alpha"})
        self.assertEqual(self.relative.get(self.base+f'terms/published/{label["id"]}/',{"group":group.pk,"family":self.b.pk,"edition":a.pk,"focus":self.people["shared"].pk}).status_code,404)
        draft=TermPublication.objects.get(pk=label["id"]).draft
        revised=self.relative.post(self.base+f"terms/{draft.pk}/",self.payload([[{"go":"child"}]],action="save",version=1))
        self.assertEqual(revised.status_code,302)
        self.approve(self.submit(revised.url,version=2))
        self.assertEqual(VocabularyEdition.objects.filter(vocabulary=a.vocabulary).count(),2)
        self.assertEqual(self.relative.get(self.base+f'people/{self.people["a"].pk}/',query).context["term_labels"],[label])
        # Exclude the other family when the focus is only in A.
        other=self.relative.get(self.base+"tree/",{"group":group.pk,"focus":self.people["a"].pk})
        self.assertContains(other,"Focus is not in this family")
    def test_ungroup_review_preserves_originals_and_replay(self):
        url,r=self.prepare([self.a,self.b]);self.client.post(url,{"action":"preview","joins":[self.chosen(r,"person",self.people["shared"].pk)]})
        detail=self.confirm(url);group=FamilyGroup.objects.get()
        archive=detail+"ungroup/"
        self.assertEqual(self.relative.get(archive).status_code,404)
        review=self.client.get(archive);self.assertEqual(review.status_code,200)
        self.assertContains(review,"Original families")
        payload={"operation":review.context["operation"],"version":1,"source":"Fictional ungroup reason","action":"confirm"}
        self.assertEqual(self.client.post(archive,payload).status_code,302)
        self.assertEqual(self.client.post(archive,payload).status_code,302)
        self.assertEqual(group.revisions.count(),2)
        self.assertTrue(group.revisions.get(version=2).archived)
        self.assertEqual(self.relative.get(detail).status_code,404)
        self.assertNotContains(self.relative.get(self.base+"groups/"),"Fictional combined view")
        self.assertEqual(FamilySelectionRevision.objects.count(),3)
        self.assertEqual(Person.objects.count(),6)
        self.assertEqual(Relationship.objects.count(),3)
        self.assertEqual(self.relative.get(self.base+f"selections/{self.a.pk}/").status_code,200)
    def test_overlapping_labels_remain_distinct_and_hidden_family_loses_terms(self):
        overlap=self.family("Overlap family",["a","shared","b"])
        Relationship.objects.create(workspace=self.w,from_person=self.people["a"],to_person=self.people["shared"],kind="parentage",
            basis="birth",basis_shared=True,shared=True,source="Fictional parentage",extended=True,recorded_by=self.owner)
        a=self.edition("Fictional A","A meaning","Variant A")
        b=self.edition("Fictional B","B meaning","Variant B")
        url,r=self.prepare([self.a,overlap])
        join=self.chosen(r,"person",self.people["shared"].pk)
        self.client.post(url,{"action":"preview","joins":[join],f"edition_{self.a.pk}":a.pk,f"edition_{overlap.pk}":b.pk})
        detail=self.confirm(url);group=FamilyGroup.objects.get()
        profile=self.base+f'people/{self.people["a"].pk}/'
        query={"group":group.pk,"focus":self.people["shared"].pk}
        labels=self.relative.get(profile,query).context["term_labels"]
        self.assertEqual({(x["label"],x["family"],x["meaning"]) for x in labels},{("Shared word","Family A","A meaning"),("Shared word","Overlap family","B meaning")})
        previous=overlap.revisions.get()
        FamilySelectionRevision.objects.create(selection=overlap,version=2,name="Private newer name",recipe=previous.recipe,shared=False,
            source="Fictional private review",actor=self.owner,operation=uuid.uuid4())
        response=self.relative.get(profile,query)
        self.assertNotContains(response,"Private newer name")
        self.assertNotContains(response,"B meaning")
        self.assertEqual(len(response.context["term_labels"]),1)
        self.assertFalse(self.relative.get(detail).context["result"]["connected"])
    def test_stale_ungroup_requires_new_review(self):
        url,r=self.prepare([self.a,self.b]);self.client.post(url,{"action":"preview","joins":[self.chosen(r,"person",self.people["shared"].pk)]})
        detail=self.confirm(url);group=FamilyGroup.objects.get()
        ungroup=detail+"ungroup/";r=self.client.get(ungroup)
        previous=group.revisions.get()
        FamilyGroupRevision.objects.create(group=group,version=2,name=previous.name,recipe=previous.recipe,shared=True,
            source="Fictional later revision",actor=self.owner,operation=uuid.uuid4())
        response=self.client.post(ungroup,{"operation":r.context["operation"],"version":1,"source":"Fictional stale reason","action":"confirm"})
        self.assertEqual(response.status_code,409)
        self.assertEqual(group.revisions.count(),2)
        self.assertEqual(self.relative.get(detail).status_code,200)
