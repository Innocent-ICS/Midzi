# Midzi

Midzi is a mobile-first progressive web app for families to record people and stories, trace relationships and explore how families change across generations. Invited relatives propose contributions. A family steward approves what enters the shared tree and protects sensitive information.

**Current state** · [MID-101](specs/001-first-tree/MID-101.md), [MID-102](specs/001-first-tree/MID-102.md) and [MID-103–104](specs/001-first-tree/MID-103-104.md) verified locally. Private workspaces, invitations, relative-safe profiles, attributable family contributions and steward approval work. [MID-105–106](specs/001-first-tree/MID-105-106.md) add searchable people, immediate-family evidence and the interactive responsive tree. [MID-107](specs/001-first-tree/MID-107.md) adds review-first corrections, reversible archive/unlinking, private backup and restore. All seven R1 stories are verified locally; [shared-release gates](specs/001-first-tree/release-readiness.md) remain, and R1 has not been deployed.

## Try Midzi

Use Node.js 22+, npm, uv and Python 3.13.

```sh
npm ci
uv sync --locked
npm run dev
```

Open [the isolated development build](http://127.0.0.1:8002/) and choose **Create an account**. Use fictional information. The owner’s stable test instance uses port 8000 and preserves existing accounts; run `npm run owner` to restart the last verified build without migrating. See [running, installing and testing Midzi](docs/running.md) for the walkthrough and HTTPS deployment target.

## Start here

| If you want to… | Read |
| --- | --- |
| Review what the app will do | [Product specification](docs/specification.md) and [decision register](docs/decisions.md) |
| Understand who can see and change records | [Collaboration and privacy](docs/collaboration.md) |
| Understand people, provenance, adoption, family groups and time | [Family records and queries](docs/domain.md) |
| Try the example relationship definitions | [Kinship contract](docs/kinship.md) and [fictional family](specs/examples/README.md) |
| Review tree, network, timeline and map behaviour | [Visual and interaction specification](docs/experience.md) |
| See delivery order and testable outcomes | [Backlog](docs/backlog.md) and [acceptance scenarios](specs/acceptance.md) |
| Continue implementation | [First release](specs/001-first-tree/spec.md), [task sequence](specs/001-first-tree/plan.md) and [delivery workflow](docs/delivery.md) |

## First shippable increment

**R1 · Build a tree together.** A steward creates a private tree. An invited relative on another device proposes a missing parent with a source. The steward reviews the relationship, keeps sensitive details private and publishes the approved change. Both can find the new person on a dynamic canvas and in a list. The steward can correct and recover the records.

[MID-201](specs/002-family-accounts/MID-201.md) is verified in the development build; competing date claims are preserved with a reviewed preferred date across shared views. [MID-202](specs/002-family-accounts/MID-202.md) is also verified locally: one reviewed story can appear at the event time in several profiles. [MID-203](specs/002-family-accounts/MID-203.md) is verified locally: reviewed sanitized portraits, replacements, removals and stable fallbacks. [MID-204](specs/002-family-accounts/MID-204.md) is verified: complete private R2 archive/recovery and reviewed erasure. All four R2 stories are locally verified; the owner testing upgrade is pending confirmation. [MID-301](specs/003-connections/MID-301.md) is verified locally: distinct adoption, care, union periods and recognized relationships with reviewed visibility. [MID-302](specs/003-connections/MID-302.md) is verified locally: explicit father lines, independent family-head designations and combined view. [MID-303](specs/003-connections/MID-303.md) is verified locally: ordered connection routes, inverse evidence and explicit search limits. [MID-304](specs/003-connections/MID-304.md) is verified locally: complete paginated immediate and extended lists with shared link policy and explanations. [R3 portable archive and release verification](specs/003-connections/release-recovery.md) is locally verified and staged, pending owner upgrade. [MID-401](specs/004-vocabulary/MID-401.md) is locally verified: private visual term drafts, reviewed descriptors, ordered route alternatives and bounded evidence previews. [MID-402](specs/004-vocabulary/MID-402.md) is verified locally: reusable named paths, typed recognition and reviewed scoped exceptions. [MID-403](specs/004-vocabulary/MID-403.md) is locally verified: inspect distinct permitted evidence routes, compare private senses and saved focus, check expected matches and exclusions, and report incomplete previews. [MID-404](specs/004-vocabulary/MID-404.md) is locally verified: explicit shared review, immutable versions and vocabulary editions, consistent pinned labels, and reviewed reversion. [R4 portable recovery and final release verification](specs/004-vocabulary/release-recovery.md) are locally verified and staged; owner upgrade awaits explicit approval. [MID-501](specs/005-families/MID-501.md) is locally verified: named review-first family selections with explicit membership and scoped tree/proofs. [MID-502](specs/005-families/MID-502.md) is locally verified: explicit connected family groups with preserved identities and join evidence. [MID-503](specs/005-families/MID-503.md) adds independently pinned family vocabulary editions, scoped term explanations and reviewed ungrouping. [R5 portable archive and release recovery](specs/005-families/release-recovery.md) is locally verified and staged: all reviewed family recipes, joins, editions and archived groups recover successfully. [MID-601](specs/006-network/MID-601.md) introduces the interactive identity network and exact parallel relationships. [MID-602](specs/006-network/MID-602.md) adds filtered exact routes, adjacency and scoped term evidence. R6 is locally verified and staged; release receipt (local verification artifact: `specs/006-network/release-candidate.json`). [MID-701 dated family views](specs/007-history/MID-701.md) are verified locally: year cutoff, uncertain dates and reviewed effective evidence across graph/list/profile/term scopes. [MID-702](specs/007-history/MID-702.md) comparison and portable recovery are locally verified. R7 release candidate (local verification artifact: `specs/007-history/release-candidate.json`) passed full regression and is staged awaiting owner approval. [MID-801](specs/008-places/MID-801.md) reviewed family places are locally verified. [MID-802](specs/008-places/MID-802.md) global coordinate map and searchable list are locally verified. [MID-803](specs/008-places/MID-803.md) cross-surface precision and complete v7 recovery verified. R8 release candidate (local verification artifact: `specs/008-places/release-candidate.json`) staged after full regression. All eight planned releases are locally verified; owner upgrade pending. The coordinate grid has no detailed basemap until an authorized local map asset is added. Keep the entire two-device R1 demonstration as the release target.

| Next | What becomes possible |
| --- | --- |
| R2 | Preserve stories, uncertain years, sources and portraits |
| R3 | Trace father lines, designated family heads and connections across generations or marriage |
| R4 | Define family terms visually and inspect why each person matches |
| R5 | Isolate branches and join families through selected people or relationships |
| R6 | Follow cross-links in an interactive network |
| R7 | Compare the family across years |
| R8 | Explore residences, burial places and memorials around the world |

## Run the checks

```sh
npm run check
npx playwright install chromium webkit
npm run test:browser
```

The first command checks specification links, kinship examples, migrations, server behaviour and persistence across processes. Playwright exercises phone and desktop flows separately. See [release checks](docs/delivery.md) for evidence requirements.

## Local verification artifacts

Generated evidence, owner upgrade receipts, local databases, credentials and backups are intentionally kept out of Git. Source code, tests and specifications are versioned here.
