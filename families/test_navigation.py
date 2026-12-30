"""MID-105/106 synthetic acceptance examples; no production or user data."""
import uuid
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from .models import Membership, Person, ProfileRevision, Proposal, Relationship, Workspace

@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class NavigationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("owner@example.test")
        self.reader = User.objects.create_user("relative@example.test")
        self.workspace = Workspace.objects.create(name="Fictional navigation")
        Membership.objects.create(workspace=self.workspace,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.workspace,account=self.reader,role="relative")
        self.client.force_login(self.owner)
        self.guest=Client(); self.guest.force_login(self.reader)
        self.base=self.workspace.get_absolute_url()
        self.focus=self.person("Tariro")
        self.parent1=self.person("Rudo",aliases="Mai Tariro")
        self.parent2=self.person("Parent Two")
        self.sibling=self.person("Sibling")
        self.child1=self.person("Child One")
        self.child2=self.person("Child Two")
        self.spouse=self.person("Partner")
        self.namesake=self.person("Rudo",aliases="Rudo Example")
        self.hidden=self.person("Other branch")
        self.links = [self.link(self.parent1,self.focus),self.link(self.parent2,self.focus),
                      self.link(self.parent1,self.sibling),self.link(self.focus,self.child1),
                      self.link(self.focus,self.child2),self.link(self.focus,self.spouse,kind="partnership",union_kind="marriage")]
        self.private=self.link(self.parent1,self.hidden,shared=False)
        self.other_workspace=Workspace.objects.create(name="Separate fictional workspace")
        self.outsider=self.person("Rudo Outside",workspace=self.other_workspace)

    def person(self,name,aliases="",workspace=None):
        workspace=workspace or self.workspace
        p=Person.objects.create(workspace=workspace,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name,aliases=aliases,
            status="living",birth_year=1983,source="Private source",private_note="Sensitive notes")
        return p

    def link(self,a,b,kind="parentage",shared=True,union_kind=""):
        proposal=Proposal.objects.create(workspace=self.workspace,author=self.owner,status="approved")
        return Relationship.objects.create(workspace=self.workspace,from_person=a,to_person=b,
            kind=kind,union_kind=union_kind,shared=shared,source="Confidential source",proposal=proposal)

    def test_ac110_namesakes_alias_and_return_context(self):
        r=self.guest.post(self.base+"directory/",{"q":"Rudo","focus":str(self.focus.pk),"depth":"2","z":"1.2","x":"12","y":"-4"})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,"Mai Tariro"); self.assertContains(r,"Rudo Example")
        self.assertNotContains(r,"Rudo Outside"); self.assertNotContains(r,"1983")
        self.assertContains(r,str(self.namesake.pk))
        self.assertContains(r,"depth=2")
        self.assertContains(r,"z=1.2")
        alias=self.guest.post(self.base+"directory/",{"q":"Rudo Example"})
        self.assertContains(alias,str(self.namesake.pk))
        self.assertNotContains(alias,str(self.parent1.pk))
        self.assertEqual(self.guest.get(self.other_workspace.get_absolute_url()+"directory/").status_code,404)

    def test_ac111_unique_immediate_and_evidence(self):
        response=self.guest.get(self.focus.get_absolute_url())
        self.assertEqual(response.status_code,200)
        rows=response.context["relatives"]
        self.assertEqual({r["id"] for r in rows},{self.parent1.pk,self.parent2.pk,self.sibling.pk,self.child1.pk,self.child2.pk,self.spouse.pk})
        self.assertEqual(len(rows),6)
        self.assertNotContains(response,"Other branch")
        self.assertNotContains(response,"Confidential source")
        evidence=self.guest.get(self.base+f"relationships/{self.links[-1].pk}/")
        self.assertContains(evidence,"Marriage")
        self.assertNotContains(evidence,"Confidential source")
        self.assertContains(self.client.get(self.base+f"relationships/{self.links[-1].pk}/"),"Confidential source")
        self.assertEqual(self.guest.get(self.base+f"relationships/{self.private.pk}/").status_code,404)

    def test_ac112_tree_bounds_projection_and_disconnected(self):
        url=self.base+"tree/"
        r=self.guest.get(url,{"focus":str(self.focus.pk),"depth":1})
        self.assertEqual(r.status_code,200)
        graph=r.context["graph"]
        ids={n["id"] for n in graph["nodes"]}
        self.assertEqual(ids,{str(p.pk) for p in [self.focus,self.parent1,self.parent2,self.sibling,self.child1,self.child2,self.spouse]})
        self.assertEqual(graph["focus"],str(self.focus.pk))
        self.assertNotContains(r,"Other branch")
        self.assertNotContains(r,"Confidential source")
        self.assertNotContains(r,"Sensitive notes")
        collapsed=self.guest.get(url,{"focus":str(self.focus.pk),"depth":0})
        self.assertEqual(len(collapsed.context["graph"]["nodes"]),1)
        disconnected=self.guest.get(url,{"focus":str(self.namesake.pk)})
        self.assertEqual(len(disconnected.context["graph"]["nodes"]),1)
        self.assertEqual(self.guest.get(url,{"focus":str(self.outsider.pk)}).status_code,404)
        self.assertEqual(Relationship.objects.count(),7)
