# U-ACT-FULL-003 — Engineering reconciliation and continuation

**Status:** ACTIVE / NOT YET ACCEPTED. Engineering completion for the bounded Arena usability correction is verified; final visual and interactive review is **OWNER VERIFY**. This continuation resumes the existing program under the current owner invocation and repository-root operating contract; it does not change the program's acceptance criteria or adopted rules. R76 Rope and persistence corrections remain preserved. The current Action matrix and owner playtest README are linked below; no interactive browser authorization was requested.

## Current engineering assessment

Root `AGENTS.md` was loaded and applied in this fresh Codex conversation. The detailed permanent process in `docs/process/DEVELOPMENT-PROCESS.md` was also read. The current adopted Encounter read is R76. `TASKS.md` remains the only live status register; U-ACT-FULL-003 is the sole ACTIVE program. Prior execution history is preserved in [the archived report](archive/U-ACT-FULL-003-action-reconciliation-history-through-2026-11-29.md).

The canonical 65-entry inventory in `src/config/arena_action_inventory.tsv` remains invariant; current eligibility changes without changing membership.

## Current owner priority: Arena controls and Git permissions

### Arena defect diagnosis and correction

The owner-reported production page failure was reproduced from the exact HTML returned by the generated Arena `/` route. Parsing its shipped inline JavaScript with Node reported `SyntaxError: Unexpected token 'else'`: the Pull variant branch had been changed to a braced `if` body followed by `};else if(...)`. That stray semicolon is illegal between the `if` block and its `else`. Because the browser rejected the entire inline script during parsing, the initial validation call and all later event-handler registrations were absent: Generate stayed disabled from its HTML default, and Load Encounter had no click handler. This explains both reported failures. The invalid source is part of the pre-existing dirty working-tree variant, not a new rules or Action-mechanics change.

The syntax is corrected and the complete shipped page now executes in the JavaScriptCore handler harness. Starting XP/map defaults are **10000 / 12 / 10** in the HTML and are submitted unchanged by the Generate click handler. Initialization validates those fields immediately; invalid XP, width, or height disables Generate and displays the specific required correction in the live status message. Load Encounter is registered with `addEventListener` and activates `showPicker()` when supported, falling back to the file input’s click; the input is visually concealed rather than `hidden`, and a selected `.uarena` file is submitted as `application/octet-stream` to the strict native Load route. The selected-file JavaScript path and a real loopback HTTP Load of the preserved `01-shortbow-fixed-shoot.uarena` both pass.

Reproduction and owner verification use the production launch command from the repository root:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py --port 8053
```

Open `http://127.0.0.1:8053/`. After restarting any older server and hard-refreshing the page, verify that Generate is enabled with XP 10000, width 12, height 10; enter a width below 5 and confirm the visible explanation, then restore a valid value and Generate. For Load, use **New Encounter** if necessary, click **Load Encounter**, select `workspace/projectile-playtest/01-shortbow-fixed-shoot.uarena`, and confirm the loaded Encounter displays time zero. All seven originals remain untouched and their recorded SHA-256 values still pass the delivery check. Interactive browser verification remains owner-led.

### Codex and Git permission findings

Observed versions: Codex CLI `codex-cli 0.171.0-alpha.13.2`; ChatGPT/Codex desktop bundle `CFBundleShortVersionString 26.1120.50957`, build `30866`. The repository root is the current Universe checkout; its Git directory and common directory are `.git`. The current branch is `main`, HEAD is `12cfc23ef6c586f34bd7aa4c022fe567f3107766`, upstream is `origin/main`, and the checkout was 276 commits ahead. `.git/config` contains the repository’s Git metadata; no remote credential was read or disclosed. The effective execution environment provided to that session was a managed restricted profile with `workspace-write` for the Universe root, explicit read-only access to `.git`, and command network access enabled; approval review was `auto_review`. The user-level `~/.codex/config.toml` then set legacy `sandbox_mode = "workspace-write"`, `approval_policy = "on-request"`, and `[sandbox_workspace_write].network_access = true`. No applicable repo-local `.codex/config.toml`, `/etc/codex/config.toml`, or local `requirements.toml` was found in the inspected locations. The managed execution envelope, not a Git repository setting, was the immediate reason Git metadata writes were unavailable in that earlier session.

OpenAI documents named permission profiles as a beta replacement for legacy sandbox settings. Profiles are selected through `default_permissions`, combine filesystem and network policy, and require `features.network_proxy = true` for their domain allowlist to be enforced. A loaded `sandbox_mode` or `--sandbox` selects the legacy system instead; more restrictive managed requirements still take precedence. See the [permission profile guide](https://developers.openai.com/codex/permissions) and its [managed profile allowlist guidance](https://learn.chatgpt.com/codex/enterprise/managed-configuration#control-available-permission-profiles).

Owner-side user configuration: edit `~/.codex/config.toml`, retain unrelated settings and the existing `approval_policy = "on-request"`, remove only the legacy `sandbox_mode` line and `[sandbox_workspace_write]` table, then add this profile. Merge `network_proxy = true` into an existing `[features]` table if one exists rather than duplicating it. Replace the two `<..._ROOT>` placeholders below with the local absolute checkout paths. This grants writes to the Universe tree (including `.git`, for audited local staging/commits), keeps the sibling `npc-generator` tree read-only, grants temp access for tests, and permits only loopback command networking; external command network destinations remain blocked by the active proxy’s allowlist.

```toml
default_permissions = "universe-local"

[features]
network_proxy = true

[permissions.universe-local]
description = "Universe local development; npc-generator remains read-only"
extends = ":read-only"

[permissions.universe-local.filesystem]
":minimal" = "read"
":tmpdir" = "write"
"/private/tmp" = "write"
"<UNIVERSE_ROOT>" = "write"
"<NPC_GENERATOR_ROOT>" = "read"

[permissions.universe-local.network]
enabled = true

[permissions.universe-local.network.domains]
"localhost" = "allow"
"127.0.0.1" = "allow"
```

Then fully restart ChatGPT Desktop and start a fresh Codex session in Universe. If the runtime still reports `.git` read-only, the externally managed execution policy must be updated by its administrator to allow the `universe-local` profile and stop imposing that `.git` restriction; a user config cannot broaden a higher-priority managed denial. The supported managed allowlist is `[allowed_permission_profiles]` with `universe-local = true`, alongside a compatible `default_permissions`. No authorization setting was changed by this Codex execution, and no attempt was made to bypass the current sandbox.

The requested current artifacts are the [65-entry Action coverage matrix](../encounters/action-implementation-coverage.md) and [playtest README with the seven original scenarios](../../workspace/projectile-playtest/README.md). The profile scope does not authorize pushing, and none was performed.

## 65-Action status accounting

The reconciled per-entry matrix is **11 DONE (bounded), 54 PARTIAL, 0 OPEN, 0 BLOCKED**. DONE means the described bounded scope has evidence, not that the Action is complete under the global Action Completeness gate. The full 65-name/status table and each PARTIAL gap are in [the canonical coverage matrix](../encounters/action-implementation-coverage.md).

The 11 bounded DONE entries are: Parry (unarmed), Touch, two-handed swing at being, two-handed thrust at being, two-handed swing at object, two-handed thrust at object, break weapon (unarmed), Change facing, Change posture, Span crossbow, and Load crossbow. The other 54 named entries are: Deflect, Delay, Pick up, ready object, Run, Shoot at Location, Spot, Block, Dodge, Parry (armed), Yield, Charge, coup de grace, feint (armed), feint (unarmed), Shield bash, Shoot at Object, Stun, Subdue, swing at being, Throw, thrust at being, Listen, Search, don shield, Draw, Drop, Orient Tower Shield, Plant Tower Shield, Regrip, remove shield, break weapon (armed), disarm (armed), disarm (unarmed), swing at object, thrust at object, break hold, bull rush, end-run, grab being, grab object, grapple, grapple escape, overrun, pin from above, pin from below, Pull, release grip, reverse, takedown, trip, wrest, Nock, and Move. Their specific remaining bounds appear in the matrix; catalog membership does not itself count as implementation.

The owner’s permanent operating decisions and accepted R74/R75 bounded scopes were preserved. No interactive browser authorization was requested. This report distinguishes native tests, Save/Load, shipped JavaScript and actual production HTTP checks; it does not claim an interactive browser walkthrough.

## Persistence performance and compatibility

The demonstrated seed-74031, 265-second, five-Being Heavy Catapult Encounter was profiled at EntityInspection field level. The source of excessive history growth was the complete `pre_action.target_awareness_history` field copied into every Being’s EntityInspection at every committed second. That history is derived from observer-owned Target history and is needed transiently for full-trajectory Deflect eligibility. It is not a separate authoritative fact. The duplication entered with commit `5abedf3b43e21330005e39b1dfdf5abbb10fc1cc`, which attached the trajectory-awareness snapshot to evaluation context. The accepted U-PER-SCALE-001 architecture reconstructs historical projections from compact factual history; persisting the whole derived awareness projection bypassed that design.

Matched seed-74031 wrapper profiles establish the change:

| Profile | History | Progression | Save | Load | Archive |
|---|---:|---:|---:|---:|---:|
| After compact-delta/in-place replay, before derived-field removal | 53,274,670 B | 351.790 s | 152.502 s | 185.730 s | 1,510,724 B |
| After excluding duplicated trajectory awareness from stored EntityInspection updates | 178,241 B | 177.726 s | 6.754 s | 11.139 s | 521,328 B |

Both runs use the production Generate and Action APIs, native interval progression to the same t=265 state, and the Arena Save/Load wrapper. Both restored the pending Action and continued with the same result and RNG. The second run reduces history by 99.67% relative to the first. It is not a new 265-request served-HTTP timing. The accepted U-PER-SCALE-001 scale profile measured 1,193,049 B of factual history and 2,497,480 B of saved data on its distinct 64-Action/200-quiet-boundary workload; that workload is not a same-scenario timing comparison. The current siege profile is again smaller than that accepted history payload.

The earlier 105,774,270-byte capture was before compact delta encoding; compact deltas reduced it to 53,274,670 B, and excluding the derived awareness field removed the remaining repeated growth. History still preserves committed facts, native identities, pending Actions, RNG, boundary digests, source-receipt checks, legacy reads and whole-archive validation. Native history, native Save, nested Arena native state, and portable Arena archive caps are all **64 MiB**. The nested Arena cap previously raised to 128 MiB has been returned to 64 MiB. No client timeout or validation rule was relaxed.

A second integrity defect affected repeated Save after replay: `native_history._apply(..., copy_state=False)` installed nested dictionaries/lists from the change log by reference. A later nested-path update then mutated the log value and invalidated its recorded digest. Replay now detaches nested values on installation. The successful Deflect → later Being contact → Save/Load/continue → second Save/Load test passes with strict digest checks. This corrects replay aliasing without substituting state or weakening compatibility rejection.

The seven original playtest archives were loaded through the served production HTTP Load endpoint after these corrections. Each returned HTTP 200 at time zero with the 65-entry Action catalog. SHA-256 matched the original inputs; none was overwritten. The temporary HTTP server was stopped after verification.

## R76 Rope integration

The owner-adopted [R76 decision](../encounters/encounters-consistency-decisions-r76.md) is included in generated [operative rules R76](../encounters/operative-encounter-rules-r76.md). Slack-to-taut capture occurs at its actual subsecond instant, is inelastic and conserves axial momentum with half the active Rope span’s mass allocated to each side. Authoritative positions retain R63 precision. Slack/taut state continues to derive from persistent Rope identity, Grip receipts, represented span and endpoint positions.

`pull_physics.resolve_slack_rope_capture` and interval staging apply the adopted one-axis capture while preserving tangential components. The native test `test_r76_slack_rope_captures_subsecond_and_persists_full_precision` establishes actual capture, equal captured axial velocity, precise endpoint separation and deterministic fresh Save/Load continuation. The existing taut tug regression continues to cover independent force samples, coupled motion, traction/tensile constraints, Rope friction, stopping and Save/Load.

The production Generate UI now offers `physical-rope-tug-demo`, seed **74081**, 10 × 10 map, 1000 XP, no ground profile/upload, unequipped Beings, Player vs Arena, no autonomous strategy, unspecified size categories. It places two explicitly shaped Beings at opposite ends of a persistent Rope. The Action composer lets each participant make ordinary Grab Object, Pull and Release grip selections; a paired same-second Pull is submitted as one native Choice. The focused route test checks both successful Grips, dynamic Pull availability and both actor choices, actual participant/Rope displacement, pending Save/Load and matching continuation, then releases one Grip and verifies the other remains. An additional real loopback production-HTTP session exercised Generate, Run, both Grabs, actor-specific Pull choices, simultaneous opposing Pull, Save, Load, and two seconds of continuation at Encounter second 5. The exact owner reproduction steps are in [the playtest README](../../workspace/projectile-playtest/README.md).

The supported Rope model remains deliberately one-axis. Flexible shape/bending, tying or joining Rope to other Objects, changing Rope length, shock-induced failure/injury and arbitrary multi-axis environmental systems are not inferred. Further supported path/occupancy and environmental cases remain in the Pull matrix.

## Verified remaining deficiencies

- The 54 PARTIAL Action rows retain their exact named bounds in the canonical matrix. In particular, Draw, Drop, Nock, Delay and Move all have working ordinary pathways, but their rows still require broader equipment/custody provenance, compatible projectile/launcher context, interruption/continuation, or Action-level chronology and cross-mode acceptance. They remain PARTIAL; no new mechanics or stronger completion claims were inferred.
- Projectile work still lacks some supported material/armor pairings, broader same-boundary collision orderings, and phase-specific failure/Save/Load cases. Unmodeled armored-Being tissue interaction, magic Defense Levels, future custom armor coverage, and unsupported target materials remain fail-closed. No new adopted rule deficiency was identified for the R74 full/minimum-crew siege cases or the R76 one-axis Rope capture decision.
- The canonical Action matrix also retains explicit narrower gaps for other PARTIAL actions, including generic Object readiness, crossbow/hand/custody combinations, remaining Grapple/Grip concurrency, broad shield interactions, custom environmental forces and unsupported geometry. The matrix is the source of the named next outcomes; deferred mounts, flexible Rope mechanics, and unadopted magic are not silently treated as accepted work.
- **OWNER VERIFY:** owner-led visual review and exploratory Arena walkthrough. This is separate from engineering acceptance and does not block focused native, persistence, HTTP or shipped-JavaScript work.

## Verification performed

## 2026-11-29 — Git authorization verification and local commit recovery

The configured user profile is `universe-local`; it grants write access to the Universe tree and read-only access to the sibling NPC Generator checkout. A temporary exclusive file create/write/fsync/remove probe in `.git` returned `EPERM` under the ordinary session command sandbox. `os.access` confirmed the NPC Generator directory is readable and not writable. The same non-destructive `.git` probe succeeded through the approved elevated command path, creating, fsyncing, and removing its temporary file. Thus local Git writes were authorized for this request through that path, while the ordinary session command sandbox still imposes a higher-priority `.git` restriction. No NPC Generator write was attempted.

The reviewed U-ACT implementation, Arena integration, persistence, and focused regression paths were secured in local commit `5b92da0` (`Secure reviewed U-ACT Arena and persistence fixes`). The accompanying status, adopted R76 rules, coverage, and evidence were secured in `d6e61a7` (`Record U-ACT R76 status and reviewed evidence`). Only the explicit U-ACT path lists were committed; unrelated staged CAP deletions and U-THROW rename, plus unrelated untracked operating-contract, reference, and local archive material, remain outside both commits. The staged publication-safety audit passed before both commits (`files=40` for the implementation commit and `files=17` for the evidence commit; zero findings each). No Action-completeness work was resumed, no push occurred, and no history was rewritten.

The session start timestamp was not captured at task entry. End: `2026-11-29T14:44:37Z`; elapsed duration is not calculable without inventing a start time.

Focused checks passed:

```text
PYTHONPATH=src:tests:examples .venv/bin/python -B -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r76_two_participant_rope_tug_arena_http_save_load_continuation \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r75_authored_object_pull_arena_path_and_http_save_load_continuation -v
# 2 passed

PYTHONPATH=src:tests:examples .venv/bin/python -B -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r76_slack_rope_captures_subsecond_and_persists_full_precision \
  tests.test_action_evaluation.TestActionEvaluation.test_r75_taut_rope_tug_couples_two_pullers_and_persists \
  tests.test_projectile_deflect.ProjectileDeflectTests.test_native_throw_is_intercepted_by_prepared_deflect_and_keeps_object_id \
  tests.test_native_history.NativeHistoryTests.test_entity_inspection_does_not_duplicate_deflect_awareness_history -v
# 4 passed

PYTHONPATH=src:tests:examples .venv/bin/python -B -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_action_filter_counts_refreshes_and_restores_session_preference -v
# 1 passed (shipped JavaScriptCore harness)

PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHONPATH=src:tests:examples .venv/bin/python -B -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_page_initialization_generate_and_load_controls \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_generate_defaults_and_original_archive_load_on_production_http_server \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_action_filter_counts_refreshes_and_restores_session_preference -v
# 3 passed: complete shipped-page JavaScriptCore initialization/handlers; real loopback production HTTP GET, Generate, and Load of the original fixed-Shoot archive; and Action filter refresh regression.

```

Production HTTP Load returned 200 for all seven untouched original archives with time 0 and 65 Action entries; the route response schema reports `time_seconds`. Their exact hashes are guarded by the delivery checker. The matched t=265 profile completed the same pending Save/Load continuation. The reproducible production-API benchmark and field-level history breakdown are retained in [benchmark_r75_generated_siege_history.py](../../examples/benchmark_r75_generated_siege_history.py); the native graph comparison is retained in [benchmark_r75_siege_history.py](../../examples/benchmark_r75_siege_history.py). No broad regression suite or interactive browser walkthrough was run in this execution.

The lightweight delivery gate is `python tools/check_uact_delivery.py --report`; it checks report structure and execution timing, exact ID/status reconciliation, retained bounded DONE sentinels, original archive hashes, the single ACTIVE program, compact-history/R63 invariants and the 64 MiB bound. It passed after this report was reconciled.

No full suite or interactive browser run was performed. The three focused controls/filter tests ran in 3.201 s and passed. The documented launcher was also started at port 8053: its served `/` returned HTTP 200 with the requested defaults/handler, its Generate route created a time-zero 12×10 Encounter, and its Load route accepted the untouched original fixed-Shoot archive at time zero with 65 Action entries. The launcher was stopped after verification. The test’s ephemeral loopback server also shuts down in `finally`; the owner’s visual/interactive check remains owner-led.

## Execution record

R76/persistence execution — Start: `2026-11-29T00:06:45-03:00` | End: `2026-11-29T00:38:20-03:00` | Elapsed: `PT31M35S`.

Arena usability/Git-permissions execution — Start: `2026-11-29T08:49:45-03:00` | End: `2026-11-29T09:05:47-03:00` | Elapsed: `PT16M02S`.

Root `AGENTS.md` was read from this checkout and applied. The checkout is `main` at `12cfc23ef6c586f34bd7aa4c022fe567f3107766`, tracking `origin/main` and 276 commits ahead. The index and worktree contained pre-existing staged and unstaged modifications plus unrelated untracked files. This execution did not stage or alter the index, and all seven archives were preserved. No blanket staging, reset, clean, stash, push or history rewrite occurred. The active managed execution profile denies writes to `.git`, so no audited commit was possible; the reviewed source/docs changes remain in the worktree. The temporary HTTP server was shut down by the focused test.

**Disposition:** U-ACT-FULL-003 remains ACTIVE / NOT YET ACCEPTED. By the current owner direction, do not resume Action-completeness implementation until the new Generate/Load controls are owner-verified and scoped Git write authorization is effective. Once that operational/usability boundary is accepted, continue the matrix’s 54 PARTIAL Action scopes; this execution did not change them. No Git commit was attempted because the session’s effective managed profile makes `.git` read-only. The next owner verification is to restart the production command above, hard-refresh `http://127.0.0.1:8053/`, confirm defaults/validation, Generate one Encounter, then load `01-shortbow-fixed-shoot.uarena`; after owner review, create a fresh Codex session using the `universe-local` profile and verify its effective `.git` write scope before scoped audited local commits. No cause is unknown: this execution completed the owner-authorized operational diagnosis and Arena control correction, while broader Action work remains explicitly suspended by the owner.

## Fresh Codex continuation — one Deflect against two same-boundary projectiles

The current owner invocation explicitly continued the existing U-ACT-FULL-003 assignment under the repository-root operating contract. The earlier session's visual walkthrough remains **OWNER VERIFY**; it is no longer treated as a blocker to independent native, HTTP, shipped-JavaScript or persistence engineering. The non-destructive approved-path Git metadata write probe passed. Commit `0a5e8ff93d2d5fad55e533128b6540c224de453e` contains only the new native regression, the U-ACT-029 evidence update, and this report checkpoint; the isolated-index publication-safety audit passed with three files and zero findings. No remote publication occurred. The real index was aligned only on those committed paths afterward; the pre-existing staged CAP deletions and U-THROW rename remain unchanged, and the unrelated dirty/untracked files remain untouched. Local `main` is now 280 commits ahead of `origin/main`.

Added a native integration regression with two independent Throwers, two profile-backed arrows, one readied Deflect and a shared profiled Being. Both projectiles arrive in the same Encounter boundary. The earlier eligible reach event consumes the one-shot Deflect; the other arrow contacts the Being. Saving immediately before impact and continuing in a fresh interpreter reproduces the Encounter time, both full projectile states/receipts, target HP and RNG. The scenario uses represented facing for the lying Being and does not introduce an additional timing or combat rule. The 65-Action register remains 11 bounded DONE / 54 PARTIAL; U-ACT-029 remains PARTIAL.

The Arena usability acceptance checks were also rerun for the layered hex inspector/icon contract and observer weapon-family recognition. No interactive browser action was performed. During test development, one combined invocation used a nonexistent test class name; the corrected selector passed. An initial native fixture run lacked the adopted facing fact for a lying Being; the fixture was corrected, with no production defect found.

Focused verification:

```text
PYTHONPATH=../npc-generator:src:examples:tests .venv/bin/python -B -m unittest \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_hex_inspector_and_consistent_accessible_equipment_icon_contract \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_observer_equipment_recognition_uses_group_skill_before_exact_weapon_type -v
# 2 passed, 0.352 s

PYTHONPATH=src:tests .venv/bin/python -B -m unittest \
  tests.test_projectile_deflect \
  tests.test_native_throw_arena.NativeThrowTests.test_single_readied_deflect_intercepts_only_one_of_two_native_throws \
  tests.test_native_throw_arena.NativeThrowTests.test_three_simultaneous_throws_combine_observed_deflect_block_and_movement \
  tests.test_native_throw_arena.NativeThrowTests.test_two_simultaneous_projectiles_allocate_distinct_carried_shields -v
# 24 passed, 41.144 s
```

U-ACT-FULL-003 remains ACTIVE / NOT YET ACCEPTED. The exact one-Deflect/two-Throw case is now integrated and fresh-process verified; broader supported material × shield × Block × armor combinations and phase-specific failure/replay cases remain in the existing assignment. Armored-Being contact without an adopted profile remains unsupported. The complete manual served Shoot/Throw/Block/Save/Open walkthrough remains OWNER VERIFY. Continue the same assignment from those matrix gaps; do not reopen the adopted tie rule or infer new material data.

Execution interval — Start: `2026-11-29T15:08:22Z`; End: `2026-11-29T15:29:31Z`; Elapsed: `PT21M09S`.
