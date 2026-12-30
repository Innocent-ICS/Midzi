"""Compare current permitted evidence at two end-of-year cutoffs, without writes."""
from django.db.models import F, Exists, OuterRef
from django.db.models.functions import ExtractYear
from django.urls import reverse
from .historical import with_history,snapshot,_bounded,HistoryLimit
from .temporal import INCLUDED,EXCLUDED,UNCERTAIN,DateEvidence,occurred

MAX_EVENTS=30000
MAX_STORIES=10000


def pair(data):
    """Comparison years are independent of the originating graph's year."""
    raw=[str(data.get(k,"")).strip() for k in ("compare_from","compare_to")]
    mode=data.get("compare_uncertain","show")
    if not all(v.isascii() and v.isdigit() and len(v)<=4 for v in raw):return {}
    a,b=map(int,raw)
    if not 1<=a<b<=9999 or mode not in ("show","hide"):return {}
    return {"compare_from":a,"compare_to":b,"compare_uncertain":mode}


def classify(a,b,*,occurrence=False):
    if occurrence and (a==INCLUDED or b==EXCLUDED):return None
    if a==EXCLUDED and b==INCLUDED:return ("definite","Occurred by later year" if occurrence else "Present by later year")
    if a==INCLUDED and b==EXCLUDED:return ("definite","Ended by later year")
    if UNCERTAIN in (a,b):return ("uncertain","Change not established")
    return None


def compare(member,first,last,*,show_uncertain=True,selection=None,group=None,family=None,edition=None):
    from .navigation import safe_profiles,permitted_links
    from .lines import heads_for
    from .models import LifeDecision,LifeEvent,StoryParticipant,ProfileRevision
    from .stories import public_decisions,date_label
    from .publications import shared_member
    from . import groups,selections
    import uuid

    dates=pair({"compare_from":first,"compare_to":last})
    if not dates:raise ValueError("Choose two years in chronological order.")
    first,last=dates["compare_from"],dates["compare_to"]
    if selection and group:raise ValueError("Choose only one saved scope.")
    # Pinned published vocabulary and shared choices never acquire steward-only evidence.
    viewer=shared_member(member) if edition or (group and group.shared) or (selection and selection.shared) else member
    a,b=(with_history(viewer,year,True) for year in (first,last))
    sa,sb=snapshot(a),snapshot(b)
    profiles={p["person_id"]:p for p in _bounded(safe_profiles(viewer,historical=False).order_by("person_id"),10000)}
    names={pid:p["name"] for pid,p in profiles.items()}
    known=set(sa.people)&set(sb.people)
    scope_known=set(known);scope_possible=set(known);scope_edges=None;notes=[]
    if selection or group:
        scope_known=set();scope_possible=set();scope_edges=set()
        current=groups.result_for(viewer,group) if group else selections.result_for(viewer,selection)
        if group and (current["missing"] or current["partial"]) or selection and (current["limited"] or current["unavailable"] or current["missing_explicit"]):
            raise HistoryLimit("The selected scope is unavailable or incomplete. No comparison was returned.")
        if family and (not group or family not in current["family_scopes"]):raise ValueError("The selected family is unavailable.")
        for v,year in ((a,first),(b,last)):
            r=groups.result_for(v,group) if group else selections.result_for(v,selection)
            if group:
                if r["partial"] or r["missing"] or not r["connected"]:
                    notes.append(f"Selected group evidence is incomplete or the exact join is unavailable at the end of {year}. No substitute join was used.")
                if family:
                    r=r["family_scopes"].get(family)
                    if r is None:raise HistoryLimit("The selected family scope is unavailable.")
            if "limited" in r and (r["limited"] or r["unavailable"] or r["missing_explicit"]):
                notes.append(f"Selected family evidence is incomplete at the end of {year}.")
            for m in r["members"]:
                pid=m["person"]["id"]
                scope_possible.add(pid)
                uncertain=m.get("uncertain_membership",False)
                if "families" in m:uncertain=all(x.get("uncertain",False) for x in m["families"])
                if not uncertain:scope_known.add(pid)
            scope_edges.update(uuid.UUID(e["id"]) for e in r["edges"])
        known&=scope_possible
    out={"definite":[],"uncertain":[],"notes":notes,"scope_name":group.name if group else selection.name if selection else "Workspace"}
    if family:out["scope_name"]+=" · Selected family"
    def add(kind,ident,title,change,old,new,route,args,people=(),date=""):
        if change is None:return
        category,label=change
        if category=="definite" and people and not all(p in scope_known for p in people):
            category,label="uncertain","Scope membership uncertain"
        if category=="uncertain" and not show_uncertain:return
        labels={INCLUDED:"Occurred" if kind in ("life","story","birth","death") else "Active",
                EXCLUDED:"Not yet occurred" if kind in ("life","story","birth","death") else "Not active",UNCERTAIN:"Uncertain"}
        out[category].append({"before_label":labels[old],"after_label":labels[new],"kind":kind,"id":ident,"title":title,"change":label,"before":old.value,"after":new.value,
            "url":reverse(route,args=[member.workspace_id,*args]),"date":date})
    for pid in known:
        p,q=sa.people[pid],sb.people[pid]
        add("birth",pid,names[pid]+" · Birth / presence",classify(p.presence,q.presence,occurrence=True),p.presence,q.presence,"profile",[pid],(pid,))
        # Death is a separate occurrence, not removal of the person.
        if profiles[pid]["status"]==ProfileRevision.Status.DECEASED:
            add("death",pid,names[pid]+" · Death",classify(p.death,q.death,occurrence=True),p.death,q.death,"profile",[pid],(pid,))
    columns=("basis",) if viewer.is_steward else ("visible_basis",)
    links=_bounded(permitted_links(viewer,historical=False).filter(from_person_id__in=known,to_person_id__in=known)
        .values("pk","kind","from_person_id","to_person_id","union_kind",*columns).order_by("pk"),30000)
    for r in links:
        ident=r["pk"]
        if ident not in sa.links or ident not in sb.links or (scope_edges is not None and ident not in scope_edges):continue
        old,new=sa.links[ident],sb.links[ident]
        label={"care":"Care","recognized":"Recognized relationship","parentage":"Adoptive parentage" if r[columns[0]]=="adoptive" else "Parentage",
               "partnership":"Marriage" if r["union_kind"]=="marriage" else "Partnership"}[r["kind"]]
        p,q=r["from_person_id"],r["to_person_id"]
        add("relationship",ident,label+" · "+names[p]+" / "+names[q],classify(old,new),old,new,"relationship",[ident],(p,q))
    for r in _bounded(heads_for(viewer,historical=False).filter(person_id__in=known).values("pk","person_id").order_by("pk"),30000):
        ident,p=r["pk"],r["person_id"]
        if ident not in sa.heads or ident not in sb.heads:continue
        old,new=sa.heads[ident],sb.heads[ident]
        add("head",ident,names[p]+" · Family head",classify(old,new),old,new,"head-detail",[ident],(p,))
    # Birth and death above already represent these same identities' occurrences.
    # Other events use current decisions, with no correction/recording timestamp.
    events=LifeDecision.objects.filter(event__person_id__in=known,event__person__workspace=member.workspace,
        version=F("event__version"),preferred__event_id=F("event_id")).exclude(event__kind__in=("birth","death"))
    if not viewer.is_steward:events=events.filter(shared=True)
    events=events.annotate(day_year=ExtractYear("preferred__exact_day")).values("event_id","event__person_id","event__kind",
        "preferred__precision","preferred__start_year","preferred__end_year","day_year").order_by("event_id")
    for r in _bounded(events,MAX_EVENTS):
        p,ident=r["event__person_id"],r["event_id"]
        precision=r["preferred__precision"];start=r["day_year"] if precision=="day" else r["preferred__start_year"]
        end=r["preferred__end_year"];e=DateEvidence(precision,start,end)
        old,new=occurred(first,e),occurred(last,e)
        add("life",ident,names[p]+" · "+LifeEvent.Kind(r["event__kind"]).label,classify(old,new,occurrence=True),old,new,"life-event",[p,ident],(p,),date_label(precision,start,end))
    stories=public_decisions(viewer).filter(revision__participants__person_id__in=known).annotate(
        certain_scope=Exists(StoryParticipant.objects.filter(revision_id=OuterRef("revision_id"),person_id__in=scope_known))).values("story_id","title","certain_scope",
        "revision__precision","revision__start_year","revision__end_year").distinct().order_by("story_id")
    for r in _bounded(stories,MAX_STORIES):
        precision,start,end=(r["revision__"+k] for k in ("precision","start_year","end_year"))
        e=DateEvidence(precision,start,end);old,new=occurred(first,e),occurred(last,e)
        change=classify(old,new,occurrence=True)
        if change and change[0]=="definite" and not r["certain_scope"]:change=("uncertain","Scope membership uncertain")
        add("story",r["story_id"],r["title"],change,old,new,"story",[r["story_id"]],date=date_label(precision,start,end))
    for category in ("definite","uncertain"):
        out[category].sort(key=lambda r:(r["kind"],r["title"].casefold(),str(r["id"])))
    return out
