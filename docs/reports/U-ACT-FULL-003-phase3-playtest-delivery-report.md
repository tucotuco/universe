# U-ACT-FULL-003 — Phase 3 owner playtesting

**Current result:** PT-010–PT-015 implementation and focused checks are complete for **OWNER VERIFY**. Delivery of the regenerated scenario files is current-format verified in fresh Python processes; production HTTP verification is **BLOCKED** in this Codex environment because it denies binding the documented server to localhost. U-ACT-FULL-003 remains ACTIVE and **NOT YET ACCEPTED**. Return to the owner verification boundary with this limitation recorded; no owner walkthrough is claimed.

## Assignment and current state

Implemented the authorized targeting, observer presentation, Object designation, Delay layout and Throw correction. Preserved PT-002–PT-005 and prior PT-006–PT-010 changes, all 65 bounded DONE Action statuses, R78 rules, strict current-format Saves and the seven historical projectile archives.

### Physical Throw path audit and correction (PT-011)

All native Throw Actions construct a physical `ProjectileReleaseEffect` with `is_missile=True`; publication creates the same `ProjectileFlight` consumed by Shoot. `src/interval_staging.py` orders both through shared projectile flight projection, Deflect/interception, continuous geometry, contact ordering, impact profile, custody, identity/history and atomic publication. Its four targeted-Throw arrival call sites invoke `resolve_targeted_throw_arrival`, also used for the same physical contact settlement.

The prior discrepancy was a reachable legacy classification, not the normal native/Arena Throw route: `src/action_evaluation.py::resolve_targeted_throw_arrival` retained a non-missile branch that could perform point-target `hit_outcome`/d8 behavior, while settlement accepted either Boolean value of `ProjectileReleaseEffect.is_missile`. The native action-evaluation path already froze its separate estimated 1° Rayleigh launch dispersion; it did not need an arrival roll. Settlement now requires `is_missile is True`, and the resolver rejects any nonphysical Throw flight classification before drawing RNG. A regression proves that a forced false classification is refused without changing RNG. Shoot and Throw remain distinct in launcher/weapon preparation, release energy, skill, timing and launch dispersion; only shared physical flight/contact infrastructure is reused. R72 remains the rule authority; no new projectile profiles or numerical calibrations were introduced.

### Interface and observation corrections (PT-010, PT-012–PT-015)

- The player's Actions area has a target selector for currently perceived Beings/Objects and No target, independent of the currently inspected entity. It uses opaque handles and refreshes availability without advancing time or RNG. Existing map/list inspection and native resolution-time reach checks remain.
- Current, observer-authorized apparent activity shows represented Action names and discernible target labels, plus a uniquely matching movement category from the current observed motion interval. Hidden future program components and unobservable targets are omitted; absent or ambiguous movement evidence is omitted.
- Position and Movement is the first Being section and contains Move/Run without duplicate Action rows. IX. Actions begins with standalone `Delay (1 s)` / “Wait for one second.” The remaining nine Action groups preserve their order, with global section controls and filter/count behavior. Defensive allocation remains labelled; exact spatial state is not rounded in native data.
- Perceived Object popups accept an observer-owned display designation, including clear/reset. The designation is tied to stable Object identity, appears in that observer's selectors/displays, survives current-format Save/Load, and does not rename the objective Object.
- The shipped UI harness checks section placement, all 65 canonical IDs, target selection and filtering. Tests also check target selection without time/RNG changes and observer designation persistence/reset. Delay remains an ordinary one-second Action.

## Action closures and adopted decisions

The canonical matrix remains **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. The accepted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation remains recorded in R74. No accepted Action scope was reopened or expanded by this assignment.

## Consolidated owner playtest delivery

All 17 current-format scenario starts were regenerated from the final working tree. Each was loaded in a fresh Python process, saved, loaded into a second fresh session, and checked for time-zero active state, all 65 catalog entries, immediate Run/Search/Listen eligibility and stable Being/Object identities. File sizes and the current initial actionable counts are in the [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json); the [scenario-00 snapshot](PT-004-scenario-00-action-availability.json) records every Action's current availability and reason. Scenario 00 has nine immediately selectable entries before a target is chosen: Delay, Run, Dodge, Listen, Search, Drop, Move, Change facing and Change posture.

Production HTTP verification could not be performed. The documented launch command and `tests.test_playtest_scenario_delivery.TestPlaytestScenarioDelivery.test_all_delivered_starts_load_and_round_trip_on_fresh_production_server` both fail before server startup at `ThreadingHTTPServer(("127.0.0.1", port), ...)` with `PermissionError: [Errno 1] Operation not permitted`. No manual authorization was requested. Run the documented scenario-delivery regression in an environment that permits loopback binding before treating the 17-file package as production-HTTP verified. The seven historical projectile archives are unchanged.

## Verification record

- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m unittest tests.test_native_throw_arena tests.test_native_throw_spot tests.test_arena_playtest_ui.TestArenaPlaytestUI.test_shipped_being_dialog_sections_hover_precision_and_catalog_groups tests.test_arena_playtest_ui.TestArenaPlaytestUI.test_action_target_selection_and_observer_object_designation_round_trip -v` — 38 passed, including physical Throw, deterministic continuation, incidental contact/Deflect, strict false-classification rejection, observer privacy and persistence, target selection, designation and shipped-JavaScript execution.
- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_arena_serves_direction_selector_and_accepts_native_deflect_readiness tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_action_program_declares_targeted_throw_by_opaque_handles tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_targeted_throw_miss_records_direction_without_destination tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_declares_a_held_dagger_throw_by_opaque_handles tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_offers_thrown_coup_de_grace_for_eligible_aware_target tests.test_arena_playtest_ui -v` — 10 passed, including current observer movement-category evidence.
- Current-format scenario package: 17/17 fresh-process Load/Save/Load, identity and time-zero assertions passed. This is native session verification, not production HTTP.
- The permanent fresh-production-server delivery test was attempted and failed only because localhost binding is denied in this environment; see above. The full regression suite was not rerun.
- `python tools/check_uact_delivery.py --report` and the staged publication-safety audit are required at final closeout and are reported only after execution.

## Execution record


Entry checkout for this execution: branch `main`, HEAD `1554ddbb854d9c2b5099f7babd04d07c5a3108b1`, tracking `origin/main` and 342 commits ahead. The shared worktree and index were already heavily modified, including unrelated paths. No reset, clean, stash, push or independent-repository change occurred. Routine local commits remain authorized; any commit must use isolated, reviewed paths and pass `python tools/check_publication_safety.py --staged`.

The prior PT-006–PT-010 execution interval remains recorded as Start `2026-12-01T01:59:45Z`, End `2026-12-01T02:51:23Z`, Elapsed `PT51M38S`. Earlier Phase 3 intervals and their execution evidence remain in [the preserved history](archive/U-ACT-FULL-003-phase3-history-through-2026-12-01.md). Current execution Start: `2026-12-01T10:22:15Z` | End: `2026-12-01T11:08:26Z` | Elapsed: `PT46M11S`. Code checkpoint at task entry: `1554ddbb854d9c2b5099f7babd04d07c5a3108b1`. Engineering closeout commits: `7516cd082c91a9ec1e647e11853ee809336b344b`. The implementation commit staged 26 reviewed paths in an isolated index; `git diff --cached --check` and `python tools/check_publication_safety.py --staged` passed with zero findings. No push occurred.

`TASKS.md` remains the sole register and U-ACT-FULL-003 remains the sole ACTIVE program. All 65 canonical Actions remain DONE (bounded); no other Action scope was reopened. PT-011–PT-015 corrections are ready for owner verification. PT-002, PT-003 and PT-005 remain pending owner verification. No new owner rule decision was needed.

The shared worktree and index were already heavily modified, including unrelated paths. No reset, clean, stash, push or independent-repository change occurred. Routine local commits remain authorized; commits use an isolated index with reviewed paths and must pass `python tools/check_publication_safety.py --staged`.

**Execution disposition:** `BLOCKED` solely on production HTTP scenario verification by the restricted localhost bind. Independent source, tests, fresh-process persistence, scenario regeneration and documentation work was completed. Next executable step: run the permanent delivery regression with the documented production server command in a loopback-enabled environment, then return this package for owner verification. No Phase 2 reassessment or Phase 3 owner playtest was initiated.
