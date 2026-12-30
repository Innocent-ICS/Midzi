# Spec-driven delivery

[Backlog](backlog.md) · [Product requirements](specification.md) · [Scenarios](../specs/acceptance.md)

## Working order

1. **Choose an outcome.** Start with the first Ready story. Review the release promise, its requirements, relevant domain rules, decisions and acceptance examples. Identify what a member can demonstrate when the story is finished.
2. **Specify a change before implementing it.** If behaviour is missing or changes, update the requirement and add a concrete positive and failure example first. Preserve IDs. Record consequential decisions in the [register](decisions.md). Use the [release template](../specs/templates/release.md) for the next increment.
3. **Plan the smallest usable path.** Cover the visible interaction, stored state, authorization, relevant read views, errors, evidence and recovery together. A Ready story has a bounded outcome, testable examples, satisfied dependencies, known visibility and a verification plan. Move it to Active when work begins.
4. **Demonstrate the gap.** Write a failing test that identifies the acceptance ID. For visual behaviour, record the fixture, starting view and expected observable result. Keep a failing regression case for every corrected defect.
5. **Implement and verify.** Run the story tests, permission checks and regression suite. Exercise the release journey on the target layouts. Attach evidence to the change and record the command or manual check for each acceptance ID. Mark Verified only when the story works and documentation matches.
6. **Release deliberately.** Meet the checks below, write [release notes](../specs/templates/release-notes.md), deploy the increment and confirm the user journey. Mark stories Shipped only after that confirmation. Promote the next eligible story to Ready and note what was learned.

A completed task list or a green repository check alone is insufficient evidence of working product behaviour. Keep the backlog as the source of delivery status and link any external tracker to the same story IDs.

## What to update

| Change | Update together |
| --- | --- |
| A newly requested capability | Stable FR or NFR row in the specification, backlog story and acceptance scenario |
| A revised family term | Rule contract, fictional examples, expected paths and affected UI scenarios |
| A new field, link or view | Domain and visibility policy, release plan, access tests, backup and upgrade expectations |
| A changed interaction | Experience spec, keyboard and touch behaviour, visual evidence and scenario |
| A decision, exception or release | Decision register, affected spec, notes and actual verification evidence |

Use one row per requirement, story and scenario in their respective tables. IDs are stable. Use comma-separated references and an em dash for no dependency. Keep each story after its prerequisites and put each scenario in its owning release. Add another scenario when a release expands a previously covered requirement.

## Checks in this repository

Follow [local setup](running.md) with Node.js 22+, npm, uv and Python 3.13. Run the following command from the root.

```sh
npm run check
```

- `npm run check:spec` validates local Markdown links, IDs, requirement and scenario coverage, release alignment and dependency order. It catches unreferenced acceptance examples and unknown references.
- `npm test` runs examples for the kinship contract on [fictional data](../specs/examples/README.md).
- `npm run check:app` checks for missing migrations, runs the Django suite, then opens the first saved profile in a fresh application process. It also rehearses the earlier-schema upgrade and simultaneous conflicting proposal reviews using disposable SQLite files. It separately restores a disposable operational database with a pending proposal, verifies approval occurs once and confirms the original database is unchanged. The exact R2→R3, R3→R4 and R4→R5 synthetic migration and archive rehearsals also run here. This is part of `npm run check`.
- `npm run test:browser` is a separate required check for changes to user-facing journeys. It exercises Chromium and WebKit and produces screenshots for visual review.
- The [checks workflow](../.github/workflows/checks.yml) runs both the standard checks and browser journeys on pushes and pull requests when hosted on GitHub with Actions enabled.

## Release checks

| Evidence | Required result |
| --- | --- |
| Product | All included acceptance IDs have repeatable evidence. Rerun previously shipped journeys touched by the change. No known blocker to the promise. |
| Permissions | Compare a steward, an invited relative, a revoked member and a person outside the workspace. Include unauthorized writes and derived data. No real family data in fixtures or screenshots. |
| Integrity | Test retries, simultaneous edits, invalid input, failed persistence and recovery. Restore a backup, verify identity and compare counts, relationships, sources and visibility. Test prior-version upgrade when applicable. |
| Visual quality | Record the [reference checks](experience.md) for changed surfaces. Include narrow and wide evidence, keyboard path, screen reader result, device and timings. |
| Operation | Document start, deployment, rollback, restore, member-facing changes, limitations and any manual steps. Verify recovery of pending changes as well as accepted records. |
| Decision | Record the build, evidence, reviewer, result and remaining risks. A failed check stays open with an owner and next action. A release with unresolved privacy or data loss failures cannot ship. |

## Owner testing continuity

Preserve the canonical local testing database and development key. Verify every schema upgrade on synthetic data, take a private recovery copy before applying any migration, and run stable owner code separately from development. See [persistent local testing](running.md#preserve-the-owners-local-testing-instance). Never reset owner accounts or automatically replace their database with a fixture.
