"""One permission-filtered place projection for profiles, maps and lists."""
from collections import defaultdict
from datetime import date
from django.db.models import OuterRef,Subquery,Q,Case,When,Value,CharField
from .models import PlaceRevision,ProfileRevision
from .historical import _bounded,HistoryLimit,history_scope,snapshot
from .place_policy import KINDS,place_at,pair,string
from .temporal import DateEvidence,occurred,INCLUDED,EXCLUDED,UNCERTAIN
from .relationship_timing import label,evidence

MAX_PLACES=30000


def latest_rows(member,*,person_id=None,place_id=None,shared_only=False):
    latest=PlaceRevision.objects.filter(place_id=OuterRef("place_id")).order_by("-version").values("version")[:1]
    status=ProfileRevision.objects.filter(person_id=OuterRef("place__person_id")).order_by("-number").values("status")[:1]
    rows=PlaceRevision.objects.filter(place__person__workspace=member.workspace,place__person__archived_at__isnull=True,
        version=Subquery(latest)).annotate(person_status=Subquery(status)).exclude(person_status__isnull=True)
    if not member.active:return rows.none()
    if person_id is not None:rows=rows.filter(place__person_id=person_id)
    if place_id is not None:rows=rows.filter(place_id=place_id)
    if shared_only or not member.is_steward:
        rows=rows.filter(archived=False,precision__in=("country","area")).filter(
            Q(person_status="deceased")|~Q(place__kind__in=("death","burial")))
    return rows


def places_for(member,*,person_id=None,place_id=None,shared_only=False,include_archived=False):
    """Shared readers never select original location, precise coordinates, source or exact day."""
    if shared_only and member.is_steward:
        from .publications import shared_member
        member=shared_member(member)
    private=member.is_steward and not shared_only
    rows=latest_rows(member,person_id=person_id,place_id=place_id,shared_only=shared_only)
    if not include_archived or not private:rows=rows.filter(archived=False)
    rows=rows.annotate(
        allowed_area=Case(When(precision="area",then="area"),default=Value(""),output_field=CharField()),
        allowed_lat=Case(When(precision="area",confirmed_area=True,then="public_lat"),default=Value(None),output_field=CharField()),
        allowed_lon=Case(When(precision="area",confirmed_area=True,then="public_lon"),default=Value(None),output_field=CharField()))
    fields=["place_id","place__person_id","place__kind","person_status","version","archived","precision","country",
        "allowed_area","allowed_lat","allowed_lon","start__precision","start__low","start__high","end__precision","end__low","end__high","end_state"]
    if private:fields.append("original")
    scope=history_scope(member);year=scope.year if scope else date.today().year
    result=[]
    for r in _bounded(rows.values(*fields).order_by("place_id"),MAX_PLACES):
        kind=r["place__kind"];person=r["place__person_id"]
        start={k:r["start__"+k] for k in ("precision","low","high")}
        end={k:r["end__"+k] for k in ("precision","low","high")}
        started=occurred(year,evidence(start));active=place_at(kind,year,start,end,r["end_state"])
        if not private:
            if start["precision"]=="day":start["precision"]="year"
            if end["precision"]=="day":end["precision"]="year"
        if scope and (started==EXCLUDED or (started==UNCERTAIN and not scope.show_uncertain)):continue
        if scope:
            presence=snapshot(member).people.get(person)
            if presence and not presence.presence.visible(scope.show_uncertain):continue
        inconsistent=kind in ("death","burial") and r["person_status"]!="deceased"
        location=r["original"] if private else ", ".join(x for x in (r["allowed_area"],r["country"]) if x)
        shared_location=", ".join(x for x in (r["allowed_area"],r["country"]) if x) if r["precision"]!="private" else ""
        # Recheck stored public-only coordinates at the read boundary. Invalid
        # or unexpectedly precise points are unmapped, never rounded/disclosed.
        try:
            public_lat,public_lon=pair(r["allowed_lat"],r["allowed_lon"],1)
            if r["precision"]!="private":
                string(r["country"],100,required=True)
                if r["precision"]=="area":string(r["allowed_area"],150,required=True)
        except ValueError:
            public_lat=public_lon=None
            try:
                if r["precision"]!="private":
                    string(r["country"],100,required=True)
                    if r["precision"]=="area":string(r["allowed_area"],150,required=True)
            except ValueError:
                if not private:continue
                shared_location=""

        if kind=="residence":
            if active==INCLUDED:
                state="Active at selected year" if scope else "Current residence" if r["person_status"]=="living" else "Residence reported ongoing"
                if (scope and presence and presence.death==INCLUDED) or (not scope and r["person_status"]=="deceased"):
                    state="Residence end uncertain";active=UNCERTAIN
            elif started==INCLUDED and active==EXCLUDED:state="Historical residence"
            else:state="Residence timing uncertain"
            if scope and active==UNCERTAIN and not scope.show_uncertain:continue
        else:state="Date uncertain" if started==UNCERTAIN else "Recorded occurrence"
        result.append({"id":r["place_id"],"person_id":person,"kind":kind,"kind_label":dict(KINDS)[kind],"location":location,
            "shared_location":shared_location,"precision":r["precision"],"public_lat":public_lat,"public_lon":public_lon,
            "start":start,"end":end,"end_state":r["end_state"],"start_label":label(start),"end_label":label(end),
            "active":active.value,"started":started.value,"state":state,"inconsistent":inconsistent,"archived":r["archived"],
            "version":r["version"]})
    # A unique, definitely latest ended residence is only labelled last-known if
    # every earlier candidate has a definitely earlier end and no active/uncertain
    # residence prevents that claim. No events of other kinds enter this set.
    groups=defaultdict(list)
    for r in result:
        if r["kind"]=="residence" and not r["archived"]:groups[r["person_id"]].append(r)
    for records in groups.values():
        if scope and not scope.show_uncertain:continue
        if any(r["state"]!="Historical residence" or r["end"]["precision"] not in ("day","year","range") for r in records):continue
        candidate=max(records,key=lambda r:r["end"]["low"])
        other_end=max((r["end"]["high"] or r["end"]["low"] for r in records if r is not candidate),default=0)
        if candidate["end"]["low"]>other_end:candidate["state"]="Last known residence" if private else "Last shared residence"
    return sorted(result,key=lambda r:(r["kind"],r["start"]["low"] or 99999,r["location"].casefold(),str(r["id"])))
