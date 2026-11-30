# U-ACT-FULL-003 — Phase 3 playtest delivery

## Result and boundary

**Current execution disposition: COMPLETE** for PT-004 owner-adopted Arena playtest corrections. Phase 1 and Phase 2 remain accepted; PT-001 is owner-confirmed. The latest verification and updated scenario-00 Action availability supersede the earlier PT-004 audit below: Load now activates at saved time, Search/Listen are target-free, Drop exposes held-object parameters, and all four Object-strike rows share the adopted target categories. The PT-002, PT-003, and PT-005 interface improvements remain in place and await owner verification. U-ACT-FULL-003 remains the sole ACTIVE program and is not owner-accepted overall.

Deliverables:

- [Owner walkthrough and diagnostic workflow](../../workspace/encounter-playtest/README.md)
- [65-Action scenario index](../../workspace/encounter-playtest/scenario-action-index.md)
- [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json), [ground loadout profile](../../examples/arena_profiles/action-playtest-ground-kit.json), and 17 current-format starts in `workspace/encounter-playtest/scenarios/`
- [PT-004 scenario-00 availability snapshot](PT-004-scenario-00-action-availability.json), with all 65 exact player-visible Action statuses and reasons
- [Updated live register](../../TASKS.md), with Phase 3 current under the existing ACTIVE program
- [Archived Phase 2 assignment](../assignments/archive/U-ACT-FULL-003-phase2-comprehensive-reassessment.md) and [accepted Phase 2 report](archive/U-ACT-FULL-003-phase2-reassessment-report.md)

The seven original projectile-playtest archives remain historical evidence and pass the existing byte-hash gate. The new starts are separate current-format files.

## Repository and scope

Execution start: `2026-11-30T14:18:37-03:00`

Execution end: `2026-11-30T15:09:20-03:00`

Elapsed: `PT50M43S`.

At task entry the checkout was `main`, HEAD `d0a4bfe646e2`, upstream `origin/main`, 318 commits ahead, and had extensive staged, unstaged, and untracked project work. Existing index and unrelated work were preserved. Local reviewed artifacts use an isolated Git index. No independent `npc-generator` files were changed. No push occurred.

The accepted R78 rules and all 65 bounded Action statuses are unchanged. The only runtime addition is an authored, five-Being Bull Rush playtest setup and its strict current-format scenario recognition; it changes no Action resolution or adopted rule. The authored placements are committed before initial observer evidence is seeded, so the target and aligned Being obstruction are visible with independent observer-owned evidence. The setup retains a Heavy Catapult emplacement outside the axial lane and keeps the full crew within the profile's 1.5 m station.

## Scenarios and owner workflow

The 17 starts cover: an unstructured generated free-play encounter; equipped ground Objects/weapons/shields; unarmed contact and positional control; Dagger Draw; fixed/tracked Bow Shoot; Light and repeating crossbows; seeded Deflect success/failure references and Dodge; Spot/Search/Listen; free Object Pull; two-participant Rope tug with pending Save/Load; Light/Heavy Catapult and Trebuchet full/minimum crews; and the R78 one-target sequential-Being-obstruction Bull Rush alignment.

Each row in the [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json) records its seed, setup, XP/map, equipment/controller setup, Action catalog count, initial actionable count, time-zero state, archive byte size and HTTP Generate/Save/Load result. Every file begins at Encounter time 0 and projects all 65 canonical Action IDs. The dedicated Bull Rush scenario names the attacker, one designated target and next Being obstruction, keeps all five Beings observable, and loads in a fresh process with identity intact. It authors a starting alignment, not a successful contest or guaranteed motion; the walkthrough explains that choice sequence and outcomes control whether the coupled sequence occurs.

The walkthrough gives exact start files, actor labels/state, UI steps, observable expectations, optional follow-ups, prerequisites and seeded-result qualifications. It explicitly notes paths that are conditional or unavailable at start, including Grapple Escape, Coup de grace, same-Being Multiple-action skill, and unrepresented profiles. Catalog presence is not presented as immediate eligibility. The recommended first handful precedes projectile and physical-work scenarios.

Launch from the repository root:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py \
  --port 8053 \
  --ground-loadout-profile examples/arena_profiles/action-playtest-ground-kit.json
```

Open `http://127.0.0.1:8053/`. Load a supplied `.uarena` with **Load Encounter**; save owner progress under a new filename using **Save Encounter**. The README documents restart/hard-refresh and stopping only the launched process. The server was also launched by the actual command with port `0` for a nonconflicting loopback check; it served the shipped page and exited cleanly when stopped.

## Reproducible diagnostics

The owner workflow is in the README: save a current-format “before” archive, record scenario/actor/Action/parameters/boundary plus expected and actual observable behavior, and save an “after” archive if possible. Repeat from the before archive with the same ordered choices to check deterministic reproduction. Share those native Saves and factual notes privately. The existing current-format history and RNG state support on-demand diagnosis; `--trace-ui` is an optional bounded trace. No telemetry, duplicate history or general replay service was added. Player-facing notes do not expose hidden objective facts.

## Verification

- **Initial report verification (superseded by PT-001):** the prior execution recorded production Generate/Save/Load and fresh-process checks for 17 files. That did not certify the package against the source tree now presented to the owner; the actual owner Load reproduced HTTP 409 after source files had changed. See the PT-001 evidence below. The previous check was inadequate as a final package gate because it did not rerun all delivered files on a fresh server after the last source change.
- **Shipped server:** the actual `examples/generated_arena_browser.py` launcher, supplied ground profile, IPv4 loopback page and shipped Load/Action-selector JavaScript were checked. This was an HTTP/server check, not a browser walkthrough.
- **Focused automated verification:** 8 tests passed. This included the new Bull Rush fixture's five-Being/visibility/axial-placement/current-format identity round trip; the existing Heavy Catapult/Trebuchet Save/Load path; shipped page initialization/obsolete-load rejection; Action-catalog reconciliation; shipped-JavaScript scheduling order; and all 3 persistence-capability-matrix tests.
- **Structural delivery gate:** `python tools/check_uact_delivery.py --report` passed: 65 IDs, 65 DONE (bounded), no other statuses, retained closure sentinels, current report structure, sole ACTIVE program, R63/history invariants and all seven original archive hashes.
- `git diff --check` and the required `python tools/check_publication_safety.py --staged` were run for scoped commits; counts/results are recorded in the final commit section below.
- **No full regression suite was run**; the coordinator-accepted Phase 2 result remains 2,619 tests with zero failures/errors. No interactive browser or visual assessment was claimed.

Exact focused commands:

```sh
PYTHONPATH=../npc-generator .venv/bin/python -m unittest \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_r78_authored_bull_rush_obstruction_scenario_has_visible_lawful_axial_roster \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_generated_heavy_catapult_and_trebuchet_full_crew_save_load \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_page_initialization_generate_and_obsolete_load_rejection \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_action_catalog_reconciles_native_controls_without_duplicate_rows \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_actual_shipped_javascript_handlers_order_sprint_update_before_immediate_advance \
  tests.test_persistence_capability_matrix
python tools/check_uact_delivery.py --report
```

Result: `Ran 8 tests ... OK`; delivery gate `PASS`.

## `TASKS.md` and acceptance state

- U-ACT-FULL-003 remains the sole ACTIVE program / NOT YET ACCEPTED overall; Phase 1 and Phase 2 remain accepted. Phase 3 owner playtesting is underway; PT-001 is owner-confirmed and PT-002–PT-005 are implemented, with owner verification requested at this boundary.
- U-ACT-039 remains DONE (bounded). The 65-ID/65-DONE coverage matrix was not reopened.
- No owner rule decision was introduced or reopened. The owner should visually verify PT-002–PT-005 in the Arena and continue the playtest; those human observations remain OWNER VERIFY.

## PT-001 — native inventory compatibility refusal

### Reproduction and exact cause

At execution start, the actual documented command was launched on port 8053:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py \
  --port 8053 \
  --ground-loadout-profile examples/arena_profiles/action-playtest-ground-kit.json
```

Posting the delivered `00-free-play-baseline.uarena` bytes to `POST /api/generated/load` returned HTTP 409 with the owner's exact player-facing message: `Saved Arena file was refused: native inventory compatibility mismatch`.

The Save's compatibility tuple and the then-current server tuple differed in exactly one component: `implementation-source`. The saved digest was `2777d8463f8bf8f82994f7860e6278329cd338bbce093e66250d239e3dd35edf`; the current digest at reproduction was `3a0c8a815a419621933ad2c45c53cabf557252a3b81e38c52963a9b4f23d3546`. The rule-kernel digest matched exactly (`c61342918a383772e8585098eba9f6194c7c5b193fefd6a293c56dee2f88afed`); the authoritative-decision digest matched (`65539e8eef0e4a56601f0811ca2c1d262c696fbc7372d17335510f73e749ee44`); both environments were CPython 3.14.3 with the same binary64 and MT19937 markers. The documented launch used the repository ground-loadout profile; only scenario 01 records profile ID `uact-phase3-ground-kit`, while scenario 00 has no ground profile. The current profile file hash is `c69d6711c8a5c9e0df0dd91d9902e246233fda2dcc59874a34e04db69543ea36` and its last-modified time (14:26:24 local) precedes scenario generation.

The first archive was written at 2026-11-30 14:34:19 local time. Three source files contributing to the whole-source implementation digest were modified afterward, still within the original delivery interval: `src/arena_browser_session.py` at 14:53:37, `src/arena_persistence.py` at 14:54:49, and `src/arena_authored_siege_scenario.py` at 15:00:37. The broad source digest therefore changed while the scenarios retained the earlier fingerprint. Strict current-format validation correctly rejected them; no schema or compatibility check was bypassed. The owner's Python runtime and adopted rule/kernel fingerprints were not the cause.

The earlier report's “all 17” statement described checks made before the final source state was established. The package workflow had no durable test that relaunched the shipped server after the last source edit and loaded every delivered archive. This is why the previous verification did not prevent PT-001.

### Correction and safeguard

Native inventory compatibility refusals now emit a server-terminal diagnostic with the differing compatibility field names and saved/current component values. The HTTP response and player interface continue to expose only the generic refusal; the diagnostic contains persistence compatibility metadata, not hidden Encounter facts.

All 17 scenario starts were regenerated from the manifest's authored setup through the shipped production Generate and Save routes using the current tree. The package was then checked through production HTTP Load and current-format Save/Load. Scenario 03 used the same shipped launcher with its authored Draw fixture enabled; the others used the documented ground-profile configuration. The seven historical projectile archives were not touched.

Permanent regression `tests/test_playtest_scenario_delivery.py` launches a fresh `examples/generated_arena_browser.py` process, loads each of the 17 delivered files over HTTP, saves each loaded state, and loads that current-format Save again. `tests/test_native_compatibility_diagnostics.py` asserts that the server log identifies the mismatched field without checkpoint content; the browser-route regression retains its generic player-facing refusal. The owner's documented 8053 launch command and URL remain valid. The owner later confirmed that `00-free-play-baseline.uarena` loads; no repeat retry is required for PT-001.

### Final current-tree verification

- Fresh production server, port 0: 17/17 delivered scenario files loaded over HTTP with status 200. For each file, HTTP Save and a second HTTP Load also returned 200. Every restored start remained at Encounter time 0. The current native inventory fingerprint is `fbfd1a323ca74635e59d0e1e9911398e3c599b850a3a5d3365c034e95b9dc6e3`; rule-kernel and authoritative-decision fingerprints remain the values above; runtime is CPython 3.14.3.
- Final focused tests: `TestNativeCompatibilityDiagnostics.test_refusal_logs_component_details_without_checkpoint_content`, `TestGeneratedArenaBrowser.test_shipped_page_initialization_generate_and_obsolete_load_rejection`, and `TestPlaytestScenarioDelivery.test_all_delivered_starts_load_and_round_trip_on_fresh_production_server` — 3 tests passed in 13.067 s on the committed current tree.
- `python tools/check_uact_delivery.py --report` passed: 65 canonical IDs, all DONE (bounded), R63/history invariants and all seven historical archive hashes.
- No full regression suite was run. The accepted Phase 2 result of 2,619 tests with zero failures/errors remains the recorded baseline. No interactive owner walkthrough was performed by Codex.

At this continuation's start, the checkout was `main` at `0f8815f25e0c`, tracking `origin/main` and 320 commits ahead. The shared index already contained staged changes/deletions and the worktree held unrelated modified and untracked repository work; none was reset or replaced. Commits used isolated indexes with explicit paths. `docs/ideas/inbox/` was empty. No independent repository was changed and no push occurred.

Execution interval for this PT-001 continuation: Start `2026-11-30T20:03:30Z` (`2026-11-30T17:03:30-03:00`); End `2026-11-30T20:33:20Z` (`2026-11-30T17:33:20-03:00`); Elapsed `PT29M50S`. The preceding Phase 3 preparation interval remains `2026-11-30T14:18:37-03:00`–`2026-11-30T15:09:20-03:00` (`PT50M43S`). Summed active time for these two Phase 3 preparation/PT-001 executions is `PT1H20M33S`; calendar time from the first start through this end is `PT3H14M43S`.

PT-001 code/diagnostic/regression commit: `a10ece5cb892`. Scenario, manifest, README, and TASKS commit: `39d34243169a`. Narrow delivery-gate adjustment commit: `59324e631edc`; it permits only the new PT-001 diagnostic/fresh-server regression files in post-closeout checks. Each reviewed set passed `git diff --cached --check` and `python tools/check_publication_safety.py --staged` (`files=3`, `files=20`, and `files=1`, respectively; zero findings). They are local only. This report-only update records the final execution interval. No push occurred.

## Local commits and safety

Engineering artifact commit: `68b0d40816a0`. The final report/checker commit is separate. Both are local only; nothing was pushed. Scoped commit staging used an isolated index to preserve the shared pre-existing index. Each commit used an explicitly reviewed path list and passed `python tools/check_publication_safety.py --staged` with zero findings; `git diff --check` passed for those paths. Broader staged/unstaged/untracked project work remains untouched.


## PT-001 owner confirmation

The owner confirms that the delivered `workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena` now loads successfully. The prior PT-001 correction remains in force: the saved archive had an obsolete whole-source compatibility fingerprint; the current-format route continues to reject mismatches and report the differing server-side fields. No compatibility validation was weakened. The earlier recorded fresh-server 17/17 Load and Save/Load results and byte-preservation of the seven original projectile archives remain unchanged.

## PT-002–PT-005 — Being inspection and Action catalog

### Implemented presentation

- Being rows in the visible-entity list and Being markers on the map show only the observed Being name and type while hovered. The tooltip is removed on pointer leave, leaving the marker hit area, blur, or opening inspection. Existing click-to-inspect behavior remains. Tooltip content comes from observer-visible `entities` only; it never reads Reality, hidden objective state, or the NPC source specification.
- The Being dialog has exactly seven full-width collapsible sections in the requested order. Section I places Identity then Experience on the left and Hands then Condition on the right. Section III puts Abilities left and Skills right. Section V puts Carried Equipment left, Other Objects right, and carried weight/encumbrance across the bottom. Section VI is titled “Action program” and retains the existing composer. Section VII is titled “Generated NPC specification (cheating),” preserves the source-record boundary note/content for the player’s own specification, and defaults closed. The entire VII section collapses as one unit. Expand all/Collapse all persist each section state through `sessionStorage` for the browser session. The Object inspector’s existing Action-selector collapse behavior is retained.
- Being position components are displayed using one decimal place. This formatting is local to the presentation; the native position remains unrounded. Other Objects and Being identity/details are rendered only from the observer-owned view.
- The 65 stable native Action IDs are sorted into the owner’s ten requested groups. The supplemental multiple-action controls stay with Being/Object manipulation and do not create duplicate group headings. Categories are collapsible and retain the requested order while actionable-only filtering hides empty categories. Canonical actionable/total counts and native unavailability reasons remain. Each row identifies its selected Being/Object target or explains that it is a defensive, possession, perception, actor-state, or general/movement Action; Delay, Run, and Move are not represented as targeting the selected Being.

### PT-004 scenario 00 audit — superseded by immediate activation

The earlier audit below this heading assumed the pre-PT-004 start path, where Load left the Encounter inactive and Run was the first-choice activation mechanism. PT-004 explicitly supersedes that model. Its old availability counts and explanations are removed from current reporting; the complete current scenario-00 availability snapshot is linked in the PT-004 closeout below.

### Verification and limits

- `PYTHONPATH=../npc-generator python -m unittest tests.test_arena_playtest_ui -v` — **2 passed**. The route test invokes the production request-handler dispatch for `/api/generated/load`, `/inspect`, and `/run`; the shipped-JavaScriptCore harness executes the actual rendered functions and checks the seven sections, order/layout, session preference restore, 0.1 m display without source-state mutation, NPC section boundary, all 65 exact IDs/order, supplemental controls, filter/group behavior, tooltip removal/privacy, and preserved click inspection.
- Focused existing checks: `test_shipped_action_filter_counts_refreshes_and_restores_session_preference`, `test_shipped_page_initialization_generate_and_obsolete_load_rejection`, `test_action_catalog_reconciles_native_controls_without_duplicate_rows`, `test_action_inventory_is_invariant_across_beings_targets_time_and_save_load`, and `test_character_sheet_reads_native_state_without_history_or_opponent_disclosure` — **5 passed**. The full regression suite was not run.
- A fresh listening server could not be started in this managed execution environment: binding `127.0.0.1` failed with `PermissionError: [Errno 1] Operation not permitted`. The tests therefore exercised the shipped production HTTP route handlers in-process and actual shipped JavaScript in JavaScriptCore; no claim of a fresh TCP-server verification is made for this PT-002–PT-005 execution. PT-001’s separately recorded fresh-server 17-scenario verification is unaffected.
- The seven historical projectile archives and all 17 delivered current-format scenario files were not modified. No native rules, Action resolver, persistence schema, or R78 mechanics changed. No broad Action development, full suite, Phase 2 reassessment, or push occurred. No interactive browser or owner visual verification was performed by Codex.

### Return boundary

PT-001 is owner-confirmed. PT-002–PT-005 are engineering-complete pending owner visual/playtest verification. The owner should use the existing launch command and scenario 00, hover the opposing Being marker and visible-entity row, inspect the seven-section dialog, expand/collapse sections and Action groups, compare the start/activated Action availability, and continue the walkthrough. This report does not claim owner playtest acceptance.


## PT-002–PT-005 execution closeout

- Execution disposition: **COMPLETE** for the assigned engineering corrections; return to the owner verification boundary.
- Execution interval: Start: `2026-11-30T21:33:21Z` | End: `2026-11-30T22:24:07Z` | Elapsed: `PT50M46S`.
- Source and focused regression commit: `d420b06f8e9a` (`Implement Phase 3 Being inspection corrections`), local only. Delivery-gate allowlist commit: `354e19537b1e` (`Allow assigned Phase 3 UI closeout materials`), local only.
- Verification: 7 focused tests passed against the exact committed source snapshot; `python -m py_compile examples/arena_web.py tests/test_arena_playtest_ui.py` passed; `python tools/check_uact_delivery.py --report` passed the 65-DONE, R63/history and seven-archive gates. No full regression suite was run.
- The code commit's isolated staged paths were `examples/arena_web.py`, `tests/arena_action_filter_js_harness.swift`, `tests/arena_being_dialog_js_harness.swift`, and `tests/test_arena_playtest_ui.py`. `git diff --cached --check` and `python tools/check_publication_safety.py --staged` passed with zero findings.
- Task-entry checkout: `main` at `dd087c5b531f`, tracking `origin/main`, 324 commits ahead. The shared index and worktree contained extensive pre-existing staging and unrelated modifications; only the reviewed UI/test, gate, TASKS, and report paths were committed through isolated indexes. The TASKS/report documentation commit is `ac9be781a2ca`; the prior report-only bookkeeping commit is `d66f988c7056`. Both are local. The shared index and unrelated work remain preserved. No push occurred.


## PT-002–PT-005 continuation checkpoint

- This continuation adds the exact scenario-00 time-zero unavailability explanations above, derived from the delivered archive through the production `/api/generated/load` and `/api/generated/inspect` handlers. The focused route test and `python tools/check_uact_delivery.py --report` both passed; no suite-wide run was made.
- Historical PT-002–PT-005 counts were superseded by the owner-adopted PT-004 immediate-activation model. The PT-004 closeout below records the current start-state counts, exact remaining reasons, and owner verification boundary. TASKS.md continues to identify U-ACT-FULL-003 as the sole ACTIVE program.
- Execution interval: Start `2026-11-30T22:26:26Z`; End `2026-11-30T22:28:51Z`; elapsed `PT2M25S`.
- Termination disposition: **COMPLETE** for this continuation; there is no remaining engineering work in the authorized PT-002–PT-005 corrections.

## PT-004 — owner-adopted playtest corrections

### Implementation

- Loaded Encounters now activate at their saved time before the Load response is published. Generated sessions are active at time zero as well. Activation changes only native progression/activation state: it does not move time, draw RNG, create Actions, or modify pending Actions. Run is an ordinary movement Action.
- Search and Listen are eligible without a selected target or represented discovery candidate. A six-second no-candidate resolution completes lawfully without fabricating evidence, reading hidden identity/properties, or consuming discovery RNG. Existing authored premises, successful observer-owned evidence, and Reality/Observation separation remain intact.
- Drop is catalog-available whenever an eligible held Object can be dropped. Its parameters include the visible held Dagger in scenario 00; no separate Object inspection is needed. The shipped interface submits that option to the native custody Action.
- Swing/Thrust at Object and both two-handed variants accept the same perceived Object categories, including nested/attended/worn Objects and animated Being identity. Native R78 resolution retains target-circumstance handling; two-handed hand/size/weapon constraints remain. The catalog does not reject by reach or path before resolution, and its explanation now says where those checks occur. Unsupported magical-save provenance still fails closed.
- The Nock reason now describes its own Bow/Arrow prerequisites and timing, distinctly from Ready.
- The owner’s rapid-development choice was followed: all 17 current-format starts were regenerated after the last source edit. The seven historical projectile archives remain byte-identical.

### Scenario 00 availability audit

The [complete 65-row availability snapshot](PT-004-scenario-00-action-availability.json) was captured by loading the delivered scenario in the native session implementation. It contains player-visible labels/reasons only, with no hidden objective facts or opaque entity handles. At time 0 the Encounter is active, has no pending Actions, and has 65 catalog entries. Nine are actionable before selecting another target: Delay, Run, Dodge, Listen, Search, Drop, Move, Change facing, and Change posture. Drop offers `Dagger` as a parameter.

The remaining 56 rows are reported individually in the snapshot. Forty-seven presently say “Select …” and are catalog/parameter selection gates; they do not by themselves mean their native Action is ineligible after a lawful target/parameter is selected. The remaining nine explain current actor/resource/equipment/skill state or an explicit representation limitation: Deflect (free hand and skill), Ready Object (no object motion available that needs Ready), Shoot at Location (no held launcher/compatible ammunition), Block (no shield in a functional arm), armed and unarmed Parry (their held-weapon/skill or functional-arm/skill requirements), Coup de grace (a helpless perceived Being and supported motion), Nock (held ordinary Bow and compatible carried Arrow), and Spot (generated Being geometry is not represented by the native Spot resolver). Search and Listen are actionable without discovery candidates. The Spot geometry limitation is retained and reported; PT-004 did not adopt a new Spot subsystem.

All four Object-strike variants were scheduled and resolved against a worn Armor Object. The focused far-target case confirms that the two-handed variants remain catalog-selectable without a pre-resolution reach check. Native tests cover held Object defense/size and animated Being identity. Remaining restrictions are the adopted weapon/motion/two-handed hand-and-size requirements, actual lawful target selection/perception, native resolution at its boundary, and fail-closed handling where magical-save provenance is missing.

### Verification

- `tests.test_playtest_scenario_delivery.TestPlaytestScenarioDelivery.test_all_delivered_starts_load_and_round_trip_on_fresh_production_server` — **1 passed**. A newly launched production server loaded all 17 final starts via HTTP, saved and loaded each again in current format, and confirmed active time-zero states with 65 catalog rows and no pending programs.
- Ten focused tests passed in 31.935 seconds: pristine activation and current-format restoration; target-free Search/Listen privacy and no-candidate resolution; shipped object-strike selector; all four variants against worn Armor; far-target two-handed selection; shipped JavaScript/UI controls; held Object resolution; two-handed native grip/damage; and fail-closed magical provenance. An additional animated-Being Object-strike test passed. Python compilation of the changed runtime, route, and regression modules passed.
- `python tools/check_uact_delivery.py --report` passed: 65 canonical Actions are DONE (bounded), R63/history and persistence sentinels remain intact, and all seven historical projectile-archive hashes match.
- `git diff --check` passed. No full regression suite or broad Action reassessment was run.

### Execution closeout and return boundary

- Execution disposition: **COMPLETE** for PT-004 engineering; return to the owner verification boundary. No simulation-rule decision remains unresolved.
- Code checkpoint at task entry: `40d4a8c46e69b720798d1a0953d913c23194f0cd`.
- Engineering closeout commits: `50a26c197856dfefa5d584d1931cb7415927d3cc`, `8af9998510c22a796b674e3226eb264cfafc3dba`, `0ebe24204b477cf152b411a9d27b685fc6a9b7f8`, `17aae5eaf79b46ea5fa05bc38d1edaaa9f42fd20`
- Execution start `2026-11-30T22:55:52Z`; continuation checkpoint `2026-11-30T23:12:32Z`; final continuation start `2026-11-30T23:41:01Z`; engineering closeout `2026-11-30T23:58:24Z`; total elapsed `PT1H2M32S` (active continuations included).
- At the scenario/report delivery checkpoint the checkout was `main` at `8af9998` (333 commits ahead of `origin/main`). The shared index and worktree contained extensive pre-existing staged, unstaged, and untracked work. They were not reset, cleaned, stashed, or replaced. No push occurred.
- The reviewed runtime/adoption/test scope was committed locally as `50a26c1` (`Implement PT-004 Arena playtest corrections`) through an isolated index after reviewing 21 staged paths; `python tools/check_publication_safety.py --staged` passed with zero findings. The scenario/report/register package was committed as `8af9998` (`Deliver PT-004 owner playtest scenarios`) after reviewing 23 staged paths; the same gate passed with zero findings. Permanent safeguard commit `17aae5e` extends the post-Phase-2 closeout allowlist to the verified PT-004 adoption record, Search persistence/checkpoint modules, Action availability audit, and PT-004 runtime files. The structural gate passed after that change. All commits are local; the shared index remains preserved.
- PT-002, PT-003, and PT-005 interface improvements remain preserved and **OWNER VERIFY**. No interactive browser walkthrough or visual acceptance is claimed. U-ACT-FULL-003 remains the sole ACTIVE program and is not owner-accepted overall.
