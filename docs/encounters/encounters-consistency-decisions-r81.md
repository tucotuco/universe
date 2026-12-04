# Encounter consistency decisions — Revision 81

**Adopted:** 2026-12-03 by the owner. This revision controls the specific heading, PT-030 and PT-057 subjects below. It does not reopen the 65 accepted bounded Action scopes.

## 1. Native heading convention

Hex heading 0 points north. Headings 1 through 11 advance clockwise in 30-degree increments; 3 points east, 6 south, and 9 west. This convention is native simulation semantics, not a display-only rotation. In the Arena Cartesian plane, where x increases east and y increases north, heading `h` has horizontal unit vector `(sin(h × 30°), cos(h × 30°))`. Preserve physical world-space geometry and exact Cartesian positions. When preserving the physical orientation of a value authored under the former east-zero, counterclockwise convention, transform it to `(3 - h) mod 12`. Do not apply this conversion to projectile azimuth/polar quantities or other angles with separate contracts. Native facing, movement, Change Facing, attack sectors/reach, relative orientation, shield orientation, autonomous approach and observer projections use this single convention. Facing changes remain scheduled and lawful; this decision creates no free rotation and does not bypass `not_facing`. Current Saves use strict compatibility validation and must reject old heading semantics rather than silently reinterpret them; no legacy migration is adopted.

## 2. PT-030 temporary ordinary Object occupancy rule

A Being may move through a hex occupied by an Object other than a Being. A non-Being Object's reference-hex occupancy alone, including a geometryless Rock or Shield, does not block ordinary Being movement. Preserve Being occupancy restrictions, terrain/environment restrictions, physical Grips/holds and independently represented physical constraints. This temporary rule does not remove projectile collisions, cover, or explicitly modeled environmental barriers and does not adopt a general Object collision/clearance model. General resolution-on-demand Object geometry and clearance remains a separately tracked future development objective.

## 3. PT-057 Grapple allocations

For the Grapple opposed check, Attack, Defense, Timing and Extra damage allocations have no effect. Retain the adopted opposed check of `3d6 + Improved Grapple + the better Strength/Dexterity bonus + applicable situational modifiers`. Do not add a Strategy pool, bonus or opposing penalty, or expose allocations that cannot affect this check. Preserve only separately and expressly adopted timing and damage rules where they apply; do not infer any from this decision. This specific Grapple decision controls over broader R61 language permitting allocations for a Grapple check. It does not extend the Grapple formula to Break hold, Grab Being, Grapple Escape, Pin from above/below, Reverse, Takedown, Trip or Wrest; each retains its own adopted contest/check procedure.
