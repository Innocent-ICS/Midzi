# A fictional family for testing terms

[Kinship contract](../../docs/kinship.md) · [Records](family.json) · [Definitions](terms.json) · [Examples as tests](kinship.test.mjs)

Start at **Tariro**. A solid arrow means parent → child. The dashed line is an explicit recognition in this family. Ari's adoptive link is included only when that basis is enabled.

```mermaid
flowchart TD
  Maya --> Chipo & Sara
  Chipo --> Tendai & Musa
  Sara --> Ben
  Tendai -.-|recognized sibling| Joe
  Tendai --> Rudo & Simba
  Lindi --> Rudo & Simba
  Joram --> Farai & Kuda
  Rudo --> Tariro
  Farai --> Tariro
  Simba --> Tino & Nyasha & Kai
  Simba -->|adoptive| Ari
```

Run `npm test` from the repository root. No installation is needed. Try adding `"adoptive"` to the example's `bases` in a scratch copy. Ari will join Tino in branch F. Changing the family scope of the recognized link removes Joe without changing Ben's cousin path.

These records represent the **already approved and visible** input to a query. The reference interpreter is deliberately small. It supports the example's parent, child, recognized sibling, sex and parent-role tests, ordered steps and reusable sequences. It checks witness paths and rejects unsupported or recursive steps. It does not implement storage, authorization, dates, exception handling, the two-shared-parent option, review or an editor. Keep the expected examples independent from the eventual production engine. Run the same cases against it before claiming R4.
