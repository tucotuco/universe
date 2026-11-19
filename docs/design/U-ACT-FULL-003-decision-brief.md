# U-ACT-FULL-003 — coordinator decision brief

**PROPOSAL / NOT ADOPTED.** No mechanics below are adopted by this document. U-ACT-FULL-003 remains ACTIVE/PARTIAL. The existing [ranged gap analysis](U-ACT-FULL-003-ranged-rule-gaps.md) has source and code detail.

## 1. Shoot: launch profile and ammunition custody

**Adopted:** Revision 61 says Shoot uses weapon timing. Bow data give timing between shots, range/increment, damage and penetration; a repeating crossbow gives cartridge-load timing. Catapult timing/crew text exists. Arrow, Bolt and launcher Objects exist in configuration. Revision 60/62 adopts `g=10 m/s²` and the no-drag throwing calculation for Throw, while explicitly deferring drag/wind for the later launched-projectile review.

**Missing:** No bow/bolt launch speed or aloft time is specified. Object configuration does not bind a loaded Arrow/Bolt to a launcher, define ammo release/consumption or state which projectile path assumptions extend from Throw to Shoot. Catapult payload velocity/trajectory and crew aiming state are likewise absent. These are new physical inputs and custody/Action rules, not merely unimplemented controls.

**Decision:**

1. **Recommended — adopt per-launcher/ammunition profiles.** For each supported pair, specify launch speed or an exact flight profile, release point/boundary, ammunition identity and custody through hit/miss/obstacle, and whether the existing drag-free model applies. This enables a real scheduled Shoot producer; unlisted combinations remain fail-closed.
2. **Adopt complete authored trajectories.** Specify continuous path/flight-time data and the same release/custody facts per supported pair. This avoids a generic physics assumption but supports only listed conditions.
3. **Keep Shoot unsupported.** No ammo release occurs; the shield-side represented-missile fixture remains a fixture.

## 2. Deflect and Missing: continuous awareness and terminal destination

**Adopted:** Revision 61 defines Deflect's one-second timing, Unarmed prerequisite, freedom of movement, awareness throughout trajectory, Dexterity check with projectile-speed adjustment, light-load weight cap and armor penalty. On success the intended target is missed and the [Missing](../encounters/encounters-working-draft-adopted-r61.md#missing) rule supplies a d8 direction and says distance depends on target size and attack roll. Ordinary ability checks have the adopted roll-under-3d6 interpretation.

**Missing:** The d8 describes high/low/left/right sectors, but neither its 3-D coordinate frame nor the rule converts target-size/attack margin to a continuous distance. A second-boundary observation does not prove awareness over every intervening point, especially where geometry/occlusion is unknown. Without both facts, successful Deflect cannot produce a lawful terminal position.

**Decision:**

1. **Recommended — adopt one continuous Missing/awareness contract.** Define the d8 frame and a physical distance mapping from attack margin plus an explicit target extent to a world-space endpoint; require observer-owned evidence of awareness over the full pre-Deflect path (unknown obstruction means no certification). This enables real one-second Deflect with deterministic redirection and no retroactive hit.
2. **Permit a bounded unresolved result.** A successful check marks the intended attack as avoided but stores only direction and no landing/collision/custody result. This is not full Deflect and cannot continue into a resolved world trajectory.
3. **Keep Deflect fail-closed.** No defense or projectile mutation occurs until option 1's facts are adopted.

Example of the gap: if an attack roll misses by two points and the d8 is 6, the source identifies “high-right”; it gives no number of feet/meters to move, no target extent from which to derive one, and no reference frame for “right.”

## 3. Throw at Objects and general physical collision

**Adopted:** Revision 61 says an immobile Object is treated as an immobilized defender; it gives Object hardness/HP and attended-item saving rules, while referring ranged hit details to Throwing. The existing native Throw can target an explicitly positioned Being point. Objects may carry a separately authored continuous `Geometry3D` and world position. The tower supplement governs its particular planted panel.

**Missing:** Object definition length/width/height do not create world-space geometry; geometry is separately authored. Object size-category assignment is not implemented (the current Object method returns Medium) and the size table gives ordinal values without physical cutoff dimensions. Generic Throw only accepts Being target IDs. Generic shapes have straight-segment intersection; exact ballistic intersection is presently specific to tower panels. The adopted rules do not make arbitrary Objects cover or specify first-collision and projectile-stop consequences.

**Decision:**

1. **Recommended — adopt geometry-gated Object targeting/collision.** Require authored geometry, position, Object target-size profile, and held/attended status. State how the attack roll, Throwing damage and Strike-an-object durability/saves combine; define whether arbitrary modeled Objects stop a projectile and how the first continuous ballistic contact fixes target damage and projectile terminal state. Never infer a hitbox from hexes or dimensions alone. This enables a bounded, deterministic Object route and selected physical cover.
2. **Adopt point-only Object targets without cover.** Specify point-target DC, Object damage/saves and terminal state but make no general intervening-object collision claim. This enables less physical coverage.
3. **Keep the current Being-point and tower-panel cases only.** Other Objects remain unsupported.

## Recommendation

Adopt decision 1 for each of these three clusters, with an explicitly enumerated supported set of profiles/shapes. Keep every absent pairing, missing trajectory, unknown awareness interval or unmodeled Object fail-closed. Shoot speed/profile and ammo custody are distinct from the existing weapon timing; Deflect's success check is already largely specified, but its required path awareness and terminal destination are not; Object dimensions are not native collision geometry. None of these decisions changes the accepted shield/persistence scopes or passes U-ACT-GATE-001.
