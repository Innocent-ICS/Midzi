"""Read-only, bounded comparisons over current permitted evidence."""
from .navigation import public_person,safe_profiles
from .term_engine import evaluate
from .term_exceptions import apply_reviewed,snapshot

def preview(member,draft,data):
    return apply_reviewed(member,draft,data,evaluate(member,data["focus"],data["branches"],data["bases"],data["definitions"],data["disabled_branches"]))

def saved_data(draft,focus=None):
    return {**snapshot(draft),"version":draft.version,"focus":str(focus or draft.focus_id)}

def people(result):
    return {str(m["person"]["id"]):m["person"] for m in result["matches"]}

def complete(result):
    return not result["limited"] and not result["unavailable"]

def ordered(items):
    return sorted(items,key=lambda p:(p["name"].casefold(),str(p["id"])))

def explain_preview(member,draft,data,sense):
    result=preview(member,draft,data)
    current=people(result)
    checks=[]
    for key,expected in (("known_positive",True),("known_exclusion",False)):
        target=data.get(key)
        if not target:continue
        row=safe_profiles(member).filter(person_id=target).first()
        if not row:continue
        matched=target in current
        status=("pass" if matched==expected else "fail") if complete(result) else "unknown"
        checks.append({"person":public_person(row),"expected":expected,"status":status})
    result["checks"]=checks
    if draft and data.get("compare_saved"):
        prior=preview(member,draft,saved_data(draft))
        old=people(prior);certain=complete(result) and complete(prior)
        result["comparison"]={"version":draft.version,"complete":certain,
            "added":ordered(current[k] for k in current.keys()-old.keys()) if certain else [],
            "lost":ordered(old[k] for k in old.keys()-current.keys()) if certain else [],
            "prior_focus":next(iter(map(public_person,safe_profiles(member).filter(person_id=draft.focus_id))),None),
            "current_focus":next(iter(map(public_person,safe_profiles(member).filter(person_id=data["focus"]))),None)}
    if sense:
        other=preview(member,sense,saved_data(sense,data["focus"]))
        alternate=people(other)
        common=current.keys() & alternate.keys()
        result["overlap"]={"label":sense.label,"meaning":sense.meaning,"version":sense.version,"draft":sense.pk,
            "people":ordered(current[k] for k in common),"complete":complete(result) and complete(other),
            "matches":[m for m in other["matches"] if str(m["person"]["id"]) in common]}
    return result
