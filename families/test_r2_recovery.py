"""AC-205: synthetic accepted evidence, media and reviewed erasure."""
import hashlib
import json
import uuid
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase,Client
from .models import Membership,Workspace,Person,ProfileRevision
from .test_portraits import still

class R2RecoveryTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("r2-steward@example.test")
        self.writer=get_user_model().objects.create_user("r2-relative@example.test")
        self.w=Workspace.objects.create(name="Fictional R2 recovery")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.writer,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.writer)
        self.people=[]
        for name in ("Fictional Rudo","Fictional Simba"):
            person=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=person,number=1,author=self.owner,name=name,status="deceased")
            self.people.append(person)
        self.base=self.w.get_absolute_url()
        self.p=self.people[0]
        self.seed()

    def seed(self):
        from .models import LifeEvent,FamilyStory,PortraitAsset
        life=self.p.get_absolute_url()+"life/"
        response=self.client.post(life,{"kind":"birth","precision":"year","start_year":1942,"wording":"1942",
            "source":"Fictional register source","reason":"First preference","share":"on"})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.post(response.url,{"action":"confirm"}).status_code,302)
        self.event=LifeEvent.objects.get()
        response=self.client.post(life,{"event":self.event.pk,"kind":"birth","precision":"approximate","start_year":1944,
            "wording":"around 1944","source":"Fictional oral source","reason":"Alternate preference","share":"on"})
        self.assertEqual(self.client.post(response.url,{"action":"confirm"}).status_code,302)
        data={"operation":uuid.uuid4(),"participants":[str(p.pk) for p in self.people],"title":"Private fictional story",
            "narrative":"First fictional narrative","source":"Private fictional story citation","wording":"in 1970","precision":"year",
            "start_year":1970,"recorded_year":2024,"places":"Private fictional source place"}
        response=self.relative.post(self.base+"stories/new/",data)
        self.assertEqual(response.status_code,302)
        self.story_url=response.url
        self.assertEqual(self.client.post(self.story_url+"review/",{"action":"return","version":1,"reason":"Clarify account"}).status_code,302)
        self.assertEqual(self.relative.post(self.story_url+"revise/",{**data,"operation":uuid.uuid4(),"narrative":"Second fictional narrative","version":2}).status_code,302)
        self.assertEqual(self.client.post(self.story_url+"review/",{"action":"approve","version":3,"title":"Fictional shared move",
            "excerpt":"Shared fictional excerpt","attribution":"Family oral history","places":"Zimbabwe","reason":"Approved"}).status_code,302)
        self.story=FamilyStory.objects.get()
        response=self.relative.post(self.p.get_absolute_url()+"portraits/new/",{"image":still(),"source":"Fictional portrait source","operation":uuid.uuid4()})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.post(response.url+"review/",{"action":"approve","reason":"Approved portrait"}).status_code,302)
        self.asset=PortraitAsset.objects.get()

    def download(self,workspace=None):
        response=self.client.post((workspace or self.w).get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(response.status_code,200,response.content[:400])
        return response.content

    def restore(self,raw,operation=None):
        return self.client.post("/restore/",{"operation":operation or uuid.uuid4(),"acknowledge":"on",
            "file":SimpleUploadedFile("fictional-r2.json",raw,content_type="application/json")})

    def test_round_trip_all_accepted_sources_and_media(self):
        from .models import LifeEvent,FamilyStory,PortraitAsset,PortraitDecision
        original=self.download()
        doc=json.loads(original)
        self.assertEqual(doc["version"],2)
        self.assertIn("First fictional narrative",original.decode())
        operation=uuid.uuid4()
        result=self.restore(original,operation)
        self.assertEqual(result.status_code,302,result.content[:400])
        copy=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(Membership.objects.filter(workspace=copy).count(),1)
        self.assertEqual(LifeEvent.objects.get(person__workspace=copy).logical_id,self.event.logical_id)
        self.assertEqual(FamilyStory.objects.get(workspace=copy).logical_id,self.story.logical_id)
        restored=PortraitAsset.objects.get(person__workspace=copy)
        self.assertEqual(bytes(restored.image),bytes(self.asset.image))
        self.assertEqual(restored.source,self.asset.source)
        self.assertEqual(PortraitDecision.objects.filter(person__workspace=copy).count(),1)
        self.assertEqual(self.restore(original,operation).status_code,302)
        self.assertEqual(Workspace.objects.count(),2)
        reexport=json.loads(self.download(copy))
        self.assertEqual(doc["payload"]["r2"],reexport["payload"]["r2"])

    def test_recomputed_checksum_cannot_restore_invalid_media(self):
        doc=json.loads(self.download())
        doc["payload"]["r2"]["portraits"][0]["assets"][0]["image"]="bm90IGEgcG9ydHJhaXQ="
        canonical=json.dumps(doc["payload"],sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
        doc["sha256"]=hashlib.sha256(canonical).hexdigest()
        self.assertEqual(self.restore(json.dumps(doc).encode()).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)

    def test_erasure_removes_story_not_people(self):
        from .models import FamilyStory,StoryRevision,ErasureReceipt
        path=self.base+f"erase/story/{self.story.pk}/"
        preview=self.client.get(path)
        self.assertContains(preview,"First fictional narrative",count=0)
        self.assertContains(preview,"previous backups")
        self.assertEqual(self.relative.get(path).status_code,404)
        token=preview.context["operation"]
        response=self.client.post(path,{"operation":token,"acknowledge":"ERASE"})
        self.assertEqual(response.status_code,302)
        self.assertEqual(FamilyStory.objects.count(),0)
        self.assertEqual(StoryRevision.objects.count(),0)
        self.assertEqual(Person.objects.filter(workspace=self.w).count(),2)
        self.assertEqual(ErasureReceipt.objects.count(),1)
        raw=self.download()
        self.assertNotIn(b"First fictional narrative",raw)
        self.assertNotIn(b"Private fictional story citation",raw)
        self.assertIn(b"Fictional portrait source",raw)

    def test_portrait_erasure_invalidates_pending_and_preserves_versions(self):
        from .models import PortraitAsset,PortraitDecision,ErasureReceipt
        response=self.relative.post(self.p.get_absolute_url()+"portraits/new/",{"image":still("blue"),"source":"Pending fictional portrait","operation":uuid.uuid4()})
        pending=response.url
        path=self.base+f"erase/portrait/{self.asset.pk}/"
        token=self.client.get(path).context["operation"]
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"NO"}).status_code,400)
        self.assertTrue(PortraitAsset.objects.filter(pk=self.asset.pk).exists())
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,302)
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,302)
        self.assertEqual(ErasureReceipt.objects.count(),1)
        self.assertFalse(PortraitAsset.objects.filter(pk=self.asset.pk).exists())
        self.assertEqual(list(PortraitDecision.objects.filter(person=self.p).order_by("version").values_list("version","portrait_id")),[(1,None),(2,None)])
        self.assertEqual(self.client.post(pending+"review/",{"action":"approve","reason":"stale"}).status_code,409)
        raw=self.download()
        self.assertNotIn(b"Fictional portrait source",raw)
        self.assertNotIn(b"Pending fictional portrait",raw)
        self.assertEqual(self.restore(raw).status_code,302)

    def test_life_erasure_stale_preview_and_atomic_failure(self):
        from unittest.mock import patch
        from django.db import IntegrityError
        from .models import LifeEvent,LifeClaim,ErasureReceipt
        path=self.base+f"erase/life/{self.event.pk}/"
        token=self.client.get(path).context["operation"]
        life=self.p.get_absolute_url()+"life/"
        res=self.client.post(life,{"event":self.event.pk,"kind":"birth","precision":"year","start_year":1943,
            "wording":"1943","source":"Third fictional source","reason":"New account","share":"on"})
        self.assertEqual(self.client.post(res.url,{"action":"confirm"}).status_code,302)
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,409)
        token=self.client.get(path).context["operation"]
        with patch("families.erasure.ErasureReceipt.objects.create",side_effect=IntegrityError("synthetic")):
            with self.assertRaises(IntegrityError):self.client.post(path,{"operation":token,"acknowledge":"ERASE"})
        self.assertTrue(LifeEvent.objects.filter(pk=self.event.pk).exists())
        self.assertEqual(LifeClaim.objects.filter(event=self.event).count(),3)
        self.assertEqual(ErasureReceipt.objects.count(),0)
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,302)
        self.assertEqual(LifeClaim.objects.filter(event_id=self.event.pk).count(),0)
        self.assertTrue(ProfileRevision.objects.filter(person=self.p).exists())
        self.assertNotIn(b"Third fictional source",self.download())

    def test_v2_version_mismatch_and_invalid_participant_are_rejected(self):
        def encoded(doc):
            canonical=json.dumps(doc["payload"],sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
            doc["sha256"]=hashlib.sha256(canonical).hexdigest()
            return json.dumps(doc).encode()
        doc=json.loads(self.download());doc["version"]=1
        self.assertEqual(self.restore(encoded(doc)).status_code,400)
        doc=json.loads(self.download())
        doc["payload"]["r2"]["stories"][0]["revisions"][0]["participants"][0]["person"]=str(uuid.uuid4())
        self.assertEqual(self.restore(encoded(doc)).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)

    def test_replaced_removed_portraits_round_trip_and_v1_restore(self):
        from .models import PortraitAsset,PortraitDecision
        captured=self.relative.post(self.p.get_absolute_url()+"portraits/new/",{"image":still("blue"),"source":"Second fictional portrait","operation":uuid.uuid4()})
        self.assertEqual(self.client.post(captured.url+"review/",{"action":"approve","reason":"Replace"}).status_code,302)
        self.assertEqual(self.client.post(self.p.get_absolute_url()+"portraits/remove/",{"version":2,"reason":"Remove"}).status_code,302)
        first=self.download()
        self.assertEqual(self.restore(first).status_code,302)
        copy=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(PortraitAsset.objects.filter(person__workspace=copy).count(),2)
        self.assertEqual(PortraitDecision.objects.filter(person__workspace=copy).count(),3)
        self.assertIsNone(PortraitDecision.objects.filter(person__workspace=copy).latest("version").portrait_id)
        self.assertEqual(json.loads(first)["payload"]["r2"],json.loads(self.download(copy))["payload"]["r2"])
        # A workspace without R2 content still emits a v1 archive, accepted by the new decoder.
        old=Workspace.objects.create(name="Fictional R1")
        Membership.objects.create(workspace=old,account=self.owner,role="steward")
        raw=self.download(old)
        self.assertEqual(json.loads(raw)["version"],1)
        self.assertEqual(self.restore(raw).status_code,302)

    def test_erased_submission_cannot_reappear_from_old_retry(self):
        from .models import FamilyStory,PortraitAsset,ErasureReceipt
        story_id=self.story.pk;asset_id=self.asset.pk
        path=self.base+f"erase/story/{story_id}/"
        token=self.client.get(path).context["operation"]
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,302)
        data={"operation":story_id,"participants":[str(p.pk) for p in self.people],"title":"Private fictional story",
            "narrative":"Erased story retry","wording":"1970","precision":"year","start_year":1970}
        self.assertEqual(self.relative.post(self.base+"stories/new/",data).status_code,409)
        path=self.base+f"erase/portrait/{asset_id}/"
        token=self.client.get(path).context["operation"]
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,302)
        self.assertEqual(self.relative.post(self.p.get_absolute_url()+"portraits/new/",{"image":still(),"source":"Erased portrait retry","operation":asset_id}).status_code,409)
        self.assertEqual(FamilyStory.objects.count(),0);self.assertEqual(PortraitAsset.objects.count(),0)
        self.assertEqual(ErasureReceipt.objects.count(),2)
        raw=self.download()
        self.assertNotIn(str(story_id).encode(),raw);self.assertNotIn(str(asset_id).encode(),raw)

    def test_restore_rolls_back_partial_r2_and_preserves_source(self):
        from unittest.mock import patch
        from django.db import IntegrityError
        from .models import FamilyStory,LifeEvent,PortraitAsset
        raw=self.download()
        with patch("families.archive_r2.PortraitAsset.objects.create",side_effect=IntegrityError("synthetic failure")):
            self.assertEqual(self.restore(raw).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(FamilyStory.objects.count(),1)
        self.assertEqual(LifeEvent.objects.count(),1)
        self.assertEqual(PortraitAsset.objects.count(),1)
        self.assertEqual(json.loads(raw)["payload"]["r2"],json.loads(self.download())["payload"]["r2"])
