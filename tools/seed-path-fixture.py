"""Fictional path exercise, restricted to Playwright's disposable DB."""
import json,os,sys,uuid
from pathlib import Path
root=Path(__file__).resolve().parent.parent
test_id=str(uuid.UUID(os.environ["MIDZI_TEST_ID"]))
db=(root/".uv-cache"/("browser-"+test_id+".sqlite3")).resolve()
if not db.is_file() or db.parent != (root/".uv-cache").resolve():raise RuntimeError("Playwright disposable database missing")
os.environ.update(MIDZI_DB=str(db),MIDZI_ENV="local",DJANGO_SETTINGS_MODULE="midzi.settings")
sys.path.insert(0,str(root))
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from families.models import Membership,Person,ProfileRevision,Relationship,Workspace
with transaction.atomic():
    suffix=str(uuid.uuid4())[:10]
    email=f"paths-relative-{suffix}@example.test"
    owner=get_user_model().objects.create_user(f"paths-owner-{suffix}@example.test")
    relative=get_user_model().objects.create_user(email,password=os.environ["MIDZI_FIXTURE_PASSWORD"])
    ws=Workspace.objects.create(name="Fictional connections")
    Membership.objects.create(workspace=ws,account=owner,role="steward")
    Membership.objects.create(workspace=ws,account=relative,role="relative")
    people={}
    for name in ("Tariro","Rudo","Simba","Joram","Chipo","Island","Hidden bridge"):
        p=Person.objects.create(workspace=ws,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=p,number=1,author=owner,name=name)
        people[name]=p
    def edge(a,b,kind="parentage",**kw):
        return Relationship.objects.create(workspace=ws,from_person=people[a],to_person=people[b],
            kind=kind,source="Fictional private provenance",extended=True,recorded_by=owner,**{"shared":True,**kw})
    edge("Rudo","Tariro",basis="birth",basis_shared=True)
    edge("Rudo","Simba","partnership",union_kind="marriage")
    edge("Joram","Simba",basis="adoptive",basis_shared=True)
    edge("Chipo","Tariro");edge("Joram","Chipo")
    edge("Simba","Hidden bridge",shared=False);edge("Hidden bridge","Island",shared=False)
print(json.dumps({"email":email,"workspace":ws.get_absolute_url(),"people":{k:str(v.pk) for k,v in people.items()}}))
