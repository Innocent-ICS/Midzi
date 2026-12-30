"""MID-107 recovery acceptance examples using only fictional records."""
import uuid
from django.contrib.auth import get_user_model
from django.test import Client,TestCase,override_settings
from .models import Membership,Person,ProfileRevision,Proposal,Relationship,Workspace

@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RecordRecoveryTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.owner=User.objects.create_user("owner@example.test")
        self.reader=User.objects.create_user("relative@example.test")
        self.workspace=Workspace.objects.create(name="Fictional recovery")
        Membership.objects.create(workspace=self.workspace,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.workspace,account=self.reader,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.base=self.workspace.get_absolute_url()
        self.a=self.person("Tariro")
        self.b=self.person("Farai")
        p=Proposal.objects.create(workspace=self.workspace,author=self.owner,status="approved")
        self.link=Relationship.objects.create(workspace=self.workspace,from_person=self.a,to_person=self.b,
            kind="partnership",shared=True,union_kind="marriage",source="Synthetic source",proposal=p)

    def person(self,name):
        p=Person.objects.create(workspace=self.workspace,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name,
            birth_year=1983,private_note="Synthetic private note",source="Oral account")
        return p

    def preview(self,action,target,**fields):
        r=self.client.post(self.base+f"manage/{action}/{target.pk}/",{"reason":"Correct a fictional account",**fields})
        self.assertEqual(r.status_code,302,r.content[:300])
        return r.url

    def confirm(self,url):
        return self.client.post(url,{"action":"confirm","acknowledge":"on"})

    def test_ac114_correction_revision_and_undo(self):
        from .models import RecordChange
        review=self.preview("correct",self.a,name="Tariro revised",status="unknown",
                            birth_year=1983,source="Revised fictional source",private_note="Synthetic private note")
        self.assertContains(self.client.get(review),"Tariro revised")
        self.assertContains(self.relative.get(self.a.get_absolute_url()),"Tariro")
        self.assertEqual(ProfileRevision.objects.filter(person=self.a).count(),1)
        self.assertEqual(self.confirm(review).status_code,302)
        self.assertEqual(self.confirm(review).status_code,302)
        self.assertEqual(ProfileRevision.objects.filter(person=self.a).count(),2)
        relative=self.relative.get(self.a.get_absolute_url())
        self.assertContains(relative,"Tariro revised")
        self.assertNotContains(relative,"1983")
        self.assertNotContains(relative,"Synthetic private note")
        self.assertEqual(self.relative.get(self.base+f"people/{self.a.pk}/history/").status_code,404)
        history=self.client.get(self.base+f"people/{self.a.pk}/history/")
        self.assertContains(history,"Correct a fictional account")
        self.assertContains(history,"Oral account")
        undo=self.preview("restore-revision",self.a,revision=1)
        self.assertEqual(self.confirm(undo).status_code,302)
        self.assertEqual(ProfileRevision.objects.filter(person=self.a).count(),3)
        self.assertEqual(ProfileRevision.objects.filter(person=self.a).latest("number").name,"Tariro")
        self.assertEqual(RecordChange.objects.filter(person=self.a).count(),2)

    def test_ac114_unlink_archive_and_restore(self):
        unlink=self.preview("unlink",self.link)
        self.assertContains(self.client.get(unlink),"Farai")
        self.assertEqual(self.confirm(unlink).status_code,302)
        self.assertEqual(Person.objects.count(),2)
        self.assertEqual(self.relative.get(self.b.get_absolute_url()).status_code,200)
        self.assertEqual(self.relative.get(self.base+f"relationships/{self.link.pk}/").status_code,404)
        archive=self.preview("archive-person",self.a)
        self.assertEqual(self.confirm(archive).status_code,302)
        self.assertEqual(self.relative.get(self.a.get_absolute_url()).status_code,404)
        self.assertNotContains(self.relative.get(self.base),"Tariro")
        self.assertEqual(self.relative.get(self.base+"archive/").status_code,404)
        self.assertContains(self.client.get(self.base+"archive/"),"Tariro")
        restore=self.preview("restore-person",self.a)
        self.assertEqual(self.confirm(restore).status_code,302)
        self.assertContains(self.relative.get(self.a.get_absolute_url()),"Tariro")
        self.assertNotContains(self.relative.get(self.a.get_absolute_url()),"Farai")
        self.assertEqual(self.confirm(self.preview("restore-link",self.link)).status_code,302)
        self.assertContains(self.relative.get(self.a.get_absolute_url()),"Farai")

    def test_ac114_stale_preview_and_permission_rechecked(self):
        review=self.preview("archive-person",self.a)
        current=ProfileRevision.objects.get(person=self.a)
        ProfileRevision.objects.create(person=self.a,number=2,author=self.owner,name="Newer accepted name")
        self.assertEqual(self.confirm(review).status_code,409)
        self.assertContains(self.relative.get(self.a.get_absolute_url()),"Newer accepted name")
        self.assertEqual(self.relative.post(self.base+f"manage/archive-person/{self.a.pk}/",{"reason":"Test"}).status_code,404)
        fresh=self.preview("archive-person",self.a)
        self.assertEqual(self.relative.post(fresh,{"action":"confirm"}).status_code,404)
        self.assertEqual(Person.objects.count(),2)

    def test_ac114_persistence_failure_rolls_back_all_changes(self):
        from unittest.mock import patch
        from .models import RecordChange
        review=self.preview("correct",self.a,name="Wrong if partial",status="unknown",source="Fictional")
        with patch("families.record_views.RecordChange.objects.create",side_effect=RuntimeError("Synthetic failure")):
            self.assertEqual(self.confirm(review).status_code,409)
        self.assertEqual(ProfileRevision.objects.filter(person=self.a).count(),1)
        self.assertFalse(RecordChange.objects.exists())


    def test_ac114_archived_then_restored_anchor_invalidates_pending_review(self):
        op=str(uuid.uuid4())
        r=self.relative.post(self.base+"proposals/new/",{"operation":op,"kind":"linked_new","anchor":str(self.a.pk),
              "direction":"child","name":"Fictional pending child","source":"Synthetic source"})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.confirm(self.preview("archive-person",self.a)).status_code,302)
        self.assertEqual(self.confirm(self.preview("restore-person",self.a)).status_code,302)
        p=Proposal.objects.get(pk=op)
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":p.version}).status_code,409)
        p.refresh_from_db()
        self.assertEqual(p.status,"stale")
        self.assertEqual(Person.objects.count(),2)

    def test_ac114_restore_link_rechecks_cycle(self):
        p=Proposal.objects.create(workspace=self.workspace,author=self.owner,status="approved")
        edge=Relationship.objects.create(workspace=self.workspace,from_person=self.a,to_person=self.b,kind="parentage",
                                         parent_role="unspecified",basis="birth",proposal=p)
        self.assertEqual(self.confirm(self.preview("unlink",edge)).status_code,302)
        another=Proposal.objects.create(workspace=self.workspace,author=self.owner,status="approved")
        Relationship.objects.create(workspace=self.workspace,from_person=self.b,to_person=self.a,kind="parentage",
                                     parent_role="unspecified",basis="birth",proposal=another)
        result=self.client.post(self.base+f"manage/restore-link/{edge.pk}/",{"reason":"Fictional restore"})
        self.assertContains(result,"cycle",status_code=409)
        edge.refresh_from_db()
        self.assertIsNotNone(edge.archived_at)


class ArchiveRecoveryTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.owner=User.objects.create_user("archive-owner@example.test",email="archive-owner@example.test")
        self.reader=User.objects.create_user("archive-relative@example.test")
        self.workspace=Workspace.objects.create(name="Fictional family")
        Membership.objects.create(workspace=self.workspace,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.workspace,account=self.reader,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.base=self.workspace.get_absolute_url()
        self.a=Person.objects.create(workspace=self.workspace,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=self.a,author=self.owner,number=1,name="Tariro",birth_year=1970,private_note="Private fictional note",source="Original fictional account")
        operation=str(uuid.uuid4())
        r=self.relative.post(self.base+"proposals/new/",{"operation":operation,"kind":"linked_new",
            "anchor":str(self.a.pk),"direction":"child","parent_role":"mother","basis":"birth",
            "name":"Chipo","source":"Fictional second account"})
        self.assertEqual(r.status_code,302)
        p=Proposal.objects.get(pk=operation)
        self.assertEqual(self.client.post(r.url+"review/",{"action":"approve","version":p.version,"share_link":"on"}).status_code,302)
        self.relative.post(self.base+"proposals/new/",{"operation":str(uuid.uuid4()),"kind":"new","name":"Pending not exported","source":"Fictional pending"})
        from .models import Invitation
        Invitation.objects.create(workspace=self.workspace,recipient="invited@example.test",issued_by=self.owner,
            code_digest="a"*64,expires_at=__import__("django").utils.timezone.now())

    def download(self):
        response=self.client.post(self.base+"backup/",{"action":"download"})
        self.assertEqual(response.status_code,200)
        self.assertIn("attachment",response["Content-Disposition"])
        self.assertIn("no-store",response["Cache-Control"])
        return response.content

    def restore(self,raw,operation=None):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return self.client.post("/restore/",{"operation":operation or str(uuid.uuid4()),"acknowledge":"on",
                      "file":SimpleUploadedFile("fictional.json",raw,content_type="application/json")})

    def test_ac115_backup_restore_isolated_and_same_logical_id(self):
        import json
        from .models import Invitation
        data=self.download()
        self.assertNotIn(b"Pending not exported",data)
        self.assertNotIn(b"invited@example.test",data)
        self.assertNotIn(b"code_digest",data)
        self.assertIn(b"Private fictional note",data)
        self.assertEqual(self.relative.post(self.base+"backup/",{"action":"download"}).status_code,404)
        operation=str(uuid.uuid4())
        result=self.restore(data,operation)
        self.assertEqual(result.status_code,302,result.content[:200])
        copy=Workspace.objects.exclude(pk=self.workspace.pk).get()
        self.assertEqual(copy.lineage_id,self.workspace.lineage_id)
        self.assertEqual(set(Person.objects.filter(workspace=copy).values_list("logical_id",flat=True)),
                         set(Person.objects.filter(workspace=self.workspace).values_list("logical_id",flat=True)))
        self.assertEqual(set(Relationship.objects.filter(workspace=copy).values_list("logical_id",flat=True)),
                         set(Relationship.objects.filter(workspace=self.workspace).values_list("logical_id",flat=True)))
        self.assertEqual(Membership.objects.filter(workspace=copy).count(),1)
        self.assertFalse(Invitation.objects.filter(workspace=copy).exists())
        self.assertEqual(self.relative.get(copy.get_absolute_url()).status_code,404)
        restored_person=Person.objects.get(workspace=copy,logical_id=self.a.logical_id)
        self.assertEqual(ProfileRevision.objects.get(person=restored_person).private_note,"Private fictional note")
        self.assertNotEqual(restored_person.pk,self.a.pk)
        original_directory=self.client.post(self.base+"directory/",{"q":"Tariro"})
        restored_directory=self.client.post(copy.get_absolute_url()+"directory/",{"q":"Tariro"})
        self.assertEqual(original_directory.context["records"][0]["reference"],restored_directory.context["records"][0]["reference"])
        self.assertEqual(self.restore(data,operation).status_code,302)
        self.assertEqual(Workspace.objects.count(),2)
        self.assertEqual(Proposal.objects.filter(workspace=copy,status="approved").count(),1)

    def test_ac115_invalid_checksum_and_dangling_reference_no_partial_copy(self):
        import json,hashlib
        raw=self.download()
        corrupt=raw.replace(b"Private fictional note",b"Altered fictional note")
        self.assertEqual(self.restore(corrupt).status_code,400)
        doc=json.loads(raw)
        doc["payload"]["relationships"][0]["from"]=str(uuid.uuid4())
        canonical=json.dumps(doc["payload"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
        doc["sha256"]=hashlib.sha256(canonical).hexdigest()
        self.assertEqual(self.restore(json.dumps(doc).encode()).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(Person.objects.count(),2)

    def test_ac115_archive_roundtrip_history_unlinked_state_and_retry_failure(self):
        import json
        from unittest.mock import patch
        from .models import RecordChange
        # Accepted proposal attribution, private fields and reviewed corrections must
        # survive independently of access grants and physical record IDs.
        review=self.client.post(self.base+f"manage/correct/{self.a.pk}/",
              {"name":"Tariro revised","status":"unknown","birth_year":1970,
               "private_note":"Private fictional note","source":"Corrected fictional source","reason":"Fictional correction"}).url
        self.assertEqual(self.client.post(review,{"action":"confirm"}).status_code,302)
        link=Relationship.objects.get(workspace=self.workspace)
        review=self.client.post(self.base+f"manage/unlink/{link.pk}/",{"reason":"Fictional unlink"}).url
        self.assertEqual(self.client.post(review,{"action":"confirm"}).status_code,302)
        review=self.client.post(self.base+f"manage/archive-person/{self.a.pk}/",{"reason":"Fictional archive"}).url
        self.assertEqual(self.client.post(review,{"action":"confirm"}).status_code,302)
        raw=self.download()
        with patch("families.archives.RecordChange.objects.bulk_create",side_effect=RuntimeError("Synthetic restore failure")):
            self.assertEqual(self.restore(raw).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(RecordChange.objects.count(),3)
        self.assertEqual(self.restore(raw).status_code,302)
        copy=Workspace.objects.exclude(pk=self.workspace.pk).get()
        restored_person=Person.objects.get(workspace=copy,logical_id=self.a.logical_id)
        restored_link=Relationship.objects.get(workspace=copy,logical_id=link.logical_id)
        self.assertIsNotNone(restored_person.archived_at)
        self.assertIsNotNone(restored_link.archived_at)
        self.assertEqual(ProfileRevision.objects.filter(person=restored_person).count(),2)
        self.assertEqual(RecordChange.objects.filter(workspace=copy).count(),3)
        reexport=self.client.post(copy.get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(reexport.status_code,200)
        one,two=[json.loads(blob)["payload"] for blob in (raw,reexport.content)]
        # Only the new workspace name and export time are intentionally different.
        for key in ("people","relationships","proposals","changes"):
            self.assertEqual(one[key],two[key])

    def test_ac115_schema_and_cycles_rejected_even_after_checksum_recomputed(self):
        import json,hashlib
        raw=self.download()
        def modified(doc):
            canonical=json.dumps(doc["payload"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
            doc["sha256"]=hashlib.sha256(canonical).hexdigest()
            return json.dumps(doc).encode()
        doc=json.loads(raw)
        doc["payload"]["memberships"]=[{"role":"steward"}]
        self.assertEqual(self.restore(modified(doc)).status_code,400)
        doc=json.loads(raw)
        relation=doc["payload"]["relationships"][0]
        doc["payload"]["relationships"].append({**relation,"id":str(uuid.uuid4()),"from":relation["to"],"to":relation["from"]})
        response=self.restore(modified(doc))
        self.assertContains(response,"parentage cycle",status_code=400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(self.restore(b'{"format":"midzi-family","format":"duplicate"}').status_code,400)


    def test_ac115_demoted_restorer_does_not_become_imported_proposal_author(self):
        self.assertEqual(self.restore(self.download()).status_code,302)
        copy=Workspace.objects.exclude(pk=self.workspace.pk).get()
        imported=Proposal.objects.get(workspace=copy,status="approved")
        new_steward=get_user_model().objects.create_user("new-copy-steward@example.test")
        Membership.objects.create(workspace=copy,account=new_steward,role="steward")
        Membership.objects.filter(workspace=copy,account=self.owner).update(role="relative")
        self.assertEqual(self.client.get(copy.get_absolute_url()+f"proposals/{imported.pk}/").status_code,404)
        self.assertNotContains(self.client.get(copy.get_absolute_url()+"proposals/"),"Chipo")
        self.assertContains(self.client.get(copy.get_absolute_url()),"Chipo")
