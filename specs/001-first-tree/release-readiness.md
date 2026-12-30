# R1 release readiness · local checkpoint

**26 December 2026 · R1 feature scope verified locally, not deployed.** This is an engineering checkpoint, not authorization to use real family records or expose a public service.

## Delivered

- MID-101 private accounts, workspaces and review-first profiles.
- MID-102 mailbox-code invitations and revocable member-safe access.
- MID-103–104 attributable proposals, clarification, stale-review and atomic graph validation.
- MID-105–106 searchable people, visible immediate relationships, bounded interactive tree and accessible list.
- MID-107 full correction and revision history, reversible archive/unlinking and portable private backup/restore with stable logical identities.

The full regression passed 41 Django tests, 9 kinship checks, spec validation, process restart, prior-schema migration, simultaneous review conflict and isolated operational recovery. The combined browser suite passed all 21 journeys across desktop Chromium, phone Chromium and phone WebKit, followed by a focused 12-journey retest of contribution, recovery and tree after stable-reference refinement. The final attribution privacy change was included in the native regression. The scale and archive evidence is documented in [MID-105–106](MID-105-106.md) and [MID-107](MID-107.md).

## Before a shared release

| Gate | Remaining evidence |
| --- | --- |
| Privacy and authentication | Complete general signup email ownership/recovery and rate limits, production mail identity and actual approved test-inbox receipt; review private-data retention and access expectations with owner. |
| Real device/accessibility | Repeat the two-device R1 demonstration on physical devices through HTTPS. Check actual installed PWA, real screen reader, enlarged text/200% browser zoom and touch interaction. Browser emulation and accessibility snapshots are not physical-device certification. |
| Database and operations | PostgreSQL concurrency and transaction checks, isolated protected operational restore with pending work, encrypted backup/retention, deployment-specific request/upload body limits, service/database readiness, migration and rollback rehearsal, and staging smoke checks. |
| Deployment | Choose authorized hostname, hosting capacity and approved SMTP relay. Do not provision or publish without authorization. No spending/deployment is authorized by the local checkpoint. |
| First families | Only a consented fictional/staging trial before real imports, with clear private archive handling, steward role expectations and recovery instructions. |

## Local evaluation

Run `npm run check` and `npm run test:browser`. The existing [run guide](../../docs/running.md) explains the synthetic local walkthrough. A separate disposable database and test mailbox should be used for demonstrations. The private portable JSON archive includes sensitive accepted data, not login credentials or grants; the checksum is not encryption or authentication. Treat downloads as private files. The source workspace is unchanged by restore.

Migrations are additive; never drop a live schema to undo a release containing new recorded history. A production rollback needs a compatible previous runtime and protected backup restored into a separate database and verified prior to promotion. No production rollback is claimed here.

## Next

The next local story is MID-201: uncertainty-aware life events and competing sourced claims. Preserve original wording, do not guess exact dates and avoid exposing living/unknown-person private evidence. Any R2 archive extension must preserve R1 restore compatibility and must not silently omit new accepted records.
