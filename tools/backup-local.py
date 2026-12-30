"""Create a verified private recovery copy of the local test database; never modify source."""
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

root=Path(__file__).resolve().parent.parent
private=root/"private-data"
database=private/"midzi.sqlite3"
if not database.is_file():raise SystemExit("No persistent local test database found.")
os.umask(0o077)
directory=private/"backups";directory.mkdir(exist_ok=True,mode=0o700)
target=directory/("before-upgrade-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".sqlite3")
with sqlite3.connect(database.as_uri()+"?mode=ro",uri=True) as src:
    if src.execute("PRAGMA quick_check").fetchone()!=("ok",):raise SystemExit("Source integrity check failed; do not migrate.")
    with sqlite3.connect(target) as copy:
        src.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise SystemExit("Backup integrity check failed; do not migrate.")
        for table in ("auth_user","families_workspace","families_person","families_profilerevision"):
            if src.execute(f"SELECT count(*) FROM {table}").fetchone()!=copy.execute(f"SELECT count(*) FROM {table}").fetchone():
                raise SystemExit("Record counts differ; do not migrate.")
target.chmod(0o600)
print("Verified private backup created; original database untouched.")
