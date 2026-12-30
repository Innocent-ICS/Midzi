"""Complete permitted family lists, independently of the bounded canvas."""
import uuid
from collections import defaultdict
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET
from .access import membership_for
from .navigation import safe_profiles,public_person,ROLE_ORDER
from .paths import eligible_links,step_for,TYPES,DEFAULT

DEFAULT_BUDGET=2000
BUDGETS=(2000,5000,10000)
MAX_IMMEDIATE_EDGES=15000
PAGE_SIZE=30
CHUNK=200

def parse_state(data,member=None):
    try:focus=str(uuid.UUID(data.get("family_focus","")))
    except (TypeError,ValueError,AttributeError):focus=""
    raw=data.get("family_scope","immediate")
    scope=raw if raw in ("immediate","extended") else "immediate"
    if hasattr(data,"getlist") and data.get("family_form")=="1":types=data.getlist("family_type")
    else:types=data.get("family_links",",".join(DEFAULT)).split(",")
    types=tuple(key for key,_ in TYPES if key in types)
    try:budget=int(data.get("family_budget",DEFAULT_BUDGET))
    except (ValueError,TypeError):budget=DEFAULT_BUDGET
    if budget not in BUDGETS:budget=DEFAULT_BUDGET
    try:page=max(1,min(10000,int(data.get("family_page",1))))
    except (ValueError,TypeError):page=1
    from .historical import parse_history,origin_state
    origin=origin_state(member,data) if member else {}
    return {**origin,**parse_history(data)[0],"family_focus":focus,"family_scope":scope,"family_links":",".join(types),"family_budget":budget,"family_page":page}

def return_family_context(member,data):
    if not data.get("family_focus"):return {}
    state=parse_state(data,member)
    if not state["family_focus"] or not safe_profiles(member,historical=False).filter(person_id=state["family_focus"]).exists():return {}
    return {"return_family":reverse("family-list",args=[member.workspace_id])+"?"+urlencode(state),"family_query":urlencode(state)}

def immediate_set(member,query,focus):
    by_person=defaultdict(lambda:{"roles":set(),"evidence":[],"shared_parents":set()})
    remaining=MAX_IMMEDIATE_EDGES
    direct=list(query.filter(Q(from_person_id=focus)|Q(to_person_id=focus)).order_by("pk")[:remaining+1])
    limited=len(direct)>remaining
    parents=set();parent_uncertain={}
    for edge in direct[:remaining]:
        other=edge.to_person_id if edge.from_person_id==focus else edge.from_person_id
        if other==focus:continue
        entry=by_person[other];step=step_for(member,edge,focus,other)
        entry["roles"].add(step["label"]);entry["evidence"].append(step)
        if edge.kind=="parentage" and edge.to_person_id==focus:
            parents.add(other);parent_uncertain[other]=parent_uncertain.get(other,True) and bool(step.get("uncertain",False))
    remaining-=min(remaining,len(direct))
    # The sibling rule is eligible shared parentage, not a new edge.
    if parents and not limited:
        ordered_parents=sorted(parents)
        for i in range(0,len(ordered_parents),CHUNK):
            batch=ordered_parents[i:i+CHUNK]
            rows=list(query.filter(kind="parentage",from_person_id__in=batch).exclude(to_person_id=focus).order_by("pk")[:remaining+1])
            for edge in rows[:remaining]:
                entry=by_person[edge.to_person_id];entry["roles"].add("Sibling");entry["shared_parents"].add(edge.from_person_id)
                uncertainty=entry.setdefault("parent_uncertainty",{})
                uncertainty[edge.from_person_id]=uncertainty.get(edge.from_person_id,True) and (parent_uncertain[edge.from_person_id] or bool(getattr(edge,"history_uncertain",False)))
            if len(rows)>remaining:limited=True;break
            remaining-=len(rows)
    return dict(by_person),limited

def reachable_set(member,query,focus,budget):
    """Expand each discovered person once; keep a reproducible shortest witness."""
    visited={focus:{"distance":0,"via_marriage":False,"previous":None,"step":None}}
    frontier=[focus];edge_reads=0;edge_budget=min(100000,budget*12+1000);limited=False
    while frontier and not limited:
        following=[]
        for i in range(0,len(frontier),CHUNK):
            batch=frontier[i:i+CHUNK];active=set(batch)
            remaining=edge_budget-edge_reads
            rows=list(query.filter(Q(from_person_id__in=batch)|Q(to_person_id__in=batch)).order_by("pk")[:remaining+1])
            for edge in rows[:remaining]:
                for origin,other in ((edge.from_person_id,edge.to_person_id),(edge.to_person_id,edge.from_person_id)):
                    if origin not in active or other in visited:continue
                    if len(visited)>=budget:
                        limited=True;break
                    prior=visited[origin]
                    visited[other]={"distance":prior["distance"]+1,"previous":origin,
                        "step":step_for(member,edge,origin,other),
                        "via_marriage":prior["via_marriage"] or (edge.kind=="partnership" and edge.union_kind=="marriage"),"uncertain":bool(prior.get("uncertain") or getattr(edge,"history_uncertain",False))}
                    following.append(other)
                if limited:break
            edge_reads+=min(remaining,len(rows))
            if len(rows)>remaining:limited=True
            if limited:break
        frontier=following
    return visited,limited

def describe_witness(member,visited,focus,trace,page_number):
    if trace not in visited or trace==focus:return None
    chain=[];current=trace
    while current!=focus:
        entry=visited[current];chain.append((entry["previous"],current,entry["step"]));current=entry["previous"]
    chain.reverse()
    page=Paginator(chain,PAGE_SIZE).get_page(page_number)
    ids={p for a,b,_ in page for p in (a,b)}
    people={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=ids))}
    return {"length":len(chain),"page":page,"steps":[{"from_person":people[a],"to_person":people[b],"step":step} for a,b,step in page if a in people and b in people]}

@login_required
@require_GET
def family_list(request,workspace_id):
    member=membership_for(request,workspace_id)
    state=parse_state(request.GET,member)
    from .historical import parse_history,view_member,read_issue,HistoryLimit
    if request.GET.get("family_focus") and (not state["family_focus"] or not safe_profiles(member,historical=False).filter(person_id=state["family_focus"]).exists()):raise Http404
    if parse_history(request.GET)[1]:return read_issue(request,member,state,"Family relatives",invalid=True)
    viewer=view_member(member,state)
    try:
        if "year" in state and state["family_focus"] and not safe_profiles(viewer).filter(person_id=state["family_focus"]).exists():
            return read_issue(request,member,state,"Family relatives",unavailable=True)
        return _family_list(request,workspace_id,viewer,state)
    except HistoryLimit:return read_issue(request,member,state,"Family relatives",limit=True)


def _family_list(request,workspace_id,member,state):
    from .historical import controls_context,origin_state
    from .navigation import return_context
    if state["family_focus"]:
        row=safe_profiles(member).filter(person_id=state["family_focus"]).first()
        if not row:raise Http404
    else:
        if request.GET.get("family_focus"):raise Http404
        row=safe_profiles(member).order_by("name","person_id").first()
    if not row:return render(request,"family_list.html",{"workspace":member.workspace,"state":state,**controls_context(state)})
    focus=public_person(row);ident=focus["id"];state["family_focus"]=str(ident)
    types=state["family_links"].split(",") if state["family_links"] else []
    query=eligible_links(member,types)
    immediate,immediate_limited=immediate_set(member,query,ident)
    visited={ident:{"distance":0,"via_marriage":False}};extended_limited=False
    if not immediate_limited:visited,extended_limited=reachable_set(member,query,ident,state["family_budget"])
    extended=set(visited)-{ident}-immediate.keys() if not immediate_limited else set()
    chosen=set(immediate) if state["family_scope"]=="immediate" else extended
    rows=safe_profiles(member).filter(person_id__in=chosen).order_by("name","person_id")
    page=Paginator(rows,PAGE_SIZE).get_page(state["family_page"]);state["family_page"]=page.number
    contexts=urlencode(state)
    records=[]
    page_ids={row["person_id"] for row in page}
    parents={p for pk in page_ids if pk in immediate for p in immediate[pk]["shared_parents"]}
    predecessors={visited[pk]["previous"] for pk in page_ids if pk in extended}
    # Fetch only permitted evidence names needed for this page.
    people={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=parents|predecessors))}
    for row in page:
        person=public_person(row);pk=person["id"]
        route=visited.get(pk)
        if pk in immediate:
            entry=immediate[pk]
            person.update(roles=sorted(entry["roles"],key=lambda role:ROLE_ORDER.index(role) if role in ROLE_ORDER else len(ROLE_ORDER)),
                shared_parents=sorted([{**people[p],"uncertain_witness":entry.get("parent_uncertainty",{}).get(p,False)} for p in entry["shared_parents"] if p in people],key=lambda x:x["name"].casefold()),
                evidence=entry["evidence"],uncertain_route=bool(route and route.get("uncertain")),distance=route["distance"] if route else 2 if "Sibling" in entry["roles"] and not entry["evidence"] else 1)
        else:
            person.update(distance=route["distance"],uncertain_route=route.get("uncertain",False),via_marriage=route["via_marriage"],previous=people.get(route["previous"]),evidence=[route["step"]])
        distance=person["distance"]
        person["path_url"]=reverse("connection-paths",args=[workspace_id])+"?"+urlencode({
            "path_from":ident,"path_to":pk,"path_depth":min(8,max(4,distance)),"path_links":state["family_links"],**state})
        person["witness_url"]="?"+urlencode({**state,"family_trace":pk})
        person["perspective_url"]="?"+urlencode({**state,"family_focus":pk,"family_page":1})
        records.append(person)
    trace=None;trace_id=""
    if state["family_scope"]=="extended" and not immediate_limited:
        try:t=uuid.UUID(request.GET.get("family_trace",""))
        except (ValueError,TypeError,AttributeError):t=None
        if t in extended:
            trace=describe_witness(member,visited,ident,t,request.GET.get("trace_page",1));trace_id=str(t)
    counts={"immediate":len(immediate),"extended":len(extended),"reachable":len(visited)-1}
    return render(request,"family_list.html",{"workspace":member.workspace,"focus":focus,"state":state,"family_query":contexts,
        **controls_context(state),"family_passthrough":{k:v for k,v in state.items() if k not in ("family_focus","family_scope","family_links","family_budget","family_page")},**{k:v for k,v in return_context(member,state).items() if k in ("return_tree","return_network","tree_query")},
        "immediate_query":urlencode({**state,"family_scope":"immediate","family_page":1}),
        "extended_query":urlencode({**state,"family_scope":"extended","family_page":1}),
        "filters":[{"key":k,"label":v,"checked":k in types} for k,v in TYPES],"budgets":BUDGETS,"records":records,"page":page,
        "coverage":{"limited":immediate_limited or extended_limited,"immediate_limited":immediate_limited,"extended_limited":extended_limited,**counts},
        "trace":trace,"trace_query":urlencode({**state,"family_trace":trace_id}) if trace else ""})
