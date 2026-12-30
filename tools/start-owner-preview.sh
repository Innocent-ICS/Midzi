#!/bin/sh
# Restart only the last verified owner build. This command never migrates.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
marker="$root/private-data/owner-build"
db="$root/private-data/midzi.sqlite3"
[ -f "$marker" ] && [ -f "$db" ] || { echo "No persistent owner release has been prepared."; exit 1; }
IFS= read -r build < "$marker"
case "$build" in stable-*) ;; *) echo "Invalid owner build marker."; exit 1;; esac
case "$build" in */*|*..*) echo "Invalid owner build marker."; exit 1;; esac
target="$root/.uv-cache/$build"
[ -f "$target/manage.py" ] && [ -L "$target/private-data" ] &&
  [ "$(readlink "$target/private-data")" = "$root/private-data" ] ||
  { echo "The verified owner build is unavailable."; exit 1; }
cd "$target"
export MIDZI_ENV=owner MIDZI_DB="$db" MIDZI_OUTBOX="$root/private-data/outbox"
"$root/.venv/bin/python" manage.py migrate --check
exec "$root/.venv/bin/python" manage.py runserver 127.0.0.1:8000 --noreload
