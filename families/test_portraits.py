"""AC-204: synthetic portrait proposals, review and stable fallback."""
import io
import uuid
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client,TestCase
from .models import Membership,Person,ProfileRevision,Workspace

def still(colour="green"):
    buffer=io.BytesIO()
    Image.new("RGB",(96,128),colour).save(buffer,format="JPEG",comment=b"synthetic private metadata")
    return SimpleUploadedFile("fictional.jpg",buffer.getvalue(),content_type="image/jpeg")

class PortraitTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("portrait-owner@example.test")
        self.writer=get_user_model().objects.create_user("portrait-writer@example.test")
        self.reader=get_user_model().objects.create_user("portrait-reader@example.test")
        self.w=Workspace.objects.create(name="Fictional portraits")
        for account,role in [(self.owner,"steward"),(self.writer,"relative"),(self.reader,"relative")]:
            Membership.objects.create(workspace=self.w,account=account,role=role)
        self.client.force_login(self.owner); self.relative=Client();self.relative.force_login(self.writer)
        self.other=Client();self.other.force_login(self.reader)
        self.p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=self.p,number=1,author=self.owner,name="Rudo")
        self.base=self.p.get_absolute_url()+"portraits/"

    def submit(self,colour="green"):
        res=self.relative.post(self.base+"new/",{"image":still(colour),"source":"Private fictional portrait source","operation":uuid.uuid4()})
        self.assertEqual(res.status_code,302,res.content[:400])
        return res.url

    def approve(self,url):
        return self.client.post(url+"review/",{"action":"approve","reason":"Reviewed portrait"})

    def test_and_replace_remove_portrait(self):
        from .models import PortraitAsset,PortraitDecision
        url=self.submit()
        asset=PortraitAsset.objects.get()
        media=self.p.get_absolute_url()+f"portrait/{asset.pk}/"
        self.assertEqual(self.other.get(url).status_code,404)
        self.assertEqual(self.other.get(media).status_code,404)
        self.assertEqual(self.client.get(url+"image/").status_code,200)
        self.assertEqual(self.approve(url).status_code,302)
        self.assertEqual(self.approve(url).status_code,302)
        self.assertEqual(PortraitDecision.objects.count(),1)
        image=self.other.get(media)
        self.assertEqual(image.status_code,200)
        self.assertEqual(image["Content-Type"],"image/jpeg")
        self.assertIn("no-store",image["Cache-Control"])
        self.assertNotIn(b"synthetic private metadata",image.content)
        self.assertEqual(Image.open(io.BytesIO(image.content)).size,(96,96))
        for path in (self.p.get_absolute_url(),self.w.get_absolute_url()+"directory/",self.w.get_absolute_url()+"tree/"):
            res=self.other.get(path)
            self.assertContains(res,media)
            self.assertNotContains(res,"Private fictional portrait source")
        second=self.submit("blue")
        self.assertEqual(self.approve(second).status_code,302)
        self.assertEqual(self.other.get(media).status_code,404)
        replacement=PortraitAsset.objects.latest("created_at")
        replacement_media=self.p.get_absolute_url()+f"portrait/{replacement.pk}/"
        self.assertEqual(self.other.get(replacement_media).status_code,200)
        remove=self.client.get(self.base+"remove/")
        self.assertEqual(remove.status_code,200)
        self.assertEqual(self.client.post(self.base+"remove/",{"version":2,"reason":"Remove portrait"}).status_code,302)
        self.assertEqual(self.other.get(replacement_media).status_code,404)
        self.assertNotContains(self.other.get(self.p.get_absolute_url()),replacement_media)
        self.assertEqual(PortraitAsset.objects.count(),2)
        self.assertContains(self.other.get(self.p.get_absolute_url()),"R")
        archive=self.client.post(self.w.get_absolute_url()+"backup/",{"action":"download"})
        self.assertEqual(archive.status_code,200)
        import json
        doc=json.loads(archive.content)
        self.assertEqual(doc["version"],2)
        self.assertEqual(len(doc["payload"]["r2"]["portraits"][0]["assets"]),2)
        self.assertIsNone(doc["payload"]["r2"]["portraits"][0]["decisions"][-1]["portrait"])

    def test_invalid_stale_and_revoked(self):
        bad=SimpleUploadedFile("x.jpg",b"<svg>not a portrait</svg>",content_type="image/jpeg")
        self.assertEqual(self.relative.post(self.base+"new/",{"image":bad,"operation":uuid.uuid4()}).status_code,400)
        first=self.submit()
        second=self.submit("blue")
        self.assertEqual(self.approve(first).status_code,302)
        self.assertEqual(self.approve(second).status_code,409)
        self.assertEqual(self.relative.post(first+"review/",{"action":"approve","reason":"No"}).status_code,404)
        Membership.objects.filter(workspace=self.w,account=self.reader).update(active=False)
        from .models import PortraitAsset
        asset=PortraitAsset.objects.first()
        self.assertEqual(self.other.get(self.p.get_absolute_url()+f"portrait/{asset.pk}/").status_code,404)

    def test_corrupt_or_archived_portrait_is_not_served(self):
        from django.utils import timezone
        from .models import PortraitAsset
        url=self.submit()
        self.assertEqual(self.approve(url).status_code,302)
        asset=PortraitAsset.objects.get()
        media=self.p.get_absolute_url()+f"portrait/{asset.pk}/"
        PortraitAsset.objects.filter(pk=asset.pk).update(image=b"synthetic damage")
        self.assertEqual(self.other.get(media).status_code,404)
        page=self.other.get(self.p.get_absolute_url())
        self.assertContains(page,'class="avatar"')
        self.assertContains(page,"Rudo")
        self.p.archived_at=timezone.now();self.p.save(update_fields=["archived_at"])
        self.assertEqual(self.other.get(media).status_code,404)
