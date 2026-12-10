# Scenario 00 combat audit and feedback — PT-095–PT-100

**Authority:** owner-directed U-ACT-FULL-003 Phase 3 assignment dated 2026-12-09. This record distinguishes owner direction from bounded implementation interpretation; it does not revise R78 generally or reopen unrelated accepted Action scopes.

## Owner-directed requirements

- Scenario 00 uses a separate native configurable base Attack DC, initialized to the R78 recommended value 15. Explicit value 0 is valid and must remain distinct from a missing field. The value persists in current-format Encounter state. Other Encounter checks continue to use their own existing difficulty values.
- Ordinary attack resolution uses the native Strategy allocation once. Weapon skill informs the Strategy pool and is not added a second time to the attack result. Receipts distinguish base/effective Attack DC, circumstantial DC adjustment, attack and defense terms, final modified roll, true margin, damage and effects.
- The optional Native Calculation Ledger is objective diagnostic information for both Beings, separate from observer-owned Observation History and independent of Cheat mode. It does not alter Reality, evidence, history, time, RNG or Save state. Explanatory details remain outside structural Encounter history. The downloadable text ledger keeps one numbered physical line per Action.
- Repeatedly observed Objects retain distinct native identity labels and known possessor/equipment status. Player hover may show exact Player HP only; ordinary opponent hover remains categorical and observer-owned.
- Four page-session sound slots correspond to Player hit, Arena Being hit, Player HP crossing below zero and Arena Being HP crossing below zero. Sound presentation follows committed native events; load/rerender is silent, mute suppresses playback, custom files remain local and outside Arena Saves.

## Bounded R78 armor interpretation and unresolved tie

R78's Armors Table says that when an attack motion has multiple penetration types, use the type most effective against the target armor. For an intact armor record, the damage-stopped value directly measures protection against the wearer. The implementation therefore selects the applicable type with the lowest damage stopped and uses both hardness and stopping power from that same type.

For Dagger `P,S` against Studded leather (`P: hardness 5, stops 1`; `S: hardness 1, stops 3`), P is uniquely most effective by damage stopped. With incoming ordinary damage 2, the coherent result is armor durability loss 0 and damage past armor 1. Critical bypass remains a separate effect. The prior independent minima (`hardness 1` plus `stopping power 1`) are not an authored penetration profile and are no longer used.

**Unresolved owner rule:** when two applicable types tie for lowest damage stopped but have different hardness, R78 does not state which type supplies hardness. For example, Normal clothing has P hardness 4/stops 0 and S hardness 0/stops 0. An incoming damage value of 2 passes 2 under either type, but armor durability loss is 0 under P and 2 under S. The necessary decision is whether to prefer (a) authored weapon penetration order, (b) greatest armor damage / lower hardness, or (c) another stated tie-break. Until adopted, native resolution fails closed for this ambiguous pair. This tie does not occur for scenario 00 Dagger versus Studded leather.

## Engineering boundary

The owner-requested 15 default is a scenario configuration; it does not make 15 a universal new Encounter default. R63 precision and all unrelated combat rules remain in force. No general Object geometry, fixed-point representation, compact identifiers, append-only history redesign, NPC Generator changes, or work on scenarios 01–16 is adopted by this record.

## PT-103–PT-106 owner direction

The owner further directs runtime Attack DC editing throughout an active Encounter, with ordered effective-time persistence and immediate application at later resolution. Value 15 remains the scenario default; zero is a valid explicit value. A serialized edit changes no time, RNG, prior receipt, or pending Action.

The owner also requires four recorded WAV defaults and per-Encounter persistence of configured filenames and contents in current-format Save/Load, nonoverlapping responsive controls, and functional explicit Preview with visible diagnostics. These are Arena presentation settings and do not change native Reality, observer evidence, Action receipts, or Encounter history. Preview errors must not be overwritten with success text. This extension does not claim subjective listening or human audibility.
