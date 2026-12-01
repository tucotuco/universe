# U-ACT-FULL-003 — Phase 3 interface refinement

**Status:** PT-006–PT-010 engineering work is complete for review. **OWNER VERIFY** remains the boundary; U-ACT-FULL-003 is **NOT YET ACCEPTED** overall, and no interactive playtest is claimed.

## Assignment and current state

- Reviewed the shipped explanations for all 65 canonical Actions in the selected-Being catalog, including tooltips, prompts, parameter labels and current availability reasons. Corrected the stale Throw description: it now describes preparation/release within Throw, observed target aim, physical flight/contact and supported consequences without promising a miss landing point. Shoot, Deflect, Ready and Nock text was checked; Nock retains its distinct adopted timing and Action.
- Changed the Being dialog Actions heading to **IX. Actions** while preserving the other six headings and their order. All ten existing Action groups now use native collapsible details. Group expansion survives catalog refresh and browser-session rerender; global Expand all/Collapse all applies to principal sections and nested groups. Filter, counts, IDs, order and supplemental controls remain intact.
- Change-posture labels are imperative (`Kneel`, `Crouch`, `Lie down`); submitted native values are unchanged. All numeric positional readouts in the visible-entity heading, movement status, Being/Object inspectors and observation history display one decimal place. Canvas geometry continues to use exact positions; editable coordinate inputs preserve user-entered precision. Formatting never modifies native coordinates.
- Being titles and transient hover can show multiple currently represented Actions and a represented current movement category. The player's own current Action view is used directly; other Being Actions appear only through the existing observer-gated projection. Hidden targets, future program intentions, countdowns and unknown movement are omitted. Hover remains transient and click-to-inspect is preserved.

## Action closures and adopted decisions

The canonical matrix remains **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. Phase 1 at R77 and Phase 2 at R78 remain coordinator-accepted. No bounded Action was reopened and no Encounter mechanic or rule changed in this interface assignment. The accepted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation remains recorded in R74.

## Consolidated owner playtest delivery

- **Throw rule-conformance discrepancy (not changed in this UI assignment):** R72 says physical Throw uses the physical path/contact model without d20 attack-vs-Defense or d8 miss displacement ([operative R78, Aiming, release, and contact](../encounters/operative-encounter-rules-r78.md#aiming-release-and-contact)). The native non-missile targeted-Throw resolver still calls `hit_outcome` and can roll/record a d8 direction in `src/action_evaluation.py::resolve_targeted_throw_arrival`. This is a concrete implementation discrepancy, separate from the corrected player-facing prose. The assignment excludes Action-mechanics changes, so it remains for coordinator disposition; no owner rule decision is needed to interpret the cited adopted rule.
- **Movement perception gap:** the current Observation contract has no observer-owned current movement-category projection for other Beings. The interface omits that unknown fact rather than calling the Being stationary or inferring AI intent. Existing observer-gated current Action projections are retained. No generalized perception subsystem or new rule was added.
- No new owner decisions were required for PT-006–PT-010. PT-002, PT-003, PT-004 and PT-005 corrections remain preserved pending the owner's verification.

## Verification record

All 17 supplied current-format starts were regenerated after the final implementation edit through production HTTP Generate and Save. A separately launched production server then loaded each delivered file, saved it and loaded the current-format Save again. **17/17 passed** at time zero with all 65 catalog entries; the seven historical projectile archives remain byte-identical. The owner launch command remains the one in [`workspace/encounter-playtest/README.md`](../../workspace/encounter-playtest/README.md), using `PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py --port 8053 --ground-loadout-profile examples/arena_profiles/action-playtest-ground-kit.json`.

Focused checks on the final source/package:

- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m unittest tests.test_arena_playtest_ui -v` — 3 passed. This executes the shipped JavaScriptCore, current scenario-00 production routes, exact posture values, catalog IDs/order/filter, nested/global controls, stored preferences, rounded heading, movement, Being/Object/history positions, no native coordinate mutation, activity labels, hover removal and last-known privacy.
- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m unittest tests.test_native_compatibility_diagnostics tests.test_playtest_scenario_delivery -v` — 2 passed; the latter verifies all 17 starts through a fresh production server and current-format Load/Save/Load.
- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m py_compile examples/arena_web.py src/arena_browser_session.py tests/test_arena_playtest_ui.py` — passed.
- `python tools/check_uact_delivery.py --report` — passed: 65 canonical IDs, 65 DONE (bounded), R63/history invariants and seven original archive hashes.
- No full regression suite or interactive owner walkthrough was run.

The canonical Action status matrix currently records **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. The current [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json) and [scenario-00 availability snapshot](PT-004-scenario-00-action-availability.json) remain the reproducible supporting evidence. At scenario 00's unselected time-zero start, nine Actions are actionable; the 65-row snapshot records the remaining reasons.

## Report directory disposition

Archived 15 superseded substantive U-ACT-FULL-003 reports, including the previous cumulative Phase 3 report and accepted Phase 2 regression disposition, under [`archive/`](archive/). Their contents and historical claims remain intact; the earlier Phase 3 narrative is [preserved here](archive/U-ACT-FULL-003-phase3-history-through-2026-12-01.md). Updated the archive index, report index, and derived `ACTIVE-PROGRESS.md`. Preserved the current manifest, availability snapshot, `.DS_Store`, and unrelated U-GEO/U-OPS reports. Removed four inspected obsolete ignored failure logs: the 2,584-test baseline (141 failures/181 errors), the two 2,588-test reruns (59/130 and 60/138), and the failed 2,619-test run (10 failures). The accepted baseline disposition is archived. A pre-existing owner-staged move of the unapplied U-THROW rule-sync proposal into `archive/` was preserved and excluded from these scoped commits. Retained the ignored latest successful 2,619-test full-integration log `U-ACT-FULL-003-phase2-regression-final-20261130-r2.log`; it records `Ran 2619 tests` and `OK`.

`TASKS.md` remains the sole status register and U-ACT-FULL-003 remains the sole ACTIVE program. The 65 Action status entries were not reopened. The report-directory cleanup policy was added narrowly to the development process for coordinator-directed consolidated-report maintenance.

## Execution record

Task-entry checkout was `main` at `a73f43ba351ca20637ad98f809bec6a68b49722b`, tracking `origin/main`, 336 commits ahead. The shared index and worktree already contained unrelated staged, unstaged and untracked work. This assignment preserved them and used an isolated Git index for reviewed local commits. No push occurred.

- Execution disposition: **COMPLETE** for PT-006–PT-010 implementation, scenario delivery, focused verification and assigned report cleanup; return to OWNER VERIFY.
- Start: `2026-12-01T01:59:45Z` | End: `2026-12-01T02:50:38Z` | Elapsed: `PT50M53S`.
- Code checkpoint at task entry: `a73f43ba351ca20637ad98f809bec6a68b49722b`.
- Engineering closeout commits: `2b305746db18c9bc37c55adbd50af820c4cb0716`, `c136b3f3cb3fddc54855879dc32001ecd7d21387`
- Audited local commits: `2b305746db18c9bc37c55adbd50af820c4cb0716` archived 15 superseded reports; `c136b3f3cb3fddc54855879dc32001ecd7d21387` contains the interface, tests and 17 regenerated scenario starts. The report, task register, maintained-link repairs and cleanup index are in audited documentation commit `dac0db7`; the final timing correction is committed separately. Staged-path audit passed with zero findings across 21 files. No push occurred.
