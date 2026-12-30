"""Read-only, membership-scoped family navigation. Filter before deriving relationships."""
import math
import uuid
from collections import defaultdict
from urllib.parse import urlencode
from django.db.models import Case, When, Q, F, Value, CharField, OuterRef, Subquery, IntegerField
from django.db.models.functions import Cast, Coalesce, Concat, ExtractYear
from django.http import Http404
from django.urls import reverse
from .access import profiles_for
from .models import LifeDecision, PortraitDecision, ProfileRevision, Relationship

MAX_NODES = 80
MAX_EDGES = 240
MAX_DEPTH = 4


def shared_life_date(kind):
    # Only the visible, current preferred decision contributes a date. The
    # exact day is reduced to its year in SQL, never included in canvas data.
    decisions=LifeDecision.objects.filter(event__person_id=OuterRef("person_id"),
        event__kind=kind,version=F("event__version"),shared=True,preferred__event=F("event"))
    return Subquery(decisions.annotate(label=Case(
        When(preferred__precision="unknown",then=Value("Date unknown")),
        When(preferred__precision="approximate",then=Concat(Value("Around "),Cast("preferred__start_year",CharField()))),
        When(preferred__precision="range",then=Concat(Value("Between "),Cast("preferred__start_year",CharField()),Value(" and "),Cast("preferred__end_year",CharField()))),
        When(preferred__precision="day",then=Cast(ExtractYear("preferred__exact_day"),CharField())),
        default=Cast("preferred__start_year",CharField()),output_field=CharField(),
    )).order_by("event_id").values("label")[:1],output_field=CharField())


def safe_profiles(member, *, steward_workspace=False, historical=True):
    # Even a steward's canvas/directory uses the shared projection; private facts
    # remain confined to the explicitly opened detail view.
    deceased=ProfileRevision.Status.DECEASED
    rows=profiles_for(member).annotate(
        nav_portrait=Subquery(PortraitDecision.objects.filter(person_id=OuterRef("person_id")).order_by("-version").values("portrait_id")[:1]),
        nav_birth=Case(When(status=deceased,then=Coalesce(shared_life_date("birth"),Cast("birth_year",CharField()))),default=Cast("birth_year",CharField()) if steward_workspace and member.is_steward else Value(None),output_field=CharField()),
        nav_death=Case(When(status=deceased,then=Coalesce(shared_life_date("death"),Cast("death_year",CharField()))),output_field=CharField()),
    )
    fields=["person_id","person__logical_id","person__workspace_id","name","placeholder","aliases","status","nav_birth","nav_death","nav_portrait"]
    from .historical import history_scope,filter_profiles
    if historical and history_scope(member):
        rows=filter_profiles(member,rows)
        fields.extend(("historical_presence","historical_death"))
    return rows.values(*fields)


def public_person(row):
    parts=row["name"].split()
    initials="?" if row["placeholder"] or not parts else (parts[0][0]+(parts[-1][0] if len(parts)>1 else "")).upper()
    status=dict(ProfileRevision.Status.choices).get(row["status"],"Unknown")
    year=row["nav_birth"]
    death=row["nav_death"]
    years=(f"Born: {year or '?'} · Died: {death or '?'}" if any(v and not str(v).isdigit() for v in (year,death)) else f"{year or '?'} – {death or '?'}") if year or death else ""
    historical={}
    if "historical_presence" in row:
        historical={k:row[k] for k in ("historical_presence","historical_death")}
        if row["historical_death"]=="included":status="Deceased by this year"
        elif row["historical_death"]=="excluded" and row["historical_presence"]=="included":status="Living at this date"
        else:status="Life status uncertain"
    return {"id":row["person_id"],"name":row["name"],"aliases":row["aliases"],**historical,
            "status":status,"initials":initials,"years":years,"portrait_url":reverse("portrait-image",args=[row["person__workspace_id"],row["person_id"],uuid.UUID(str(row["nav_portrait"]))]) if row["nav_portrait"] else None,"reference":str(row["person__logical_id"])[:8]}


def permitted_links(member, *, historical=True):
    rows=Relationship.objects.filter(workspace=member.workspace,
        from_person__workspace=member.workspace,to_person__workspace=member.workspace,
        archived_at__isnull=True,from_person__archived_at__isnull=True,to_person__archived_at__isnull=True)
    if not member.is_steward:
        rows=rows.filter(shared=True).annotate(
            visible_role=Case(When(role_shared=True,then="parent_role"),default=Value(""),output_field=CharField()),
            visible_basis=Case(When(basis_shared=True,then="basis"),default=Value(""),output_field=CharField()),
            visible_start=Case(When(period_shared=True,then="start_year"),output_field=IntegerField()),
            visible_end=Case(When(period_shared=True,then="end_year"),output_field=IntegerField()),
            visible_state=Case(When(period_shared=True,then="end_state"),default=Value("unknown"),output_field=CharField()),
        ).defer("source","parent_role","basis","proposal","created_at","recorded_by","origin_recorded_by","operation","period_key",
                "start_year","end_year","end_state","adoption_origin","care_kind","private_context","recognized_label","recognition_scope")
    if historical:
        from .historical import filter_records
        rows=filter_records(member,rows,"links")
    return rows


def graph_links(member):
    from .historical import history_scope
    if history_scope(member):return permitted_links(member)
    rows=permitted_links(member).filter(kind__in=("parentage","partnership"))
    # Do not let a private interval change a relative's graph.
    if member.is_steward:return rows.exclude(kind="partnership",end_state="ended")
    return rows.exclude(kind="partnership",end_state="ended",period_shared=True)


def visible_period(member,link):
    if member.is_steward:return link.start_year,link.end_year,link.end_state
    return link.visible_start,link.visible_end,link.visible_state


def relationship_label(link, person_id, member):
    if link.kind==Relationship.Kind.PARTNERSHIP:
        label="Spouse" if link.union_kind=="marriage" else "Partner"
        from .historical import history_scope
        return "Former "+label.lower() if not history_scope(member) and visible_period(member,link)[2]=="ended" else label
    if link.kind==Relationship.Kind.CARE:
        return "Person cared for" if link.from_person_id==person_id else "Carer"
    if link.kind==Relationship.Kind.RECOGNIZED:return "Recognized relationship"
    return "Child" if link.from_person_id==person_id else "Parent"


ROLE_ORDER=("Parent","Sibling","Spouse","Partner","Former spouse","Former partner","Child","Carer","Person cared for","Recognized relationship")

def immediate_for(member, focus_id, cap=None):
    """Direct roles and siblings from permitted shared parentage only, deduplicated."""
    query=graph_links(member) if cap is not None else permitted_links(member)
    order=("from_person_id","to_person_id","pk")
    direct=query.filter(Q(from_person_id=focus_id)|Q(to_person_id=focus_id)).order_by(*order)
    # Graph callers cap each edge read; full profile navigation is independent of collapse.
    bounded=False
    if cap is not None:
        direct=list(direct[:MAX_EDGES+1]); bounded=len(direct)>MAX_EDGES; direct=direct[:MAX_EDGES]
    else:
        direct=list(direct)
    relatives=defaultdict(lambda:{"roles":set(),"evidence":[],"shared_parents":set()})
    parents=set()
    for edge in direct:
        other=edge.to_person_id if edge.from_person_id==focus_id else edge.from_person_id
        if other==focus_id:
            continue
        label=relationship_label(edge,focus_id,member)
        entry=relatives[other]
        entry["roles"].add(label)
        evidence={"id":edge.pk,"label":label,**({"uncertain":edge.history_uncertain} if hasattr(edge,"history_uncertain") else {})}
        if edge.extended and edge.kind in ("partnership","care") and (member.is_steward or edge.period_shared):
            from .connections import period_label
            evidence["period"]=period_label(*visible_period(member,edge))
        if member.is_steward:evidence.update(source=edge.source,role=edge.parent_role,basis=edge.basis)
        elif edge.visible_basis:evidence["public_basis"]=edge.visible_basis
        from .historical import reviewed_period
        period=reviewed_period(member,edge)
        if period:evidence["period"]=period
        entry["evidence"].append(evidence)
        if label=="Parent":
            parents.add(other)
    if parents:
        siblings=query.filter(kind=Relationship.Kind.PARENTAGE,from_person_id__in=parents).exclude(to_person_id=focus_id).order_by(*order)
        if cap is not None:
            siblings=list(siblings[:MAX_EDGES+1])
            bounded=bounded or len(siblings)>MAX_EDGES
            siblings=siblings[:MAX_EDGES]
        for edge in siblings:
            if edge.to_person_id==focus_id:
                continue
            entry=relatives[edge.to_person_id]
            entry["roles"].add("Sibling")
            entry["shared_parents"].add(edge.from_person_id)
    people={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=set(relatives)|parents))}
    result=[]
    for ident,record in relatives.items():
        if ident not in people: continue
        # Derived siblings require a permitted accepted parent, not merely a visible endpoint.
        shared=[people[p] for p in record["shared_parents"] if p in people]
        roles=record["roles"].copy()
        if "Sibling" in roles and not shared: roles.remove("Sibling")
        if not roles: continue
        ordered=sorted(roles,key=lambda n:ROLE_ORDER.index(n))
        result.append({**people[ident],"roles":ordered,"label":", ".join(ordered),
                       "evidence":record["evidence"],"shared_parents":sorted(shared,key=lambda p:p["name"].casefold())})
    result.sort(key=lambda p:(ROLE_ORDER.index(p["roles"][0]),p["name"].casefold(),str(p["id"])))
    if cap is not None and len(result)>cap:
        bounded=True; result=result[:cap]
    return result,bounded


def first_person(member):
    return safe_profiles(member).order_by("name","person_id").first()


def projection(member, focus_id, depth):
    """A deterministic bounded neighbourhood; no full-workspace relationship payload."""
    row=safe_profiles(member).filter(person_id=focus_id).first()
    if not row: raise Http404
    focus=public_person(row)
    selected={focus_id:{**focus,"generation":0,"roles":["Focus"]}}
    frontier=[]
    bounded=False
    if depth:
        immediate,bounded=immediate_for(member,focus_id,MAX_NODES-1)
        for person in immediate:
            roles=person["roles"]
            gen=-1 if "Parent" in roles else 1 if "Child" in roles else 0
            selected[person["id"]]={**person,"generation":gen}
            frontier.append(person["id"])
    links=graph_links(member)
    for step in range(2,depth+1):
        if not frontier or len(selected)>=MAX_NODES:
            bounded=bounded or bool(frontier)
            break
        candidates=list(links.filter(Q(from_person_id__in=frontier)|Q(to_person_id__in=frontier))
            .order_by("from_person_id","to_person_id","pk")[:MAX_EDGES+1])
        bounded=bounded or len(candidates)>MAX_EDGES
        generations={}
        for link in candidates[:MAX_EDGES]:
            for known,other,delta in ((link.from_person_id,link.to_person_id,1),(link.to_person_id,link.from_person_id,-1)):
                if known in selected and other not in selected:
                    generations.setdefault(other,selected[known]["generation"]+(delta if link.kind==Relationship.Kind.PARENTAGE else 0))
        frontier=[]
        available=MAX_NODES-len(selected)
        people=list(safe_profiles(member).filter(person_id__in=generations).order_by("name","person_id")[:available+1])
        bounded=bounded or len(people)>available
        for row in people[:available]:
            p=public_person(row)
            selected[p["id"]]={**p,"generation":generations[p["id"]],"roles":[]}
            frontier.append(p["id"])
    edges=list(links.filter(from_person_id__in=selected,to_person_id__in=selected)
        .order_by("from_person_id","to_person_id","pk")[:MAX_EDGES+1]) if depth else []
    bounded=bounded or len(edges)>MAX_EDGES
    nodes=[]
    for p in selected.values():
        nodes.append({key: (str(p[key]) if key=="id" else p[key])
                      for key in ("id","name","aliases","status","initials","years","generation","roles","reference","portrait_url","historical_presence","historical_death") if key in p})
    nodes.sort(key=lambda n:(n["generation"],n["name"].casefold(),n["id"]))
    return {"focus":str(focus_id),"nodes":nodes,
        "edges":[{"id":str(e.pk),"from":str(e.from_person_id),"to":str(e.to_person_id),
                  "kind":e.kind,"label":("Marriage" if e.union_kind=="marriage" else "Partnership")
                  if e.kind==Relationship.Kind.PARTNERSHIP else ("Adoptive parentage" if hasattr(e,"history_uncertain") and e.kind=="parentage" and (e.basis if member.is_steward else e.visible_basis)=="adoptive" else {"parentage":"Parentage","care":"Care","recognized":"Recognized relationship"}[e.kind]),**({"uncertain":e.history_uncertain,"basis":(e.basis if member.is_steward else e.visible_basis).capitalize()} if hasattr(e,"history_uncertain") else {})} for e in edges[:MAX_EDGES]],
        "bounded":bounded,"depth":depth,"max_depth":MAX_DEPTH}


def parse_state(data, member, *, require_focus=False):
    raw=data.get("focus")
    focus=None
    if raw:
        try: focus=uuid.UUID(str(raw))
        except (ValueError,TypeError):
            if require_focus: raise Http404
        if focus and not safe_profiles(member,historical=False).filter(person_id=focus).exists():
            if require_focus: raise Http404
            focus=None
    try: depth=max(0,min(MAX_DEPTH,int(data.get("depth",1))))
    except (ValueError,TypeError): depth=1
    state={"focus":str(focus) if focus else "", "depth": depth}
    from .historical import parse_history
    state.update(parse_history(data)[0])
    if data.get("group"):
        from .groups import find_group
        group=find_group(member,data["group"])
        if group:state["group"]=str(group.group_id)
    if data.get("selection"):
        from .selections import find_revision
        revision=find_revision(member,data["selection"])
        if revision:state["selection"]=str(revision.selection_id)
    if data.get("edition"):
        from .term_scope import edition_for
        edition=edition_for(member,data["edition"])
        if edition:state["edition"]=str(edition.pk)
    mode=data.get("mode","tree");basis=data.get("basis","all")
    if mode in ("fathers","heads","combined"):
        state["mode"]=mode
        if mode!="heads":state["basis"]=basis if basis in LINE_BASES else "all"
    for key,low,high in (("z",0.1,3.0),("x",-100000,100000),("y",-100000,100000)):
        try:
            v=float(data.get(key,""))
            if math.isfinite(v) and low<=v<=high:
                state[key]=round(v,3)
        except (ValueError,TypeError): pass
    if data.get("view")=="network":
        state["view"]="network"
        from .network_controls import parse as parse_network
        state.update(parse_network(data))
        origin={}
        for key in ("focus","depth","mode","basis","z","x","y"):
            if "tree_"+key in data:origin[key]=data.get("tree_"+key)
        if origin:
            original=parse_state(origin,member)
            for k,v in original.items():
                if k!="focus" or v:state["tree_"+k]=v
    return state


def network_return_state(state):
    # Camera and focus of the original tree remain independent of the network.
    origin={k[5:]:v for k,v in state.items() if k.startswith("tree_")}
    scope={k:state[k] for k in ("selection","group","edition","year","uncertain") if k in state}
    origin.setdefault("focus",state["focus"]);origin.setdefault("depth",state["depth"])
    return {**scope,**origin}


def return_context(member, data):
    from .paths import return_path_context
    from .family_lists import return_family_context
    path={**return_path_context(member,data),**return_family_context(member,data)}
    state=parse_state(data,member)
    from urllib.parse import parse_qsl
    qs=urlencode(state) if state["focus"] else ""
    preserved={}
    for query in (path.get("family_query",""),path.get("path_query",""),qs):
        preserved.update(parse_qsl(query,keep_blank_values=True))
    from .historical import parse_history
    preserved.update(parse_history(data)[0])
    from .comparison_views import return_to_comparison
    comparison=return_to_comparison(member,data)
    if comparison:preserved.update(parse_qsl(comparison["comparison_query"],keep_blank_values=True))
    from .map_views import return_to_map
    map_return=return_to_map(member,data)
    if map_return:preserved.update(parse_qsl(map_return["map_query"],keep_blank_values=True))
    return {**map_return,**comparison,"tree_query":qs,"return_tree":reverse("tree",args=[member.workspace_id])+"?"+qs if qs else "",
        "return_network":state.get("view")=="network","evidence_query":urlencode(preserved),**path}

LINE_MODES=("tree","fathers","heads","combined")
LINE_BASES=("all","birth","adoptive","other","unspecified")

def line_projection(member,focus_id,depth,mode,basis):
    """Only trace eligible father-parent edges; heads are independent annotations."""
    from .lines import heads_for,period_label
    row=safe_profiles(member).filter(person_id=focus_id).first()
    if not row:raise Http404
    focus=public_person(row)
    selected={focus_id:{**focus,"generation":0,"roles":["Focus"]}}
    edges=[];gaps=[];heads=[];bounded=False
    if mode in ("fathers","combined"):
        links=permitted_links(member).filter(kind="parentage")
        if member.is_steward:links=links.filter(parent_role="father")
        else:links=links.filter(role_shared=True,parent_role="father")
        if basis!="all":
            links=links.filter(basis=basis) if member.is_steward else links.filter(basis_shared=True,basis=basis)
        frontier=[focus_id]
        for step in range(1,depth+1):
            if not frontier:break
            candidates=list(links.filter(to_person_id__in=frontier).order_by("to_person_id","from_person_id","pk")[:MAX_EDGES+1])
            if len(candidates)>MAX_EDGES:bounded=True;candidates=candidates[:MAX_EDGES]
            hit={e.to_person_id for e in candidates}
            if not bounded:
                gaps.extend({"id":str(p),"name":selected[p]["name"]} for p in frontier if p not in hit)
            ids={e.from_person_id for e in candidates}-selected.keys()
            rows=list(safe_profiles(member).filter(person_id__in=ids).order_by("name","person_id")[:MAX_NODES-len(selected)+1])
            if len(rows)>MAX_NODES-len(selected):bounded=True;rows=rows[:MAX_NODES-len(selected)]
            frontier=[]
            for r in rows:
                p=public_person(r);selected[p["id"]]={**p,"generation":-step,"roles":["Father line"]};frontier.append(p["id"])
            for e in candidates:
                if e.from_person_id not in selected:continue
                roles=selected[e.from_person_id]["roles"]
                if "Father line" not in roles:roles.append("Father line")
                label=(e.basis if member.is_steward else e.visible_basis) or "Basis not shared or unspecified"
                edges.append({"id":str(e.pk),"from":str(e.from_person_id),"to":str(e.to_person_id),"kind":"parentage","label":"Father · "+label.capitalize(),"parent_name":selected[e.from_person_id]["name"],"child_name":selected[e.to_person_id]["name"],**({"uncertain":e.history_uncertain} if hasattr(e,"history_uncertain") else {})})
            if len(edges)>MAX_EDGES:bounded=True;edges=edges[:MAX_EDGES];break
            if len(selected)>=MAX_NODES:bounded=True;break
    if mode in ("heads","combined"):
        records=list(heads_for(member).order_by("person_id","start_year","end_year","pk")[:MAX_EDGES+1])
        bounded=bounded or len(records)>MAX_EDGES
        ids={h.person_id for h in records[:MAX_EDGES]}-selected.keys()
        rows=list(safe_profiles(member).filter(person_id__in=ids).order_by("name","person_id")[:MAX_NODES-len(selected)+1])
        if len(rows)>MAX_NODES-len(selected):bounded=True;rows=rows[:MAX_NODES-len(selected)]
        for r in rows:
            p=public_person(r)
            selected[p["id"]]={**p,"generation":0,"roles":[]}
        for h in records[:MAX_EDGES]:
            if h.person_id not in selected:continue
            p=selected[h.person_id]
            if "Family head" not in p["roles"]:p["roles"].append("Family head")
            if getattr(h,"history_uncertain",False):p["historical_head_uncertain"]=True
            heads.append({"id":str(h.pk),"person":str(h.person_id),"name":p["name"],"period":period_label(h.start_year,h.end_year),"outside_line":"Father line" not in p["roles"] and h.person_id!=focus_id,**({"uncertain":h.history_uncertain} if hasattr(h,"history_uncertain") else {})})
    nodes=[{k:str(p[k]) if k=="id" else p[k] for k in ("id","name","aliases","status","initials","years","generation","roles","reference","portrait_url","historical_presence","historical_death","historical_head_uncertain") if k in p} for p in selected.values()]
    nodes.sort(key=lambda n:(n["generation"],n["name"].casefold(),n["id"]))
    return {"focus":str(focus_id),"nodes":nodes,"edges":edges,"gaps":gaps,"heads":heads,"bounded":bounded,"depth":depth,"max_depth":MAX_DEPTH}
