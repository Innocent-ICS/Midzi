"""Exact, bounded path and published-term evidence within the displayed network."""
import hashlib,json,uuid
from collections import defaultdict,deque
from urllib.parse import urlencode
from .network_graph import distances

FILTERS=(("birth","Birth parentage"),("adoptive","Adoptive parentage"),("other","Other or undisclosed parentage"),("marriage","Marriage"),("partnership","Other partnership"),("care","Care"),("recognized","Recognized relationships"))
MAX_ROUTES=12
MAX_HOPS=8
MAX_STATES=2400

def parse(data):
    result={}
    if data.get("net_filter")=="1":
        requested=data.getlist("net_type") if hasattr(data,"getlist") else []
        result["net_types"]=",".join(k for k,_ in FILTERS if k in requested)
    elif "net_types" in data:
        requested=str(data.get("net_types","")).split(",")
        result["net_types"]=",".join(k for k,_ in FILTERS if k in requested)
    for key in ("net_from","net_to","net_term","net_target","net_family"):
        if data.get(key):
            try:result[key]=str(uuid.UUID(str(data[key])))
            except (ValueError,TypeError,AttributeError):pass
    for key in ("net_route","net_proof"):
        token=str(data.get(key,""))
        if len(token)==24 and all(c in "0123456789abcdef" for c in token):result[key]=token
    return result

def selected_types(state):
    return set(state["net_types"].split(",")) if "net_types" in state else {k for k,_ in FILTERS}

def filter_key(edge):
    if edge["kind"]=="parentage":return {"Birth":"birth","Adoptive":"adoptive"}.get(edge.get("basis"),"other")
    if edge["kind"]=="partnership":return "marriage" if edge["label"]=="Marriage" else "partnership"
    return edge["kind"]

def token(people,edges,extra=""):
    return hashlib.sha256(json.dumps([people,edges,extra],separators=(",",":")).encode()).hexdigest()[:24]

def query(state,**updates):
    return urlencode({k:v for k,v in {**state,**updates}.items() if v is not None})

def routes_for(graph,start,target,*,state_limit=MAX_STATES):
    people={n["id"]:n for n in graph["nodes"]}
    if start not in people or target not in people:return {"status":"unavailable","routes":[],"limited":False}
    if start==target:return {"status":"same","routes":[],"limited":False}
    adjacency=defaultdict(list)
    for e in graph["edges"]:
        adjacency[e["from"]].append((e["to"],e,True));adjacency[e["to"]].append((e["from"],e,False))
    for row in adjacency.values():row.sort(key=lambda item:(people[item[0]]["name"].casefold(),item[0],item[1]["id"]))
    queue=deque([((start,),())]);routes=[];states=0;limited=False
    while queue:
        ids,steps=queue.popleft()
        if ids[-1]==target:
            caption=(steps[0]["label"]+(f' · {steps[0]["basis"]}' if steps[0].get("basis") else "")) if len(steps)==1 else "Via "+" → ".join(people[p]["name"] for p in ids[1:-1])
            routes.append({"token":token(list(ids),[s["id"] for s in steps]),"people":[people[p] for p in ids],"steps":list(steps),"caption":caption})
            if len(routes)>=MAX_ROUTES:
                limited=bool(queue);break
            continue
        if len(steps)>=MAX_HOPS:
            if any(other not in ids for other,_,_ in adjacency[ids[-1]]):limited=True
            continue
        for other,e,forward in adjacency[ids[-1]]:
            if other in ids:continue
            states+=1
            if states>state_limit:limited=True;break
            label={"parentage":"Child" if forward else "Parent","care":"Person cared for" if forward else "Carer"}.get(e["kind"],e["label"])
            step={**e,"from_name":people[ids[-1]]["name"],"to_name":people[other]["name"],"direction":"forward" if forward else "reverse","route_label":label}
            queue.append((ids+(other,),steps+(step,)))
        if states>state_limit:break
    return {"status":"found" if routes else "limited" if limited else "none","routes":routes,"limited":limited}

def term_for(member,graph,state,terms,group=None,combined=None,selection_result=None):
    from .group_terms import family_scope
    from .term_scope import edition_for
    from .publications import published_result,mark_scope_uncertainty
    target=state.get("net_target");family=state.get("net_family","")
    # The requested exact published label must actually exist in the authorized
    # original scope, not merely name a publication ID from another family.
    label=next((t for t in terms["labels"].get(target,[]) if t["id"]==state.get("net_term") and t.get("family_id","")==family),None)
    nodes={n["id"]:n for n in graph["nodes"]}
    unavailable={"status":"unavailable","proofs":[],"direct":False,"limited":False}
    if not label or target not in nodes:return unavailable
    allowed_people={uuid.UUID(n) for n in nodes}
    allowed_edges={e["id"] for e in graph["edges"]}
    if group:
        scoped,edition=family_scope(member,group,combined,family)
        if not edition or scoped is None or str(edition.pk)!=label["edition_id"]:return unavailable
    else:
        scoped=selection_result;edition=edition_for(member,state.get("edition"))
    if not edition:return unavailable
    if scoped is not None:
        allowed_people&={m["person"]["id"] for m in scoped["members"]}
        allowed_edges&={e["id"] for e in scoped["edges"]}
    version=edition.versions.filter(pk=label["id"],workspace=member.workspace,status="approved",category__vocabulary=edition.vocabulary).first()
    if not version or uuid.UUID(target) not in allowed_people:return unavailable
    r=published_result(member,version,graph["focus"],limits=(3600,3600,300),allowed_people=allowed_people,allowed_edges=allowed_edges)
    if scoped is not None:mark_scope_uncertainty(member,r,scoped,graph["focus"])
    match=next((m for m in r["matches"] if str(m["person"]["id"])==target),None)
    proofs=[];direct=False
    if match:
        direct=bool(match.get("direct_inclusion"))
        for p in match["proofs"]:
            people=[str(n["id"]) for n in p["people"]]
            steps=[s["id"] for s in p["steps"]]
            raw_witnesses=[s for test in p["tests"] for s in test.get("witness_steps",[])]
            if any(s["id"] not in allowed_edges or s["from"] not in nodes or s["to"] not in nodes for s in raw_witnesses):continue
            witness_steps=[{**s,"from_name":nodes[s["from"]]["name"],"to_name":nodes[s["to"]]["name"]} for s in raw_witnesses]
            witnesses=list(dict.fromkeys(s["id"] for s in witness_steps if s["id"] not in steps))
            if not set(steps+witnesses)<=allowed_edges or not all(uuid.UUID(n) in allowed_people for n in people):continue
            witness_people=list(dict.fromkeys(k for s in witness_steps for k in (s["from"],s["to"])))
            if not all(uuid.UUID(n) in allowed_people for n in witness_people):continue
            sig=token(people,steps+witnesses,str(p["branch"]))
            proofs.append({"token":sig,"proof":p,"people":people,"edges":steps,"witness_edges":witnesses,"witness_steps":witness_steps,"witness_people":witness_people})
    return {"status":"found" if proofs or direct else "limited" if r["limited"] else "none","proofs":proofs,"direct":direct,"limited":r["limited"],"label":label,"target":nodes[target]}

def controls(member,graph,state,terms,group=None,combined=None,selection_result=None):
    types=selected_types(state)
    old=graph["edges"]
    graph["edges"]=[e for e in old if filter_key(e) in types]
    hidden_joins=sum(e.get("selected_join",False) for e in old if filter_key(e) not in types)
    distances(graph)
    graph["highlight"]={"edges":[],"people":[],"witness_edges":[],"witness_people":[],"kind":""}
    result={"types":[{"id":k,"label":v,"selected":k in types} for k,v in FILTERS],
        "hidden_joins":hidden_joins,"hidden_links":len(old)-len(graph["edges"]),"routes":[],"route_status":"","route_limited":False,"term_status":"","proofs":[]}
    clear={k:None for k in ("net_from","net_to","net_route","net_term","net_target","net_family","net_proof")}
    for n in graph["nodes"]:
        for t in n["term_labels"]:
            t["network_url"]="?"+query(state,**{**clear,"net_term":t["id"],"net_family":t.get("family_id") or None,"net_target":n["id"]})
    result["clear_url"]="?"+query(state,**clear)
    result["start"]=state.get("net_from",graph["focus"]);result["target"]=state.get("net_to","")
    if state.get("net_term"):
        evidence=term_for(member,graph,state,terms,group,combined,selection_result)
        result.update(term_status=evidence["status"],term_label=evidence.get("label"),term_target=evidence.get("target"),proofs=evidence["proofs"],term_direct=evidence["direct"],term_limited=evidence["limited"])
        for p in evidence["proofs"]:
            p["url"]="?"+query(state,net_proof=p["token"])
        pinned=state.get("net_proof")
        chosen=next((p for p in evidence["proofs"] if p["token"]==pinned),None) if pinned else next(iter(evidence["proofs"]),None)
        if pinned and not chosen:result["stale_proof"]=True
        if chosen:
            result["selected_proof"]=chosen
            state["net_proof"]=chosen["token"]
            graph["highlight"]={"edges":chosen["edges"],"people":chosen["people"],"witness_edges":chosen["witness_edges"],"witness_people":chosen["witness_people"],"kind":"term"}
        elif evidence["direct"] and not pinned:
            graph["highlight"]={"edges":[],"people":[state["net_target"]],"witness_edges":[],"witness_people":[],"kind":"direct"}
    elif state.get("net_to"):
        paths=routes_for(graph,result["start"],result["target"])
        result.update(routes=paths["routes"],route_status=paths["status"],route_limited=paths["limited"])
        for route in paths["routes"]:route["url"]="?"+query(state,net_route=route["token"])
        pinned=state.get("net_route")
        chosen=next((p for p in paths["routes"] if p["token"]==pinned),None) if pinned else next(iter(paths["routes"]),None)
        if pinned and not chosen:result["stale_route"]=True
        if chosen:
            result["selected_route"]=chosen
            state["net_route"]=chosen["token"]
            graph["highlight"]={"edges":[s["id"] for s in chosen["steps"]],"people":[n["id"] for n in chosen["people"]],"witness_edges":[],"witness_people":[],"kind":"route"}
    highlight=graph["highlight"]
    for n in graph["nodes"]:
        n["highlighted"]=n["id"] in highlight["people"];n["witness"]=n["id"] in highlight["witness_people"] and not n["highlighted"]
    by_id={n["id"]:n for n in graph["nodes"]}
    for n in graph["nodes"]:n["adjacent"]=[]
    for e in graph["edges"]:
        e["highlighted"]=e["id"] in highlight["edges"];e["witness"]=e["id"] in highlight["witness_edges"]
        for source,target,forward in ((e["from"],e["to"],True),(e["to"],e["from"],False)):
            relation={"parentage":"Child" if forward else "Parent","care":"Person cared for" if forward else "Carer"}.get(e["kind"],e["label"])
            by_id[source]["adjacent"].append({"id":e["id"],"name":by_id[target]["name"],"reference":e["id"][:8],"label":relation,
                "basis":e.get("basis",""),"period":e.get("period",""),"highlighted":e["highlighted"],"witness":e["witness"],"selected_join":e.get("selected_join",False),**({"uncertain":e["uncertain"]} if "uncertain" in e else {})})
    for n in graph["nodes"]:n["adjacent"].sort(key=lambda a:(a["name"].casefold(),a["id"]))
    return result
