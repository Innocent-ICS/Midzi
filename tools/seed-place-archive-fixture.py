"""Private archive fixture only for the disposable Playwright database."""
import runpy,os,json
from pathlib import Path
m=runpy.run_path(str(Path(__file__).with_name("seed-map-fixture.py")))
f=m["f"];owner=f["owner"]
owner.set_password(os.environ["MIDZI_FIXTURE_PASSWORD"]);owner.save(update_fields=["password"])
print(json.dumps({"email":owner.username,"relative":f["email"],"workspace":f["w"].get_absolute_url()}))
