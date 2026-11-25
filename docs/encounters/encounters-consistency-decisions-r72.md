# Adopted physical projectile decisions — Revision 72

**Status:** Adopted by the owner on 2026-11-25 for physically modeled missiles and thrown projectiles. This supplement changes projectile outcomes only; it does not replace melee attack or defense rules. Revision 71 Nock/Shoot timing, hand custody, and crossbow preparation remain controlling.

## Aiming, release, and contact

1. A physical projectile's path and contact are independent of every Being's Defense Level. Intended target identity does not guarantee contact and incidental path contact is resolved against the contacted Being or Object. Fixed world-space aim remains fixed; tracked aim uses only observer-owned evidence frozen at release and does not home after release.
2. Shoot uses a three-dimensional Rayleigh angular deviation with `σ = 0.43° × 2^(−M/4)`. `M` is the legal accuracy allocation and nonduplicated applicable modifiers. Sample magnitude by d100 quantile and heading uniformly; do not cap the angle at 5°. Freeze nominal aim before applying physical launch variation. An untrained hand-drawn bow uses the supplied d100 half-normal underdraw estimate (σ 5%, capped at 10%) against actual launch speed. The underdraw values are provisional engineering settings.
3. Physical projectiles do not use d20 attack-vs-Defense success, natural-1 or natural-20 special outcomes, d8 miss displacement, or roll-derived critical/fatal branches. Existing weapon damage, shield interception, armor and body HP rules apply on actual contact. Ordinary melee rolls remain unchanged.
4. Throw uses the same physical-path/contact model. The current separate 1° Throw Rayleigh baseline is an explicitly estimated implementation profile, not an adopted or calibrated rule; it remains subject to review.
5. Dodge against a physical projectile is actual movement with ordinary chronology and geometry consequences. No instantaneous projectile Dodge bonus or projectile Parry is created.

## Deflect

6. Deflect is a one-second preparation followed by instantaneous activation at an actual subsecond interception. The missile must enter normal hand/weapon reach measured from the Being center. Existing awareness, freedom, armor, load, weight and nonzero Unarmed prerequisites remain. A missile arriving in under one second adds `ceil(10 × (1 − t))` to the check penalty; at one second or later the added penalty is zero.
7. One roll-under Dexterity check using the existing 3d6 and speed/armor adjustments determines success and margin. Failure does not deliberately redirect or injure the Deflector. Success prevents injury and redirects the missile without a second direction check. At margin zero, outgoing direction is uniform over the sphere. At positive margin, the chosen 3-D polar direction is the cap center and the outgoing direction is sampled uniformly by area within radius `90°/2^(m−1)`. Speed magnitude is preserved provisionally and the exchanged momentum is attributed to the Being/environment. No speed selection is available.

## Shields and collisions

8. Existing carried-shield d10 interception and armor/body damage remain. Physical Block does not impose the former −4 incoming attack modifier; its adopted interception benefit and +2 stopped damage remain. Physical Block adds no shield HP loss beyond ordinary intercepted-damage durability. Planted tower shields retain their adopted panel geometry and obstacle behavior.
9. Physical impacts use an explicit, versioned projectile/target profile when available. The approved-for-trial collision registry is provisional engineering data, not universal material science or a conversion of HP/hardness into joules. Do not interpolate missing profiles. Unsupported pairs are diagnosed safely. Contact effects preserve the existing HP/hardness system while separate mechanical receipts account for momentum, energy loss, support reaction, rebound, embedding, or passage.
10. Supported passage or rebound continues the same projectile Object; embedding is an `embedded_in(projectile,target)` relation and retains that Object identity. Stop-at-first-contact is not a general rule. Detailed surface normals, deformation, wind/drag and eager fragments remain outside this supplement.

## Authority and implementation parity

Revision 72 supersedes prior projectile-only attack-roll success, special-roll, d8 miss displacement, Defense-Level avoidance, abstract Dodge and first-contact cutoff interpretations. R61/R71 nonprojectile rules remain in force. The 2026-11-20 physical-archery proposal remains historical except where the owner decisions above explicitly adopt its substance. Implementation-status statements embedded in older supplements (including R62-era “not implemented” notes) are historical snapshots, not operative constraints or current implementation evidence. Current capability is established by source, tests and the current engineering report.

### Provisional profile registry parity

`src/projectile_physics.py`, registry version 1, is the only runtime owner of these provisional starter profiles. Profile selection must be explicit; material-name fallback and interpolation are forbidden. The code and this table must be updated together:

| Registry ID | Explicit target geometry | e | Entry / traverse work |
|---|---|---:|---:|
| `wood_wood` | explicit wood body | .50 | unsupported |
| `metal_metal` | explicit metal body | .65 | unsupported |
| `stone_stone` | explicit stone body | .40 | unsupported |
| `blunt_stone_wood` | explicit wood body | .30 | unsupported |
| `arrow_wood_nonpenetrating` | 9 mm bare limewood | .10 | unsupported |
| `arrow_metal_nonpenetrating` | 1 mm supported iron/steel plate | .15 | unsupported |
| `elastic_ball_rigid` | explicit rigid surface | .75 | unsupported |
| `arrow_soft_tissue_030m` | nominal 0.30 m unarmored Being envelope | .05 | 4 / 80 J |
| `arrow_bare_limewood_9mm` | 9 mm bare limewood | .10 | 10 / 100 J |
| `arrow_leather_limewood_9mm` | 9 mm wood + 2.5 mm leather facing | .10 | 15 / 160 J |
| `arrow_supported_steel_1mm` | firmly supported 1 mm iron/steel | .15 | 130 / 400 J |
| `arrow_masonry_no_penetration` | explicit masonry/thick stone | .10 | unsupported |
| `blunt_stone_wood_no_penetration` | explicit wood body/shield | .30 | unsupported |
| `blunt_stone_stone_no_penetration` | explicit stone body/shield | .40 | unsupported |

“Unsupported” means no penetration threshold is supplied; only the profile's listed nonpenetrating restitution is available. These values are provisional trial estimates, not measured properties or universal values for a material category. The implementation must refuse a collision when its projectile, target geometry, support and selected profile do not match. `THROW_SIGMA_DEGREES = 1.0` is a distinct estimated runtime profile; the adopted `.43°` Rayleigh baseline applies to Shoot only. The adopted Shoot baseline, d100 quantile, underdraw and Deflect sampling rules are not provisional collision constants.

The native implementation is **partial**: release dispersion, underdraw, represented trajectories, limited impact consequences and the standalone 1-D solver have tests. Native ready/intercept Deflect, collision-profile application to the full chronological contact chain, embedding/passage/rebound continuation and corresponding Arena controls remain open acceptance gates. This status is implementation evidence, not a restriction on the adopted mechanics.
