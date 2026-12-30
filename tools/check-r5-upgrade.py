"""Exact synthetic R4 0018 → R5 0021 upgrade, verified pre-migration backup and recovery."""
import os,sys,tempfile,uuid,secrets,sqlite3,subprocess,json
from pathlib import Path

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent;sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r5-upgrade-") as tmp:
        db=Path(tmp)/"fictional.sqlite3";backup=Path(tmp)/"before-r5.sqlite3"
        os.environ.update(MIDZI_ENV="local",MIDZI_DB=str(db),DJANGO_SETTINGS_MODULE="midzi.settings")
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth.hashers import make_password
        from django.utils import timezone
        from django.test import Client
        from django.test.utils import setup_test_environment
        from families.term_exceptions import snapshot,digest
        ex=MigrationExecutor(connection)
        prior=[("families","0018_termcategory_termdraft_category_termpublication_and_more"),("auth","0012_alter_user_first_name_max_length"),("sessions","0001_initial")]
        ex.migrate(prior);old=ex.loader.project_state(prior).apps
        model=lambda name:old.get_model("families",name)
        password=secrets.token_urlsafe(24)
        account=old.get_model("auth","User").objects.create(username="upgrade-r5@example.test",password=make_password(password))
        w=model("Workspace").objects.create(name="Fictional prior R4")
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
        v=model("TermVocabulary").objects.create(workspace=w,name="Fictional prior vocabulary",language="Variant",normalized_name="fictional prior vocabulary",normalized_language="variant")
        cat=model("TermCategory").objects.create(vocabulary=v)
        rule=snapshot({"vocabulary":v.name,"language":v.language,"label":"Mother","meaning":"Recorded mother role","bases":["birth"],"branches":[[{"go":"parent","role":"mother"}]],"definitions":[],"disabled_branches":[]})
        pub=model("TermPublication").objects.create(workspace=w,category=cat,draft_ref=uuid.uuid4(),draft_version=1,
            rule_snapshot=rule,rule_digest=digest(rule),focus=p,change_note="Fictional prior reviewed term",author_id=account.pk,reviewer_id=account.pk,
            status="approved",number=1,reviewed_at=timezone.now(),review_digest="a"*64)
        model("TermPublication").objects.filter(pk=pub.pk).update(reviewed_at=timezone.now())
        e=model("VocabularyEdition").objects.create(vocabulary=v,number=1,changed_version=pub);e.versions.add(pub)
        connection.close()
        with sqlite3.connect(db) as src,sqlite3.connect(backup) as dst:
            assert src.execute("PRAGMA quick_check").fetchone()[0]=="ok";src.backup(dst)
            assert dst.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        ex=MigrationExecutor(connection);ex.migrate(ex.loader.graph.leaf_nodes())
        from families.models import Person,ProfileRevision,Membership,Relationship,LifeClaim,HeadDesignation,TermPublication,VocabularyEdition,FamilyGroup
        assert Person.objects.get(pk=p.pk).logical_id==p.logical_id
        assert ProfileRevision.objects.get(person_id=p.pk).private_note=="Fictional prior note"
        assert Membership.objects.get(workspace_id=w.pk).account_id==account.pk
        assert LifeClaim.objects.get(pk=claim.pk).logical_id==claim.logical_id
        assert HeadDesignation.objects.get(pk=head.pk).logical_id==head.logical_id
        assert Relationship.objects.get(pk=link.pk).logical_id==link.logical_id
        assert TermPublication.objects.get(pk=pub.pk).logical_id==pub.logical_id
        assert VocabularyEdition.objects.get(pk=e.pk).logical_id==e.logical_id
        setup_test_environment()
        client=Client(HTTP_HOST="localhost");assert client.login(username=account.username,password=password)
        base=f"/w/{w.pk}/"
        original=client.post(base+"backup/",{"action":"download"})
        assert original.status_code==200 and original.json()["version"]==4,(original.status_code,original.context.get("error"))
        def family(name,ids):
            preview=client.post(base+"selections/new/",{"name":name,"direction":"manual","depth":"2","bases":["all"],"origins":["all"],"includes":ids,"source":"Fictional family review","shared":"on"})
            assert preview.status_code==302,preview.content[:200]
            saved=client.post(preview.url,{"action":"confirm"})
            assert saved.status_code==302,saved.content[:200]
            return saved.url.strip("/").split("/")[-1]
        a=family("Fictional family A",[p.pk,q.pk]);b=family("Fictional family B",[p.pk])
        r=client.post(base+"groups/new/",{"name":"Fictional group","families":[a,b],"source":"Fictional group review","shared":"on"})
        assert r.status_code==302
        review=client.get(r.url)
        token=next(j["token"] for j in review.context["result"]["candidates"] if j["kind"]=="person")
        assert client.post(r.url,{"action":"preview","joins":[token],f"edition_{a}":e.pk}).status_code==200
        assert client.post(r.url,{"action":"confirm"}).status_code==302
        group=FamilyGroup.objects.get();assert group.revisions.get().recipe["editions"]=={a:str(e.pk)}
        after=client.post(base+"backup/",{"action":"download"})
        assert after.status_code==200 and after.json()["version"]==5
        for key in ("people","relationships","proposals","changes","r2","r3","r4"):
            assert after.json()["payload"][key]==original.json()["payload"][key],key
        from django.core.files.uploadedfile import SimpleUploadedFile
        restored=client.post("/restore/",{"operation":uuid.uuid4(),"acknowledge":"on","file":SimpleUploadedFile("fictional.json",after.content,content_type="application/json")})
        assert restored.status_code==302
        copy=client.post(restored.url+"backup/",{"action":"download"})
        assert copy.status_code==200 and copy.json()["payload"]["r5"]==after.json()["payload"]["r5"]
        assert TermPublication.objects.count()==2 and VocabularyEdition.objects.count()==2
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA integrity_check");assert cursor.fetchone()[0]=="ok"
        connection.close()
        with sqlite3.connect(backup) as bdb:
            assert bdb.execute("SELECT count(*) FROM auth_user").fetchone()[0]==1
            assert bdb.execute("SELECT count(*) FROM families_person").fetchone()[0]==2
            assert bdb.execute("SELECT count(*) FROM families_vocabularyedition").fetchone()[0]==1
            assert bdb.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        subprocess.run([sys.executable,str(root/"manage.py"),"migrate","--check"],cwd=root,check=True,env=os.environ)
        code="""import django,os;django.setup()
from django.test import Client
from families.models import Relationship,LifeClaim,HeadDesignation,TermPublication,VocabularyEdition,FamilyGroup
c=Client(HTTP_HOST='localhost')
assert c.login(username='upgrade-r5@example.test',password=os.environ['MIDZI_SYNTHETIC_PASSWORD'])
assert Relationship.objects.get(pk=os.environ['MIDZI_SYNTHETIC_REL']).role_shared
assert LifeClaim.objects.count()==2 and HeadDesignation.objects.count()==2
assert TermPublication.objects.count()==2 and VocabularyEdition.objects.count()==2
assert FamilyGroup.objects.count()==2
assert c.post(os.environ['MIDZI_SYNTHETIC_BACKUP'],{'action':'download'}).json()['version']==5
"""
        subprocess.run([sys.executable,"-c",code],cwd=root,check=True,env={**os.environ,"MIDZI_SYNTHETIC_PASSWORD":password,"MIDZI_SYNTHETIC_REL":str(link.pk),"MIDZI_SYNTHETIC_BACKUP":base+"backup/"})
        print("Exact R4 0018 → R5 leaf: verified pre-upgrade SQLite backup, prior login, accepted vocabulary and earlier history, new group, v5 archive and fresh-process reopening.")
