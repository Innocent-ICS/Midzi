"""Strict R2 archive extension. All references use logical identities, never account IDs."""
import base64
import hashlib
import io
import uuid
from datetime import date
from PIL import Image,UnidentifiedImageError
from django.db.models import Sum
from django.db.models.functions import Length
from .models import LifeEvent,LifeClaim,LifeDecision,FamilyStory,StoryRevision,StoryParticipant,StoryPlace,StoryDecision,PortraitAsset,PortraitDecision,ErasureReceipt
from .archives import require,keys,string,integer,optional_integer,boolean,ident,moment,rows,unique_map,reference,iso,set_times,MAX_HISTORY,MAX_RECORDS,MAX_BYTES,ArchiveError

CLAIM=("precision","wording","start_year","end_year","source")
STORY=("title","narrative","narrator","source","language","wording","precision","start_year","end_year","recorded_year")
DECISION=("version","action","reason","title","excerpt","attribution","places")
ASSET=("size","sha256","source","base_version","base_lifecycle","review_reason")
KINDS=("story","life","portrait")


def label(row,field):
    return getattr(row,"origin_"+field,"") or getattr(row,field).get_username()


def fields(row,names):return {k:getattr(row,k) for k in names}
def identity(row):return str(row.logical_id)


def export(workspace,pm):
    events=[];stories=[];portraits=[];erasures=[]
    total=0;image_bytes=0;text_bytes=0
    require((PortraitAsset.objects.filter(person__workspace=workspace,status="approved").aggregate(n=Sum(Length("image")))["n"] or 0)<=MAX_BYTES*3//4,"Portrait images exceed portable archive size.")
    def bounded(q):
        nonlocal total,text_bytes
        for row in q[:MAX_HISTORY+1].iterator(chunk_size=128):
            total+=1
            text_bytes+=256+sum(len(v.encode("utf-8")) for v in vars(row).values() if isinstance(v,str))
            require(total<=MAX_HISTORY and text_bytes<=MAX_BYTES*2,"R2 history exceeds archive limit.")
            yield row
    for e in bounded(LifeEvent.objects.filter(person__workspace=workspace).order_by("person__logical_id","logical_id")):
        claims=[];decisions=[]
        for c in bounded(e.claims.select_related("author").order_by("logical_id")):
            claims.append({"id":identity(c),**fields(c,CLAIM),"exact_day":iso(c.exact_day),"author":label(c,"author"),"created_at":iso(c.created_at)})
        for d in bounded(e.decisions.select_related("actor","preferred").order_by("version")):
            require(d.preferred.event_id==e.pk,"A life decision refers to a different occurrence.")
            decisions.append({"id":identity(d),"version":d.version,"preferred":identity(d.preferred),"shared":d.shared,"reason":d.reason,"actor":label(d,"actor"),"created_at":iso(d.created_at)})
        events.append({"id":identity(e),"person":pm[str(e.person_id)],"kind":e.kind,"version":e.version,"claims":claims,"decisions":decisions})
    for s in bounded(FamilyStory.objects.filter(workspace=workspace,status="approved").select_related("author").order_by("logical_id")):
        revs=[];decisions=[]
        for r in bounded(s.revisions.select_related("author").order_by("number")):
            participants=[{"person":pm[str(p.person_id)],"base_revision":p.base_revision,"base_lifecycle":p.base_lifecycle} for p in bounded(r.participants.order_by("person__logical_id"))]
            places=[{"id":identity(p),"position":p.position,"wording":p.wording} for p in bounded(r.places.order_by("position"))]
            revs.append({"id":identity(r),"number":r.number,**fields(r,STORY),"author":label(r,"author"),"created_at":iso(r.created_at),"participants":participants,"places":places})
        for d in bounded(s.decisions.select_related("actor","revision").order_by("version")):
            require(d.revision.story_id==s.pk,"A story decision refers to a different story.")
            decisions.append({"id":identity(d),"revision":identity(d.revision),**fields(d,DECISION),"actor":label(d,"actor"),"created_at":iso(d.created_at)})
        stories.append({"id":identity(s),"author":label(s,"author"),"version":s.version,"revision_number":s.revision_number,"created_at":iso(s.created_at),"revisions":revs,"decisions":decisions})
    from .models import Person
    for p in bounded(Person.objects.filter(workspace=workspace).filter(portrait_decisions__isnull=False).distinct().order_by("logical_id")):
        assets=[];decisions=[]
        for a in bounded(p.portrait_assets.filter(status="approved").select_related("author","reviewer").order_by("logical_id")):
            require(a.reviewer_id is not None and a.reviewed_at is not None,"Approved portrait has no review attribution.")
            blob=bytes(a.image);image_bytes+=len(blob);require(image_bytes<=MAX_BYTES*3//4,"Portrait images exceed portable archive size.")
            assets.append({"id":identity(a),**fields(a,ASSET),"image":base64.b64encode(blob).decode("ascii"),"author":label(a,"author"),"reviewer":label(a,"reviewer"),"reviewed_at":iso(a.reviewed_at),"created_at":iso(a.created_at)})
        for d in bounded(p.portrait_decisions.select_related("actor","portrait").order_by("version")):
            require(not d.portrait_id or d.portrait.person_id==p.pk,"A portrait decision refers to a different person.")
            decisions.append({"id":identity(d),"portrait":identity(d.portrait) if d.portrait_id else None,"version":d.version,"reason":d.reason,"actor":label(d,"actor"),"created_at":iso(d.created_at)})
        portraits.append({"person":pm[str(p.pk)],"assets":assets,"decisions":decisions})
    # An inconsistent accepted asset without a decision cannot silently disappear.
    require(sum(len(p["assets"]) for p in portraits)==PortraitAsset.objects.filter(person__workspace=workspace,status="approved").count(),"An approved portrait has no recoverable decision.")
    for r in bounded(ErasureReceipt.objects.filter(workspace=workspace).select_related("actor").order_by("logical_id")):
        erasures.append({"id":identity(r),"kind":r.kind,"target":str(r.target_logical_id),"subject":pm[str(r.subject_id)] if r.subject_id else None,"actor":label(r,"actor"),"created_at":iso(r.created_at)})
    return {"life_events":events,"stories":stories,"portraits":portraits,"erasures":erasures}


def date_fields(row,exact=False):
    precision=row["precision"];a=row["start_year"];b=row["end_year"]
    day=row.get("exact_day")
    for n in (a,b):optional_integer(n,1,date.today().year)
    require(precision in ("year","approximate","range","unknown") or exact and precision=="day")
    if precision=="day":
        require(type(day) is str and a is None and b is None)
        d=date.fromisoformat(day);require(d.isoformat()==day and d<=date.today())
    else:
        require(day is None)
        if precision in ("year","approximate"):require(a is not None and b is None)
        elif precision=="range":require(a is not None and b is not None and a<=b)
        else:require(a is None and b is None)
    string(row["wording"],300,False)


def media(asset):
    string(asset["sha256"],64,False)
    string(asset["image"],350000,False)
    integer(asset["size"],1,512)
    try:
        data=base64.b64decode(asset["image"],validate=True)
        require(base64.b64encode(data).decode("ascii")==asset["image"] and len(data)<=256*1024 and hashlib.sha256(data).hexdigest()==asset["sha256"],"Portrait bytes are invalid.")
        with Image.open(io.BytesIO(data)) as img:
            require(img.format=="JPEG" and img.size==(asset["size"],asset["size"]) and img.mode=="RGB" and set(img.info)<= {"jfif","jfif_version","jfif_unit","jfif_density","dpi"},"Portrait image is not normalized.")
            img.verify()
        with Image.open(io.BytesIO(data)) as img:img.load()
        return data
    except (OSError,ValueError,UnidentifiedImageError,Image.DecompressionBombError) as exc:raise ArchiveError("Portrait image is invalid.") from exc


def validate(extension,people):
    keys(extension,"life_events stories portraits erasures")
    seen=set();n=0
    def records(v,limit=MAX_HISTORY):
        nonlocal n
        result=rows(v,limit);n+=len(result);require(n<=MAX_HISTORY,"R2 archive history is too large.");return result
    def byid(v):
        return unique_map(records(v))
    def actor(row,key="actor"):
        string(row[key],254,False);moment(row["created_at"])
    for e in records(extension["life_events"],MAX_RECORDS):
        keys(e,"id person kind version claims decisions");ident(e["id"]);reference(e["person"],people)
        eid=("life",e["person"],e["id"]);require(eid not in seen);seen.add(eid)
        require(e["kind"] in LifeEvent.Kind.values)
        if e["kind"] in ("birth","death"):
            token=(e["person"],e["kind"]);require(token not in seen);seen.add(token)
        integer(e["version"]);claims=byid(e["claims"]);ds=byid(e["decisions"]);require(bool(claims) and len(ds)==e["version"])
        for c in claims.values():
            keys(c,"id precision wording start_year end_year exact_day source author created_at");date_fields(c,True);string(c["source"],500);actor(c,"author")
        used=set()
        for i,d in enumerate(e["decisions"],1):
            keys(d,"id version preferred shared reason actor created_at");integer(d["version"],i,i);reference(d["preferred"],claims);used.add(d["preferred"]);boolean(d["shared"]);string(d["reason"],500,False);actor(d)
        require(used==set(claims))
    for s in byid(extension["stories"]).values():
        keys(s,"id author version revision_number created_at revisions decisions");seen.add(("story",None,s["id"]));actor(s,"author");integer(s["version"],2);integer(s["revision_number"])
        revs=byid(s["revisions"]);ds=byid(s["decisions"]);require(len(revs)==s["revision_number"] and len(ds)==s["version"]-1)
        for i,r in enumerate(s["revisions"],1):
            keys(r,"id number title narrative narrator source language wording precision start_year end_year recorded_year author created_at participants places")
            integer(r["number"],i,i);actor(r,"author");date_fields(r);optional_integer(r["recorded_year"],1,date.today().year)
            for k,l,blank in (("title",150,False),("narrative",8000,False),("narrator",200,True),("source",500,True),("language",80,True)):string(r[k],l,blank)
            ps=records(r["participants"],20);require(bool(ps));used=set()
            for p in ps:
                keys(p,"person base_revision base_lifecycle");reference(p["person"],people);require(p["person"] not in used);used.add(p["person"])
                integer(p["base_revision"],1,len(people[p["person"]]["revisions"]));integer(p["base_lifecycle"],1,people[p["person"]]["lifecycle"])
            places=byid(r["places"]);require(len(places)<=10)
            for position,p in enumerate(r["places"],1):
                keys(p,"id position wording");integer(p["position"],position,position);string(p["wording"],200,False)
        state="pending";number=1
        for i,d in enumerate(s["decisions"],2):
            keys(d,"id revision version action reason title excerpt attribution places actor created_at");integer(d["version"],i,i);reference(d["revision"],revs);actor(d)
            for k,l in (("reason",500),("title",150),("excerpt",2000),("attribution",200),("places",300)):string(d[k],l)
            if state=="pending" and d["action"] in ("return","stale","approve"):
                state={"return":"returned","stale":"stale","approve":"approved"}[d["action"]];require(revs[d["revision"]]["number"]==number);string(d["reason"],500,False)
                if state=="approved":string(d["title"],150,False);string(d["excerpt"],2000,False)
                else:require(not any(d[k] for k in ("title","excerpt","attribution","places")))
            elif state in ("returned","stale") and d["action"]=="resubmit":
                state="pending";number+=1;require(revs[d["revision"]]["number"]==number);require(not any(d[k] for k in ("title","excerpt","attribution","places")))
            else:raise ArchiveError("Invalid story decision history.")
        require(state=="approved" and number==s["revision_number"])
    used_people=set();image_bytes=0
    for p in records(extension["portraits"],MAX_RECORDS):
        keys(p,"person assets decisions");reference(p["person"],people);require(p["person"] not in used_people);used_people.add(p["person"])
        assets=byid(p["assets"]);ds=byid(p["decisions"]);require(bool(ds))
        for a in assets.values():
            keys(a,"id size sha256 source base_version base_lifecycle review_reason image author reviewer reviewed_at created_at")
            seen.add(("portrait",p["person"],a["id"]));actor(a,"author");string(a["reviewer"],254,False);moment(a["reviewed_at"])
            string(a["source"],500);string(a["review_reason"],500,False);integer(a["base_version"],0,len(ds)-1);integer(a["base_lifecycle"],1,people[p["person"]]["lifecycle"])
            image_bytes+=len(media(a));require(image_bytes<=MAX_BYTES*3//4)
        used=set()
        for i,d in enumerate(p["decisions"],1):
            keys(d,"id portrait version reason actor created_at");integer(d["version"],i,i);string(d["reason"],500,False);actor(d)
            if d["portrait"] is not None:
                reference(d["portrait"],assets);require(d["portrait"] not in used);used.add(d["portrait"])
                require(assets[d["portrait"]]["base_version"]==i-1)
        require(used==set(assets))
    receipts=set()
    for r in byid(extension["erasures"]).values():
        keys(r,"id kind target subject actor created_at");require(r["kind"] in KINDS);ident(r["target"]);actor(r)
        if r["kind"]=="story":require(r["subject"] is None)
        else:reference(r["subject"],people)
        token=(r["kind"],r["subject"],r["target"]);require(token not in seen and token not in receipts);receipts.add(token)


def restore(extension,workspace,pm,actor):
    def create(model,row,**kwargs):
        obj=model.objects.create(logical_id=row["id"],**kwargs)
        model.objects.filter(pk=obj.pk).update(created_at=moment(row["created_at"]))
        return obj
    for e in extension["life_events"]:
        event=LifeEvent.objects.create(logical_id=e["id"],person=pm[e["person"]],kind=e["kind"],version=e["version"])
        claims={}
        for c in e["claims"]:
            claims[c["id"]]=create(LifeClaim,c,event=event,author=actor,origin_author=c["author"],exact_day=c["exact_day"],**{k:c[k] for k in CLAIM})
        for d in e["decisions"]:
            create(LifeDecision,d,event=event,preferred=claims[d["preferred"]],operation=uuid.uuid4(),actor=actor,origin_actor=d["actor"],version=d["version"],shared=d["shared"],reason=d["reason"])
    for s in extension["stories"]:
        story=create(FamilyStory,s,workspace=workspace,author=actor,origin_author=s["author"],status="approved",version=s["version"],revision_number=s["revision_number"])
        rs={}
        for r in s["revisions"]:
            revision=rs[r["id"]]=create(StoryRevision,r,story=story,number=r["number"],author=actor,origin_author=r["author"],**{k:r[k] for k in STORY})
            StoryParticipant.objects.bulk_create([StoryParticipant(revision=revision,person=pm[p["person"]],base_revision=p["base_revision"],base_lifecycle=p["base_lifecycle"]) for p in r["participants"]])
            StoryPlace.objects.bulk_create([StoryPlace(revision=revision,logical_id=p["id"],position=p["position"],wording=p["wording"]) for p in r["places"]])
        for d in s["decisions"]:
            create(StoryDecision,d,story=story,revision=rs[d["revision"]],actor=actor,origin_actor=d["actor"],**{k:d[k] for k in DECISION})
    for p in extension["portraits"]:
        person=pm[p["person"]];assets={}
        for a in p["assets"]:
            assets[a["id"]]=create(PortraitAsset,a,person=person,author=actor,origin_author=a["author"],reviewer=actor,origin_reviewer=a["reviewer"],status="approved",reviewed_at=moment(a["reviewed_at"]),image=media(a),**{k:a[k] for k in ASSET})
        for d in p["decisions"]:
            create(PortraitDecision,d,person=person,portrait=assets.get(d["portrait"]),actor=actor,origin_actor=d["actor"],version=d["version"],reason=d["reason"])
    for r in extension["erasures"]:
        create(ErasureReceipt,r,workspace=workspace,subject=pm.get(r["subject"]),kind=r["kind"],target_logical_id=r["target"],operation=uuid.uuid4(),actor=actor,origin_actor=r["actor"])
