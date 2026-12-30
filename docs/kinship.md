# Kinship terms a family can define

[FR-03](specification.md) · [Fictional records](../specs/examples/family.json) · [Example rules](../specs/examples/terms.json) · [Acceptance examples](../specs/acceptance.md)

**The question is “Whom would this family call Sekuru from Tariro's perspective?”** The same person viewed from Rudo's perspective can have a different term. Midzi therefore evaluates a definition from a chosen focus. It never stores “Sekuru” as a universal property of a person.

The examples illustrate the owner's description. They are editable examples for one family. No vocabulary is installed as a cultural authority. A family can retain one display word, split it into several named senses, or use unrelated names.

## How someone builds a category

1. Choose **New term**, name the vocabulary, language or local variant and family scope. Enter the display word and a short meaning. The editor starts at “Me”, meaning the selected focus. Show that person's name and avatar.
2. Choose a next step from ordinary relationship words. **Parent → Parent** finds grandparents. Selecting **male** on the second person narrows the result. A user may instead select an explicit **father** role on the second link. These tests have different meanings.
3. Use **Add another way** for another route. Use **Continue from here** to append a step to an existing route. Duplicate a route to retain its original endpoints. For the mother's brother's sons, keep the mother's brother route and add a copy followed by **Child · male**.
4. For **Sibling**, let the user inspect and choose a shared-parent definition, a reusable extended-sibling definition, an explicitly recognized family relationship, or any combination. Let them choose eligible parentage and whether to include half siblings. Show the expanded steps in everyday language.
5. Preview as a real focus on permitted data. Show people added and lost, matched paths, alternate meanings, and missing evidence. Select a person to highlight the exact links. Test a known positive and a known exclusion. A zero-result definition is valid when its structure is valid.
6. Submit the proposed definition for [steward approval](collaboration.md). Publish an immutable version with a change note. Let a family select the active version, revert by republishing and compare the effect on the same focus. Display active family and language on every labelled view.

## Worked example

All names are fictional. This example opts into birth parentage and one shared parent is sufficient. Those choices belong to this vocabulary. A different family may include adoptive parentage, require two shared parents or use only a recognized relationship.

| Sense and branch | Start at Tariro and follow | Expected endpoints |
| --- | --- | --- |
| Sekuru 1 · A | Either parent → male parent | Tendai via Rudo and Joram via Farai |
| Sekuru 1 · B | A → male sibling sharing a parent | Musa, through Chipo, parent of both Tendai and Musa |
| Sekuru 1 · C | A → male extended sibling by a chosen first-cousin route | Ben, through Chipo, Maya and Sara |
| Sekuru 1 · D | A → explicitly recognized male extended sibling | Joe, recognized by this family as Tendai's extended sibling |
| Sekuru 2 · E | Mother → male sibling sharing a parent | Simba, Rudo's brother |
| Sekuru 2 · F | E → male child | Tino, Simba's son |

Rudo and Simba have two recorded parents in common. The preview shows Simba once with both paths. Kuda is Farai's brother and fails the mother step. Nyasha is Simba's daughter. Kai's descriptor is unknown. Neither satisfies the male-child step. Tariro is never their own match. The rule for sons runs from E only. Extending F again would silently add another generation.

A family that calls all six groups simply “Sekuru” can display a single label and keep every meaning available in **Why?**. Another family can give each sense its own word. Different vocabularies never overwrite each other. A recognized sibling link connects named people in its family scope. Recognition is neither transitive nor inferred from a rule match.

## Evaluation contract

A **vocabulary** has an ID, scope, language or variant, version and named definitions. A **category** has its own stable ID, label, gloss and one or more branches. A **branch** is an ordered, nonempty sequence of steps. A branch may refer to a named reusable sequence. Rules are data selected by the user. No user scripts run.

| Construct | Meaning |
| --- | --- |
| Parent, child | Walk a parentage link backwards or forwards. Optionally filter by basis, adoption context or explicit parent role. |
| Partner, carer, cared-for person | Traverse the declared link with its direction and optional type or interval filters. Marriage may be selected specifically. |
| Recognized relationship | Traverse an approved named link using its recorded scope and direction. |
| Sibling, extended sibling or custom reusable definition | Expand a named sequence or alternatives into primitive steps. A shared-parent sibling expands to parent then child, with a distinct endpoint. A two-parent test requires two distinct shared parent IDs. |
| Step tests | Apply all selected conditions to that edge and reached person. Examples include recorded sex, same recorded sex as an earlier selected person, parent role, family and active date. Missing or withheld values cannot pass a required test. |
| Alternative branches | Match any branch. Keep evidence for every qualifying route. Never require all meanings to hold. |
| Specific exception | A steward may record a scoped inclusion or exclusion for a focus, target and category version with a source and reason. Exclusion wins over a derived match. A direct inclusion shows its own evidence and creates no traversable link. Require review when changing versions. |

For the first-cousin example, from a grandparent follow **parent → parent → child → child** with no repeated person. This permits a cousin route through a shared grandparent. The family decides whether such a route counts as extended siblinghood. The explicit recognition branch works even if the ancestry needed for that route is missing.

### Deterministic procedure

1. Resolve the permitted graph, selected family or group, time, claim policy, focus and pinned vocabulary version. Intersect the query's allowed links with each branch's policy. A category cannot widen access. Start with an empty result for an unavailable focus.
2. Validate references, predicates and direction. Reject empty paths, unknown steps and direct or indirect recursive references with a readable location. Show expanded length before saving. Bound expansion, traversal and returned proofs. Report any limit and support refinement or continuation. Never report a truncated search as complete.
3. Start each branch at the focus. At each step, enumerate all eligible neighbours in stable order. Keep the ordered path of person IDs, links, directions and step tests. Reject a repeated person on that path. A visited set shared between branches would lose valid explanations.
4. Emit only complete paths. Group by focus ID, target ID, vocabulary version and category ID. Deduplicate identical proofs by branch and ordered link IDs. Preserve alternate paths and overlapping senses, including cases where another shorter path exists. Apply reviewed exceptions last. Never infer the inverse word.
5. Return the term, sense, branch, ordered path and permitted evidence, plus any uncertainty or truncation. The profile, tree, graph, search, timeline and map refer to the same result. Re-evaluate on changes to focus, family, time, access, relevant claims or version. A later approval never edits an old definition in place.

### Example of “Why?”

> **Tino · Sekuru 2** from Tariro's perspective  
> Tariro → mother Rudo → brother Simba → son Tino  
> Rudo and Simba share parents Tendai and Lindi. Either parent supports this route.  
> Family example, version 1 · Branch F

The [executable examples](../specs/examples/README.md) cover the core path semantics. The richer editing, exception, approval and visibility flows remain product acceptance work.
