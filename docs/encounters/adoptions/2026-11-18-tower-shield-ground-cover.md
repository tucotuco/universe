# Tower shield ground-cover adoption — 2026-11-18

This adoption record supplements the revision-61 Shields section after revision 70. It records the user's direction for U-SHIELD-001 and preserves the baseline text.

## Adopted model

- Planting a carried tower shield and reorienting a planted one each take two seconds. Planting uses the same shield Object ID, removes carried custody and borne protection, and anchors the panel at the wielder's post-movement position when the Action completes.
- A planted tower shield is a vertical panel extending five feet upward from the ground. The adopted implementation model uses a 2.5-foot panel width centered on the ground anchor, carrying forward the previously reviewed proposal. Geometry uses the continuous 3-D Encounter coordinate system and the revision-63 precision convention.
- The shield may face one of the three native 12-way headings in the actor's current forward sector. At declaration, the player chooses the facing. Later changes to the actor's facing do not rotate the panel; an explicit two-second Orient Tower Shield Action changes its facing.
- A planted tower shield supplies ordinary size-5 shield protection when a represented non-missile thrown/ballistic attack path intersects the panel before the target. Use the existing shield interception, damage-stopped, durability and simultaneous-boundary procedure. One attack receives at most one shield's protection.
- In missile combat, the planted panel is an obstacle. Use continuous path/target geometry; do not substitute shared-hex membership or a guessed body volume. The attack's exact on-intersection consequence remains open pending a separate ruling because the baseline does not say whether the panel blocks without damage or takes durability loss.
- The planted shield no longer protects its bearer by equipment status. It protects along a represented path that intersects its panel. Pickup keeps the same Object ID and clears the planted-panel geometry, opacity and private planting record.
- Ground placement does not make the bearer subject to the carried tower-shield maneuver restrictions. The existing restrictions continue while the tower shield is borne.

## Implementation boundary

`OrientedPanel` provides finite vertical surface, segment, bounds and exact ballistic-curve intersection geometry and is included in native Save/Load. The native Throw resolver uses panel-path intersection for non-missile thrown trajectories. A general launched-missile Action and its combat profile are not currently in the native Action contract; missile obstacle combat therefore remains unimplemented until that executable path and the open collision consequence are specified.
