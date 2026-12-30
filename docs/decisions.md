# Decision register

[Specification](specification.md) · [Workflow](delivery.md)

A confirmed choice records the product owner's direction. A proposed default makes the specification testable and can be revised as implementation proceeds. A deferred choice is intentionally open.

## Confirmed by the product owner

| ID | Choice | Consequence |
| --- | --- | --- |
| D01 | Shared web application from the first release | R1 requires persistence across devices, private workspaces, invitations and actual contributions. |
| D02 | Relatives propose and a family steward approves | A draft never changes the shared tree. Show decisions, attribution and a recoverable conflict path. |
| D03 | Invited members see the shared tree. Sensitive details stay with stewards | Authorize the data before deriving any views, paths or counts. No branch-specific access model is required for R1. |
| D04 | Offer father lines, designated heads and a combined view | A head may be unrelated by parentage. Never infer authority or ancestry from the other role. |
| D05 | Extended siblings can be defined by family paths and explicit recognition | Allow either or both within a category. A chosen cousin path and an independently recognized relationship each need evidence. |
| D06 | Mobile-first PWA with the same journey on phones and computers | Include installability, touch, keyboard and responsive checks starting with MID-101. |

## Heritage and illustrations

**D11 · Artwork only.** The primary illustration shows a father leading his wife and children. Uncles and aunts may appear in secondary scenes. This art direction leaves the family model, lineage modes and permissions unchanged.

## Implementation decisions

| ID | Choice | Rationale |
| --- | --- | --- |
| D07 | Python 3.13 and Django 5.2 with server-rendered templates, CSS and small JavaScript modules | Use Django's forms, password authentication, database sessions, CSRF protection, migrations and transactions together. Server-rendered pages handle the first journey even without client scripting. Add interactive canvas modules as the need arises. |
| D08 | SQLite for development. PostgreSQL and a single Django service behind HTTPS for a shared deployment | Local setup needs no database daemon. Use the same ORM and migrations for shared storage, transactions and row locks. A hosting account is unnecessary for local verification. |
| D09 | Online-only family data and approvals. The service worker may cache only a fixed set of public assets and an offline page | Permission changes must apply on the next request. Avoid stale private profiles on shared devices. The browser and installed app use the same server. |
| D10 | Run Django tests alongside the existing Node checks, plus Playwright browser journeys | Check authorization and transaction semantics at the server boundary. Verify the visible experience, offline behaviour and device parity separately. |
| D12 | Invite by email with a seven-day code and a generic join page. Use Django's file email backend locally and configurable SMTP over TLS in production. | A person must hold the code and use the intended signed-in address. No family name or code travels in a link. Local development sends no external mail. |
| D13 | Invite as relative. Permit role changes only after joining and explicit confirmation by a steward. | Separates reading from managing a family. A single active steward must always remain. Rejoining after removal restores only the relative role. |
| D14 | Share an explicit set of profile fields across the directory and detail page. Limit account email visibility to the account owner and workspace stewards. | A new private field cannot appear in a relative's view just because it was added to a revision. |

| D15 | Use four bounded R1 proposal shapes: new person, linked new person, existing-person relationship and name/alias correction. Each has immutable payload revisions, ref revision numbers and attributable decisions. | Supports the two-operation contribution atomically without enabling arbitrary client-side write operations. Full profile correction, archive and recovery follow at MID-107. |
| D16 | Read the latest accepted profile revision; preserve earlier evidence and separate the submitting author from the approving steward. All approval and access mutations serialize on the workspace. | Supports stale-review refusal, reproducible diff, idempotent terminal decisions and graph-cycle validation across concurrent approvals. |
| D17 | Shared relationships require steward opt-in at approval. Only broad parent, child or partner descriptions are shared; role, basis and source remain steward-only. | Restrictive default for sensitive relationships. Broader cultural interpretation and explicitly reviewed roles follow later. |

| D18 | Record partnership type explicitly: marriage, other partnership or unspecified. Approval can share the broad relationship; source and parentage basis remain private. | Existing unspecified partnerships are not inferred to be marriages. |
| D19 | The directory sends name/alias queries as cancellable same-origin POST requests, including an ordinary-submit fallback. Tree navigation stores only bounded viewport coordinates and opaque focus IDs in the URL. | Search terms stay out of paths; no private browser cache is required to return to an earlier focus and zoom. |
| D20 | Scope every visual neighbourhood to at most 80 permitted people and 240 edges with explicit bounded-view feedback, an accessible synchronized list, and full independent immediate-family and directory access. | Large families can be navigated without sending the whole graph or treating collapse as a relationship restriction. Distinct edge tracks and crossings distinguish separate recorded relationships. |

| D21 | Record full steward corrections as immutable new revisions with a mandatory reason. Archive and unlink are reversible, review-first state changes; a person's archive hides, but does not delete, incident links. | History is preserved, stale proposals check the person's lifecycle version, and link restoration rechecks graph validity. |
| D22 | Use workspace-scoped logical IDs for people, relationships, accepted proposals and audit changes; restored copies get new physical IDs and the same logical IDs. | Identity is preserved without cross-workspace references or access inheritance. The visible identity suffix uses the logical ID. |
| D23 | Portable R1 archive is a bounded checksummed JSON format with explicit ownership/access warnings. Restore creates a separate workspace and initial steward only; attribution labels preserve evidence without recreating account grants. | No credentials, invitation codes, membership grants, sessions or unapproved submissions transfer. The checksum detects accidental damage, not authenticity or encryption. Operational backup is separately protected. |
| D24 | Retried restore confirmation reuses a restore-operation receipt. | A duplicate confirmed submission cannot create a second copy; all imported records are validated before committing the transaction. |

## Proposed defaults

| ID | Choice | Rationale and review point |
| --- | --- | --- |
| P01 | One private workspace can contain many overlapping families. A grouped view references existing records within that workspace. | Keeps shared people consistent. Review before supporting a join across separately administered collections. |
| P02 | Start with the [field policy](collaboration.md) and private-by-default new fields. Treat unknown life status like living for disclosure. | Gives R1 a testable privacy boundary. Review exact visible fields with sample profiles before real family data is used. |
| P03 | Keep accepted facts, provenance, family vocabulary and computed views separate. | Corrections, contested accounts, several vocabularies and alternate paths can coexist. Revisit if the example editor cannot explain a result. |
| P04 | Default immediate family includes siblings sharing a parent. Care has its own section. Default extended traversal follows parentage and current partners. | Direct and extended lists have a predictable boundary. Confirm wording and defaults with participating families during R3. |
| P05 | Use year-end snapshots and preserve uncertain intervals, with no invented precision. | Supports comparison even when only a year is known. Test interpretation with narrators in R2 and R7. |
| P06 | Use incremental releases in [backlog order](backlog.md). R1 uses avatars and year-only claims. Rich stories and portraits arrive in R2. | Keeps the first shared workflow small enough to validate. Reorder later releases when evidence warrants it. |
| P07 | Start with one deployable web service, server-enforced permissions and a transactional relational store. Keep the family graph a domain concept. | Reduces moving parts while enabling atomic review and backup. Evaluate measured traversal costs before introducing a second datastore. |

## Decisions to make during delivery

| When | Question | Proposed way to resolve it |
| --- | --- | --- |
| Before a shared deployment | Which SMTP relay and sending domain should deliver invitations? | Configure the deployment environment and test delivery with approved test mailboxes. |
| Before R1 with real families | Which fields are too sensitive even at broad precision, who can become a steward and how should records be retained or removed? | Review fictional examples with the owner, record the policy and verify the visibility matrix and operational recovery. |
| MID-401 | Should “sons of Sekuru 2” share the second meaning, have a distinct gloss or use another local label? | Preview the supplied second sense with two routes. Preserve the ability to split or rename it without changing any underlying link. |
| MID-801 | Which map and place-resolution approach can meet precision and language needs? | Evaluate on fictional Zimbabwean and international places. Verify what leaves the service and preserve manual entry for unresolved names. |

Append decisions with stable IDs and mark older ones superseded. Update the affected requirement, scenario, release scope and migration notes in the same change.


### R2 life-account decisions (26 December)

- Separate occurrences, immutable claims and versioned preferred-account decisions rather than replacing a birth year or treating an uncertain range as a duration. Use current life status and explicit sharing for a controlled member projection.
- Preserve existing R1 profile revisions rather than rewriting them; life timeline, profile summary, directory and tree reflect the approved preferred account; full historical graph queries are outside MID-201.
- Refuse portable R1 backups of R2 workspaces rather than silently omit accepted history. Complete archive versioning at MID-204 before enabling these changes on the owner's persistent test database.
- Stable local testing instance uses the same database, private development key and local-only outbox across releases. Development and test databases remain isolated; back up and verify before migration.

### R2 recovery and reviewed erasure (MID-204, 26 December)
- Portable v2 extension holds complete accepted R2 records, original attribution labels and normalized images, while R1-only archives remain v1. Restore validates checksum, schema, references, transitions, dates and media before atomic creation of an independent workspace. Do not import account grants.
- Scoped erasure uses explicit review and a version-bound signed confirmation, content-free receipt and replay guard. Earlier copies are outside the erasure action; physical storage retention is an operational concern. Pending/declined submissions remain outside portable exports.
- Exact R1 0006 → R2 0011 migration rehearsed with fictional credentials and family. Full 63 native and 33 browser checks passed. Stage runtime separately without the owner database, key, or private files. Owner testing upgrade awaits explicit approval; no public release.

### R3 relationship semantics (MID-301, 26 December)

- Distinguish care and explicit social recognition from parentage; maintain adoption origin privately unless a deliberately reviewed broad basis is shared. Distinct union periods retain separate identities; no fabricated chronology for legacy links.
- Add context revisions to legacy adoption and union records rather than replacing their original evidence. Do not use private period or basis in relative graph projections. Block portable exports containing extended relationships until compatible recovery is implemented.
- 71 native and nine targeted browser journeys passed against fictional data; no owner migration or hosted release.

### R3 family lines (MID-302, 26 December)

- Father line uses explicit father-role edges; member sharing is reviewed separately from parentage basis. Existing relationship evidence remains intact and disclosure history is attributable. The ordinary tree is unchanged in semantics.
- Designations are separate workspace-family records, date-aware without guessing current status, archived individually. Combined view shows distinct F and H markers and an evidence list, with no invented connection. Compact mode selector and mobile fit retain room for the graph.
- Full 76 native and nine targeted browser journeys passed, including repeat phone touch regression. Owner testing database unchanged; R3 backup gate remains.

### R3 connection proofs (MID-303, 26 December)

- Use bounded breadth-first simple paths, not model inference or hard-coded kinship terms. Keep evidence IDs and correct primitive inverse labels. Report incomplete results honestly; all filters and access checks precede traversal.
- Render ordered evidence chains with alternative cards side by side on wide screens and stacked on phones. Keep query when returning from an evidence record; compact optional filters and normalize WebKit select sizes.
- 81 native tests, nine tree/path browser journeys and six final path/line browser journeys passed. No schema change, owner data access or hosted release.

### R3 complete family lists (MID-304, 26 December)

- Separate immediate/extended sets with one graph policy and one identity per person; siblings require recorded shared parent. Reachability expands each person once, keeps shortest evidence witness, and does not treat canvas expansion as coverage. User can increase the bounded traversal limit; incomplete immediate evidence blocks extended classification.
- Paginate full set, show relationship filters and counts, use compact row actions and preserved route context. A 1,000-person fictional graph yielded exactly 999 other people in all three reference browsers. 86 native tests and 12 initial/6 final browser journeys passed.
- All R3 feature stories are locally verified; portable archive v3 and full release verification remain before any owner upgrade.

### R3 portable recovery and release (26 December)

- V3 supersedes the provisional R3 archive gate. Preserve all extended links and explicit metadata, original context revisions, archive evidence and head designations; retain R1/R2 compatibility. Validate references/complete metadata, exact history transitions, known union overlap, strict visibility and cycle checks before atomic separate-workspace restore. Attribution labels are not login identities.
- 89 native tests, exact R2 0011→R3 0015 migration and fresh-process login/recovery, all browser cases verified across a 47/48 full run and 12/12 corrected retest. The initial failure was an authenticated navigation race in the test, not a missing list member.
- Exact candidate staged; owner DB remains on its stable R1 instance until explicit approval. No shared release.

### R4 private vocabulary drafts (MID-401, 26 December)

- Keep optional reported descriptor in reviewed append-only history, distinct from names, identity inference and parent role. Relative evaluation selects latest shared value only; no hidden context in rules. Private drafts use bounded typed arrays of ordered primitive relationship steps, shared-parent count and visible basis tests; editor supports duplicate and append, not arbitrary code.
- Six reference routes match the fictional expected sets, including independent sense labels and explicit father/role distinction. Five native story cases, 94 full Django tests, six final browser journeys passed. No owner data access; descriptor history requires R4 archive compatibility before release.

### R4 reusable routes and reviewed exceptions (MID-402, 26 December)

- Named alternatives expand with memoization and explicit cycle/hop/proof limits; root routes can be disabled independently. Review a stable workspace recognition category separately from the private original term/scope, with current-revision sharing.
- Requested exception is bound to exact saved rule version and selected focus/target, reviewer sees the authored rule snapshot and permitted target preview, and exclusion wins. Approval remains private until published category workflow.
- Full 98 native tests and nine final vocabulary browser journeys passed. Owner data untouched, R4 portable recovery pending.

### R4 preview comparisons and proof explanation (MID-403, 26 December)

- Distinct proof routes retain ordered graph evidence, permitted satisfied tests and shared-parent witnesses. Compare only owner-authored drafts in the same workspace/vocabulary/language; each evaluation has independent bounds and exact-version exception policy.
- Saved version comparison uses saved focus and current permitted graph, not a historical graph snapshot. With incomplete or unavailable evidence, suppress definitive added/lost and expected-check verdicts. Missing and unshared evidence remain indistinguishable.
- 103 native tests, nine kinship examples, 12 final vocabulary browser journeys passed. No migration, owner data or deployment.

### R4 reviewed vocabulary publication (MID-404, 26 December)

- Shared review always uses the relative projection; a pending immutable snapshot may become a numbered published category version only when review input, graph projection, exact exception selection and base version are current. New vocabulary editions pin all active category versions; revising or reverting creates new records.
- Tree, profile and directory use one edition/focus contract, with bounded aggregate evaluation and explicit incompleteness. No prior term exception transfers without fresh reviewed draft-version approval.
- 108 native tests, all 63 full browser journeys and nine kinship examples passed. Migration 0018 additive; R4 portable recovery remains a release gate. Owner database unchanged.

### R4 portable recovery and staging (26 December)

- Version 4 preserves all accepted term evidence and immutable edition transitions, including reviewed but unpublished exceptions and original attribution. New workspace restore leaves account grants and drafts behind, respects current shared permissions and keeps logical evidence stable.
- 111 native tests, nine kinship examples, exact R3→R4 backup/upgrade/restart and earlier-version checks, 18 targeted and 66/66 full browser journeys passed. Final independent 162-file source snapshot verified with migration 0018; owner remains on stable testing build until approval.

### R5 saved family selection (MID-501, 26 December)

- Save reviewed attributed recipes as immutable revisions, never cloned people/links; root selection is independent of head designation. Bound directed walks, explicit policy and one-hop partners, append manual memberships and apply exclusions last.
- Shared views use relative evidence even for the steward, private adoption origin is a private-selection filter only. Preserve selection across tree/directory/profile and limit term proof to current selected eligible members and links. Scope membership changes with records, never substitutes an excluded connector.
- 117 native tests, 27 targeted browser regressions and three final selection journeys verified locally. R5 portable archive gate remains, owner stable instance unchanged.

### R5 exact family joins (MID-502, 26 December)

- The review graph connects stable family IDs only through explicitly selected eligible shared person or recorded relationship IDs. Same-name people remain separate. Record current family versions and exact reviewed joins; show additional eligible cross-family links separately. Dynamic evaluation never silently repairs a lost join.
- Combined tree placement honors actual parentage, not incompatible family recipe-relative generations. One identity has multiple family badges. Shared group requires shared families and shared-only evidence, and private source stays steward-only.
- 122 native tests, 30 targeted browser cases and final three group journeys passed; older portable backup remains gated on R5 recovery. Owner instance untouched.

### R5 pinned vocabularies and ungroup (MID-503, 26 December)

- Pin an optional exact published edition per family, not per union. Each family uses current eligible people/links and a common explicit focus; no term labels where focus is outside the family. Preserve separate meanings and group-scoped proof provenance; withhold incomplete and displaced private evidence.
- Ungroup is a review-first append-only archival revision, no old active shared fallback or mutation of the original family. Stewards retain archival review history.
- All 126 native tests, nine kinship examples, 27 targeted and final six group browser journeys passed. Additive migration 0021. Complete portable R5 recovery remains the release gate.

### R5 portable recovery and staging (26 December)

- Preserve all accepted selection and combined-view identities and attributed revisions using canonical logical references. Pin edition choices; an unavailable historical join stays unavailable. Archived views remain archived. New copy has only the restoring account, no transferred access grants.
- Verified exact pre-upgrade SQLite recovery R4 0018→R5 0021, old credentials and records, 128 native tests, nine kinship examples and 75/75 full browser journeys. Independent 193-file snapshot matches verified runtime; owner data unchanged pending approval.

### R6 interactive network (MID-601, 26 December)

- A bounded hop projection uses one exact person identity and all eligible recorded link IDs, including separately inspectable parallel relationships. Radial layout preserves continuity with matching avatars; the original tree camera/focus/depth/mode remain independent. Obstacle routing is bounded and reports unresolved dense tracks with exact list fallback.
- 131 native tests, nine kinship examples, 18 targeted browser journeys and final three network journeys passed. No schema change; owner stable R5 remains untouched.

### R6 connection filters, routes, term evidence and stage (26 December)

- Link filters narrow the already authorized visible graph. Route selection binds exact ordered IDs; compare bounded alternatives without a silent substitute. Term proofs are recomputed in the intersection of original scope and filtered graph, with required exact distinct-parent witness links and explicit direct inclusion. Selected join stays gold; route and witness evidence use separate cues.
- 136 native and nine kinship cases, 80/81 cumulative browser first pass plus 15/15 final affected retests (one invitation test URL-capture race fixed); all 81 journeys verified across runs. Final 199-path source snapshot verified fresh SQLite schema 0021, no schema change. Owner R5 unchanged.

### R7 date algebra and timing evidence (MID-701, 26 December)
- Use a three-state end-of-year policy with no invented time for uncertain evidence. Parentage persists after death; a known end in the selected year has taken effect.
- Separate reviewed effective relationship timing revisions from original relationship context. Exact days and original accounts stay with stewards; shared data is normalized to year-level precision. Old revisions preserved. Migration 0022 in development only; portable archive gate protects accepted timing history until expanded recovery is ready.
- 149 native, nine kinship, three targeted responsive browser journeys passed; full view integration pending. Owner upgraded independently to exact R6 with unchanged schema and all existing database table contents verified against a fresh backup.

### R7 historical graph projection (MID-701, 26 December)
- Request-local temporal scope, permission-filtered compact evidence scan, bounded at 10,000 people and 30,000 links/heads. Reuse per effective role; no cross-request cache, no mutations.
- Apply date eligibility before graph operations, and retain uncertainty on chosen edges and proofs. No silent replacement for excluded exact joins. 157 native tests, nine kinship cases, prior migration/recovery and 1,000-person/1,500-link bounded query check passed. Controls and full browser verification pending.

### R7 comparison and portable recovery (MID-702, 26 December)
- Pair current authorized end-of-year snapshots. Show definite and uncertain transitions separately, with current life/story occurrence identity and evidence links rather than correction time. Scope comes from selected families at either cutoff; no false removal for missing membership or guessed date. Keep original tree/network camera independent of comparison years.
- Archive v6 carries immutable reviewed timing revisions through logical relationship identities, strict canonical date and interval validation, every version and original attribution. New physical IDs/operations on restore; no memberships, invitations or credentials copied. Prior archive versions supported.
- 172 native pre-recovery tests, nine kinship examples, targeted 7 native archive/timing tests, 6 comparison and 3 final recovery browser journeys passed; exact synthetic prior schema migration, all prior rows, login and v6 restore/restart verified. Final full regression and immutable staging remain.

- Final R7 release gate: 174 native, nine kinship, 102/102 browser journeys passed; exact immutable source staging with fresh disposable migration 0022, check and SQLite integrity. Owner R6 remains active pending approval.

### R8 place policy (MID-801, 26 December)
- Separate typed occurrences and residence intervals. Exact original evidence and explicitly reviewed country or area labels have distinct fields. Only independently confirmed coarse area coordinates can be shared; no automatic rounding or geocoding of private coordinates, no third-party location services. Death/burial require recorded deceased status. Additive 0023 in development only; new records require portable archive v7 before staging. Three policy tests and two prior recovery tests passed. Review, scoped projection and UI pending.

- MID-801 AC-801 verified locally with 180 native, nine kinship and six targeted browser journeys across two runs. Place review, distinct residence status, precision, current visibility and archival history passed; R8 remains gated by map/list, privacy and full portable recovery.

- MID-802 AC-802/803 verified locally: 183 native, nine kinship, 9/9 final affected browser journeys; shared map uses only explicit broad locations, exact coincident clusters, map extent and independent tree camera. Local cartography unavailable; accurate labelled grid, no geocoding or external traffic. MID-803/privacy, portable recovery and staging remain.

### R8 privacy and complete portable recovery (MID-803, 26 December)
- Shared map/list/profile/source projection excludes raw fields and revalidates the stored coarse public point without rounding. Wrong or precise stored values remain unmapped. Relative revoked/outside denial and correction privacy tested.
- Portable v7 validates all reviewed place versions and prior deceased status at review, retains archival evidence, actor labels and private source, restores fresh physical identities/operations and only restoring steward membership. Exact R7→R8 and cumulative R6→R8 synthetic upgrade preserved prior rows and login, tested previous archive sections and fresh-process reopening. Three v7 browser recovery journeys passed, no provider requests. Cumulative regression running.

- R8 final full regression: 188 native, nine kinship, 111/111 browser journeys, both synthetic migration paths and exact staged source verified. All eight planned releases locally verified. Owner data untouched pending separate approval. Detailed offline basemap remains a documented visual enhancement.
