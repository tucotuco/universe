# Encounters — adopted hand, Object and Bow timing decisions (revision 71)

**Owner decision date:** 2026-11-23
**Status:** **ADOPTED by rules owner**. Install into the live `universe` repository, register in `docs/encounters/README.md`, and include in the generated consolidated operative rules. If revision 71 is occupied in the live repository, use the next unoccupied revision and preserve this decision date and substance.
**Scope:** Replaces only the inconsistent provisions identified below. All other previously adopted Encounter provisions and subsequent adopted dated shield supplements remain effective. The separate 2026-11-20 physical-archery energy, projectile and table proposal is **not** adopted by this decision.

## 1. Pick up — effective Strength-dependent Action timing and hand custody

A Being can attempt to **Pick up** a free, accessible ground Object only when the Being has sufficient effective lifting capacity, suitable functional and uncommitted hands, and satisfies the Object's bulk, shape, size and other applicable handling restrictions. A hand that is empty but unable to manipulate is **not** available. When pickup succeeds, the same Object enters the appropriate hand or hands of the Being; it does not enter an invisible inventory or automatically appear in a sheath/container. A weapon acquired in an appropriate holding configuration is wielded; **Draw from a sheath is not required** merely because it was picked up. Pickup alone does not supply any separate motion-specific Ready benefit, loaded ammunition, or equipment benefit beyond lawful holding.

**Timing:** Let `W` be the Being's **current effective maximum liftable weight** in pounds, determined by the established Strength/Carrying Capacity rules, and `w` the individual Object's weight in pounds. For an otherwise eligible lift, the native Pick up Action's ordinary duration is:

`T_pickup = max(1, ceil(6 * w / W)) seconds`.

If `w > W`, the Object cannot be picked up; a time of six seconds must never make an otherwise impossible lift possible. For valid `0 <= w <= W` and `W > 0`, the duration is always an **integer from 1 through 6 seconds**. Use the exact values for threshold comparisons rather than rounded display weights. Separately enforce the existing total carried-load limit, physical suitability and hand/resource restrictions. Do **not** substitute total current carried load for the individual Object's `w` in this timing ratio. Any requirement for two hands or more than the Being can supply remains a separate physical eligibility question.

**Example, `W = 60 lb`:**

| Individual Object weight | Pick up time |
| --- | ---: |
| 0 through 10 lb | 1 second |
| Greater than 10 through 20 lb | 2 seconds |
| Greater than 20 through 30 lb | 3 seconds |
| Greater than 30 through 40 lb | 4 seconds |
| Greater than 40 through 50 lb | 5 seconds |
| Greater than 50 through 60 lb | 6 seconds |
| Greater than 60 lb | Ineligible |

This **supersedes revision 64's universal one-second Pick up duration** and its custody-only/no-hand destination, while retaining its other same-hex post-movement/pre-Action access, contention, interruption, Object identity and atomic-resolution rules unless expressly changed here. Timing is determined by the Being's actual effective lift limit, not by a fixed universal constant. Do not introduce Combat Strategy timing reductions for Pick up merely by analogy with attacks; no such modification is adopted by this decision.

## 2. Functional, free and available hands

- **Functional**: physically able to perform the manipulation, accounting for any already-modeled disability, injury, restraint or other limitation.
- **Free**: not holding an Object.
- **Available for a new unrelated manipulation**: functional, free, and not reserved/committed to an incompatible Action.
- A functional hand **already holding a particular Object** may be involved in manipulating that same Object; it is occupied, not freely available for an unrelated Object.

Operations claim the actual hand resources they use. A small Object can require one available hand; a larger or unwieldy Object can require both hands; an excessively heavy, large or unwieldy Object is ineligible. Use existing adopted size/weight constraints and explicitly represented handling facts; do not manufacture arbitrary bulk thresholds or functional-hand injury consequences that are not yet governed by a rule. This common hand-resource model is also intended for future somatic spell components, which are not being implemented now.

## 3. Voluntary Drop and same-Being Regrip

**Drop Object — 1 second.** A Being voluntarily releases one Object lawfully held in its hand(s). On successful completion, that **same Object identity** becomes a free ground Object at the Being's committed position; its prior hand occupancy is released. Drop is an ordinary native Action subject to the Encounter's scheduling, common-snapshot, interruption, conflict, rollback and Save/Load rules. A Being cannot Drop an Object it does not hold. No arbitrary new carried state is introduced.

**Regrip — 1 second.** A Being transfers one held Object from one eligible hand to another eligible functional, unreserved, unoccupied hand **of that same Being**, preserving Object identity and lawful custody. The change is atomic and respects physical handling requirements and competing hand commitments. It is not a cross-Being trade or instantaneous free transfer. A loaded/spanned crossbow retains its actual loaded state on a lawful Regrip. A nocked ordinary bow loses its Nock preparation if the required holder/hand configuration changes; no arrow or loading state is invented or duplicated. Ordinary multi-hand holding and reconfiguration must obey represented resource constraints.

These Action timings are **adopted**, replacing the formerly provisional one-second conventions.

## 4. Ordinary Bow Nock, Shoot and timing reductions

For an **ordinary bow**, Nock is its preparation for firing an actual compatible arrow. **Nock is the Bow's applicable readiness preparation, not an extra operation added after a separate mandatory Ready Action.** The same arrow is identified through Nock and subsequently released by Shoot. Preparation requires two functional hands in the required configuration. An ordinary bow's nocked configuration is not a separately transferable loaded launcher state. A crossbow's spanned/loaded state, by contrast, is physical state of its actual launcher/ammunition and can remain with the launcher when lawfully transferred. Spanning/loading **any crossbow, including a Hand crossbow, requires two functional hands**; firing a Hand crossbow requires only the suitable hand holding it, subject to other weapon-specific rules.

For the ordinary Bow shooting cycle, the **unmodified** times are:

- **Nock:** 2 seconds.
- **Shoot:** 4 seconds.
- **Total unmodified Nock → Shoot cycle:** 6 seconds, consistent with the established R61 six-second bow cadence and the R69 one-third preparation principle.

**Each is a separate Action eligible for its own lawful skill/Combat Strategy timing allocation.** Apply the established R61 Timing rule: for `k` seconds of reduction, the strategy-point cost is `1 + 2 + ... + k = k(k+1)/2`, using the proper available points and existing allocation limits for **that Action**. Do not count a skill level a second time after it has contributed to the Action's Strategy pool. Combat bonus/skill-based timing adjustments apply separately to Nock and to Shoot when their existing rules authorize them; do not carry a spent allocation forward or double-apply a single modifier. Neither Action can take less than **one second**.

Consequently, with sufficient legal timing reductions, the fastest possible repeat Bow cycle is **1 second Nock + 1 second Shoot = 2 seconds between successive releases**. The previous six-second unmodified between-release value is **not an independent immutable cooldown or minimum** that defeats legitimate timing improvements; check cadence against the correctly modified sequence of completed Actions. An arrow prepared before the first shot may shorten that first-shot wait, but after releasing it, a new arrow requires a new Nock; repeat releases cannot occur faster than two seconds through overlapping or zero-duration Bow Actions. Respect hand resource conflicts and one-second simultaneous native resolution.

**Illustration:** Nock (2 s) + Shoot (4 s) = 6 s, unmodified; Nock (1 s) + Shoot (3 s) = 4 s if the Being lawfully funds one second of reduction on each Action; Nock (1 s) + Shoot (1 s) = 2 s with sufficient separate allocations. Other bow/launcher profiles with distinct documented timings remain governed by their own adopted data and future approved rules; do not silently assign these ordinary Bow numbers to every type of launcher.

This **supersedes any interpretation of R61's Bow T=6 as an unmodifiable post-release cooldown** and resolves R69 Ready's relationship to ordinary Bow Nock. It does **not** adopt the separate pending projectile-energy, precision-targeting, dispersion or full archery-table numerical proposal.

## 5. Bow handedness, skill and other physical limits

Ordinary bows have a definite **left- or right-handed orientation**, and Beings have actual dominant-hand facts when known. Normally a right-handed archer draws the string with the right hand and holds an appropriate right-handed bow with the left; reverse for a left-handed archer. Using an oppositely handed ordinary bow is permitted where physically possible, with the **existing adopted off-hand Dexterity penalty** (R61: −3) and the existing Ambidexterity exception; do not invent another numerical wrong-handedness penalty. New and explicitly authored equipment must support both bow orientations and Beings with either dominant hand. Preserve unknown legacy data as unknown rather than randomly rewriting historical state.

Missing bow proficiency does **not** alone prohibit holding, nocking or trying to shoot a compatible ordinary bow. Untrained use follows existing level-zero/ordinary attack rules; genuine physical limits, prerequisites and specific exceptions still apply.

## 6. Recognition, interface and explicitly deferred mechanics

The player may inspect an observable hex's occupants and Objects subject to observer-owned evidence; selecting a Being's existing map circle still opens its Being inspector. Display recognizable broad physical Being kind and recognizable visible weapon family/held equipment/donned armor and shield where observation supports them, without leaking exact XP, class, skill ranks, hidden source state or unseen Objects. More specific Being/weapon identification requires relevant knowledge and genuine visible evidence; where unsupported, report unknown rather than granting omniscience. Use distinct, consistent category icons including **armor**.

**Deferred:** a fully specified injury-to-disabled-hand transition, general Stow/sheath/backpack/quiver mechanics, consensual trade, somatic spell Actions, sophisticated species-subtype recognition, and general siege-crew operations. Future containers require **external, internal and aperture/opening dimensions** in addition to capacity, mass and access characteristics. These deferred matters do not authorize invisible Object storage now.

## 7. Authority, preservation and conformance

Implement and document these approved rules in the current Encounter version chain. Preserve historical source documents verbatim; update the effective `docs/encounters/README.md` precedence and the derived consolidated operative rules using their actual build tool. Modify native Action definitions, scheduler, Arena projection and persistence where necessary to conform. All new behaviors must remain deterministic, use the native one-second Action boundaries and common frozen snapshot, preserve Object identity, protect observer privacy, and roll back atomically on exceptional failures.

The current existing `U-ACT-FULL-003` program stays ACTIVE/PARTIAL pending final browser verification and coordinator acceptance. This adoption does **not** itself approve the separate physical-archery numerical proposal or a GitHub push.
