# R1 · Implementation sequence

[Release contract](spec.md) · [Backlog](../../docs/backlog.md) · [Decision register](../../docs/decisions.md)

[MID-101 evidence](MID-101.md) records the first completed story. Check a box only after the corresponding evidence exists. Ship the complete R1 journey together. Use a test environment with fictitious records for the smaller steps.

## MID-101 · First accepted profile

- [x] Record the initial web framework, identity provider, persistence and deployment choices, local start command and test setup. Keep account and person IDs independent.
- [x] Write failing AC-101 and AC-102 tests. Create two synthetic workspaces with separate owners. Scope record references by workspace in storage and service calls.
- [x] Provide sign-in, a workspace creation transaction with its initial steward, and a blank state. Add a person through an explicit confirmation and persist revision 1 with source and visibility.
- [x] Reopen the same ID after restart. Verify a different member cannot load it. Document the local journey and test results.
- [x] Exercise AC-116 and AC-117 on phone and desktop layouts. Verify standalone metadata, touch interaction, service worker, offline recovery and absence of private records from caches.

## MID-102 · Invitation and privacy

- [x] Confirm the [story contract](MID-102.md), record delivery and disclosure decisions, and establish failing server and browser examples.
- [x] Provide a mobile-first invite, join and access management flow with a local test mailbox. Exercise reissue and delivery failure for AC-118.
- [x] Verify role changes and revocation in live test sessions for AC-119. Inspect both layouts and record evidence.

- [x] Model invitation expiry, intended account, accept, withdraw and revoke. Add membership checks before any read and write. Protect the last steward.
- [x] Project the permitted facts on the server, including search and any cached responses. Test both signed-in roles plus a nonmember on AC-103 and AC-104.

## MID-103 and MID-104 · Propose, review and publish

- [x] Represent a change set with temporary person IDs, operation IDs, base revisions, author, evidence and status. Add a guided “Add relative” flow that searches existing people before creating a new one.
- [x] Implement the [review transitions](../../docs/collaboration.md) with a diff, member preview, safe responses and author receipts. Test AC-105 and AC-106.
- [x] Recheck authority and base revisions, validate the resulting graph, publish all operations and audit record atomically. Add retry, competing reviewer, stale edit, invalid graph and failed-write tests for AC-107–109.

## MID-105 and MID-106 · Find and inspect

- [x] Build a permitted person search and neighbourhood query shared by the tree and list. Test alias, duplicate names, disconnected records and immediate roles with AC-110 and AC-111.
- [x] Implement avatar fallback, link inspection, anchored expansion, focus, zoom, pan, fit and restore. Test AC-112 by keyboard and touch.
- [x] Create the deterministic scale fixture. Measure AC-113 on both reference layouts. Record screenshots and timings.

## MID-107 · Recovery and release

- [x] Add reviewed corrections, unlink, archive and undo with impact preview. Test AC-114 without deleting connected people.
- [x] Validate a versioned portable archive, restore into a fresh private workspace, exercise malformed input and denied access, and test a service recovery including pending proposals. Record AC-115 evidence.
- [ ] Repeat the release demonstration on two devices, run the release checklist, update the backlog and write deploy, rollback, restore and member instructions before shipping.

## Proposed service boundaries

| Operation | Inputs and invariants | Observable result |
| --- | --- | --- |
| Resolve workspace | Signed-in account and requested workspace. Check active membership per request. | Actor, role and visibility policy for this operation only. |
| Submit change | Workspace, stable operation ID, draft operations and base revisions. Validate shapes, ownership and allowed references. | Pending submission ID and safe status. No accepted record changes. |
| Review change | Submission ID, expected version, decision, response and steward context. Check whole resulting graph. | One atomic decision or an explicit stale, invalid or retryable result. |
| Read neighbourhood | Focus ID, expansion and page state. Filter visibility before adjacency and layout. | Permitted people, links, role labels, accessible summaries and continuation state. |
| Search | Workspace and query independent of current canvas. | Stable IDs, safe name and disambiguating context, page state. |
| Backup and restore | Steward, selected workspace and versioned archive. Verify all references and restore permissions. | Private copy or an error without any partial changes. |

Use a transactional model with separate accounts, workspaces, memberships, invitations, people, links, claim revisions, sources, change sets, operations and decisions. Return only the fields needed for each role. The first implementation should document how it prevents concurrent approvals from creating a cycle, including when each proposed edge would have been valid in isolation.
