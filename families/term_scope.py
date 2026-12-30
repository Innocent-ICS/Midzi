"""One version-pinned, shared-only term annotation contract for all family views."""
import uuid
from collections import defaultdict
from .models import VocabularyEdition
from .navigation import safe_profiles,public_person,first_person
from .publications import published_result,mark_scope_uncertainty

def edition_for(member,ident):
    try:ident=uuid.UUID(str(ident))
    except (ValueError,TypeError,AttributeError):return None
    return VocabularyEdition.objects.filter(pk=ident,vocabulary__workspace=member.workspace,
        changed_version__workspace=member.workspace,changed_version__status="approved").select_related("vocabulary").first()

def edition_options(member):
    return list(VocabularyEdition.objects.filter(vocabulary__workspace=member.workspace,changed_version__workspace=member.workspace,
        changed_version__status="approved").select_related("vocabulary").order_by("vocabulary__name","vocabulary__language","-number")[:100])

def scope_for(member,state,default_focus=None,*,selection_result=None):
    selected=edition_for(member,state.get("edition"))
    options=edition_options(member)
    if not options:return {"options":[],"labels":{}}
    if selected and selected not in options:options.append(selected)
    focus=state.get("focus") or default_focus
    if not focus:
        row=first_person(member);focus=row["person_id"] if row else None
    focus_record=safe_profiles(member).filter(person_id=focus).first() if focus else None
    if not focus_record:focus=None
    allowed_people=allowed_edges=None
    if selection_result is not None:
        allowed_people={m["person"]["id"] for m in selection_result["members"]}
        allowed_edges={e["id"] for e in selection_result["edges"]}
    labels=defaultdict(list);limited=bool(selection_result and (selection_result["limited"] or selection_result["unavailable"] or selection_result["missing_explicit"]))
    if selected and focus:
        versions=list(selected.versions.filter(workspace=member.workspace,status="approved",category__vocabulary=selected.vocabulary).order_by("category_id")[:33])
        if len(versions)>32:limited=True;versions=versions[:32]
        # Bound total synchronous work across all senses, explicitly report partial results.
        divisor=max(1,len(versions))
        for version in versions:
            r=published_result(member,version,focus,limits=(max(1,3600//divisor),max(1,3600//divisor),max(1,300//divisor)),allowed_people=allowed_people,allowed_edges=allowed_edges)
            if selection_result is not None:mark_scope_uncertainty(member,r,selection_result,focus)
            if r["limited"] or r["unavailable"]:limited=True
            for m in r["matches"]:
                labels[str(m["person"]["id"])].append({"id":str(version.pk),"label":version.rule_snapshot["label"],
                    "meaning":version.rule_snapshot["meaning"],"version":version.number,"proofs":len(m["proofs"]),
                    "direct":bool(m.get("direct_inclusion")),**({"uncertain":m["uncertain"]} if "uncertain" in m else {})})
        for group in labels.values():group.sort(key=lambda x:(x["label"].casefold(),x["meaning"].casefold(),x["id"]))
    focus_options=safe_profiles(member).order_by("name","person_id")
    if allowed_people is not None:focus_options=focus_options.filter(person_id__in=allowed_people)
    return {"options":options,"edition":selected,"focus":public_person(focus_record) if focus_record else None,
        "focus_options":list(map(public_person,focus_options)),
        "focus_id":str(focus) if focus else "","labels":dict(labels),"limited":limited}
