"""Cause a real unavailable-image response only in the isolated browser fixture."""
import os
import sqlite3
import sys
import uuid
from pathlib import Path
root=Path(__file__).resolve().parent.parent
test_id=str(uuid.UUID(os.environ["MIDZI_TEST_ID"]))
asset=uuid.UUID(sys.argv[1])
db=root/".uv-cache"/("browser-"+test_id+".sqlite3")
assert db.is_file() and db.resolve().parent==root/".uv-cache"
with sqlite3.connect(db) as con:
    row=con.execute("""SELECT w.name,u.username FROM families_portraitasset a
        JOIN families_person p ON p.id=a.person_id JOIN families_workspace w ON w.id=p.workspace_id
        JOIN auth_user u ON u.id=a.author_id WHERE a.id=? AND a.status='approved'""",(asset.hex,)).fetchone()
    assert row and row[0]=="Fictional portraits" and row[1].startswith("portrait-relative-") and row[1].endswith("@example.test")
    assert con.execute("UPDATE families_portraitasset SET image=? WHERE id=?",(b"synthetic broken image",asset.hex)).rowcount==1
