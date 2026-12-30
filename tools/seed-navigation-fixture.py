"""Only runs against Playwright's disposable browser database; never a user database."""
import json
import os
import sys
import uuid
from pathlib import Path

root=Path(__file__).resolve().parent.parent
test_id=str(uuid.UUID(os.environ["MIDZI_TEST_ID"]))
db=(root/".uv-cache"/("browser-"+test_id+".sqlite3")).resolve()
if not db.is_file() or db.parent != (root/".uv-cache").resolve():
    raise RuntimeError("Playwright disposable database missing")
os.environ.update(MIDZI_DB=str(db),MIDZI_ENV="local",DJANGO_SETTINGS_MODULE="midzi.settings")
sys.path.insert(0,str(root))
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from families.models import Membership,Person,ProfileRevision,Proposal,ProposalRevision,ProposalDecision,Relationship,Workspace

mode=os.environ.get("MIDZI_FIXTURE_MODE","small")
if mode not in ("small","scale"):raise RuntimeError("Unknown fixture")
suffix=str(uuid.uuid4())[:10]
email=f"tree-{mode}-{suffix}@example.test"
password=os.environ["MIDZI_FIXTURE_PASSWORD"]

with transaction.atomic():
    User=get_user_model()
    owner=User.objects.create_user(username=f"owner-{suffix}@example.test",email=f"owner-{suffix}@example.test")
    member=User.objects.create_user(username=email,email=email,password=password)
    ws=Workspace.objects.create(name=f"Fictional {'reference tree' if mode=='scale' else 'family tree'}")
    Membership.objects.bulk_create([Membership(workspace=ws,account=owner,role="steward"),Membership(workspace=ws,account=member,role="relative")])
    other=Workspace.objects.create(name="Unrelated fictional workspace")
    foreign=Person.objects.create(workspace=other,operation=uuid.uuid4())
    ProfileRevision.objects.create(person=foreign,number=1,author=owner,name="Excluded Rudo")
    if mode=="small":
        names=["Tariro","Rudo","Simba","Nhamo","Chipo","Tinashe","Farai",
               "An exceptionally long fictional grandparent name for the family view","Rudo","Private branch person","Great Grandparent"]
        aliases={1:"Mai Tariro",8:"Rudo Example"}
        pairs=[(1,0,"parentage"),(2,0,"parentage"),(1,3,"parentage"),(0,4,"parentage"),
               (0,5,"parentage"),(0,6,"partnership"),(7,1,"parentage"),(7,2,"parentage"),(10,7,"parentage"),(1,9,"parentage")]
        focus_index=0; dense_index=0; namesake=8
    else:
        names=[f"Fictional Person G{g} {i:03d}" for g in range(10) for i in range(100)]
        aliases={}
        pairs=[]
        for g in range(1,10):
            for i in range(100):
                pairs.append(((g-1)*100+i,g*100+i,"parentage"))
                if g<=5:
                    other_index=(0 if i else 1) if g==5 else (i+1)%100
                    pairs.append(((g-1)*100+other_index,g*100+i,"parentage"))
        for g in range(10):
            for i in range(0,20,2):pairs.append((g*100+i,g*100+i+1,"partnership"))
        assert len(names)==1000 and len(pairs)==1500
        focus_index=450;dense_index=400;namesake=451
    people=[Person(workspace=ws,operation=uuid.uuid4()) for _ in names]
    Person.objects.bulk_create(people)
    ProfileRevision.objects.bulk_create([ProfileRevision(person=p,number=1,author=owner,name=n,
        aliases=aliases.get(i,""),status="unknown",birth_year=1983,source="Synthetic private evidence",private_note="Synthetic private detail")
        for i,(p,n) in enumerate(zip(people,names))])
    proposals=[Proposal(workspace=ws,author=owner,status="approved",version=2) for _ in pairs]
    Proposal.objects.bulk_create(proposals)
    links=[];revisions=[];decisions=[]
    for i,((a,b,kind),proposal) in enumerate(zip(pairs,proposals)):
        left,right=people[a],people[b]
        share=not(mode=="small" and i==len(pairs)-1)
        links.append(Relationship(workspace=ws,from_person=left,to_person=right,kind=kind,shared=share,
            union_kind="marriage" if kind=="partnership" else "",parent_role="unspecified" if kind=="parentage" else "",
            basis="birth" if kind=="parentage" else "",source="Synthetic restricted provenance",proposal=proposal))
        revisions.append(ProposalRevision(proposal=proposal,number=1,author=owner,payload={
            "kind":"linked_existing","anchor":str(left.pk),"existing":str(right.pk),
            "direction":"partner" if kind=="partnership" else "child","union_kind":"marriage" if kind=="partnership" else "",
            "parent_role":"unspecified" if kind=="parentage" else "","basis":"birth" if kind=="parentage" else "",
            "source":"Synthetic restricted provenance"},base_revisions={str(left.pk):1,str(right.pk):1}))
        decisions.append(ProposalDecision(proposal=proposal,actor=owner,action="approve",version=2))
    ProposalRevision.objects.bulk_create(revisions)
    ProposalDecision.objects.bulk_create(decisions)
    Relationship.objects.bulk_create(links)
print(json.dumps({"email":email,"workspace":ws.get_absolute_url(),"focus":str(people[focus_index].pk),
                  "dense":str(people[dense_index].pk),"namesake":str(people[namesake].pk),
                  "name":names[focus_index],"search":names[namesake],"count":len(people),"links":len(links)}))
