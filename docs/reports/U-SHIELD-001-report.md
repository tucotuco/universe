# U-SHIELD-001 — Shield capability report

**Status: ACTIVE; acceptance is not complete.** This report records the current verified implementation and the remaining rule/route gates. Tower placement and non-missile cover now follow the adopted 2026-11-18 model. U-SHIELD-001 is not marked done.

## Problems first

### Tower shield missile obstacle — PARTIAL; native Shoot route remains absent

The user adopted two-second planting/reorientation, a vertical panel reaching five feet from the ground, fixed forward-sector facing, continuous path/target geometry, size-5 protection for non-missile Throw, and a missile obstacle that stops the path and takes size-5 durability. Panel geometry, persistence, Arena controls and non-missile Throw intersection are implemented. No native launched-missile Shoot Action connects that adopted obstacle consequence to a combat result. General Shoot remains its own open U-ACT-017. See the [adopted supplement](../encounters/encounters-adopted-supplement-2026-11-18.md) and [model record](../design/tower-shield-cover-proposal.md).

### Final cross-variant acceptance — ACTIVE

The numeric bonus, per-Action Block split and passive size allocation are now adopted and implemented. Remaining work is the missile Shoot integration and a final audit across multi-shield, buckler, Active Block, tower geometry, privacy, persistence, rollback and Arena controls before acceptance.

### Browser manual Open — VERIFY remains separate

The local browser Save action was exercised and reported a portable native archive download. A genuine Open/Load from that downloaded file was not verified. This remains the separate U-PER-003 UI smoke; it does not reopen accepted persistence architecture.

## Accomplished

- Implemented explicit, zero-time passive shield allocation across melee Actions and targeted projectile identities. Each shield has its own size-based capacity and durability; an attack cannot be assigned twice. Ambiguous multi-shield allocation refuses before resolution.
- Kept Active Block's selected shield exclusive for its designated attack. It cannot also receive passive interception from a second shield on that same attack.
- Preserved supported forearm buckler distinctions: same-arm Strike penalty, same-arm held-weapon Throw penalty, opposite-arm behavior and the free-hand property. Tower shields retain adopted carried-state prohibitions for Bash, Charge, Overrun and Bull rush.
- Arena allocation controls issue opaque handles only from observer-owned prior-round evidence; hidden same-round attacks and unseen projectiles do not appear.
- Fixed the missing native perception publication for a projectile becoming visible in flight. A committed release now adds position and motion to the observer-owned perception ledger in the same atomic interval publication, subject to prior Object visibility and represented sightline occlusion. The evidence is covered by checkpoint and native-history validation.
- Verified a pending projectile shield allocation through native Save, fresh-process Load and impact. The child process and original process agree on time, outcome, target HP and selected shield HP.
- Corrected child-process import paths in the shield Don/Remove regression cohort so the supported tests execute from a repository-root invocation.
- Added the adopted tower-shield placement/reorientation lifecycle: two-second timing, explicit forward-sector facing, same-ID ground placement at post-movement coordinates, opaque cover geometry, pickup cleanup, and served Arena controls.
- Added strict native persistence for finite vertical `OrientedPanel` geometry, continuous segment and exact ballistic-path intersection, and atomic placed-panel durability through the existing shield resolver for Throw. Publication fault injection confirms complete rollback and identical retry.
- Adopted numeric +1…+5 magic bonuses on weapons and shields, size/timing point mapping, and the worked +3 Medium example. The native model, checkpoint reconstruction, evaluation, settlement audit and Arena Block/passive-allocation controls persist and apply the numeric values. A separate passive size split is stored for each selected incoming Action; passive allocation spends size points only because it is a zero-time response, while timed Block accepts both size and timing points. The mixed per-Action allocations survive fresh-process Save/Load and resolve with the same shield identity and durability.

## Variant acceptance matrix

| Variant | Result | Evidence and limit |
| --- | --- | --- |
| Single ordinary shield | PASS | Existing common-snapshot interception, absorption, durability, critical bypass, missed interception and zero-HP regressions pass in the full action-evaluation suite. |
| Multiple passive shields | PASS for represented melee and targeted Throw | Explicit unique attack assignment, per-shield capacity and independent durability; no random priority or combined interception. `test_multiple_shields_require_unique_explicit_allocations_and_keep_durability_separate`; `test_multi_shield_projectile_arrival_uses_prior_visible_flight_allocation`. |
| Buckler | PASS for represented variants | Same-arm attack/Throw penalties, free hand, shield Bash and native custody distinctions covered by `test_action_evaluation.py`, `test_native_throw_arena.py` and Arena readiness tests. Unmodeled attachment variants remain outside this evidence. |
| Active Block | PASS for selected-shield interaction | Multi-shield Block uses one explicit shield and does not stack passive protection from another shield on that strike. Native pending Block plus shielded-strike Save/Load regression passes. |
| Tower shield while borne | PASS for adopted prohibitions | Native Bash, Charge, Overrun and Bull rush restrictions covered by tower-shield tests. |
| Tower shield while borne | PASS for adopted restrictions | Bash, Charge, Overrun and Bull rush remain unavailable while borne. |
| Tower shield planted for non-missile cover | PASS for supported Throw | Two-second placement/orientation, 5 ft × 2.5 ft panel, continuous path intersection, ordinary size-5 interception/durability, Save/Load, Arena controls, pickup identity and rollback are covered by tower-focused tests. |
| Tower shield as missile obstacle | PARTIAL | The adopted result is stop-at-panel with ordinary size-5 durability; geometry is available, but no native launched-missile Shoot Action currently supplies the route and collision damage facts. |
| Magic shield, nonmagical attacker | PASS for durability immunity | Shield can protect, but its HP does not decrease from a nonmagical strike. |
| Magic shield, numeric bonus / per-Action allocation | PASS for implemented melee and Block variants | +1…+5 item fields; bonus comparison; effective-size durability; separately allocated passive size points; timing/size split on Block; strict native Save/Load. `test_magic_weapon_bonus_must_meet_shield_bonus_to_damage_it`, `test_magic_medium_block_allocates_size_and_timing_points_before_resolution`, `test_prior_round_shield_allocation_covers_only_selected_simultaneous_attacks`, `test_pending_multi_shield_allocation_restores_and_commits_in_fresh_process`, `test_magic_passive_allocation_reduces_effective_size_and_preserves_separate_durability`, `test_native_block_choice_and_shielded_strike_restore_together`. |
| Observer privacy for projectile allocation | PASS within modeled Arena perception | Native release publishes visible flight evidence; controls use fresh opaque handles only for prior-round observed target flights. The negative unseen-flight and positive observed-flight cases pass. |
| Native persistence | PASS for tested pending allocation continuation | `test_multi_shield_projectile_arrival_uses_prior_visible_flight_allocation` exports a pending allocation, restores in a fresh Python process, resolves impact, and compares outcome/HP/durability with the original process. Melee pending allocation and Don/Remove/Block continuations have their own fresh-process regressions. |
| Arena HTTP/session route | PASS for exercised controls and native Save/Load | Multi-shield allocation, duplicate refusal, equipment changes and Save/Load are exercised by generated-Arena tests. Manual downloaded-file Open remains U-PER-003 VERIFY. |

## Verification

All commands below ran from the repository root unless noted.

| Command | Result |
| --- | --- |
| `.venv/bin/python -m unittest discover -s tests -p 'test_action_evaluation.py'` | PASS — 145 tests, 98.338 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_native_throw_arena.py'` | PASS — 16 tests, 26.832 s; includes pending projectile allocation fresh-process continuation. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_checkpoint_arena_perception.py'` | PASS — 7 tests, 2.203 s. |
| `cd tests && ../.venv/bin/python -m unittest test_perception` | PASS — 7 tests, 0.050 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_generated_arena_browser.py' -k visible_projectile_flight_has_private_opaque_shield_allocation_handle` | PASS — 1 test, 0.386 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_generated_arena_browser.py' -k pending_multi_shield_allocation_restores_and_commits_in_fresh_process` | PASS — 1 test, 5.828 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_native_persistence.py' -k projectile_shield_interception_continues_after_native_fresh_process_load` | PASS — 1 test, 5.324 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_native_draw_persistence.py' -k native_block_choice_and_shielded_strike_restore_together` | PASS — 1 test, 2.020 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_arena_ready_weapon.py' -k shield` | PASS — 5 tests, 32.039 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_action_evaluation.py' -k magical` | PASS — 2 tests, 0.037 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_action_evaluation.py' -k multiple_shields` | PASS — 1 test, 0.032 s. |
| `.venv/bin/python -m unittest discover -s tests -p 'test_action_settlement.py' -k passive_shield` | PASS — 1 test, 0.040 s. |
| `test_arena_ready_weapon.TestArenaReadyWeapon` from `tests/` with `PYTHONPATH=<repo>/src:<repo>/examples` | PASS — 29 tests, 75.990 s. |
| `test_arena_ready_weapon.TestArenaReadyWeapon.test_tower_shield_plant_publication_failure_rolls_back_for_identical_retry` | PASS — 1 test, 1.079 s. |
| `test_generated_arena_browser.TestGeneratedArenaBrowser.test_tower_shield_plant_uses_http_route_and_shipped_facing_control` | PASS — 1 test, 0.465 s. |
| `test_native_throw_arena` from `tests/` | PASS — 17 tests, 34.314 s. |
| Shield-focused evaluation cohort: interception, critical, magic refusal, multiple shields, Block; plus buckler/tower actions | PASS — 16 tests. |
| Shield settlement cohort: accumulated durability and zero-HP shield | PASS — 2 tests. |
| Arena privacy cohort: Block visibility, pending multi-shield restore, allocation controls, opaque visible-flight handle | PASS — 4 tests, 10.176 s. |
| `test_spatial_geometry` and `test_checkpoint_reconstruction` | PASS — 26 tests, 3.783 s. |
| Tower plant publication fault-injection rollback/retry | PASS — 1 test, 1.079 s. |
| `py_compile` on all changed Python modules and `git diff --check` | PASS. |
| Focused shield/magic/tower/geometry/native-persistence/Arena integration cohort from `tests/` | PASS — 43 tests, 21.678 s; includes numeric enhancement comparison, distinct per-Action passive splits, Active Block, tower continuous geometry, opaque observer allocation, HTTP controls, checkpoint reconstruction, and fresh-process native continuation. |
| Broader `test_action_evaluation` + `test_action_settlement` run | PARTIAL — 191 tests ran; 14 settlement fixture errors reject overlapping Actions without acquired Multi-action skill. These errors are outside the shield-specific cases; the focused shield evaluation/settlement cohorts pass. |

The first `test_perception.py` invocation from the repository root failed because that legacy test loads configuration relative to its working directory; the documented retry from `tests/` passed. The first Arena readiness run also exposed missing `PYTHONPATH` setup in five existing child-process calls; the harness was corrected, and the full shield-filtered cohort then passed. These were test invocation/harness issues, not production behavior failures.

The additional complete Arena and integration cohorts from this execution can be repeated from `tests/` with `PYTHONPATH="$(cd .. && pwd)/src:$(cd .. && pwd)/examples" ../.venv/bin/python -m unittest <module-or-test-name>`. The 29-test Arena module, 17-test native Throw module, four privacy tests, five focused buckler/tower checks, and two settlement checks used that environment. Panel geometry/checkpoint coverage used `../.venv/bin/python -m unittest test_spatial_geometry test_checkpoint_reconstruction`. Tower publication rollback used `../.venv/bin/python -m unittest test_arena_ready_weapon.TestArenaReadyWeapon.test_tower_shield_plant_publication_failure_rolls_back_for_identical_retry`; the real HTTP-facing control check used `../.venv/bin/python -m unittest test_generated_arena_browser.TestGeneratedArenaBrowser.test_tower_shield_plant_uses_http_route_and_shipped_facing_control`.

## Git and preserved workspace state

Verified before implementation: local `main`, `origin/main`, and live GitHub `main` all pointed to persistence closeout `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`; U-PER-SCALE-001 was already archived and U-SHIELD-001 was unclaimed. Current local shield commits are:

- `9d4c321` — activate shield capability program
- `982ac93` — allocate passive defense across multiple shields
- `27bcbbe` — keep Active Block shield exclusive
- `7430f05` — allocate shields against visible projectile flights
- `961315f` — respect magical shield durability limits
- `652b771` — persist observer-visible projectile flights
- `c773d89` — set import paths for Arena subprocesses
- `c30f3dc` — record shield capability evidence
- `e2aff66` — refine tower-shield cover proposal
- `5c93d1b` — implement planted tower shield cover, atomic lifecycle and Arena controls
- `da7055d` — adopt tower cover, update `TASKS.md`, coverage and active progress
- `69e8bf9` — test the tower-shield HTTP endpoint and shipped facing control
- `fa36b3f` — implement numeric magic bonuses and per-Action size/timing allocation
- `0dc89ba` — adopt the magic mapping and connect Arena controls and coverage

`TASKS.md` remains **U-SHIELD-001 ACTIVE**; the task register, coverage matrix and derived active view were updated to the currently verified gates. No new task/idea ID was created. Two additional scoped local commits from this execution are `fa36b3f` (numeric magic shield evaluation, durability audit and native persistence) and `0dc89ba` (adopted mapping, per-Action Arena controls and coverage reconciliation). Verified at closeout: branch `main`, local HEAD `0dc89bad5fd9663c40e7a7bfab07f45e7d96c737`; `origin/main` and live GitHub `main` both remain `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`, leaving 18 local commits unpublished. Publication-safety staged scans found 0 issues in both path-scoped batches (16 and 18 total staged paths, including the user's preserved archival paths); no push or history rewrite occurred. The pre-existing staged U-CAP assignment/report deletions and U-THROW patch archive move remain staged. Pre-existing untracked persistence drafts, Arena save files and engineering-review standard remain untouched. No other repository was modified. The current verification interval's start timestamp was not recorded; it is not backfilled here.

## Where we stand

Implemented ordinary and multi-shield protection, supported buckler and Block interactions, observer-safe per-Action projectile allocation, pending mixed-magic allocation continuation through native fresh-process Load, and the adopted tower planting/non-missile Throw-cover variant. U-SHIELD-001 remains the sole ACTIVE program pending a native launched-missile Shoot path with required projectile facts, final cross-variant review, and acceptance.
