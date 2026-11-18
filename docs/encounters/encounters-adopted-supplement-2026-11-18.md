# Adopted Encounter supplement — 2026-11-18

This dated supplement records the user-adopted tower-shield ground-cover rules after revision 70. It preserves the revision-61 baseline. Adoption provenance is retained in `docs/encounters/adoptions/2026-11-18-tower-shield-ground-cover.md`.

It also records the adopted numeric magic-bonus property and per-Action allocation model described below; see `docs/encounters/adoptions/2026-11-18-magic-shield-allocation.md`.

## Tower-shield placement, facing and cover

- A Being carrying a tower shield may plant that same Object using a two-second Action. Planting removes carried custody and borne protection. At completion, place the Object at the wielder's post-movement continuous position.
- The planted shield is a vertical opaque panel extending five feet upward from ground. The adopted implementation parameter is a 2.5-foot width centered at the ground anchor. Orient it to one of the three headings in the actor's forward sector. The selected facing is fixed; turning the actor does not rotate the panel. Reorientation is a separate two-second Action.
- Use continuous 3-D attack paths and target positions. In non-missile thrown/ballistic combat, a path intersecting the planted panel before the target receives ordinary size-5 shield protection, interception, damage stopping, durability loss and same-boundary simultaneous treatment. An attack receives protection from at most one shield.
- In missile combat, the panel is an obstacle. A represented missile path intersecting it stops at the panel and applies ordinary size-5 shield durability. It does not resolve an attack against a target behind the panel. Missing path or damage facts refuse safely.
- The planted shield does not passively protect its bearer. It protects only along a represented path that intersects the panel. Reorientation changes only the panel's facing. Picking it up retains the same Object ID and clears the placed-panel geometry and opacity.
- The carried tower-shield prohibition on Bash, Charge, Overrun and Bull rush does not apply while the Object is planted. It continues to apply while borne.

## Numeric magic-shield allocation

- Each magical weapon and shield carries its numeric magic bonus, +1 through +5. Legacy magical Objects with no numeric value remain unknown; a resolver must fail closed when the missing value affects a result.
- For each Action using a magical shield, allocate up to its bonus points between effective-size reduction and timing reduction. Each allocated point reduces the selected quantity by one (one size step or one second), with each quantity floored at one; unused points have no effect. The allocation is persisted on that Action. Example: a +3 Medium shield ordinarily Blocks in 3 seconds. Allocating 1 point to size and 2 to timing gives effective size 2 and a 1-second Block. Active Block's ordinary +1 interception and +2 stopped damage remain; durability uses effective size 2. Passive shield allocation may spend points on size; timing points do not apply to a no-cost passive response.
- A magical shield can be damaged only by a magical weapon whose numeric bonus meets or exceeds the shield's. A nonmagical weapon cannot damage a magical shield. This modifies durability damage only; it does not suppress the shield's protection.

This supplement adopts tower placement and supported thrown/ballistic cover, but it does not imply that a general launched-missile Action is implemented. See the Action coverage matrix for current implementation status.
