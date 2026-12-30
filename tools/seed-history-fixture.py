"""Synthetic year-boundary example in the disposable Playwright database only."""
import json,os,sys,uuid
from pathlib import Path
root=Path(__file__).resolve().parent.parent
test_id=str(uuid.UUID(os.environ["MIDZI_TEST_ID"]))
db=(root/".uv-cache"/("browser-"+test_id+".sqlite3")).resolve()
if not db.is_file() or db.parent!=(root/".uv-cache").resolve():raise RuntimeError("Disposable browser database required")
os.environ.update(MIDZI_DB=str(db),MIDZI_ENV="local",DJANGO_SETTINGS_MODULE="midzi.settings")
sys.path.insert(0,str(root))
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from families.models import Membership,Workspace,Person,ProfileRevision,Relationship,RelationshipTimingRevision,HeadDesignation
with transaction.atomic():
    suffix=str(uuid.uuid4())[:10];email=f"history-reader-{suffix}@example.test"
    owner=get_user_model().objects.create_user(username=f"history-owner-{suffix}@example.test")
    relative=get_user_model().objects.create_user(username=email,password=os.environ["MIDZI_FIXTURE_PASSWORD"])
    w=Workspace.objects.create(name="Fictional history")
    Membership.objects.create(workspace=w,account=owner,role="steward")
    Membership.objects.create(workspace=w,account=relative,role="relative")
    people={}
    for key,name,birth,death in (("child","Tariro",1980,2001),("aunt","Rudo",1950,2020),("parent","Farai",1951,2020),("partner","Chipo",1955,2020)):
        p=Person.objects.create(workspace=w,operation=uuid.uuid4());people[key]=p
        ProfileRevision.objects.create(person=p,number=1,author=owner,name=name,status="deceased",birth_year=birth,death_year=death)
    def edge(a,b,kind,**kw):
        return Relationship.objects.create(workspace=w,from_person=people[a],to_person=people[b],kind=kind,shared=True,extended=True,recorded_by=owner,source="Fictional private evidence",**kw)
    care=edge("aunt","child","care",period_key="care:informal:1980:1990:ended",care_kind="informal",start_year=1980,end_year=1990,end_state="ended",period_shared=True)
    adoption=edge("parent","child","parentage",basis="adoptive",basis_shared=True)
    union=edge("aunt","partner","partnership",union_kind="marriage",period_key="union:1980:?:unknown",start_year=1980,period_shared=True)
    def timing(link,start,end,state):
        RelationshipTimingRevision.objects.create(relationship=link,operation=uuid.uuid4(),version=1,start=start,end=end,end_state=state,source="Fictional private timing",actor=owner,shared=True)
    def date_value(p,low=None,high=None):
        return {"precision":p,"low":low,"high":high,"day":None,"wording":"Fictional account"}
    timing(adoption,date_value("year",1990),{**date_value("unknown"),"wording":""},"unknown")
    timing(union,date_value("year",1980),date_value("range",1988,1992),"ended")
    for person,start,end in ((people["aunt"],1970,1990),(people["parent"],1990,2020)):
        HeadDesignation.objects.create(workspace=w,person=person,start_year=start,end_year=end,shared=True,source="Fictional designation",recorded_by=owner,operation=uuid.uuid4())
print(json.dumps({"email":email,"workspace":w.get_absolute_url(),"focus":str(people["child"].pk),"aunt":str(people["aunt"].pk),"adoption":str(adoption.pk),"care":str(care.pk),"union":str(union.pk)}))
