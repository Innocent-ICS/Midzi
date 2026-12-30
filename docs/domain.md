# Family records and queries

[Scope](specification.md) · [Kinship rules](kinship.md) · [Examples](../specs/acceptance.md)

## One record, many views

Use a directed, typed graph as the logical model. A storage engine can implement this with ordinary tables. A family tree is a projection ordered by generation. The network view is a projection that retains cross-links. A saved family is a selection over the same IDs. A change to an underlying record is visible wherever that ID occurs.

```mermaid
flowchart LR
    S[Sources and accounts] --> C[Claims and revisions]
    C --> P[People and events]
    C --> L[Typed links]
    P --> V[Permitted records for the selected time]
    L --> V
    V --> Q[Family selection and traversal]
    R[Chosen vocabulary and version] --> K[Term matches and reasons]
    Q --> K
    Q --> UI[Tree · network · directory · timeline · map]
    K --> UI
```

## Minimum meaning of records

Each record has a stable ID and workspace ID. References must resolve within that workspace. IDs survive renames, import and changes in view. Keep author and recorded time on each revision. The following is a logical contract, allowing the implementation to choose storage and indexing.

| Record | Information to preserve |
| --- | --- |
| Person | Display name or explicit placeholder, aliases, optional recorded descriptors used by rules, life status (unknown, living, deceased), chosen portrait reference. Names need not be unique. |
| Claim | Subject, property and value or referenced record, event time or effective interval, source references, status, author, recorded time, predecessor and reason for a correction. |
| Source | Kind such as oral account, document, observation or unknown, attribution if known, citation or note, collection date and visibility. May support several claims. |
| Story | Title, text, language if supplied, linked participants and places, time span, narrator, recorder, evidence and revisions. One story may appear on several profiles. |
| Link | Endpoint IDs, type and direction, basis or role where relevant, effective interval, claims and evidence. Separate links may have the same endpoints and different meanings or periods. |
| Event | Kind, participants with roles, date expression, place if known and claim references. Birth, death, residence, burial, memorial and union events have different meanings. |
| Place | Original wording, optional locality, region, country, optional coordinates, precision and visibility. Preserve historical names and unresolved locations. |
| Media | Workspace-owned asset ID, media type, description, permitted uses and provenance. An unavailable portrait must never block profile access. |
| Family | Name, selection recipe, optional designated heads with dates and evidence, explicit inclusions and exclusions. Heads and the selection root can differ. |
| Group | Named family IDs, explicit join references and chosen family vocabularies. Membership is recalculated for each view. |
| Vocabulary | Family or workspace scope, language and variant, versioned category meanings and reusable relationship definitions. See the [rule contract](kinship.md). |

### Recording and correcting knowledge

- Require only a display name or placeholder to start. Use an explicit unknown source when none is available. A new entry can be accepted for use while its source remains unknown. Surface both facts.
- Allow **accepted**, **proposed**, **disputed** and **superseded** claims. Default traversal uses accepted links. Allow inspection of alternatives with source and status. Exploring a hypothetical path must mark the entire result as conditional. Never settle a dispute by counting sources.
- Preserve competing years or parentage accounts side by side. A user can mark a preferred account with a reason. Preserve previous revisions and their sources. A date correction must not silently rewrite another narrator's story.
- Record family time separately from entry time. For example, a story told in 2024 about a move around 1970 belongs near 1970 on the family timeline. Its provenance still shows 2024.
- Correct, unlink, archive and permanently erase are distinct actions. Preview affected links, stories, portraits, joins and saved views before a removal. Archive hides a record from regular views and can be reversed. Removing one link never deletes a person. Permanent erasure requires explicit scope, removes associated private payloads from active storage and explains limits on prior backups.

### R1 implementation boundary

MID-103–104 stores a bounded proposal payload and base profile revisions as immutable revisions, with separate attributable review decisions. The linked-new shape creates the person, their profile revision and one relationship in the same transaction. Name/alias correction copies the earlier profile's other fields and records a new source and approver. The initial relationship record is undated, carries parentage role and basis separately, and uses a canonical endpoint order for partnership. Only an explicitly shared broad relationship enters a relative view; private links do participate in steward validation. Richer lifetime claims, repeated union periods and care await later releases.

### R1 correction and recovery

A reviewed full profile correction, including reverting to older values, creates a new accepted revision with a recorded reason and actor. Person archive increments a lifecycle version, hides the person and incident connections from ordinary views, and preserves the records. Unlink archives only a relationship; restoring it rechecks cycles against the non-unlinked parentage graph, including links temporarily hidden by archived people. Restoring a person never reactivates an unlinked relationship. Historical logical identities are scoped to a workspace; a private restored copy has independent physical IDs, access and operation receipts.

## Relationship semantics

| Stored link | Direction | Rules |
| --- | --- | --- |
| Parentage | Parent → child | Basis is birth, adoptive, other family-defined parentage or unspecified. Optional parent role on this link, such as father or mother. For adoption record origin within family, outside family or unknown as reported, with the relevant family if known. |
| Partnership | Symmetric | Marriage or other partnership. Store one link per union period. A spouse is reached via a marriage link. Do not infer a union from a shared child. |
| Care | Carer → cared-for person | Include fostering, guardianship and informal care. Preserve the stated context, including care by a relative. Care creates no automatic parentage or adoption. |
| Recognized relationship | As defined, symmetric only if declared | A family can explicitly record a relationship such as extended siblings with evidence and scope. It implies no shared parent. |
| Family head | Family → person | A designation, optionally time-bounded. It does not establish a path of descent. |

Check self-links, dangling endpoints, duplicate active assertions and contradictory intervals before saving. Attach corroboration to an existing assertion. Allow multiple parents, concurrent care arrangements, repeated unions and pedigree collapse. A parentage addition P → C is invalid if C already reaches P by accepted parentage, across all bases and periods. Apply the same check to a batch, import or proposed link becoming accepted. Care and union loops can be valid. Warn on implausible years and let the recorder preserve a sourced discrepancy. Never interpret a name, appearance, surname, household or partnership as proof of a role.

MID-105 adds an explicit partnership subtype. A prior unspecified partnership remains unspecified; no marriage is inferred. A shared explicitly recorded marriage can be shown as spouse/Marriage, but underlying private provenance stays restricted. Immediate relatives deduplicate by stable person ID and may carry multiple roles, including a sibling relationship inferred only from a permitted recorded shared parent.

## Queries

Every query receives workspace and access context, focus if relevant, selection, time, link policy, claim policy and optional vocabulary versions. Filter inaccessible records first. A path may use only records the viewer can see. A visible endpoint alone gives no right to disclose an intermediate person. Invalidate results when any of these inputs or underlying records change.

**Immediate family.** Take parents and children across eligible parentage, partners in scope, both directions of care when enabled, and siblings sharing at least one eligible parent. Show care roles in a separate section and show the shared parent evidence for siblings. Half or full sibling labels require enough recorded information. A user can explicitly include recognized siblings. List a person once with all qualifying roles, excluding the focus.

**Extended family.** Within the same selection and policy, traverse eligible links in both directions to exhaustion with a visited set, then subtract the focus and immediate IDs. Default to accepted parentage and current partnerships. Offer former unions, care and recognized links as explicit options. Mark routes that involve marriage. A collapsed canvas has no effect on membership. Page the directory over the full result. If interrupted, show coverage and allow continuation.

**How are A and B connected?** Search breadth-first for shortest simple paths in primitive links. Keep equal-length alternatives and allow longer routes within a visible user-adjustable bound. A sibling shorthand expands to its evidence hops. Order ties by link IDs for repeatability. Return ordered person IDs, link IDs, directions, status and evidence per route. Distinguish same person, no visible connection in scope, and limit reached. Never let the shortest path suppress a matching cultural path. Derived terms are annotations, never new edges.

**Father lines.** Follow only parent links explicitly carrying the father role. Show the basis at every step. Offer all recorded bases or a chosen subset, and make the selection visible. Branch at multiple eligible fathers. Stop at missing evidence, with a visible gap. Separately display designated patriarchs for the active family and time. Selecting a head can re-root the view without creating links.

## Family selection and explicit joins

1. Choose a root, direction (ancestors, descendants or both), generation limit or all, and allowed parentage bases and adoption origins. With both directions, union the ancestor and descendant walks from the root. A father-line filter tests the role at each step.
2. Optionally traverse care in the corresponding direction. Count one generation for each parent or care hop, bound cycles by visited ID and shortest depth. Adding partners is a one-hop expansion from the result. Do not pull in their whole family automatically.
3. Add named inclusions. Apply exclusions last. Excluded connectors must not appear as invented direct links. A disconnected inclusion is visibly separate. Show membership reasons and refresh on edits. Manual families can start from an empty recipe.
4. To group two or more families, choose a shared person ID present in both or an existing eligible relationship ID with an endpoint in each. Require a connected set of confirmed joins across the chosen families. A common name alone is insufficient. Show a preview, boundaries and join reasons. One person can carry multiple family badges.
5. Revalidate joins when data, filters, access or year change. Mark a group incomplete when a join falls out of scope. Do not substitute a different link. Ungrouping discards only the combined view. The graph may show additional eligible links distinct from the selected joins.

## Time and place

Store date precision as supplied, including exact day, year, bounded range, approximate year and unknown. Distinguish a single event with an uncertain date from a relationship with duration. Preserve the original expression. Never substitute January 1 or invent a tolerance for “about”. Record open-ended separately from unknown.

- A snapshot for year Y shows the state at the end of that year. A start in Y is included and an end in Y has already taken effect. Events within Y remain listed even when an interval ends. A range straddling the boundary is uncertain. Approximate dates without bounds and unknown dates go in a clearly marked uncertain set. Show or hide uncertain items consistently and propagate uncertainty to paths.
- Hide people known to be born later. Keep deceased people as marked context after death. Parentage need not end at death. Exclude an unstarted adoption and ended active care or union. Distinguish all recorded history from a dated view. A year comparison separates changes in the family from later corrections to evidence. Compare the two current permitted snapshots for presence, death, active links and head designations, plus current reviewed life/story occurrence dates. Distinguish established transitions from uncertain candidates; deduplicate stable occurrences. Do not equate incomplete scope membership with a life event or assert that every interval between the cutoffs is enumerated. Keep the exact reviewed source and return origin. Portable archive v6 preserves all accepted relationship timing revisions, including original wording, exact dates, sharing, attribution, timestamps, and archived links, with stable logical references and no access grants. Earlier archive formats remain supported.
- MID-801 uses distinct stable person-bound residence intervals, moves, death places, burial places and memorials. Immutable reviewed revisions store original evidence and separate shared precision. Death/burial require confirmed deceased status, with current-status suppression on later correction. Country-only shares no point; area points are explicitly supplied broad representatives (one decimal), never calculated from the private coordinates. Exact dates, original location and source remain private. Portable archive v7 preserves place logical IDs, each immutable version, prior accepted status at review, private dates and sources, original attribution and archive state. A later status correction does not erase an earlier accepted death or burial account; current shared evidence is separately suppressed. Never infer residence from a birth, death or burial location. Distinguish current, last known, historical and unknown locations. Allow multiple concurrent residences. Burial requires a recorded death or explicit deceased status. A memorial does not establish burial. Missing coordinates leave a searchable list entry. Cluster coincident places and expose member names without false offsets.
- Default living or unknown-status locations to broad areas. Require an explicit precision choice for sensitive details, including graves. Render only permitted granularity, including in lists, pins and accessible text. Keep raw family details out of third-party map requests.

## Write boundary

The [collaboration contract](collaboration.md) governs all mutations. Evaluate restrictions before selecting people or following links, including for a user-defined rule. In father-line mode show only traced ancestors. In heads mode show the family's designated heads by effective period regardless of descent. In combined mode distinguish the two roles, including when one person holds both. A separate list retains heads who are outside the selected line.


### R2 · MID-201 claims and timeline

Each life occurrence has a stable identity, a controlled event kind, one or more immutable date claims, and an append-only history of preferred-account decisions. Claims keep original wording, numeric date precision, source attribution, author and recording time. A range describes one occurrence with uncertain placement, not a duration. A preferred-account change creates a decision rather than duplicating or rewriting the claim. The profile's original R1 fields remain in their revision history; a shared preferred birth/death account takes precedence in the profile summary. The directory and tree show the same shared preferred date label rather than an outdated R1 year; private alternatives cannot change their public projection. Full historical graph queries remain later work.

Stewards review additions and selection/visibility decisions; workspace serialization, event version and person lifecycle/profile revision guard stale reviews. Relative timelines project approved event kind and normalized year-level date only. Exact dates stay private, and birth/death events are withheld for living/unknown persons even if previously shared. Raw wording, source and decisions never enter the member projection. An approximate date, range or unknown date is marked order-uncertain. Member timeline has no unapproved details. The v2 archive preserves accepted occurrences, claims and preference decisions, including archived persons; v1 remains compatible for R1-only families.

### R2 · MID-202 stories

A family story establishes one logical identity independent of the linked people. Its immutable revision carries the original narrative, narrator, source, language, time expression and separate recording year. The story has separate participant links and source-specific place references, each with original place wording; these are not a claim of current residence or a location on a map. A participant is bound to the profile revision and lifecycle version present when the account was submitted.

The current approved revision's separate steward decision publishes a family-visible title, excerpt, optional attribution and broad place wording, plus the approved occurrence's year precision and separately recorded year. Raw narratives, title, citations and precise place wording stay restricted. A story appears at the event time in each linked person's timeline, not the recording year. If any linked person is archived, no shared story projection is published until all linked people are active again. Stale proposals can be revised and their originals remain in history. The v2 portable archive preserves every revision and decision of an approved story, with participant/place references, while excluding unapproved stories.

### R2 · MID-203 portraits

Portrait assets are separate source-attributed, workspace-bound, sanitized still images. Upload accepts bounded PNG or JPEG only, decodes at most 12 megapixels, applies orientation, crops to a square up to 512 pixels, composites transparency and writes new metadata-free JPEG bytes up to 256 KiB. Original uploads are discarded. Only a current reviewed portrait decision is projected to shared avatars, including tree and lists. Removal is an append-only null decision; earlier approved assets remain in restricted history and cannot be served via their old shared URLs. Broken or forbidden media leaves the initials avatar. Stale proposals cannot replace a newer portrait. The eligible member and person are checked before every read, and image responses are private and no-store. The v2 portable archive preserves accepted historical portraits and all decisions, including removal.


### R2 · MID-204 recovery and deliberate erasure

The portable archive preserves R1 or R2 according to the data present. A checksummed v2 extension holds all accepted R2 history, including life claims and selections, linked approved story revisions and decisions, historical approved image bytes and portrait decisions, and content-free erasure receipts. It preserves logical identities and attribution labels rather than transferring memberships or accounts. Existing v1 archives remain readable, with strict version/schema matching. Validate the entire graph and media digest/format/size before an atomic restore into an independent workspace. Corrupt or over-limit data cannot produce a partial copy. Portable JSON is limited to 12 MiB and is sensitive plaintext; the checksum is integrity, not encryption.

An active steward can erase an occurrence, story or portrait only after a scoped impact review, short-lived signed confirmation, current version check and workspace lock. Story erasure removes all its private narrative and participant/place/decision references but not people. Life erasure removes claims and preferences but not independent profile fields. Portrait erasure removes bytes/attribution, clears the erased image and private reason from referring decisions, and appends removal if current. Content-free receipts preserve logical target/type and actor/time; local physical target IDs prevent retry of the old submission but are not exported. Prior backups, downloads and restored copies are outside this action. Physical storage retention and secure deletion remain operational policy, not a guarantee of the record UI.

### R3 · MID-301 relationship context

The same relationship table now supports distinct care and family-recognized links, explicit adoption origin/context, and separately identifiable union periods. A care or recognized link never becomes parentage. A steward may enrich an existing adoptive link or union via a versioned context review, preserving its original source and proposal plus the new evidence and before/after values. Distinct dated union periods can coexist; definite overlap or ambiguous same known start is refused. Unknown legacy boundaries remain uncertain and are not silently converted into dates. The default tree uses parentage and partnership with an eligible not-known-ended state; the profile shows separate historical union evidence and direct care/recognized roles. A member's hidden period cannot alter the graph. Private adoption origin, care details, recognized scope and source are not projected. An explicitly reviewed shared basis, period or independent safe description may appear. Individual unlink and restore retain all context. Until R3 archive compatibility is implemented, affected workspaces cannot emit a partial portable backup.

### R3 · MID-302 father lines and family heads

The initial workspace family has separately sourced head designations with optional years and explicitly reviewed sharing. The current tree lists all recorded periods without implying present-tense status for an unknown end; historical snapshots are R7. Stewards may archive designations without removing any person or relationship. The family-head role never establishes ancestry. Review role/basis visibility on shared parentage independently; original R1 or R3 evidence is unchanged, with each disclosure review retained in context history. Relative father-line mode tests only shared explicit father roles and separately shared bases for specific basis filters; a gap is no eligible recorded father, not a conclusion that no father exists. Combined mode marks both roles on one identity and distinguishes heads outside the traced line. Portable export is blocked until R3 records and revisions can be preserved.

### R3 · MID-303 connection paths

A read-only query within the initial workspace finds shortest simple paths first and includes bounded alternatives, with reverse direction and independently selected marriage, other partnerships, former unions, care and recognized relationship policies. Each primitive step links to actual evidence and exposes role/basis/period only when permitted. The result distinguishes unavailable, same person, exhausted visible graph and incomplete search. Scope and filter IDs are retained when returning from evidence. Search loads only reached adjacency, caps steps, path states, alternate proofs and edges; it never infers a route from a designation or private links. Cultural terms and extended selection definitions remain separate.

### R3 · MID-304 family lists

Immediate membership is direct eligible primitive links plus siblings supported by a permitted shared parent; care and recognized relationships remain distinct role labels. Full extended membership is the bounded reachable set with a visited identity, minus focus and complete immediate membership. Policy is shared with MID-303. The 80-node canvas limit never determines list membership. Alphabetic pagination preserves filters, selected perspective and actual evidence. A shortest witness carrying marriage is marked as such (not a claim that all possible routes use marriage); paths longer than the path comparison bound have a paginated recorded witness. An incomplete immediate query cannot classify the extended set; incomplete traversal gives a lower bound and adjustable coverage. No inferred cultural terms or hidden record counts.

### R3 portable recovery

V3 keeps the R1/R2 core and adds explicit extended metadata and full context/lifecycle history, direct record attribution and head designations. Logical IDs and author labels survive atomic separate-workspace restoration; physical IDs and operations are new. V1/v2 compatible families continue to use the earlier archive versions. No membership, invitation or credential is serialized. All relationship periods, archive state, metadata records, proposal references and reviewed context are validated before restore. This supersedes the provisional R3 backup gate in earlier story notes. The owner-local SQLite operational backup remains separate and retains authentication and pending data.

### R4 · MID-401 private rules and descriptor history

Reported sex is an optional, separately reviewed descriptor with append-only source/actor/visibility decisions; a missing, unknown or withheld value does not satisfy a specific test. It is not inferred from a name or parent role. A relative query first selects the latest descriptor revision, then applies its sharing permission, so an earlier shared value is not resurrected. Private author-owned term drafts describe vocabulary name, language, word, sense, eligible parentage bases and typed alternative steps. Drafts are not published claims. Evaluation expands shared-parent sibling to primitive hops, counts distinct eligible parents, preserves alternative evidence and rejects repeated persons. No scripts or inferred cultural terms. The workspace remains the family scope; further reusable definitions, recognition predicates, exceptions and version publication are subsequent stories. Accepted descriptor history now travels in archive v4.

### R4 · MID-402 reusable recipes and scoped exceptions

A private term draft supports named alternative recipes, expanded deterministically using stable draft-local IDs. Validate all definitions, recursion and expansion bounds before preview/save. Relation recognition category is a separately reviewed workspace-specific type and current revision; original private free-text label/scope cannot satisfy a typed predicate. Relative filters use the latest explicitly shared category on an otherwise eligible recorded link, not a previously shared category or another family's type. A reviewed exception stores one focus, one target, exact saved draft version, normalized rule snapshot and digest, source/reason and reviewer decision. It applies only to the matching private preview until publication; approved exclusion wins and approved inclusion is direct evidence, never a traversable relationship. New rule version requires fresh review. Accepted evidence travels in the complete v4 portable archive; pending private drafts do not.

### R4 · MID-404 immutable vocabulary editions

A workspace vocabulary has a stable identity and normalized name/language scope. Stable category identities distinguish separate senses even if the display word is identical. The reviewed publication includes the precise normalized rule snapshot, author, reviewer, review focus, selected prior approved exact-version exception references, change note, publication number and previous version. Each publication creates a new immutable edition containing one approved version per category. Old editions and individual versions remain inspectable against current shared evidence. They do not carry private historical evidence or mutate primitive graph links. A revision from a prior version uses the current category base and requires fresh review; old exceptions never transfer automatically. Selection is explicit and request-scoped across tree, directory and profile. More than the bounded traversal budget is reported as incomplete.

### R4 · Portable recovery

Version 4 preserves all accepted vocabulary evidence, including descriptor and recognition withdrawal history, approved scoped exceptions, original attribution and immutable publications/editions. Rule snapshots and their digests remain stable; focus, target and base profile references map through logical IDs to a fresh copy. Published exception associations, prior version references and edition identities stay exact. Private drafts and memberships do not transfer; approved records can be reviewed from the restored steward workspace and a fresh revision can be submitted.

### R5 · MID-501 saved family recipes

Store a stable family selection and append-only reviewed revisions, rather than storing another membership graph. Each recipe records explicit root, direction, depth, allowed bases/roles/reported origins, optional care/one-hop partner selection, manual additions/removals and sharing, plus source and attribution. Both-direction traversal is the union of separate directed walks; one initial partner hop never becomes a recursive branch. Apply exclusions last and retain only actual connecting evidence. A saved recipe is recomputed under the current graph. Shared views use relative-level permitted facts even for stewards; a specific private adoption origin works only in a steward-private selection. An unavailable root, missing explicit member or traversal bound makes the result incomplete. Portable archive v5 preserves every accepted recipe revision and logical references.

### R5 · MID-502 explicit combined family views

A stable group and append-only revision store selected stable family IDs, family versions observed during review, exact selected join references, sharing, private source and attribution. Membership is recalculated from those independently saved recipes and deduplicated by person ID. A shared ID in two family membership sets or a permitted existing relationship with an endpoint in each is eligible; similar names and merely available alternative joins are not. Require an explicitly connected family-ID graph before confirmation. The combined graph displays only actual permitted intra-family and eligible cross-family links, distinguishes selected joins and leaves all original people, links, family recipes and vocabularies intact. Current unavailable families or joins and bounded evaluation produce an incomplete view without replacement.

### R5 · MID-503 independent interpretation and archival

Each group revision optionally pins an approved immutable edition by original family ID. Evaluate the common focus only within that family’s current eligible member and edge sets; no union link may supply evidence for a scoped term. Separate labels retain family, language, edition, publication version and perspective. Ungroup appends an archived revision, leaving all original sources intact; current visibility and group lookup must select the latest revision before excluding archived or private rows.

### R5 portable recovery

Archive v5 preserves stable family selection/group identities and every accepted revision; logical IDs map roots, explicit members, exact chosen joins, reviewed family versions and pinned editions to new physical records on restore. Current evidence is revalidated after restore; historical invalidated joins are never rewritten. Archived history stays archived. No pending review or account access grants transfer.

### R6 · MID-601 identity network

The network is a second read-only projection of permitted current primitive relationships. A focus-centred hop neighbourhood is bounded independently from the tree. Saved selections/groups use their existing permitted member and edge sets, preserving exact selected joins and family-specific term editions. Parallel relationships remain distinct exact IDs, and only recorded eligible links enter the projection. Disconnected in the displayed network is not evidence of absence.

### R6 · MID-602 scope-preserving evidence

Network filters narrow the displayed safe link set without changing membership or accepted joins. Alternate simple routes are bounded and identify exact ordered edge IDs; a selected path is bound to those IDs. Published term highlights are recalculated within both the filtered displayed graph and the exact original family scope/edition, including explicit distinct shared-parent witnesses. A reviewed inclusion is not a graph hop. No visible route never implies absence outside the view.

### R7 · Reviewed relationship effective-time evidence (development)
The independent timing revision stores a relationship reference, canonical date precision (exact day, year, bounded range, approximate, unknown), original wording, optional end evidence and separate end state, source, immutable version, reviewer and sharing choice. The old relationship and original period/context are unchanged. A new account is reviewed before commit; stale relation, endpoint or timing revisions reject confirmation. The latest reviewed account is selected before visibility; relatives receive only permitted normalized year-level dates, never exact days, raw wording or source. Historical projections are the next slice. Affected workspaces cannot emit an incomplete portable archive until the new format is implemented.

### R7 · Permission-scoped historical projection (development)
One end-of-year scope caches compact permitted evidence per effective member role. The shared projection never evaluates unshared birth/death, relationship dates or role/basis; the current reviewed permitted decision takes precedence over independently visible original dates. Historical results distinguish included, excluded and uncertain people/edges/head designations. The same scoped primitive queries feed paths, selections, groups, network and published term proofs; an ended union is eligible during its known historical period, and uncertainty can remove a previously selected join without substituting another link. The bounded scan refuses completeness beyond 10,000 people and 30,000 links/heads. Current views remain on the original graph queries. URL/UI integration and portable recovery remain unfinished.
A saved family’s selected recorded membership witness carries uncertainty through predecessor links; a separate explicit inclusion can establish membership without that uncertain route. An exact group join reuses both reviewed member scopes and the chosen identity or relationship. Its timing uncertainty is labelled without replacing or silently treating the join as certain. Published term proofs use the same historical scope, include required supporting witnesses, and distinguish a wholly uncertain matching result from one with a definite route. Approved dated GETs do not alter publication history or approval digests.
Dated life timelines use the currently reviewed typed occurrence date rather than the entry date. An occurrence after the cutoff is withheld in the dated list; approximate, unknown and straddling ranges are shown as uncertain or hidden by the date control. Original currently authorized evidence remains separately inspectable, with original private accounts and corrections restricted to stewards. Dated profile connections and family terms use the same primitive graph projection, not the current all-recorded links.
