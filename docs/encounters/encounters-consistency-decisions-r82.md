# Encounter consistency decisions — Revision 82

**Adopted:** 2026-12-03 by the owner for final Phase 3 engineering closure. This revision records precedence and implementation-facing interpretations; it does not reopen any of the 65 accepted bounded Action scopes.

## 1. Native heading semantics

The north-zero, clockwise twelve-heading convention in R81 is the sole native facing convention: 0 north, 3 east, 6 south, 9 west, with vector `(sin(theta), cos(theta))` in the Arena's east-positive-x/north-positive-y plane. This applies to native facing, movement, Change Facing, attack sectors, relative orientation, shield orientation, autonomous approach and observer projections. It is not a display rotation. Preserve R63 Cartesian precision and physical geometry. Transform only authored values whose contract is the superseded heading convention; projectile azimuth/polar and unrelated angles retain their own contracts. A facing change remains a scheduled Action. Current-format Save compatibility stays strict and old heading values are not migrated or reinterpreted.

## 2. Ordinary Being movement through Objects

The temporary PT-030 rule in R81 is confirmed: ordinary Being movement may pass through hexes occupied by non-Being Objects, and reference-hex occupancy alone never blocks that movement. Preserve Being occupancy restrictions, terrain/environment limits, physical grips/holds, and independently represented physical constraints. This is not a general Object collision, projectile, cover, environmental-barrier or clearance rule. Resolution-on-demand Object geometry and clearance is tracked separately as future work under U-IDEA-054; no geometry values or jumping thresholds are adopted here.

## 3. Grapple opposed-check allocations

For the Grapple opposed check, Attack, Defense, Timing and Extra damage allocations have no effect. The adopted check remains `3d6 + Improved Grapple + the better Strength/Dexterity bonus + applicable situational modifiers`. No Strategy pool, bonus, opponent penalty or allocation control applies to this check. This specific rule takes precedence over the broader R61 permission for allocations on a Grapple check. Separately and expressly adopted timing/damage rules remain applicable where they actually govern, without inference. The decision does not generalize Grapple's formula to the nine other contact Actions; each follows its own adopted procedure.
