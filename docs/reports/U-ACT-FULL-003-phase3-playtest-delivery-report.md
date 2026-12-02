# U-ACT-FULL-003 — consolidated Phase 3 engineering report

**Execution status: COMPLETE for PT-038–PT-048 engineering and delivery; OWNER VERIFY.** This does not constitute owner acceptance or close the ACTIVE U-ACT-FULL-003 program. Phase 1 remains accepted at R77 and Phase 2 at R78; all 65 canonical Action scopes remain DONE (bounded).

## Assignment and current state

The current authorized assignment is PT-038–PT-048. The canonical inventory remains **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. The owner adopted all PT-038–PT-048 recommendations in Revision 80. Native observation remains separate from Reality; presentation uses observer evidence and committed native receipts. Existing availability, R79 Delay, independent draft selections, atomic replacement, movement chronology, precision and current-format deterministic persistence are preserved.

## Action closures and adopted decisions

The R80 decision and dated adoption record control this increment; the consolidated operative rules were rebuilt. The accepted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation remains part of the operative rules. PT-038–PT-048 introduces no additional owner decision. No bounded Action status was reopened.

The owner’s stale opponent-inspector controls were reproduced in the shipped page: an opponent Being inspection inherited the player’s previous Action draft, so Set, Undo and stale draft guidance remained visible. The inspector now clears the player draft before rendering the read-only Being summary. No opponent Action catalog, resource allocation, draft, or editable composer is shown. The strict JavaScript harness asserts this state transition and DOM integrity. A real-browser check on the fresh production page confirmed that inspecting Tobe shows the read-only summary and observer evidence, with Close/X but no Set/Undo.

## Consolidated owner playtest delivery

| Criterion | Result and evidence |
|---|---|
| PT-038 — inspected Being’s targeted Actions | **PASS.** Native committed-action projection, empty state, read-only inspector rendering, and player-to-opponent draft clearing verified in focused tests, strict shipped-JavaScript harness, and a real-browser inspection. |
| PT-039 — observer-facing movement state | **PASS.** Facing, travel direction, movement category, posture, position, current/stale labels and privacy are exercised by native projection and shipped-JavaScript fixtures. Fixtures demonstrate different facing and travel sectors, stationary current evidence, and stale evidence without current activity disclosure. Real-browser inspection showed current stationary travel and facing. |
| PT-040 — equipment and hand evidence | **PASS.** The inspector’s Dagger/right-hand occupancy agrees with the observer projection; unknown opposite-hand laterality and private raw HP remain unknown. Focused native and rendered-inspector checks pass. |
| PT-041 — Object Follow | **PASS.** A committed target movement updates the observer projection and Follow destination together; the next native interval uses it. Added focused cases cover stale evidence using the last observed point for that interval, distinct unarmed Touch reaches, a non-Being Object target, and persistent native target identity through current-format Save/Load. |
| PT-042 — fixed Location and identity target movement | **PASS.** Fixed hex movement and identity-targeted Follow remain distinct in the projection and title; native continuation tests cover occupied-hex stops, reach pauses, replacement/cancellation, target tracking and persistence. No opponent destination or plan is exposed. |
| PT-043 — display precision | **PASS.** Shipped JavaScript presents metric values at one decimal place (including no negative zero in formatting fixtures) while native R63 coordinates remain exact. Rendered inspector and history fixtures pass. |
| PT-044 — Observation History | **PASS.** Native committed effects and observer evidence produce Action, actor, target, instrument, hit outcome, attributable damage and injury in the adjacent-hit fixture; current-format Save/Load preserves one deduplicated row. JavaScript does not reconstruct damage or inspect unrestricted Reality. The exact delivered scenario 00 route resolves its scheduled melee as `not_facing`; that is reported as its actual outcome, not as a hit. |
| PT-045 — categorical injury | **PASS.** Exact adopted unrounded boundaries at 5%, 20% and 70%, cumulative/negative HP cases, positive maximum and unknown zero-maximum handling pass focused fixtures. Opponent raw HP remains private. |
| PT-046 — map hover | **Harness PASS; browser pointer OWNER VERIFY.** Actual shipped JavaScript fixtures exercise player/opponent pointer-enter and pointer-leave, redraw, stale evidence, current action/movement, condition and privacy. The production browser was used to load scenario 00 and inspect the Being, but the available browser controls provide no pointer-move-only interaction; actual map-pointer hover was therefore not browser-verified. |
| PT-047 — player title | **PASS.** Idle, committed Action boundary and movement destination presentation are exercised in the shipped-interface/native-route test; drafts do not claim commitment, and R79 Delay remains intact. |
| PT-048 — canonical Action controls | **PASS.** The actual shipped JavaScript harness validates all 65 canonical IDs, display labels and grouping/filter behavior, independent parameters, Available/Unavailable style, and absence of duplicate status/target/timing labels. |

### Integrated scenario 00 evidence

The delivered `workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena` loaded at `t=0` into a freshly launched production server at `http://127.0.0.1:8058/`. The real in-app browser showed the active Encounter, player and opponent; opening the opponent inspector showed observer-limited facts and the read-only targeted-Action section. The live shipped-JavaScript route test covers target selection, draft/Undo/Commit, native scheduling, replacement, movement and resolution. The delivered scenario’s scheduled melee ended `not_facing`; the focused native adjacent-hit fixture establishes successful melee and its resulting History entry. The real-browser interaction did not exercise map pointer hover or a successful hit in the exact baseline start; both distinctions are preserved for owner playtesting.

Moving-target Follow, stale-evidence handling, one-interval retargeting, unequal Touch reach, and non-Being Object identity were tested through native session and current-format persistence paths. Browser inspection was not used to drive Follow or the melee hit fixture.

## Verification record

The final source was tested against the existing 17-file current-format package. `tests.test_playtest_scenario_delivery` started a fresh production HTTP handler and loaded, saved and reloaded all 17 scenarios; all remained active at `t=0` with the 65-Action catalog. The real-browser scenario 00 check used this same final-source production service. The seven original historical projectile archives remain unchanged.

Focused verification (no full suite):

- `PYTHONPATH=src:examples:tests .venv/bin/python -m unittest` with the 14 named PT-038–PT-048 tests in `tests/test_arena_playtest_ui.py`: all **14 passed** across the initial sandboxed run and the two localhost-binding tests rerun through the authorized local execution path. The first sandboxed attempt was denied `127.0.0.1` ephemeral-port binds for those two tests; both passed on rerun. This was an execution restriction, not an application failure.
- `PYTHONPATH=src:examples:tests .venv/bin/python -m unittest tests.test_playtest_scenario_delivery -v`: **1 passed; 17/17 scenarios** production HTTP Load/Save/Load.
- `python tools/check_uact_delivery.py --report`: **PASS** — 65 canonical IDs/statuses, bounded DONE safeguards, execution timing, persistence/R63/history invariants, and all seven original archive hashes.
- `python -m py_compile examples/arena_web.py`; `node --check tests/arena_action_draft_node_harness.js`; `git diff --check`: **PASS**.
- No full regression suite was run.

## Remaining review

No owner rule decision remains for this increment. The actual map-pointer interaction, exact-baseline successful-hit walkthrough, and visual assessment remain **OWNER VERIFY**. Engineering evidence uses a real production browser for loading and opponent inspection, plus native, production-route and actual shipped-JavaScript harnesses for interactions; these are not represented as a complete owner playtest.

## Execution and repository record

Termination status: **COMPLETE** for the assigned engineering, verification and delivery work. Return to **OWNER VERIFY**. No push occurred.

Prior interval start recorded for this continuation: `2026-12-02T15:11:54-03:00`; its end was not preserved. This closeout interval: Start: `2026-12-02T15:44:02-03:00` | End: `2026-12-02T20:00:34-03:00` | Elapsed: `PT4H16M32S`. Earlier Phase 3 execution records remain as previously documented where their end timestamps were preserved. A reliable assignment-wide active-time sum cannot be established because the prior interval end is missing.

Code checkpoint at task entry: `24acf2b7d7dfca7e2c375eafd034878f76c21dfa`.

Entry branch `main`, upstream `origin/main`, 365 commits ahead; pre-existing staged, unstaged and untracked repository work was present. The real index and unrelated files were present; no push was attempted. Engineering closeout commits: `4dff4ae8c24ad821be2fca77fecfd38b91940d1e`.
