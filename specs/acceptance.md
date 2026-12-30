# Acceptance scenarios

[Backlog and dependencies](../docs/backlog.md) · [Release checks](../docs/delivery.md) · [Fictional example](examples/README.md)

These are product examples to verify against an implementation. Passing the documentation checks alone does not pass any release. Use independent synthetic workspaces for each scenario. The names below denote invented people. A step that creates shared data includes approval unless the scenario explicitly tests a pending state.

## R1 · Build a tree together

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-101 | A signed-in new steward and an empty workspace | They enter Tariro with no date or source, confirm the preview and reopen | One stable ID appears with an avatar, unknown year and unknown source. An empty name without a placeholder fails inline. |
| AC-102 | Two private workspaces | A signed-out visitor or member of the other workspace requests a person, link, search, revision or change | No record, count, private name or mutation is exposed. The original tree stays intact. |
| AC-103 | An invitation to a named account | The intended relative accepts and a different account, repeat visit, withdrawn or expired invitation also attempts acceptance | Only the intended valid acceptance creates one membership. Revocation stops the next read and write from an existing session. |
| AC-104 | A living person with a private year, source note and steward-only link | A relative opens the tree, profile, directory, search, history and client responses | The approved display name appears. The private values and link, including their influence on counts, are absent. The last steward cannot be removed. |
| AC-105 | A relative can see Tariro | They submit Rudo as mother with a source note in one proposal | The author sees a pending receipt and the steward sees a two-operation diff. Other relatives see no new person or link. Direct publication by the contributor fails. |
| AC-106 | A submitted change | A steward requests clarification, the author revises and resubmits, then a steward declines | Each revision remains attributable. The author sees the safe reason. The shared tree is unchanged. Withdrawing a separate pending change also prevents approval. |
| AC-107 | A valid pending parent proposal | A steward confirms the relative preview and retries the same approval | Exactly one person, one link, one terminal decision and their evidence persist. Another device sees both on refresh. |
| AC-108 | A reviewer is looking at an earlier revision | A different edit lands first or two stewards decide concurrently | A stale diff cannot overwrite accepted data. Reconciliation requires review again. Only one concurrent terminal decision succeeds. |
| AC-109 | An accepted chain A → B → C | A proposal adds C → A, a self-link, a duplicate or a nonexistent endpoint, or the save fails mid-write | No partial record becomes visible. The reviewer sees a specific recovery action. Distinct people sharing a name can still be recorded. |
| AC-110 | Two people named Rudo, one with an approved alias and one outside the canvas | A relative searches by name and alias and chooses the second result | Safe context distinguishes the results. The correct stable ID opens. Returning restores the earlier focus and zoom. |
| AC-111 | A person has two parents, a sibling sharing one parent, two children and a spouse | A member collapses a branch and opens immediate family | All six relatives remain available exactly once. Inspecting the spouse link shows marriage, endpoints and permitted provenance. |
| AC-112 | A multi-generation tree with a long name and no photographs | A member expands, pans, zooms, fits and re-centres by touch and keyboard | Names remain discoverable, the focus stays evident, avatars remain stable and the synchronized list reaches the same profiles. No records change. |
| AC-113 | The reference layouts and scale fixture | A reviewer performs the [visual and speed checks](../docs/experience.md) | Recorded results meet the agreed targets. Screen reader output identifies the focus, relationship and submission state. |
| AC-114 | An accepted family with a private note | A steward corrects a name, unlinks a partner, archives and restores a person | Revisions retain who, when and why. The partner's profile survives. Private information remains private and no dangling links appear. |
| AC-115 | A steward has a valid backup and a damaged copy | They restore each, and a relative attempts export | Only the valid copy creates a new steward-only collection with identical family IDs within its own scope, evidence and visibility. No invitations transfer. The damaged copy and denied export change nothing. |
| AC-116 | A 360 × 800 phone or a 1440 × 900 desktop on a supported origin | A steward opens the installable app, registers, creates a workspace, previews, revises, confirms and reopens a profile | The manifest has standalone launch and icons. All controls are reachable, labels remain readable, and the page has no horizontal scroll. The same account sees the same record on the second device. |
| AC-117 | A registered service worker and an open private profile | The user goes offline, reloads, reconnects and signs out | A generic offline page replaces the record. No private route or input is stored in the app cache or a write queue. Retry after reconnection requires a valid session. A signed-out visit cannot recover the profile. |
| AC-118 | Pending and expired invitations and a simulated mail failure | A steward resends, withdraws and retries. A new user follows the join route through registration | Only the active replacement works. Failed delivery creates no new invitation or membership. No family details or access codes appear in refusal pages. Registration returns to acceptance. |
| AC-119 | Two stewards, one relative and an active session in a second browser | A steward changes a role, removes a member, attempts to remove or demote the final steward and later re-invites a removed member | Each next request respects the new role. A removed member loses reads and writes. The final steward remains. A new invitation restores only relative access. Repeat the invitation and privacy journey on phone and desktop. |

## R2 · Preserve family accounts

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-201 | A birth year of 1942 and an oral estimate around 1944 | A steward records both and prefers one with a reason | Both original expressions, sources and decision remain inspectable by the steward. No exact day appears. |
| AC-202 | An event between 1960 and 1963 and a separate undated account | A member browses the profile timeline | The range and unknown date remain distinct from an event lasting four years. Uncertain order is visible. |
| AC-203 | A story recorded in 2024 about Rudo and Simba moving in 1970 | A contributor proposes it and the steward approves an excerpt | Both profiles open the same story near 1970. The original attribution and recording year remain in the permitted evidence. |
| AC-204 | A pending portrait and private account | A steward approves a safe portrait and excerpt, then replaces and removes the image | A relative sees only approved content. Broken, removed and forbidden images show a stable avatar, including on the canvas. |
| AC-205 | An archive with media and multiple versions of one story | A steward restores it and separately confirms an erasure with impact preview | Recovery retains original sources and visibility. Erased private content is absent from active records and future exports. Prior backup limitations are shown. |

## R3 · Trace generations and connections

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-301 | An aunt cares for her niece and another person adopts a child from outside the family | A steward records each relationship | Care does not create parentage. Adoption records its reported context. Both birth and adoptive parents remain discoverable under the appropriate policy. |
| AC-302 | Two people remarry and a family recognizes two extended siblings | A member inspects their links | Two union periods remain distinct. The recognized link has scope and evidence without fabricated parents. |
| AC-303 | Tariro → father Farai → father Joram, and Rudo is a designated head | The member selects the three modes in turn | Father mode follows Farai and Joram. Heads mode shows Rudo. Combined mode distinguishes both kinds of evidence. A person holding both roles has two markers and one identity. |
| AC-304 | Two recorded father links with different bases and an unknown previous generation | A member switches from all bases to one | The view first branches and then narrows. Each step retains evidence. The gap stays visible without choosing a presumed father. |
| AC-305 | A → parent B → spouse C → parent D plus an alternative route | A member asks how A relates to D, then reverses direction | Ordered evidence shows each hop, alternative paths and the correct inverse terms. Excluding marriages removes routes that require them. |
| AC-306 | A cycle through marriage, a disconnected person and a restricted link | A member asks for a path with a short bound, expands the bound, then selects self or an unreachable target | The search terminates. A limit is distinguishable from same-person and no-visible-path results. Hidden records cannot bridge a route. |
| AC-307 | Parents, children, a partner, siblings, a cousin, an in-law and an unrelated island | A member opens both lists, pages through them and toggles marriage | Immediate and extended IDs are disjoint and together cover reachable people except the focus. The in-law disappears when their only route is excluded. The island never appears. |

## R4 · Use the family's own words

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-401 | The [fictional family](examples/family.json) and a blank vocabulary | A relative builds the [six routes](../docs/kinship.md) from Tariro using only the editor | Preview returns Tendai, Joram, Musa, Ben and Joe for sense 1, Simba and Tino for sense 2. Kuda, Nyasha, Kai and Tariro do not match. |
| AC-402 | A shared-parent sibling definition | The author switches from one shared parent to two and changes eligible parentage | Only enough visible shared parents qualify. The editor explains what changed. A family choosing adoptive parentage can include an adopted son. |
| AC-403 | Ben qualifies by a cousin path and Joe by explicit family recognition | The author disables each extended branch independently | Each loses only its own matches. Another family's recognition does not cross scope. No recursive unlimited expansion occurs. |
| AC-404 | A scoped exclusion for one focus and a separately sourced inclusion | A steward publishes them, changes focus and edits the definition | Exceptions apply only to their focus, category and version. Evidence remains available. A new version requires fresh review of exceptions. |
| AC-405 | Two shared parents prove a brother relationship, and a second meaning can reach the same endpoint | A member inspects a match, then changes focus | One person can have two proofs and multiple senses. Both proofs can be followed. New results are computed from the new focus. |
| AC-406 | A missing descriptor, a hidden connecting link, a recursive definition and a large expansion | The member previews each case | No inferred or hidden match appears. A recursive reference is rejected at its step. An incomplete preview reports its limit and a way to refine. |
| AC-407 | A family has two vocabularies with different terms for the same people | A steward publishes, revises and reverts one definition | All visible surfaces agree for each chosen scope. The other vocabulary and underlying facts are unchanged. Old versions can still explain earlier results. |
| AC-408 | A relative wants an unrelated category for a father's brother | They use a blank editor to choose father then brother, name it and preview from Tariro | Only Kuda matches. No change to the supplied Sekuru examples or application code is required. Removing the father's role leaves the category unmatched. |

## R5 · Separate and join families

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-501 | Two branches, an unconnected member and a designated patriarch | A steward saves a two-generation descendant view, then chooses another root, ancestor direction and manual inclusion | Only eligible generations and explicit additions appear. Membership reasons are visible. The stored people and other family remain intact. |
| AC-502 | Birth, within-family adoption, outside adoption, unknown adoption origin and informal care | A steward toggles each policy and one-hop partners | Each control changes only eligible membership. Unknown origins stay distinct. A partner's family is not pulled in by default. |
| AC-503 | Two families share one ID and two other people have the same name | The author chooses the shared ID as a join | The shared person has both memberships and one profile. A same-name pair cannot be confirmed as a shared ID. |
| AC-504 | Three families with two possible marriage joins | The author confirms one, then both exact links | A disconnected group cannot be finalized. The connected preview names both joins and preserves other eligible links separately. |
| AC-505 | A group with distinct vocabularies | An edit or filter removes its selected join and a user later ungroups it | The view indicates an incomplete group without substituting a join or leaking hidden facts. Both original families and definitions remain available. |

## R6 · Explore the full network

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-601 | One ancestor occupies two positions and one pair has multiple links | A member switches to the graph and back | The graph has one node per ID, inspectable parallel links and matching portraits. The tree retains its focus, year if available, expansion and camera. |
| AC-602 | A dense joined family with a kinship match | A member filters by type, selects an alternate route and reads the adjacency list | Only eligible edges remain. Route steps, selected joins and term proofs agree with the list. The [visual checks](../docs/experience.md) pass. |

## R7 · Compare family history

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-701 | A birth in 1980, care ending in 1990, adoption in 1990 and death in 2001 | A member visits 1979, 1989, 1990 and 2001 | The person appears only after birth, care gives way to adoption at the stated boundary and the deceased person remains marked in context. |
| AC-702 | An approximate move, an uncertain union spanning the selected cutoff and changing family heads | A member toggles uncertain items and follows a dependent join and term | Uncertainty propagates to the paths and is visible consistently across views. Only the eligible heads are marked. |
| AC-703 | A 1970 event entered in 2024 and corrected later | A member compares 1969 and 1970, opens evidence and returns | The move appears once in the historical difference. The correction stays in revision history. The previous camera and years are restored. |

## R8 · Find family places

| ID | Given | When | Then |
| --- | --- | --- | --- |
| AC-801 | A last residence in Harare, death in Johannesburg, burial in Mutare and a memorial elsewhere | A steward records each event and attempts burial for a living person | Each place retains its purpose and date. Burial requires confirmed deceased status. Residence is never inferred from another event. |
| AC-802 | Several people share coordinates and a historic locality has no coordinates | A member opens a cluster and the place list | Each permitted person is identifiable. The unknown location remains searchable without a fabricated pin. |
| AC-803 | A family has moved countries and uses its own terms | A member changes year, family, term and layer, then opens a map result | Permitted pins and list agree. The profile and tree open at the right person and year. Returning restores the map extent. |
| AC-804 | A living person's address and a restricted grave coordinate | A relative reviews the map, list, accessible labels and delivered data while a steward checks the original | The relative receives only permitted area precision. No raw location or names reach map providers. Repeat the shared contribution, recovery and visual checks across all views. |
