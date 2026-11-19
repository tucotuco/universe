# U-ACT-FULL-003 ranged rule gaps

**PROPOSAL / NOT ADOPTED.** This note records the remaining source/data gaps found while executing U-ACT-FULL-003. It does not authorize new projectile physics or alter the Encounter rules.

## Native Shoot: launch facts and ammunition custody

### Adopted source and represented facts

- Revision 61's [Shoot Action](../encounters/encounters-working-draft-adopted-r61.md#shoot) says timing is as weapon timing and refers to Archery and Catapults. The [Bows Table](../encounters/encounters-working-draft-adopted-r61.md#bows-table) specifies weapon timing between shots, maximum range/range increment, damage and penetration. It does not supply arrow/bolt launch velocity or time aloft. Revision 60 explicitly defers drag/wind behavior to a later launched-projectile review ([Throwing trajectory notes](../encounters/encounters-working-draft-adopted-r61.md#maximum-distance-and-projectile-trajectory)).
- `src/config/weapons.tsv` has bow/crossbow identity and ranged damage/timing fields. `src/config/objects.tsv` has Arrow and hand-crossbow Bolt identities, weights and durability, but no loaded-ammunition link, release event, bow/ammo velocity, flight-time profile or launch-origin convention.
- Native `ThrowAction` produces a `ProjectileFlight`; it is not a bow/crossbow Shoot producer. The shield-side missile obstacle accepts explicitly represented missile flight facts but does not create one. Arena currently refuses Shoot without state change.

### Why current rules do not determine a live flight

Range and interval-between-shots do not identify a projectile's speed, its fractional arrival time or its continuous path. The existing arrow Object does not establish which loaded bow releases it or when its custody changes. Choosing values from Throwing, treating range as speed, or using the attack interval as time aloft would invent a mechanical relationship.

### Decision options

1. **Adopt authored profiles per supported weapon/ammunition pairing (recommended).** Supply launch speed or equivalent velocity/flight-time facts, release point, shot release boundary, ammo custody/consumption, and supported trajectory assumptions. Consequence: native Shoot can publish actual identity-backed flights and reuse tower collision and arrival settlement; each absent pairing still refuses.
2. **Adopt an explicitly bounded campaign profile.** Supply the same facts only for a named set of standard weapon/ammunition pairings. Consequence: the engine supports those combinations only; other bows, crossbows, bolts, arrows, catapults and payloads remain unsupported.
3. **Leave Shoot unsupported until those facts are adopted.** Consequence: bow catalog labels and existing missile fixtures remain non-executable as Shoot; no projectile is released or consumed.

No numerical value is proposed here because the checkout contains no authoritative launch measurements from which to select one.

## Deflect: continuous awareness and Missing destination

### Adopted source and represented facts

- Revision 61's [Deflect Action](../encounters/encounters-working-draft-adopted-r61.md#deflect) specifies one second, any acquired Unarmed skill, freedom of movement, awareness throughout the missile's trajectory, a Dexterity check against 3d6 with +1 to the check for every 5 yd/s of missile velocity, the maximum deflectable weight (the Strength-based light-load limit), and an armor check penalty. On success, the missile misses its intended target and its destination uses [Missing](../encounters/encounters-working-draft-adopted-r61.md#missing).
- Adopted revision 6 defines an ordinary ability check as roll-under 3d6 against the effective ability; the Deflect text adds the velocity adjustment. Native `ProjectileFlight` retains launch/landing points and velocity, and per-boundary positions persist. The observer ledger can supply observer-owned opaque handles for some prior-round visible flights; it does not currently prove that one defender remained aware of an entire continuous path.
- [Missing](../encounters/encounters-working-draft-adopted-r61.md#missing) gives a d8 direction and says distance is based on how large a target the attack roll could have hit. The rule does not convert that target-size margin into a continuous displacement or landing point. Current native targeted Throw therefore records a miss direction and deliberately leaves its destination unresolved.

### Why a complete Deflect effect cannot be resolved

The check, weight cap and timing are representable for some flights, but a successful check changes the projectile's destination. A d8 direction alone gives no distance; the attack's size/DC margin has no adopted conversion to a physical offset. Choosing a grid cell, fixed yard, or projectile stop at the defender would add a new effect. The current trajectory history also cannot certify awareness where any continuous segment is occluded or was not observed.

### Decision options

1. **Adopt a physical Missing-distance mapping and continuous-awareness evidence rule (recommended).** Define how attack result and target extent yield the three-dimensional destination, and what observer-owned evidence proves awareness over the whole pre-deflection path. Consequence: native Deflect can redirect a known, continuously observed projectile to an actual terminal position while preserving privacy.
2. **Adopt only a bounded “deflected, destination unresolved” outcome.** Consequence: an eligible projectile would not damage its intended target, but it would not have a determined world landing point and could not participate in later collision, custody or cover resolution. This does not satisfy the current destination instruction and should not be described as full Deflect.
3. **Keep Deflect fail-closed until option 1's facts are adopted.** Consequence: current native/Arena state stays unchanged on a Deflect request; no defense is substituted.

## Other ranged variants

- Throw to a Being point has a native route for the documented profiles listed in the coverage matrix. A targeted Object resolver is absent. The rules' target-size table and Object hardness/HP rules do not specify how an arbitrary represented Object's continuous extent, attended state, saving ability or collision envelope is selected. It must not be inferred from display hexes.
- General ordinary cover and continuous collision between projectiles and arbitrary Objects require represented geometry and an adopted collision consequence. The planted tower panel is implemented under its specific 2026-11-18 adoption; that does not make every Object an obstacle or shield.
- Same-round unseen flight cannot be selected through prior-round observer handles. Any future reactive Deflect must preserve that timing/privacy rule and simultaneous snapshot semantics.
