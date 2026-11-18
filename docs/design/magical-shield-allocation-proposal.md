# Proposed magical-shield bonus and per-Action allocation

**Status: proposal only; not adopted.** The current rule says magic shields have a +1…+5 bonus; for each Action, the bonus may be distributed to diminish shield size and/or timing. A magic weapon must have a bonus at least as high as the magic shield's to damage that shield, and nonmagical weapons cannot damage it. The rule does not define the unit of reduction, minimum values, or how the choice changes related Action timing and multi-shield capacity.

## Recommended point mapping

For each Action that uses a magic shield, the controller declares two nonnegative integers:

- `size_points`: each point lowers effective shield size by 1.
- `timing_points`: each point lowers the shield-derived timing by 1 second.

The sum cannot exceed the shield's numeric magic bonus. Effective size and timing are each floored at 1; points beyond those limits are left unused. The choice belongs to that Action only and must be made before any outcome roll. There is no automatic allocation.

Effective size is used for that Action's passive interception threshold, damage stopped, and shield durability calculation. Active Block retains its adopted +1 interception size and +2 damage stopping bonus on top of that Action's effective size; durability loss uses the effective size and does not include Block's temporary +2. For passive multi-shield allocation, the existing per-round attack capacity remains the shield's unmodified table size; a per-Action size reduction changes protection on the selected attack, not how many distinct attacks the shield may be assigned that round.

When an Action's ordinary timing is defined from shield size, first substitute the effective size, then subtract `timing_points`, and floor the result at one second. For an action with an independent timing rule, only a timing explicitly derived from that shield can be reduced. Don/Remove timing, Shield Bash timing and other multipliers need action-specific review before this rule can be implemented consistently.

## Worked example: +3 medium shield used to Block

A medium shield has table size 3, and Block ordinarily takes one second per shield-size point, so it normally takes 3 seconds. Its owner assigns one bonus point to size and two to timing:

1. Effective size is `max(1, 3 − 1) = 2`.
2. Block's size-derived starting time becomes 2 seconds.
3. Effective Block time is `max(1, 2 − 2) = 1` second.
4. Against a successful incoming attack, passive protection uses size 2. Active Block then applies the rule's +1 effective interception size and +2 stopped damage; durability loss is still measured above effective size 2.
5. The shield's +3 remains its magic durability threshold for the attacking weapon: a +2 weapon cannot damage it, while a +3 or higher weapon may. Nonmagical weapons still cannot damage it.

The owner may choose a different split on the next Action. For example, spending all three points on size keeps the full 3-second Block but lowers the effective size to 1. Spending all three on timing keeps size 3 and can reduce the 3-second Block to the one-second minimum.

## Native data and Save/Load proposal

- Replace a magic Boolean as the only fact with an explicit enhancement value from 0 (nonmagical) through +5; values +1…+5 are magical. A legacy object with `is_magical=True` but no numeric value remains **unknown**, not +1. It keeps the current nonmagical-weapon immunity and refuses magic-versus-magic durability decisions until the value is authored.
- Store the size/timing split with the native Action or its shield-protection allocation, keyed to the shield Object ID and the Action identity. Validate integer nonnegative values, bonus budget, one assignment per shield/action, and legal effective minima before drawing RNG.
- Keep the per-Action allocation and numeric item bonuses in strict native Save/Load. Arena presents the split to the defender through opaque handles and commits it with the same zero-time/no-capacity-cost defense choice as shield attack allocation.
- Resolve every assigned attack against the common pre-Action shield snapshot; collect durability effects by Object ID and publish them atomically. A weapon's comparison bonus affects whether it may damage the shield, not the incoming attack's accuracy or damage.

## Decisions requested before implementation

1. Adopt or revise the one-point-per-size / one-second-per-timing mapping, including the one-second minimums.
2. Confirm that per-Action size reduction changes that attack's protection and durability threshold but leaves the supplement's per-round attack capacity at table size.
3. Define whether timing reductions apply to Don/Remove multiples and Shield Bash, or only to Actions whose timing is directly derived from shield size (the example uses Block).
4. Confirm that legacy `is_magical=True` with no numeric value remains unknown and fail-closed for magic-versus-magic durability.
