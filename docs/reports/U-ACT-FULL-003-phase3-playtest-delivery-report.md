# U-ACT-FULL-003 — Phase 3 owner playtesting

**Current disposition:** PT-017–PT-021 are implemented and engineering-verified. Return to **OWNER VERIFY**; no owner visual walkthrough is claimed. U-ACT-FULL-003 remains **NOT YET ACCEPTED** as a whole and is the sole ACTIVE program. Phase 1 (65 DONE bounded Actions) and Phase 2 (R78) remain accepted. No Action rules or native Encounter mechanics were expanded by this increment.

## Assignment and current state

- **Object hover (PT-017):** shipped map/list hover shows observer-known designation, type, one-decimal position and known custody/condition. Stale or hidden Objects show no current tooltip; map click-to-inspect and Being hover remain.
- **Being popup (PT-018):** exactly seven numbered sections in the assigned order, with Move/Run in II and Delay in I. Supplementary targeting controls precede the inspected Being's Actions without adding a numbered section. Expand/Collapse covers principal sections and nested Action groups; session preferences persist.
- **Targeting and parameters (PT-019):** target selectors are attached to their Action rows and filtered by that Action's observed target category. Draft target state is keyed per Action, so changing one selector does not change another. The native Action-program composer retains independent component targets and parameters. Button text/status, selected state, reasons, timing context and actionable filtering follow the assignment; target changes request read-only native preflight.
- **Draft/Undo/Commit (PT-020):** popup selections and parameter edits are staged. Only Commit submits the captured draft through native validation/scheduling; no native request is made by selection. Undo restores the opening selection snapshot. Escape, backdrop, discard/X, or popup replacement discards staged edits. Failed Commit keeps the draft open; duplicate Commit is suppressed. Successful Commit closes. An empty draft creates no Delay. Native time advances only at the existing explicit Advance boundary, not during selection or Commit.
- **Delay (PT-021):** standalone first Action row; exact button “Delay” and caption “Wait for one second.” The separately labeled Defense allocation remains available; no duration textbox or availability legend remains.

The actual served page and shipped JavaScript are exercised by the UI and HTTP regressions. The strict DOM harness tracks parent pointers and rejects an `insertBefore` reference that is not a child of its parent. It checks section/group ordering, selectors, repeated render, expansion/collapse and successive popup/Encounter content. The Node harness executes shipped draft functions and verifies selection, Undo, Commit success/refusal, duplicate suppression and noncommitting closures. These are engineering harnesses, not a manual browser walkthrough.

## Action closures and adopted decisions

The canonical coverage matrix remains **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. This interface increment did not reopen or expand any adopted Action scope. Phase 1 and Phase 2 remain accepted, including the adopted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation.

## Consolidated owner playtest delivery

All 17 current-format `.uarena` starts are present with `PASS` in the scenario manifest. The permanent regression launched a fresh production `examples/generated_arena_browser.py` server on an ephemeral localhost port, loaded each archive through production HTTP Load, checked time-zero state and the 65-entry Action catalog, then production-Saved and reloaded each archive. Result: **17/17 passed**, with identity/time-zero assertions. This confirms the current source accepts the supplied package; no compatibility relaxation was made. The seven original historical projectile archives were not changed. The focused scenario-00 production route check and native Action-program endpoint regression also passed.

The unprivileged test attempt failed at socket bind with `PermissionError: Operation not permitted`; this was a sandbox restriction, not an occupied port. The assignment-authorized local execution path then ran the same fresh-server regression successfully. No manual browser authorization was requested and no owner browser session was used.

## Verification record

- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m unittest tests.test_arena_playtest_ui.TestArenaPlaytestUI.test_shipped_being_dialog_sections_hover_precision_and_catalog_groups tests.test_arena_playtest_ui.TestArenaPlaytestUI.test_shipped_popup_draft_undo_commit_refusal_discard_and_duplicate_guard tests.test_arena_playtest_ui.TestArenaPlaytestUI.test_action_target_preview_is_read_only_and_preserves_selection tests.test_arena_playtest_ui.TestArenaPlaytestUI.test_scenario00_production_http_routes_load_inspect_and_run_catalog tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_general_action_program_http_accepts_sequential_and_validated_overlap -v` — **5 passed**.
- `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -m unittest tests.test_playtest_scenario_delivery.TestPlaytestScenarioDelivery.test_all_delivered_starts_load_and_round_trip_on_fresh_production_server -v` — **1 passed**, 17 production Load/Save/Load cycles.
- Complete focused outputs were captured in local temporary artifacts.
- `python tools/check_uact_delivery.py --report` and isolated-index publication-safety audit are recorded at closeout below. No full regression suite was run.
- `python tools/check_uact_delivery.py --report` — **PASS**: canonical 65 Action statuses, sole active program, report/timing consistency, R63 and identity/history safeguards, and seven original projectile archive hashes.
- `python tools/check_publication_safety.py --staged` — **PASS**, 0 findings, for both the isolated implementation and delivery stages.

## Execution record

The owner should verify the shipped interface and playtest scenarios. No remaining owner rule decision was identified. No push occurred. Original historical archives, accepted Action scopes and unrelated repository work were preserved.

Execution interval: Start: `2026-12-01T13:17:04Z` | End: `2026-12-01T13:54:56Z` | Elapsed: `PT37M52S`. Entry checkout was `main` at `4efbdbf57e363f8a39f424bf36bd727675a755be`, tracking `origin/main`; the shared worktree/index contained unrelated changes. Engineering closeout commits: `af3fac28131b184430e05368cff224dd8b948878`, `e3ac5c4f658fe4bb11496c67d5449db5acb099ec`

Code checkpoint at task entry: `4efbdbf57e363f8a39f424bf36bd727675a755be`.

**Execution disposition:** `COMPLETE` for PT-017–PT-021 implementation, focused verification, delivery verification and reporting; return to **OWNER VERIFY**.
