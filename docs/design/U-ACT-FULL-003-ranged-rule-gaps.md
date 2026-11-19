# U-ACT-FULL-003 ranged rule gaps

**PROPOSAL / NOT ADOPTED.** This note records the remaining source/data gaps found while executing U-ACT-FULL-003. It does not authorize new projectile physics or alter the Encounter rules.

For a concise coordinator review, see the [decision brief](U-ACT-FULL-003-decision-brief.md). The three coupled decisions below remain proposals; neither this note nor the brief adopts them.

## Native Shoot: launch facts and ammunition custody

### Adopted source and represented facts

- Revision 61's [Shoot Action](../encounters/encounters-working-draft-adopted-r61.md#shoot) says timing is as weapon timing and refers to Archery and Catapults. The [Bows Table](../encounters/encounters-working-draft-adopted-r61.md#bows-table) specifies weapon timing between shots, maximum range/range increment, damage and penetration. It does not supply arrow/bolt launch velocity or time aloft. Revision 60 explicitly defers drag/wind behavior to a later launched-projectile review ([Throwing trajectory notes](../encounters/encounters-working-draft-adopted-r61.md#maximum-distance-and-projectile-trajectory)).
- `src/config/weapons.tsv` has bow/crossbow identity and ranged damage/timing fields. `src/config/objects.tsv` has Arrow and hand-crossbow Bolt identities, weights and durability, but no loaded-ammunition link, release event, bow/ammo velocity, flight-time profile or launch-origin convention.
- Native `ThrowAction` produces a `ProjectileFlight`; it is not a bow/crossbow Shoot producer. The shield-side missile obstacle accepts explicitly represented missile flight facts but does not create one. Arena currently refuses Shoot without state change.

### Why current rules do not determine a live flight

Range and interval-between-shots do not identify a projectile's speed, its fractional arrival time or its continuous path. The existing arrow Object does not establish which loaded bow releases it or when its custody changes. Choosing values from Throwing, treating range as speed, or using the attack interval as time aloft would invent a mechanical relationship.

### Decision options

1. **Adopt a per-pair launch profile (recommended).** For each supported launcher/ammunition pair, give launch speed (or an equivalent exact flight profile), release origin, the release boundary under weapon timing, and the ammo identity/custody transition (including what happens after a miss, hit, or obstacle). State whether the existing drag-free `g=10 m/s²` point-mass model applies to that pair. Consequence: a real Shoot Action can release a particular Arrow/Bolt, publish an observable flight, and use deterministic arrival/collision handling; unsupported pairs still refuse.
2. **Adopt full authored flight profiles.** Supply the continuous path or sufficient trajectory/flight-time data, plus the same release/custody facts, without requiring the generic drag-free model. Consequence: each listed pairing is executable but cannot be generalized to unlisted ammunition or launch conditions.
3. **Keep Shoot unsupported.** Consequence: weapon timing/range/damage remain data only; existing shield-side missile fixtures do not release ammunition or count as Shoot.

No numerical value is proposed here because the checkout contains no authoritative launch measurements from which to select one.

## Deflect: continuous awareness and Missing destination

### Adopted source and represented facts

- Revision 61's [Deflect Action](../encounters/encounters-working-draft-adopted-r61.md#deflect) specifies one second, any acquired Unarmed skill, freedom of movement, awareness throughout the missile's trajectory, a Dexterity check against 3d6 with +1 to the check for every 5 yd/s of missile velocity, the maximum deflectable weight (the Strength-based light-load limit), and an armor check penalty. On success, the missile misses its intended target and its destination uses [Missing](../encounters/encounters-working-draft-adopted-r61.md#missing).
- Adopted revision 6 defines an ordinary ability check as roll-under 3d6 against the effective ability; the Deflect text adds the velocity adjustment. Native `ProjectileFlight` retains launch/landing points and velocity, and per-boundary positions persist. The observer ledger can supply observer-owned opaque handles for some prior-round visible flights; it does not currently prove that one defender remained aware of an entire continuous path.
- [Missing](../encounters/encounters-working-draft-adopted-r61.md#missing) gives a d8 direction and says distance is based on how large a target the attack roll could have hit. The rule does not convert that target-size margin into a continuous displacement or landing point. Current native targeted Throw therefore records a miss direction and deliberately leaves its destination unresolved.

### Why a complete Deflect effect cannot be resolved

The check, weight cap and timing are representable for some flights, but a successful check changes the projectile's destination. A d8 direction alone gives no distance; the attack's size/DC margin has no adopted conversion to a physical offset or a coordinate frame for the 3-D direction. Choosing a grid cell, fixed yard, or projectile stop at the defender would add a new effect. The current trajectory history also cannot certify awareness where any continuous segment is occluded or was not observed.

### Decision options

1. **Adopt a physical Missing-distance mapping and continuous-awareness evidence rule (recommended).** Define the direction frame and how attack result plus explicit target extent yield a three-dimensional destination; define what observer-owned, geometry-aware evidence proves awareness over every point of the pre-deflection trajectory. Consequence: native Deflect can redirect a known, continuously observed projectile to an actual terminal position while preserving privacy.
2. **Adopt only a bounded “deflected, destination unresolved” outcome.** Consequence: an eligible projectile would not damage its intended target, but it would not have a determined world landing point and could not participate in later collision, custody or cover resolution. This does not satisfy the current destination instruction and should not be described as full Deflect.
3. **Keep Deflect fail-closed until option 1's facts are adopted.** Consequence: current native/Arena state stays unchanged on a Deflect request; no defense is substituted.

## Throw Object targets and general collision

- Revision 61's [Strike an object](../encounters/encounters-working-draft-adopted-r61.md#strike-an-object) supplies ordinary object damage, hardness/HP, and special attended/held rules; [Throwing](../encounters/encounters-working-draft-adopted-r61.md#throwing) supplies projectile accuracy/damage and [Missing](../encounters/encounters-working-draft-adopted-r61.md#missing) refers to target size and attack margin. The rules do not define one Object-target adapter that combines these with a physical trajectory.
- `ObjectInstance` can store explicit position and `Geometry3D`; it expressly does not interpret definition length/width/height as world-space collision geometry. `Sphere`, `AxisAlignedBox`, and `OrientedPanel` are authored shapes. Generic `segment_intersection` is a straight-segment test; exact ballistic intersection currently exists specifically for `OrientedPanel`. `ThrowAction.prepare_schedule` and `ProjectileFlight` accept only a positioned Being target; no Throw impact effect damages a generic target Object. `ObjectDefinition.size_category()` remains a stub returning Medium, and the revision-61 Size Categories Table contains ordinal categories, not physical cutoff dimensions. Hex occupancy is not a hitbox.
- 2026-11-18 tower rules adopt a particular panel's planting, facing, and non-missile/missile consequences. That specific adoption does not make every physical Object a blocker or shield. General cover needs a physical-shape eligibility rule, continuous ballistic first-intersection ordering, impact and projectile-terminal consequences, and an explicit rule for when an Object is targetable/hit.

### Decision options

1. **Adopt geometry-gated Object targeting and collision (recommended).** Require an authored `Geometry3D`, position, Object size/target profile, and attended/held state where applicable; prohibit dimension- or hex-inferred hitboxes. Adopt how an attack roll targets that Object, how the Throwing and Strike-an-object damage/save rules combine, whether an intersecting arbitrary Object blocks, and that a supported first collision terminates the same identity-backed flight at its continuous contact point. Consequence: deterministic targeted-object damage and selected physical cover become implementable without inventing geometry; all missing facts still refuse.
2. **Adopt point-only Object targets with no intervening cover.** Treat an explicitly selected Object position as an aim point and define its attack DC/damage/saving rules, but do not test arbitrary intervening Objects. Consequence: a smaller target-only feature is possible; it does not provide general cover or physical collision.
3. **Keep Object targeting and arbitrary cover unsupported.** Consequence: the current Being-point Throw and explicitly adopted tower-panel behavior remain the only such routes.

An exact d8 direction without an adopted destination distance remains a stored `miss_unresolved` result, not a completed landing. Same-round unseen flight cannot be selected through prior-round observer handles. Any future reactive Deflect must preserve that timing/privacy rule and simultaneous snapshot semantics.
