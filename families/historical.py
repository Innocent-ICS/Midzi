"""Request-scoped, read-only historical projection over authorized records.

Use a bounded compact evidence scan once per viewer and cutoff. No names,
source text, exact days or full private records enter this computation.
Ordinary all-recorded views keep their existing lazy query behavior.
"""
from copy import copy
from dataclasses import dataclass,field
from functools import cached_property

from django.db.models import Case,When,Value,F,OuterRef,Subquery,IntegerField,BooleanField,CharField
from django.db.models.functions import ExtractYear
from .temporal import DateEvidence,INCLUDED,EXCLUDED,UNCERTAIN,occurred,interval_at,person_at,combine

MAX_PEOPLE=10000
MAX_LINKS=30000
MAX_HEADS=30000


class HistoryLimit(Exception):
    """Do not present a truncated historical graph as a complete result."""


@dataclass
class HistoricalScope:
    year:int
    show_uncertain:bool=True
    cache:dict=field(default_factory=dict,repr=False)


def with_history(member,year,show_uncertain=True):
    if type(year) is not int or not 1<=year<=9999:raise ValueError("Choose a valid historical year.")
    viewer=copy(member)
    viewer.history_scope=HistoricalScope(year,bool(show_uncertain))
    return viewer


def history_scope(member):
    return getattr(member,"history_scope",None)


def snapshot(member):
    scope=history_scope(member)
    if scope is None:return None
    key=(member.workspace_id,member.account_id,member.role,member.active)
    if key not in scope.cache:scope.cache[key]=Snapshot(member,scope)
    return scope.cache[key]


def _bounded(q,limit):
    rows=list(q[:limit+1])
    if len(rows)>limit:raise HistoryLimit("This family exceeds the supported historical evidence limit. No partial snapshot was returned.")
    return rows


class Snapshot:
    def __init__(self,member,scope):
        self.member=member
        self.scope=scope
        self.year=scope.year

    @cached_property
    def people(self):
        from .access import profiles_for
        from .models import ProfileRevision,LifeDecision
        if not self.member.active:return {}
        records=_bounded(profiles_for(self.member).annotate(
            permitted_birth=Case(When(status=ProfileRevision.Status.DECEASED,then="birth_year"),output_field=IntegerField()),
            permitted_death=Case(When(status=ProfileRevision.Status.DECEASED,then="death_year"),output_field=IntegerField()),
        ).values("person_id","status","permitted_birth","permitted_death").order_by("person_id"),MAX_PEOPLE)
        # Birth/death detail for a living or unknown-status person is withheld
        # even in a steward's shared canvas. Select the current reviewed,
        # explicitly shared account, never an older preferred decision.
        deceased=[r["person_id"] for r in records if r["status"]==ProfileRevision.Status.DECEASED]
        claims=LifeDecision.objects.filter(event__person_id__in=deceased,event__kind__in=("birth","death"),
            version=F("event__version"),shared=True,preferred__event_id=F("event_id")).annotate(
            day_year=ExtractYear("preferred__exact_day"),
        ).values("event__person_id","event__kind","preferred__precision","preferred__start_year","preferred__end_year","day_year").order_by("event_id")
        selected={}
        for row in _bounded(claims,MAX_PEOPLE*2):
            precision=row["preferred__precision"]
            value=DateEvidence(precision,row["day_year"] if precision=="day" else row["preferred__start_year"],row["preferred__end_year"])
            selected.setdefault((row["event__person_id"],row["event__kind"]),value)
        return {r["person_id"]:person_at(self.year,
            selected.get((r["person_id"],"birth"),DateEvidence.year(r["permitted_birth"])),
            selected.get((r["person_id"],"death"),DateEvidence.year(r["permitted_death"]))) for r in records}

    @cached_property
    def links(self):
        from .navigation import permitted_links
        from .models import RelationshipTimingRevision
        if not self.member.active:return {}
        owner=self.member.is_steward
        columns=("basis","start_year","end_year","end_state") if owner else ("visible_basis","visible_start","visible_end","visible_state")
        rows=_bounded(permitted_links(self.member,historical=False).values("pk","kind","from_person_id","to_person_id",*columns).order_by("pk"),MAX_LINKS)
        # Select latest before filtering visibility. A withheld new account
        # cannot resurrect old timing. Original independently shared period
        # remains available exactly as when no new account exists.
        latest=RelationshipTimingRevision.objects.filter(relationship_id=OuterRef("relationship_id")).order_by("-version").values("version")[:1]
        q=RelationshipTimingRevision.objects.filter(relationship_id__in=[r["pk"] for r in rows],version=Subquery(latest))
        if not owner:q=q.filter(shared=True)
        revisions={r["relationship_id"]:r for r in _bounded(q.values("relationship_id","start__precision","start__low","start__high",
              "end__precision","end__low","end__high","end_state").order_by("relationship_id"),MAX_LINKS)}
        result={};self.periods={}
        for row in rows:
            a=self.people.get(row["from_person_id"]);b=self.people.get(row["to_person_id"])
            if not a or not b:continue
            prior=combine(a.presence,b.presence)
            basis,start,end,state=(row[k] for k in columns)
            kind=row["kind"];timing=revisions.get(row["pk"])
            if kind=="parentage" and basis=="birth":
                # Birth parentage is effective once its endpoints exist.
                active=INCLUDED
            else:
                start_date=DateEvidence.year(start);end_date=DateEvidence.year(end)
                if timing:
                    start_date=DateEvidence(timing["start__precision"],timing["start__low"],timing["start__high"])
                    end_date=DateEvidence(timing["end__precision"],timing["end__low"],timing["end__high"])
                    state=timing["end_state"]
                    self.periods[row["pk"]]={"start":{"precision":start_date.precision,"low":start_date.start,"high":start_date.end},
                        "end":{"precision":end_date.precision,"low":end_date.start,"high":end_date.end},"end_state":state}
                if kind in ("partnership","care"):
                    active=interval_at(self.year,start_date,end_date,state)
                else:
                    active=occurred(self.year,start_date)
            result[row["pk"]]=combine(prior,active)
        return result

    @cached_property
    def heads(self):
        from .lines import heads_for
        if not self.member.active:return {}
        rows=_bounded(heads_for(self.member,historical=False).values("pk","person_id","start_year","end_year").order_by("pk"),MAX_HEADS)
        return {r["pk"]:combine(self.people[r["person_id"]].presence,
            interval_at(self.year,DateEvidence.year(r["start_year"]),DateEvidence.year(r["end_year"]),"ended" if r["end_year"] is not None else "unknown"))
            for r in rows if r["person_id"] in self.people}

    def visible(self,states):
        return [key for key,state in states.items() if state.visible(self.scope.show_uncertain)]


def filter_profiles(member,rows):
    snap=snapshot(member)
    if snap is None:return rows
    states=snap.people
    ids=[k for k,p in states.items() if p.presence.visible(snap.scope.show_uncertain)]
    return rows.filter(person_id__in=ids).annotate(
        historical_presence=Case(When(person_id__in=[k for k,p in states.items() if p.presence==UNCERTAIN],then=Value("uncertain")),default=Value("included"),output_field=CharField()),
        historical_death=Case(When(person_id__in=[k for k,p in states.items() if p.death==INCLUDED],then=Value("included")),
            When(person_id__in=[k for k,p in states.items() if p.death==EXCLUDED],then=Value("excluded")),
            default=Value("uncertain"),output_field=CharField()))


def filter_records(member,rows,field):
    snap=snapshot(member)
    if snap is None:return rows
    states=getattr(snap,field)
    return rows.filter(pk__in=snap.visible(states)).annotate(
        history_uncertain=Case(When(pk__in=[k for k,v in states.items() if v==UNCERTAIN],then=Value(True)),default=Value(False),output_field=BooleanField()))


def reviewed_period(member,link):
    snap=snapshot(member)
    if snap is None:return ""
    _=snap.links
    timing=snap.periods.get(link.pk)
    if timing:
        from .relationship_timing import timing_label
        return timing_label(timing,interval=link.kind in ("partnership","care"))
    return ""


def parse_history(data):
    """Normalize the date controls without guessing or silently widening scope."""
    if data.get("clear_year")=="1":return {},False
    raw=str(data.get("year","")).strip()
    if not raw:return {},False
    if not raw.isascii() or not raw.isdigit() or len(raw)>4:return {},True
    year=int(raw)
    mode=data.get("uncertain","show")
    if not 1<=year<=9999 or mode not in ("show","hide"):return {},True
    return {"year":year,"uncertain":mode},False


def view_member(member,state):
    return with_history(member,state["year"],state.get("uncertain")!="hide") if "year" in state else member


def controls_context(state):
    from urllib.parse import urlencode
    rest={k:v for k,v in state.items() if k not in ("year","uncertain")}
    return {"history_origin_query":urlencode(state),"history_active":"year" in state,"history_form_state":rest,
        "history_reset_query":urlencode(rest),"history_query":urlencode({k:state[k] for k in ("year","uncertain") if k in state})}


def origin_state(member,data):
    # Preserve the graph origin without interpreting a list or path endpoint
    # as a new graph focus. Check current permission, not historical eligibility.
    if not data.get("focus"):return {}
    from .navigation import parse_state
    return parse_state(data,member)


def read_issue(request,member,state,title,*,invalid=False,limit=False,unavailable=False,post=False,search=""):
    from django.shortcuts import render
    return render(request,"history_issue.html",{"workspace":member.workspace,"member":member,"state":state,
        "title":title,"history_invalid":invalid,"history_limit":limit,"history_unavailable":unavailable,
        "history_form_post":post,"history_search":search,**controls_context(state)},status=400 if invalid else 200)


def saved_scope_state(member,data,kind,ident):
    # A saved-family detail is pinned by its URL, not an arbitrary query scope.
    state={**origin_state(member,data),**parse_history(data)[0]}
    state.pop("group" if kind=="selection" else "selection",None)
    if kind=="group":state.pop("edition",None)
    state[kind]=str(ident)
    return state


def dated_events(member,entries):
    scope=history_scope(member)
    if not scope:return entries
    output=[]
    for entry in entries:
        state=occurred(scope.year,entry["date_evidence"])
        if state.visible(scope.show_uncertain):
            output.append({**entry,"historical_uncertain":state==UNCERTAIN,"historical_state":state.value})
    return output


def evidence_state(member,data,kind,ident):
    # Evidence itself is authorized in the current record view. The dated
    # classification only explains its role at the selected cutoff.
    state,invalid=parse_history(data)
    if invalid:return {"history_invalid":True}
    if not state:return {}
    viewer=view_member(member,state)
    try:
        snap=snapshot(viewer)
        outcome=getattr(snap,kind).get(ident,EXCLUDED)
        return {"history_active":True,"history_year":state["year"],"evidence_history_state":outcome.value}
    except HistoryLimit:return {"history_limit":True,"history_year":state["year"]}
