"""AC-403/404: independently enabled reusable routes and reviewed scoped exceptions."""
import json,uuid
from pathlib import Path
from django.contrib.auth import get_user_model
from django.test import TestCase,Client
from .models import Membership,Workspace,Person,ProfileRevision,Relationship,PersonDescriptorRevision,TermDraft

class ReusableRuleTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("reusable-owner@example.test")
        self.reader=get_user_model().objects.create_user("reusable-relative@example.test")
        self.w=Workspace.objects.create(name="Fictional rules")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.reader,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.base=self.w.get_absolute_url()
        fixture=json.loads((Path(__file__).resolve().parent.parent/"specs/examples/family.json").read_text())
        self.people={}
        for key,profile in fixture["people"].items():
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4());self.people[key]=p
            ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=profile["name"])
            if profile.get("sex"):
                PersonDescriptorRevision.objects.create(person=p,version=1,value=profile["sex"],shared=True,source="Private fictional descriptor",actor=self.owner,operation=uuid.uuid4())
        for e in fixture["parents"]:
            Relationship.objects.create(workspace=self.w,from_person=self.people[e["parent"]],to_person=self.people[e["child"]],kind="parentage",
                basis=e["basis"],parent_role=e.get("role","unspecified"),basis_shared=True,role_shared=True,shared=True,extended=True,recorded_by=self.owner)
        a,b=sorted([self.people["tendai"],self.people["joe"]],key=lambda x:x.pk)
        self.rec=Relationship.objects.create(workspace=self.w,from_person=a,to_person=b,kind="recognized",shared=True,extended=True,
            recorded_by=self.owner,recognized_label="Private family term",recognition_scope="Private original scope")
    def step(self,go,**kw):return {"go":go,**kw}
    def payload(self,branches,definitions=(),disabled=(),**kw):
        return {"vocabulary":"Fictional terms","language":"Fictional language","label":"Sekuru","meaning":"Fictional sense",
            "focus":self.people["tariro"].pk,"bases":["birth"],"branches":json.dumps(branches),"definitions":json.dumps(list(definitions)),
            "disabled_branches":json.dumps(list(disabled)),"action":"preview",**kw}
    def request(self,branches,definitions=(),disabled=(),**kw):
        r=self.relative.post(self.base+"terms/new/",self.payload(branches,definitions,disabled,**kw))
        self.assertEqual(r.status_code,200,r.content[:250]);return r.context["result"],r
    def names(self,result):return {m["person"]["name"] for m in result["matches"]}
    def recognize(self,shared=True):
        r=self.client.post(self.base+f"relationships/{self.rec.pk}/recognition/",{"type_name":"Extended sibling","source":"Fictional type review","shared":"on" if shared else ""})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url,{"action":"confirm"}).status_code,302)
        from .models import RecognitionRevision
        return str(RecognitionRevision.objects.filter(relationship=self.rec).latest("version").recognition_type.logical_id)
    def test_ac403_reuse_and_independent_recognition_predicate(self):
        s=self.step;recognition=self.recognize();grand=str(uuid.uuid4());cousin=str(uuid.uuid4())
        defs=[{"id":grand,"name":"Male grandparent","branches":[[s("parent"),s("parent",sex="male")]]},
              {"id":cousin,"name":"Male cousin","branches":[[s("parent"),s("parent"),s("child"),s("child",sex="male")]]}]
        routes=[[s("use",ref=grand)],[s("use",ref=grand),s("use",ref=cousin)],[s("use",ref=grand),s("recognized",recognition=recognition,sex="male")]]
        self.assertEqual(self.names(self.request(routes,defs)[0]),{"Tendai","Joram","Ben","Joe"})
        self.assertEqual(self.names(self.request(routes,defs,[2])[0]),{"Tendai","Joram","Joe"})
        self.assertEqual(self.names(self.request(routes,defs,[3])[0]),{"Tendai","Joram","Ben"})
        self.recognize(shared=False)
        result,r=self.request(routes,defs)
        self.assertEqual(self.names(result),{"Tendai","Joram","Ben"})
        self.assertNotContains(r,"Private original scope")
        self.assertNotContains(r,"Private family term")
        from .models import RecognitionType
        other=Workspace.objects.create(name="Other fictional scope")
        foreign=RecognitionType.objects.create(workspace=other,name="Extended sibling",normalized_name="extended sibling")
        self.assertEqual(self.names(self.request([[s("use",ref=grand),s("recognized",recognition=str(foreign.logical_id))]],defs)[0]),set())
    def test_recursion_and_expansion_refused(self):
        a,b=str(uuid.uuid4()),str(uuid.uuid4())
        defs=[{"id":a,"name":"A","branches":[[self.step("use",ref=b)]]},{"id":b,"name":"B","branches":[[self.step("use",ref=a)]]}]
        r=self.relative.post(self.base+"terms/new/",self.payload([[self.step("use",ref=a)]],defs))
        self.assertEqual(r.status_code,400);self.assertContains(r,"Recursive",status_code=400)
        defs=[{"id":a,"name":"A","branches":[[self.step("sibling")]*4]}]
        r=self.relative.post(self.base+"terms/new/",self.payload([[self.step("use",ref=a),self.step("parent")]],defs))
        self.assertEqual(r.status_code,400)
    def test_ac404_reviewed_exceptions_scope_version_and_precedence(self):
        branches=[[self.step("parent")]]
        payload=self.payload(branches,action="save",operation=uuid.uuid4())
        r=self.relative.post(self.base+"terms/new/",payload);self.assertEqual(r.status_code,302)
        draft=TermDraft.objects.get()
        def submit(target,effect):
            res=self.relative.post(r.url+"exceptions/new/",{"focus":self.people["tariro"].pk,"target":self.people[target].pk,
                "effect":effect,"version":1,"source":"Private fictional exception source","reason":"Family-specific meaning","operation":uuid.uuid4()})
            self.assertEqual(res.status_code,302)
            self.assertEqual(self.client.post(res.url,{"action":"approve"}).status_code,302)
            return res.url
        include=submit("joe","include");exclude=submit("rudo","exclude")
        result=self.relative.post(r.url,{**self.payload(branches),"version":1})
        self.assertEqual(self.names(result.context["result"]),{"Farai","Joe"})
        match=next(m for m in result.context["result"]["matches"] if m["person"]["name"]=="Joe")
        self.assertEqual(match["proofs"],[])
        self.assertNotContains(result,"Private fictional exception source")
        submit("joe","exclude")
        self.assertEqual(self.names(self.relative.post(r.url,self.payload(branches,version=1)).context["result"]),{"Farai"})
        other=self.relative.post(r.url,self.payload(branches,version=1,focus=self.people["rudo"].pk))
        self.assertEqual(self.names(other.context["result"]),{"Tendai","Lindi"})
        unsaved=self.relative.post(r.url,self.payload([[self.step("child")]],version=1))
        self.assertEqual(self.names(unsaved.context["result"]),set())
        self.assertEqual(self.relative.post(r.url,{**payload,"version":1,"label":"New version"}).status_code,302)
        self.assertEqual(self.names(self.relative.post(r.url,self.payload(branches,version=2,label="New version")).context["result"]),{"Rudo","Farai"})
        self.assertEqual(self.relative.post(include,{"action":"approve"}).status_code,404)
    def test_reusable_alternatives_and_stale_review(self):
        s=self.step;ref=str(uuid.uuid4())
        defs=[{"id":ref,"name":"Two parent routes","branches":[[s("parent",role="father")],[s("parent",role="mother")]]}]
        result,_=self.request([[s("use",ref=ref)]],defs)
        self.assertEqual(self.names(result),{"Rudo","Farai"})
        data=self.payload([[s("use",ref=ref)]],defs,action="save",operation=uuid.uuid4())
        drafturl=self.relative.post(self.base+"terms/new/",data).url
        submitted=self.relative.post(drafturl+"exceptions/new/",{"version":1,"focus":self.people["tariro"].pk,
            "target":self.people["joe"].pk,"effect":"include","source":"Private fixture","reason":"Fictional exception"})
        self.assertEqual(submitted.status_code,302)
        self.assertEqual(self.relative.post(drafturl,{**data,"version":1,"meaning":"Edited sense"}).status_code,302)
        self.assertEqual(self.client.post(submitted.url,{"action":"approve"}).status_code,409)
        from .models import TermException
        self.assertEqual(TermException.objects.get().status,"pending")
        stale=self.relative.post(drafturl+"exceptions/new/",{"version":1,"focus":self.people["tariro"].pk,"target":self.people["joe"].pk,
            "effect":"include","source":"Private fixture","reason":"Fictional exception"})
        self.assertEqual(stale.status_code,400)
        self.assertEqual(TermException.objects.count(),1)
