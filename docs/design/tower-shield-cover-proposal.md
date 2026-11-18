# Proposed tower-shield ground cover model

**Status: proposal only; not adopted Encounter rules.** The active rule in the Shields section says a tower shield may be stood on the ground for cover, but does not define how it is placed, its complete 3-D extent, what attacks it covers, or the resulting attack/durability effect. No code may treat this proposal as operative until adopted.

## Recommended narrow model

1. **Placement:** a Being carrying a tower shield may spend one second to plant that same Object at its current location. The transition removes it from carried custody and records a ground anchor plus a horizontal facing chosen from the Being's current six-way Encounter facing. Placement is atomic and uses the existing native Object identity. Picking it up later is a separate ordinary Object pickup operation.
2. **Panel extent:** model the planted shield as a vertical, opaque rectangle resting on the ground. Use the table's 5 ft length as panel height and propose 2.5 ft as panel width. Its ground anchor is its center; its front normal is the chosen horizontal facing. The 2.5 ft width is a proposed value because no tower width is present in the adopted table.
3. **Cover test:** use authoritative continuous 3-D coordinates. For a targeted attack with a represented straight centerline, the panel provides cover exactly when that line intersects the finite rectangle before reaching the selected target point. Do not infer coverage from a shared hex or from an unrepresented body volume. If a path/impact trajectory or target extent is unavailable, preserve a reasoned refusal instead of inventing an intersection.
4. **Consequence:** an intersecting attack is eligible for the ordinary passive-shield procedure against the planted tower shield: size 5, normal shield interception roll, ordinary damage stop, durability loss, and critical-damage bypass. The tower remains in place and can cover later attacks while its native HP stays positive. Same-boundary attacks use the shared pre-action snapshot and commit durability together.
5. **Scope:** planting is not wielding, so the tower maneuver prohibition while borne does not apply after placement. A planted tower shield is not simultaneously borne or passively available to protect its owner's body; its panel covers only attacks whose represented path actually intersects it. No automatic rotation, body-scale coverage, or undocumented armor/skill modifier is introduced.

## Adoption decision requested

Adopt or revise each proposed parameter: one-second placement; 5 ft by 2.5 ft vertical panel; ground-center anchor and six-way facing; finite-panel continuous-path intersection; standard size-5 passive interception and durability; and no protection when the Being leaves the panel path. If the preferred cover consequence is instead a miss/attack penalty or a different shield-hit rule, that consequence must be stated because the adopted text does not select among them.
