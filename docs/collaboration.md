# Collaboration and privacy

[Product scope](specification.md) · [Record semantics](domain.md) · [First release](../specs/001-first-tree/spec.md)

Midzi starts as an invite-only web application. Membership belongs to a workspace. Viewing a family, appearing in the tree, being a patriarch or knowing a profile URL does not confer membership. The defaults below give concrete boundaries to the owner's choice of a shared tree with sensitive information reserved for stewards.

## Who can do what

| Operation in this workspace | Visitor, pending invite or revoked member | Invited relative | Steward |
| --- | --- | --- | --- |
| Read shared profiles, links and views | No | Yes | Yes |
| Read sensitive facts, source originals and private revisions | No | No | Yes |
| Draft and submit a contribution | No | Yes | Yes |
| See submission status | No | Own only, safe summary | All |
| Change the accepted tree | No | Propose only | Review and approve, including own recorded edits |
| Change vocabulary, families or joins | No | Propose, preview permitted data | Approve and publish |
| Invite, revoke, manage roles, review private history, back up or restore | No | No | Yes |

Anyone may start their own private workspace after signing in. Its creator becomes its first steward. Prevent removal or demotion of the last active steward. Start with one active role per membership. A role or membership change takes effect on the next request, including open sessions, downloads and live updates. Recheck pending work on any change of rights.

An invitation has a workspace, intended recipient, role, issuing steward, expiry and state. A relative invitation is the default. Accept only for the intended signed-in account, once, before expiry or withdrawal. Allow reissue, invalidate the old invitation and avoid exposing family names or membership in refusal messages. Show pending, accepted, expired and withdrawn states. A revoked relative's earlier approved contributions keep their attribution. Hold pending submissions for explicit steward review.

### Invitation lifecycle in MID-102

Stewards invite relatives by normalized email address. A seven-day code is sent to the mailbox with a generic join link. Require both the single-use code and a matching signed-in account. A pending invitation alone confers no access. Keep invitation history and membership status separate. An accepted invitation stays accepted after access ends.

New invitations always grant relative access. Reissuing a pending invitation withdraws it. Reissuing after expiry keeps the expired history. A delivery failure leaves the prior state intact. Existing members cannot be invited again. Confirm promotion, demotion and removal, and recheck the steward and target in the same transaction. The last active steward must remain. Revocation changes membership only in this workspace.

## What is shared

Publish only reviewed fields. The initial policy is deliberately small. New field types start private until assigned a disclosure rule.

| Audience | Proposed defaults |
| --- | --- |
| Shared after approval | Display name or placeholder, approved aliases, life status, year-only dates for deceased people, broad accepted relationships and roles, reviewed excerpts and portraits. |
| Steward only | Living or unknown-status birth years, exact dates, private names and notes, raw accounts and citations, contributor contact details, unapproved media, addresses and precise locations including graves, adoption origin, private relationship details, disputes and audit history. |
| Contributor only plus stewards | Submission ID, state, safe summary, submitted time and reviewer response intended for the contributor. Keep internal review notes separate. |

Later releases may add separate, explicitly reviewed shared facts for a parentage basis, a descriptor used in a rule, a historical event or a broad place. These are private by default. A location shared at country precision must never include a more precise point. The fictional kinship examples assume the fields in the fixture have all been approved for that audience.

A sensitive field has no “share anyway” switch. To share part of a source, create a separate, reviewed excerpt. For sensitive links, the steward chooses whether even a broad relationship can be shared. If shared, expose only its permitted description, such as “parent”. A private link contributes no connectivity to a relative's view. Show a steward how the tree will appear to relatives before publishing. Show only permitted evidence in explanations. A visible fact can say “Source details unavailable” without implying how many records were withheld.

Apply this policy before deriving counts, autosuggestions, layout, paths, father lines, terms, timeline, map, thumbnails or accessibility text. A hidden adoption basis cannot satisfy a visible adoption filter. A restricted descriptor cannot produce a revealing category. An ineligible starting ID gets the same empty response as a missing ID. Do not send private data to the client for it to hide. Keep raw inputs out of URLs, application logs, third-party services and invitation messages. Clear cached data on sign-out or loss of membership.

## From contribution to accepted fact

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Pending: Submit change set
    Pending --> Withdrawn: Author withdraws
    Pending --> Returned: Steward asks for changes
    Returned --> Pending: Revise and resubmit
    Pending --> Stale: A referenced revision changed
    Stale --> Pending: Reconcile and resubmit
    Pending --> Declined: Steward gives a reason
    Pending --> Approved: Steward confirms a valid diff
```

1. Group related operations, such as a new parent and the link to a child, into one change set. Store workspace, author, base revisions, intended operations and evidence. Temporary IDs work within the set. Submission never changes the accepted tree.
2. The steward sees the before and after values, sources, potential duplicates, downstream impacts and the relative-view preview. Return for clarification or decline with a safe reason. A revised submission keeps prior revisions. A steward's own change uses an explicit review and publish step with the same checks.
3. At approval recheck membership, authority, referenced revisions, privacy and the entire resulting graph. A stale submission needs reconciliation and fresh review. If two stewards act concurrently only one terminal decision can succeed. A retry cannot duplicate a person or link.
4. Save all changes, revision history, decision and audit entry in one transaction. Invalidate affected projections. On failure publish nothing and leave a recoverable submission. Notify the author in the app without leaking private content. Approved records are visible on the next successful refresh.
5. Record actor, time, decision, affected IDs and superseded revisions. Corrections go through the same review history. Workflow status is distinct from historical certainty. A steward can approve the recording of a disputed story without accepting its assertions as true.

## Recovery boundary

An explicit, steward-only backup contains a version, workspace identity, timestamp, record IDs, accepted and disputed data, sources, revision history, visibility settings and media when supported. It is sensitive. Exclude credentials, live invitations, sessions and membership grants. Keep unreviewed drafts and submissions out of the portable family archive and identify this exclusion before export.

The R1 JSON archive is private plaintext: it is explicitly downloaded only by a steward and includes historical attribution labels, potentially including private contact addresses. It excludes account credentials, access grants and pending/unapproved proposals. File checksum is for accidental corruption; it does not authenticate or encrypt the file. Store it securely. The validated portable restore preserves logical identities and approved history while assigning new physical IDs. Retrying the same confirmed restore cannot create another copy.

For the first release restore into a new private workspace with the restoring steward only. Validate the entire format, versions, IDs, references, permissions and graph before committing. Report inconsistencies without partial import. Keep the source workspace intact and require fresh invitations. A portable archive complements operational recovery of pending work. Test both on synthetic data before release.


### MID-201 life account reviews

Life accounts are steward-only to create in MID-201. A new claim and preference require a separate explicit review, but earlier accounts and reasons remain unchanged. Choose an existing account to revise the preferred value or sharing choice without rewriting evidence. Raw wording, exact days, sources and the history of decisions stay steward-only. The family sees only the approved type and broad year precision, with birth/death withheld unless the current person status is deceased. No member-visible count discloses withheld alternatives. MID-204 adds complete accepted R2 portable exports. The owner testing instance remains on R1 until an authorized upgrade.

### MID-202 story proposals

Relatives submit a story with one or more existing authorized people. A steward sees the original evidence and explicitly approves a separate excerpt; pending receipts share only status. The same reviewed story becomes available through each linked profile and the family story directory. Member reads never select raw content, narrator or private places. Archiving any related person suppresses the shared story across all member views; stewards can continue inspecting its evidence. A changed participant profile blocks approval until a new proposal revision is reviewed. Retrying approval is idempotent. Prior raw revisions and decisions are preserved.

### MID-203 portrait workflow

Active members may submit portraits; only stewards can inspect the prepared private image and source before approval. Contributors see a safe receipt. Review approves the exact sanitized image under the workspace lock and current portrait/person lifecycle version. Pending, declined, replaced, archived and removed media never appear through shared image routes. Every image read rechecks membership and current visibility. Removing a portrait does not erase recorded evidence; explicit erasure is MID-204. No external image service is used.


### MID-204 stewardship of recovery and erasure

Stewards may download complete supported accepted records in a private v1/v2 archive; no live account, invitation, session, membership or unapproved contribution is transferred. Integrity and strict validation precede restoration into a new private workspace for the restoring steward. An erasure review is not normal archival: the steward confirms the exact impact, explicitly types ERASE, and commits under a current signed review. It removes active content, retains a content-free receipt, and future portable exports omit erased payloads. Previously downloaded or separately restored copies cannot be recalled. Review and backup interfaces are not available to relatives.

### MID-301 relationship review

Stewards explicitly record or enrich an existing relationship. Review is scoped to two active endpoints, their revision/lifecycle versions, the current relationship version when amending, and repeat/cycle/period checks. Raw context and additional evidence stay private. Sharing a broad edge does not share its adoption origin, source, recognized term/scope or care type. Optional separately reviewed basis, period and safe description enter the permitted projection only. A private period never determines member-visible former status or graph membership. All changes and source history remain attributable.

### Publication of family terminology

The author deliberately submits an exact draft version, change note and selected already reviewed exceptions. Pending rules are visible only to the author and stewards. The shared review and all published term queries use relative-level permissions even for stewards. Approval verifies the author still has access, the draft/base revision and reviewed exception selection are current, and the shared preview has not changed since the reviewer saw it. Publication records the immutable version and a pinned vocabulary edition; it never alters family graph facts. Sources/reasons underlying exceptions stay private. Approved historical versions remain subject to current membership and visibility.

### Review of saved family scope

Stewards review the exact current member preview and evidence before saving a named family selection revision; no person or relationship is created by the recipe. The review is bound to the latest selection revision, current authorized graph and selected root/head. Sharing is explicit and private by default. A relative can see only the latest shared selection and its permitted derived membership, not its private review reason or private adoption-origin evidence. No earlier shared revision is resurrected after a private revision. Scoped vocabulary labels and proof views use permitted selected people and links; an out-of-scope connector cannot satisfy a scoped rule.

### Exact combined-family joins

Stewards explicitly review chosen family identities, current recipe versions, current permitted candidate links and the connected set of exact selected joins before saving the group revision. Sharing requires every selected family to be shared and uses relative-level evidence for the group even when the steward views it. No hidden family name, person or relationship is disclosed if a selection becomes unavailable. Private groups are steward-only; all review sources remain private. A newer group version replaces the current view only, not any source family or vocabulary.

For MID-503, edition selection is part of the reviewed group revision. Group-scoped term explanations revalidate exact group/family/edition references and use only currently permitted original-family evidence. Ungroup is steward-only, review-first, version-bound and idempotent; an archived latest revision is unavailable to relatives regardless of older shared history. No original records or source vocabulary are deleted.

R5 private archive v5 restores every accepted saved family and combined-view revision to a separate steward-only workspace. Archived combined views remain archived, private sources are kept, and current sharing restrictions are recalculated. No previous role or invitation is granted.

Network views are read-only and use the same permitted person/relationship projection as connection searches, or the exact authorized saved family/group scope. No hidden link is introduced for a connection; parallel and selected-join identifiers are presented only when permitted.

Network filters and route/proof requests are read-only, applied to the already authorized displayed edge and identity set. Term proof requests additionally verify the exact active edition and original family scope, and recompute witness conditions in the filtered visible graph. A query parameter cannot authorize another family's proof or disclose a hidden relationship.

R7 private archive v6 preserves every reviewed effective relationship date account, including uncertain precision, private source wording, previous decisions and archived links. Restore remaps logical identities to a new private copy without access grants or credentials.

R8 place precision is applied at the shared projection before map/list/counts/search/detail, even in a steward's shared map. Private originals and exact coordinates stay in private steward review; country has no point, and area uses a separate explicitly confirmed coarse point. Invalid stored public precision fails closed to unmapped. v7 preserves complete accepted place history, including corrections and archived records, without copying access grants.
