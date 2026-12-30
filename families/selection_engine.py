"""Bounded branch membership over permitted evidence; no deduced or duplicated people."""
import uuid
from collections import defaultdict
from django.db.models import Q
from .navigation import safe_profiles,public_person
from .paths import eligible_links,step_for

DIRECTIONS=(("descendants","Descendants"),("ancestors","Ancestors"),("both","Ancestors and descendants"),("manual","Manual members only"))
BASES=(("all","All recorded bases"),("birth","Birth"),("adoptive","Adoptive"),("other","Other"),("unspecified","Explicitly unspecified"))
ROLES=(("","Any recorded role"),("father","Father role"),("mother","Mother role"),("other","Other role"),("unspecified","Explicitly unspecified"))
ORIGINS=(("all","All origins"),("within","Within family"),("outside","Outside family"),("unknown","Reported unknown"),("unrecorded","Not recorded"))
DEPTHS=[(str(n),str(n)+" generation"+("s" if n!=1 else "")) for n in range(0,21)]+[("all","All reachable generations (bounded)")]
MAX_MEMBERS=2000
MAX_EDGES_READ=20000
MAX_MANUAL=200
CHUNK=200

def normalize(recipe):
    if type(recipe) is not dict or set(recipe)!={"root","direction","depth","bases","role","origins","care","partners","includes","excludes"}:raise ValueError("Invalid family recipe.")
    def ident(v):
        if type(v) is not str or str(uuid.UUID(v))!=v:raise ValueError("Invalid selected person.")
        return v
    d=recipe["direction"]
    if d not in dict(DIRECTIONS):raise ValueError("Select a direction.")
    root=recipe["root"]
    if d=="manual":root=None
    else:root=ident(root)
    depth=recipe["depth"]
    if depth is not None and (type(depth) is not int or not 0<=depth<=20):raise ValueError("Choose a bounded generation depth.")
    def choices(v,allowed):
        if type(v) is not list or not v or any(type(x) is not str or x not in dict(allowed) for x in v):raise ValueError("Select eligible relationship filters.")
        if "all" in v and len(set(v))!=1:raise ValueError("Choose all or a specific subset, not both.")
        return [k for k,_ in allowed if k in v]
    bases=choices(recipe["bases"],BASES);origins=choices(recipe["origins"],ORIGINS)
    if recipe["role"] not in dict(ROLES):raise ValueError("Invalid parent role.")
    if type(recipe["care"]) is not bool or type(recipe["partners"]) is not bool:raise ValueError("Choose valid relationship options.")
    def persons(v):
        if type(v) is not list or len(v)>MAX_MANUAL:raise ValueError("Too many explicit people.")
        return sorted(set(ident(x) for x in v))
    inclusions=persons(recipe["includes"]);exclusions=persons(recipe["excludes"])
    if root and root in exclusions:raise ValueError("The selection root cannot also be excluded.")
    return {"root":root,"direction":d,"depth":depth,"bases":bases,"role":recipe["role"],"origins":origins,
        "care":recipe["care"],"partners":recipe["partners"],"includes":inclusions,"excludes":exclusions}

def edge_eligible(member,edge,recipe):
    if edge.kind=="care":return recipe["care"]
    if edge.kind=="partnership":return recipe["partners"]
    if edge.kind!="parentage":return False
    basis=edge.basis if member.is_steward else edge.visible_basis
    role=edge.parent_role if member.is_steward else edge.visible_role
    if "all" not in recipe["bases"] and basis not in recipe["bases"]:return False
    if recipe["role"] and role!=recipe["role"]:return False
    if "all" not in recipe["origins"]:
        # A withheld basis or adoption origin cannot prove a selected category.
        if not basis:return False
        if basis=="adoptive":
            if not member.is_steward:return False
            if (edge.adoption_origin or "unrecorded") not in recipe["origins"]:return False
    return True

def evaluate(member,recipe):
    recipe=normalize(recipe)
    types=["parentage"]+(["care"] if recipe["care"] else [])+(["marriage","partnership"] if recipe["partners"] else [])
    query=eligible_links(member,types)
    root=uuid.UUID(recipe["root"]) if recipe["root"] else None
    included={uuid.UUID(p) for p in recipe["includes"]};excluded={uuid.UUID(p) for p in recipe["excludes"]}
    available={p["person_id"] for p in safe_profiles(member).filter(person_id__in=included|excluded|({root} if root else set()))}
    unavailable=bool(root and root not in available)
    limited=False;reads=0
    members={};walks={}
    def add(person,reason,generation,previous=None,step=None,walk=None,uncertain=False):
        nonlocal limited
        if person not in members:
            if len(members)>=MAX_MEMBERS:limited=True;return False
            members[person]={"generation":generation,"reasons":[],"previous":previous,"step":step,"walk":walk,"uncertain":uncertain}
        entry=members[person]
        if reason not in entry["reasons"]:entry["reasons"].append(reason)
        if abs(generation)<abs(entry["generation"]):
            entry.update(generation=generation,previous=previous,step=step,walk=walk,uncertain=uncertain)
        return True
    def read(filters):
        nonlocal reads,limited
        remaining=max(0,MAX_EDGES_READ-reads)
        candidates=list(query.filter(filters).order_by("pk")[:remaining+1])
        if len(candidates)>remaining:limited=True
        reads+=min(len(candidates),remaining)
        return candidates[:remaining]
    if root and not unavailable:
        add(root,"Selection root",0)
        for direction in ("ancestors","descendants"):
            if limited or recipe["direction"] not in (direction,"both"):continue
            sign=-1 if direction=="ancestors" else 1
            seen={root:{"previous":None,"step":None,"distance":0}}
            walks[direction]=seen;frontier=[root];distance=0
            while frontier and not limited and (recipe["depth"] is None or distance<recipe["depth"]):
                distance+=1;following=[]
                for i in range(0,len(frontier),CHUNK):
                    batch=frontier[i:i+CHUNK]
                    filters=Q(to_person_id__in=batch) if sign==-1 else Q(from_person_id__in=batch)
                    for edge in read(filters&Q(kind__in=("parentage","care"))):
                        if not edge_eligible(member,edge,recipe):continue
                        previous=edge.to_person_id if sign==-1 else edge.from_person_id
                        target=edge.from_person_id if sign==-1 else edge.to_person_id
                        if target in seen:continue
                        step=step_for(member,edge,previous,target)
                        if edge.kind=="care":reason=("Care ancestor" if sign==-1 else "Care descendant")+f" · generation {distance}"
                        else:reason=("Ancestor" if sign==-1 else "Descendant")+f" · generation {distance}"
                        uncertain=bool(seen[previous].get("uncertain") or step.get("uncertain"))
                        if not add(target,reason,sign*distance,previous,step,direction,uncertain):break
                        seen[target]={"previous":previous,"step":step,"distance":distance,"uncertain":uncertain}
                        following.append(target)
                    if limited:break
                frontier=following
    # Expand partners exactly once from the structural result, before manual inclusions.
    if recipe["partners"] and not limited:
        origins=set(members)
        for i in range(0,len(origins),CHUNK):
            batch=sorted(origins)[i:i+CHUNK];active=set(batch)
            for edge in read(Q(kind="partnership")&(Q(from_person_id__in=batch)|Q(to_person_id__in=batch))):
                for previous,target in ((edge.from_person_id,edge.to_person_id),(edge.to_person_id,edge.from_person_id)):
                    if previous not in active or target in origins:continue
                    step=step_for(member,edge,previous,target)
                    if not add(target,"One-hop partner",members[previous]["generation"],previous,step,"partner",bool(members[previous].get("uncertain") or step.get("uncertain"))):break
                if limited:break
            if limited:break
    for person in sorted(included&available):
        if person in members:members[person]["reasons"].append("Explicit inclusion")
        else:add(person,"Explicit inclusion",0)
    selected=set(members)-excluded
    # Include only actual permitted links between included members, never substitute an edge.
    graph_edges=[]
    if selected and not limited:
        for i in range(0,len(selected),CHUNK):
            batch=sorted(selected)[i:i+CHUNK]
            for edge in read(Q(from_person_id__in=batch,to_person_id__in=selected)):
                if not edge_eligible(member,edge,recipe):continue
                graph_edges.append(step_for(member,edge,edge.from_person_id,edge.to_person_id))
            if limited:break
    # Keep proof predecessors from the allowed graph, not raw source or private facts.
    names={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=set(members)|available))}
    records=[]
    for person in selected:
        if person not in names:limited=True;continue
        entry=members[person];previous=entry["previous"]
        if previous and previous not in names:limited=True;continue
        historical={"uncertain_membership":names[person].get("historical_presence")=="uncertain" or (person not in included and entry["uncertain"])} if "historical_presence" in names[person] else {}
        records.append({"person":names[person],**historical,"generation":entry["generation"],"reasons":entry["reasons"],
            "previous":names.get(previous),"previous_excluded":previous in excluded,"step":entry["step"],"walk":entry["walk"]})
    records.sort(key=lambda r:(r["person"]["name"].casefold(),str(r["person"]["id"])))
    return {"members":records,"edges":sorted(graph_edges,key=lambda e:e["id"]),"limited":limited,"unavailable":unavailable,
        "missing_explicit":bool((included|excluded)-available),"walks":walks,"entries":members,"names":names}

def trace(result,target):
    if target not in result["entries"] or not any(m["person"]["id"]==target for m in result["members"]):return []
    entries=result["entries"];entry=entries[target]
    steps=[];seen=set();person=target;direction=entry["walk"]
    if direction=="partner":
        if entry["previous"]:steps.append((entry["previous"],person,entry["step"]))
        person=entry["previous"]
        direction=entries[person]["walk"] if person in entries else None
    walk=result["walks"].get(direction,{})
    while person in walk and walk[person]["previous"] and person not in seen:
        seen.add(person);row=walk[person];steps.append((row["previous"],person,row["step"]));person=row["previous"]
    names=result["names"]
    return [{"from":names[a],"to":names[b],"step":step} for a,b,step in reversed(steps) if a in names and b in names]
