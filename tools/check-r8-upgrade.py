"""Exact synthetic R7 0022 → R8 0023: preserved rows, credentials and private v7 recovery."""
import os,sys,tempfile,uuid,secrets,sqlite3,subprocess
from pathlib import Path

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent;sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r8-upgrade-") as tmp:
        db=Path(tmp)/"fictional.sqlite3";backup=Path(tmp)/"before-r8.sqlite3"
        os.environ.update(MIDZI_ENV="local",MIDZI_DB=str(db),DJANGO_SETTINGS_MODULE="midzi.settings")
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth.hashers import make_password
        from django.test import Client
        from django.test.utils import setup_test_environment
        from django.core.files.uploadedfile import SimpleUploadedFile
        from families.relationship_timing import empty_date
        ex=MigrationExecutor(connection)
        from_r6="--from-r6" in sys.argv
        prior=[("families","0021_familygrouprevision_archived" if from_r6 else "0022_relationship_timing_revision"),("auth","0012_alter_user_first_name_max_length"),("sessions","0001_initial")]
        ex.migrate(prior);old=ex.loader.project_state(prior).apps
        model=lambda name:old.get_model("families",name)
        password=secrets.token_urlsafe(24)
        account=old.get_model("auth","User").objects.create(username="upgrade-r8@example.test",password=make_password(password))
        w=model("Workspace").objects.create(name="Fictional R7 family")
        model("Membership").objects.create(workspace=w,account_id=account.pk,role="steward")
        p=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        q=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        for person,name in ((p,"Fictional Tariro"),(q,"Fictional Rudo")):
            model("ProfileRevision").objects.create(person=person,author_id=account.pk,number=1,name=name,private_note="Fictional prior note",status="deceased",birth_year=1940,death_year=2000)
        link=model("Relationship").objects.create(workspace=w,from_person=q,to_person=p,kind="parentage",basis="adoptive",
            source="Fictional prior relationship",shared=True,extended=True,basis_shared=True,recorded_by_id=account.pk,operation=uuid.uuid4())
        if not from_r6:model("RelationshipTimingRevision").objects.create(relationship=link,version=1,operation=uuid.uuid4(),actor_id=account.pk,
            start={**empty_date(),"precision":"year","low":1970,"wording":"1970"},end=empty_date(),end_state="unknown",shared=True,source="Fictional prior date")
        f=model("FamilySelection").objects.create(workspace=w)
        recipe={"root":None,"direction":"manual","depth":2,"bases":["all"],"role":"","origins":["all"],"care":False,"partners":False,"includes":sorted([str(p.pk),str(q.pk)]),"excludes":[]}
        model("FamilySelectionRevision").objects.create(selection=f,version=1,name="Fictional family",recipe=recipe,shared=True,
            source="Fictional review",actor_id=account.pk,operation=uuid.uuid4())
        connection.close()
        with sqlite3.connect(db) as src,sqlite3.connect(backup) as dst:
            assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok";src.backup(dst)
            assert dst.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        ex=MigrationExecutor(connection);ex.migrate([("families","0023_reviewed_place_records")])
        connection.close()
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
        ex=MigrationExecutor(connection);ex.migrate(ex.loader.graph.leaf_nodes())
        setup_test_environment()
        client=Client(HTTP_HOST="localhost");assert client.login(username=account.username,password=password)
        base=f"/w/{w.pk}/"
        original=client.post(base+"backup/",{"action":"download"})
        assert original.status_code==200 and original.json()["version"]==(5 if from_r6 else 6)
        preview=client.post(base+f"people/{p.pk}/places/new/",{"kind":"burial","original":"Fictional private grave","private_lat":"-18.975123","private_lon":"32.666321",
            "start_precision":"year","start_low":2000,"end_precision":"unknown","end_state":"unknown","source":"Fictional witness","precision":"area",
            "country":"Zimbabwe","area":"Mutare","public_lat":"-19.0","public_lon":"32.7","confirmed_area":"on"})
        assert preview.status_code==302,preview.content[:300]
        assert client.post(preview.url,{"action":"confirm"}).status_code==302
        from families.models import PlaceRevision,Workspace,RelationshipTimingRevision
        r=client.get(base+"map/")
        assert r.status_code==200 and r.context["map_result"]["total"]==1
        assert b"-18.975123" not in r.content and b"Fictional private grave" not in r.content
        after=client.post(base+"backup/",{"action":"download"})
        assert after.status_code==200 and after.json()["version"]==7
        for key in original.json()["payload"]:
            if key!="exported_at":assert original.json()["payload"][key]==after.json()["payload"][key],key
        restored=client.post("/restore/",{"operation":uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",after.content,content_type="application/json")})
        assert restored.status_code==302
        copy=client.post(restored.url+"backup/",{"action":"download"})
        assert copy.status_code==200 and copy.json()["payload"]["r7"]==after.json()["payload"]["r7"]
        prior_extension="r5" if from_r6 else "r6"
        assert copy.json()["payload"][prior_extension]==after.json()["payload"][prior_extension]
        assert Workspace.objects.count()==2 and RelationshipTimingRevision.objects.count()==(0 if from_r6 else 2)
        assert PlaceRevision.objects.count()==2
        connection.close()
        subprocess.run([sys.executable,str(root/"manage.py"),"migrate","--check"],cwd=root,check=True,env=os.environ)
        code="""import django,os;django.setup()
from django.test import Client
from families.models import PlaceRevision
c=Client(HTTP_HOST='localhost')
assert c.login(username='upgrade-r8@example.test',password=os.environ['MIDZI_SYNTHETIC_PASSWORD'])
assert PlaceRevision.objects.count()==2
assert c.post(os.environ['MIDZI_SYNTHETIC_BACKUP'],{'action':'download'}).json()['version']==7
"""
        subprocess.run([sys.executable,"-c",code],cwd=root,check=True,env={**os.environ,"MIDZI_SYNTHETIC_PASSWORD":password,"MIDZI_SYNTHETIC_BACKUP":base+"backup/"})
        with sqlite3.connect(backup) as src:
            assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            if not from_r6:assert src.execute("SELECT count(*) FROM families_relationshiptimingrevision").fetchone()[0]==1
            else:assert not src.execute("SELECT name FROM sqlite_master WHERE name='families_relationshiptimingrevision'").fetchone()
            assert not src.execute("SELECT name FROM sqlite_master WHERE name='families_placerecord'").fetchone()
        print("Exact "+("R6 0021" if from_r6 else "R7 0022")+" → R8 0023: prior rows preserved, verified backup, existing login, shared-place precision, portable recovery and fresh-process reopening.")
