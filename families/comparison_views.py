"""Read-only historical comparison interface; scope/camera are not comparison dates."""
from datetime import date
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET
from .access import membership_for
from .navigation import parse_state
from .historical import HistoryLimit,parse_history
from .history_comparison import compare,pair
from .groups import find_group
from .selections import find_revision
from .term_scope import edition_for


def origin(member,data):
    state=parse_state(data,member)
    # Never silently widen an explicitly requested but unavailable saved scope.
    if any(data.get(k) and not state.get(k) for k in ("group","selection","edition","focus")):raise Http404
    if state.get("group") and state.get("selection"):raise Http404
    group=find_group(member,state.get("group")) if state.get("group") else None
    if data.get("family"):
        family=str(data["family"])
        if not group or family not in group.recipe["families"]:raise Http404
        if not find_revision(member,family):raise Http404
        state["family"]=family
        if state.get("edition") and group.recipe.get("editions",{}).get(family)!=state["edition"]:raise Http404
    return state


def return_to_comparison(member,data):
    dates=pair(data)
    if not dates:return {}
    try:state=origin(member,data)
    except Http404:return {}
    query=urlencode({**state,**dates})
    return {"comparison_query":query,"return_comparison":reverse("history-compare",args=[member.workspace_id])+"?"+query}


@login_required
@require_GET
def history_compare(request,workspace_id):
    member=membership_for(request,workspace_id)
    state=origin(member,request.GET)
    dates=pair(request.GET)
    invalid=bool(any(k in request.GET for k in ("compare_from","compare_to","compare_uncertain")) and not dates)
    invalid=invalid or parse_history(request.GET)[1]
    if not dates and not invalid:
        year=state.get("year",date.today().year)
        dates={"compare_from":max(1,year-1),"compare_to":max(2,year),"compare_uncertain":state.get("uncertain","show")}
    context={"workspace":member.workspace,"member":member,"state":state,"dates":dates,
        "origin_query":urlencode(state),"invalid":invalid}
    if invalid:
        context["dates"]={k:str(request.GET.get(k,""))[:12] for k in ("compare_from","compare_to","compare_uncertain")}
        return render(request,"history_compare.html",context,status=400)
    try:
        result=compare(member,dates["compare_from"],dates["compare_to"],show_uncertain=dates["compare_uncertain"]=="show",
            selection=find_revision(member,state["selection"]) if "selection" in state else None,
            group=find_group(member,state["group"]) if "group" in state else None,
            family=state.get("family"),edition=edition_for(member,state["edition"]) if "edition" in state else None)
    except (HistoryLimit,ValueError) as exc:
        context["issue"]=str(exc)
        return render(request,"history_compare.html",context)
    q=urlencode({**state,**dates})
    rows=[{**r,"category":category,"url":r["url"]+"?"+q}
        for category in ("definite","uncertain") for r in result[category]]
    context.update(result=result,page=Paginator(rows,30).get_page(request.GET.get("page")),comparison_query=q,
        earlier_query=urlencode({**state,"year":dates["compare_from"],"uncertain":dates["compare_uncertain"]}),
        later_query=urlencode({**state,"year":dates["compare_to"],"uncertain":dates["compare_uncertain"]}))
    return render(request,"history_compare.html",context)
