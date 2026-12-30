"""Fictional place review identities, using the strictly disposable history fixture."""
import runpy,os,json
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name("seed-history-fixture.py")))
owner=f["owner"];owner.set_password(os.environ["MIDZI_FIXTURE_PASSWORD"]);owner.save(update_fields=["password"])
print(json.dumps({"owner":owner.username,"relative":f["email"],"workspace":f["w"].get_absolute_url(),"person":str(f["people"]["child"].pk)}))
