"""Synthetic scoped history and pinned term; inherits disposable DB guard."""
import runpy,uuid,json
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name("seed-history-fixture.py")))
from django.db import transaction
from django.utils import timezone
from families.models import FamilySelection,FamilySelectionRevision,FamilyGroup,FamilyGroupRevision,TermVocabulary,TermCategory,TermDraft,TermPublication,VocabularyEdition
from families.term_rules import normalize_rules
from families.term_exceptions import snapshot,digest
w,owner,people,adoption=f["w"],f["owner"],f["people"],f["adoption"]
with transaction.atomic():
    timing=adoption.timing_revisions.get()
    timing.start={"precision":"range","low":1989,"high":1991,"day":None,"wording":"Fictional uncertain date"}
    timing.save(update_fields=["start"])
    def family(name,recipe):
        obj=FamilySelection.objects.create(workspace=w)
        FamilySelectionRevision.objects.create(selection=obj,version=1,name=name,recipe=recipe,shared=True,source="Fictional review",actor=owner,operation=uuid.uuid4())
        return obj
    common={"depth":1,"bases":["adoptive"],"role":"","origins":["all"],"care":False,"partners":False,"includes":[],"excludes":[]}
    a=family("Adoptive branch",{**common,"root":str(people["child"].pk),"direction":"ancestors"})
    b=family("Explicit branch",{**common,"root":None,"direction":"manual","includes":[str(people["parent"].pk)]})
    vocab=TermVocabulary.objects.create(workspace=w,name="Fictional vocabulary",normalized_name="fictional vocabulary",language="Fictional",normalized_language="fictional")
    category=TermCategory.objects.create(vocabulary=vocab)
    branches,bases,definitions,disabled,_=normalize_rules([[{"go":"parent"}]],["adoptive"])
    draft=TermDraft.objects.create(workspace=w,author=owner,operation=uuid.uuid4(),vocabulary=vocab.name,language=vocab.language,label="Reviewed parent",meaning="Recorded adoptive parent",bases=bases,branches=branches,definitions=definitions,disabled_branches=disabled,focus=people["child"],category=category)
    rule=snapshot(draft)
    pub=TermPublication.objects.create(workspace=w,category=category,draft=draft,draft_ref=draft.pk,draft_version=draft.version,rule_snapshot=rule,rule_digest=digest(rule),focus=people["child"],change_note="Fictional reviewed definition",author=owner,reviewer=owner,status="approved",number=1,reviewed_at=timezone.now())
    edition=VocabularyEdition.objects.create(vocabulary=vocab,number=1,changed_version=pub);edition.versions.add(pub)
    g=FamilyGroup.objects.create(workspace=w);ids=sorted([str(a.pk),str(b.pk)])
    recipe={"families":ids,"joins":[{"a":ids[0],"b":ids[1],"kind":"person","evidence":str(people["parent"].pk)}],"family_versions":{i:1 for i in ids},"editions":{str(a.pk):str(edition.pk)}}
    FamilyGroupRevision.objects.create(group=g,version=1,name="Fictional combined history",recipe=recipe,shared=True,source="Fictional exact join",actor=owner,operation=uuid.uuid4())
print(json.dumps({"email":f["email"],"workspace":w.get_absolute_url(),"focus":str(people["child"].pk),"target":str(people["parent"].pk),"group":str(g.pk),"selection":str(a.pk),"edition":str(edition.pk),"pub":str(pub.pk)}))
