"""Synthetic public area points and an unmapped locality, disposable browser DB only."""
import runpy,json,uuid
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name("seed-history-fixture.py")))
from django.db import transaction
from families.models import PlaceRecord,PlaceRevision
from families.relationship_timing import empty_date
with transaction.atomic():
    for key,kind,area,lat,lon,year,end in (("aunt","residence","Harare","-17.8","31.0",1980,1990),
        ("child","residence","Harare","-17.8","31.0",1980,1999),("parent","move","Historic locality",None,None,1982,None),
        ("partner","memorial","Johannesburg","-26.2","28.0",1992,None)):
        p=PlaceRecord.objects.create(person=f["people"][key],kind=kind)
        PlaceRevision.objects.create(place=p,version=1,operation=uuid.uuid4(),actor=f["owner"],
            original="Fictional private address",private_lat="-17.825165",private_lon="31.033510",
            start={**empty_date(),"precision":"year","low":year},end={**empty_date(),"precision":"year","low":end} if end else empty_date(),
            end_state="ended" if end else "unknown",precision="area",country="Zimbabwe" if area!="Johannesburg" else "South Africa",
            area=area,public_lat=lat,public_lon=lon,confirmed_area=lat is not None,source="Fictional private source")
print(json.dumps({"email":f["email"],"workspace":f["w"].get_absolute_url(),"focus":str(f["people"]["child"].pk)}))
