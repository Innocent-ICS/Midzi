"""R7 accepted date history must be portable, with no copied access grants."""
from copy import deepcopy
import hashlib,json,uuid
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from . import test_r7_timing as t
from .models import Relationship,RelationshipTimingRevision,Workspace,Membership
from .archives import canonical

class TimingArchiveTests(TestCase):
    setUp=t.TimingTests.setUp
    make=t.TimingTests.make
    prepare=t.TimingTests.prepare
    confirm=t.TimingTests.confirm
    draft=t.TimingTests.draft

    def archive(self):
        url=self.make("union",union_kind="marriage",start_year=1960,end_state="unknown",period_shared="on")
        self.confirm(self.draft(url,start_precision="day",start_low="",start_day="1961-05-17",end_state="ongoing").url)
        self.confirm(self.draft(url,start_precision="range",start_low=1960,start_high=1962,end_state="ended",end_precision="approximate",end_low=1975,shared="").url)
        original=Relationship.objects.get()
        # Archive the link, without discarding historical timing evidence.
        self.confirm(self.client.post(self.base+f"manage/unlink/{original.pk}/",{"reason":"Fictional disputed relationship"}).url)
        response=self.client.post(self.base+"backup/",{"action":"download"})
        self.assertEqual(response.status_code,200)
        doc=response.json()
        self.assertEqual(doc["version"],6)
        return original,doc

    def restore(self,doc):
        return self.client.post("/restore/",{"operation":uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",canonical(doc),content_type="application/json")})

    def test_roundtrip_keeps_all_timing_versions_and_original_attribution(self):
        original,doc=self.archive()
        restored=self.restore(doc);self.assertEqual(restored.status_code,302)
        copy=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(Membership.objects.filter(workspace=copy).count(),1)
        link=Relationship.objects.get(workspace=copy,logical_id=original.logical_id)
        self.assertNotEqual(link.pk,original.pk)
        self.assertIsNotNone(link.archived_at)
        rows=list(link.timing_revisions.order_by("version"))
        self.assertEqual([r.version for r in rows],[1,2])
        self.assertEqual([r.shared for r in rows],[True,False])
        self.assertEqual(rows[0].start["day"],"1961-05-17")
        self.assertEqual(rows[1].end["precision"],"approximate")
        self.assertEqual(rows[0].actor_label,self.owner.username)
        self.assertEqual(set(link.timing_revisions.values_list("logical_id",flat=True)),set(original.timing_revisions.values_list("logical_id",flat=True)))
        self.assertFalse(set(link.timing_revisions.values_list("operation",flat=True))&set(original.timing_revisions.values_list("operation",flat=True)))
        response=self.client.post(restored.url+"backup/",{"action":"download"})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["payload"]["r6"],doc["payload"]["r6"])

    def test_invalid_archive_never_partially_restores(self):
        _,original=self.archive()
        for field,value in (("version",3),("relationship",str(uuid.uuid4())),("shared","true"),
            ("start",{"precision":"day","low":1960,"high":None,"day":"1961-05-17","wording":""}),
            ("end_state","ongoing"),("actor",""),("source",""),("created_at","not-a-time")):
            with self.subTest(field=field):
                doc=deepcopy(original)
                row=next(r for r in doc["payload"]["r6"]["timing_revisions"] if r["version"]==2)
                row[field]=value
                doc["sha256"]=hashlib.sha256(canonical(doc["payload"])).hexdigest()
                self.assertEqual(self.restore(doc).status_code,400)
                self.assertEqual(Workspace.objects.count(),1)
                self.assertEqual(RelationshipTimingRevision.objects.count(),2)
