# U-ACT-FULL-003 — Arena playability and Encounter consolidation

## Problems first

The earlier implementation had no native same-Being Regrip, no deterministic Bow orientation/preference, and the R61/R69 Bow timing was charged as a six-second Shoot after a separate Nock. Test fixtures also sometimes shot an arrow other than the Bow's recorded Nock Object. Those gaps are corrected here: Regrip is a native same-Being Action, new Bow/Being handedness is deterministic, Nock binds the exact missile, and a normal six-second Bow cadence is split into two seconds Nock plus four seconds Shoot. Strategy can shorten preparation, while release-time checks preserve R61's between-release interval.

`U-ACT-FULL-003` remains ACTIVE/PARTIAL and is not accepted. The hand-aware R64 pickup extension, one-second Drop/Regrip timing and explicit Nock/Shoot split still need owner adoption as Encounter text. Physical archery values remain in their separate proposal. CUA could not control a browser: native app access reports the Mac locked and browser access reports the native pipe unavailable. Browser status is **MANUAL VERIFY**.

## Completed implementation

- Native exact-identity Pick up, Drop, wield and Regrip use common-snapshot Actions, hand availability/reservations, atomic publication and rollback. Regrip moves one held Object between two available functional hands on the same Being; it does not duplicate or replace identity/custody. It preserves loaded Crossbow state and clears ordinary Bow Nock when the hand configuration changes. Same-Being Regrip has pending/completed fresh-process persistence coverage.
- Ordinary generated-Arena ground pickup-to-attack now covers Dagger, Longsword and two-handed Greatsword through native pickup, motion-specific preparation and a real native strike. Hand state, observer evidence and the selected weapon's Object ID are used throughout.
- New Bow instances have deterministic right-handed orientation; generated Arena Beings have deterministic right-hand preference. Off-hand Bow use applies the adopted R61 off-hand modifier unless Ambidexterity applies. Legacy Bow orientation without the field is unknown and refuses safely instead of being randomized.
- Ordinary Bow Nock uses two functional hands and the exact held compatible arrow; no extra generic Ready Action is required before Shoot. Shoot releases that same Object once. Six-second R61 Bow cadence is represented as two-second Nock plus four-second Shoot, consistent with R69's one-third ready interval; cadence validation constrains successive release times. Other profile timings remain candidate engineering data.
- Crossbow behavior remains: Span/Load require two functional hands, including a Hand crossbow; Hand-crossbow Shoot needs only the one launcher hand. Loaded identity and readiness through lawful Wrest transfer, repeater magazine identity, shields, observer privacy, Arena projection and native persistence are preserved.
- Physical-archery mechanics and estimates remain in the distinct 2026-11-20 proposal. The adopted shield architecture and 2026-11-15/18 supplements were reused without reopening them.

## Decision matrix

| Status | Rules/mechanics | Current treatment |
|---|---|---|
| **Adopted** | R61 Bow between-release cadence; R61 off-hand −3 Dexterity; R61 Ambidexterity; R69 one-third weapon readying; existing shield supplements | Preserved. The Bow attack check applies the adopted off-hand modifier; Ambidexterity suppresses it. The native cadence compares release boundaries. |
| **Implemented provisionally** | Hand-aware R64 Pickup; voluntary Drop; same-Being Regrip; explicit Nock/Shoot split | Native and tested. Drop and Regrip take one second provisionally. Nock is two seconds and Shoot four seconds for a six-second Bow cadence; the explicit split is consistent with R61/R69 but needs direct owner adoption. Hand-aware pickup also needs formal R64 source adoption. |
| **Deferred / still proposed** | Injury-to-disabled-hand transition; consensual cross-Being Give/Trade; physical launcher/arrow energies, reach and trajectory assumptions; other unsupported siege operations; general containers, quivers and Stow | No unsupported action or hidden storage is inferred. The physical-archery proposal remains separate and non-operative. Existing lawful Wrest transfer remains supported. |
| **Manual verification** | Human click-through in a real browser, including Save/Load | **MANUAL VERIFY**; click-through steps below. No browser PASS is claimed. |

## Verification evidence

Verification results:

- Native hand/equipment suite — `PYTHONPATH=src:examples:tests:../npc-generator python -m unittest tests.test_arena_ground_pickup tests.test_arena_voluntary_drop tests.test_arena_ready_weapon`: **51 passed / 104.574s**.
- Native Shoot, R61/R69 cadence, exact missile identity and rollback suite — `PYTHONPATH=src:examples:tests:../npc-generator python -m unittest tests.test_canonical_shoot`: **27 passed / 146.783s**. The added actual Shoot bonus regression `test_offhand_bow_applies_r61_penalty_and_ambidexterity_removes_it` also passes (**1 / 3.224s**).
- HTTP and shipped-JavaScript integration — `PYTHONPATH=src:examples:tests:../npc-generator python -m unittest tests.test_generated_arena_browser`: **84 passed / 206.339s**. The three initially affected feature/HTTP timing cases also passed when rerun together (**3 / 70.671s**).
- The Regrip regression independently restores the pending transition in a fresh OS process, verifies exact hand/Object identity, and injects publication failure before a deterministic retry. The Shoot suite covers fresh-process pending/post-impact continuation and injected release/impact publication rollback with deterministic retry.
- Changed Python files compile and `git diff --check` passes. No broad unrelated suite is claimed.

### Manual browser click-through

From `/Users/johnwieczorek/Projects/universe`, run:

```sh
PYTHONPATH=../npc-generator:src:examples python -c 'from arena_web import serve_local; from arena_browser_session import GeneratedArenaSession; serve_local(8769, session=GeneratedArenaSession())'
```

Open `http://127.0.0.1:8769/` in a browser, generate the normal Arena, click a hex background and inspect the observer-visible contents, select a reachable ground weapon and Pick up, Drop it, pick up a Bow and a compatible arrow into separate hands, inspect the own Being and a perceived opponent, Nock and Shoot, then Save and Load the `.uarena`. Record MANUAL PASS/FAIL after observing those controls and restored state in the browser.

## Disposition

No new assignment ID was created; the existing U-ACT-FULL-003 remains the sole ACTIVE program. The assignment has not been accepted or marked DONE. No GitHub push or history rewrite occurred. Pre-existing staged CAP deletions/THROW archive rename and unrelated untracked install/design/assignment files are preserved.
