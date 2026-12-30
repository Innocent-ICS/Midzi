"""Each pinned edition is evaluated within its original family, never the union."""
import uuid
from collections import defaultdict
from .term_scope import edition_for
from .publications import published_result,mark_scope_uncertainty

def family_scope(member,revision,result,family):
    scoped=result["family_scopes"].get(family)
    edition=edition_for(member,revision.recipe.get("editions",{}).get(family))
    if scoped is None or edition is None:return None,None
    return scoped,edition

def scope_for(member,revision,result,state,default_focus=None):
    try:focus=uuid.UUID(str(state.get("focus") or default_focus))
    except (ValueError,TypeError,AttributeError):focus=None
    if not focus and result["members"]:focus=result["members"][0]["person"]["id"]
    focus_person=next((m["person"] for m in result["members"] if m["person"]["id"]==focus),None)
    rows=[];tasks=[];labels=defaultdict(list);limited=False;outside=[]
    for family in result["families"]:
        scoped,edition=family_scope(member,revision,result,family["id"])
        row={**family,"edition":edition,"status":"No vocabulary selected"};rows.append(row)
        if not edition:continue
        allowed_people={m["person"]["id"] for m in scoped["members"]}
        if focus not in allowed_people:
            row["status"]="Focus is not in this family; no labels."
            outside.append(row["name"])
            continue
        if scoped["limited"] or scoped["unavailable"] or scoped["missing_explicit"]:
            row["status"]="Family scope incomplete; labels may be incomplete."
            limited=True
        else:row["status"]="Using this family's shared records."
        versions=list(edition.versions.filter(workspace=member.workspace,status="approved",category__vocabulary=edition.vocabulary).order_by("category_id")[:33])
        if len(versions)>32:limited=True;versions=versions[:32]
        for version in versions:tasks.append((row,edition,version,allowed_people,{e["id"] for e in scoped["edges"]}))
    divisor=max(1,len(tasks))
    for row,edition,version,people,edges in tasks:
        r=published_result(member,version,focus,limits=(max(1,3600//divisor),max(1,3600//divisor),max(1,300//divisor)),allowed_people=people,allowed_edges=edges)
        mark_scope_uncertainty(member,r,result["family_scopes"][row["id"]],focus)
        if r["limited"] or r["unavailable"]:limited=True;row["status"]="Some label calculations incomplete."
        for m in r["matches"]:
            labels[str(m["person"]["id"])].append({"id":str(version.pk),"label":version.rule_snapshot["label"],"meaning":version.rule_snapshot["meaning"],
                "version":version.number,"proofs":len(m["proofs"]),"direct":bool(m.get("direct_inclusion")),**({"uncertain":m["uncertain"]} if "uncertain" in m else {}),
                "family":row["name"],"family_id":row["id"],"vocabulary":edition.vocabulary.name,"language":edition.vocabulary.language,
                "edition":edition.number,"edition_id":str(edition.pk),"focus":str(focus),"focus_name":focus_person["name"] if focus_person else "Unavailable"})
    for terms in labels.values():terms.sort(key=lambda t:(t["family"].casefold(),t["family_id"],t["label"].casefold(),t["id"]))
    return {"options":[],"labels":dict(labels),"group_rows":rows,"focus":focus_person,"focus_id":str(focus) if focus else "","limited":limited,
        "focus_options":[m["person"] for m in result["members"]],"outside":outside}
