"""Bounded, read-only connection proofs over the permitted primitive graph."""
import uuid
from collections import defaultdict
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.db.models import Q,Exists,OuterRef
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET
from .access import membership_for
from .models import ProfileRevision
from .navigation import permitted_links,safe_profiles,public_person,relationship_label,visible_period

TYPES=(("parentage","Parentage"),("marriage","Marriage"),("partnership","Other or unspecified partnership"),
       ("former","Include former unions"),("care","Care"),("recognized","Recognized relationships"))
DEFAULT=("parentage","marriage","partnership")
MAX_DEPTH=8
MAX_PATHS=12
MAX_STATES=2400
MAX_FRONTIER=400
MAX_EDGE_READ=3600

def parse_query(data):
    def ident(key):
        try:return str(uuid.UUID(data.get(key,"")))
        except (ValueError,TypeError,AttributeError):return ""
    try:depth=max(1,min(MAX_DEPTH,int(data.get("path_depth",4))))
    except (TypeError,ValueError):depth=4
    if hasattr(data,"getlist") and data.get("path_form")=="1":
        requested=data.getlist("path_type")
    else:requested=data.get("path_links",",".join(DEFAULT)).split(",")
    types=tuple(k for k,_ in TYPES if k in requested)
    return {"path_from":ident("path_from"),"path_to":ident("path_to"),"path_depth":depth,"path_links":",".join(types)}

def return_path_context(member,data):
    query=parse_query(data)
    if not query["path_from"] or not query["path_to"]:return {}
    if safe_profiles(member,historical=False).filter(person_id__in={query["path_from"],query["path_to"]}).count()!=len({query["path_from"],query["path_to"]}):return {}
    from .family_lists import return_family_context,parse_state
    from .historical import origin_state,parse_history
    family=return_family_context(member,data)
    qs=urlencode({**origin_state(member,data),**(parse_state(data,member) if family else {}),**parse_history(data)[0],**query})
    return {"return_path":reverse("connection-paths",args=[member.workspace_id])+"?"+qs,"path_query":qs}

def eligible_links(member,types):
    """Apply membership, endpoint validity, and public period policy before traversal."""
    query=permitted_links(member).annotate(
        profile_from=Exists(ProfileRevision.objects.filter(person_id=OuterRef("from_person_id"))),
        profile_to=Exists(ProfileRevision.objects.filter(person_id=OuterRef("to_person_id"))),
    ).filter(profile_from=True,profile_to=True)
    choices=Q(pk__in=[])
    if "parentage" in types:choices|=Q(kind="parentage")
    if "marriage" in types:choices|=Q(kind="partnership",union_kind="marriage")
    if "partnership" in types:choices|=Q(kind="partnership")&~Q(union_kind="marriage")
    if "care" in types:choices|=Q(kind="care")
    if "recognized" in types:choices|=Q(kind="recognized")
    query=query.filter(choices)
    from .historical import history_scope
    if "former" not in types and not history_scope(member):
        query=query.exclude(kind="partnership",end_state="ended") if member.is_steward else query.exclude(kind="partnership",end_state="ended",period_shared=True)
    return query

def step_for(member,edge,source,target):
    label=relationship_label(edge,source,member)
    basis=role=period=""
    if edge.kind=="parentage":
        basis=(edge.basis if member.is_steward else edge.visible_basis).capitalize()
        role=(edge.parent_role if member.is_steward else edge.visible_role).capitalize()
    if edge.kind in ("partnership","care") and edge.extended and (member.is_steward or edge.period_shared):
        from .connections import period_label
        period=period_label(*visible_period(member,edge))
    from .historical import reviewed_period
    period=reviewed_period(member,edge) or period
    return {"id":str(edge.pk),"from":str(source),"to":str(target),"label":label,"kind":edge.kind,
            **({"uncertain":edge.history_uncertain} if hasattr(edge,"history_uncertain") else {}),
            "direction":"forward" if edge.from_person_id==source else "reverse","basis":basis,"role":role,"period":period}

def find_paths(member,start,target,depth,types):
    def result(status,paths=(),limited=False,reason=""):
        return {"status":status,"paths":list(paths),"limited":limited,"reason":reason}
    try:start,target=uuid.UUID(str(start)),uuid.UUID(str(target))
    except (ValueError,TypeError):return result("unavailable")
    depth=max(1,min(MAX_DEPTH,depth))
    endpoints={start,target}
    if safe_profiles(member).filter(person_id__in=endpoints).count()!=len(endpoints):return result("unavailable")
    if start==target:return result("same")
    query=eligible_links(member,types)
    # Cache adjacency only for reached people. Stop explicitly at the first
    # exhausted computation budget rather than calling a partial search complete.
    neighbors=defaultdict(list)
    loaded=set()
    edge_reads=0
    def load(ids):
        nonlocal edge_reads
        pending=set(ids)-loaded
        if not pending:return True
        remaining=MAX_EDGE_READ-edge_reads
        if remaining<=0:return False
        rows=list(query.filter(Q(from_person_id__in=pending)|Q(to_person_id__in=pending)).order_by("pk")[:remaining+1])
        if len(rows)>remaining:return False
        edge_reads+=len(rows)
        for edge in rows:
            if edge.from_person_id in pending:neighbors[edge.from_person_id].append((edge.to_person_id,edge))
            if edge.to_person_id in pending:neighbors[edge.to_person_id].append((edge.from_person_id,edge))
        loaded.update(pending)
        return True
    frontier=[((start,),())];proofs=[];states=1;limited=False;reason=""
    for distance in range(depth+1):
        if not frontier:break
        if not load([p[-1] for p,_ in frontier]):
            limited=True;reason="Search resource limit reached.";break
        if distance==depth:
            if any(other not in people for people,_ in frontier for other,_ in neighbors[people[-1]]):
                limited=True;reason="The selected hop limit was reached."
            break
        following=[]
        for people,steps in frontier:
            for other,edge in neighbors[people[-1]]:
                if other in people:continue
                states+=1
                if states>MAX_STATES:
                    limited=True;reason="Search resource limit reached.";break
                next_people=people+(other,)
                next_steps=steps+(step_for(member,edge,people[-1],other),)
                if other==target:
                    if len(proofs)>=MAX_PATHS:
                        limited=True;reason="The alternative-route limit was reached.";break
                    proofs.append((next_people,next_steps))
                else:
                    if len(following)>=MAX_FRONTIER:
                        limited=True;reason="Search resource limit reached.";break
                    following.append((next_people,next_steps))
            if limited:break
        if limited:break
        frontier=following
    ids={p for people,_ in proofs for p in people}
    records={r["id"]:r for r in map(public_person,safe_profiles(member).filter(person_id__in=ids))}
    paths=[]
    for people,steps in proofs:
        if not all(p in records for p in people):
            limited=True;reason="A record changed during search. Search again.";continue
        paths.append({"people":[records[p] for p in people],"steps":list(steps),"length":len(steps),**({"uncertain":any(s.get("uncertain") for s in steps)} if any("uncertain" in s for s in steps) else {}),
                      "hops":[{"person":records[p],"step":steps[i] if i<len(steps) else None} for i,p in enumerate(people)]})
    paths.sort(key=lambda p:(p["length"],tuple(s["id"] for s in p["steps"])))
    return result("found" if paths else "limited" if limited else "no_path",paths,limited,reason)

@login_required
@require_GET
def paths(request,workspace_id):
    member=membership_for(request,workspace_id)
    query=parse_query(request.GET)
    from .historical import parse_history,origin_state,view_member,read_issue,HistoryLimit
    from .family_lists import return_family_context,parse_state
    family=return_family_context(member,request.GET)
    pass_through={**origin_state(member,request.GET),**(parse_state(request.GET,member) if family else {}),**parse_history(request.GET)[0]}
    state={**pass_through,**query}
    if parse_history(request.GET)[1]:return read_issue(request,member,state,"Connection paths",invalid=True)
    viewer=view_member(member,state)
    try:return _paths(request,workspace_id,viewer,query,pass_through,family)
    except HistoryLimit:return read_issue(request,member,state,"Connection paths",limit=True)


def _paths(request,workspace_id,member,query,pass_through,family):
    from .historical import controls_context
    from .navigation import return_context
    types=query["path_links"].split(",") if query["path_links"] else []
    # Read only safe profile fields; no raw source, private descriptors or exact dates.
    options=[public_person(row) for row in safe_profiles(member).order_by("name","person_id")]
    requested=bool(request.GET.get("path_from") and request.GET.get("path_to"))
    outcome=find_paths(member,query["path_from"],query["path_to"],query["path_depth"],types) if requested else None
    reverse_query={**query,"path_from":query["path_to"],"path_to":query["path_from"]}
    state={**pass_through,**query}
    return render(request,"paths.html",{**family,"workspace":member.workspace,"member":member,"query":query,"options":options,
        "filters":[{"key":key,"label":label,"checked":key in types} for key,label in TYPES],"result":outcome,
        "depths":range(1,MAX_DEPTH+1),"path_query":urlencode(state),"reverse_query":urlencode({**pass_through,**reverse_query}),"family_state":pass_through,"state":state,**controls_context(state),**{k:v for k,v in return_context(member,state).items() if k in ("return_tree","return_network","tree_query")},"from_unavailable":bool(query["path_from"] and query["path_from"] not in {str(p["id"]) for p in options}),"to_unavailable":bool(query["path_to"] and query["path_to"] not in {str(p["id"]) for p in options})})
