"""Exact synthetic R3 0015 → R4 migration, verified copy, login and portable recovery."""
import os,sys,tempfile,uuid,secrets,sqlite3,subprocess,json
from pathlib import Path

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent
    sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r4-upgrade-") as tmp:
        db=Path(tmp)/"fictional.sqlite3";backup=Path(tmp)/"before-r4.sqlite3"
        os.environ.update(MIDZI_ENV="local",MIDZI_DB=str(db),DJANGO_SETTINGS_MODULE="midzi.settings")
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth.hashers import make_password
        from django.test import Client
        ex=MigrationExecutor(connection)
        prior=[("families","0015_headdesignation_origin_archived_actor_and_more"),("auth","0012_alter_user_first_name_max_length"),("sessions","0001_initial")]
        ex.migrate(prior);old=ex.loader.project_state(prior).apps
        model=lambda name:old.get_model("families",name)
        password=secrets.token_urlsafe(24)
        account=old.get_model("auth","User").objects.create(username="upgrade-r4@example.test",password=make_password(password))
        w=model("Workspace").objects.create(name="Fictional prior R3")
        model("Membership").objects.create(workspace=w,account_id=account.pk,role="steward")
        p=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        q=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        model("ProfileRevision").objects.create(person=p,author_id=account.pk,number=1,name="Fictional Tariro",private_note="Fictional prior note",status="deceased")
        model("ProfileRevision").objects.create(person=q,author_id=account.pk,number=1,name="Fictional Rudo",status="deceased")
        link=model("Relationship").objects.create(workspace=w,from_person=q,to_person=p,kind="parentage",basis="birth",parent_role="mother",
            source="Fictional prior relationship",shared=True,extended=True,role_shared=True,basis_shared=True,recorded_by_id=account.pk,operation=uuid.uuid4())
        head=model("HeadDesignation").objects.create(workspace=w,person=q,source="Fictional prior designation",shared=True,start_year=1980,
            recorded_by_id=account.pk,operation=uuid.uuid4())
        event=model("LifeEvent").objects.create(person=p,kind="birth")
        claim=model("LifeClaim").objects.create(event=event,precision="year",wording="1944",start_year=1944,source="Fictional register",author_id=account.pk)
        model("LifeDecision").objects.create(event=event,preferred=claim,operation=uuid.uuid4(),version=1,shared=True,reason="Fictional decision",actor_id=account.pk)
        connection.close()
        with sqlite3.connect(db) as src,sqlite3.connect(backup) as dst:
            assert src.execute("PRAGMA quick_check").fetchone()[0]=="ok";src.backup(dst)
            assert dst.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        ex=MigrationExecutor(connection);ex.migrate(ex.loader.graph.leaf_nodes())
        from families.models import Person,ProfileRevision,Membership,Relationship,LifeClaim,HeadDesignation,TermPublication,VocabularyEdition
        assert Person.objects.get(pk=p.pk).logical_id==p.logical_id
        assert ProfileRevision.objects.get(person_id=p.pk).private_note=="Fictional prior note"
        assert Membership.objects.get(workspace_id=w.pk).account_id==account.pk
        assert LifeClaim.objects.get(pk=claim.pk).logical_id==claim.logical_id
        assert HeadDesignation.objects.get(pk=head.pk).logical_id==head.logical_id
        assert Relationship.objects.get(pk=link.pk).logical_id==link.logical_id
        client=Client(HTTP_HOST="localhost");assert client.login(username=account.username,password=password)
        base=f"/w/{w.pk}/"
        original=client.post(base+"backup/",{"action":"download"})
        assert original.status_code==200 and original.json()["version"]==3
        r=client.post(base+f"people/{q.pk}/descriptor/",{"value":"female","source":"Fictional review","shared":"on"})
        assert r.status_code==302 and client.post(r.url,{"action":"confirm"}).status_code==302
        draft=client.post(base+"terms/new/",{"vocabulary":"Fictional vocabulary","language":"","label":"Mother","meaning":"Recorded mother role",
            "focus":p.pk,"bases":["birth"],"branches":json.dumps([[{"go":"parent","role":"mother"}]]),"action":"save","operation":uuid.uuid4()})
        assert draft.status_code==302
        submission=client.post(draft.url+"publish/",{"version":1,"change_note":"Fictional publication"})
        assert submission.status_code==302
        # Standalone Client responses don't expose context unless test environment is enabled.
        from django.test.utils import setup_test_environment
        setup_test_environment()
        review=client.get(submission.url);assert review.status_code==200
        assert client.post(submission.url,{"action":"approve","review_digest":review.context["review_digest"]}).status_code==302
        after=client.post(base+"backup/",{"action":"download"})
        assert after.status_code==200 and after.json()["version"]==4
        for key in ("people","relationships","proposals","changes","r2","r3"):
            assert after.json()["payload"][key]==original.json()["payload"][key],key
        assert len(after.json()["payload"]["r4"]["publications"])==1
        from django.core.files.uploadedfile import SimpleUploadedFile
        restored=client.post("/restore/",{"operation":uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",after.content,content_type="application/json")})
        assert restored.status_code==302
        copy=client.post(restored.url+"backup/",{"action":"download"})
        assert copy.status_code==200 and copy.json()["payload"]["r4"]==after.json()["payload"]["r4"]
        assert TermPublication.objects.count()==2 and VocabularyEdition.objects.count()==2
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA integrity_check");assert cursor.fetchone()[0]=="ok"
        connection.close()
        with sqlite3.connect(backup) as b:
            assert b.execute("SELECT count(*) FROM auth_user").fetchone()[0]==1
            assert b.execute("SELECT count(*) FROM families_person").fetchone()[0]==2
            assert b.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        subprocess.run([sys.executable,str(root/"manage.py"),"migrate","--check"],cwd=root,check=True,env=os.environ)
        code="""import django,os;django.setup()
from django.test import Client
from families.models import Relationship,LifeClaim,HeadDesignation,TermPublication,VocabularyEdition
c=Client(HTTP_HOST='localhost')
assert c.login(username='upgrade-r4@example.test',password=os.environ['MIDZI_SYNTHETIC_PASSWORD'])
assert Relationship.objects.get(pk=os.environ['MIDZI_SYNTHETIC_REL']).role_shared
assert LifeClaim.objects.count()==2 and HeadDesignation.objects.count()==2
assert TermPublication.objects.count()==2 and VocabularyEdition.objects.count()==2
assert c.post(os.environ['MIDZI_SYNTHETIC_BACKUP'],{'action':'download'}).json()['version']==4
"""
        subprocess.run([sys.executable,"-c",code],cwd=root,check=True,env={**os.environ,"MIDZI_SYNTHETIC_PASSWORD":password,"MIDZI_SYNTHETIC_REL":str(link.pk),"MIDZI_SYNTHETIC_BACKUP":base+"backup/"})
        print("Exact R3 0015 → R4 leaf: verified backup, prior credentials and histories, new approved vocabulary, v4 restore and fresh-process reopening.")
