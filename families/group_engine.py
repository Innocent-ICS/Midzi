"""Explicit connectedness of family scopes, not inferred identity or graph mutations."""
import uuid
from collections import defaultdict,deque
from itertools import combinations
from .paths import eligible_links,step_for,TYPES
from .publications import shared_member
from .selections import find_revision,result_for
from .navigation import MAX_NODES,MAX_EDGES

MAX_FAMILIES=8
MAX_GROUP_MEMBERS=2000
MAX_EDGES_READ=20000
MAX_CANDIDATES=1000
MAX_JOINS=40

def ident(value):
    if type(value) is not str or str(uuid.UUID(value))!=value:raise ValueError("Invalid recorded identity.")
    return value

def normalize_families(values):
    if type(values) is not list or not 2<=len(values)<=MAX_FAMILIES:raise ValueError("Choose two to eight saved families.")
    result=sorted(set(ident(v) for v in values))
    if len(result)!=len(values):raise ValueError("Choose distinct families.")
    return result

def token(join):
    return "|".join(join[k] for k in ("a","b","kind","evidence"))

def normalize_joins(values,families):
    if type(values) is not list or len(values)>MAX_JOINS:raise ValueError("Choose up to forty explicit joins.")
    result=[]
    for value in values:
        if type(value) is str:
            parts=value.split("|")
            if len(parts)!=4:raise ValueError("Invalid join reference.")
            value=dict(zip(("a","b","kind","evidence"),parts))
        if type(value) is not dict or set(value)!={"a","b","kind","evidence"}:raise ValueError("Invalid join reference.")
        a,b=ident(value["a"]),ident(value["b"])
        if a>=b or a not in families or b not in families or value["kind"] not in ("person","relationship"):raise ValueError("Choose joins between distinct selected families.")
        result.append({"a":a,"b":b,"kind":value["kind"],"evidence":ident(value["evidence"])})
    if len({token(j) for j in result})!=len(result):raise ValueError("Duplicate join.")
    return sorted(result,key=token)

def connected(families,joins):
    adjacent=defaultdict(set)
    for j in joins:
        if not j["valid"]:continue
        adjacent[j["a"]].add(j["b"]);adjacent[j["b"]].add(j["a"])
    seen={families[0]};q=deque(seen)
    while q:
        for other in adjacent[q.popleft()]-seen:seen.add(other);q.append(other)
    return seen==set(families)

def evaluate(member,families,joins,*,shared):
    families=normalize_families(families);joins=normalize_joins(joins,families)
    viewer=shared_member(member) if shared else member
    family_scopes={};family_rows={};membership={};by_person={};edges={};partial=False;missing=False;membership_uncertain={}
    for fid in families:
        r=find_revision(viewer,fid)
        if not r:
            missing=True;continue
        result=result_for(viewer,r)
        family_scopes[fid]=result
        if result["limited"] or result["unavailable"] or result["missing_explicit"]:partial=True
        family_rows[fid]={"id":fid,"name":r.name,"version":r.version,"count":len(result["members"])}
        members=set()
        for m in result["members"]:
            pk=str(m["person"]["id"])
            if pk not in by_person:
                if len(by_person)>=MAX_GROUP_MEMBERS:partial=True;continue
                by_person[pk]={"person":m["person"],"generation":m["generation"],"families":[],"join_person":False}
            if "uncertain_membership" in m:membership_uncertain[fid,pk]=m["uncertain_membership"]
            by_person[pk]["families"].append({"id":fid,"name":r.name,"reasons":m["reasons"],**({"uncertain":m["uncertain_membership"]} if "uncertain_membership" in m else {})})
            members.add(pk)
        membership[fid]=members
        for e in result["edges"]:
            if e["from"] in members and e["to"] in members:
                if e["id"] not in edges and len(edges)>=MAX_EDGES_READ:partial=True;continue
                edges[e["id"]]=e
    candidates={};candidate_limited=False
    def add(a,b,kind,evidence,label,description="",step=None,person=None,dependent_uncertain=False):
        nonlocal partial,candidate_limited
        if candidate_limited:return
        j={"a":a,"b":b,"kind":kind,"evidence":evidence}
        key=token(j)
        if key in candidates:return
        if len(candidates)>=MAX_CANDIDATES:partial=True;candidate_limited=True;return
        uncertain={}
        if step and "uncertain" in step:uncertain={"uncertain":bool(step["uncertain"] or dependent_uncertain)}
        elif person and "historical_presence" in person:uncertain={"uncertain":person["historical_presence"]=="uncertain" or dependent_uncertain}
        candidates[key]={**j,**uncertain,"token":key,"label":f'{family_rows[a]["name"]} ↔ {family_rows[b]["name"]} · {label}',
            "description":description,"step":step,"person":person,"family_a":family_rows[a]["name"],"family_b":family_rows[b]["name"]}
    for a,b in combinations(sorted(membership),2):
        for pk in sorted(membership[a]&membership[b]):
            p=by_person[pk]["person"]
            add(a,b,"person",pk,"Shared person: "+p["name"]+" · "+p["reference"],"One recorded identity in both saved families.",person=p,dependent_uncertain=bool(membership_uncertain.get((a,pk)) or membership_uncertain.get((b,pk))))
    ids=set(by_person);cross_edges={}
    if ids:
        rows=list(eligible_links(viewer,tuple(key for key,_ in TYPES if key!="former")).filter(from_person_id__in=ids,to_person_id__in=ids).order_by("pk")[:MAX_EDGES_READ+1])
        if len(rows)>MAX_EDGES_READ:partial=True
        for e in rows[:MAX_EDGES_READ]:
            source,target=str(e.from_person_id),str(e.to_person_id)
            source_families={f["id"] for f in by_person[source]["families"]}
            target_families={f["id"] for f in by_person[target]["families"]}
            pairs={tuple(sorted((a,b))) for a in source_families for b in target_families if a!=b}
            if not pairs:continue
            step=step_for(viewer,e,e.from_person_id,e.to_person_id)
            label="Marriage" if e.kind=="partnership" and e.union_kind=="marriage" else {"parentage":"Parentage","care":"Care"}.get(e.kind,step["label"])
            arrow="→" if e.kind in ("parentage","care") else "↔"
            title=label+": "+by_person[source]["person"]["name"]+" "+arrow+" "+by_person[target]["person"]["name"]
            cross_edges[str(e.pk)]={**step,"name_from":by_person[source]["person"]["name"],"name_to":by_person[target]["person"]["name"],"join_label":label,"arrow":arrow}
            for a,b in sorted(pairs):
                orientations=[(fa,fb) for fa,fb in ((a,b),(b,a)) if fa in source_families and fb in target_families]
                dependent=all(membership_uncertain.get((fa,source),False) or membership_uncertain.get((fb,target),False) for fa,fb in orientations)
                add(a,b,"relationship",str(e.pk),title+" · "+str(e.pk)[:8],step["period"],step=step,dependent_uncertain=dependent)
    chosen=[]
    for j in joins:
        c=candidates.get(token(j))
        if c:chosen.append({**c,"valid":True})
        else:chosen.append({**j,"valid":False,"label":"Selected join unavailable"})
    # A discovered but unconfirmed shared identity or link never connects the group.
    qualifying=connected(families,chosen) and all(j["valid"] for j in chosen)
    chosen_edges={j["evidence"] for j in chosen if j["valid"] and j["kind"]=="relationship"}
    chosen_people={j["evidence"] for j in chosen if j["valid"] and j["kind"]=="person"}
    for pk in chosen_people:by_person[pk]["join_person"]=True
    for m in by_person.values():m["families"].sort(key=lambda f:(f["name"].casefold(),f["id"]))
    for e in cross_edges.values():
        if e["id"] not in edges and len(edges)>=MAX_EDGES_READ:partial=True;continue
        edges[e["id"]]=e
    graph_edges=[{**e,"selected_join":e["id"] in chosen_edges,"additional_cross_link":e["id"] in cross_edges and e["id"] not in chosen_edges} for e in edges.values()]
    return {"family_scopes":family_scopes,"families":sorted(family_rows.values(),key=lambda f:(f["name"].casefold(),f["id"])),
        "members":sorted(by_person.values(),key=lambda m:(m["person"]["name"].casefold(),str(m["person"]["id"]))),
        "candidates":sorted(candidates.values(),key=lambda c:(c["label"].casefold(),c["token"])),
        "joins":chosen,"additional_links":sorted([e for pk,e in cross_edges.items() if pk not in chosen_edges],key=lambda e:(e["name_from"].casefold(),e["name_to"].casefold(),e["id"])),
        "edges":sorted(graph_edges,key=lambda e:e["id"]),"connected":qualifying and not partial and not missing,"partial":partial,"missing":missing,**({"uncertain_joins":any(j.get("uncertain") for j in chosen if j["valid"])} if hasattr(viewer,"history_scope") else {})}

def project(result,focus):
    important={j["evidence"] for j in result["joins"] if j["valid"] and j["kind"]=="person"}
    for e in result["edges"]:
        if e["selected_join"]:important.update((e["from"],e["to"]))
    ordered=sorted(result["members"],key=lambda m:(m["person"]["id"]!=focus,str(m["person"]["id"]) not in important,m["families"][0]["id"],m["person"]["name"].casefold(),str(m["person"]["id"])))
    chosen=ordered[:MAX_NODES];ids={str(m["person"]["id"]) for m in chosen}
    nodes=[]
    for m in chosen:
        person=m["person"]
        families=[f["name"] for f in m["families"]]
        nodes.append({**{k:(str(person[k]) if k=="id" else person[k]) for k in ("id","name","aliases","status","initials","years","reference","portrait_url","historical_presence","historical_death") if k in person},
            "generation":m["generation"],"roles":families,"group_families":families,"group_join_person":m["join_person"],"family_sort":m["families"][0]["name"].casefold()+"|"+m["families"][0]["id"]})
    edges=[]
    for e in result["edges"]:
        if e["from"] not in ids or e["to"] not in ids:continue
        label=e.get("join_label") or ("Marriage" if e["kind"]=="partnership" and e["label"]=="Spouse" else {"parentage":"Parentage","partnership":"Partnership","care":"Care","recognized":"Recognized relationship"}[e["kind"]])
        edges.append({"id":e["id"],"from":e["from"],"to":e["to"],"kind":e["kind"],"label":label,"selected_join":e["selected_join"],"additional_cross_link":e["additional_cross_link"],**({"uncertain":e["uncertain"]} if "uncertain" in e else {})})
    edges.sort(key=lambda e:(not e["selected_join"],e["id"]))
    # Layout only: honor actual parentage among chosen people. Families may have
    # different roots, so do not present their recipe-relative levels as equivalent.
    successors=defaultdict(set);incoming={n["id"]:0 for n in nodes};levels={n["id"]:0 for n in nodes}
    for e in edges:
        if e["kind"]=="parentage" and e["to"] not in successors[e["from"]]:
            successors[e["from"]].add(e["to"]);incoming[e["to"]]+=1
    q=deque(sorted(k for k,v in incoming.items() if v==0));visited=set()
    while q:
        u=q.popleft();visited.add(u)
        for v in sorted(successors[u]):
            levels[v]=max(levels[v],levels[u]+1);incoming[v]-=1
            if incoming[v]==0:q.append(v)
    # An accepted graph cannot contain a cycle, but a malformed projection should
    # never invent a generation. Fall back to a flat layout and mark the bound.
    malformed=len(visited)!=len(nodes)
    offset=levels.get(str(focus),0)
    for n in nodes:n["generation"]=levels[n["id"]]-offset if not malformed else 0
    return {"focus":str(focus),"nodes":nodes,"edges":edges[:MAX_EDGES],"bounded":malformed or not result["connected"] or len(ordered)>MAX_NODES or len(edges)>MAX_EDGES,"depth":0,"max_depth":0}
