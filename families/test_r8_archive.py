"""Portable v7: private place histories roundtrip without account or visibility leaks."""
import hashlib,uuid
from copy import deepcopy
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from . import test_r8_place_views as v
from .models import PlaceRecord,PlaceRevision,ProfileRevision,Workspace,Membership
from .archives import canonical

class PlaceArchiveTests(TestCase):
    setUp=v.PlaceViewTests.setUp
    confirm=v.PlaceViewTests.confirm
    form=v.PlaceViewTests.form

    def fixture_archive(self):
        p=self.people[0]
        ProfileRevision.objects.filter(person=p).update(status="deceased",birth_year=1940,death_year=2000)
        self.confirm(self.form(p,"burial",area="Mutare").url)
        place=PlaceRecord.objects.get()
        detail=p.get_absolute_url()+f"places/{place.pk}/"
        self.confirm(self.client.post(detail+"edit/",{"kind":"burial","original":"Corrected fictional grave",
            "start_precision":"year","start_low":2000,"precision":"area","country":"Zimbabwe","area":"Mutare","source":"Fictional corrected account"}).url)
        # The later profile correction does not erase or falsify reviewed history.
        ProfileRevision.objects.create(person=p,number=2,author=self.owner,name="Aunt",status="unknown")
        self.confirm(self.client.post(detail+"archive/",{"reason":"Fictional archived correction"}).url)
        r=self.client.post(self.base+"backup/",{"action":"download"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["version"],7)
        return place,r.json()

    def restore(self,doc):
        return self.relative.post("/restore/",{"operation":uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",canonical(doc),content_type="application/json")})

    def test_version7_roundtrip_all_accepted_revisions(self):
        original,doc=self.fixture_archive()
        restored=self.restore(doc);self.assertEqual(restored.status_code,302)
        copy=Workspace.objects.exclude(pk=self.w.pk).get()
        self.assertEqual(Membership.objects.filter(workspace=copy).count(),1)
        self.assertEqual(Membership.objects.get(workspace=copy).account,self.reader)
        place=PlaceRecord.objects.get(person__workspace=copy,logical_id=original.logical_id)
        self.assertNotEqual(place.pk,original.pk)
        rows=list(place.revisions.order_by("version"))
        self.assertEqual([r.version for r in rows],[1,2,3])
        self.assertEqual(rows[0].private_lat,"-17.825165")
        self.assertEqual(rows[0].start["day"],"1970-03-07")
        self.assertEqual(rows[1].source,"Fictional corrected account")
        self.assertEqual(rows[2].archived,True)
        self.assertEqual(rows[0].actor,self.reader)
        self.assertEqual(rows[0].actor_label,self.owner.username)
        self.assertFalse(set(place.revisions.values_list("operation",flat=True))&set(original.revisions.values_list("operation",flat=True)))
        backup=self.relative.post(restored.url+"backup/",{"action":"download"})
        self.assertEqual(backup.status_code,200)
        self.assertEqual(backup.json()["payload"]["r7"],doc["payload"]["r7"])
        self.assertEqual(self.relative.get(restored.url+"map/").context["map_result"]["total"],0)
        self.assertEqual(self.client.get(restored.url+"map/").status_code,404)

    def test_invalid_version7_rejected_atomically(self):
        _,doc=self.fixture_archive()
        for field,value in (("version",9),("place",str(uuid.uuid4())),("public_lat","-17.825165"),
            ("actor",""),("created_at","bad"),("original","Changed archived evidence"),("archived",False)):
            with self.subTest(field=field):
                changed=deepcopy(doc)
                row=next(r for r in changed["payload"]["r7"]["place_revisions"] if r["version"]==3)
                row[field]=value
                changed["sha256"]=hashlib.sha256(canonical(changed["payload"])).hexdigest()
                self.assertEqual(self.restore(changed).status_code,400)
                self.assertEqual(Workspace.objects.count(),1)
                self.assertEqual(PlaceRevision.objects.count(),3)
