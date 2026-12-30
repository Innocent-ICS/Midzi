"""Read-only global map and list from the same reviewed shared-place projection."""
import math,uuid
from collections import defaultdict
from urllib.parse import urlencode,parse_qsl
from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .access import membership_for
from .navigation import parse_state,safe_profiles,public_person
from .historical import view_member,parse_history,HistoryLimit,_bounded
from .publications import shared_member,published_result,mark_scope_uncertainty
from .place_projection import places_for
from .place_policy import pair
from .selections import find_revision,visible_revisions,result_for as family_result
from .groups import find_group,visible_groups,result_for as group_result
from .term_scope import edition_for,edition_options

LAYERS=(("all","All purposes"),("residence","All residences"),("residence_active","Active residences"),("residence_history","Historical residences"),
    ("residence_last","Last shared residences"),("residence_uncertain","Uncertain residences"),("move","Moves"),("death","Death places"),("burial","Burial places"),("memorial","Memorials"))
MAX_PINS=400

def uuid_text(value):
    try:return str(uuid.UUID(str(value)))
    except (TypeError,ValueError,AttributeError):raise Http404

def number(data,k,default,low,high):
    try:v=float(data.get(k,default))
    except (TypeError,ValueError):return default
    return round(max(low,min(high,v)),3) if math.isfinite(v) else default

def parse_map(member,data,*,required=False):
    if required and data.get("map")!="1":return {}
    state=parse_state(data,member)
    if any(data.get(k) and not state.get(k) for k in ("group","selection","edition","focus")):raise Http404
    if state.get("group") and state.get("selection"):raise Http404
    layer=data.get("map_layer","all")
    if layer not in dict(LAYERS):raise Http404
    default_scope=("group:"+state["group"] if state.get("group") else "selection:"+state["selection"] if state.get("selection") else "workspace")
    scope=data.get("map_scope",default_scope)
    if scope!="workspace":
        kind,_,raw=scope.partition(":")
        ident=uuid_text(raw)
        if kind=="group":
            if not find_group(member,ident):raise Http404
        elif kind=="selection":
            if not find_revision(member,ident):raise Http404
        else:raise Http404
        scope=kind+":"+ident
    state.update(map="1",map_layer=layer,map_scope=scope,map_lat=number(data,"map_lat",0.0,-90,90),
        map_lon=number(data,"map_lon",0.0,-180,180),map_zoom=number(data,"map_zoom",1.0,1,8))
    ref=data.get("map_ref","")
    if ref:
        ref=uuid_text(ref)
        if not safe_profiles(member,historical=False).filter(person_id=ref).exists():raise Http404
        state["map_ref"]=ref
    term=data.get("map_term","")
    if term:
        bits=term.split(":")
        if len(bits) not in (2,3):raise Http404
        state["map_term"]=":".join(uuid_text(x) for x in bits)
    if data.get("map_cluster"):
        parts=data["map_cluster"].split(",")
        if len(parts)!=2:raise Http404
        try:a,b=pair(*parts,1)
        except ValueError:raise Http404
        if a is None:raise Http404
        state["map_cluster"]=cluster_key(a,b)
    return state

def return_to_map(member,data):
    # A dated tree opened for a specific mapped person carries the exact original
    # map query separately, not the tree's later focus or camera.
    if data.get("map_back"):
        try:
            raw=str(data["map_back"])
            if len(raw)>3000:return {}
            data=dict(parse_qsl(raw,keep_blank_values=True,max_num_fields=60))
        except ValueError:return {}
    try:state=parse_map(member,data,required=True)
    except Http404:return {}
    if not state:return {}
    query=urlencode(state)
    return {"map_query":query,"return_map":reverse("family-map",args=[member.workspace_id])+"?"+query}

def cluster_key(a,b):
    return f"{Decimal(a):.1f},{Decimal(b):.1f}"

def layer_matches(row,layer):
    if layer=="all":return True
    if layer=="residence_active":return row["kind"]=="residence" and row["active"]=="included"
    if layer=="residence_history":return row["kind"]=="residence" and row["active"]=="excluded"
    if layer=="residence_last":return row["kind"]=="residence" and row["state"]=="Last shared residence"
    if layer=="residence_uncertain":return row["kind"]=="residence" and row["active"]=="uncertain"
    return row["kind"]==layer

def scopes(member,state):
    group=selection=None;result=None;partial=False;allowed=None;uncertain=set()
    raw=state["map_scope"]
    if raw.startswith("selection:"):
        selection=find_revision(member,raw.split(":",1)[1])
        if not selection:raise Http404
        result=family_result(member,selection)
        partial=result["limited"] or result["unavailable"] or result["missing_explicit"]
    elif raw.startswith("group:"):
        group=find_group(member,raw.split(":",1)[1])
        if not group:raise Http404
        result=group_result(member,group)
        partial=not result["connected"]
    if result is not None:
        allowed={m["person"]["id"] for m in result["members"]}
        for m in result["members"]:
            if m.get("uncertain_membership") or ("families" in m and all(x.get("uncertain",False) for x in m["families"])):
                uncertain.add(m["person"]["id"])
    return group,selection,result,allowed,uncertain,bool(partial)

def choices(member,group):
    """Exact immutable publication IDs pinned to the chosen edition/family."""
    options=[];editions=[]
    if group:
        for family,ident in sorted(group.recipe.get("editions",{}).items()):
            edition=edition_for(member,ident);revision=find_revision(member,family)
            if edition and revision:editions.append((family,revision.name,edition))
    else:editions=[("",e.vocabulary.name,e) for e in edition_options(member)]
    for family,name,e in editions:
        for publication in e.versions.filter(workspace=member.workspace,status="approved",category__vocabulary=e.vocabulary).order_by("category_id")[:33]:
            token=":".join(x for x in (family,str(e.pk),str(publication.pk)) if x)
            options.append((token,f"{name} · {publication.rule_snapshot['label']} (edition {e.number})"))
            if len(options)>=200:return options
    return options

def term_filter(member,state,group,selection,result,allowed):
    token=state.get("map_term")
    if not token:return None,set(),False
    parts=token.split(":");family=None
    if group:
        if len(parts)!=3:raise Http404
        family,eid,pid=parts
        if group.recipe.get("editions",{}).get(family)!=eid:raise Http404
        result=result["family_scopes"].get(family)
        if result is None:return set(),set(),True
    else:
        if len(parts)!=2:raise Http404
        eid,pid=parts
    edition=edition_for(member,eid)
    if not edition:raise Http404
    publication=edition.versions.filter(pk=pid,workspace=member.workspace,status="approved",category__vocabulary=edition.vocabulary).first()
    if not publication:raise Http404
    focus=state.get("map_ref") or state.get("focus")
    if not focus:return set(),set(),True
    focus=uuid.UUID(focus)
    # Scope membership and exact witnesses are mandatory for pinned term views.
    when_people={m["person"]["id"] for m in result["members"]} if result is not None else None
    if when_people is not None and focus not in when_people:return set(),set(),True
    edges={e["id"] for e in result["edges"]} if result is not None else None
    if not safe_profiles(shared_member(member)).filter(person_id=focus).exists():return set(),set(),True
    r=published_result(member,publication,focus,allowed_people=when_people,allowed_edges=edges)
    if result is not None:mark_scope_uncertainty(member,r,result,focus)
    matches={m["person"]["id"] for m in r["matches"]}
    uncertain={m["person"]["id"] for m in r["matches"] if m.get("uncertain")}
    return matches,uncertain,bool(r["limited"] or r["unavailable"])

def result_for(member,state,query=""):
    viewer=view_member(member,state)
    group,selection,result,allowed,scope_uncertain,partial=scopes(viewer,state)
    public=shared_member(viewer)
    names={p["person_id"]:public_person(p) for p in _bounded(safe_profiles(public).order_by("person_id"),10000)}
    rows=places_for(public,shared_only=True)
    if allowed is not None:names={k:v for k,v in names.items() if k in allowed}
    if not state.get("map_ref"):
        # A chosen originating focus is retained even if unavailable at this date.
        # With no chosen focus, a current member can use the first permitted person.
        focus=state.get("focus") or (str(next(iter(names))) if names else "")
        if focus:state["map_ref"]=focus
    matches,term_uncertain,limited=term_filter(viewer,state,group,selection,result,allowed)
    if matches is not None:partial=partial or limited
    rows=[r for r in rows if r["person_id"] in names and (matches is None or r["person_id"] in matches) and layer_matches(r,state["map_layer"])]
    if state.get("uncertain")=="hide":rows=[r for r in rows if r["person_id"] not in scope_uncertain|term_uncertain]
    q=query.casefold().strip()
    out=[];clusters=defaultdict(list)
    for row in rows:
        person=names[row["person_id"]]
        if q and not any(q in str(s).casefold() for s in (person["name"],person["aliases"],row["location"],row["kind_label"],row["state"])):continue
        key=cluster_key(row["public_lat"],row["public_lon"]) if row["public_lat"] is not None and row["public_lon"] is not None else ""
        item={**row,"name":person["name"],"reference":person["reference"],"cluster":key,
            "scope_uncertain":row["person_id"] in scope_uncertain|term_uncertain}
        out.append(item)
        if key:clusters[key].append(item)
    out.sort(key=lambda r:(r["location"].casefold(),r["name"].casefold(),r["kind"],str(r["id"])))
    pins=[]
    for key,items in sorted(clusters.items()):
        a,b=map(float,key.split(","))
        pins.append({"key":key,"lat":a,"lon":b,"x":b+180,"y":90-a,"count":len(items),"people":len({r["person_id"] for r in items}),
            "label":items[0]["location"],"mixed":len({r["location"] for r in items})>1})
    selected=state.get("map_cluster")
    references=sorted(names.values(),key=lambda p:(p["name"].casefold(),str(p["id"])))[:400]
    if state.get("map_ref") and not any(str(r["id"])==state["map_ref"] for r in references):
        references.append({"id":state["map_ref"],"name":"Selected perspective unavailable","reference":""})
    term_options=choices(member,group)
    if state.get("map_term") and not any(k==state["map_term"] for k,v in term_options):term_options.append((state["map_term"],"Selected reviewed term"))
    return {"rows":out if not selected else [r for r in out if r["cluster"]==selected],"total":len(out),"unmapped":sum(not r["cluster"] for r in out),
        "clusters":pins[:MAX_PINS],"pin_limit":len(pins)>MAX_PINS,"partial":partial,"selected":selected,
        "scope_name":group.name if group else selection.name if selection else "Workspace","term_choices":term_options,
        "reference_options":references}

@sensitive_post_parameters("q")
@login_required
@require_http_methods(["GET","POST"])
def family_map(request,workspace_id):
    member=membership_for(request,workspace_id)
    data=request.POST if request.method=="POST" else request.GET
    state=parse_map(member,data)
    query=str(data.get("q","")).strip()[:100] if request.method=="POST" else ""
    context={"workspace":member.workspace,"member":member,"state":state,"query":query,"layers":LAYERS,
        "scope_options":[("workspace","Workspace")]+[("selection:"+str(r.selection_id),r.name) for r in visible_revisions(member).order_by("name")[:100]]
          +[("group:"+str(r.group_id),r.name) for r in visible_groups(member).order_by("name")[:100]]}
    if parse_history(data)[1]:context["issue"]="Choose a valid year. No dated map calculated."
    else:
        try:result=result_for(member,state,query)
        except HistoryLimit as exc:context["issue"]=str(exc)
        else:
            context["map_result"]=result
            q=urlencode(state)
            for row in result["rows"]:
                target={k:v for k,v in state.items() if not k.startswith("map") and k not in ("selection","group","edition","view","z","x","y") and not k.startswith("tree_")}
                if state["map_scope"]!="workspace":
                    kind,ident=state["map_scope"].split(":",1);target[kind]=ident
                if state.get("map_term") and not state["map_scope"].startswith("group:"):target["edition"]=state["map_term"].split(":")[0]
                target.update(focus=str(row["person_id"]),map_back=q)
                row["tree_url"]=reverse("tree",args=[workspace_id])+"?"+urlencode(target)
                row["place_url"]=reverse("place-detail",args=[workspace_id,row["person_id"],row["id"]])+"?"+q
                row["profile_url"]=reverse("profile",args=[workspace_id,row["person_id"]])+"?"+q
            for pin in result["clusters"]:pin["url"]="?"+urlencode({**state,"map_cluster":pin["key"]})
            context["page"]=Paginator(result["rows"],30).get_page(data.get("page"))
    context["map_query"]=urlencode(state)
    context["clear_cluster_query"]=urlencode({k:v for k,v in state.items() if k!="map_cluster"})
    context["tree_query"]=urlencode({k:v for k,v in state.items() if not k.startswith("map")})
    context["origin_fields"]={k:v for k,v in state.items() if k not in ("map_layer","map_scope","map_ref","map_term","map_cluster","year","uncertain")}
    context["page_fields"]={k:v for k,v in state.items()}
    return render(request,"family_map.html",context,status=400 if parse_history(data)[1] else 200)
