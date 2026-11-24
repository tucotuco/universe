# U-ACT-FULL-003 — Arena playability and Encounter consolidation

## Problems first

Before R71 integration, native pickup used a fixed time, and ordinary Bow Nock/Shoot did not expose the adopted independently reducible timing. Those rules are now integrated as adopted Revision 71 language and implemented across native Actions, Arena HTTP controls, and shipped JavaScript. Focused native, HTTP/JavaScript, and fresh-process persistence checks pass. A human browser click-through remains **MANUAL VERIFY** because CUA could not access the locked Mac/browser; service-level tests are not reported as browser acceptance.

The program remains the sole ACTIVE U-ACT-FULL-003 entry and is still PARTIAL. The numeric physical-archery profile proposal remains separate and non-operative. No push was performed.

## Adopted rules and implementation

- **R71 Pick up:** for individual Object weight `w` and current effective lifting maximum `W`, duration is `max(1, ceil(6*w/W))` seconds; `w>W` refuses. Effective lifting capacity uses the native Strength/carrying-capacity table and represented fatigue/effective Strength. Cumulative carried load is validated separately. Same-hex access, exact Object identity, legal functional hands, contention, cancellation and no-transfer failure remain enforced. The declared duration/capacity basis is persisted and revalidated at scheduling.
- **R71 Drop/Regrip:** each is an adopted one-second Action. Drop preserves the same Object at the committed ground position. Regrip atomically moves an exact held Object between available functional hands on the same Being; crossbow loaded state persists, and a changed Bow hand configuration invalidates its Nock.
- **R71 ordinary Bow cadence:** Nock is 2 seconds and Shoot is 4 seconds before independent legal R61 Strategy timing reductions. Each has a one-second minimum. The legal pool is weapon skill plus Dexterity modifier, with triangular timing point cost; the two Actions cannot double-count points. Nock binds the exact compatible arrow held in the other functional hand. A new Nock after release is required; earliest repeated release is 2 seconds after the prior release, with no separate six-second cooldown. Other launcher profiles keep their own timing rules.
- Adopted R61 off-hand and Ambidexterity treatment, deterministic new-instance handedness, crossbow hand constraints, opaque observer-owned evidence, native persistence and accepted shield behavior remain intact. Existing legacy records lacking required facts refuse safely.

## Decision matrix

| Status | Rules/mechanics | Treatment |
|---|---|---|
| **Adopted and implemented** | R71 effective-capacity-scaled pickup, one-second Drop/Regrip, independent ordinary-Bow Nock/Shoot timing and two-second minimum repeat cycle; R61 off-hand/Ambidexterity; R69 timing authority | Native and served HTTP/JavaScript paths are exercised. Exact identity, hands, observer-safe controls and Save/Load are preserved. |
| **Implemented, with manual acceptance remaining** | Human-visible Arena click-through of pickup, Drop, Bow/arrow preparation, Nock/Shoot, inspection and file Save/Load | **MANUAL VERIFY** only; no browser PASS is claimed. |
| **Separate and deferred** | Physical launcher/ammunition energies, mass/precision/reach profile changes; unsupported injury hand transitions, Give/Trade, containers/quivers/Stow and other unsupported operations | Existing physical-archery numerical proposal remains non-operative. No new rule is inferred. |

## Verification evidence

Commands use the repository virtual environment and the independent `npc-generator` dependency:

- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_pickup_timing_r71 tests.test_arena_ground_pickup -v` — **14 passed** (8.628 s).
- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_native_draw_persistence.NativeDrawPersistenceTests.test_r71_long_pickup_round_trips_mid_action_in_fresh_process tests.test_native_draw_persistence.NativeDrawPersistenceTests.test_headless_pickup_contention_restores_without_duplicate_custody -v` — **2 passed** (4.076 s).
- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_canonical_shoot -v` — **28 passed** (176.812 s), including ordinary-Bow cadence, exact nocked ammunition, launcher variants, fresh-process continuation and rollback/retry regressions.
- `PYTHONPATH=../npc-generator:src:examples:tests .venv/bin/python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_ready_delay_http_controls_and_visible_motion_timing tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_actual_shipped_javascript_runs_fresh_authored_draw_scenario -v` — **3 passed** (43.756 s).
- `PYTHONPATH=../npc-generator:src:examples:tests .venv/bin/python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_http_visible_object_selection_pickup_and_custody_use_native_action -v` — **1 passed** (0.902 s).
- Additional selected rollback, fresh-process, R71 cadence and geometry regressions — **4 passed** (15.530 s).

An initial browser-test invocation used an outdated unittest class name and did not run the tests; the corrected command above is green. The earlier full HTTP/JavaScript suite's historical count is not used as current R71 evidence.

### Manual browser click-through

Start the generated Arena from the repository root:

```sh
PYTHONPATH=../npc-generator:src:examples .venv/bin/python -c 'from arena_web import serve_local; from arena_browser_session import GeneratedArenaSession; serve_local(8769, session=GeneratedArenaSession())'
```

Open `http://127.0.0.1:8769/` and:

1. Generate the ordinary equipped Arena; inspect a hex and the own Being/perceived opponent and equipment.
2. Select the carried Dagger and Drop it; confirm the same Object appears at the current ground position.
3. Pick up a same-hex ground Object and observe the reported 1–6 second duration. Advance through its completion boundary; separately confirm an overweight choice refuses.
4. Acquire a compatible Bow and arrow into separate functional hands. Nock the exact arrow, observing the base 2-second timing or any valid selected timing reduction, then Shoot and confirm the selected arrow identity is consumed.
5. Save a `.uarena`, reload it through the browser, and inspect hand custody and ongoing projectile state.

Record the human result as MANUAL PASS/FAIL; native or HTTP checks do not substitute for this click-through.

## Disposition and audit

R71 is an effective adopted source indexed by the Encounter README and operative-rules generator; the consolidated read is generated as Revision 71. `TASKS.md` remains the sole program status register; `ACTIVE-PROGRESS.md` is derived and concise. U-ACT-FULL-003 remains ACTIVE/PARTIAL pending its broader acceptance and human browser gate. Existing staged CAP deletions/THROW archive rename and unrelated untracked user data were preserved. No push or history rewrite occurred.
