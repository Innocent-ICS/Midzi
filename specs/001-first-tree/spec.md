# R1 · Build a tree together

**State** All seven R1 stories verified locally; not shipped. [Release readiness and remaining gates](release-readiness.md). [MID-101 verified locally](MID-101.md). [MID-102 verified locally](MID-102.md) covers invitations and privacy. [MID-103–104 verified locally](MID-103-104.md) covers contributions and atomic approval. [MID-105–106 verified locally](MID-105-106.md) covers directory and tree navigation, with physical accessibility checks still pending. [MID-107 verified locally](MID-107.md) covers reviewed correction, archive and private recovery.  
**Scope** [MID-101 through MID-107](../../docs/backlog.md) · [AC-101 through AC-119](../acceptance.md) · [Implementation sequence](plan.md)

## Release promise

A family steward can start a private web workspace, invite a relative and grow a small, navigable family tree together. A relative can propose a missing parent with a year and source. The steward decides what becomes shared. The reviewer can explain what changed and recover the records.

### Demonstration on two devices

1. On a laptop, the steward signs in, creates a workspace called “Example family” and confirms a first profile for Tariro. Add a private note and invite a relative.
2. On a phone, the intended recipient accepts, finds Tariro and proposes a new mother, Rudo, in a single action. Enter a year-only birth claim and an oral source. The author sees a receipt. Another member's view of the accepted tree stays unchanged.
3. The steward requests a clarification. The relative resubmits. Review the diff and the relative-view preview, then approve. The accepted tree now contains one new profile and one parent link. A repeated submission of the approval does not duplicate either.
4. Refresh on the phone. Find Rudo by name and make her the focus. Inspect her link to Tariro. Check the private note, living person's year and raw source are absent. Return to Tariro using the list with the same result as on the canvas.
5. Add a second parent, spouse, sibling and namesake. Reopen on another device, correct an error, revoke a test membership and restore a backup into a private copy. Check access and record identities again.

## MID-101 boundary

Create accounts with email and password. A signed-in person can create and return to multiple independent workspaces. Creating a workspace and its first steward is one transaction. The initial family contains every visible person there. A new workspace starts empty.

A steward enters a display name or explicitly chooses an unnamed person. Aliases, status, year-only dates, source and private note are optional. Preview the shared details and the steward-only details, return to edit or cancel with no accepted record. Confirm the reviewed version to create exactly one person and revision 1, preserving the source or explicit unknown, approval time and author. Repeated confirmation is safe. Reopen by stable ID after sign-out and server restart. Recheck membership and role on every operation. Unauthorized lookups reveal no records or membership details. Later endpoints such as relationship search inherit AC-102 when introduced.

Build this journey mobile first. An installed launch and a browser visit use the same scope, account and records. Offline navigation shows a public recovery page. The application does not support offline family editing.

## Binding release scope

| Area | Included in R1 | Reserved for later |
| --- | --- | --- |
| Access | Sign-in, workspace creation, steward and relative roles, invite lifecycle, revocation, member-safe projection | Public links, cross-workspace collaboration and custom permission sets |
| People | Stable identity, display name or placeholder, aliases, life status, optional birth and death year with source, author, timestamp and private note | Rich dates, competing accounts, portraits and stories in R2 |
| Links | Parentage with role and basis, marriage or partnership, immediate siblings derived from shared parents, visible connection detail | Care-specific workflows, adoption origin filters, recognition and historical union periods in R3 |
| Contribution | Add person, connect existing people, propose both at once, correct, unlink, reversible archive, review queue, safe receipt and revision history | Bulk editing, automated merges and notifications outside the app |
| Navigation | Search, direct list, tree, selection, avatar, branch expansion, keyboard and touch, return to context | Extended paths, category builder, grouped families, network, year comparison and map in R3–R8 |
| Durability | Server persistence, private backup, validated restore into a new workspace, tested rollback and recovery | Import of third-party family formats |

The workspace begins with a default family covering all permitted records. Family filters come later. The first visual layout should focus on the selected person and immediate family. Offer expansion by generation. An unconnected person must still be searchable and focusable. Parent roles are explicit, with an unspecified option. A shared child never automatically adds a marriage. Distinct parentage bases must persist, even before filtering arrives.

## Decision rules

- **Privacy** follows [the access matrix](../../docs/collaboration.md). A steward confirms even their own edits. A relative can never bypass review. A private note cannot appear in a relative's receipt, search, response or export.
- **Time** follows the [record contract](../../docs/domain.md). Record a supplied year as a year. Accept unknown. Flag an inconsistent lifespan before confirmation. Preserve the source of a correction.
- **Conflicts** are scoped to affected revisions. On a stale parent proposal preserve the draft, show current permitted values and require resubmission. Never resolve by most recent write.
- **Recovery** distinguishes a failed save from a rejected proposal. A retry reuses the operation identity. Support restoring an archived record separately from restoring a workspace backup.
- **Disconnected or empty** collections remain navigable. A member without write authority sees a proposal action. A revoked member gets no tree or cached profile on refresh.

## Exit evidence

Run all nineteen R1 scenarios plus the [standard release checks](../../docs/delivery.md). Capture the two-device journey with fictional names, an example conflict and recovery, an access matrix result, and the [layout and timing measurements](../../docs/experience.md). Record remaining limitations and the recovery procedure in the release notes. A locally rendered tree alone does not satisfy R1.
