"""Fictional published examples in Playwright's disposable browser database only."""
import json,os,sys,uuid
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
from families.models import Membership,Person,ProfileRevision,Relationship,Workspace,PersonDescriptorRevision,RecognitionType,RecognitionRevision
f=json.loads((root/"specs/examples/family.json").read_text())
with transaction.atomic():
    suffix=str(uuid.uuid4())[:10];email=f"vocab-relative-{suffix}@example.test"
    owner_email=f"vocab-owner-{suffix}@example.test"
    owner=get_user_model().objects.create_user(owner_email,password=os.environ["MIDZI_FIXTURE_PASSWORD"])
    member=get_user_model().objects.create_user(email,password=os.environ["MIDZI_FIXTURE_PASSWORD"])
    w=Workspace.objects.create(name="Fictional family vocabulary")
    Membership.objects.create(workspace=w,account=owner,role="steward")
    Membership.objects.create(workspace=w,account=member,role="relative")
    people={}
    for key,item in f["people"].items():
        p=Person.objects.create(workspace=w,operation=uuid.uuid4());people[key]=p
        ProfileRevision.objects.create(person=p,number=1,author=owner,name=item["name"])
        if item.get("sex"):
            PersonDescriptorRevision.objects.create(person=p,version=1,value=item["sex"],shared=True,source="Private fictional reported descriptor",actor=owner,operation=uuid.uuid4())
    for e in f["parents"]:
        Relationship.objects.create(workspace=w,from_person=people[e["parent"]],to_person=people[e["child"]],kind="parentage",basis=e["basis"],parent_role=e.get("role","unspecified"),basis_shared=True,role_shared=True,shared=True,extended=True,recorded_by=owner,source="Private fictional relationship")
    for e in f["recognized"]:
        a,b=sorted([people[e["a"]],people[e["b"]]],key=lambda p:p.pk)
        rel=Relationship.objects.create(workspace=w,from_person=a,to_person=b,kind="recognized",shared=True,extended=True,recorded_by=owner,recognized_label="Fictional recognized term",recognition_scope="Fictional scope",source="Private fictional recognition")
        typ=RecognitionType.objects.create(workspace=w,name="Extended sibling",normalized_name="extended sibling")
        RecognitionRevision.objects.create(relationship=rel,recognition_type=typ,shared=True,source="Private fictional type",version=1,operation=uuid.uuid4(),actor=owner)
print(json.dumps({"email":email,"owner_email":owner_email,"workspace":w.get_absolute_url(),"focus":str(people["tariro"].pk),"people":{k:str(v.pk) for k,v in people.items()},"recognition":str(typ.logical_id),"recognized_link":str(rel.pk)}))
