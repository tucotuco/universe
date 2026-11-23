# Arena hands and equipment: decision/adoption packet

**Status:** Pending review. This packet separates current adopted Encounter rules, owner-directed implementation requirements, provisional conventions requiring explicit ratification, and future work. It is not an operative rules supplement and does not change `TASKS.md` status by itself.

## Authority and current implementation evidence

- The operative baseline is Revision 61, with effective supplements through Revision 70 and the adopted 2026-11-15/18 shield decisions. See the [consolidated operative read](../encounters/operative-encounter-rules-r70.md) and [source index](../encounters/README.md).
- R64 adopts one-second same-hex ground pickup and, as originally written, transfers an Object to carried possessions without assigning a hand.
- The 2026-11-22 owner direction now requires newly acquired Objects to be placed in physically suitable available hands or left on the ground; possessions without a represented location are legacy state only. This is a deliberate design revision requiring its effective rule text to supersede the R64 custody-only result before implementation can be called rule-conforming.
- Live native state has body-part Object IDs and possession custody but no independent functional-hand/disabled-hand facts. R64's `pickup_eligibility` checks carrying capacity and same-hex access, and atomic publication appends to possessions without a hand binding. The Arena exposes Pick up for a perceived ground Object, but no voluntary Drop Action exists. `Ready weapon` only supports an authored worn draw location; it does not wield newly picked-up weapons. R69 Ready timing is motion-specific and cannot invent pickup, Drop, regrip, or bow-nocking timing.
- Current physical archery numbers remain a candidate only: [proposed 2026-11-20 revision](../encounters/proposed-archery-revision-2026-11-20.md). No numeric archery proposal is adopted here.

## Owner-approved design requirements

These are the 2026-11-22 owner-directed target behavior, not claims about current implementation:

1. Distinguish an existing hand, a functional hand, a free hand and an available hand. An available hand is functional, unoccupied, and not incompatibly committed. An occupied hand can manipulate the Object it holds.
2. A new pickup must reserve one or two suitable functional available hands according to authored Object properties; no invisible new inventory, quiver, or container. Preserve historical unlocated possessions without fabricating a hand assignment.
3. Drop is an explicit native Action that leaves the same Object at the committed position and releases the same hand(s). Wielding an Object already held is a custody/equipment state, not another ground pickup or a sheath Draw.
4. Bow readiness uses a real nocked arrow and two functional hands; no separate Ready-plus-Nock charge. Crossbow span and load require two functional hands; a properly loaded and spanned crossbow is ready. A hand crossbow may fire with one functional hand. Loaded crossbow identity/readiness follows lawful custody transfer; bow nocked readiness does not.
5. Player inspection exposes only observer-perceptible beings, objects, custody, and equipment. Broad visible Being kind and visible weapon family are ordinary recognitions; finer type needs supported visible evidence and the observer's relevant family skill.
6. Containers and spells remain deferred. Future containers must represent external, internal, and aperture dimensions plus capacity, load, and accessibility.

## Provisional numeric conventions for explicit adoption

The owner direction deliberately leaves several Action timings open. The following values are proposals only; they must not be described as operative until adopted:

| Operation | Proposed convention | Why this is bounded | Evidence needed |
|---|---|---|---|
| Voluntary Drop | 1 second | One native boundary, same-identity release at committed position | occupied hand, interruption, conflict, cancellation, rollback, fresh-process pending/completed save |
| Same-Being regrip/swap | 1 second | Move one Object between represented functional hand slots atomically | occupied/disabled destination, conflict, rollback, save/resume |
| Bow nock | 1 second per actual arrow, using two functional hands | Makes nocking itself the bow's Ready preparation and avoids duplicate Ready timing | actual arrow ID, bow transfer invalidation, pending-save/retry, Shoot consumption |
| Crossbow loading | Existing adopted profile-specific cadence only where a rule/table already specifies it; otherwise no executable load until specified | Prevents engineering from deriving a new reload number from a proposed table | each supported launcher profile and fresh-process persistence |
| Cross-Being voluntary handover | Not proposed for implementation until the transfer Action's reach, willingness/contest, simultaneous settlement and timing are adopted | Avoids instantaneous property reassignment or a parallel contest resolver | shared-snapshot custody contention, consent, reach, cancellation and rollback |
| Opposite-handed bow | Apply R61 off-hand contribution only after establishing that the attack's operative hand and existing modifier use the same definition; otherwise preserve ordinary attack roll and leave the additional modifier pending | Avoids adding an unadopted numerical penalty | both bow orientations, handedness and skill/Ambidexterity cases against R61 tables |

### Example of the proposed bow sequence

A character with a Dagger in the right hand and a functional, empty left hand chooses Drop on the Dagger. If the proposed one-second Drop is adopted, the same Dagger appears on the ground after one boundary. The character picks up a bow into a suitable free hand under the revised one-second R64 pickup, then chooses Nock and selects a real arrow Object in the same hex. If the proposed one-second Nock is adopted, that arrow becomes the bow's nocked ammunition after one boundary; the second functional hand participates in the operation, and no separate `Ready bow` Action is charged. Shoot consumes/releases that exact arrow once. A bow's nocked state is invalidated by a change of holder; an already spanned and loaded crossbow instead retains its actual bolt and readiness through lawful custody changes.

This example does not resolve the required bow hand placement for an inherently two-hand shooting configuration, whether nocking necessarily transfers the arrow into launcher-owned state, or how held Object accounting records the bow across two participating hands. Those data contracts must be specified and tested before claiming the flow is implemented.

## Decision requested

1. Adopt or revise the proposed one-second Drop, regrip, and bow-nock conventions.
2. Specify how one-hand-held bow custody becomes a two-functional-hand shooting configuration, including exact Object/hand bindings and whether nocking places the arrow in launcher-owned readiness state.
3. Identify adopted profile-specific crossbow load timings, or adopt explicit values for profiles currently lacking a governing cadence.
4. Decide whether opposite-handed bow use maps to R61 off-hand modifier and Ambidexterity exactly as shown in the current Attack Modifier Table, or requires a separate rule.
5. Keep inter-Being transfer deferred until its native Action procedure is adopted.

## Exclusions

The physical archery profile table and the pending 2026-11-20 Shoot rules proposal remain unadopted. This packet does not adopt weapon mass, speed, deviation, collision, armor, shield, terminal-surface, or target-selection numbers. It does not implement containers, spells, elaborate biological recognition skills, or general inter-Being trade.
