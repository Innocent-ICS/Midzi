"""Directory, graph and evidence views: read-only apart from POST search filters."""
import uuid
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404,render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .navigation import line_projection,first_person,parse_state,permitted_links,projection,public_person,return_context,safe_profiles,visible_period


@sensitive_post_parameters("q")
@login_required
@require_http_methods(["GET","POST"])
def directory(request,workspace_id):
    member=membership_for(request,workspace_id)
    data=request.POST if request.method=="POST" else request.GET
    state=parse_state(data,member)
    from .historical import parse_history,view_member,read_issue,HistoryLimit
    query=(request.POST.get("q","").strip()[:100] if request.method=="POST" else "")
    if parse_history(data)[1]:return read_issue(request,member,state,"Find people",invalid=True,post=True,search=query)
    viewer=view_member(member,state)
    try:return _directory(request,workspace_id,viewer,data,state,query)
    except HistoryLimit:return read_issue(request,member,state,"Find people",limit=True,post=True,search=query)


def _directory(request,workspace_id,member,data,state,query):
    from .historical import controls_context
    from .selections import find_revision,result_for
    selection=find_revision(member,state.get("selection"))
    if data.get("selection") and not selection:raise Http404
    from .groups import find_group,result_for as group_result_for
    group=find_group(member,state.get("group"))
    if data.get("group") and not group or (group and selection):raise Http404
    combined=group_result_for(member,group) if group else None
    group_members={str(m["person"]["id"]):m["families"] for m in combined["members"]} if combined is not None else {}
    if combined is not None:
        state.pop("edition",None)
        if not state["focus"] and combined["members"]:state["focus"]=str(combined["members"][0]["person"]["id"])
    selection_result=result_for(member,selection) if selection else None
    if selection_result and not state["focus"] and selection_result["members"]:
        ids={str(m["person"]["id"]) for m in selection_result["members"]}
        state["focus"]=selection.recipe["root"] if selection.recipe["root"] in ids else str(selection_result["members"][0]["person"]["id"])
    selected_ids={str(m["person"]["id"]) for m in selection_result["members"]} if selection_result is not None else None
    rows=safe_profiles(member).order_by("name","person_id")
    if query: rows=rows.filter(Q(name__icontains=query)|Q(aliases__icontains=query))
    pages=Paginator(rows,30)
    page=pages.get_page(data.get("page",1))
    records=[public_person(row) for row in page]
    from .term_scope import scope_for
    from .group_terms import scope_for as group_scope_for
    terms=group_scope_for(member,group,combined,state) if group else scope_for(member,state,selection_result=selection_result)
    if (group or terms.get("edition")) and not state["focus"]:state["focus"]=terms["focus_id"]
    for person in records:
        person["term_labels"]=terms["labels"].get(str(person["id"]),[])
        if selected_ids is not None:person["in_selection"]=str(person["id"]) in selected_ids
        if group:person["group_families"]=group_members.get(str(person["id"]),[])
    return render(request,"directory.html",{"workspace":member.workspace,"member":member,
        "records":records,"page":page,"query":query,"state":state,**controls_context(state),"history_form_post":True,"history_search":query,"term_scope":terms,"group_revision":group,"group_incomplete":bool(combined is not None and not combined["connected"]),"selection_revision":selection,"selection_partial":bool(selection_result and (selection_result["limited"] or selection_result["unavailable"] or selection_result["missing_explicit"])),**return_context(member,{**{k:v for k,v in data.dict().items() if k not in ("year","uncertain","clear_year")},**state})})


@login_required
@require_GET
def tree(request,workspace_id):
    member=membership_for(request,workspace_id)
    state=parse_state(request.GET,member,require_focus=True)
    from .map_views import return_to_map
    map_context=return_to_map(member,request.GET)
    if map_context:state["map_back"]=map_context["map_query"]
    from .historical import parse_history,view_member,controls_context,HistoryLimit
    network=state.get("view")=="network"
    def empty(**flags):
        return render(request,"tree.html",{"workspace":member.workspace,"member":member,"state":state,"network":network,
            **controls_context(state),**map_context,**flags},status=400 if flags.get("history_invalid") else 200)
    if parse_history(request.GET)[1]:return empty(history_invalid=True)
    viewer=view_member(member,state)
    try:
        if "year" in state and state["focus"] and not safe_profiles(viewer).filter(person_id=state["focus"]).exists():
            return empty(history_unavailable=True)
        return _tree(request,workspace_id,viewer,state)
    except HistoryLimit:
        return empty(history_limit=True)


def _tree(request,workspace_id,member,state):
    from .historical import controls_context,history_scope
    network=state.get("view")=="network"
    from .network_graph import full as full_network,scoped as scoped_network,list_edges
    from .navigation import network_return_state
    from .selections import find_revision,result_for,project
    selection=find_revision(member,state.get("selection"))
    if request.GET.get("selection") and not selection:raise Http404
    from .groups import find_group,result_for as group_result_for
    from .group_engine import project as project_group
    group=find_group(member,state.get("group"))
    if request.GET.get("group") and not group or (group and selection):raise Http404
    combined=group_result_for(member,group) if group else None
    selection_result=result_for(member,selection) if selection else None
    if group:
        ids={str(m["person"]["id"]) for m in combined["members"]}
        if not ids or (state["focus"] and state["focus"] not in ids):
            return render(request,"tree.html",{"workspace":member.workspace,"member":member,"state":state,"network":network,**controls_context(state),"group_revision":group,"group_unavailable":True})
        focus=uuid.UUID(state["focus"] or str(combined["members"][0]["person"]["id"]))
        state.pop("mode",None);state.pop("basis",None);state.pop("edition",None);state["depth"]=0
        graph=project_group(combined,focus);mode="tree"
        if network:graph=scoped_network(graph,combined)
    elif selection:
        ids={str(m["person"]["id"]) for m in selection_result["members"]}
        if not ids or (state["focus"] and state["focus"] not in ids):
            return render(request,"tree.html",{"workspace":member.workspace,"member":member,"state":state,"network":network,**controls_context(state),"selection_revision":selection,"selection_unavailable":True})
        focus=uuid.UUID(state["focus"] or (selection.recipe["root"] if selection.recipe["root"] in ids else str(selection_result["members"][0]["person"]["id"])))
        state.pop("mode",None);state.pop("basis",None);state["depth"]=0
        graph=project(selection_result,focus);mode="tree"
        if network:graph=scoped_network(graph,selection_result)
    else:
        if state["focus"]:focus=uuid.UUID(state["focus"])
        else:
            row=first_person(member)
            focus=row["person_id"] if row else None
        if not focus:return render(request,"tree.html",{"workspace":member.workspace,"member":member,"state":state,"network":network,**controls_context(state),"history_empty":bool(history_scope(member))})
        mode=state.get("mode","tree")
        if network:
            state.pop("mode",None);state.pop("basis",None);mode="tree"
            graph=full_network(member,focus,state["depth"])
        else:graph=projection(member,focus,state["depth"]) if mode=="tree" else line_projection(member,focus,state["depth"],mode,state.get("basis","all"))
    state["focus"]=str(focus)
    from .term_scope import scope_for
    from .group_terms import scope_for as group_scope_for
    terms=group_scope_for(member,group,combined,state) if group else scope_for(member,state,selection_result=selection_result)
    for node in graph["nodes"]:node["term_labels"]=terms["labels"].get(str(node["id"]),[])
    if network:
        from .network_controls import controls
        network_controls=controls(member,graph,state,terms,group,combined,selection_result)
    else:network_controls=None
    selection_root=selection_result["names"].get(uuid.UUID(selection.recipe["root"])) if selection and selection.recipe["root"] else None
    switch={"view":"network","focus":state["focus"],"depth":0 if selection or group else max(1,state["depth"])}
    for key in ("selection","group","edition","year","uncertain"):
        if key in state:switch[key]=state[key]
    for key in ("focus","depth","mode","basis","z","x","y"):
        if key in state:switch["tree_"+key]=state[key]
    if network:
        graph["tree_return"]=network_return_state(state)
    graph["state"]=state
    graph["workspace"]=str(member.workspace_id)
    graph["profile_base"]=reverse("profile",args=[workspace_id,uuid.UUID(int=0)])
    graph["relationship_base"]=reverse("relationship",args=[workspace_id,uuid.UUID(int=0)])
    graph["tree_url"]=reverse("tree",args=[workspace_id])
    archived_heads=[]
    if member.is_steward and mode in ("heads","combined") and not history_scope(member):
        from .lines import heads_for,period_label
        for h in heads_for(member,archived=True).filter(archived_at__isnull=False,person__archived_at=None).order_by("-archived_at")[:80]:
            row=safe_profiles(member).filter(person_id=h.person_id).first()
            if row:archived_heads.append({"id":h.pk,"name":row["name"],"period":period_label(h.start_year,h.end_year)})
    from .map_views import return_to_map
    return render(request,"tree.html",{**return_to_map(member,{"map_back":state.get("map_back","")}),"workspace":member.workspace,"member":member,"graph":graph,"archived_heads":archived_heads,
        "state":state,**controls_context(state),"mode":mode,"network":network,"network_controls":network_controls,"network_switch_query":urlencode(switch),"network_return_query":urlencode(graph.get("tree_return",{})),"network_edges":list_edges(graph) if network else [],"term_scope":terms,"group_revision":group,"group_incomplete":bool(combined is not None and not combined["connected"]),"group_uncertain":bool(combined and combined.get("uncertain_joins")),"selection_revision":selection,"selection_root":selection_root,"tree_query":urlencode(state),"focus":next(n for n in graph["nodes"] if n["id"]==str(focus)),
        "expand_depth":min(graph["max_depth"],state["depth"]+1),"collapse_depth":max(0,state["depth"]-1)})


@login_required
@require_GET
def relationship(request,workspace_id,relationship_id):
    member=membership_for(request,workspace_id)
    edge=get_object_or_404(permitted_links(member),pk=relationship_id)
    people={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=[edge.from_person_id,edge.to_person_id]))}
    if len(people)!=2: raise Http404
    labels={
        "parentage":("Parentage","Parent","Child","↓"),
        "care":("Care","Carer","Person cared for","↓"),
        "partnership":("Marriage" if edge.union_kind=="marriage" else "Partnership","Partner","Partner","↔"),
        "recognized":("Recognized relationship","Recognized relative","Recognized relative","↔"),
    }
    kind,first_role,second_role,arrow=labels[edge.kind]
    context={"workspace":member.workspace,"member":member,"from_person":people[edge.from_person_id],
             "to_person":people[edge.to_person_id],"kind":kind,"first_role":first_role,"second_role":second_role,"arrow":arrow,
             "public_context":edge.public_context if edge.shared else "",
             **return_context(member,request.GET)}
    from .historical import evidence_state
    context.update(evidence_state(member,request.GET,"links",edge.pk))
    from .relationship_timing import permitted_timing,timing_label,has_end,allowed
    timing=permitted_timing(member,edge)
    if timing:context["timing_label"]=timing_label(timing,interval=has_end(edge))
    if member.is_steward:
        context["can_review_timing"]=allowed(edge)
        context["timing_history"]=[{"summary":timing_label({"start":r.start,"end":r.end,"end_state":r.end_state},interval=has_end(edge)),
            "start_wording":r.start["wording"],"end_wording":r.end["wording"],"source":r.source,"actor":r.actor_label,"shared":r.shared} for r in edge.timing_revisions.select_related("actor").order_by("-version")]
    if edge.kind=="recognized":
        from .recognition import current_rows
        context["recognition_category"]=current_rows(member).filter(relationship_id=edge.pk).values_list("recognition_type__name",flat=True).first()
    if edge.kind in ("partnership","care") and edge.extended and (member.is_steward or edge.period_shared):
        from .connections import period_label
        context["period"]=period_label(*visible_period(member,edge))
    if member.is_steward:
        context.update(relationship_id=edge.pk,source=edge.source,role=edge.parent_role,basis=edge.basis,shared=edge.shared,
                       original=edge.proposal_id,created_at=edge.created_at,changes=edge.record_changes.select_related("actor").order_by("-created_at"),
                       adoption_origin=edge.get_adoption_origin_display(),care_kind=edge.get_care_kind_display(),
                       private_context=edge.private_context,recognized_label=edge.recognized_label,recognition_scope=edge.recognition_scope,
                       recorded_by=edge.origin_recorded_by or (edge.recorded_by.username if edge.recorded_by_id else None),context_revisions=edge.context_revisions.select_related("actor").order_by("-version"),can_amend=edge.kind=="partnership" or (edge.kind=="parentage" and edge.basis=="adoptive"))
    else:
        if edge.visible_basis:context["public_basis"]=edge.visible_basis
        if edge.visible_role:context["public_role"]=edge.visible_role
    if member.is_steward:
        history=[]
        for rev in context.get("context_revisions",[]):
            changes=[]
            for k,label in (("adoption_origin","Adoption origin"),("basis_shared","Basis shared"),("role_shared","Role shared"),("union_kind","Union type"),("start_year","Start year"),("end_year","End year"),("end_state","End status"),("period_shared","Period shared"),("private_context","Private context"),("public_context","Shared description")):
                if rev.before.get(k)!=rev.after.get(k):
                    def fmt(value):
                        if value is None or value=="":return "Not recorded"
                        if isinstance(value,bool):return "Yes" if value else "No"
                        return str(value).capitalize() if k in ("adoption_origin","union_kind","end_state") else str(value)
                    changes.append({"label":label,"before":fmt(rev.before.get(k)),"after":fmt(rev.after.get(k))})
            history.append({"source":rev.source,"actor":rev.actor_label,"date":rev.created_at,"changes":changes})
        context["context_history"]=history
    return render(request,"relationship.html",context)
