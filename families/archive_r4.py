"""Portable accepted vocabulary evidence and immutable editions. No draft or access grants."""
import uuid
from collections import defaultdict
from .models import (PersonDescriptorRevision,RecognitionType,RecognitionRevision,TermException,
    TermVocabulary,TermCategory,TermPublication,VocabularyEdition)
from .archives import (require,keys,string,integer,boolean,ident,moment,rows,unique_map,reference,iso,
    set_times,canonical,MAX_HISTORY,MAX_RECORDS,MAX_BYTES)
from .archive_r3 import actor_label
from .term_exceptions import snapshot,digest
from .publications import scope_name,MAX_CATEGORIES,MAX_EXCEPTIONS

SECTIONS=("descriptors","recognition_types","recognition_revisions","exceptions","vocabularies","categories","publications","editions")

def export(workspace,pm,links):
    data={k:[] for k in SECTIONS};total=estimate=0
    lm={str(l.pk):str(l.logical_id) for l in links}
    def add(section,row):
        nonlocal total,estimate
        total+=1;estimate+=len(canonical(row))
        require(total<=MAX_HISTORY and estimate<=MAX_BYTES and len(data[section])<MAX_RECORDS,"Vocabulary history exceeds archive limits.")
        data[section].append(row)
    for d in PersonDescriptorRevision.objects.filter(person__workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        add("descriptors",{"id":str(d.logical_id),"person":pm[str(d.person_id)],"kind":d.kind,"value":d.value,"shared":d.shared,
            "source":d.source,"version":d.version,"actor":actor_label(d,"actor","origin_actor"),"created_at":iso(d.created_at)})
    tm={}
    for t in RecognitionType.objects.filter(workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        tm[t.pk]=str(t.logical_id)
        add("recognition_types",{"id":str(t.logical_id),"name":t.name,"normalized_name":t.normalized_name})
    for r in RecognitionRevision.objects.filter(relationship__workspace=workspace).select_related("actor").order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        add("recognition_revisions",{"id":str(r.logical_id),"relationship":lm[str(r.relationship_id)],"type":tm[r.recognition_type_id],
            "shared":r.shared,"source":r.source,"version":r.version,"actor":actor_label(r,"actor","origin_actor"),"created_at":iso(r.created_at)})
    em={}
    for e in TermException.objects.filter(workspace=workspace,status="approved").select_related("author","reviewer").order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        em[e.pk]=str(e.logical_id)
        add("exceptions",{"id":str(e.logical_id),"draft_ref":str(e.category_ref),"draft_version":e.draft_version,"rule":e.rule_snapshot,"rule_digest":e.rule_digest,
            "focus":pm[str(e.focus_id)],"target":pm[str(e.target_id)],"effect":e.effect,"source":e.source,"reason":e.reason,
            "base_versions":{pm[str(k)]:v for k,v in e.base_versions.items()},
            "author":actor_label(e,"author","origin_author"),"reviewer":actor_label(e,"reviewer","origin_reviewer"),
            "review_reason":e.review_reason,"reviewed_at":iso(e.reviewed_at),"created_at":iso(e.created_at)})
    vm={};cm={}
    for v in TermVocabulary.objects.filter(workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        vm[v.pk]=str(v.logical_id)
        add("vocabularies",{"id":str(v.logical_id),"name":v.name,"language":v.language,"normalized_name":v.normalized_name,"normalized_language":v.normalized_language})
    for c in TermCategory.objects.filter(vocabulary__workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        cm[c.pk]=str(c.logical_id)
        add("categories",{"id":str(c.logical_id),"vocabulary":vm[c.vocabulary_id]})
    pubs=TermPublication.objects.filter(workspace=workspace,status="approved").order_by("logical_id")
    pubm={pk:str(logical) for pk,logical in pubs.values_list("pk","logical_id")[:MAX_RECORDS+1]};require(len(pubm)<=MAX_RECORDS)
    for p in pubs.select_related("author","reviewer")[:MAX_RECORDS+1].iterator(chunk_size=128):
        xs=list(p.exceptions.values_list("pk",flat=True)[:MAX_EXCEPTIONS+1]);require(len(xs)<=MAX_EXCEPTIONS)
        add("publications",{"id":pubm[p.pk],"category":cm[p.category_id],"draft_ref":str(p.draft_ref),"draft_version":p.draft_version,
            "base":pubm[p.base_publication_id] if p.base_publication_id else None,"derived_from":pubm[p.derived_from_id] if p.derived_from_id else None,
            "rule":p.rule_snapshot,"rule_digest":p.rule_digest,"focus":pm[str(p.focus_id)],"exceptions":sorted(em[e] for e in xs),
            "change_note":p.change_note,"review_reason":p.review_reason,"review_digest":p.review_digest,"number":p.number,
            "author":actor_label(p,"author","origin_author"),"reviewer":actor_label(p,"reviewer","origin_reviewer"),
            "reviewed_at":iso(p.reviewed_at),"created_at":iso(p.created_at)})
    for e in VocabularyEdition.objects.filter(vocabulary__workspace=workspace).order_by("logical_id")[:MAX_RECORDS+1].iterator(chunk_size=128):
        versions=list(e.versions.values_list("pk",flat=True)[:MAX_CATEGORIES+1]);require(len(versions)<=MAX_CATEGORIES)
        add("editions",{"id":str(e.logical_id),"vocabulary":vm[e.vocabulary_id],"number":e.number,"changed":pubm[e.changed_version_id],
            "versions":sorted(pubm[p] for p in versions),"created_at":iso(e.created_at)})
    return data

def hex_digest(value):
    string(value,64,False);require(len(value)==64 and all(c in "0123456789abcdef" for c in value),"Invalid vocabulary digest.")

def validate_rule(row):
    rule=row["rule"]
    keys(rule,"vocabulary language label meaning bases branches definitions disabled_branches")
    for field,limit,blank in (("vocabulary",100,False),("language",80,True),("label",80,False),("meaning",300,False)):
        string(rule[field],limit,blank)
        require(rule[field]==rule[field].strip(),"Vocabulary text is not normalized.")
    hex_digest(row["rule_digest"])
    try:normalized=snapshot(rule)
    except (ValueError,TypeError,KeyError,RecursionError):require(False,"Invalid bounded vocabulary rule.")
    require(rule==normalized and digest(rule)==row["rule_digest"],"Vocabulary rule snapshot or digest is inconsistent.")

def history(groups,field="version"):
    for group in groups.values():
        ordered=sorted(group,key=lambda r:r[field])
        last=None
        for n,r in enumerate(ordered,1):
            integer(r[field],n,n)
            when=moment(r["created_at"])
            require(last is None or when>=last,"Vocabulary history is out of order.");last=when

def reviewed(row):
    string(row["author"],254,False);string(row["reviewer"],254,False)
    string(row["review_reason"],300)
    require(moment(row["reviewed_at"])>=moment(row["created_at"]),"Review predates submission.")

def validate(extension,people,links):
    keys(extension," ".join(SECTIONS))
    maps={k:unique_map(rows(extension[k],MAX_RECORDS)) for k in SECTIONS}
    require(0<sum(map(len,maps.values()))<=MAX_HISTORY,"Empty or oversized vocabulary history.")
    descriptors=defaultdict(list)
    for d in maps["descriptors"].values():
        keys(d,"id person kind value shared source version actor created_at")
        reference(d["person"],people);require(d["kind"]=="sex" and d["value"] in ("male","female","other","unknown"))
        boolean(d["shared"]);string(d["source"],300,False);integer(d["version"]);string(d["actor"],254,False);moment(d["created_at"])
        descriptors[(d["person"],d["kind"])].append(d)
    history(descriptors)
    types=maps["recognition_types"];names=set()
    for t in types.values():
        keys(t,"id name normalized_name");string(t["name"],100,False);string(t["normalized_name"],200,False)
        require(t["name"]==" ".join(t["name"].split()) and t["normalized_name"]==t["name"].casefold() and t["normalized_name"] not in names,"Duplicate or invalid recognition name.")
        names.add(t["normalized_name"])
    recognition=defaultdict(list)
    for r in maps["recognition_revisions"].values():
        keys(r,"id relationship type shared source version actor created_at");reference(r["relationship"],links);reference(r["type"],types)
        require(links[r["relationship"]]["kind"]=="recognized","Recognition category requires a recorded recognized link.")
        boolean(r["shared"]);string(r["source"],300,False);integer(r["version"]);string(r["actor"],254,False)
        require(moment(r["created_at"])>=moment(links[r["relationship"]]["created_at"]))
        recognition[r["relationship"]].append(r)
    history(recognition)
    exceptions=maps["exceptions"];seen=set()
    for e in exceptions.values():
        keys(e,"id draft_ref draft_version rule rule_digest focus target effect source reason base_versions author reviewer review_reason reviewed_at created_at")
        ident(e["draft_ref"]);integer(e["draft_version"]);validate_rule(e);reviewed(e)
        reference(e["focus"],people);reference(e["target"],people);require(e["focus"]!=e["target"] and e["effect"] in ("include","exclude"))
        string(e["source"],300,False);string(e["reason"],300,False)
        bases=e["base_versions"];require(type(bases) is dict and set(bases)=={e["focus"],e["target"]},"Invalid exception endpoint versions.")
        for ident_,v in bases.items():
            keys(v,"revision lifecycle");person=people[ident_]
            integer(v["revision"],1,len(person["revisions"]));integer(v["lifecycle"],1,person["lifecycle"])
            require(moment(person["revisions"][v["revision"]-1]["approved_at"])<=moment(e["created_at"]))
        signature=(e["draft_ref"],e["draft_version"],e["focus"],e["target"],e["effect"])
        require(signature not in seen,"Duplicate approved scoped exception.");seen.add(signature)
    vocab=maps["vocabularies"];names=set()
    for v in vocab.values():
        keys(v,"id name language normalized_name normalized_language");string(v["name"],100,False);string(v["language"],80)
        string(v["normalized_name"],200,False);string(v["normalized_language"],160)
        scope=(scope_name(v["name"]),scope_name(v["language"]))
        require(scope==(v["normalized_name"],v["normalized_language"]) and scope not in names,"Duplicate or invalid vocabulary scope.");names.add(scope)
    cats=maps["categories"];by_vocab=defaultdict(set)
    for c in cats.values():
        keys(c,"id vocabulary");reference(c["vocabulary"],vocab);by_vocab[c["vocabulary"]].add(c["id"])
        require(len(by_vocab[c["vocabulary"]])<=MAX_CATEGORIES)
    pubs=maps["publications"];by_category=defaultdict(list)
    for p in pubs.values():
        keys(p,"id category draft_ref draft_version base derived_from rule rule_digest focus exceptions change_note review_reason review_digest number author reviewer reviewed_at created_at")
        reference(p["category"],cats);ident(p["draft_ref"]);integer(p["draft_version"]);integer(p["number"]);validate_rule(p);reviewed(p);hex_digest(p["review_digest"])
        reference(p["focus"],people);string(p["change_note"],300,False)
        v=vocab[cats[p["category"]]["vocabulary"]]
        require(scope_name(p["rule"]["vocabulary"])==v["normalized_name"] and scope_name(p["rule"]["language"])==v["normalized_language"],"Term vocabulary scope changed.")
        selected=rows(p["exceptions"],MAX_EXCEPTIONS)
        for eid in selected:
            reference(eid,exceptions);e=exceptions[eid]
            require(e["draft_ref"]==p["draft_ref"] and e["draft_version"]==p["draft_version"] and e["rule_digest"]==p["rule_digest"] and moment(e["reviewed_at"])<=moment(p["created_at"]),"Publication exception scope differs from the reviewed exact draft.")
        require(selected==sorted(set(selected)),"Duplicate or unordered publication exceptions.")
        for ref in (p["base"],p["derived_from"]):
            if ref is not None:
                reference(ref,pubs);earlier=pubs[ref]
                require(earlier["category"]==p["category"] and earlier["number"]<p["number"] and moment(earlier["reviewed_at"])<=moment(p["created_at"]),"Invalid prior publication reference.")
        by_category[p["category"]].append(p)
    require(set(by_category)==set(cats),"Category lacks published history.")
    for versions in by_category.values():
        prior=None;last=None
        for n,p in enumerate(sorted(versions,key=lambda p:p["number"]),1):
            integer(p["number"],n,n);require(p["base"]==prior,"Publication base history is incomplete.")
            when=moment(p["reviewed_at"]);require(last is None or when>=last);last=when;prior=p["id"]
    editions=maps["editions"];by_edition=defaultdict(list);changed=set()
    for e in editions.values():
        keys(e,"id vocabulary number changed versions created_at");reference(e["vocabulary"],vocab);reference(e["changed"],pubs);integer(e["number"]);moment(e["created_at"])
        require(cats[pubs[e["changed"]]["category"]]["vocabulary"]==e["vocabulary"] and e["changed"] not in changed,"Edition changed version is out of scope or duplicated.")
        changed.add(e["changed"])
        versions=rows(e["versions"],MAX_CATEGORIES);active_categories=set()
        for pid in versions:
            reference(pid,pubs);p=pubs[pid]
            require(cats[p["category"]]["vocabulary"]==e["vocabulary"] and p["category"] not in active_categories and moment(p["reviewed_at"])<=moment(e["created_at"]),"Edition contains invalid versions.")
            active_categories.add(p["category"])
        require(versions==sorted(set(versions)) and e["changed"] in versions)
        by_edition[e["vocabulary"]].append(e)
    require(changed==set(pubs) and set(by_vocab)==set(by_edition)==set(vocab),"Vocabulary edition history is incomplete.")
    for vid,group in by_edition.items():
        active={};last=None
        for n,e in enumerate(sorted(group,key=lambda e:e["number"]),1):
            integer(e["number"],n,n);p=pubs[e["changed"]];when=moment(e["created_at"])
            require(last is None or when>=last,"Edition chronology is inconsistent.");last=when
            require(p["base"]==active.get(p["category"]),"Edition skipped or repeated a version.")
            active[p["category"]]=p["id"]
            require(e["versions"]==sorted(active.values()),"Edition does not preserve the other category versions.")
        require(set(active)==by_vocab[vid])

def restore(extension,workspace,pm,lm,actor):
    descriptors=[]
    for d in extension["descriptors"]:
        descriptors.append(PersonDescriptorRevision(logical_id=d["id"],person=pm[d["person"]],kind=d["kind"],value=d["value"],shared=d["shared"],
            source=d["source"],version=d["version"],actor=actor,origin_actor=d["actor"],operation=uuid.uuid4()))
    PersonDescriptorRevision.objects.bulk_create(descriptors,batch_size=300);set_times(PersonDescriptorRevision,descriptors,extension["descriptors"],["created_at"])
    types=[RecognitionType(workspace=workspace,logical_id=t["id"],name=t["name"],normalized_name=t["normalized_name"]) for t in extension["recognition_types"]]
    RecognitionType.objects.bulk_create(types,batch_size=300);tm={str(t.logical_id):t for t in types}
    recognition=[RecognitionRevision(logical_id=r["id"],relationship=lm[r["relationship"]],recognition_type=tm[r["type"]],shared=r["shared"],source=r["source"],
        version=r["version"],actor=actor,origin_actor=r["actor"],operation=uuid.uuid4()) for r in extension["recognition_revisions"]]
    RecognitionRevision.objects.bulk_create(recognition,batch_size=300);set_times(RecognitionRevision,recognition,extension["recognition_revisions"],["created_at"])
    exceptions=[]
    for e in extension["exceptions"]:
        exceptions.append(TermException(logical_id=e["id"],workspace=workspace,draft=None,category_ref=e["draft_ref"],draft_version=e["draft_version"],
            rule_snapshot=e["rule"],rule_digest=e["rule_digest"],focus=pm[e["focus"]],target=pm[e["target"]],effect=e["effect"],source=e["source"],reason=e["reason"],
            base_versions={str(pm[k].pk):v for k,v in e["base_versions"].items()},author=actor,origin_author=e["author"],reviewer=actor,origin_reviewer=e["reviewer"],
            status="approved",review_reason=e["review_reason"],reviewed_at=moment(e["reviewed_at"]),operation=uuid.uuid4()))
    TermException.objects.bulk_create(exceptions,batch_size=300);set_times(TermException,exceptions,extension["exceptions"],["created_at"])
    em={str(e.logical_id):e for e in exceptions}
    vocab=[TermVocabulary(workspace=workspace,logical_id=v["id"],name=v["name"],language=v["language"],normalized_name=v["normalized_name"],normalized_language=v["normalized_language"]) for v in extension["vocabularies"]]
    TermVocabulary.objects.bulk_create(vocab,batch_size=300);vm={str(v.logical_id):v for v in vocab}
    categories=[TermCategory(vocabulary=vm[c["vocabulary"]],logical_id=c["id"]) for c in extension["categories"]]
    TermCategory.objects.bulk_create(categories,batch_size=300);cm={str(c.logical_id):c for c in categories}
    pubm={}
    for p in sorted(extension["publications"],key=lambda p:(p["category"],p["number"])):
        obj=TermPublication.objects.create(workspace=workspace,logical_id=p["id"],category=cm[p["category"]],draft=None,draft_ref=p["draft_ref"],draft_version=p["draft_version"],
            base_publication=pubm.get(p["base"]),derived_from=pubm.get(p["derived_from"]),rule_snapshot=p["rule"],rule_digest=p["rule_digest"],focus=pm[p["focus"]],
            change_note=p["change_note"],review_reason=p["review_reason"],review_digest=p["review_digest"],number=p["number"],status="approved",
            author=actor,origin_author=p["author"],reviewer=actor,origin_reviewer=p["reviewer"],reviewed_at=moment(p["reviewed_at"]))
        pubm[p["id"]]=obj;obj.exceptions.set([em[e] for e in p["exceptions"]]);set_times(TermPublication,[obj],[p],["created_at"])
    for e in extension["editions"]:
        obj=VocabularyEdition.objects.create(logical_id=e["id"],vocabulary=vm[e["vocabulary"]],number=e["number"],changed_version=pubm[e["changed"]])
        obj.versions.set([pubm[p] for p in e["versions"]]);set_times(VocabularyEdition,[obj],[e],["created_at"])
