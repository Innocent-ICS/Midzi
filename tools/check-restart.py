"""AC-101. Exercise separate Django processes on one disposable SQLite database."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CREATE = """
import os
from django.test import Client
client = Client(HTTP_HOST='localhost')
response = client.post('/register/', {'email': 'steward@example.test', 'password': os.environ['TEST_PASSWORD']})
assert response.status_code == 302
workspace = client.post('/workspaces/new/', {'name': 'Example family'}).url
preview = client.post(workspace + 'people/new/', {'name': 'Tariro'}).url
saved = client.post(preview, {'action': 'confirm'})
assert saved.status_code == 302
print(saved.url)
"""
REOPEN = """
import os
from django.test import Client
client = Client(HTTP_HOST='localhost')
assert client.login(username='steward@example.test', password=os.environ['TEST_PASSWORD'])
page = client.get(os.environ['TEST_PROFILE'])
assert page.status_code == 200
assert b'Tariro' in page.content and b'Revision 1' in page.content
"""

if __name__ == "__main__":
    import secrets

    root = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as directory:
        env = dict(os.environ, MIDZI_DB=str(Path(directory) / "test.sqlite3"),
                   MIDZI_ENV="local", TEST_PASSWORD=secrets.token_urlsafe())
        def run(*args):
            return subprocess.check_output(
                [sys.executable, "manage.py", *args], cwd=root, env=env, text=True
            ).strip()

        run("migrate", "--noinput")
        env["TEST_PROFILE"] = run("shell", "-v", "0", "-c", CREATE)
        run("shell", "-v", "0", "-c", REOPEN)
        print("AC-101 passed. A new application process reopened the original profile URL.")
