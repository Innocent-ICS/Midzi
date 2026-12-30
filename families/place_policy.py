"""Typed place records. Privacy is a separate explicit projection, never geocoding."""
import re
from decimal import Decimal,InvalidOperation
from datetime import date
from .relationship_timing import validate_date,validate_interval,evidence
from .temporal import occurred,interval_at

KINDS=(("residence","Residence"),("move","Move"),("death","Death place"),("burial","Burial place"),("memorial","Memorial"))
PRECISIONS=(("private","Stewards only"),("country","Country only"),("area","Broad area"))
FIELDS={"original","private_lat","private_lon","start","end","end_state","source","precision","country","area","public_lat","public_lon","confirmed_area"}

def string(value,limit,*,required=False):
    if type(value) is not str or len(value)>limit or "\x00" in value or (required and not value.strip()):
        raise ValueError("Enter permitted place information.")
    return value.strip()

def coordinate(value,limit,places):
    if value is None or value=="":return None
    if type(value) is not str or len(value)>16 or not re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{1,"+str(places)+r"})?",value):
        raise ValueError("Enter a valid latitude or longitude.")
    try:number=Decimal(value)
    except InvalidOperation as exc:raise ValueError("Enter a valid coordinate.") from exc
    if abs(number)>limit:raise ValueError("Coordinate is out of range.")
    return format(number if number else abs(number),"f")

def pair(lat,lon,places):
    a,b=coordinate(lat,90,places),coordinate(lon,180,places)
    if (a is None)!=(b is None):raise ValueError("Enter both coordinates, or leave both blank.")
    return a,b

def normalize_place(kind,status,raw):
    if kind not in dict(KINDS) or type(raw) is not dict or set(raw)!=FIELDS:
        raise ValueError("Choose a valid place purpose and evidence.")
    if kind in ("death","burial") and status!="deceased":
        raise ValueError("Confirm that the person is deceased before recording a death or burial place.")
    original=string(raw["original"],300,required=True);source=string(raw["source"],500,required=True)
    start=validate_date(raw["start"]);end=validate_date(raw["end"]);state=raw["end_state"]
    validate_interval(start,end,state,interval=kind=="residence")
    for field in (start,end):
        string(field["wording"],300)
        if field["low"] and field["low"]>date.today().year:
            raise ValueError("Record observed places, not future plans.")
        if field["day"] and date.fromisoformat(field["day"])>date.today():
            raise ValueError("Record observed places, not future plans.")
    lat,lon=pair(raw["private_lat"],raw["private_lon"],6)
    precision=raw["precision"];country=string(raw["country"],100);area=string(raw["area"],150)
    a,b=pair(raw["public_lat"],raw["public_lon"],1)
    confirmed=raw["confirmed_area"]
    if precision not in dict(PRECISIONS) or type(confirmed) is not bool:raise ValueError("Choose the permitted sharing precision.")
    if precision=="private":
        if country or area or a is not None or confirmed:raise ValueError("Private places must not contain a shared location.")
    elif precision=="country":
        if not country or area or a is not None or confirmed:raise ValueError("Country sharing includes only a country name.")
    else:
        if not country or not area:raise ValueError("Enter a country and broad area separately.")
        if a is not None:
            if not confirmed:raise ValueError("Confirm that the public coordinates represent a broad area, not a private address or grave.")
            if lat is not None and Decimal(lat)==Decimal(a) and Decimal(lon)==Decimal(b):
                raise ValueError("A public area point cannot copy the private coordinates.")
        elif confirmed:raise ValueError("Confirm the broad point only when one is supplied.")
    return {**raw,"original":original,"source":source,"private_lat":lat,"private_lon":lon,"start":start,"end":end,
            "country":country,"area":area,"public_lat":a,"public_lon":b}

def place_at(kind,year,start,end,state):
    if kind=="residence":return interval_at(year,evidence(start),evidence(end),state)
    return occurred(year,evidence(start))
