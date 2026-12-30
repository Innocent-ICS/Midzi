"""R3 portable extension: reviewed link context and family-head history."""
import uuid
from collections import defaultdict
from datetime import date
from .models import Relationship,RelationshipContextRevision,HeadDesignation
from .archives import (require,keys,string,integer,optional_integer,boolean,ident,moment,rows,
                       unique_map,reference,iso,set_times,MAX_HISTORY,MAX_RECORDS,MAX_BYTES,UNION)

FIELDS=("period_key","start_year","end_year","end_state","period_shared","basis_shared","role_shared",
        "adoption_origin","care_kind","private_context","recognized_label","recognition_scope","public_context")
DEFAULTS={"period_key":"","start_year":None,"end_year":None,"end_state":"unknown","period_shared":False,
          "basis_shared":False,"role_shared":False,"adoption_origin":"","care_kind":"","private_context":"",
          "recognized_label":"","recognition_scope":"","public_context":""}
ADOPTION=("adoption_origin","basis_shared","private_context","public_context")
PERIOD=("union_kind","period_key","start_year","end_year","end_state","period_shared","private_context","public_context")
DISCLOSURE=("role_shared","basis_shared")

def actor_label(row,field,origin):
    actor=getattr(row,field)
    return getattr(row,origin) or (actor.get_username() if actor else None)

def fields(row,names):
    return {key:getattr(row,key) for key in names}

def export(workspace,pm,links):
    revisions=defaultdict(list);meta=[];heads=[];total=0;estimate=0
    def account(row):
        nonlocal total,estimate
        from .archives import canonical
        total+=1;estimate+=len(canonical(row))
        require(total<=MAX_HISTORY and estimate<=MAX_BYTES,"R3 history exceeds archive limits.")
        return row
    for rev in RelationshipContextRevision.objects.filter(relationship__workspace=workspace).select_related("actor").order_by("relationship_id","version")[:MAX_HISTORY+1].iterator(chunk_size=128):
        revisions[rev.relationship_id].append(account({"id":str(rev.logical_id),"version":rev.version,"before":rev.before,"after":rev.after,
            "source":rev.source,"actor":rev.actor_label,"created_at":iso(rev.created_at)}))
    for link in links:
        if not link.extended:
            require(link.proposal_id is not None and not revisions[link.pk] and fields(link,FIELDS)==DEFAULTS and not link.recorded_by_id and not link.origin_recorded_by,
                    "A legacy link has unsupported context. No partial archive was created.")
            continue
        meta.append(account({"id":str(link.logical_id),**fields(link,FIELDS),"recorded_by":actor_label(link,"recorded_by","origin_recorded_by"),
                             "context_history":revisions[link.pk]}))
    for h in HeadDesignation.objects.filter(workspace=workspace).select_related("recorded_by","archived_by").order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        heads.append(account({"id":str(h.logical_id),"person":pm[str(h.person_id)],"start_year":h.start_year,"end_year":h.end_year,
            "source":h.source,"shared":h.shared,"recorded_by":actor_label(h,"recorded_by","origin_actor"),"created_at":iso(h.created_at),
            "archived_at":iso(h.archived_at),"archived_by":actor_label(h,"archived_by","origin_archived_actor"),"archive_reason":h.archive_reason}))
    require(len(heads)<=MAX_RECORDS)
    return {"relationships":meta,"heads":heads}

def check_years(row):
    start,end=row["start_year"],row["end_year"]
    optional_integer(start,1,date.today().year);optional_integer(end,1,date.today().year)
    require(start is None or end is None or start<=end,"Relationship period is reversed.")

def check_period(row,kind,care_kind="",legacy=False):
    check_years(row);start,end,state=row["start_year"],row["end_year"],row["end_state"]
    require(state in ("unknown","ongoing","ended"))
    require(end is None or state=="ended","An end year requires ended status.")
    string(row["period_key"],80)
    if kind in ("partnership","care"):
        prefix="union:" if kind=="partnership" else "care:"+care_kind+":"
        canonical=prefix+f"{start or '?'}:{end or '?'}:{state}"
        require(row["period_key"]==canonical or (legacy and row["period_key"]=="" and start is None and end is None and state=="unknown"),"Relationship period identity is inconsistent.")
    else:require(row["period_key"]=="" and start is None and end is None and state=="unknown")

def check_metadata(row,link):
    require(type(row) is dict)
    for key in ("period_shared","basis_shared","role_shared"):boolean(row[key])
    for key,limit in (("adoption_origin",12),("care_kind",16),("private_context",500),("recognized_label",120),("recognition_scope",300),("public_context",300)):string(row[key],limit)
    kind=link["kind"];legacy=link["proposal"] is not None
    require(kind in ("parentage","partnership","care","recognized"))
    require(row["adoption_origin"] in ("","within","outside","unknown"))
    require(row["adoption_origin"]=="" or (kind=="parentage" and link["basis"]=="adoptive"))
    if kind=="care":require(row["care_kind"] in ("fostering","guardianship","informal","other"))
    else:require(row["care_kind"]=="")
    if kind=="recognized":
        string(row["recognized_label"],120,False);string(row["recognition_scope"],300,False)
    else:require(row["recognized_label"]==row["recognition_scope"]=="")
    require(kind=="parentage" or not (row["basis_shared"] or row["role_shared"]))
    require(kind in ("partnership","care") or not row["period_shared"])
    require(link["shared"] or not (row["period_shared"] or row["basis_shared"] or row["role_shared"] or row["public_context"]))
    check_period(row,kind,row["care_kind"],legacy)
    if kind=="partnership" and not legacy:require(link["union_kind"] in ("marriage","partnership"))
    if legacy:require(kind in ("parentage","partnership"))

def validate(extension,people,links,changes):
    keys(extension,"relationships heads")
    meta=unique_map(rows(extension["relationships"],MAX_RECORDS));heads=unique_map(rows(extension["heads"],MAX_RECORDS))
    require(bool(meta or heads),"An empty R3 extension is not canonical.")
    context_total=0
    link_changes=defaultdict(list)
    for c in changes.values():
        if c.get("relationship") is not None:link_changes[c["relationship"]].append(c)
    # Validate current fields and history, then return original reviewed union subtype
    # for the unchanged R1 proposal assertion check.
    original_union={};active_unions=defaultdict(list)
    for lid,row in meta.items():
        reference(lid,links);link=links[lid]
        keys(row,"id recorded_by context_history "+" ".join(FIELDS))
        check_metadata(row,link)
        if link["proposal"] is None:string(row["recorded_by"],254,False)
        else:require(row["recorded_by"] is None)
        hist=rows(row["context_history"],MAX_HISTORY);unique_map(hist)
        context_total+=len(hist);require(context_total<=MAX_HISTORY)
        integer(link["version"]);require(link["version"]==1+len(hist)+len(link_changes[lid]),"Relationship history is incomplete.")
        if link["proposal"] is not None:require(bool(hist),"Legacy relationship context is missing its review history.")
        previous={};last_version=1;last_time=moment(link["created_at"])
        for revision in hist:
            keys(revision,"id version before after source actor created_at")
            integer(revision["version"],last_version+1,link["version"]);last_version=revision["version"]
            string(revision["source"],300,False);string(revision["actor"],254,False)
            when=moment(revision["created_at"]);require(when>=last_time);last_time=when
            before,after=revision["before"],revision["after"]
            require(type(before) is dict and type(after) is dict and set(before)==set(after))
            allowed=[set(DISCLOSURE)] if link["kind"]=="parentage" and link["shared"] else []
            if link["kind"]=="parentage" and link["basis"]=="adoptive":allowed.append(set(ADOPTION))
            if link["kind"]=="partnership":allowed.append(set(PERIOD))
            require(set(before) in allowed,"Unexpected relationship context revision.")
            for k in before:
                if k in previous:require(before[k]==previous[k],"Relationship context history does not connect.")
                elif link["proposal"] is not None and k in DEFAULTS:require(before[k]==DEFAULTS[k],"Legacy relationship history does not begin at its original context.")
            if "union_kind" in before:
                string(before["union_kind"],16);require(before["union_kind"] in UNION)
                if lid not in original_union:original_union[lid]=before["union_kind"]
                require(after["union_kind"] in ("marriage","partnership"))
            for values in (before,after):
                # Each revision snapshot uses an explicit allowed field set;
                # merge only its keys into current typed context for validation.
                candidate={**row,**{k:v for k,v in values.items() if k!="union_kind"}}
                old_link={**link,"union_kind":values.get("union_kind",link["union_kind"])}
                check_metadata(candidate,old_link)
            if set(after)==set(PERIOD):check_period(after,"partnership",legacy=False)
            previous.update(after)
        for k,v in previous.items():require(v==(link[k] if k=="union_kind" else row[k]),"Latest relationship context does not match its history.")
        if link["proposal"] is not None:
            for k,value in DEFAULTS.items():
                if k not in previous:require(row[k]==value,"Legacy relationship context lacks an attributable review.")
        # Recorded archive/unlink history is retained, not silently flattened.
        events=sorted([(moment(c["created_at"]),"lifecycle",c) for c in link_changes[lid]]+
                      [(moment(c["created_at"]),"context",c) for c in hist],key=lambda event:event[0])
        archived=False;last=moment(link["created_at"])
        for version,(when,kind,c) in enumerate(events,2):
            require(when>=last,"Relationship history predates its record.");last=when
            if kind=="context":require(not archived and c["version"]==version,"Relationship revision version is inconsistent.")
            else:
                require(c["action"]==("restore-link" if archived else "unlink"),"Invalid relationship lifecycle history.")
                archived=not archived
        require(archived==(link["archived_at"] is not None),"Relationship archive history does not match its state.")
    unknown_unions=set()
    for lid,link in links.items():
        row=meta.get(lid)
        if row is None:
            require(link["kind"] in ("parentage","partnership") and link["proposal"] is not None,"R3 relationship metadata is missing.")
        if link["kind"]=="partnership":
            start=row["start_year"] if row else None
            if start is None:
                pair=(link["from"],link["to"]);require(pair not in unknown_unions,"Duplicate undated union period.");unknown_unions.add(pair)
        if link["kind"]=="partnership" and link["archived_at"] is None:
            start=row["start_year"] if row else None
            if start is not None:
                end=(row["end_year"] if row["end_state"]=="ended" else 9999 if row["end_state"]=="ongoing" else None)
                active_unions[(link["from"],link["to"])].append((start,end))
    for intervals in active_unions.values():
        latest_end=None;last_start=None
        for start,end in sorted(intervals,key=lambda v:v[0]):
            require(start!=last_start and (latest_end is None or latest_end<start),"Recorded union periods overlap.")
            last_start=start
            if end is not None:latest_end=max(end,latest_end or end)
    live_heads=set()
    for h in heads.values():
        keys(h,"id person start_year end_year source shared recorded_by created_at archived_at archived_by archive_reason")
        reference(h["person"],people);check_years(h);string(h["source"],300,False);boolean(h["shared"])
        string(h["recorded_by"],254,False);created=moment(h["created_at"]);archived=moment(h["archived_at"],True)
        if archived:
            require(archived>=created);string(h["archived_by"],254,False);string(h["archive_reason"],300,False)
        else:
            require(h["archived_by"] is None and h["archive_reason"]=="")
            signature=(h["person"],h["start_year"],h["end_year"])
            require(signature not in live_heads,"Duplicate active family-head designation.");live_heads.add(signature)
    return meta,original_union

def restore(extension,workspace,pm,lm,actor):
    revisions=[];revision_rows=[]
    for row in extension["relationships"]:
        for r in row["context_history"]:
            revisions.append(RelationshipContextRevision(relationship=lm[row["id"]],logical_id=r["id"],operation=uuid.uuid4(),
                actor=actor,origin_actor=r["actor"],version=r["version"],before=r["before"],after=r["after"],source=r["source"]))
            revision_rows.append(r)
    RelationshipContextRevision.objects.bulk_create(revisions,batch_size=300)
    set_times(RelationshipContextRevision,revisions,revision_rows,["created_at"])
    heads=[]
    for h in extension["heads"]:
        archive=moment(h["archived_at"],True)
        heads.append(HeadDesignation(workspace=workspace,logical_id=h["id"],person=pm[h["person"]],start_year=h["start_year"],end_year=h["end_year"],
            source=h["source"],shared=h["shared"],recorded_by=actor,origin_actor=h["recorded_by"],operation=uuid.uuid4(),
            archived_at=archive,archived_by=actor if archive else None,origin_archived_actor=h["archived_by"] or "",
            archive_operation=uuid.uuid4() if archive else None,archive_reason=h["archive_reason"]))
    HeadDesignation.objects.bulk_create(heads,batch_size=300)
    set_times(HeadDesignation,heads,extension["heads"],["created_at"])
