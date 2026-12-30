"""Bounded structural expansion of authored reusable route definitions."""
import uuid
MAX_DEFINITIONS=8
MAX_EXPANDED_ROUTES=32

def normalize_rules(branches,bases,definitions=None,disabled=None,*,strict=True):
    from .term_engine import RuleError,STEPS,ROLES,SEX,BASES,MAX_BRANCHES,MAX_HOPS
    definitions=[] if definitions is None else definitions
    disabled=[] if disabled is None else disabled
    if type(bases) is not list or not bases or any(type(b) is not str or b not in dict(BASES) for b in bases):raise RuleError("Select eligible parentage bases.")
    if "all" in bases and len(set(bases))>1:raise RuleError("Choose all bases or a specific subset, not both.")
    bases=[key for key,_ in BASES if key in bases]
    def ident(value,location):
        try:
            if type(value) is str and str(uuid.UUID(value))==value:return value
        except (ValueError,TypeError):pass
        raise RuleError(location+": choose a valid recorded identifier.")
    def routes(raw,loc):
        if type(raw) is not list or not 1<=len(raw)<=MAX_BRANCHES:raise RuleError(f"{loc}: add one to eight alternative routes.")
        output=[]
        for i,branch in enumerate(raw,1):
            if type(branch) is not list or not 1<=len(branch)<=MAX_HOPS:raise RuleError(f"{loc}, route {i}: one to eight steps required.")
            result=[]
            for j,step in enumerate(branch,1):
                at=f"{loc}, route {i}, step {j}"
                if type(step) is not dict or not set(step)<={"go","role","sex","shared_parents","ref","recognition"} or type(step.get("go")) is not str or step["go"] not in dict(STEPS):raise RuleError(f"{at}: choose a supported relationship step.")
                go=step["go"];role=step.get("role","");sex=step.get("sex","");count=step.get("shared_parents",1);ref=step.get("ref","");rec=step.get("recognition","")
                if type(role) is not str or type(sex) is not str or role not in dict(ROLES) or sex not in dict(SEX):raise RuleError(f"{at}: choose a valid recorded filter.")
                if role and go not in ("parent","child"):raise RuleError(f"{at}: parent role applies only to parentage.")
                if type(count) is not int or count not in (1,2) or (go!="sibling" and count!=1):raise RuleError(f"{at}: shared-parent count applies only to siblings.")
                if go=="use":
                    ref=ident(ref,at)
                    if sex or rec:raise RuleError(f"{at}: set filters inside the reusable route.")
                elif ref:raise RuleError(f"{at}: reference applies only to a reusable route.")
                if rec:
                    if go!="recognized":raise RuleError(f"{at}: recognition category applies only to recognized relationships.")
                    rec=ident(rec,at)
                result.append({"go":go,"role":role,"sex":sex,"shared_parents":count,"ref":ref,"recognition":rec})
            output.append(result)
        return output
    if type(definitions) is not list or len(definitions)>MAX_DEFINITIONS:raise RuleError("Up to eight named reusable paths are supported.")
    named={};normalized=[];names=set()
    for d in definitions:
        if type(d) is not dict or set(d)!={"id","name","branches"}:raise RuleError("A reusable path requires a name and routes.")
        i=ident(d["id"],"Reusable path")
        if type(d["name"]) is not str or not 1<=len(d["name"].strip())<=80 or "\x00" in d["name"]:raise RuleError("Enter a reusable path name.")
        name=d["name"].strip()
        if i in named or name.casefold() in names:raise RuleError("Reusable path names must be distinct.")
        b=routes(d["branches"],name);named[i]={"id":i,"name":name,"branches":b};normalized.append(named[i]);names.add(name.casefold())
    root=routes(branches,"Category")
    if type(disabled) is not list or any(type(i) is not int or not 1<=i<=len(root) for i in disabled):raise RuleError("Invalid disabled route.")
    disabled=sorted(set(disabled))
    if not strict:return root,bases,normalized,disabled,[]
    memo={}
    def expand(sequence,stack,where):
        results=[[]]
        for j,step in enumerate(sequence,1):
            if step["go"]=="use":
                key=step["ref"]
                if key not in named:raise RuleError(f"{where}, step {j}: unknown reusable path.")
                if key in stack:raise RuleError(f"{where}, step {j}: Recursive reusable path {named[key]['name']}.")
                if key not in memo:
                    alternatives=[]
                    for k,b in enumerate(named[key]["branches"],1):
                        alternatives.extend(expand(b,stack+[key],named[key]["name"]+f", route {k}"))
                        if len(alternatives)>MAX_EXPANDED_ROUTES:raise RuleError("Expanded alternatives exceed the allowed limit.")
                    memo[key]=alternatives
                alternatives=memo[key]
            else:alternatives=[[step]]
            following=[]
            for prior in results:
                for next_route in alternatives:
                    steps=prior+next_route
                    if sum(2 if s["go"]=="sibling" else 1 for s in steps)>MAX_HOPS:raise RuleError(f"{where}, step {j}: expanded route exceeds eight recorded links.")
                    following.append(steps)
                    if len(following)>MAX_EXPANDED_ROUTES:raise RuleError("Expanded alternatives exceed the allowed limit.")
            results=following
        return results
    # Validate unused definitions too; never store a recursive or unbounded recipe.
    for key,d in named.items():
        for i,b in enumerate(d["branches"],1):expand(b,[key],d["name"]+f", route {i}")
    expanded=[]
    for i,b in enumerate(root,1):
        alternatives=expand(b,[],f"Category route {i}")
        if i not in disabled:
            expanded.extend((i,steps) for steps in alternatives)
            if len(expanded)>MAX_EXPANDED_ROUTES:raise RuleError("Expanded alternatives exceed the allowed limit.")
    return root,bases,normalized,disabled,expanded
