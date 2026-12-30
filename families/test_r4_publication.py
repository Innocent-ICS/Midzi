"""AC-407: reviewed terms are immutable independent vocabulary editions."""
from django.test import TestCase
from . import test_r4_reusable as reusable
from .models import TermDraft

class PublicationTests(TestCase):
    setUp=reusable.ReusableRuleTests.setUp
    step=reusable.ReusableRuleTests.step
    payload=reusable.ReusableRuleTests.payload
    def save_draft(self,routes,**kw):
        r=self.relative.post(self.base+"terms/new/",self.payload(routes,action="save",**kw))
        self.assertEqual(r.status_code,302)
        return r.url
    def submit(self,url,**kw):
        r=self.relative.post(url+"publish/",{"version":1,"change_note":"Fictional family review",**kw})
        self.assertEqual(r.status_code,302)
        return r.url
    def approve(self,url):
        r=self.client.get(url)
        self.assertEqual(r.status_code,200)
        r=self.client.post(url,{"action":"approve","review_digest":r.context["review_digest"]})
        self.assertEqual(r.status_code,302)
        return r.url
    def test_review_and_independent_editions(self):
        from .models import TermVocabulary,TermPublication,VocabularyEdition
        one=self.save_draft([[self.step("parent")]],vocabulary="Fictional vocabulary A")
        submission=self.submit(one)
        self.assertEqual(TermVocabulary.objects.count(),0)
        self.assertEqual(self.relative.post(submission,{"action":"approve"}).status_code,404)
        published=self.approve(submission)
        self.assertEqual(TermVocabulary.objects.count(),1)
        first=TermPublication.objects.get(status="approved")
        self.assertEqual(first.number,1)
        self.assertEqual(VocabularyEdition.objects.count(),1)
        self.assertContains(self.relative.get(published),"Fictional vocabulary A")
        two=self.save_draft([[self.step("child")]],vocabulary="Fictional vocabulary B")
        self.approve(self.submit(two))
        self.assertEqual(TermVocabulary.objects.count(),2)
        self.assertEqual(VocabularyEdition.objects.count(),2)
        self.relative.post(one,{**self.payload([[self.step("child")]],vocabulary="Fictional vocabulary A",action="save",version=1)})
        self.approve(self.submit(one,version=2))
        first.refresh_from_db()
        self.assertEqual(first.number,1)
        self.assertEqual(first.rule_snapshot["branches"][0][0]["go"],"parent")
        editions=VocabularyEdition.objects.filter(vocabulary=first.category.vocabulary).order_by("number")
        self.assertEqual([e.number for e in editions],[1,2])
        self.assertEqual(editions[0].versions.get().pk,first.pk)
        self.assertEqual(editions[1].versions.get().rule_snapshot["branches"][0][0]["go"],"child")
    def test_stale_review_and_private_evidence(self):
        from .models import TermPublication,PersonDescriptorRevision
        PersonDescriptorRevision.objects.filter(person=self.people["farai"]).update(shared=False)
        one=self.save_draft([[self.step("parent",sex="male")]])
        url=self.submit(one)
        review=self.client.get(url)
        self.assertEqual(review.context["result"]["matches"],[])
        self.relative.post(one,self.payload([[self.step("child")]],action="save",version=1))
        r=self.client.post(url,{"action":"approve","review_digest":review.context["review_digest"]})
        self.assertEqual(r.status_code,409)
        self.assertEqual(TermPublication.objects.get().status,"pending")
    def test_pinned_edition_consistent_on_tree_directory_and_profile(self):
        from .models import TermPublication,VocabularyEdition
        url=self.save_draft([[self.step("parent")]],label="My parents")
        self.approve(self.submit(url))
        first=TermPublication.objects.get(status="approved")
        old=VocabularyEdition.objects.get()
        focus=self.people["tariro"].pk
        def read(path,edition):
            r=self.relative.get(self.base+path,{"focus":focus,"edition":edition.pk})
            self.assertEqual(r.status_code,200)
            return r
        tree=read("tree/",old)
        self.assertEqual({n["name"] for n in tree.context["graph"]["nodes"] if n["term_labels"]},{"Rudo","Farai"})
        directory=read("directory/",old)
        self.assertEqual({n["name"] for n in directory.context["records"] if n["term_labels"]},{"Rudo","Farai"})
        profile=read(f'people/{self.people["rudo"].pk}/',old)
        self.assertEqual(profile.context["term_labels"][0]["label"],"My parents")
        self.assertEqual(profile.context["term_labels"][0]["version"],1)
        # Revert is a new reviewed version after the changed version, not a mutation of history.
        self.relative.post(url,self.payload([[self.step("child")]],action="save",version=1,label="My children"))
        self.approve(self.submit(url,version=2))
        latest=VocabularyEdition.objects.order_by("-number").first()
        self.assertFalse(read(f'people/{self.people["rudo"].pk}/',latest).context["term_labels"])
        self.assertTrue(read(f'people/{self.people["rudo"].pk}/',old).context["term_labels"])
        r=self.relative.post(self.base+f"terms/published/{first.pk}/revise/")
        self.assertEqual(r.status_code,302)
        self.approve(self.submit(r.url))
        new=VocabularyEdition.objects.order_by("-number").first()
        self.assertEqual(new.number,3)
        self.assertEqual(read(f'people/{self.people["rudo"].pk}/',new).context["term_labels"][0]["version"],3)
    def test_scoped_exception_explicitly_shared_then_not_carried_to_revert(self):
        from .models import TermException,TermPublication
        routes=[[self.step("parent")]]
        url=self.save_draft(routes)
        requested=self.relative.post(url+"exceptions/new/",{"version":1,"focus":self.people["tariro"].pk,"target":self.people["joe"].pk,
            "effect":"include","source":"Private fictional exception source","reason":"Fictional family decision"})
        self.assertEqual(requested.status_code,302)
        self.assertEqual(self.client.post(requested.url,{"action":"approve"}).status_code,302)
        e=TermException.objects.get()
        published=self.approve(self.submit(url,exceptions=[e.pk]))
        r=self.relative.get(published)
        self.assertEqual({m["person"]["name"] for m in r.context["result"]["matches"]},{"Farai","Rudo","Joe"})
        self.assertNotContains(r,"Private fictional exception source")
        r=self.client.get(published)
        self.assertNotContains(r,"Private fictional exception source")
        first=TermPublication.objects.get(status="approved")
        draft=self.relative.post(published+"revise/")
        self.assertEqual(draft.status_code,302)
        later=self.approve(self.submit(draft.url))
        self.assertNotContains(self.relative.get(later),"Reviewed direct inclusion")
        self.assertEqual(first.exceptions.count(),1)
    def test_visible_evidence_change_blocks_approval(self):
        from .models import Relationship,TermPublication
        url=self.submit(self.save_draft([[self.step("parent")]]))
        review=self.client.get(url)
        Relationship.objects.filter(from_person=self.people["farai"],to_person=self.people["tariro"]).update(shared=False)
        res=self.client.post(url,{"action":"approve","review_digest":review.context["review_digest"]})
        self.assertEqual(res.status_code,409)
        self.assertContains(res,"shared preview changed",status_code=409)
        self.assertEqual(TermPublication.objects.get().status,"pending")
        self.approve(url)
