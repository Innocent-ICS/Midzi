"""Rehearse 0002 → 0003 using only a freshly created disposable SQLite database."""
import os
import sys
import tempfile
import uuid
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r1-upgrade-") as tmp:
        os.environ["MIDZI_DB"] = str(Path(tmp) / "test.sqlite3")
        os.environ["MIDZI_ENV"] = "local"
        os.environ["DJANGO_SETTINGS_MODULE"] = "midzi.settings"
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        previous = [("families", "0002_workspace_invitations")]
        executor = MigrationExecutor(connection)
        executor.migrate(previous)
        version = executor.loader.project_state(previous).apps
        owner = version.get_model("auth","User").objects.create(username="upgrade@example.test")
        workspace = version.get_model("families","Workspace").objects.create(name="Fictional migration")
        version.get_model("families","Membership").objects.create(workspace_id=workspace.pk,account_id=owner.pk,role="steward")
        person = version.get_model("families","Person").objects.create(workspace_id=workspace.pk,operation=uuid.uuid4())
        version.get_model("families","ProfileRevision").objects.create(person_id=person.pk,author_id=owner.pk,number=1,name="Tariro",private_note="Synthetic private note")
        executor = MigrationExecutor(connection)
        prior_links=[("families","0003_proposals_and_relationships")]
        executor.migrate(prior_links)
        linked_version=executor.loader.project_state(prior_links).apps
        second=linked_version.get_model("families","Person").objects.create(workspace_id=workspace.pk,operation=uuid.uuid4())
        linked_version.get_model("families","ProfileRevision").objects.create(person_id=second.pk,author_id=owner.pk,number=1,name="Farai")
        proposal=linked_version.get_model("families","Proposal").objects.create(workspace_id=workspace.pk,author_id=owner.pk,status="approved")
        link=linked_version.get_model("families","Relationship").objects.create(workspace_id=workspace.pk,
            from_person_id=person.pk,to_person_id=second.pk,kind="partnership",shared=True,source="Synthetic private source",proposal_id=proposal.pk)
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        from families.models import Person, ProfileRevision, Proposal, Relationship, Membership
        from families.access import profiles_for
        assert Person.objects.count() == 2
        row = profiles_for(Membership.objects.get()).get(person_id=person.pk)
        assert isinstance(row,ProfileRevision)
        assert row.name == "Tariro" and row.private_note == "Synthetic private note"
        assert row.number == 1 and row.approved_by_id is None and row.proposal_id is None
        assert Person.objects.get(pk=person.pk).logical_id==person.pk
        assert Proposal.objects.count()==1 and Relationship.objects.count()==1
        current=Relationship.objects.get(pk=link.pk)
        assert current.logical_id==link.pk
        assert current.union_kind=="" and current.source=="Synthetic private source" and current.shared
        assert current.from_person_id==person.pk and current.to_person_id==second.pk
        print("R1 upgrade passed. Existing people, identity, private revision, membership and unspecified partnership preserved.")
        connection.close()
