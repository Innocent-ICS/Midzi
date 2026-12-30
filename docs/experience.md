# Visual and interaction specification

[Product](specification.md) · [Domain](domain.md) · [Acceptance](../specs/acceptance.md)

## Mobile first from MID-101

Start with a single-column 360 px flow. Use persistent labels, generous touch targets, safe-area padding, input types suited to the field, and in-page navigation in standalone mode. Keep confirmation reachable with the keyboard open. At desktop sizes use extra space for context and review. Preserve the same actions, privacy boundaries and error recovery on both. Allow browser zoom. Provide installation help and an offline screen with a way back when reconnected.

## Invitation and member views

Keep **Manage access** next to the workspace actions for stewards. Show the invite form, existing members and invitation states in a single column on a phone. Keep long addresses readable and place actions beside the associated person on wide screens. Support pasting a complete code, keyboard confirmation, retry and cancellation. Label a relative's view and omit steward-only actions and facts entirely.

## Heritage artwork

Lead with a father guiding his wife and children toward the baobab. Keep the whole family legible in the phone crop. Aunts and uncles may appear in supporting illustrations. Use the artwork as a brand element independent of actual family records.

## A person is the starting point

The first visit offers **Add a person** to a steward and **Propose a person** to a relative. A returning member sees their last permitted focus or a family overview. Show the workspace and a persistent person search. Keep the active family, filters, year and focus visible. Introduce each view only when its release is usable.

On a wide screen, give most space to the canvas. A side panel shows the selected person, relationship evidence, story or proposal. On a phone, show a compact focus card and a sheet with a clear return to the canvas. Closing a panel, switching views or dismissing a proposal restores position and keyboard focus. Selecting a node inspects it. **Make focus** explicitly changes whose relatives and terms are computed.

| Surface | Main question | Key interactions |
| --- | --- | --- |
| Tree | Which generation and branch am I looking at? | Focus, inspect a link, reveal parents or children, fit the visible branch and recover orientation. |
| Profile | What do we know about this person? | See name, portrait, dates, direct relatives, terms, stories and sources. Open the matching node or propose a correction. |
| Directory | Who else is related? | Search names and aliases, distinguish namesakes by safe context, filter immediate or extended, open any result and show its path. |
| Network | How do these people connect? | Select two endpoints, highlight one route, compare alternatives, toggle link types and inspect a join. |
| Timeline | What changed? | Choose a year, compare with another, distinguish uncertain items, and open an event in the tree. |
| Map | Where were they? | Switch residence, burial and memorial layers. Select a place or list item, open its people and return to the same extent. |
| Review | What will this edit change? | See old and proposed values, affected people, evidence, private fields and a preview of what relatives will see. |

Search covers the permitted workspace even when the canvas shows a single family. Mark an out-of-view result and offer to reveal it temporarily or keep the existing scope. Never silently reset filters. Announce when a chosen year or branch excludes the focus. Retain the prior context for **Return to tree**.

## Canvas conventions

- Use consistent generation bands with older generations above. Keep partners adjacent where possible. Route parent links to the child. A partnership is distinct from shared parentage. Draw adoption, care and cross-links with named patterns and a legend. Respect redacted link types.
- Use an avatar, display name and permitted lifespan. A fallback uses initials or a neutral silhouette with stable styling. Never infer appearance. Give repeated names additional safe context. Show long names in full on inspection and in the accessible label.
- Highlight the focus with a labelled ring, the selection with a second cue, a route with a continuous highlight and unrelated branches with reduced emphasis. Separate father and head markers in combined mode. Use a labelled join marker between families.
- When a person occurs in two pedigree positions, show a return reference to the one profile and indicate other occurrences. Count the person once. In the network render one node per person and keep parallel relationships inspectable.
- Default to a neighbourhood small enough to read. At distant zoom levels cluster by branch with accessible expansion and visible counts. At reading scale show names. Keep evidence and long text in the detail panel. On expansion anchor the focused node to avoid unexpected jumps.
- Provide drag and touch panning, pinch and button zoom, fit, re-centre, reset and keyboard equivalents. **Escape** closes details and returns focus. Every visible action also works through the list. Honour reduced motion. Preserve readable text at browser zoom.
- Show distinct states for empty, loading, pending review, failed save, incomplete results, no matches and restricted access. Offer recovery or a way back. Do not render an unapproved contribution as an accepted node. No hover-only actions.

## Proposed release measurements

These are release targets to calibrate during implementation. [MID-101 checks](../specs/001-first-tree/MID-101.md) cover responsive layouts. The [MID-105–106 evidence](../specs/001-first-tree/MID-105-106.md) records actual emulated-device navigation and input-to-render measurements, screenshot checks, distinct connector tracks and remaining physical-device/assistive-technology verification.

| Check | How to verify |
| --- | --- |
| Small and large | At 360 × 800 and 1440 × 900 CSS pixels and 200% browser zoom, reach search, focus, detail, review and return controls without horizontal page scroll. Panning stays inside the canvas. |
| Legibility | Ordinary text contrast at least 4.5 to 1, essential graphics at least 3 to 1. Visible focus, touch controls at least 44 × 44 CSS pixels. At reading scale, zero overlapping name labels or connectors crossing unrelated cards on the reference layouts. |
| Equivalent navigation | Complete the same find, inspect, contribute and review journey with keyboard and a screen reader. Announce selection, save result and incomplete lists. Compare list and canvas identity sets at the same expansion. |
| Reference data | Use fictional small and empty trees, namesakes, a long name and missing media. For scale use 1,000 people over 10 generations with 1,500 links, multiple unions, repeated ancestors and at most 80 unclustered visible nodes. Include a second workspace. |
| Speed | On a documented baseline laptop and phone with 100 ms simulated round-trip latency, measure 20 runs per device. Target 95th percentile under 3 s from authenticated navigation to usable first neighbourhood and under 500 ms from final keystroke to search results. Record raw timings and exceptions. |

For every visual release capture wide and narrow evidence from the same fictional input. Check after a rename, expansion, long path and return from details where applicable. Explain unavoidable crossings and ensure selecting a connector identifies its endpoints. A polished screen that hides missing evidence or relationship ambiguity fails review.

### Private vocabulary preview (MID-403)

The optional Compare and check panel keeps the editor compact until requested. Compare a private saved version at its saved focus, or another author-owned sense in the same workspace, vocabulary and language at the current focus. Show added/lost people only when both searches are complete. Expected match/exclusion checks refer only to permitted evidence. Expand each proof independently: distinguish its intermediate people in the summary, show actual primitive links, roles, basis and selected conditions, and name distinct permitted shared-parent witnesses. Preserve alternate interpretations without writing a new relationship. Never expose why unshared information is absent.

### Published vocabulary labels (MID-404)

A compact expandable vocabulary control shows the selected edition and focus. The tree uses a short annotation in each card, all senses in its synchronized list, and preserves the edition while selecting a person or changing focus. Directory rows show the same labels; profiles show meaning, exact term version and an explanation link. A selected old edition remains pinned through navigation. On incomplete calculation, show the warning outside the collapsed control. Author submission and steward review distinguish private draft, proposed shared rule and published immutable history.

### Saved family view (MID-501)

The Saved families entry opens named selections. The builder separates starting point, relationship policy, explicit membership and review/privacy. Selected inclusions/exclusions have readable summaries. The exact review lists each member and actual recorded-link reason, and identifies an excluded connector without inventing a replacement edge. Tree scope banners show family name and generation anchor; directory search remains global and clearly marks results outside the saved family, while profile links preserve the chosen scope. Disconnected manual members appear as separate cards. Compact generation labels fit the canvas; full membership reasons remain in the corresponding list.

### Combined family views (MID-502)

Choose the saved families, search/filter exact join candidates, explicitly preview the connecting set and confirm only if every family is connected. The review separates selected joins from additional eligible links and shows each person once with all actual family memberships. Combined tree uses actual visible parentage for placement, gold selected link strokes and a J marker for selected shared identity; the person list and profiles preserve family badges. Directory search remains full-workspace with scoped badges. If evidence or a selected family becomes unavailable, the combined view reports incompleteness without inventing another join.

### Group vocabulary and ungroup (MID-503)

During join review, choose an optional edition for each family. The selected-family summary shows the complete pinned edition on narrow screens; re-preview changes before confirmation. A compact perspective control identifies the exact edition per family and visibly explains missing labels when the focus is outside that family. Tree/list and directory show family-qualified meanings, and the profile links to the exact scoped proof. An explicit Ungroup review explains the retained originals before archiving only the combined view. Archived review history remains accessible to stewards.

### Interactive network (MID-601)

A compact Tree/Network switch retains tree focus, depth, original mode and camera; each view has its own camera. The network uses readable hop neighbourhoods rather than generation bands. Layout favours the bearing of connected people in adjacent rings, with separately routed parallel tracks and bounded obstruction avoidance. The exact link list provides equivalent inspection of relationships; selected groups retain gold join markings and independent family term context. On mobile small networks remain visible when fitted; dense graphs can cluster.

### Filter and inspect network evidence (MID-602)

A compact filter and endpoint chooser keep the network within reach. Route alternatives identify their step count and distinguishing link type/intermediate people. Selected routes have blue highlighting, exact step text and matching list rows; reviewed joins stay gold, extra shared-parent evidence has a distinct supporting cue. Filters visibly mark a hidden chosen join, and unavailable exact paths get a non-substituting warning. The evidence panel and per-person adjacent links offer keyboard/touch equivalents to selecting the canvas. Fit evidence focuses the selected route without changing the original tree camera.

### Dated view controls (R7)
The family graph has a compact Explore by year control for an end-of-year cutoff, marked vs hidden uncertain evidence, and All recorded. A selected focus that is not eligible remains selected with a clear unavailable explanation and a way to return. Date selection changes no record. The original tree camera remains separate when switching to network; the current year applies to both. Question-mark markers and dashed edges indicate uncertain timing, D identifies a person known deceased by that year. The accessible list/relationship inspection also states uncertainty. Dated scope carries across the graph, list, profile, selections, combined views and pinned terms.
Directory search keeps the current date and private search term in POST when changing the historical scope. Connection paths and relatives preserve the date, selected endpoint/filter and original tree camera when inspecting evidence and returning. The dated list distinguishes recorded uncertain witnesses and life status. A selected excluded person is not replaced with a different relative.

Compare two years from the year controls. Choose ordered inclusive end-of-year cutoffs, and show or hide uncertain candidates. Separate counts and evidence cards distinguish established changes from uncertainty; source links return to the same comparison and original graph camera. Opening either dated graph in another tab preserves the comparison. A saved family comparison uses the union of its dated member scope, with explicit incomplete-evidence notices and no substitute joins. Life and story occurrences use their reviewed occurrence date rather than record entry dates. The comparison is read-only and paginated.

### Reviewed family places (MID-801)
Profile places are distinct typed accounts. A steward reviews original details, when, source and explicit sharing choice; optional private and broad map coordinates are collapsed by default. Review precedes confirmation, correction appends history and archival hides the place from relatives. Relative detail shows only approved country/area and year-level dates; source return retains the selected year and tree camera.

### Family places map and list (MID-802)
The same broad permitted place result powers the global coordinate grid and searchable place list. Clusters identify distinct people sharing a point without offsets; unmapped locations are searchable. Purpose, year, uncertain evidence, saved family/combined scope and exact published term filters narrow results. Keyboard/touch zoom, pan, fit and source links preserve map extent independently from tree camera. No local detailed geography asset was available, so the coordinate grid is explicitly labelled and no map provider receives family data.
