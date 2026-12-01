# U-ACT-FULL-003 — consolidated Phase 3 engineering delivery

**Disposition:** PT-022–PT-030 implemented and engineering-verified. Return to **OWNER VERIFY**. No browser walkthrough or owner gameplay acceptance is claimed. U-ACT-FULL-003 remains **NOT YET ACCEPTED** as a whole. Phase 1 and Phase 2 remain coordinator-accepted at R77/R78; all 65 canonical Action scopes remain DONE (bounded). No push occurred.

## Assignment and current state

- **PT-023 decision needed:** for target-free Follow, what distance and measurement semantics establish ordinary contact reach, including whether/how one-yard hex adjacency applies? The adopted rules do not define a generic value. Follow uses the native target identity and current observer evidence, approaches under ordinary movement/occupancy constraints, and explicitly reports that generic contact reach is undefined. Only exact co-location is treated as established contact; occupied targets cannot be overlapped. A melee-associated approach instead uses that selected Action's adopted reach. No reach value was inferred.
- The owner should verify the shipped interface and playtest results below. Prior PT-002, PT-003, PT-005 and PT-006–PT-016 remain OWNER VERIFY; PT-004 and PT-017–PT-030 are engineering-delivered for verification. PT-001 was owner-confirmed.

## Action closures and adopted decisions

**65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. Phase 1 and Phase 2 remain accepted, including the mean-corrected lognormal siege-launch energy distribution with 2% relative standard deviation. PT-022–PT-030 add no canonical Action IDs. Only the affected Move, Swing at Being, Thrust at Being, and Action composition evidence is updated; unrelated bounded scopes remain closed.

- **Action controls and spatial display:** canonical Action names appear on buttons; eligibility and draft selection remain visually distinct and reasons/timing remain in explanations. Position uses separate map-bounded hex coordinate selectors, with current hex shown. Displayed spatial positions and velocities use one decimal place; authoritative R63 values are unchanged.
- **Follow and melee approach:** Follow accepts an opaque handle only for a currently perceived Being/Object, persists the stable native target identity, refreshes from observer evidence each committed interval, and reports tracking loss while retaining only last-known position. Native Swing/Thrust Actions against Beings create associated movement using the selected/default rate and actual Action reach; movement pauses once sufficient reach exists and clears when the Action resolves or is cancelled. Charge, Bull Rush, Overrun, Shoot and Throw do not receive this generic approach. Conflicting independent movement or ambiguous multi-target approach is refused with a reason.
- **Replacement and persistence:** the explicit Replace toggle validates against the state with the actor's unfinished reservations excluded. Replacement and acceptance share the native scheduler transaction. Successful replacement records cancellation, releases reservations and associated approach, and preserves completed effects/time; a multi-Action Choice is replaced as a whole. Invalid replacement rolls back. The old Action remains a durable native cancellation fact across current-format Save/Load and deterministic continuation. Without Replace, native compatibility rules continue to govern composition and existing Actions.
- **Obstruction and chronology:** lawful movement clipped by a stationary Being's occupied hex stops at a continuous legal point, records `occupied_next_hex`, retains the intention, and commits the ordinary second so other Actions continue. Malformed declarations still refuse; transaction failures roll back. No overlapping occupancy, passage through immovable obstacles or new collision model was added.
- **Action presentation and Change facing:** Set, Undo and Commit preserve the established PT-017–PT-021 lifecycle. Player title/hover exposes only current Actions with observer-supported targets and exact own resolution boundaries; other Being timings remain estimates. The selected Change-facing parameter resolves through the native one-second Action and updates the map direction. The supported automatic approach is limited to reach-dependent Being melee Actions described above; ranged Actions retain their existing aiming path.

The owner-adopted additions are recorded in [PT-022–PT-030 rules](../encounters/adoptions/2026-12-01-arena-playtest-corrections-pt022-030.md) and regenerated into the [operative rules](../encounters/operative-encounter-rules-r78.md). Affected `move`, `swing-at-being`, and `thrust-at-being` rows, along with the non-independent Multiple-action composition note, are reconciled in the [canonical 65-Action coverage matrix](../encounters/action-implementation-coverage.md). No unrelated accepted Action scope was reopened.

## Consolidated owner playtest delivery

All 17 current-format starts were regenerated after the final implementation changes using the production Arena HTTP Generate and Save routes. Scenario 03 uses the documented authored-Dagger-Draw launch option; the other starts were generated with the ground-loadout-profile server, including the ground-kit scenario. The [updated manifest](U-ACT-FULL-003-phase3-scenario-manifest.json) records each exact archive size, the 65-entry catalog, starting actionable count and time-zero state.

`tests.test_playtest_scenario_delivery.TestPlaytestScenarioDelivery.test_all_delivered_starts_load_and_round_trip_on_fresh_production_server` passed. It launched a separate fresh production server on an ephemeral IPv4 loopback port and, for all **17/17** files, performed HTTP Load, checked time 0 and all 65 catalog IDs, then production Save and Load again. The seven original projectile archives remain protected and were checked by the delivery gate. An initial generation attempt revealed the CLI's mutually exclusive ground-profile/authored-Draw modes after the first three outputs; no incomplete archive or manifest was published from that attempt. The complete regeneration then ran in the two supported modes and passed the permanent delivery regression.

## Verification record

- `python -m py_compile` on the changed scheduler, Arena session, movement, persistence adapter, web, and focused test modules — **passed**.
- `tests.test_action_choices`, `tests.test_movement_intent`, and `tests.test_arena_destination_movement_blocker` — **113 tests passed**.
- `tests.test_arena_playtest_ui` plus the shipped-page Generate/Load/fixed-destination/Follow harness — **11 tests passed**, including actual shipped-JavaScript execution with strict DOM parent/child checks, map-bounded independent selectors, observer-handle Follow, independent drafts, Undo, Set/Commit, deterministic melee approach, replacement cancellation history, and observer projection.
- Four focused production-route regressions for in-situ Change facing, autonomous approach, selected movement-rate update, and destination stop/change — **4 passed**.
- Fresh production-server scenario delivery regression — **1 test passed; 17/17 scenario Load/Save/Load cycles passed**.
- No full regression suite was run. Focused output was reviewed directly. `python tools/check_uact_delivery.py --report`, `git diff --check`, and an isolated-index publication-safety audit are performed at closeout; results and scoped commit hashes are recorded below.

## Owner walkthrough

Launch from the repository root:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py \
  --port 8053 \
  --ground-loadout-profile examples/arena_profiles/action-playtest-ground-kit.json
```

Open `http://127.0.0.1:8053/`, choose **Load Encounter**, and select `workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena`. Use **Position and Movement** to compare fixed coordinates with Follow. Choose an observed Being, draft a Swing/Thrust and inspect the associated approach; explicitly Commit and use Advance. In the Action Program section, try a replacement and inspect its cancellation receipt. Save/Load the result to compare continuation. A target-free Follow does not declare generic contact reach; its current explanation states that limit. Scenario 01 supplies ordinary carried/ground Objects and shields. The full current-start index is in `workspace/encounter-playtest/README.md`.

## Execution record

Execution disposition: `COMPLETE` for the independently executable PT-022–PT-030 implementation, focused verification, scenario regeneration, report/matrix updates and delivery gate. Remaining owner action: verify the delivered interface and decide whether a generic ordinary contact reach should be adopted for target-free Follow. Phase 3 remains active; no Phase 2 reassessment or later phase was initiated.

Start: `2026-12-01T11:54:52-03:00` | End: `2026-12-01T13:05:25-03:00` | Elapsed: `PT1H10M33S`

Code checkpoint at task entry: `9c7c6e2a968473f0aefda6ff7da277d80bab9668`

Entry checkout: `main` at `9c7c6e2a968473f0aefda6ff7da277d80bab9668`, tracking `origin/main`; the shared index/worktree had unrelated modifications and staged archive operations. Commit only reviewed task paths through an isolated index.

Engineering closeout commits: `c00d95bf8feb3c7988798f54dabe899ba1a202e9`
