"""AC-108/109: simultaneous local review conflicts in a disposable SQLite file."""
import os
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
    with tempfile.TemporaryDirectory(prefix="midzi-r1-concurrent-") as tmp:
        os.environ.update(MIDZI_DB=str(Path(tmp)/"test.sqlite3"),MIDZI_ENV="local",DJANGO_SETTINGS_MODULE="midzi.settings")
        import django
        django.setup()
        from django.core.management import call_command
        from django.contrib.auth import get_user_model
        from django.db import connections
        from django.test import Client
        from families.models import Membership, Person, ProfileRevision, Proposal, ProposalDecision, Relationship, Workspace

        call_command("migrate",verbosity=0,interactive=False)
        User = get_user_model()
        owner = User.objects.create_user(username="owner@example.test")
        second = User.objects.create_user(username="second@example.test")
        workspace = Workspace.objects.create(name="Fictional concurrency")
        for account in [owner,second]:
            Membership.objects.create(workspace=workspace,account=account,role="steward")
        clients = [Client(HTTP_HOST="localhost"),Client(HTTP_HOST="localhost")]
        for client,account in zip(clients,[owner,second]):
            client.force_login(account)
        base = workspace.get_absolute_url()
        def person(name):
            p = Person.objects.create(workspace=workspace,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=p,author=owner,number=1,name=name)
            return p
        a,b,c = [person(n) for n in ("A", "B", "C")]
        def proposal(**fields):
            p = uuid.uuid4()
            response = clients[0].post(base+"proposals/new/",{"operation":str(p),**fields})
            assert response.status_code == 302, response.status_code
            return Proposal.objects.get(pk=p)
        def link(start,end):
            return proposal(kind="linked_existing",anchor=str(start.pk),existing=str(end.pk),
                            direction="child",parent_role="unspecified",basis="birth",source="Synthetic")
        def review(client,p,action):
            return client.post(base+f"proposals/{p.pk}/review/",
                {"version":p.version,"action":action,"reason":"Synthetic review","share_link":"on"}).status_code
        # Competing terminal decisions against the same reviewed version.
        one = proposal(kind="new",name="Pending person",source="Synthetic")
        def concurrently(tasks):
            barrier = Barrier(len(tasks))
            def work(t):
                try:
                    barrier.wait(timeout=10)
                    return review(*t)
                finally:
                    connections.close_all()
            with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
                return list(pool.map(work,tasks))
        assert sorted(concurrently([(clients[0],one,"approve"),(clients[1],one,"decline")])) == [302,409]
        assert ProposalDecision.objects.filter(proposal=one).count() == 1
        one.refresh_from_db()
        assert Person.objects.filter(workspace=workspace).count() == (4 if one.status=="approved" else 3)
        # Individually valid edges are jointly cyclic and only one can be published.
        assert review(clients[0],link(a,b),"approve") == 302
        first,second_edge = link(b,c),link(c,a)
        assert sorted(concurrently([(clients[0],first,"approve"),(clients[1],second_edge,"approve")])) == [302,409]
        assert Relationship.objects.count() == 2
        print("AC-108/109 passed. Simultaneous terminal decisions and competing graph edges serialized.")
        connections.close_all()
