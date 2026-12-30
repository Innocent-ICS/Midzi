"""R4 portable archive: exact approved vocabulary records, not draft/access grants."""
import copy,hashlib,json,uuid
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client,TestCase
from . import test_r4_publication as pub, test_r4_reusable as reusable
from .models import (Workspace,Membership,Person,TermDraft,TermException,TermPublication,VocabularyEdition,
    RecognitionRevision,PersonDescriptorRevision)

class R4RecoveryTests(TestCase):
    setUp=reusable.ReusableRuleTests.setUp
    step=reusable.ReusableRuleTests.step
    payload=reusable.ReusableRuleTests.payload
    recognize=reusable.ReusableRuleTests.recognize
    save_draft=pub.PublicationTests.save_draft
    submit=pub.PublicationTests.submit
    approve=pub.PublicationTests.approve
    def seed(self):
        recog=self.recognize()
        # A typed recognition, a rule with multiple proofs and an explicitly approved exception.
        routes=[[self.step("parent"),self.step("parent",sex="male")],
                [self.step("parent"),self.step("parent",sex="male"),self.step("recognized",recognition=recog)]]
        draft=self.save_draft(routes,meaning="Fictional first sense")
        e=self.relative.post(draft+"exceptions/new/",{"version":1,"focus":self.people["tariro"].pk,"target":self.people["kuda"].pk,
            "effect":"include","source":"Private fictional exception source","reason":"Fictional reviewed inclusion"})
        self.assertEqual(e.status_code,302);self.assertEqual(self.client.post(e.url,{"action":"approve"}).status_code,302)
        selected=TermException.objects.get()
        first=self.approve(self.submit(draft,exceptions=[selected.pk]))
        self.relative.post(draft,self.payload([[self.step("parent")]],version=1,action="save",meaning="Fictional revision"))
        self.approve(self.submit(draft,version=2))
        edition=VocabularyEdition.objects.order_by("number").first()
        self.assertEqual(edition.number,1)
        # Independent vocabulary and accepted private exception which wasn't published.
        other=self.save_draft([[self.step("child")]],vocabulary="Fictional other vocabulary")
        e=self.relative.post(other+"exceptions/new/",{"version":1,"focus":self.people["rudo"].pk,"target":self.people["joe"].pk,
            "effect":"exclude","source":"Private unused exception","reason":"Fictional review"})
        self.assertEqual(self.client.post(e.url,{"action":"approve"}).status_code,302)
        self.approve(self.submit(other))
        pending=self.save_draft([[self.step("parent")]],label="Unpublished private test marker")
        self.submit(pending)
        self.recognize(shared=False)
        p=self.people["tendai"]
        r=self.client.post(p.get_absolute_url()+"descriptor/",{"value":"male","source":"Private fictional descriptor withdrawal"})
        self.assertEqual(self.client.post(r.url,{"action":"confirm"}).status_code,302)
        return first,edition
    def download(self,workspace=None,client=None):
        r=(client or self.client).post((workspace or self.w).get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(r.status_code,200,r.context.get("error") if r.context else r.content[:400])
        return r.json()
    def restore(self,doc,operation=None):
        doc=copy.deepcopy(doc)
        from .archives import canonical
        doc["sha256"]=hashlib.sha256(canonical(doc["payload"])).hexdigest()
        return self.relative.post("/restore/",{"operation":operation or uuid.uuid4(),"acknowledge":"on",
            "file":SimpleUploadedFile("fictional.json",canonical(doc),content_type="application/json")})
    def test_v4_roundtrip_with_permissions_and_history(self):
        first,edition=self.seed()
        doc=self.download();self.assertEqual(doc["version"],4)
        self.assertNotIn("Unpublished private test marker",json.dumps(doc));self.assertIn("Private unused exception",json.dumps(doc))
        op=uuid.uuid4()
        r=self.restore(doc,op);self.assertEqual(r.status_code,302,r.content[:250])
        w=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(Membership.objects.filter(workspace=w).count(),1)
        self.assertEqual(Membership.objects.get(workspace=w).account,self.reader)
        self.assertEqual(TermDraft.objects.filter(workspace=w).count(),0)
        self.assertEqual(TermPublication.objects.filter(workspace=w).count(),3)
        self.assertEqual(TermException.objects.filter(workspace=w).count(),2)
        self.assertEqual(self.restore(doc,op).status_code,302)
        re=self.download(w,self.relative)
        for key in ("people","relationships","proposals","changes","r3","r4"):self.assertEqual(doc["payload"][key],re["payload"][key],key)
        old=TermPublication.objects.get(workspace=self.w,pk=edition.versions.get().pk)
        restored=TermPublication.objects.get(workspace=w,logical_id=old.logical_id)
        new_focus=Person.objects.get(workspace=w,logical_id=self.people["tariro"].logical_id)
        r=self.relative.get(w.get_absolute_url()+f"terms/published/{restored.pk}/",{"focus":new_focus.pk})
        self.assertEqual({m["person"]["name"] for m in r.context["result"]["matches"]},{"Joram","Kuda"})
        self.assertNotContains(r,"Private fictional exception source")
        rev=self.relative.post(w.get_absolute_url()+f"terms/published/{restored.pk}/revise/")
        self.assertEqual(rev.status_code,302)
        submitted=self.submit(rev.url)
        review=self.relative.get(submitted)
        self.assertEqual(self.relative.post(submitted,{"action":"approve","review_digest":review.context["review_digest"]}).status_code,302)
        self.assertEqual(TermPublication.objects.filter(workspace=w,category=restored.category).count(),3)
        self.assertEqual(self.download(w,self.relative)["version"],4)
    def test_invalid_v4_records_and_atomic_restore(self):
        self.seed();original=self.download()
        for edit in ("missing_descriptor","missing_type","bad_rule","bad_version","exception_scope","edition_mixed","edition_missing","publication_base","private_status","wrong_version"):
            doc=copy.deepcopy(original);x=doc["payload"]["r4"]
            if edit=="missing_descriptor":
                x["descriptors"]=[r for r in x["descriptors"] if not (r["person"]==str(self.people["tendai"].logical_id) and r["version"]==1)]
            elif edit=="missing_type":x["recognition_types"].clear()
            elif edit=="bad_rule":x["publications"][0]["rule"]["label"]="Changed snapshot"
            elif edit=="bad_version":x["publications"][0]["number"]=99
            elif edit=="exception_scope":next(e for e in x["exceptions"] if any(e["id"] in p["exceptions"] for p in x["publications"]))["draft_ref"]=str(uuid.uuid4())
            elif edit=="edition_mixed":x["editions"][0]["versions"].append(next(p["id"] for p in x["publications"] if p["category"]!=next(q["category"] for q in x["publications"] if q["id"]==x["editions"][0]["changed"])))
            elif edit=="edition_missing":x["editions"].pop()
            elif edit=="publication_base":
                next(p for p in x["publications"] if p["number"]==2)["base"]=None
            elif edit=="private_status":x["publications"][0]["status"]="pending"
            else:doc["version"]=3
            self.assertEqual(self.restore(doc).status_code,400,edit)
            self.assertEqual(Workspace.objects.count(),1)
        with patch("families.archive_r4.restore",side_effect=IntegrityError("Fictional late failure")):
            self.assertEqual(self.restore(original).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(Membership.objects.count(),2)
        self.assertEqual(self.restore(original).status_code,302)
    def test_multi_sense_editions_preserve_other_categories(self):
        first=self.save_draft([[self.step("parent")]],meaning="First meaning")
        self.approve(self.submit(first))
        second=self.save_draft([[self.step("parent"),self.step("parent")]],meaning="Second meaning")
        self.approve(self.submit(second))
        self.relative.post(first,self.payload([[self.step("child")]],action="save",version=1,meaning="Updated first meaning"))
        self.approve(self.submit(first,version=2))
        doc=self.download()
        editions=sorted(doc["payload"]["r4"]["editions"],key=lambda e:e["number"])
        self.assertEqual([len(e["versions"]) for e in editions],[1,2,2])
        self.assertEqual(len(set(editions[1]["versions"])&set(editions[2]["versions"])),1)
        restored=self.restore(doc);self.assertEqual(restored.status_code,302)
        w=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(self.download(w,self.relative)["payload"]["r4"],doc["payload"]["r4"])
