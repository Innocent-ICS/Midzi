"""Portable selection and group recipes: logical references, immutable reviewed history."""
import uuid
from collections import defaultdict
from .models import FamilySelection,FamilySelectionRevision,FamilyGroup,FamilyGroupRevision,VocabularyEdition
from .archives import require,keys,string,integer,boolean,moment,rows,unique_map,reference,iso,set_times,canonical,MAX_HISTORY,MAX_RECORDS,MAX_BYTES
from .archive_r3 import actor_label
from .selection_engine import normalize
from .group_engine import normalize_families,normalize_joins,connected

SECTIONS=("selections","selection_revisions","groups","group_revisions")

def selection_recipe(recipe,people):
    # Map physical<->logical IDs without preserving incidental UUID ordering.
    require(normalize(recipe)==recipe,"Invalid saved family recipe.")
    return normalize({**recipe,"root":people[recipe["root"]] if recipe["root"] else None,
        "includes":[people[p] for p in recipe["includes"]],"excludes":[people[p] for p in recipe["excludes"]]})

def group_recipe(recipe,families,people,links,editions):
    require(type(recipe) is dict and set(recipe) in ({"families","joins","family_versions"},{"families","joins","family_versions","editions"}),"Invalid combined family recipe.")
    original=normalize_families(recipe["families"])
    require(original==recipe["families"] and normalize_joins(recipe["joins"],original)==recipe["joins"])
    require(type(recipe["family_versions"]) is dict and set(recipe["family_versions"])==set(original))
    pins=recipe.get("editions",{})
    require(type(pins) is dict and set(pins)<=set(original))
    members=normalize_families([families[f] for f in original])
    joins=[]
    for j in recipe["joins"]:
        a,b=sorted([families[j["a"]],families[j["b"]]])
        joins.append({"a":a,"b":b,"kind":j["kind"],"evidence":(people if j["kind"]=="person" else links)[j["evidence"]]})
    return {"families":members,"joins":normalize_joins(joins,members),"family_versions":{families[f]:v for f,v in recipe["family_versions"].items()},
        "editions":{families[f]:editions[e] for f,e in pins.items()}}

def export(workspace,pm,links):
    out={k:[] for k in SECTIONS};total=estimate=0
    lm={str(l.pk):str(l.logical_id) for l in links}
    em={str(pk):str(logical) for pk,logical in VocabularyEdition.objects.filter(vocabulary__workspace=workspace).values_list("pk","logical_id")[:MAX_RECORDS+1]}
    require(len(em)<=MAX_RECORDS)
    fm={};gm={}
    def add(section,row):
        nonlocal total,estimate
        total+=1;estimate+=len(canonical(row))
        require(total<=MAX_HISTORY and estimate<=MAX_BYTES and len(out[section])<MAX_RECORDS,"Saved family history exceeds archive limits.")
        out[section].append(row)
    for s in FamilySelection.objects.filter(workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        fm[str(s.pk)]=str(s.logical_id);add("selections",{"id":str(s.logical_id)})
    for r in FamilySelectionRevision.objects.filter(selection__workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        add("selection_revisions",{"id":str(r.logical_id),"selection":fm[str(r.selection_id)],"version":r.version,"name":r.name,
            "recipe":selection_recipe(r.recipe,pm),"shared":r.shared,"source":r.source,"actor":actor_label(r,"actor","origin_actor"),"created_at":iso(r.created_at)})
    for g in FamilyGroup.objects.filter(workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        gm[str(g.pk)]=str(g.logical_id);add("groups",{"id":str(g.logical_id)})
    for r in FamilyGroupRevision.objects.filter(group__workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        add("group_revisions",{"id":str(r.logical_id),"group":gm[str(r.group_id)],"version":r.version,"name":r.name,
            "recipe":group_recipe(r.recipe,fm,pm,lm,em),"shared":r.shared,"archived":r.archived,"source":r.source,
            "actor":actor_label(r,"actor","origin_actor"),"created_at":iso(r.created_at)})
    return out

def revision(row):
    string(row["name"],100,False);string(row["source"],300,False);string(row["actor"],254,False)
    integer(row["version"]);boolean(row["shared"]);moment(row["created_at"])

def histories(records,expected,field):
    by=defaultdict(list)
    for r in records.values():by[r[field]].append(r)
    require(set(by)==set(expected),"A saved family identity has no revision history.")
    versions={}
    for k,history in by.items():
        history.sort(key=lambda r:r["version"])
        prev=None
        for n,r in enumerate(history,1):
            integer(r["version"],n,n)
            when=moment(r["created_at"])
            require(prev is None or when>=moment(prev["created_at"]),"Saved family history is out of order.")
            if field=="group":
                if r["archived"]:
                    require(prev is not None and not prev["archived"] and not r["shared"] and r["recipe"]==prev["recipe"] and r["name"]==prev["name"],"Ungroup must archive the prior view without changing it.")
                elif prev:require(not prev["archived"],"Archived combined view cannot silently become active.")
            prev=r
            versions[k,n]=r
    return versions

def validate(extension,people,links,editions):
    keys(extension," ".join(SECTIONS))
    maps={k:unique_map(rows(extension[k],MAX_RECORDS)) for k in SECTIONS}
    require(0<sum(map(len,maps.values()))<=MAX_HISTORY,"Empty or oversized saved family history.")
    families=maps["selections"];groups=maps["groups"]
    for family in families.values():keys(family,"id")
    for group in groups.values():keys(group,"id")
    for r in maps["selection_revisions"].values():
        keys(r,"id selection version name recipe shared source actor created_at");revision(r);reference(r["selection"],families)
        recipe=r["recipe"]
        require(normalize(recipe)==recipe,"Invalid or noncanonical selection recipe.")
        ids=recipe["includes"]+recipe["excludes"]+([recipe["root"]] if recipe["root"] else [])
        for p in ids:
            reference(p,people)
            require(moment(people[p]["revisions"][0]["approved_at"])<=moment(r["created_at"]),"Selection references a later person.")
    version_map=histories(maps["selection_revisions"],families,"selection")
    identities=tuple({k:k for k in source} for source in (families,people,links,editions))
    for r in maps["group_revisions"].values():
        keys(r,"id group version name recipe shared archived source actor created_at");revision(r);boolean(r["archived"]);reference(r["group"],groups)
        recipe=r["recipe"];keys(recipe,"families joins family_versions editions")
        # Logical canonical form uses the identical exact-join contract.
        require(group_recipe(recipe,*identities)==recipe,"Invalid or noncanonical combined view.")
        require(connected(recipe["families"],[{**j,"valid":True} for j in recipe["joins"]]),"Recorded reviewed joins do not connect the chosen families.")
        when=moment(r["created_at"])
        for f,v in recipe["family_versions"].items():
            integer(v);prior=version_map.get((f,v));require(prior is not None and moment(prior["created_at"])<=when,"Missing or later reviewed family version.")
            if r["shared"]:require(prior["shared"],"Shared combined view requires shared reviewed families.")
        for e in recipe["editions"].values():
            reference(e,editions);require(moment(editions[e]["created_at"])<=when,"Pinned edition did not yet exist.")
        for j in recipe["joins"]:
            if j["kind"]=="person":
                require(moment(people[j["evidence"]]["revisions"][0]["approved_at"])<=when,"Join references a later identity.")
            else:require(moment(links[j["evidence"]]["created_at"])<=when,"Join references a later link.")
    histories(maps["group_revisions"],groups,"group")

def restore(extension,workspace,pm,lm,actor):
    families=[FamilySelection(workspace=workspace,logical_id=r["id"]) for r in extension["selections"]]
    FamilySelection.objects.bulk_create(families,batch_size=300)
    fm={str(f.logical_id):f for f in families}
    people={k:str(p.pk) for k,p in pm.items()}
    links={k:str(l.pk) for k,l in lm.items()}
    edition_ids={str(logical):str(pk) for pk,logical in VocabularyEdition.objects.filter(vocabulary__workspace=workspace).values_list("pk","logical_id")}
    family_ids={k:str(f.pk) for k,f in fm.items()}
    revisions=[FamilySelectionRevision(selection=fm[r["selection"]],logical_id=r["id"],version=r["version"],name=r["name"],
        recipe=selection_recipe(r["recipe"],people),shared=r["shared"],source=r["source"],actor=actor,origin_actor=r["actor"],operation=uuid.uuid4())
        for r in extension["selection_revisions"]]
    FamilySelectionRevision.objects.bulk_create(revisions,batch_size=300);set_times(FamilySelectionRevision,revisions,extension["selection_revisions"],["created_at"])
    groups=[FamilyGroup(workspace=workspace,logical_id=r["id"]) for r in extension["groups"]]
    FamilyGroup.objects.bulk_create(groups,batch_size=300)
    gm={str(g.logical_id):g for g in groups}
    revisions=[FamilyGroupRevision(group=gm[r["group"]],logical_id=r["id"],version=r["version"],name=r["name"],
        recipe=group_recipe(r["recipe"],family_ids,people,links,edition_ids),shared=r["shared"],archived=r["archived"],
        source=r["source"],actor=actor,origin_actor=r["actor"],operation=uuid.uuid4()) for r in extension["group_revisions"]]
    FamilyGroupRevision.objects.bulk_create(revisions,batch_size=300);set_times(FamilyGroupRevision,revisions,extension["group_revisions"],["created_at"])
