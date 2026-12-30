"""Exact synthetic R2 0011 → R3 migration, backup and fresh-process evidence."""
import os,sys,tempfile,uuid,secrets,sqlite3,subprocess
from pathlib import Path

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent
    sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r3-upgrade-") as tmp:
        db=Path(tmp)/"fictional.sqlite3";backup=Path(tmp)/"before-r3.sqlite3"
        os.environ.update(MIDZI_ENV="local",MIDZI_DB=str(db),DJANGO_SETTINGS_MODULE="midzi.settings")
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth.hashers import make_password
        from django.test import Client
        ex=MigrationExecutor(connection)
        prior=[("families","0011_erasure_replay_guard"),("auth","0012_alter_user_first_name_max_length"),("sessions","0001_initial")]
        ex.migrate(prior);old=ex.loader.project_state(prior).apps
        model=lambda name:old.get_model("families",name)
        password=secrets.token_urlsafe(24)
        account=old.get_model("auth","User").objects.create(username="upgrade-r3@example.test",password=make_password(password))
        w=model("Workspace").objects.create(name="Fictional R2")
        model("Membership").objects.create(workspace=w,account_id=account.pk,role="steward")
        p=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        q=model("Person").objects.create(workspace=w,operation=uuid.uuid4())
        model("ProfileRevision").objects.create(person=p,author_id=account.pk,number=1,name="Fictional Rudo",private_note="Fictional prior note",status="deceased")
        model("ProfileRevision").objects.create(person=q,author_id=account.pk,number=1,name="Fictional Farai",status="deceased")
        prop=model("Proposal").objects.create(workspace=w,author_id=account.pk,status="approved",version=2)
        model("ProposalRevision").objects.create(proposal=prop,number=1,author_id=account.pk,payload={"kind":"linked_existing","anchor":str(p.pk),"existing":str(q.pk),"direction":"parent","basis":"adoptive","parent_role":"father","source":"Fictional original relationship"},base_revisions={str(p.pk):1,str(q.pk):1})
        model("ProposalDecision").objects.create(proposal=prop,actor_id=account.pk,action="approve",version=2)
        link=model("Relationship").objects.create(workspace=w,from_person=q,to_person=p,kind="parentage",basis="adoptive",parent_role="father",source="Fictional original relationship",proposal=prop,shared=True)
        event=model("LifeEvent").objects.create(person=p,kind="birth")
        claim=model("LifeClaim").objects.create(event=event,precision="year",wording="1944",start_year=1944,source="Fictional register",author_id=account.pk)
        model("LifeDecision").objects.create(event=event,preferred=claim,operation=uuid.uuid4(),version=1,shared=True,reason="Fictional decision",actor_id=account.pk)
        connection.close()
        with sqlite3.connect(db) as src, sqlite3.connect(backup) as dst:
            assert src.execute("PRAGMA quick_check").fetchone()[0]=="ok";src.backup(dst)
            assert dst.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        ex=MigrationExecutor(connection);ex.migrate(ex.loader.graph.leaf_nodes())
        from families.models import Person,ProfileRevision,Membership,Relationship,LifeClaim
        assert Person.objects.get(pk=p.pk).logical_id==p.logical_id
        assert ProfileRevision.objects.get(person_id=p.pk).private_note=="Fictional prior note"
        assert Membership.objects.get(workspace_id=w.pk).account_id==account.pk
        assert LifeClaim.objects.get(pk=claim.pk).logical_id==claim.logical_id
        new=Relationship.objects.get(pk=link.pk)
        assert new.logical_id==link.logical_id and not new.extended and not new.role_shared
        # Previously saved credentials still work, and the unchanged family exports as v2.
        client=Client(HTTP_HOST="localhost");assert client.login(username=account.username,password=password)
        original=client.post(f"/w/{w.pk}/backup/",{"action":"download"})
        assert original.status_code==200 and original.json()["version"]==2
        r=client.post(f"/w/{w.pk}/lines/{link.pk}/disclosure/",{"role_shared":"on","basis_shared":"on","source":"Fictional review"})
        assert r.status_code==302 and client.post(r.url,{"action":"confirm"}).status_code==302
        after=client.post(f"/w/{w.pk}/backup/",{"action":"download"})
        assert after.status_code==200 and after.json()["version"]==3
        assert after.json()["payload"]["r2"]==original.json()["payload"]["r2"]
        assert after.json()["payload"]["relationships"][0]["id"]==str(link.logical_id)
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA integrity_check");assert cursor.fetchone()[0]=="ok"
        connection.close()
        with sqlite3.connect(backup) as b:
            assert b.execute("select count(*) from auth_user").fetchone()[0]==1
            assert b.execute("select count(*) from families_person").fetchone()[0]==2
            assert b.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        subprocess.run([sys.executable,str(root/"manage.py"),"migrate","--check"],cwd=root,check=True,env=os.environ)
        # Fresh interpreter, same DB: check original IDs, original password hash and R3 review.
        code="""import django,os;django.setup()
from django.test import Client
from families.models import Relationship,LifeClaim
c=Client(HTTP_HOST='localhost')
assert c.login(username='upgrade-r3@example.test',password=os.environ['MIDZI_SYNTHETIC_PASSWORD'])
assert Relationship.objects.get(pk=os.environ['MIDZI_SYNTHETIC_REL']).role_shared
assert LifeClaim.objects.count()==1
assert c.post(os.environ['MIDZI_SYNTHETIC_BACKUP'],{'action':'download'}).json()['version']==3
"""
        subprocess.run([sys.executable,"-c",code],cwd=root,check=True,env={**os.environ,"MIDZI_SYNTHETIC_PASSWORD":password,"MIDZI_SYNTHETIC_REL":str(link.pk),"MIDZI_SYNTHETIC_BACKUP":f"/w/{w.pk}/backup/"})
        print("Exact R2 0011 → R3 leaf: verified pre-upgrade SQLite backup, existing credentials, identity and R2 evidence; new R3 review, v3 archive and fresh-process reopening.")
