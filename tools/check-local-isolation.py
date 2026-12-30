"""Check mode separation with a fake owner directory, never the actual owner."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as root:
    root=Path(root)
    pkg=root/"midzi"; pkg.mkdir()
    path=Path(__file__).resolve().parent.parent/"midzi/settings.py"
    (pkg/"settings.py").write_bytes(path.read_bytes())
    fake=root/"private-data"; fake.mkdir()
    db=fake/"midzi.sqlite3"; db.write_bytes(b"synthetic owner sentinel")
    (fake/"development.key").write_text("fictional-only")
    env={k:v for k,v in os.environ.items() if k not in {"MIDZI_ENV","MIDZI_DB","MIDZI_OUTBOX"}}
    code="from midzi import settings as s; assert s.DATABASES['default']['NAME'].parent.name=='.uv-cache'; assert s.SESSION_COOKIE_NAME=='midzi_dev_session'"
    subprocess.run([sys.executable,"-c",code],cwd=root,env=env,check=True)
    denied=subprocess.run([sys.executable,"-c","from midzi import settings"],cwd=root,env={**env,"MIDZI_DB":str(db)},capture_output=True)
    assert denied.returncode and b"Owner database requires explicit owner preview mode" in denied.stderr
    code="from midzi import settings as s; assert s.DATABASES['default']['NAME'].parent.name=='private-data'; assert s.SESSION_COOKIE_NAME=='midzi_session'"
    subprocess.run([sys.executable,"-c",code],cwd=root,env={**env,"MIDZI_ENV":"owner","MIDZI_DB":str(db)},check=True)
    assert db.read_bytes()==b"synthetic owner sentinel"
    print("Local database isolation passed: implicit development, denied owner path, explicit owner mode.")
