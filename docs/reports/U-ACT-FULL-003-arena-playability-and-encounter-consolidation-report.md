# U-ACT-FULL-003 — Arena playability and Encounter consolidation

## Progress toward the Universe goal

U-ACT-FULL-003 remains the sole ACTIVE/PARTIAL program. This execution closes the ordinary hand-to-hand pickup/Drop/wield route and integrates actual generated-Arena Bow and Crossbow preparation, observation, combat, and portable Save/Load. It does not claim coordinator acceptance or finish all adoption/browser gates.

## Problems first

- **Verified and implemented:** ordinary R64 Pickup previously left Objects in possession without a hand; the normal generated Arena could not free an occupied hand or use a picked-up weapon. Native hand-aware Pickup/Drop/wield and UI controls are now present, with rollback and fresh-process persistence evidence.
- **Remaining native capability:** same-Being hand-to-hand regrip has no separate native Action. The loaded Crossbow hand/custody changes currently covered use the adopted Wrest procedure between Beings; no explicit same-Being regrip timing/data contract has been adopted.
- **Rule adoption still open:** native Drop and ordinary Bow Nock use one-second durations as provisional implementation conventions. New physical-archery numbers remain candidates. Handed-Bow orientation and mapping to R61 off-hand/Ambidexterity modifiers have no complete data/behavior contract. `unavailable_body_parts` is enforced when present, but no adopted injury transition populates it. Details and exact adoption requests are in the [equipment decision packet](../design/U-ACT-FULL-003-arena-equipment-adoption-packet-2026-11-22.md).
- **Human UI limitation:** executable HTTP and shipped-JavaScript tests passed, but the computer-use bridge exposed no controllable browser session. Human browser acceptance is **MANUAL VERIFY**, not PASS.
- **Deferred:** same-Being regrip, consensual cross-Being trade, somatic spell actions, containers/quivers/stowing, injury-to-disabled-hand rules, and detailed subtype-recognition mechanics are not claimed complete. Adopted shield/buckler rules were reused without reopening shield architecture.

## Accomplishments

- Added native functional/available-hand resources, explicit unavailable-hand state handling, one/two-hand pickup eligibility, size-aware weapon holding, hand reservation and observer-safe custody diagnostics. The exact ground Object enters the hand(s); objects do not appear in an invisible pack.
- Added transactional one-second voluntary Drop of the same held identity at the committed position. New pickup directly wields a weapon through its native hand binding; no duplicate Equip or sheath-Draw time is charged.
- Connected Bow Nock to an exact compatible arrow held in the other functional hand; Shoot consumes that identity. Crossbow Span/Load require two functional hands; a Hand crossbow fires with one. Repeating-magazine and loaded-bolt identity persist. Existing Wrest can transfer a loaded Hand crossbow without losing its readiness.
- Changed authored archery scenarios to start with native hand-held launcher/ammunition, real magazine custody, or separately selectable ground reserve ammunition. The ordinary generated HTTP path covers pickup, nock, observed-target Shoot, flight persistence, second-arrow pickup and fixed-location fire.
- Updated generated Arena hand/equipment projection and normal page Drop control. Existing observer-safe broad Being/equipment recognition and the layered hex inspector are exercised by the browser suite; actual human click-through remains unverified.
- Updated [`TASKS.md`](../../TASKS.md), the derived [`ACTIVE-PROGRESS.md`](ACTIVE-PROGRESS.md), and the separate pending adoption packet. The consolidated adopted R61–R70 read at [`operative-encounter-rules-r70.md`](../encounters/operative-encounter-rules-r70.md) was reused; it was not rewritten or promoted with candidate archery rules.

## Acceptance matrix

| Gate | Status | Evidence / remaining work |
|---|---|---|
| Same-hex hand-aware pickup and basic eligible one-/two-hand custody | VERIFIED | Focused pickup tests cover exact Object custody, both hand slots, unusable hand refusal, simultaneous eligibility, publication rollback and carried projection. Quantitative mass/bulk criteria remain bounded to authored requirements and adopted weapon size. |
| Voluntary Drop and pickup-to-wield | VERIFIED in code/tests; timing pending adoption | Native Drop resolves the same held identity at committed position; UI exposes it for held Objects. One-second duration is provisional. |
| Bow Nock and exact-arrow Shoot | VERIFIED | Ordinary generated HTTP workflow, actual Nocked identity, target-observation samples, exact projectile release and persisted continuation. One-second Nock is provisional. |
| Crossbow constraints and readiness | VERIFIED | Two functional hands required to Span/Load even Hand crossbow; Hand crossbow Shoot uses one held hand; six-bolt Repeating loadout, exact ammo, and loaded Crossbow transfer through Wrest tested. |
| Same-Being hand-to-hand regrip | NOT IMPLEMENTED | Needs an adopted timing/action contract and native implementation. Drop + re-Pickup is not represented as an atomic regrip. |
| Injury-aware hands | PARTIAL | Existing native unavailable-hand state gates actions and is checkpointed; no adopted damage-to-hand-function rule exists. |
| Hex inspection, visible equipment and privacy | VERIFIED by integration tests | Generated page projection, opaque handles, shield/armor family icons, direct Being inspection and observer-scoped contents. Human browser click-through remains MANUAL VERIFY. |
| Portable state, rollback and reproducibility | VERIFIED for exercised states | Exact hand custody, bow readiness/arrow identity, magazine/readiness, projectile flight, observations and checkpoint validation covered in fresh-process workflows. Regrip state cannot be tested until implemented. |
| Encounter rule consolidation/provenance | VERIFIED (documentation) | R61 through effective R70 plus adopted dated shield supplements remain consolidated at the existing canonical location. Candidate archery remains separate. |
| Overall U-ACT-FULL-003 acceptance | OPEN / ACTIVE-PARTIAL | Regrip, handed-bow rule/data mapping, any injury rule adoption, remaining physical-archery adoption and human browser verification remain. |

## Rule status and decisions

R61–R70 and the 2026-11-15/18 shield supplements remain the operative sources. Owner-directed hand-aware custody is implemented but still needs effective rule text to supersede R64's possession-only treatment. Drop and Nock use transparent one-second provisional conventions. The exact proposed regrip is a one-second atomic same-Being transfer between functional unreserved hands, preserving a loaded/spanned Crossbow and invalidating Bow Nock when its two-hand configuration changes. Handedness should invoke the already adopted modifier only after its applicable-hand mapping is specified; no new numeric penalty is introduced. Archery projectile/weapon numbers remain pending in the existing candidate document.

The separately adopted magic-shield example is preserved in the packet: for a +3 Medium shield with ordinary size/timing 3, allocation 1-to-size and 2-to-timing gives effective size 2 and one-second Block (`max(1, 3 − 1 − 2)`); Active Block's adopted +1 interception and +2 stopped damage remain; durability uses effective size 2, and per-round attack capacity remains table size 3. This is reference to the adopted shield supplement, not a reopened decision.

## Tests and verification

- `PYTHONPATH=src:examples:tests:../npc-generator python -m unittest tests.test_arena_ground_pickup tests.test_arena_voluntary_drop tests.test_arena_ready_weapon` — **PASS**, 48 tests, 84.886 s.
- `PYTHONPATH=src:examples:tests:../npc-generator python -m unittest tests.test_generated_arena_browser` — **PASS**, 84 tests, 193.195 s. This includes executable JavaScriptCore runs of the shipped Arena JavaScript and generated HTTP Save/Load workflows.
- `python -m py_compile` on all edited Python modules and tests — **PASS**. `git diff --check` — **PASS**. Repository-wide `python -m compileall -q src tests examples` still stops on the untouched, pre-existing `src/location.py:57` `IndentationError`; changed files compile independently.
- `TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles` — included in the 84-test cohort; exact generated Shortbow/ammunition handles, Nock, tracked Shoot, saved in-flight continuation and fixed-location follow-on fire pass.
- `PYTHONPATH=../npc-generator:src:examples python -c 'from arena_web import serve_local; from arena_browser_session import GeneratedArenaSession; serve_local(8769, session=GeneratedArenaSession())'` — server launch verified; HTTP GET `/` returned 200 and included the hex inspector and Drop control. Port 8767 was occupied. This is serving evidence only, not human browser acceptance.
- Manual browser: **MANUAL VERIFY**. CUA reported no browser control session and native pipe unavailable. Launch from the repository root with the command above, visit `http://127.0.0.1:8769/`, then use the ordinary Generate → inspect hex → Pick up/Drop → Bow + arrow → Nock → Shoot → Save/Load controls. No human click-through is claimed.

## Paths, repository state and next

Implementation: `src/hand_resources.py`, `src/being.py`, `src/activities.py`, `src/action.py`, `src/action_evaluation.py`, `src/action_settlement.py`, `src/atomic_publication.py`, `src/arena_browser_session.py`, `src/arena_perception.py`, `src/arena_authored_archery_scenario.py`, `src/checkpoint_arena_perception.py`, `src/checkpoint_fields.py`, `src/encounter_inspection.py`, `src/scheduling.py`, `src/transactional_progression.py`, `src/weapon.py`, `src/config/beings.tsv`, and `examples/arena_web.py`. Focused tests and browser harness are in `tests/test_arena_ground_pickup.py`, `tests/test_arena_voluntary_drop.py`, `tests/test_arena_ready_weapon.py`, `tests/test_being.py`, `tests/test_generated_arena_browser.py`, and `tests/arena_browser_js_harness.swift`. The rules packet, `TASKS.md`, and active progress are listed above.

Repository audit at start of this continuation: branch `main`, local HEAD `9c3c4af001f3889c745fe77503326b387ab88a39`, local `origin/main` snapshot `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. The implementation/test commit is `178235f0aeec9f122e2131cfc1a741dad6db4d9c` (`Implement hand-aware Arena equipment workflow`). A separate docs-only commit contains this report, packet, task-register and progress updates. No push or history rewrite was performed; `origin/main` remains the local snapshot, not evidence of publication. Pre-existing staged CAP deletions and THROW archive rename, plus untracked user-supplied install/assignment/design files, were kept outside the assignment commits. The shared index was refreshed only for the exact committed paths after using isolated indexes.

**Where we stand:** the normal generated hand pickup/Drop/wield/Bow workflow and supported Crossbow custody workflow have executable integration evidence; U-ACT-FULL-003 remains ACTIVE/PARTIAL. Next: adopt/implement same-Being regrip and settle handed-Bow mapping, decide any injury functional-hand rule, perform the documented browser click-through, then request coordinator acceptance. No push occurred.
