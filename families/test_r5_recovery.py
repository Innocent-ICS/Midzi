"""R5 recovery keeps selected identities, version pins and archived groups."""
import copy,uuid
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import Client,TestCase
from . import test_r5_group_controls as controls,test_r4_recovery as recovery
from .models import Workspace,Membership,Person,Relationship,FamilySelection,FamilySelectionRevision,FamilyGroup,FamilyGroupRevision,VocabularyEdition

class R5RecoveryTests(TestCase):
    setUp=controls.GroupControlsTests.setUp
    family=controls.GroupControlsTests.family
    link=controls.GroupControlsTests.link
    prepare=controls.GroupControlsTests.prepare
    chosen=controls.GroupControlsTests.chosen
    confirm=controls.GroupControlsTests.confirm
    save_draft=controls.GroupControlsTests.save_draft
    submit=controls.GroupControlsTests.submit
    approve=controls.GroupControlsTests.approve
    payload=controls.GroupControlsTests.payload
    edition=controls.GroupControlsTests.edition
    download=recovery.R4RecoveryTests.download
    restore=recovery.R4RecoveryTests.restore
    def seed(self):
        for key in ("a","b"):
            Relationship.objects.create(workspace=self.w,from_person=self.people[key],to_person=self.people["shared"],kind="parentage",
                basis="birth",basis_shared=True,shared=True,source="Fictional parentage",extended=True,recorded_by=self.owner)
        a=self.edition("Fictional A","A meaning","Variant A");b=self.edition("Fictional B","B meaning","Variant B")
        url,r=self.prepare([self.a,self.b])
        self.client.post(url,{"action":"preview","joins":[self.chosen(r,"person",self.people["shared"].pk)],
            f"edition_{self.a.pk}":a.pk,f"edition_{self.b.pk}":b.pk})
        detail=self.confirm(url);active=FamilyGroup.objects.get()
        url,r=self.prepare([self.a,self.c])
        self.client.post(url,{"action":"preview","joins":[self.chosen(r,"relationship",self.ac.pk)]})
        detail2=self.confirm(url)
        archived=FamilyGroup.objects.exclude(pk=active.pk).get()
        review=self.client.get(detail2+"ungroup/")
        self.client.post(detail2+"ungroup/",{"operation":review.context["operation"],"version":1,"source":"Fictional archive review","action":"confirm"})
        # Legacy 0020 group recipes predate the optional editions field; the
        # archived revision retained it verbatim, so both must normalize equally.
        for r in archived.revisions.all():
            recipe=dict(r.recipe);recipe.pop("editions",None)
            FamilyGroupRevision.objects.filter(pk=r.pk).update(recipe=recipe)
        # The unrelated archived group has an unavailable original family now.
        prior=self.c.revisions.get()
        FamilySelectionRevision.objects.create(selection=self.c,version=2,name="Private newer family",recipe=prior.recipe,shared=False,
            source="Fictional privacy decision",actor=self.owner,operation=uuid.uuid4())
        # A currently invalid group may still be recovered, without silently joining on another link.
        original=self.b.revisions.get()
        recipe={**original.recipe,"includes":[p for p in original.recipe["includes"] if p!=str(self.people["shared"].pk)]}
        FamilySelectionRevision.objects.create(selection=self.b,version=2,name=original.name,recipe=recipe,shared=True,
            source="Fictional membership revision",actor=self.owner,operation=uuid.uuid4())
        return active,archived,a,b
    def test_v5_roundtrip_and_retained_permissions(self):
        active,archived,a,b=self.seed()
        doc=self.download();self.assertEqual(doc["version"],5)
        self.assertEqual(self.relative.post(self.base+"backup/",{"action":"download"}).status_code,404)
        op=uuid.uuid4();response=self.restore(doc,op)
        self.assertEqual(response.status_code,302,response.content[:300])
        w=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(Membership.objects.filter(workspace=w).count(),1)
        self.assertEqual(self.restore(doc,op).status_code,302)
        exported=self.download(w,self.relative)
        for key in ("people","relationships","proposals","changes","r3","r4","r5"):
            self.assertEqual(exported["payload"][key],doc["payload"][key],key)
        restored=FamilyGroup.objects.get(workspace=w,logical_id=active.logical_id)
        restored_archived=FamilyGroup.objects.get(workspace=w,logical_id=archived.logical_id)
        self.assertNotEqual(restored.pk,active.pk)
        self.assertEqual(restored_archived.revisions.count(),2)
        self.assertTrue(restored_archived.revisions.get(version=2).archived)
        reader=get_user_model().objects.create_user("restored-fictional-relative@example.test")
        Membership.objects.create(workspace=w,account=reader,role="relative")
        c=Client();c.force_login(reader)
        base=w.get_absolute_url()
        r=c.get(base+f"groups/{restored.pk}/");self.assertEqual(r.status_code,200)
        self.assertFalse(r.context["result"]["connected"])
        self.assertEqual(c.get(base+f"groups/{restored_archived.pk}/").status_code,404)
        self.assertNotContains(c.get(base+"selections/"),"Private newer family")
        focus=Person.objects.get(workspace=w,logical_id=self.people["shared"].logical_id)
        target=Person.objects.get(workspace=w,logical_id=self.people["a"].logical_id)
        r=c.get(base+f"people/{target.pk}/",{"group":restored.pk,"focus":focus.pk})
        self.assertEqual([t["meaning"] for t in r.context["term_labels"]],["A meaning"])
        self.assertEqual(self.download()["payload"]["r5"],doc["payload"]["r5"])
    def test_invalid_references_and_recovery_atomic(self):
        self.seed();original=self.download()
        for scenario in ("missing_family","missing_person","wrong_revision","missing_edition","duplicate_join","archived_shared","unknown_field","wrong_version","selection_history","invalid_group_history"):
            doc=copy.deepcopy(original);ext=doc["payload"]["r5"]
            g=next(r for r in ext["group_revisions"] if r["recipe"]["editions"])
            if scenario=="missing_family":g["recipe"]["families"][-1]=str(uuid.uuid4())
            elif scenario=="missing_person":ext["selection_revisions"][0]["recipe"]["includes"].append(str(uuid.uuid4()))
            elif scenario=="wrong_revision":g["recipe"]["family_versions"][next(iter(g["recipe"]["family_versions"]))]=99
            elif scenario=="missing_edition":g["recipe"]["editions"][next(iter(g["recipe"]["editions"]))]=str(uuid.uuid4())
            elif scenario=="duplicate_join":g["recipe"]["joins"].append(g["recipe"]["joins"][0])
            elif scenario=="archived_shared":next(r for r in ext["group_revisions"] if r["archived"])["shared"]=True
            elif scenario=="unknown_field":g["recipe"]["guessed"]=True
            elif scenario=="wrong_version":doc["version"]=4
            elif scenario=="selection_history":
                v2=next(r for r in ext["selection_revisions"] if r["version"]==2)
                ext["selection_revisions"]=[r for r in ext["selection_revisions"] if not (r["selection"]==v2["selection"] and r["version"]==1)]
            else:next(r for r in ext["group_revisions"] if r["archived"])["version"]=7
            self.assertEqual(self.restore(doc).status_code,400,scenario)
            self.assertEqual(Workspace.objects.count(),1)
        with patch("families.archive_r5.restore",side_effect=IntegrityError("Fictional late failure")):
            self.assertEqual(self.restore(original).status_code,400)
        self.assertEqual(Workspace.objects.count(),1)
        self.assertEqual(self.restore(original).status_code,302)
