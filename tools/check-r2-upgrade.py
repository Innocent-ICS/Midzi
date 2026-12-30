"""Rehearse exact R1 0006 → R2 leaf with synthetic account and family only."""
import os
import sys
import tempfile
import uuid
import secrets
from pathlib import Path

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent
    sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(prefix="midzi-r2-upgrade-") as tmp:
        os.environ["MIDZI_ENV"]="local"
        os.environ["MIDZI_DB"]=str(Path(tmp)/"fictional.sqlite3")
        os.environ["DJANGO_SETTINGS_MODULE"]="midzi.settings"
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth.hashers import make_password
        from django.test import Client
        ex=MigrationExecutor(connection)
        prior=[("families","0006_restore_receipt"),("auth","0012_alter_user_first_name_max_length"),("sessions","0001_initial")]
        ex.migrate(prior)
        old=ex.loader.project_state(prior).apps
        password=secrets.token_urlsafe(24)
        account=old.get_model("auth","User").objects.create(username="upgrade-r2@example.test",password=make_password(password))
        w=old.get_model("families","Workspace").objects.create(name="Fictional R1")
        old.get_model("families","Membership").objects.create(workspace=w,account_id=account.pk,role="steward")
        p=old.get_model("families","Person").objects.create(workspace=w,operation=uuid.uuid4())
        old.get_model("families","ProfileRevision").objects.create(person=p,author_id=account.pk,number=1,name="Fictional Rudo",private_note="Fictional preserved note")
        logical=p.logical_id
        ex=MigrationExecutor(connection)
        ex.migrate(ex.loader.graph.leaf_nodes())
        from families.models import Person,ProfileRevision,Membership,LifeEvent
        assert Person.objects.get(pk=p.pk).logical_id==logical
        assert ProfileRevision.objects.get(person_id=p.pk).private_note=="Fictional preserved note"
        assert Membership.objects.get(workspace_id=w.pk).account_id==account.pk
        client=Client(HTTP_HOST="localhost");assert client.login(username=account.username,password=password)
        path=f"/w/{w.pk}/people/{p.pk}/"
        result=client.get(path);assert result.status_code==200 and b"Fictional preserved note" in result.content
        response=client.post(path+"life/",{"kind":"birth","precision":"year","start_year":1970,"wording":"1970","source":"Synthetic","reason":"Synthetic review"})
        assert response.status_code==302
        assert client.post(response.url,{"action":"confirm"}).status_code==302
        assert LifeEvent.objects.filter(person_id=p.pk).count()==1
        backup=client.post(f"/w/{w.pk}/backup/",{"action":"download"})
        assert backup.status_code==200
        from families.archives import unpack
        assert unpack(backup.content)["r2"]["life_events"][0]["person"]==str(logical)
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA integrity_check")
            assert cursor.fetchone()[0]=="ok"
        connection.close()
        print("R1 0006 → R2 leaf verified: existing sign-in, identity, membership, private profile, added life account, v2 backup and SQLite integrity.")
