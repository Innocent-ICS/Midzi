"""Exact synthetic R6 0021 → R7 0022: all existing rows, login and portable recovery."""
import os,sys,tempfile,uuid,secrets,sqlite3,subprocess,json
from pathlib import Path

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent;sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r7-upgrade-") as tmp:
        db=Path(tmp)/"fictional.sqlite3";backup=Path(tmp)/"before-r7.sqlite3"
        os.environ.update(MIDZI_ENV="local",MIDZI_DB=str(db),DJANGO_SETTINGS_MODULE="midzi.settings")
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth.hashers import make_password
        from django.test import Client
        from django.test.utils import setup_test_environment
        from django.core.files.uploadedfile import SimpleUploadedFile
        ex=MigrationExecutor(connection)
        prior=[("families","0021_familygrouprevision_archived"),("auth","0012_alter_user_first_name_max_length"),("sessions","0001_initial")]
        ex.migrate(prior);old=ex.loader.project_state(prior).apps
        model=lambda name:old.get_model("families",name)
        password=secrets.token_urlsafe(24)
        account=old.get_model("auth","User").objects.create(username="upgrade-r7@example.test",password=make_password(password))
        w=model("Workspace").objects.create(name="Fictional R6 family")
        model("Membership").objects.create(workspace=w,account_id=account.pk,role="steward")
        p=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        q=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        for person,name in ((p,"Fictional Tariro"),(q,"Fictional Rudo")):
            model("ProfileRevision").objects.create(person=person,author_id=account.pk,number=1,name=name,private_note="Fictional prior note",status="deceased",birth_year=1940,death_year=2000)
        link=model("Relationship").objects.create(workspace=w,from_person=q,to_person=p,kind="parentage",basis="adoptive",
            source="Fictional prior relationship",shared=True,extended=True,basis_shared=True,recorded_by_id=account.pk,operation=uuid.uuid4())
        f=model("FamilySelection").objects.create(workspace=w)
        recipe={"root":None,"direction":"manual","depth":2,"bases":["all"],"role":"","origins":["all"],"care":False,"partners":False,"includes":sorted([str(p.pk),str(q.pk)]),"excludes":[]}
        model("FamilySelectionRevision").objects.create(selection=f,version=1,name="Fictional family",recipe=recipe,shared=True,
            source="Fictional review",actor_id=account.pk,operation=uuid.uuid4())
        connection.close()
        with sqlite3.connect(db) as src,sqlite3.connect(backup) as dst:
            assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok";src.backup(dst)
            assert dst.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        ex=MigrationExecutor(connection);ex.migrate([("families","0022_relationship_timing_revision")])
        connection.close()
        # Verify every pre-existing table. Only the migration ledger gains a row.
        # The SQL statements below only operate on the synthetic DB.
        with sqlite3.connect(db) as after:
            after.execute("ATTACH DATABASE ? AS before",(str(backup),))
            tables=[x[0] for x in after.execute("SELECT name FROM before.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for name in tables:
                ident='"'+name.replace('"','""')+'"'
                assert after.execute(f"SELECT count(*) FROM (SELECT * FROM before.{ident} EXCEPT SELECT * FROM main.{ident})").fetchone()[0]==0,name
                if name!="django_migrations":
                    assert after.execute(f"SELECT count(*) FROM (SELECT * FROM main.{ident} EXCEPT SELECT * FROM before.{ident})").fetchone()[0]==0,name
                    assert after.execute(f"SELECT count(*) FROM main.{ident}").fetchone()==after.execute(f"SELECT count(*) FROM before.{ident}").fetchone(),name
            assert after.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        # Exercise the R7 data contract after migrating any later additive development schema.
        ex=MigrationExecutor(connection);ex.migrate(ex.loader.graph.leaf_nodes())
        setup_test_environment()
        client=Client(HTTP_HOST="localhost");assert client.login(username=account.username,password=password)
        base=f"/w/{w.pk}/"
        original=client.post(base+"backup/",{"action":"download"})
        assert original.status_code==200 and original.json()["version"]==5,(original.status_code,original.context.get("error") if original.context else "")
        preview=client.post(base+f"relationships/{link.pk}/timing/",{"start_precision":"year","start_low":1970,"start_wording":"1970","source":"Fictional reviewed evidence","shared":"on"})
        assert preview.status_code==302
        assert client.post(preview.url,{"action":"confirm"}).status_code==302
        from families.models import RelationshipTimingRevision,Workspace
        from families.history_comparison import compare
        from families.models import Membership
        timing=RelationshipTimingRevision.objects.get(relationship_id=link.pk)
        assert timing.start["low"]==1970
        member=Membership.objects.get(workspace_id=w.pk,account_id=account.pk)
        assert any(r["id"]==link.pk for r in compare(member,1969,1970)["definite"])
        after=client.post(base+"backup/",{"action":"download"})
        assert after.status_code==200 and after.json()["version"]==6
        for k in original.json()["payload"]:
            if k!="exported_at":assert original.json()["payload"][k]==after.json()["payload"][k],k
        restored=client.post("/restore/",{"operation":uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",after.content,content_type="application/json")})
        assert restored.status_code==302
        copy=client.post(restored.url+"backup/",{"action":"download"})
        assert copy.status_code==200 and copy.json()["payload"]["r6"]==after.json()["payload"]["r6"]
        assert copy.json()["payload"]["r5"]==after.json()["payload"]["r5"]
        assert Workspace.objects.count()==2
        connection.close()
        subprocess.run([sys.executable,str(root/"manage.py"),"migrate","--check"],cwd=root,check=True,env=os.environ)
        code="""import django,os;django.setup()
from django.test import Client
from families.models import RelationshipTimingRevision
c=Client(HTTP_HOST='localhost')
assert c.login(username='upgrade-r7@example.test',password=os.environ['MIDZI_SYNTHETIC_PASSWORD'])
assert RelationshipTimingRevision.objects.count()==2
assert c.post(os.environ['MIDZI_SYNTHETIC_BACKUP'],{'action':'download'}).json()['version']==6
"""
        subprocess.run([sys.executable,"-c",code],cwd=root,check=True,env={**os.environ,"MIDZI_SYNTHETIC_PASSWORD":password,"MIDZI_SYNTHETIC_BACKUP":base+"backup/"})
        with sqlite3.connect(backup) as src:
            assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert src.execute("SELECT count(*) FROM families_familyselectionrevision").fetchone()[0]==1
            assert not src.execute("SELECT name FROM sqlite_master WHERE name='families_relationshiptimingrevision'").fetchone()
        print("Exact R6 0021 → R7 0022: all earlier table rows preserved, verified pre-upgrade backup, existing login, dated comparison, v5/v6 recovery and fresh-process reopening.")
