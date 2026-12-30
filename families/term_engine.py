"""Bounded deterministic family-authored primitive routes, not inferred identities."""
import uuid
from collections import defaultdict
from django.db.models import Q
from .navigation import safe_profiles,public_person
from .paths import eligible_links,step_for
from .descriptors import current_descriptor

STEPS=(("parent","Parent"),("child","Child"),("sibling","Sibling sharing recorded parents"),("partner","Partner"),
       ("carer","Carer"),("cared_for","Person cared for"),("recognized","Recognized relationship"),("use","Reusable path"))
ROLES=(("","Any recorded parent role"),("father","Father role"),("mother","Mother role"),("other","Other role"),("unspecified","Explicitly unspecified"))
SEX=(("","Any reported descriptor"),("male","Male"),("female","Female"),("other","Other"))
BASES=(("all","All recorded bases"),("birth","Birth"),("adoptive","Adoptive"),("other","Other"),("unspecified","Explicitly unspecified"))
MAX_BRANCHES=8
MAX_HOPS=8
MAX_STATES=3600
MAX_EDGE_READ=3600
MAX_PROOFS=300

class RuleError(ValueError):pass
class LimitReached(Exception):pass

def normalize(branches,bases,*,strict_hops=True):
    from .term_rules import normalize_rules
    b,v,_,_,_=normalize_rules(branches,bases,strict=strict_hops)
    return b,v

def evaluate(member,focus,branches,bases,definitions=None,disabled=None,*,limits=None,allowed_people=None,allowed_edges=None):
    state_limit,edge_limit,proof_limit=limits or (MAX_STATES,MAX_EDGE_READ,MAX_PROOFS)
    from .term_rules import normalize_rules
    from .recognition import current_rows
    recognition_names={}
    _,bases,_,_,expanded=normalize_rules(branches,bases,definitions,disabled)
    try:focus=uuid.UUID(str(focus))
    except (ValueError,TypeError):return {"matches":[],"limited":False,"unavailable":True}
    if (allowed_people is not None and focus not in allowed_people) or not safe_profiles(member).filter(person_id=focus).exists():return {"matches":[],"limited":False,"unavailable":True}
    query=eligible_links(member,("parentage","marriage","partnership","care","recognized"))
    if allowed_edges is not None:query=query.filter(pk__in=allowed_edges)
    if allowed_people is not None:query=query.filter(from_person_id__in=allowed_people,to_person_id__in=allowed_people)
    adjacency={};descriptors={};recognition_cache={};states=0;reads=0;proofs=0
    def consume():
        nonlocal states
        states+=1
        if states>state_limit:raise LimitReached
    def edges(ident):
        nonlocal reads
        if ident not in adjacency:
            remaining=edge_limit-reads
            rows=list(query.filter(Q(from_person_id=ident)|Q(to_person_id=ident)).order_by("pk")[:remaining+1])
            if len(rows)>remaining:raise LimitReached
            reads+=len(rows);adjacency[ident]=rows
        return adjacency[ident]
    def matches_sex(target,required):
        if not required:return True
        if target not in descriptors:descriptors[target]=current_descriptor(member,target)
        return descriptors[target]==required
    def parent_match(edge,step):
        if edge.kind!="parentage":return False
        basis=edge.basis if member.is_steward else edge.visible_basis
        role=edge.parent_role if member.is_steward else edge.visible_role
        return ("all" in bases or basis in bases) and (not step.get("role") or role==step["role"])
    def tests_for(step,parents=(),witness_steps=()):
        conditions=[]
        if step.get("role"):conditions.append(dict(ROLES)[step["role"]])
        if step.get("sex"):conditions.append(dict(SEX)[step["sex"]])
        if step.get("recognition"):conditions.append(recognition_names.get(step["recognition"],"Reviewed category"))
        if step["go"] in ("parent","child","sibling") and "all" not in bases:
            conditions.append("Eligible bases: "+", ".join(dict(BASES)[b] for b in bases))
        return {"label":dict(STEPS)[step["go"]],"conditions":conditions,"shared_parents":tuple(parents),
                "required_parents":step["shared_parents"] if step["go"]=="sibling" else 0,"witness_steps":list(witness_steps)}
    def options(path,step):
        start=path[-1];go=step["go"]
        if go=="sibling":
            possible=defaultdict(list)
            for parent_edge in edges(start):
                consume()
                if parent_edge.to_person_id!=start or not parent_match(parent_edge,step):continue
                parent=parent_edge.from_person_id
                if parent in path:continue
                for child_edge in edges(parent):
                    consume()
                    if child_edge.from_person_id!=parent or not parent_match(child_edge,step):continue
                    target=child_edge.to_person_id
                    if target in path or target==parent or not matches_sex(target,step["sex"]):continue
                    possible[target].append((parent,parent_edge,child_edge))
            for target in sorted(possible):
                candidates=possible[target]
                parents=sorted({p for p,_,_ in candidates})
                if len(parents)<step["shared_parents"]:continue
                witnesses={}
                for parent,first,second in candidates:
                    if parent not in witnesses:witnesses[parent]=(first,second)
                for parent,first,second in candidates:
                    proof_steps=(step_for(member,first,start,parent),step_for(member,second,parent,target))
                    supporting=[]
                    # One exact witness pair per required distinct parent; the
                    # traversed pair is always included. Additional valid parents
                    # remain named in the test but need not be highlighted.
                    supporting.extend(proof_steps)
                    for p in [p for p in parents if p!=parent][:step["shared_parents"]-1]:
                        a,b=witnesses[p]
                        supporting.extend((step_for(member,a,start,p),step_for(member,b,p,target)))
                    yield (parent,target),proof_steps,tests_for(step,parents,supporting)
            return
        for edge in edges(start):
            consume()
            other=edge.to_person_id if edge.from_person_id==start else edge.from_person_id
            if other in path:continue
            if go=="parent":eligible=edge.to_person_id==start and parent_match(edge,step)
            elif go=="child":eligible=edge.from_person_id==start and parent_match(edge,step)
            elif go=="partner":eligible=edge.kind=="partnership"
            elif go=="carer":eligible=edge.kind=="care" and edge.to_person_id==start
            elif go=="cared_for":eligible=edge.kind=="care" and edge.from_person_id==start
            else:
                eligible=edge.kind=="recognized"
                typ=step.get("recognition")
                if eligible and typ:
                    key=(edge.pk,typ)
                    if key not in recognition_cache:
                        recognition_cache[key]=current_rows(member).filter(relationship_id=edge.pk,recognition_type__logical_id=typ).values_list("recognition_type__name",flat=True).first()
                    eligible=bool(recognition_cache[key])
                    if eligible:recognition_names[typ]=recognition_cache[key]
            if eligible and matches_sex(other,step["sex"]):
                yield (other,),(step_for(member,edge,start,other),),tests_for(step)
    found=defaultdict(list);limited=False;seen_by_branch=defaultdict(set)
    try:
        for number,branch in expanded:
            active=[((focus,),(),())]
            for step in branch:
                following=[]
                for path,evidence,tests in active:
                    for people,links,test in options(path,step):
                        consume();following.append((path+people,evidence+links,tests+(test,)))
                active=following
                if not active:break
            seen=seen_by_branch[number]
            for path,evidence,tests in active:
                if len(path)<2:continue
                signature=tuple(e["id"] for e in evidence)
                if signature in seen:continue
                seen.add(signature)
                if proofs>=proof_limit:raise LimitReached
                proofs+=1;found[path[-1]].append({"branch":number,"people":path,"steps":list(evidence),"tests":list(tests)})
    except LimitReached:limited=True
    ids={p for group in found.values() for proof in group for p in proof["people"]}
    ids.update(p for group in found.values() for proof in group for test in proof["tests"] for p in test["shared_parents"])
    names={p["id"]:p for p in map(public_person,safe_profiles(member).filter(person_id__in=ids))}
    matches=[]
    for target,group in found.items():
        if target not in names:limited=True;continue
        paths=[]
        for proof in group:
            if not all(p in names for p in proof["people"]):limited=True;continue
            if not all(p in names for test in proof["tests"] for p in test["shared_parents"]):limited=True;continue
            people=[names[p] for p in proof["people"]]
            tests=[{**test,"shared_parents":[names[p] for p in test["shared_parents"]]} for test in proof["tests"]]
            proof={**proof,"tests":tests,"via":" → ".join(p["name"] for p in people[1:-1])}
            proof={**proof,"people":people,"hops":[{"person":p,"step":proof["steps"][i] if i<len(proof["steps"]) else None} for i,p in enumerate(people)]}
            if any("uncertain" in step for step in proof["steps"]):
                proof["uncertain"]=any(step.get("uncertain") for step in proof["steps"]) or any(
                    step.get("uncertain") for test in tests for step in test.get("witness_steps",[]))
            paths.append(proof)
        if paths:matches.append({"person":names[target],"proofs":paths})
    matches.sort(key=lambda m:(m["person"]["name"].casefold(),str(m["person"]["id"])))
    return {"matches":matches,"limited":limited,"unavailable":False}
