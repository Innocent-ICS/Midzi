"""AC-115: restore a disposable operational database containing a pending proposal."""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

CREATE = """
import os,uuid
from django.test import Client
from django.contrib.auth import get_user_model
from families.models import Workspace,Membership,Proposal
owner=get_user_model().objects.create_user(username='recover@example.test',password=os.environ['TEST_PASSWORD'])
workspace=Workspace.objects.create(name='Fictional operational backup')
Membership.objects.create(workspace=workspace,account=owner,role='steward')
client=Client(HTTP_HOST='localhost')
assert client.login(username='recover@example.test',password=os.environ['TEST_PASSWORD'])
p=client.post(workspace.get_absolute_url()+'proposals/new/',{'operation':str(uuid.uuid4()),'kind':'new','name':'Pending recovery person','source':'Synthetic'})
assert p.status_code==302
assert Proposal.objects.get().status=='pending'
print(p.url)
"""
RECOVER = """
import os
from django.test import Client
from families.models import Proposal,Person
c=Client(HTTP_HOST='localhost')
assert c.login(username='recover@example.test',password=os.environ['TEST_PASSWORD'])
p=Proposal.objects.get()
assert p.status=='pending'
assert c.get(os.environ['TEST_PROPOSAL']).status_code==200
r=c.post(os.environ['TEST_PROPOSAL']+'review/',{'action':'approve','version':p.version})
assert r.status_code==302 and Person.objects.count()==1
p.refresh_from_db()
assert p.status=='approved'
assert c.post(os.environ['TEST_PROPOSAL']+'review/',{'action':'approve','version':1}).status_code==302
assert Person.objects.count()==1
"""
SOURCE_UNCHANGED = """
from families.models import Proposal,Person
assert Proposal.objects.get().status=='pending' and Person.objects.count()==0
"""
if __name__=="__main__":
    import secrets
    root=Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory(prefix="midzi-oper-recovery-") as tmp:
        source=Path(tmp)/"original.sqlite3"; restored=Path(tmp)/"restored.sqlite3"
        env=dict(os.environ,MIDZI_ENV="local",MIDZI_DB=str(source),TEST_PASSWORD=secrets.token_urlsafe(32))
        def run(*args):
            return subprocess.check_output([sys.executable,"manage.py",*args],cwd=root,env=env,text=True).strip()
        run("migrate","--noinput")
        env["TEST_PROPOSAL"]=run("shell","-v","0","-c",CREATE)
        with sqlite3.connect(source) as s,sqlite3.connect(restored) as d:s.backup(d)
        env["MIDZI_DB"]=str(restored)
        run("shell","-v","0","-c",RECOVER)
        env["MIDZI_DB"]=str(source)
        run("shell","-v","0","-c",SOURCE_UNCHANGED)
        print("Operational recovery passed. Pending proposal restored and approved once; source unchanged.")
