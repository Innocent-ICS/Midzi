"""AC-301/302: care, adoption, distinct unions and recognized relationships (fictional)."""
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase,Client
from .models import Membership,Workspace,Person,ProfileRevision,Relationship

class R3RelationshipTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("r3-steward@example.test")
        self.reader=get_user_model().objects.create_user("r3-relative@example.test")
        self.w=Workspace.objects.create(name="Fictional connections")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.reader,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.people=[]
        for name in ("Aunt","Child","Birth parent","Adoptive parent","Partner","Recognized cousin"):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name)
            self.people.append(p)
        self.base=self.w.get_absolute_url()

    def prepare(self,a,b,kind,**kw):
        payload={"anchor":a.pk,"other":b.pk,"kind":kind,"direction":"out","source":"Private fictional source","shared":"on",**kw}
        response=self.client.post(self.base+"connections/new/",payload)
        self.assertEqual(response.status_code,302,response.content[:300])
        return response.url

    def confirm(self,url):
        response=self.client.post(url,{"action":"confirm"})
        self.assertEqual(response.status_code,302,response.content[:300])
        return response

    def test_ac301_care_adoptive_and_birth_distinct(self):
        aunt,child,birth,adoptive,*_=self.people
        result=self.confirm(self.prepare(aunt,child,"care",care_kind="informal",private_context="Private aunt care"))
        self.assertEqual(Relationship.objects.filter(kind="care").count(),1)
        self.assertEqual(Relationship.objects.filter(kind="parentage").count(),0)
        adopt=self.confirm(self.prepare(adoptive,child,"adoption",parent_role="father",adoption_origin="outside",private_context="Private adoption evidence",basis_shared="on"))
        # Use the existing R1 proposal route for birth parentage.
        r=self.client.post(self.base+"proposals/new/",{"operation":uuid.uuid4(),"kind":"linked_existing","anchor":child.pk,"existing":birth.pk,
            "direction":"parent","basis":"birth","parent_role":"mother","source":"Fictional birth source"})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":1,"share_link":"on"}).status_code,302)
        profile=self.relative.get(child.get_absolute_url())
        self.assertContains(profile,"Aunt")
        self.assertContains(profile,"Carer")
        self.assertContains(profile,"Birth parent")
        self.assertContains(profile,"Adoptive parent")
        self.assertNotContains(profile,"Private adoption evidence")
        self.assertNotContains(profile,"Private aunt care")
        self.assertNotContains(profile,"Private fictional source")
        self.assertContains(self.client.get(adopt.url),"Outside family")
        self.assertNotContains(self.relative.get(adopt.url),"Outside family")
        tree=self.relative.get(self.base+f"tree/?focus={child.pk}")
        self.assertNotContains(tree,"Private aunt care")
        self.assertNotContains(tree,"Aunt")
        self.assertEqual(self.client.post(self.base+"backup/",{"action":"download"}).json()["version"],3)

    def test_ac302_distinct_union_periods_and_recognized_link(self):
        a,_,_,_,partner,cousin=self.people
        r1=self.confirm(self.prepare(a,partner,"union",union_kind="marriage",start_year=1980,end_year=1990,end_state="ended",period_shared="on"))
        r2=self.confirm(self.prepare(a,partner,"union",union_kind="marriage",start_year=1995,end_state="ongoing",period_shared="on"))
        self.assertNotEqual(r1.url,r2.url)
        self.assertEqual(Relationship.objects.filter(kind="partnership").count(),2)
        self.assertContains(self.relative.get(r1.url),"1980")
        self.assertContains(self.relative.get(r1.url),"1990")
        self.assertContains(self.relative.get(r2.url),"1995")
        rec=self.confirm(self.prepare(a,cousin,"recognized",recognized_label="Private family term",recognition_scope="Private clan scope",
            public_context="Recognized here as extended siblings."))
        self.assertContains(self.relative.get(rec.url),"Recognized here as extended siblings.")
        self.assertNotContains(self.relative.get(rec.url),"Private clan scope")
        self.assertEqual(Relationship.objects.filter(kind="parentage").count(),0)
        profile=self.relative.get(a.get_absolute_url())
        self.assertContains(profile,"Former spouse")
        self.assertContains(profile,"Recognized relationship")
        self.assertContains(profile,"Spouse")
        tree=self.relative.get(self.base+f"tree/?focus={a.pk}")
        self.assertNotContains(tree,"Recognized cousin")
        self.assertNotContains(tree,str(Relationship.objects.get(end_year=1990).pk))

    def test_duplicate_overlap_stale_and_private(self):
        a,b,*_=self.people
        url=self.prepare(a,b,"union",union_kind="marriage",start_year=1980,end_year=1990,end_state="ended")
        self.confirm(url)
        self.confirm(url)
        self.assertEqual(Relationship.objects.count(),1)
        overlap=self.client.post(self.base+"connections/new/",{"anchor":a.pk,"other":b.pk,"kind":"union","direction":"out",
            "union_kind":"marriage","start_year":1985,"end_year":1995,"end_state":"ended","source":"conflict"})
        self.assertEqual(overlap.status_code,409)
        stale=self.prepare(a,b,"care",care_kind="informal",shared="")
        ProfileRevision.objects.create(person=b,number=2,author=self.owner,name="Edited")
        self.assertEqual(self.client.post(stale,{"action":"confirm"}).status_code,409)
        hidden=self.confirm(self.prepare(a,b,"care",care_kind="informal",shared=""))
        self.assertEqual(self.relative.get(hidden.url).status_code,404)
        self.assertEqual(self.relative.get(self.base+"connections/new/").status_code,404)

    def test_enrich_legacy_adoptive_link_without_duplicate_or_lost_source(self):
        _,child,_,adoptive,*_=self.people
        r=self.client.post(self.base+"proposals/new/",{"operation":uuid.uuid4(),"kind":"linked_existing","anchor":child.pk,"existing":adoptive.pk,
            "direction":"parent","basis":"adoptive","parent_role":"father","source":"Original fictional adoption source"})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":1,"share_link":"on"}).status_code,302)
        link=Relationship.objects.get()
        response=self.client.post(self.base+f"connections/{link.pk}/context/",{"adoption_origin":"outside","source":"Additional fictional source","private_context":"Reported origin"})
        self.assertEqual(response.status_code,302,response.content[:300])
        self.confirm(response.url)
        self.assertEqual(Relationship.objects.count(),1)
        link.refresh_from_db()
        self.assertEqual(link.adoption_origin,"outside")
        self.assertEqual(link.source,"Original fictional adoption source")
        self.assertContains(self.client.get(self.base+f"relationships/{link.pk}/"),"Additional fictional source")
        self.assertNotContains(self.relative.get(self.base+f"relationships/{link.pk}/"),"Reported origin")
        self.assertEqual(self.client.post(self.base+"backup/",{"action":"download"}).json()["version"],3)

    def test_enrich_legacy_union_period_then_record_remarriage(self):
        a,b,*_=self.people
        r=self.client.post(self.base+"proposals/new/",{"operation":uuid.uuid4(),"kind":"linked_existing","anchor":a.pk,"existing":b.pk,
            "direction":"partner","union_kind":"marriage","source":"Legacy fictional union"})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":1,"share_link":"on"}).status_code,302)
        old=Relationship.objects.get()
        response=self.client.post(self.base+f"connections/{old.pk}/context/",{"union_kind":"marriage","start_year":1980,"end_year":1990,"end_state":"ended","period_shared":"on","source":"Fictional dates"})
        self.assertEqual(response.status_code,302,response.content[:300])
        self.confirm(response.url)
        self.confirm(self.prepare(a,b,"union",union_kind="marriage",start_year=1995,end_state="ongoing",period_shared="on"))
        self.assertEqual(Relationship.objects.count(),2)
        self.assertContains(self.relative.get(self.base+f"relationships/{old.pk}/"),"1980")
        self.assertContains(self.relative.get(self.base+f"relationships/{old.pk}/"),"1990")

    def test_private_period_does_not_influence_relative_tree(self):
        a,b,*_=self.people
        link=self.confirm(self.prepare(a,b,"union",union_kind="marriage",start_year=1980,end_year=1990,end_state="ended",period_shared=""))
        member=self.relative.get(link.url)
        self.assertNotContains(member,"1980")
        self.assertNotContains(member,"1990")
        self.assertContains(self.relative.get(self.base+f"tree/?focus={a.pk}"),str(Relationship.objects.get().pk))
        self.assertNotContains(self.client.get(self.base+f"tree/?focus={a.pk}"),str(Relationship.objects.get().pk))

    def test_archive_and_restore_one_period(self):
        a,b,*_=self.people
        first=self.confirm(self.prepare(a,b,"union",union_kind="marriage",start_year=1980,end_year=1990,end_state="ended",period_shared="on"))
        self.confirm(self.prepare(a,b,"union",union_kind="marriage",start_year=1995,end_state="ongoing",period_shared="on"))
        edge=Relationship.objects.get(end_year=1990)
        prepare=self.client.post(self.base+f"manage/unlink/{edge.pk}/",{"reason":"Fictional unlink"})
        self.assertEqual(prepare.status_code,302)
        self.assertEqual(self.client.post(prepare.url,{"action":"confirm"}).status_code,302)
        self.assertEqual(self.relative.get(first.url).status_code,404)
        self.assertEqual(Relationship.objects.filter(archived_at__isnull=True).count(),1)
        restore=self.client.post(self.base+f"manage/restore-link/{edge.pk}/",{"reason":"Fictional restore"})
        self.assertEqual(restore.status_code,302)
        self.assertEqual(self.client.post(restore.url,{"action":"confirm"}).status_code,302)
        self.assertEqual(Relationship.objects.filter(archived_at__isnull=True).count(),2)
        self.assertContains(self.relative.get(first.url),"1980")

    def test_review_failure_rolls_back_and_retry_cannot_duplicate(self):
        from unittest.mock import patch
        from django.db import IntegrityError
        a,b,*_=self.people
        url=self.prepare(a,b,"recognized",recognized_label="Fictional term",recognition_scope="Fictional scope")
        with patch("families.connections.Relationship.objects.create",side_effect=IntegrityError("synthetic")):
            self.assertEqual(self.client.post(url,{"action":"confirm"}).status_code,409)
        self.assertEqual(Relationship.objects.count(),0)
        self.confirm(url);self.confirm(url)
        self.assertEqual(Relationship.objects.count(),1)
