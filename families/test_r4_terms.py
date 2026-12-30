"""AC-401/402/408: typed private term drafts over synthetic permitted graph."""
import json,uuid
from pathlib import Path
from django.contrib.auth import get_user_model
from django.test import TestCase,Client
from .models import Membership,Workspace,Person,ProfileRevision,Relationship

class VocabularyDraftTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("vocab-owner@example.test")
        self.reader=get_user_model().objects.create_user("vocab-relative@example.test")
        self.w=Workspace.objects.create(name="Fictional vocabulary")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.reader,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.base=self.w.get_absolute_url()
        fixture=json.loads((Path(__file__).resolve().parent.parent/"specs/examples/family.json").read_text())
        self.people={}
        for key,profile in fixture["people"].items():
            person=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=person,number=1,author=self.owner,name=profile["name"])
            self.people[key]=person
            if profile.get("sex"):
                r=self.client.post(person.get_absolute_url()+"descriptor/",{"value":profile["sex"],"source":"Fictional reported descriptor","shared":"on"})
                self.assertEqual(r.status_code,302)
                self.assertEqual(self.client.post(r.url,{"action":"confirm"}).status_code,302)
        for p in fixture["parents"]:
            Relationship.objects.create(workspace=self.w,from_person=self.people[p["parent"]],to_person=self.people[p["child"]],kind="parentage",
                basis=p["basis"],parent_role=p.get("role","unspecified"),basis_shared=True,role_shared=True,shared=True,extended=True,recorded_by=self.owner,
                source="Private fictional relationship")
        for p in fixture["recognized"]:
            Relationship.objects.create(workspace=self.w,from_person=self.people[p["a"]],to_person=self.people[p["b"]],kind="recognized",
                shared=True,extended=True,recorded_by=self.owner,recognized_label="extended sibling",recognition_scope="Fictional scope",source="Private recognition source")
    def step(self,go,**kw):return {"go":go,**kw}
    def payload(self,branches,bases=("birth",),**kw):
        return {"vocabulary":"Fictional family terms","language":"Fictional variant","label":"Sekuru","meaning":"Fictional authored meaning",
            "focus":self.people["tariro"].pk,"bases":list(bases),"branches":json.dumps(branches),"action":"preview",**kw}
    def preview(self,branches,bases=("birth",),**kw):
        r=self.relative.post(self.base+"terms/new/",self.payload(branches,bases,**kw))
        self.assertEqual(r.status_code,200,r.content[:350])
        return r.context["result"],r
    def names(self,result):return {m["person"]["name"] for m in result["matches"]}
    def test_ac401_six_ordered_routes_and_evidence(self):
        s=self.step;grand=[s("parent"),s("parent",sex="male")]
        a,r=self.preview([grand,grand+[s("sibling",sex="male",shared_parents=1)],grand+[s("parent"),s("parent"),s("child"),s("child",sex="male")],grand+[s("recognized",sex="male")]])
        self.assertEqual(self.names(a),{"Tendai","Joram","Musa","Ben","Joe"})
        self.assertNotContains(r,"Private fictional relationship")
        self.assertNotContains(r,"Private recognition source")
        second=[s("parent",role="mother"),s("sibling",sex="male",shared_parents=1)]
        b,_=self.preview([second,second+[s("child",sex="male")]])
        self.assertEqual(self.names(b),{"Simba","Tino"})
        simba=next(m for m in b["matches"] if m["person"]["name"]=="Simba")
        self.assertEqual(len(simba["proofs"]),2)
        for proof in simba["proofs"]:self.assertEqual(len(proof["steps"]),3)
    def test_ac402_policy_and_ac408_explicit_father(self):
        s=self.step;mother=[s("parent",role="mother"),s("sibling",sex="male",shared_parents=2)]
        b,_=self.preview([mother,mother+[s("child",sex="male")]],bases=("birth","adoptive"))
        self.assertEqual(self.names(b),{"Simba","Tino","Ari"})
        father=[s("parent",role="father"),s("sibling",sex="male",shared_parents=1)]
        a,_=self.preview([father],label="Other term")
        self.assertEqual(self.names(a),{"Kuda"})
        edge=Relationship.objects.get(from_person=self.people["farai"],to_person=self.people["tariro"])
        edge.role_shared=False;edge.save(update_fields=["role_shared"])
        self.assertEqual(self.names(self.preview([father])[0]),set())
        edge=Relationship.objects.get(from_person=self.people["lindi"],to_person=self.people["simba"])
        edge.basis_shared=False;edge.save(update_fields=["basis_shared"])
        self.assertEqual(self.names(self.preview([mother])[0]),set())
    def test_descriptor_withdrawal_and_private_draft(self):
        s=self.step;father=[s("parent",role="father"),s("sibling",sex="male",shared_parents=1)]
        kuda=self.people["kuda"]
        r=self.client.post(kuda.get_absolute_url()+"descriptor/",{"value":"male","source":"Fictional revised privacy"})
        self.assertEqual(self.client.post(r.url,{"action":"confirm"}).status_code,302)
        self.assertEqual(self.names(self.preview([father])[0]),set())
        self.assertEqual(self.relative.get(kuda.get_absolute_url()+"descriptor/").status_code,404)
        r=self.relative.post(self.base+"terms/new/",self.payload([father],action="save"))
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.relative.get(r.url).status_code,200)
        self.assertEqual(self.client.get(r.url).status_code,404)
        archive=self.client.post(self.base+"backup/",{"action":"download"})
        self.assertEqual(archive.status_code,200)
        data=archive.json();self.assertEqual(data["version"],4)
        desc=[d for d in data["payload"]["r4"]["descriptors"] if d["person"]==str(kuda.logical_id)]
        self.assertEqual(sorted((d["version"],d["shared"]) for d in desc),[(1,True),(2,False)])
        self.assertEqual(data["payload"]["r4"]["publications"],[])
    def test_invalid_steps_and_limits(self):
        bad=self.relative.post(self.base+"terms/new/",self.payload([[{"use":"self"}]]))
        self.assertEqual(bad.status_code,400)
        self.assertIsNone(bad.context["result"])
        bad=self.relative.post(self.base+"terms/new/",self.payload([[self.step("sibling",shared_parents=1)]*5]))
        self.assertEqual(bad.status_code,400)
        from unittest.mock import patch
        with patch("families.term_engine.MAX_STATES",1):
            result,_=self.preview([[self.step("parent"),self.step("parent")]])
            self.assertTrue(result["limited"])
    def test_descriptor_stale_and_draft_version_guards(self):
        from .models import PersonDescriptorRevision,TermDraft
        p=self.people["kuda"];initial=PersonDescriptorRevision.objects.filter(person=p).count()
        prepare=self.client.post(p.get_absolute_url()+"descriptor/",{"value":"other","source":"Fictional review","shared":"on"})
        ProfileRevision.objects.create(person=p,number=2,author=self.owner,name="Kuda revised")
        self.assertEqual(self.client.post(prepare.url,{"action":"confirm"}).status_code,409)
        self.assertEqual(PersonDescriptorRevision.objects.filter(person=p).count(),initial)
        op=uuid.uuid4();payload=self.payload([[self.step("parent")]],action="save",operation=op)
        saved=self.relative.post(self.base+"terms/new/",payload)
        self.assertEqual(self.relative.post(self.base+"terms/new/",payload).url,saved.url)
        self.assertEqual(TermDraft.objects.count(),1)
        change={**payload,"version":1,"label":"Changed sense"}
        self.assertEqual(self.relative.post(saved.url,change).status_code,302)
        self.assertEqual(self.relative.post(saved.url,change).status_code,409)
        self.assertEqual(TermDraft.objects.get().version,2)
