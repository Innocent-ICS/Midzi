# Delivery backlog

[Requirements](specification.md) · [Acceptance scenarios](../specs/acceptance.md) · [Workflow](delivery.md) · [First release plan](../specs/001-first-tree/plan.md)

Read top to bottom for proposed release priority. R1 is the smallest shared product. Every later release adds an independently demonstrable user outcome to the previous one. All eight releases form the requested baseline. A story is a unit of work within a release. Dependencies identify specific prerequisites, in addition to the previous release's exit check. [MID-101 verification evidence](../specs/001-first-tree/MID-101.md) records the first implemented story. R1 is in progress.

**Ready** means specified and unblocked. **Planned** awaits dependencies or detailed planning. **Active** means in progress. **Verified** requires evidence. **Shipped** requires release notes and a deployed, recoverable increment. The [scenarios](../specs/acceptance.md) define the acceptance IDs. Every release also reruns applicable cross-release checks.

## R1 · Build a tree together

**Ship when** a steward and an invited relative on different devices can build, correct, find and recover a small shared tree. Sensitive data stays private through the entire journey. [Detailed scope](../specs/001-first-tree/spec.md)

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-101 | Verified | Register or sign in, create a private workspace, confirm and reopen a first profile in a mobile-first PWA | FR-01, FR-17, NFR-01, NFR-05 | — | AC-101, AC-102, AC-116, AC-117 |
| MID-102 | Verified | Invite a relative, control access, revoke membership and show the member-safe profile | FR-17, NFR-01, NFR-05 | MID-101 | AC-103, AC-104, AC-118, AC-119 |
| MID-103 | Verified | Submit a new person, correction or linked parent, child or partner with attribution and pending status | FR-01, FR-17 | MID-102 | AC-105, AC-106 |
| MID-104 | Verified | Review changes, handle conflicts and publish approved records atomically | FR-17, NFR-01, NFR-02 | MID-103 | AC-107, AC-108, AC-109 |
| MID-105 | Verified | Find namesakes, inspect a connection and move between a profile and immediate family | FR-05, FR-09, FR-10 | MID-104 | AC-110, AC-111 |
| MID-106 | Verified | Navigate a responsive tree using stable avatars and a synchronized list | FR-09, FR-14, FR-15, FR-16, NFR-03, NFR-04 | MID-105 | AC-112, AC-113 |
| MID-107 | Verified | Correct or archive a record, export a private archive and verify recovery | FR-01, NFR-01, NFR-02 | MID-104 | AC-114, AC-115 |

## R2 · Preserve family accounts

**Ship when** two accounts of one life remain attributable and searchable, with their original wording, uncertain years and approved portrait.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-201 | Verified | Record life events, uncertain dates and competing sourced claims | FR-01, FR-07 | MID-104 | AC-201, AC-202 |
| MID-202 | Verified | Propose and review stories linked to several people and places | FR-01, FR-10, FR-17 | MID-201 | AC-203 |
| MID-203 | Verified | Review, replace and remove portraits and share safe story excerpts | FR-14, FR-16, NFR-01 | MID-202, MID-106 | AC-204 |
| MID-204 | Verified | Preserve sources and media through recovery and support explicit erasure | NFR-01, NFR-02 | MID-203, MID-107 | AC-205 |

## R3 · Trace generations and connections

**Ship when** a member can distinguish who raised a person, who is recorded as a father and who led a family, then explain a route to a relative by marriage.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-301 | Verified | Record adoption origin, care, repeated unions and explicit family-recognized relationships | FR-01, FR-05, FR-11 | MID-201 | AC-301, AC-302 |
| MID-302 | Verified | Designate heads for the initial family and switch between father lines, heads and both | FR-02, FR-09 | MID-301 | AC-303, AC-304 |
| MID-303 | Verified | Ask how two people connect, reverse the route and compare alternate paths | FR-04, FR-09 | MID-301, MID-106 | AC-305, AC-306 |
| MID-304 | Verified | Browse complete immediate and extended lists with link filters and explanations | FR-05, FR-06, FR-10 | MID-303 | AC-307 |

## R4 · Use the family's own words

**Ship when** a relative can build the six example routes without code, a steward can review the effects, and another member can inspect why each person matches.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-401 | Verified | Compose named paths, filters and alternatives in a family vocabulary | FR-03, FR-16 | MID-303 | AC-401, AC-402, AC-408 |
| MID-402 | Verified | Combine reusable extended-sibling paths, recognized links and scoped exceptions | FR-03, FR-11 | MID-401 | AC-403, AC-404 |
| MID-403 | Verified | Preview from any focus, explain matches and handle limits or missing evidence | FR-03, FR-04, NFR-01 | MID-402 | AC-405, AC-406 |
| MID-404 | Verified | Review, version, apply and revert terms in tree, profile and directory | FR-03, FR-09, FR-17 | MID-403 | AC-407 |

## R5 · Separate and join families

**Ship when** a member can isolate two branches and display them together through a named person or selected relationship without copying any records.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-501 | Verified | Save selections by patriarch, other root, direction, depth, role, adoption, care or manual membership | FR-02, FR-11 | MID-302, MID-304 | AC-501, AC-502 |
| MID-502 | Verified | Confirm and label shared-person or relationship joins for two or more families | FR-09, FR-12 | MID-501 | AC-503, AC-504 |
| MID-503 | Verified | Revalidate groups, preserve distinct vocabularies and ungroup safely | FR-03, FR-11, FR-12 | MID-502, MID-404 | AC-505 |

## R6 · Explore the full network

**Ship when** a cross-family route that is difficult to read in a generational layout can be inspected in the network and followed back to the same people in the tree.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-601 | Verified | Switch from a tree to a graph with one node per identity and inspect parallel links | FR-09, FR-13, FR-14, FR-15 | MID-502, MID-106 | AC-601 |
| MID-602 | Verified | Highlight routes, joins and term evidence with an accessible adjacency list | FR-03, FR-04, FR-13, FR-16, NFR-03, NFR-04 | MID-601, MID-503 | AC-602 |

## R7 · Compare family history

**Ship when** changing the year and comparing two years explains which people and relationships changed, including what is uncertain.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-701 | Verified | Use dated snapshots across people, relationships, heads, groups and terms | FR-02, FR-03, FR-07, FR-12 | MID-503, MID-602 | AC-701, AC-702 |
| MID-702 | Verified | Compare years, follow an event to its sources and preserve tree position | FR-01, FR-07, FR-09 | MID-701 | AC-703 |

## R8 · Find family places

**Ship when** a member can locate residences across countries, distinguish burial from last residence and inspect the permitted history without disclosing restricted coordinates.

| Story | State | Deliverable | Requirements | Depends on | Acceptance |
| --- | --- | --- | --- | --- | --- |
| MID-801 | Verified | Record movements, uncertain places, death, burial and memorial events separately | FR-01, FR-08 | MID-701 | AC-801 |
| MID-802 | Verified | Explore a global map and list with time, family and term filters and a return to the tree | FR-03, FR-07, FR-08, FR-09, NFR-03 | MID-801, MID-702 | AC-802, AC-803 |
| MID-803 | Verified | Enforce location precision on every surface and verify the full shared journey | FR-08, FR-16, NFR-01, NFR-04 | MID-802 | AC-804 |
