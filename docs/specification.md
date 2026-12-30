# Midzi · Product specification

Version 0.2 · Mobile-first progressive web application · [Decisions and open questions](decisions.md) · [Delivery backlog](backlog.md)

Midzi helps a family preserve accounts of its past and explore how people are connected. A reader should be able to start from a face or a name, find a relative, ask “How are we related?” and see who supplied the information, including what remains uncertain.

## How to read this specification

The numbered capabilities preserve the order of the original brief. Each row defines observable behaviour at full scope. A release promises only its listed slice plus the guarantees that apply to it. [Domain](domain.md), [kinship](kinship.md) and [visual behaviour](experience.md) give the detailed contracts. [Scenarios](../specs/acceptance.md) define examples a release must pass. Proposed defaults can change through the [delivery workflow](delivery.md).

A **person** is someone in the record. A **user** is someone allowed to work with it. The **focus** is the person whose perspective determines relatives and terms. The **workspace** holds a private collection of people and evidence. A **family** is a named selection within it. One person can belong to several families. The person inspecting the collection need not be its focus. A **steward** manages access, private information and approval. An **invited relative** reads the shared tree and proposes changes. A family head has no automatic account privileges.

## Capabilities

| ID | User outcome | Required behaviour |
| --- | --- | --- |
| FR-01 | Preserve a life and its sources | Create, correct and find people with names, aliases, optional portrait, life events and free-text stories. Support year-only, approximate, ranged and unknown dates. Keep the storyteller, source, recording time and disagreements alongside each claim. |
| FR-02 | Explore fathers and family leadership | Provide three modes using the same records. Follow father-to-father lines, browse designated family heads of any parentage, or overlay both. Show evidence, alternative lines, gaps and dates. |
| FR-03 | Name relatives in the family's own language | Let users compose, preview, save, revise and apply multiple meanings of a term without programming. Show the matched meaning and path from the current focus. Allow different family vocabularies to coexist. |
| FR-04 | Explain a connection between two people | Find paths through parentage in either direction and through marriage or partnership. Show direction, each hop, alternatives, evidence, applied limits and an honest empty result. Reversing the question recalculates the wording. |
| FR-05 | See immediate family | List parents, children, spouses or partners and siblings, with other recorded care roles distinguished. Show every qualifying person even when the canvas is collapsed. Each entry opens its profile and supporting relationship. |
| FR-06 | Explore extended family | List the remaining reachable relatives under the active relationship policy, including relatives by marriage. Group or search them, explain each connection and distinguish a partial result from an exhaustive one. |
| FR-07 | Explore the family through time | Move between years and compare two years. Show births, deaths, unions, changes to care, residence and stories with their uncertainty. Keep earlier generations available for context. |
| FR-08 | Locate people and burial places | Map dated residences, last known places and distinct burial or memorial records globally. Provide a list for unmapped places and a route back to the person, event and source. Respect location precision. |
| FR-09 | Inspect the tree from every view | Keep the current tree available from profiles, links, rule matches, history, map and graph. Inspect a connection without losing the route, year or canvas position. |
| FR-10 | Find an individual quickly | Search across the permitted collection by name or alias, distinguish namesakes and focus a result even if outside the visible branch. Provide equivalent nonvisual navigation. |
| FR-11 | Isolate a family | Save a selection rooted at a patriarch or another chosen person, with direction, generation range, partner inclusion and explicit policies for descent, adoption within or outside the family and care. Offer manual membership. |
| FR-12 | View families together | Pick named families and confirm one or more existing shared people or specific relationship links as joins. Explain each join, preserve overlapping identities and allow returning to each separate view. |
| FR-13 | Inspect the family network | Switch to a graph where multiple paths and cross-generation links remain visible. Filter by relationship type and see why a link is present. The tree and graph use the same records. |
| FR-14 | Recognize people on sight | Show the permitted chosen portrait at person nodes with a stable, legible avatar fallback on missing, broken, removed or restricted images. Always offer a name and accessible equivalent. |
| FR-15 | Navigate a growing canvas | Pan, zoom, fit, re-centre, expand and collapse branches with pointer, keyboard and touch. Preserve orientation on edits. Never change a relationship by moving a node. |
| FR-16 | Read a clear, professional display | Use a consistent visual hierarchy, readable connectors, clear selection, restrained labels, an explicit legend and responsive layouts. Check ordinary, dense, incomplete and conflicting records. |
| FR-17 | Contribute together from the first release | A steward invites relatives to a private web workspace. Relatives can read the shared tree and propose edits. A steward reviews changes before publication. Sensitive fields remain steward-only. See [collaboration](collaboration.md). |

## Guarantees across releases

| ID | Guarantee | Release test |
| --- | --- | --- |
| NFR-01 | Privacy | Apply access and precision rules before searching, traversing, counting, mapping or exporting. Use fictional fixtures. No public sharing, live tracking or personal data in telemetry by default. Test a denied read and write at each exposed boundary. |
| NFR-02 | Integrity and recovery | Keep stable IDs, preserve source history, reject invalid writes atomically and support a versioned backup and validated restore. Test a failed save, a failed restore, a round trip and, when applicable, upgrading the previous shipped data. |
| NFR-03 | Accessible exploration | Complete the release journey without drag, colour, hover or a mouse. Provide text equivalents for visual results, visible focus and reduced motion. Check narrow and wide layouts and screen reader output. |
| NFR-04 | Predictable performance | Bound layout and expensive searches independently of stored family size. Report partial results. Measure on the reference fixture and record device, build, sample size and timings with the release. |
| NFR-05 | Mobile-first progressive web app | Every release journey works in a phone browser, on desktop and in standalone mode. Provide install metadata, app icons and a safe offline response. Require a live connection for private data and writes. Never cache a person's details or queue an approval on a device. |

## Scope boundary

The [first release](../specs/001-first-tree/spec.md) is a small, shared tree. A relative can propose a missing parent from another device, see the decision and find the person after approval. The steward can correct and recover the tree. Later increments add evidence-rich narratives, lineage, deeper exploration, configurable terms, groups, time and geography. A category match must always be explainable in terms of recorded links and a chosen definition.

Public genealogy search, matching people across independent collections, automatic merging, DNA inference, legal determinations of parentage, social feeds, automatic cultural classifications and live device tracking are outside this baseline. No external records are needed to use the product. An absent record is never evidence that a person or relationship did not exist.
