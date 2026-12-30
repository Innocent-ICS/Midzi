"""AC-405/406: evidence, overlapping senses and honest comparisons."""
from unittest.mock import patch
from . import test_r4_reusable as reusable
from django.test import TestCase
from .models import TermDraft,PersonDescriptorRevision

class ExplanationTests(TestCase):
    setUp=reusable.ReusableRuleTests.setUp
    step=reusable.ReusableRuleTests.step
    payload=reusable.ReusableRuleTests.payload
    def test_shared_parent_witnesses_and_overlap(self):
        s=self.step
        routes=[[s("parent",role="mother"),s("sibling",sex="male",shared_parents=2)]]
        url=self.relative.post(self.base+"terms/new/",self.payload(routes,action="save",meaning="Mother's brother")).url
        first=TermDraft.objects.get()
        data=self.payload(routes,meaning="Another sense",compare_sense=first.pk,known_positive=self.people["simba"].pk,known_exclusion=self.people["kuda"].pk)
        r=self.relative.post(self.base+"terms/new/",data)
        self.assertEqual(r.status_code,200)
        result=r.context["result"];match=result["matches"][0]
        self.assertEqual(len(match["proofs"]),2)
        for proof in match["proofs"]:
            self.assertEqual({p["name"] for p in proof["tests"][-1]["shared_parents"]},{"Tendai","Lindi"})
            self.assertIn("Male",proof["tests"][-1]["conditions"])
        self.assertEqual([p["name"] for p in result["overlap"]["people"]],["Simba"])
        self.assertEqual([c["status"] for c in result["checks"]],["pass","pass"])
        self.assertContains(r,"Two distinct shared parents")
        self.assertContains(r,"Overlapping senses")
        self.assertContains(r,"Expected match")
        self.assertNotContains(r,"Private fictional descriptor")
        self.assertEqual(TermDraft.objects.count(),1)
    def test_saved_comparison_and_incomplete_exclusion(self):
        s=self.step
        data=self.payload([[s("parent")]],action="save")
        url=self.relative.post(self.base+"terms/new/",data).url
        r=self.relative.post(url,self.payload([[s("child")]],version=1,compare_saved="on",focus=self.people["rudo"].pk))
        diff=r.context["result"]["comparison"]
        self.assertEqual({p["name"] for p in diff["added"]},{"Tariro"})
        self.assertEqual({p["name"] for p in diff["lost"]},{"Rudo","Farai"})
        with patch("families.term_engine.MAX_STATES",0):
            r=self.relative.post(url,self.payload([[s("parent")]],version=1,compare_saved="on",known_exclusion=self.people["kuda"].pk))
        self.assertTrue(r.context["result"]["limited"])
        self.assertFalse(r.context["result"]["comparison"]["complete"])
        self.assertEqual(r.context["result"]["checks"][0]["status"],"unknown")
        self.assertContains(r,"Incomplete preview")
    def test_private_draft_not_a_comparison_candidate(self):
        foreign=self.client.post(self.base+"terms/new/",self.payload([[self.step("parent")]],action="save",meaning="Private owner meaning"))
        self.assertEqual(foreign.status_code,302)
        draft=TermDraft.objects.get()
        r=self.relative.post(self.base+"terms/new/",self.payload([[self.step("parent")]],compare_sense=draft.pk))
        self.assertEqual(r.status_code,400)
        self.assertNotContains(r,"Private owner meaning",status_code=400)
    def test_missing_or_unshared_descriptor_not_a_match(self):
        s=self.step
        PersonDescriptorRevision.objects.filter(person=self.people["simba"]).update(shared=False)
        r=self.relative.post(self.base+"terms/new/",self.payload([[s("parent",role="mother"),s("sibling",sex="male",shared_parents=2)]],known_positive=self.people["simba"].pk))
        self.assertEqual(r.context["result"]["matches"],[])
        self.assertEqual(r.context["result"]["checks"][0]["status"],"fail")
        self.assertContains(r,"Missing or withheld evidence cannot satisfy a rule")
    def test_hidden_second_parent_and_different_vocabulary(self):
        from .models import Relationship
        Relationship.objects.filter(from_person=self.people["lindi"],to_person=self.people["simba"]).update(shared=False)
        routes=[[self.step("parent",role="mother"),self.step("sibling",sex="male",shared_parents=2)]]
        r=self.relative.post(self.base+"terms/new/",self.payload(routes))
        self.assertEqual(r.context["result"]["matches"],[])
        self.assertNotContains(r,"Two distinct shared parents required")
        self.relative.post(self.base+"terms/new/",self.payload(routes,action="save",vocabulary="Another fictional vocabulary"))
        draft=TermDraft.objects.get()
        r=self.relative.post(self.base+"terms/new/",self.payload(routes,compare_sense=draft.pk))
        self.assertEqual(r.status_code,400)
        self.assertContains(r,"Choose a sense in the same vocabulary and language",status_code=400)
