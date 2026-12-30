"""R3 portable recovery: synthetic accepted links, metadata and designation history."""
import copy,json,uuid,hashlib
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase,Client
from .models import Membership,Workspace,Person,ProfileRevision,Relationship,HeadDesignation,RelationshipContextRevision

class R3RecoveryTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("r3-archive-owner@example.test")
        self.restorer=get_user_model().objects.create_user("r3-archive-restorer@example.test")
        self.w=Workspace.objects.create(name="Fictional R3 archive")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.restorer,role="relative")
        self.client.force_login(self.owner);self.other=Client();self.other.force_login(self.restorer)
        self.people=[]
        for name in ("Rudo","Tariro","Farai","Simba","Chipo"):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name,status="deceased")
            self.people.append(p)
        self.base=self.w.get_absolute_url()
        self.seed()
    def confirm(self,r):
        self.assertEqual(r.status_code,302,r.content[:250])
        r=self.client.post(r.url,{"action":"confirm"})
        self.assertEqual(r.status_code,302,r.content[:250]);return r
    def seed(self):
        a,b,c,d,e=self.people
        from .test_portraits import still
        from .models import FamilyStory
        story=self.client.post(self.base+"stories/new/",{"operation":uuid.uuid4(),"participants":[str(a.pk),str(b.pk)],"title":"Fictional story",
            "narrative":"Private fictional narrative","source":"Fictional source","wording":"1970","precision":"year","start_year":1970})
        self.assertEqual(story.status_code,302)
        self.assertEqual(self.client.post(story.url+"review/",{"action":"approve","version":1,"title":"Shared fictional story","excerpt":"Fictional excerpt","reason":"Review"}).status_code,302)
        portrait=self.client.post(a.get_absolute_url()+"portraits/new/",{"image":still(),"source":"Fictional portrait","operation":uuid.uuid4()})
        self.assertEqual(portrait.status_code,302)
        self.assertEqual(self.client.post(portrait.url+"review/",{"action":"approve","reason":"Review"}).status_code,302)
        erased=self.client.post(self.base+"stories/new/",{"operation":uuid.uuid4(),"participants":[str(a.pk)],"title":"Fictional erased story",
            "narrative":"Content to erase","source":"Fictional source","wording":"1971","precision":"year","start_year":1971})
        self.assertEqual(erased.status_code,302)
        self.assertEqual(self.client.post(erased.url+"review/",{"action":"approve","version":1,"title":"Fictional erased story","excerpt":"Erase me","reason":"Review"}).status_code,302)
        erased_story=FamilyStory.objects.get(workspace=self.w,revisions__title="Fictional erased story")
        path=self.base+f"erase/story/{erased_story.pk}/"
        token=self.client.get(path).context["operation"]
        self.assertEqual(self.client.post(path,{"operation":token,"acknowledge":"ERASE"}).status_code,302)
        self.confirm(self.client.post(a.get_absolute_url()+"life/",{"kind":"birth","precision":"year","start_year":1940,"wording":"1940","source":"Fictional register","reason":"Review","share":"on"}))
        r=self.client.post(self.base+"proposals/new/",{"operation":uuid.uuid4(),"kind":"linked_existing","anchor":b.pk,"existing":c.pk,"direction":"parent","basis":"adoptive","parent_role":"father","source":"Original fictional adoption"})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":1,"share_link":"on"}).status_code,302)
        adoption=Relationship.objects.get()
        self.confirm(self.client.post(self.base+f"connections/{adoption.pk}/context/",{"adoption_origin":"outside","source":"Additional evidence","basis_shared":"on","private_context":"Private adoption context"}))
        self.confirm(self.client.post(self.base+f"lines/{adoption.pk}/disclosure/",{"role_shared":"on","basis_shared":"on","source":"Visibility evidence"}))
        r=self.client.post(self.base+"proposals/new/",{"operation":uuid.uuid4(),"kind":"linked_existing","anchor":a.pk,"existing":d.pk,"direction":"partner","union_kind":"partnership","source":"Original fictional partnership"})
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":1,"share_link":"on"}).status_code,302)
        old=Relationship.objects.get(kind="partnership")
        self.confirm(self.client.post(self.base+f"connections/{old.pk}/context/",{"union_kind":"marriage","start_year":1970,"end_year":1980,"end_state":"ended","period_shared":"on","source":"Corrected union evidence"}))
        def direct(first,second,kind,**kw):
            return self.confirm(self.client.post(self.base+"connections/new/",{"anchor":first.pk,"other":second.pk,"kind":kind,"direction":"out","source":"Direct fictional evidence","shared":"on",**kw}))
        direct(a,d,"union",union_kind="marriage",start_year=1985,end_state="ongoing",period_shared="on")
        direct(a,b,"care",care_kind="informal",private_context="Private care context")
        direct(d,e,"recognized",recognized_label="Fictional term",recognition_scope="Fictional scope",public_context="Shared recognition")
        care=Relationship.objects.get(kind="care")
        self.confirm(self.client.post(self.base+f"manage/unlink/{care.pk}/",{"reason":"Fictional unlink"}))
        self.confirm(self.client.post(self.base+"heads/new/",{"person":a.pk,"source":"Fictional head source","start_year":1970,"end_year":1980,"shared":"on"}))
        head=HeadDesignation.objects.get()
        self.confirm(self.client.post(self.base+f"heads/{head.pk}/archive/",{"source":"Fictional designation correction"}))
        self.confirm(self.client.post(self.base+"heads/new/",{"person":c.pk,"source":"Current designation","start_year":1985,"shared":"on"}))
    def download(self,workspace=None,client=None):
        r=(client or self.client).post((workspace or self.w).get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(r.status_code,200,r.content[:300]);return json.loads(r.content)
    def restore(self,doc,operation=None):
        doc=copy.deepcopy(doc)
        doc["sha256"]=hashlib.sha256(json.dumps(doc["payload"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        return self.other.post("/restore/",{"operation":operation or uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",json.dumps(doc).encode(),content_type="application/json")})
    def test_full_v3_round_trip_different_account_and_replay(self):
        doc=self.download();self.assertEqual(doc["version"],3)
        self.assertIn("r2",doc["payload"]);self.assertIn("r3",doc["payload"])
        op=uuid.uuid4();res=self.restore(doc,op);self.assertEqual(res.status_code,302,res.content[:300])
        w=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(Membership.objects.filter(workspace=w).count(),1)
        self.assertEqual(Membership.objects.get(workspace=w).account,self.restorer)
        self.assertEqual(Relationship.objects.filter(workspace=w).count(),5)
        self.assertEqual(RelationshipContextRevision.objects.filter(relationship__workspace=w).count(),3)
        self.assertEqual(HeadDesignation.objects.filter(workspace=w).count(),2)
        self.assertEqual(HeadDesignation.objects.filter(workspace=w,archived_at__isnull=False).count(),1)
        self.assertEqual(self.restore(doc,op).status_code,302)
        self.assertEqual(Workspace.objects.count(),2)
        re=self.download(w,self.other)
        for key in ("people","relationships","proposals","changes","r2","r3"):
            self.assertEqual(doc["payload"][key],re["payload"][key],key)
    def test_invalid_v3_records_refused_before_creation(self):
        original=self.download()
        for edit in ("missing","missing_legacy","history","role","head","overlap","version","duplicate_head","bad_context_version"):
            doc=copy.deepcopy(original);p=doc["payload"];ext=p["r3"]
            if edit=="missing":ext["relationships"].pop()
            elif edit=="missing_legacy":
                lid=next(x["id"] for x in p["relationships"] if x["proposal"] and x["extended"])
                ext["relationships"]=[x for x in ext["relationships"] if x["id"]!=lid]
            elif edit=="duplicate_head":
                head=copy.deepcopy(next(x for x in ext["heads"] if x["archived_at"] is None));head["id"]=str(uuid.uuid4());ext["heads"].append(head)
            elif edit=="bad_context_version":
                row=next(x for x in ext["relationships"] if len(x["context_history"])>1);row["context_history"][0]["version"]=3
            elif edit=="history":
                next(x for x in ext["relationships"] if x["context_history"])["context_history"][-1]["after"]["basis_shared"]=False
            elif edit=="role":
                r=next(x for x in p["relationships"] if x["kind"]=="care")
                next(x for x in ext["relationships"] if x["id"]==r["id"])["role_shared"]=True
            elif edit=="head":ext["heads"][0]["person"]=str(uuid.uuid4())
            elif edit=="overlap":
                r=next(x for x in ext["relationships"] if x["start_year"]==1985)
                r["start_year"]=1975;r["period_key"]="union:1975:?:ongoing"
            else:doc["version"]=2
            self.assertEqual(self.restore(doc).status_code,400,edit)
            self.assertEqual(Workspace.objects.count(),1)
    def test_failed_restore_is_atomic_and_no_access_grants_travel(self):
        from unittest.mock import patch
        from django.db import IntegrityError
        doc=self.download()
        self.assertEqual(set(doc["payload"]),{"workspace","exported_at","people","relationships","proposals","changes","r2","r3"})
        self.assertNotIn("Content to erase",json.dumps(doc))
        with patch("families.archive_r3.restore",side_effect=IntegrityError("Fictional late restore failure")):
            self.assertEqual(self.restore(doc).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(Relationship.objects.count(),5)
        self.assertEqual(Membership.objects.count(),2)
        self.assertEqual(self.restore(doc).status_code,302)
        self.assertEqual(Workspace.objects.count(),2)
        self.assertEqual(Membership.objects.count(),3)
