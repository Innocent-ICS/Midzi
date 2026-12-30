"""Portable v7: stable place identities, private evidence and every reviewed revision."""
import uuid
from collections import defaultdict
from bisect import bisect_right
from .models import PlaceRecord,PlaceRevision
from .archives import require,keys,string,integer,boolean,moment,rows,unique_map,reference,iso,set_times,canonical,MAX_HISTORY,MAX_RECORDS,MAX_BYTES,ArchiveError
from .place_policy import normalize_place,FIELDS,KINDS

REVISION_FIELDS=tuple(sorted(FIELDS))


def export(workspace,pm):
    people={str(p):v for p,v in pm.items()}
    identities={};out={"places":[],"place_revisions":[]};size=0
    def add(section,row):
        nonlocal size
        size+=len(canonical(row));require(size<=MAX_BYTES,"Place evidence exceeds archive limits.")
        out[section].append(row)
    for place in PlaceRecord.objects.filter(person__workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        require(len(out["places"])<MAX_RECORDS,"Too many place identities.")
        identities[place.pk]=str(place.logical_id)
        add("places",{"id":str(place.logical_id),"person":people[str(place.person_id)],"kind":place.kind})
    for r in PlaceRevision.objects.filter(place__person__workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_HISTORY+1].iterator(chunk_size=128):
        require(len(out["place_revisions"])<MAX_HISTORY,"Too many place revisions.")
        add("place_revisions",{"id":str(r.logical_id),"place":identities[r.place_id],"version":r.version,
            **{key:getattr(r,key) for key in REVISION_FIELDS},"archived":r.archived,"actor":r.actor_label,"created_at":iso(r.created_at)})
    return out


def validate(extension,people):
    keys(extension,"places place_revisions")
    places=unique_map(rows(extension["places"],MAX_RECORDS))
    revisions=unique_map(rows(extension["place_revisions"],MAX_HISTORY))
    require(bool(places) and bool(revisions),"Empty reviewed place history.")
    for p in places.values():
        keys(p,"id person kind");reference(p["person"],people);require(p["kind"] in dict(KINDS),"Unknown place purpose.")
    histories=defaultdict(list)
    for r in revisions.values():
        keys(r,"id place version archived actor created_at "+" ".join(REVISION_FIELDS));reference(r["place"],places)
        integer(r["version"]);boolean(r["archived"]);string(r["actor"],254,False);moment(r["created_at"])
        histories[r["place"]].append(r)
    require(set(histories)==set(places),"A place identity has no reviewed evidence.")
    profile_times={}
    for ident,history in histories.items():
        place=places[ident];kind=place["kind"];person=people[place["person"]]
        # Keep the actual accepted profile state at review, not only today's
        # status. A later correction must not invalidate historical evidence.
        if place["person"] not in profile_times:
            timeline=sorted(((moment(p["approved_at"]),p["number"],p["status"]) for p in person["revisions"]))
            profile_times[place["person"]]=([p[0] for p in timeline],timeline)
        dates,profiles=profile_times[place["person"]]
        history.sort(key=lambda r:r["version"])
        previous=None;last_time=None
        for v,r in enumerate(history,1):
            integer(r["version"],v,v);when=moment(r["created_at"])
            require(last_time is None or when>=last_time,"Place review history is out of order.")
            require(previous is None or not previous["archived"],"Archived place cannot silently reactivate.")
            index=bisect_right(dates,when)-1
            require(index>=0,"Place review predates its person record.")
            raw={key:r[key] for key in REVISION_FIELDS}
            if r["archived"]:
                require(previous is not None,"An archive must retain the prior place.")
                require(all(r[key]==previous[key] for key in REVISION_FIELDS if key!="source"),"Archival revision cannot change accepted place evidence.")
                # Archive may resolve a death/burial after status correction.
                status="deceased" if kind in ("death","burial") else profiles[index][2]
            else:status=profiles[index][2]
            try:require(normalize_place(kind,status,raw)==raw,"Place evidence is not canonical.")
            except (ValueError,TypeError) as exc:raise ArchiveError("Invalid reviewed place evidence.") from exc
            previous=r;last_time=when


def restore(extension,pm,actor):
    places=[PlaceRecord(logical_id=r["id"],person=pm[r["person"]],kind=r["kind"]) for r in extension["places"]]
    PlaceRecord.objects.bulk_create(places,batch_size=300)
    mapping={str(place.logical_id):place for place in places}
    data=extension["place_revisions"]
    revisions=[PlaceRevision(logical_id=r["id"],place=mapping[r["place"]],version=r["version"],archived=r["archived"],
        actor=actor,origin_actor=r["actor"],operation=uuid.uuid4(),**{key:r[key] for key in REVISION_FIELDS}) for r in data]
    PlaceRevision.objects.bulk_create(revisions,batch_size=300)
    set_times(PlaceRevision,revisions,data,["created_at"])
