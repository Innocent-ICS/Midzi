"""Fictional life occurrences in the disposable browser database."""
import runpy,uuid,json
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name("seed-history-fixture.py")))
from django.db import transaction
from families.models import LifeEvent,LifeClaim,LifeDecision
with transaction.atomic():
    child=f["people"]["child"];owner=f["owner"]
    ids={}
    for kind,precision,low,high,shared in (("move","approximate",1987,None,True),("education","year",1993,None,True),("work","range",1987,1991,True),("other","year",1982,None,False)):
        e=LifeEvent.objects.create(person=child,kind=kind)
        c=LifeClaim.objects.create(event=e,precision=precision,start_year=low,end_year=high,wording="Private fictional account",source="Private fictional register",author=owner)
        LifeDecision.objects.create(event=e,preferred=c,version=1,shared=shared,actor=owner,reason="Private fictional reason",operation=uuid.uuid4())
        ids[kind]=str(e.pk)
print(json.dumps({"email":f["email"],"workspace":f["w"].get_absolute_url(),"focus":str(child.pk),"events":ids}))
