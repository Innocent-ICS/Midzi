"""Synthetic steward for a v6 archive journey; seed-history fixture enforces disposable DB."""
import runpy,os,json
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name("seed-history-fixture.py")))
owner=f["owner"]
owner.set_password(os.environ["MIDZI_FIXTURE_PASSWORD"])
owner.save(update_fields=["password"])
print(json.dumps({"email":owner.username,"workspace":f["w"].get_absolute_url(),"adoption":str(f["adoption"].logical_id)}))
