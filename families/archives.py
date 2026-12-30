"""Versioned private R1/R2 archive. No credentials or access grants are serialized."""
import hashlib
import hmac
import json
import uuid
from collections import Counter,defaultdict,deque
from datetime import date,datetime
from django.db import transaction
from django.utils import timezone
from .models import Workspace,Membership,Person,ProfileRevision,Proposal,ProposalRevision,ProposalDecision,Relationship,RecordChange
from .contributions import PROFILE_FIELDS,revision_number,normalized_bases

FORMAT="midzi-family"
VERSION=1
MAX_BYTES=12*1024*1024
MAX_PEOPLE=10000
MAX_RECORDS=30000
MAX_HISTORY=60000
KINDS={"new","linked_new","linked_existing","correction"}
ROLE={"","unspecified","mother","father","other"}
BASIS={"","unspecified","birth","adoptive","other"}
UNION={"","marriage","partnership"}
ACTIONS={"correct","restore-revision","archive-person","restore-person","unlink","restore-link"}


class ArchiveError(Exception):
    pass


def require(condition,message="The archive has an invalid record."):
    if not condition:raise ArchiveError(message)


def canonical(value):
    try:return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise ArchiveError("Invalid archive encoding.") from exc


def iso(value):return value.isoformat() if value else None


def export_payload(workspace):
    people=list(Person.objects.filter(workspace=workspace).order_by("logical_id")[:MAX_PEOPLE+1])
    proposals=list(Proposal.objects.filter(workspace=workspace,status=Proposal.Status.APPROVED).select_related("author").order_by("logical_id")[:MAX_RECORDS+1])
    links=list(Relationship.objects.filter(workspace=workspace).select_related("recorded_by").order_by("logical_id")[:MAX_RECORDS+1])
    changes=list(RecordChange.objects.filter(workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_HISTORY+1])
    require(len(people)<=MAX_PEOPLE and len(proposals)<=MAX_RECORDS and len(links)<=MAX_RECORDS and len(changes)<=MAX_HISTORY,"This family is beyond the current archive size limit.")
    pm={str(p.pk):str(p.logical_id) for p in people}
    qm={str(p.pk):str(p.logical_id) for p in proposals}
    lm={str(l.pk):str(l.logical_id) for l in links}
    grouped=defaultdict(list)
    profiles=ProfileRevision.objects.filter(person__workspace=workspace).select_related("author","approved_by").order_by("person_id","number")[:MAX_HISTORY+1]
    profiles=list(profiles);require(len(profiles)<=MAX_HISTORY,"Too many profile revisions for this archive.")
    for row in profiles:
        grouped[str(row.person_id)].append({"number":row.number,**{k:getattr(row,k) for k in PROFILE_FIELDS},
            "author":row.author_label,"approver":row.approver_label,"approved_at":iso(row.approved_at),
            "proposal":qm[str(row.proposal_id)] if row.proposal_id else None})
    pr=defaultdict(list);pd=defaultdict(list)
    revs=list(ProposalRevision.objects.filter(proposal__workspace=workspace,proposal__status="approved").select_related("author").order_by("proposal_id","number")[:MAX_HISTORY+1])
    decisions=list(ProposalDecision.objects.filter(proposal__workspace=workspace,proposal__status="approved").select_related("actor").order_by("proposal_id","version")[:MAX_HISTORY+1])
    require(len(revs)<=MAX_HISTORY and len(decisions)<=MAX_HISTORY,"Too much contribution history for this archive.")
    for r in revs:
        payload=r.payload.copy()
        for key in ("anchor","existing"):
            if payload.get(key):payload[key]=pm[str(payload[key])]
        pr[str(r.proposal_id)].append({"number":r.number,"author":r.author_label,"created_at":iso(r.created_at),
            "payload":payload,"bases":{pm[str(key)]:value for key,value in r.base_revisions.items()}})
    for d in decisions:
        pd[str(d.proposal_id)].append({"action":d.action,"version":d.version,"reason":d.reason,"actor":d.actor_label,"created_at":iso(d.created_at)})
    relationship_rows=[]
    for link in links:
        a,b=pm[str(link.from_person_id)],pm[str(link.to_person_id)]
        if link.kind in ("partnership","recognized"):a,b=sorted([a,b])
        relationship_rows.append({"id":str(link.logical_id),"from":a,"to":b,"kind":link.kind,
            "union_kind":link.union_kind,"parent_role":link.parent_role,"basis":link.basis,"shared":link.shared,"source":link.source,
            "proposal":qm[str(link.proposal_id)] if link.proposal_id else None,"created_at":iso(link.created_at),"archived_at":iso(link.archived_at),"version":link.version})
    payload={"workspace":{"id":str(workspace.lineage_id),"name":workspace.name},"exported_at":iso(timezone.now()),
        "people":[{"id":str(p.logical_id),"archived_at":iso(p.archived_at),"lifecycle":p.lifecycle_version,"revisions":grouped[str(p.pk)]} for p in people],
        "relationships":relationship_rows,
        "proposals":[{"id":str(p.logical_id),"author":p.author_label,"version":p.version,"revision_number":p.revision_number,
                      "reason":p.reason,"created_at":iso(p.created_at),"revisions":pr[str(p.pk)],"decisions":pd[str(p.pk)]} for p in proposals],
        "changes":[{"id":str(c.logical_id),"person":pm[str(c.person_id)] if c.person_id else None,
                    "relationship":lm[str(c.relationship_id)] if c.relationship_id else None,"actor":c.actor_label,
                    "action":c.action,"reason":c.reason,"before_revision":c.before_revision,"after_revision":c.after_revision,
                    "created_at":iso(c.created_at)} for c in changes]}
    from .archive_r2 import export
    extension=export(workspace,pm)
    if any(extension.values()):payload["r2"]=extension
    from .archive_r3 import export as export_r3
    extension3=export_r3(workspace,pm,links)
    if any(extension3.values()):
        payload["r3"]=extension3
        extended_ids={r["id"] for r in extension3["relationships"]}
        for row in payload["relationships"]:row["extended"]=row["id"] in extended_ids
    from .archive_r4 import export as export_r4
    extension4=export_r4(workspace,pm,links)
    if any(extension4.values()):payload["r4"]=extension4
    from .archive_r5 import export as export_r5
    extension5=export_r5(workspace,pm,links)
    if any(extension5.values()):payload["r5"]=extension5
    from .archive_r6 import export as export_r6
    extension6=export_r6(workspace,links)
    if any(extension6.values()):payload["r6"]=extension6
    from .archive_r7 import export as export_r7
    extension7=export_r7(workspace,pm)
    if any(extension7.values()):payload["r7"]=extension7
    return payload


def build_archive(workspace):
    try:payload=export_payload(workspace);validate(payload)
    except (KeyError,TypeError,ValueError) as exc:raise ArchiveError("Some family records have inconsistent references. Review them before exporting.") from exc
    doc={"format":FORMAT,"version":7 if "r7" in payload else 6 if "r6" in payload else 5 if "r5" in payload else 4 if "r4" in payload else 3 if "r3" in payload else 2 if "r2" in payload else VERSION,"payload":payload,"sha256":hashlib.sha256(canonical(payload)).hexdigest()}
    raw=canonical(doc)
    require(len(raw)<=MAX_BYTES,"This family is beyond the current archive size limit.")
    return raw


def keys(obj,expected):
    require(type(obj) is dict and set(obj)==set(expected.split()),"Unexpected or missing archive fields.")


def string(v,limit,blank=True):
    require(type(v) is str and len(v)<=limit and "\x00" not in v and (blank or bool(v.strip())))


def integer(v,low=1,high=1000000):
    require(type(v) is int and low<=v<=high)


def optional_integer(v,low=1,high=1000000):
    if v is not None:integer(v,low,high)


def boolean(v):require(type(v) is bool)


def ident(v):
    require(type(v) is str)
    try:require(str(uuid.UUID(v))==v)
    except (ValueError,AttributeError) as exc:raise ArchiveError("An archive ID is invalid.") from exc


def moment(v,optional=False):
    if optional and v is None:return None
    string(v,64,False)
    try:d=datetime.fromisoformat(v)
    except ValueError as exc:raise ArchiveError("An archive timestamp is invalid.") from exc
    require(d.tzinfo is not None and d.utcoffset() is not None)
    return d


def rows(v,limit):
    require(type(v) is list and len(v)<=limit,"The archive exceeds a record limit or contains invalid lists.")
    return v


def unique_map(items):
    m={}
    for row in items:
        require(type(row) is dict and "id" in row)
        ident(row["id"]);require(row["id"] not in m,"Duplicate archive identity.");m[row["id"]]=row
    return m


def person_fields(v):
    for k,limit,blank in (("name",120,False),("aliases",200,True),("source",300,True),("private_note",2000,True)):
        require(k in v);string(v[k],limit,blank)
    require(v.get("status") in ProfileRevision.Status.values)
    boolean(v.get("placeholder"))
    if v["placeholder"]:require(v["name"]=="Unnamed person")
    for k in ("birth_year","death_year"):
        require(k in v);optional_integer(v[k],1,date.today().year)
    require(v["death_year"] is None or v["status"]=="deceased")


def reference(ref,m):ident(ref);require(ref in m,"The archive refers to a missing record.")


def validate_proposal_payload(v,bases,people):
    require(type(v) is dict and type(bases) is dict)
    allowed=set(PROFILE_FIELDS)|{"kind","anchor","existing","direction","parent_role","basis","union_kind","acknowledge_years"}
    require(set(v)<=allowed and v.get("kind") in KINDS)
    kind=v["kind"]
    expected={"anchor","existing"} if kind=="linked_existing" else ({"anchor"} if kind in ("linked_new","correction") else set())
    actual={k for k in ("anchor","existing") if v.get(k)}
    require(expected==actual and set(bases)=={v[k] for k in actual})
    for k in actual:reference(v[k],people)
    if kind=="linked_existing":require(v["anchor"]!=v["existing"])
    if kind in ("new","linked_new"):person_fields(v)
    if kind=="correction":
        string(v.get("name"),120,False);string(v.get("aliases",""),200)
    string(v.get("source"),300)
    if "acknowledge_years" in v:boolean(v["acknowledge_years"])
    if kind.startswith("linked"):
        require(v.get("direction") in ("parent","child","partner"))
        require(v.get("parent_role","") in ROLE and v.get("basis","") in BASIS and v.get("union_kind","") in UNION)
        if v["direction"]=="partner":require(v.get("parent_role","")==v.get("basis","")=="")
        else:require(v.get("union_kind","")=="")
    for key,val in normalized_bases(bases).items():
        reference(key,people);keys(val,"revision lifecycle")
        integer(val["revision"],1,len(people[key]["revisions"]))
        integer(val["lifecycle"],1,people[key]["lifecycle"])


def validate_r1(payload,r3=None):
    keys(payload,"workspace exported_at people relationships proposals changes")
    keys(payload["workspace"],"id name");ident(payload["workspace"]["id"]);string(payload["workspace"]["name"],100,False);moment(payload["exported_at"])
    people=unique_map(rows(payload["people"],MAX_PEOPLE));links=unique_map(rows(payload["relationships"],MAX_RECORDS))
    proposals=unique_map(rows(payload["proposals"],MAX_RECORDS));changes=unique_map(rows(payload["changes"],MAX_HISTORY))
    metadata={};original_union={}
    if r3 is not None:
        from .archive_r3 import validate as validate_r3
        metadata,original_union=validate_r3(r3,people,links,changes)
    revision_count=decision_count=0
    profile_refs=defaultdict(list)
    link_refs=defaultdict(list)
    for p in people.values():
        keys(p,"id archived_at lifecycle revisions");moment(p["archived_at"],True);integer(p["lifecycle"])
        revisions=rows(p["revisions"],MAX_HISTORY);revision_count+=len(revisions);require(bool(revisions))
        for number,r in enumerate(revisions,1):
            keys(r,"number name placeholder aliases status birth_year death_year source private_note author approver approved_at proposal")
            integer(r["number"],number,number);person_fields(r);string(r["author"],254,False);string(r["approver"],254,False);moment(r["approved_at"])
            if r["proposal"] is not None:reference(r["proposal"],proposals);profile_refs[r["proposal"]].append((p["id"],r["number"]))
    require(revision_count<=MAX_HISTORY)
    assertions=set();adj=defaultdict(set);indegree={ident:0 for ident in people}
    for link in links.values():
        keys(link,"id from to kind union_kind parent_role basis shared source proposal created_at archived_at version"+(" extended" if r3 is not None else ""))
        if r3 is not None:
            boolean(link["extended"]);require(link["extended"]==(link["id"] in metadata),"R3 relationship metadata is missing or unexpected.")
        a,b=link["from"],link["to"];reference(a,people);reference(b,people);require(a!=b)
        require(link["kind"] in (("parentage","partnership","care","recognized") if link["id"] in metadata else ("parentage","partnership")) and link["union_kind"] in UNION and link["parent_role"] in ROLE and link["basis"] in BASIS)
        if link["kind"] in ("partnership","recognized"):
            require(a<b and link["parent_role"]==link["basis"]=="")
            if link["kind"]=="recognized":require(link["union_kind"]=="")
        else:
            require(link["union_kind"]=="")
            if link["kind"]=="care":require(link["parent_role"]==link["basis"]=="")
        boolean(link["shared"]);string(link["source"],300)
        if link["proposal"] is None:require(link["id"] in metadata,"Direct relationship metadata is missing.")
        else:reference(link["proposal"],proposals);link_refs[link["proposal"]].append(link)
        moment(link["created_at"]);moment(link["archived_at"],True);integer(link["version"])
        assertion=(a,b,link["kind"],link["parent_role"],link["basis"],metadata.get(link["id"],{}).get("period_key",""))
        require(assertion not in assertions,"Duplicate relationship assertion.");assertions.add(assertion)
        if link["kind"]=="parentage" and link["archived_at"] is None and b not in adj[a]:
            adj[a].add(b);indegree[b]+=1
    queue=deque(key for key,value in indegree.items() if value==0);visited=0
    while queue:
        node=queue.popleft();visited+=1
        for child in adj[node]:
            indegree[child]-=1
            if indegree[child]==0:queue.append(child)
    require(visited==len(people),"The archive contains a parentage cycle.")
    for p in proposals.values():
        keys(p,"id author version revision_number reason created_at revisions decisions");string(p["author"],254,False);string(p["reason"],500);moment(p["created_at"])
        integer(p["version"],2);integer(p["revision_number"]);prs=rows(p["revisions"],MAX_HISTORY);pds=rows(p["decisions"],MAX_HISTORY)
        revision_count+=len(prs);decision_count+=len(pds);require(len(prs)==p["revision_number"] and len(pds)==p["version"]-1)
        for number,r in enumerate(prs,1):
            keys(r,"number author created_at payload bases");integer(r["number"],number,number);string(r["author"],254,False);moment(r["created_at"]);validate_proposal_payload(r["payload"],r["bases"],people)
        state="pending";resubmissions=0
        for version,d in enumerate(pds,2):
            keys(d,"action version reason actor created_at");integer(d["version"],version,version);string(d["reason"],500);string(d["actor"],254,False);moment(d["created_at"])
            if state=="pending" and d["action"] in ("return","stale","approve"):
                state={"return":"returned","stale":"stale","approve":"approved"}[d["action"]]
            elif state in ("returned","stale") and d["action"]=="resubmit":
                state="pending";resubmissions+=1
            else:raise ArchiveError("Invalid accepted proposal history.")
        require(state=="approved" and resubmissions+1==len(prs))
        data=prs[-1]["payload"];kind=data["kind"];ps=profile_refs[p["id"]];ls=link_refs[p["id"]]
        require(len(ps)==(0 if kind=="linked_existing" else 1) and len(ls)==(1 if kind.startswith("linked") else 0),"Accepted proposal and published records do not agree.")
        if kind=="correction":require(ps[0][0]==data["anchor"] and ps[0][1]>1)
        if kind in ("new","linked_new"):require(ps[0][1]==1)
        if ls:
            other=ps[0][0] if kind=="linked_new" else data["existing"]
            anchor=data["anchor"];direction=data["direction"];link=ls[0]
            if direction=="partner":
                a,b=sorted([anchor,other]);expected="partnership"
            else:a,b=(other,anchor) if direction=="parent" else (anchor,other);expected="parentage"
            require((link["from"],link["to"],link["kind"])==(a,b,expected))
            require(original_union.get(link["id"],link["union_kind"])==data.get("union_kind","") and link["parent_role"]==data.get("parent_role","") and link["basis"]==data.get("basis",""))
    require(revision_count<=MAX_HISTORY and decision_count<=MAX_HISTORY)
    for c in changes.values():
        keys(c,"id person relationship actor action reason before_revision after_revision created_at")
        require(c["action"] in ACTIONS and ((c["person"] is None)!=(c["relationship"] is None)))
        string(c["actor"],254,False);string(c["reason"],500,False);moment(c["created_at"])
        if c["person"] is not None:
            reference(c["person"],people);require(c["action"] in {"correct","restore-revision","archive-person","restore-person"})
            if c["action"] in ("correct","restore-revision"):
                maximum=len(people[c["person"]]["revisions"])
                integer(c["before_revision"],1,maximum);integer(c["after_revision"],1,maximum);require(c["after_revision"]==c["before_revision"]+1)
            else:require(c["before_revision"] is None and c["after_revision"] is None)
        else:
            reference(c["relationship"],links);require(c["action"] in ("unlink","restore-link"))
            require(c["before_revision"] is None and c["after_revision"] is None)


def validate(payload):
    require(type(payload) is dict)
    core={k:v for k,v in payload.items() if k not in ("r2","r3","r4","r5","r6","r7")}
    validate_r1(core,payload.get("r3")) if "r3" in payload else validate_r1(core)
    if "r3" in payload:require(type(payload["r3"]) is dict)
    if "r2" in payload:
        from .archive_r2 import validate as validate_r2
        validate_r2(payload["r2"],unique_map(core["people"]))
    if "r4" in payload:
        from .archive_r4 import validate as validate_r4
        validate_r4(payload["r4"],unique_map(core["people"]),unique_map(core["relationships"]))
    if "r5" in payload:
        from .archive_r5 import validate as validate_r5
        validate_r5(payload["r5"],unique_map(core["people"]),unique_map(core["relationships"]),unique_map(payload.get("r4",{}).get("editions",[])))

    if "r6" in payload:
        from .archive_r6 import validate as validate_r6
        validate_r6(payload["r6"],unique_map(core["relationships"]))

    if "r7" in payload:
        from .archive_r7 import validate as validate_r7
        validate_r7(payload["r7"],unique_map(core["people"]))


def unpack(raw):
    require(len(raw)<=MAX_BYTES,"The archive exceeds the supported file size.")
    def pairs(items):
        result={}
        for k,v in items:
            require(k not in result,"Duplicate archive field.");result[k]=v
        return result
    def constant(_):raise ArchiveError("Invalid numeric value.")
    try:
        doc=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=constant)
        keys(doc,"format version payload sha256");require(doc["format"]==FORMAT and type(doc["version"]) is int and doc["version"] in (1,2,3,4,5,6,7),"Unsupported archive format or version.")
        require(type(doc["payload"]) is dict and doc["version"]==(7 if "r7" in doc["payload"] else 6 if "r6" in doc["payload"] else 5 if "r5" in doc["payload"] else 4 if "r4" in doc["payload"] else 3 if "r3" in doc["payload"] else 2 if "r2" in doc["payload"] else 1),"Archive version does not match its contents.")
        string(doc["sha256"],64,False)
        require(hmac.compare_digest(doc["sha256"],hashlib.sha256(canonical(doc["payload"])).hexdigest()),"The archive checksum does not match.")
        validate(doc["payload"])
        return doc["payload"]
    except ArchiveError:raise
    except (ValueError,UnicodeError,TypeError,KeyError,RecursionError,OverflowError) as exc:raise ArchiveError("The archive is invalid or damaged.") from exc


def set_times(model,items,values,fields):
    for obj,row in zip(items,values):
        for field in fields:setattr(obj,field,moment(row[field]))
    if items:model.objects.bulk_update(items,fields,batch_size=300)


@transaction.atomic
def restore(payload,actor,operation):
    """No writes before validation; restored accounts are attribution labels, not identities."""
    validate(payload)
    existing=Workspace.objects.filter(restore_operation=operation).first()
    if existing:
        require(Membership.objects.filter(workspace=existing,account=actor,active=True,role="steward").exists(),"The restore operation is unavailable.")
        return existing
    workspace=Workspace.objects.create(name=("Restored: "+payload["workspace"]["name"])[:100],
        lineage_id=payload["workspace"]["id"],restore_operation=operation)
    Membership.objects.create(workspace=workspace,account=actor,role=Membership.Role.STEWARD)
    ps=[Person(workspace=workspace,logical_id=p["id"],operation=uuid.uuid4(),archived_at=moment(p["archived_at"],True),lifecycle_version=p["lifecycle"]) for p in payload["people"]]
    Person.objects.bulk_create(ps,batch_size=300)
    pm={str(p.logical_id):p for p in ps}
    qs=[Proposal(workspace=workspace,logical_id=p["id"],author=actor,origin_author=p["author"],status="approved",
                 version=p["version"],revision_number=p["revision_number"],reason=p["reason"]) for p in payload["proposals"]]
    Proposal.objects.bulk_create(qs,batch_size=300);set_times(Proposal,qs,payload["proposals"],["created_at"])
    qm={str(p.logical_id):p for p in qs}
    profiles=[];profile_rows=[]
    for p in payload["people"]:
        for r in p["revisions"]:
            profiles.append(ProfileRevision(person=pm[p["id"]],number=r["number"],author=actor,approved_by=actor,
                origin_author=r["author"],origin_approver=r["approver"],proposal=qm.get(r["proposal"]),**{k:r[k] for k in PROFILE_FIELDS}))
            profile_rows.append(r)
    ProfileRevision.objects.bulk_create(profiles,batch_size=300);set_times(ProfileRevision,profiles,profile_rows,["approved_at"])
    revisions=[];revision_rows=[];decisions=[];decision_rows=[]
    for p in payload["proposals"]:
        for r in p["revisions"]:
            fields=r["payload"].copy()
            for key in ("anchor","existing"):
                if fields.get(key):fields[key]=str(pm[fields[key]].pk)
            bases={str(pm[k].pk):v for k,v in r["bases"].items()}
            revisions.append(ProposalRevision(proposal=qm[p["id"]],number=r["number"],author=actor,origin_author=r["author"],payload=fields,base_revisions=bases))
            revision_rows.append(r)
        for d in p["decisions"]:
            decisions.append(ProposalDecision(proposal=qm[p["id"]],actor=actor,origin_actor=d["actor"],action=d["action"],version=d["version"],reason=d["reason"]))
            decision_rows.append(d)
    ProposalRevision.objects.bulk_create(revisions,batch_size=300);set_times(ProposalRevision,revisions,revision_rows,["created_at"])
    ProposalDecision.objects.bulk_create(decisions,batch_size=300);set_times(ProposalDecision,decisions,decision_rows,["created_at"])
    links=[]
    from .archive_r3 import FIELDS as R3_FIELDS
    metadata={r["id"]:r for r in payload.get("r3",{}).get("relationships",[])}
    for l in payload["relationships"]:
        a,b=pm[l["from"]],pm[l["to"]]
        if l["kind"] in ("partnership","recognized"):a,b=sorted([a,b],key=lambda person:person.pk)
        ext=metadata.get(l["id"])
        extra={**{k:ext[k] for k in R3_FIELDS},"extended":True,"recorded_by":actor if ext["recorded_by"] else None,
            "origin_recorded_by":ext["recorded_by"] or "","operation":uuid.uuid4() if ext["recorded_by"] else None} if ext else {}
        links.append(Relationship(workspace=workspace,logical_id=l["id"],from_person=a,to_person=b,kind=l["kind"],
            union_kind=l["union_kind"],parent_role=l["parent_role"],basis=l["basis"],shared=l["shared"],source=l["source"],
            proposal=qm.get(l["proposal"]),archived_at=moment(l["archived_at"],True),version=l["version"],**extra))
    Relationship.objects.bulk_create(links,batch_size=300);set_times(Relationship,links,payload["relationships"],["created_at"])
    lm={str(link.logical_id):link for link in links}
    changes=[RecordChange(workspace=workspace,logical_id=c["id"],operation=uuid.uuid4(),actor=actor,origin_actor=c["actor"],
        person=pm.get(c["person"]),relationship=lm.get(c["relationship"]),action=c["action"],reason=c["reason"],
        before_revision=c["before_revision"],after_revision=c["after_revision"]) for c in payload["changes"]]
    RecordChange.objects.bulk_create(changes,batch_size=300);set_times(RecordChange,changes,payload["changes"],["created_at"])
    if "r2" in payload:
        from .archive_r2 import restore as restore_r2
        restore_r2(payload["r2"],workspace,pm,actor)
    if "r3" in payload:
        from .archive_r3 import restore as restore_r3
        restore_r3(payload["r3"],workspace,pm,lm,actor)
    if "r4" in payload:
        from .archive_r4 import restore as restore_r4
        restore_r4(payload["r4"],workspace,pm,lm,actor)
    if "r5" in payload:
        from .archive_r5 import restore as restore_r5
        restore_r5(payload["r5"],workspace,pm,lm,actor)
    if "r6" in payload:
        from .archive_r6 import restore as restore_r6
        restore_r6(payload["r6"],lm,actor)
    if "r7" in payload:
        from .archive_r7 import restore as restore_r7
        restore_r7(payload["r7"],pm,actor)
    return workspace
