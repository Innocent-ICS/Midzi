"""Portable v6: every reviewed effective-date account, including private/archived history."""
import uuid
from collections import defaultdict
from .models import RelationshipTimingRevision
from .archives import require,keys,string,integer,boolean,moment,rows,unique_map,reference,iso,set_times,canonical,MAX_HISTORY,MAX_BYTES
from .relationship_timing import validate_date,empty_date,validate_interval


def export(workspace,links):
    lm={link.pk:str(link.logical_id) for link in links}
    result=[];size=0
    records=RelationshipTimingRevision.objects.filter(relationship__workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_HISTORY+1]
    for r in records.iterator(chunk_size=128):
        row={"id":str(r.logical_id),"relationship":lm[r.relationship_id],"version":r.version,
             "start":r.start,"end":r.end,"end_state":r.end_state,"shared":r.shared,
             "source":r.source,"actor":r.actor_label,"created_at":iso(r.created_at)}
        size+=len(canonical(row))
        require(len(result)<MAX_HISTORY and size<=MAX_BYTES,"Effective-date history exceeds archive limits.")
        result.append(row)
    return {"timing_revisions":result}


def validate(extension,links):
    keys(extension,"timing_revisions")
    records=unique_map(rows(extension["timing_revisions"],MAX_HISTORY))
    require(bool(records),"Empty effective-date history.")
    histories=defaultdict(list)
    for row in records.values():
        keys(row,"id relationship version start end end_state shared source actor created_at")
        reference(row["relationship"],links);link=links[row["relationship"]]
        integer(row["version"]);boolean(row["shared"])
        string(row["source"],500,False);string(row["actor"],254,False)
        require(moment(row["created_at"])>=moment(link["created_at"]),"Timing account predates its recorded relationship.")
        require(link["kind"] in ("care","partnership","recognized") or (link["kind"]=="parentage" and link["basis"]!="birth"),
                "This relationship cannot have an effective-date account.")
        require(not row["shared"] or link["shared"],"A private link cannot share effective dates.")
        try:
            start=validate_date(row["start"]);end=validate_date(row["end"])
            string(start["wording"],300);string(end["wording"],300)
            validate_interval(start,end,row["end_state"],interval=link["kind"] in ("care","partnership"))
        except (TypeError,ValueError) as exc:
            from .archives import ArchiveError
            raise ArchiveError("Invalid reviewed effective-date account.") from exc
        histories[row["relationship"]].append(row)
    for history in histories.values():
        history.sort(key=lambda r:r["version"])
        previous=None
        for version,row in enumerate(history,1):
            integer(row["version"],version,version)
            when=moment(row["created_at"])
            require(previous is None or when>=previous,"Effective-date history is out of order.")
            previous=when


def restore(extension,lm,actor):
    data=extension["timing_revisions"]
    records=[RelationshipTimingRevision(relationship=lm[r["relationship"]],logical_id=r["id"],version=r["version"],
              start=r["start"],end=r["end"],end_state=r["end_state"],shared=r["shared"],source=r["source"],
              actor=actor,origin_actor=r["actor"],operation=uuid.uuid4()) for r in data]
    RelationshipTimingRevision.objects.bulk_create(records,batch_size=300)
    set_times(RelationshipTimingRevision,records,data,["created_at"])
