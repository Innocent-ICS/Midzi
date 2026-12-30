# Run and verify Midzi

[Project overview](../README.md) · [Why this stack](decisions.md) · [MID-101 results](../specs/001-first-tree/MID-101.md)

## Start locally

Use Node.js 22 or newer, npm and uv. The project pins Python 3.13. Install that interpreter with `uv python install 3.13` if it is missing. Run these commands from the checkout.

```sh
npm ci
uv sync --locked
npm run dev
```

Open [Midzi development](http://127.0.0.1:8002/). The development command migrates its own persistent fictional database under the ignored .uv-cache directory, never the owner database. Stop it with Ctrl+C. The owner’s separate verified instance is on port 8000. Run `npm run owner` to restart the last verified owner snapshot, without migrating.

The owner’s SQLite records and local Django key are in the ignored `private-data/` directory. Development SQLite records and key are in `.uv-cache/`; even a bare manage.py command defaults to development, with separate session and CSRF cookies. Explicit owner mode is required for the canonical database. A fresh checkout contains no user accounts or family records. Use fictional information until the complete R1 privacy and recovery checks pass. Browser tests use separate temporary databases under the ignored `.uv-cache/` directory.

## Preserve the owner's local testing instance

The owner tests on **http://127.0.0.1:8000/** against the persistent, ignored `private-data/midzi.sqlite3` database. Keep this database and the existing development key across releases. Never replace it with browser fixtures, reset it, or require registration again. On 26 December the pre-R1 database was privately backed up and upgraded through migration 0006; SQLite integrity and unchanged account count were verified. The owner-facing server runs a stable R1 code snapshot with `--noreload`, not the actively edited checkout. The independent preview on 8001 has a different database and is not the owner's canonical instance.

For every subsequent local upgrade:

1. Finish and verify the candidate using separate synthetic databases; do not migrate the owner's database during development.
2. Confirm the exact running local server, stop only that server, and run `uv run --locked python tools/backup-local.py` from the project root. Keep the verified backup private; never commit or upload it.
3. Rehearse the candidate migration on a disposable synthetic predecessor and check integrity/compatibility. Apply the same forward migrations to the persistent database using the verified stable code snapshot and explicit `MIDZI_DB` path. Do not reset or restore over the primary database silently if anything fails.
4. Verify migration receipts and account/record counts without viewing personal content. Use the same private development key and local-only outbox; after verification update the ignored owner-build marker to the exact stable snapshot directory name, then restart with `npm run owner` (8000, no migration, no reloader). Verify the sign-in page and have the owner use existing credentials.
5. Do not publish a local upgrade that makes recovery incomplete. Portable backup support must include all accepted records; R2 archive v2 now includes all accepted life accounts, stories, portraits and erasure receipts; v1 archives still restore. R3 archive v3 now adds all accepted extended relationship context and head designation history, retaining v1/v2 compatibility. R4 archive v4 adds reviewed descriptors, recognition types/history, approved scoped term decisions, immutable term publications and pinned vocabulary editions, retaining v1–v3 compatibility. R5 archive v5 adds saved selections, reviewed group joins, pinned family vocabularies and archived view history while retaining v1–v4 compatibility. R7 archive v6 adds every reviewed effective-date account, retaining v1–v5 compatibility. R8 archive v7 adds all separately reviewed place identities, private histories and exact dates, retaining v1–v6 support. The owner must approve before the persistent database is migrated.

## Try the first profile

1. Choose **Create an account** and enter a test email and a new password. The account is separate from people in your tree. General email verification and account recovery are pending before shared deployment.
2. Name the workspace **Example family**. You become its first steward. Choose **Add a person**.
3. Try saving an empty form, then enter **Tariro** or choose the unnamed option. Optionally add a year, alias, source and note.
4. Choose **Review profile**. Compare **Family view** with **Stewards only**. Edit and review again, or cancel before publication. Only the latest preview in this session is eligible for confirmation, for up to 30 minutes.
5. Select **Confirm and save**. Reopen the workspace from the Midzi wordmark and select the person. Sign out and check that the saved profile link requires sign-in again.

Before confirmation the draft is in the database-backed session. The browser receives only the form and review pages. Saving publishes the exact reviewed data to the workspace, preserving a stable ID and revision 1. The date, source, private note and reviewer details follow the [privacy rules](collaboration.md). Only a steward can see the private record fields; invited relatives receive the approved family projection. Nonmembers cannot open either.

## Try collaboration and contributions

1. As a steward of a fictional workspace, open **Manage access** and send an invitation to a fictional address. In local development the message is written to the ignored private test mailbox, not sent externally. Obtain its one-time code locally, then open the generic join page in a separate browser context and register or sign in using the intended fictional address.
2. Enter the code and accept. The relative can see shared profiles, not private dates or source notes. For a known person choose **Propose a relative**. Check existing names first, choose the relationship direction, add the person's name or placeholder, and record whatever source is known. Submit for review.
3. As steward open **Review proposals**. Review the separate family/private previews and proposed relationship. Request a clarification with a contributor-facing reason, then let the author revise and resubmit. Check **Share the broad relationship with family members** if appropriate, and approve. The accepted person and relationship appear together. The contributor can open the connected profile from the original person's **Family connections** section.
4. Role changes and revocation take effect on the next request. A relative cannot publish from their proposal receipt. Use only fictional accounts until release checks and deployment are approved.

## Explore the family tree

Choose **Explore family tree** from a workspace. The default view uses a small neighbourhood; use **Expand generations**, **Collapse**, **Fit** and **Recenter** to control the visual context. Drag to pan, pinch or use the zoom buttons; with keyboard focus on the canvas, arrow keys pan, plus/minus zoom and Home fits. Select a person for their profile or explicitly **Make focus**; select a connector to inspect its recorded endpoints. The list below/on the side exposes the same people without requiring canvas interaction. The profile's immediate family remains available independently of collapse.

Search any name or alias in the directory, including people beyond the visible branch, and use **Return to tree** to recover the earlier focus, depth and viewport. Large views are capped and grouped by generation at far zoom; a bounded view is not the complete family. No private source notes or raw search terms are stored in the browser's offline cache.

## Try reversible recovery

In a fictional workspace, open a profile as steward and choose **Correct profile**. Supply the corrected values and a reason, then inspect the before/after and shared/private previews. Confirm. **Revision history** retains the original and offers to restore earlier values as a new revision. An accepted name/alias proposal remains available to relatives through the original review flow.

Inspect a relationship to **Unlink relationship**. Archive a person only after the impact preview. Open **Archive** to restore persons or relationships separately. Unlinked connections do not automatically reappear when their people are restored.

Open **Private backup** as steward and explicitly download the private JSON archive. It includes private accepted facts and historical attribution; protect the file, as the checksum does not encrypt it. Use the restore page to choose a valid archive and confirm creation of a new private copy. Stable logical references are preserved; the copy starts with only the restoring steward and has no transferred invitations, grants or pending submissions. An invalid archive must not change the original family. The operational database backup is a separate protected process and retains pending work.

Run only synthetic examples before a shared trial. To try an isolated local database rather than any existing family data, use an explicit new database path, for example:

```sh
MIDZI_DB=.uv-cache/fictional-r1-demo.sqlite3 MIDZI_OUTBOX=.uv-cache/fictional-r1-demo-outbox uv run --locked python manage.py migrate --noinput
MIDZI_DB=.uv-cache/fictional-r1-demo.sqlite3 MIDZI_OUTBOX=.uv-cache/fictional-r1-demo-outbox uv run --locked python manage.py runserver 127.0.0.1:8003
```

## Install and reconnect

On the local development computer, choose **Install app** or use the browser's install menu. A supported browser can open Midzi in a standalone window. To access it on an actual separate phone, use an HTTPS deployment reachable by both devices. The loopback address always points to the device on which it is opened. See [MDN's installability guide](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable).

On iPhone or iPad, use Safari's **Share** menu and **Add to Home Screen**. On Android, use the browser's install or home screen action. The install control opens guidance if a native prompt is unavailable. Install controls and prompts depend on the browser.

The [service worker](../pwa/sw.js) stores a public offline page, CSS, fonts and the brand mark. Profile reads, sign-in and edits require a connection. When offline, reconnect and choose **Try again**. After a lost connection during confirmation, check the workspace first. A missing response can mean the server saved the record but its reply never arrived. Cached public files should be versioned together when changing the offline experience. See [MDN on service worker lifecycles](https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API/Using_Service_Workers).

## Verify locally

```sh
npm run check
npx playwright install chromium webkit
npm run test:browser
```

The browser suite starts its own server on loopback port 8765. It creates test accounts and takes screenshots under `test-results/`. On Linux, use `npx playwright install --with-deps chromium webkit` where system dependencies are missing. Run `npm run test:browser -- --project=phone` for the narrower Chromium journey.

## Shared deployment target

No hosting account or public endpoint has been provisioned. The target is one Django service served by Gunicorn behind an HTTPS reverse proxy, with WhiteNoise serving collected static files and PostgreSQL storing membership, session and family data. See the [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) and [authentication guide](https://docs.djangoproject.com/en/5.2/topics/auth/default/).

| Runtime variable | Purpose |
| --- | --- |
| `MIDZI_ENV=production` | Enables PostgreSQL, secure cookies, HTTPS redirect and domain checks |
| `MIDZI_SECRET_KEY` | A unique, stable secret provided by the deployment environment |
| `MIDZI_HOSTS` | Comma-separated allowed domain names without schemes, spaces or wildcards |
| `PGHOST`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGPORT` | Database connection settings. The port defaults to 5432. Configure database transport and credentials through the hosting environment. |

Use a dedicated origin. The proxy must replace incoming forwarded-protocol headers, supply the actual client protocol and be the only route to the application. With these variables set and a backed-up, separate staging database, the build and start sequence is as follows.

```sh
uv sync --locked
uv run --locked python manage.py collectstatic --noinput
uv run --locked python manage.py check --deploy
uv run --locked python manage.py migrate --noinput
uv run --locked gunicorn midzi.wsgi:application --bind 127.0.0.1:8000
```

Confirm static assets, sign-in, workspace isolation and a phone installation on the selected HTTPS origin. Decide HSTS subdomain coverage and preload only once the domain and its subdomains are known. Schedule Django's `clearsessions` command to remove expired database sessions. Configure request throttling, general email verification, recovery, archive upload body limits at the proxy, encrypted operational backups and retention before a public trial. Supply the approved SMTP relay over TLS and verify invitation receipt separately; the local file-based mailbox is not a production delivery test. Before changing a deployed schema, rehearse restoring a backup into a separate database. A rollback should use the last compatible build and preserve new records. R1's portable backup and recovery flow remains MID-107.
