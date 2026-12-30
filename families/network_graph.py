"""Bounded identity network over permitted recorded links; never synthesizes edges."""
from collections import defaultdict,deque
from django.db.models import Q
from .navigation import MAX_NODES,MAX_EDGES,MAX_DEPTH,safe_profiles,public_person
from .paths import TYPES,eligible_links,step_for
from django.http import Http404

NETWORK_TYPES=tuple(k for k,_ in TYPES if k!="former")
MAX_EDGE_READ=3600

def network_edge(step):
    label={"parentage":"Parentage","care":"Care","recognized":"Recognized relationship",
           "partnership":"Marriage" if step["label"]=="Spouse" else "Partnership"}[step["kind"]]
    if step["kind"]=="parentage" and step.get("basis")=="Adoptive":label="Adoptive parentage"
    return {**step,"label":label}

def distances(graph):
    adjacent=defaultdict(set);distance={graph["focus"]:0};queue=deque(distance)
    for e in graph["edges"]:
        adjacent[e["from"]].add(e["to"]);adjacent[e["to"]].add(e["from"])
    while queue:
        u=queue.popleft()
        for v in sorted(adjacent[u]):
            if v not in distance:distance[v]=distance[u]+1;queue.append(v)
    unknown=max(distance.values(),default=0)+1
    for n in graph["nodes"]:
        hop=distance.get(n["id"])
        n["hop"]=hop
        n["generation"]=unknown if hop is None else hop
    graph["nodes"].sort(key=lambda n:(n["generation"],n["name"].casefold(),n["id"]))
    graph["network"]=True
    return graph

def full(member,focus,depth):
    row=safe_profiles(member).filter(person_id=focus).first()
    if not row:raise Http404
    selected={focus:public_person(row)}
    query=eligible_links(member,NETWORK_TYPES)
    frontier=[focus];bounded=False;reads=0
    for _ in range(depth):
        if not frontier:break
        remaining=MAX_EDGE_READ-reads
        rows=list(query.filter(Q(from_person_id__in=frontier)|Q(to_person_id__in=frontier)).order_by("pk")[:remaining+1])
        if len(rows)>remaining:bounded=True;rows=rows[:remaining]
        reads+=len(rows)
        candidates={p for e in rows for p in (e.from_person_id,e.to_person_id)}-selected.keys()
        capacity=MAX_NODES-len(selected)
        profiles=list(safe_profiles(member).filter(person_id__in=candidates).order_by("name","person_id")[:capacity+1])
        if len(profiles)>capacity:bounded=True
        frontier=[]
        for row in profiles[:capacity]:
            p=public_person(row);selected[p["id"]]=p;frontier.append(p["id"])
        if bounded:break
    rows=list(query.filter(from_person_id__in=selected,to_person_id__in=selected).order_by("pk")[:MAX_EDGES+1])
    bounded=bounded or len(rows)>MAX_EDGES
    edges=[network_edge(step_for(member,e,e.from_person_id,e.to_person_id)) for e in rows[:MAX_EDGES]]
    nodes=[{**p,"id":str(p["id"]),"roles":[]} for p in selected.values()]
    return distances({"focus":str(focus),"nodes":nodes,"edges":edges,"bounded":bounded,"depth":depth,"max_depth":MAX_DEPTH})

def scoped(graph,result):
    # Selection/group projection already enforces the underlying recipe, identity and
    # bounded membership. Enrich exact displayed link IDs from those safe steps only.
    allowed={e["id"]:e for e in result["edges"]}
    graph["edges"]=[{**e,**network_edge(allowed[e["id"]])} for e in graph["edges"]]
    return distances(graph)

def list_edges(graph):
    names={n["id"]:n["name"] for n in graph["nodes"]}
    return [{**e,"from_name":names[e["from"]],"to_name":names[e["to"]],"reference":e["id"][:8]} for e in graph["edges"]]
