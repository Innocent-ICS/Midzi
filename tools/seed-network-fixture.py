"""Fictional network and portrait only in the disposable Playwright database."""
import hashlib,io,json,os,sys,uuid
from pathlib import Path
root=Path(__file__).resolve().parent.parent
test_id=str(uuid.UUID(os.environ["MIDZI_TEST_ID"]))
db=(root/".uv-cache"/("browser-"+test_id+".sqlite3")).resolve()
if not db.is_file() or db.parent!=(root/".uv-cache").resolve():raise RuntimeError("Playwright disposable database missing")
os.environ.update(MIDZI_DB=str(db),MIDZI_ENV="local",DJANGO_SETTINGS_MODULE="midzi.settings")
sys.path.insert(0,str(root))
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from PIL import Image,ImageDraw
from families.models import Membership,Workspace,Person,ProfileRevision,Relationship,PortraitAsset,PortraitDecision
with transaction.atomic():
    suffix=str(uuid.uuid4())[:10];email=f"network-relative-{suffix}@example.test"
    owner=get_user_model().objects.create_user(username=f"network-owner-{suffix}@example.test")
    member=get_user_model().objects.create_user(username=email,password=os.environ["MIDZI_FIXTURE_PASSWORD"])
    w=Workspace.objects.create(name="Fictional family network")
    Membership.objects.create(workspace=w,account=owner,role="steward")
    Membership.objects.create(workspace=w,account=member,role="relative")
    people={}
    for key,name in (("focus","Tariro"),("a","Rudo"),("b","Farai"),("ancestor","Chipo"),("care","Simba"),("hidden","Private fictional relative")):
        p=Person.objects.create(workspace=w,operation=uuid.uuid4());people[key]=p
        ProfileRevision.objects.create(person=p,number=1,author=owner,name=name)
    def edge(a,b,kind,**kwargs):
        return Relationship.objects.create(workspace=w,from_person=people[a],to_person=people[b],kind=kind,source="Private fictional network source",extended=True,recorded_by=owner,**kwargs)
    for a,b in (("ancestor","a"),("ancestor","b"),("a","focus"),("b","focus")):
        edge(a,b,"parentage",basis="birth",basis_shared=True,shared=True)
    adopt=edge("a","focus","parentage",basis="adoptive",basis_shared=True,shared=True)
    care=edge("a","focus","care",care_kind="informal",period_key="care:informal:?:?:unknown",shared=True)
    recognized=edge("care","focus","recognized",recognized_label="Fictional kinship",recognition_scope="Fictional family",shared=True)
    hidden=edge("hidden","focus","parentage",basis="birth",shared=False)
    # Simple geometric synthetic portrait, no real person's likeness.
    im=Image.new("RGB",(96,96),"#d4e6d8");d=ImageDraw.Draw(im);d.ellipse((29,12,67,50),fill="#4a795d");d.rounded_rectangle((14,56,82,94),radius=18,fill="#4a795d")
    buf=io.BytesIO();im.save(buf,format="JPEG",quality=85);raw=buf.getvalue()
    portrait=PortraitAsset.objects.create(person=people["a"],author=owner,image=raw,sha256=hashlib.sha256(raw).hexdigest(),size=96,source="Fictional geometric portrait",
        status="approved",base_lifecycle=1,reviewer=owner,reviewed_at=timezone.now())
    PortraitDecision.objects.create(person=people["a"],portrait=portrait,version=1,actor=owner,reason="Fictional review")
print(json.dumps({"email":email,"workspace":w.get_absolute_url(),"focus":str(people["focus"].pk),"a":str(people["a"].pk),"ancestor":str(people["ancestor"].pk),
    "adopt":str(adopt.pk),"care":str(care.pk),"recognized":str(recognized.pk),"hidden":str(hidden.pk)}))
