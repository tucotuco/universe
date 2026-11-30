# U-ACT-FULL-003 — Phase 3 playtest delivery

## Result and boundary

**Current execution disposition: COMPLETE** for PT-002–PT-005 engineering corrections and findings reconciliation. Phase 1 and Phase 2 remain accepted. PT-001 is owner-confirmed: scenario 00 now loads. This execution implements observer-known Being hover details, the seven-section Being dialog, a full 65-Action availability review and the requested ordered/collapsible Action presentation. Focused shipped-JavaScript and production-route-handler checks pass. Owner visual/playtest verification remains pending; U-ACT-FULL-003 is still the sole ACTIVE program and is not owner-accepted overall.

Deliverables:

- [Owner walkthrough and diagnostic workflow](../../workspace/encounter-playtest/README.md)
- [65-Action scenario index](../../workspace/encounter-playtest/scenario-action-index.md)
- [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json), [ground loadout profile](../../examples/arena_profiles/action-playtest-ground-kit.json), and 17 current-format starts in `workspace/encounter-playtest/scenarios/`
- [Updated live register](../../TASKS.md), with Phase 3 current under the existing ACTIVE program
- [Archived Phase 2 assignment](../assignments/archive/U-ACT-FULL-003-phase2-comprehensive-reassessment.md) and [accepted Phase 2 report](archive/U-ACT-FULL-003-phase2-reassessment-report.md)

The seven original projectile-playtest archives remain historical evidence and pass the existing byte-hash gate. The new starts are separate current-format files.

## Repository and scope

Execution start: `2026-11-30T14:18:37-03:00`

Execution end: `2026-11-30T15:09:20-03:00`

Elapsed: `PT50M43S`.

At task entry the checkout was `main`, HEAD `d0a4bfe646e2100e43cabbd0a0ff05fbaaa71929`, upstream `origin/main`, 318 commits ahead, and had extensive staged, unstaged, and untracked project work. Existing index and unrelated work were preserved. Local reviewed artifacts use an isolated Git index. No independent `npc-generator` files were changed. No push occurred.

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

At this continuation's start, the checkout was `main` at `0f8815f25e0c2ea52cc400e06feb9448e1a2fbc7`, tracking `origin/main` and 320 commits ahead. The shared index already contained staged changes/deletions and the worktree held unrelated modified and untracked repository work; none was reset or replaced. Commits used isolated indexes with explicit paths. `docs/ideas/inbox/` was empty. No independent repository was changed and no push occurred.

Execution interval for this PT-001 continuation: Start `2026-11-30T20:03:30Z` (`2026-11-30T17:03:30-03:00`); End `2026-11-30T20:33:20Z` (`2026-11-30T17:33:20-03:00`); Elapsed `PT29M50S`. The preceding Phase 3 preparation interval remains `2026-11-30T14:18:37-03:00`–`2026-11-30T15:09:20-03:00` (`PT50M43S`). Summed active time for these two Phase 3 preparation/PT-001 executions is `PT1H20M33S`; calendar time from the first start through this end is `PT3H14M43S`.

PT-001 code/diagnostic/regression commit: `a10ece5cb892c135c3a8edb8e753c6f9b02fd508`. Scenario, manifest, README, and TASKS commit: `39d34243169a1019f396220136553b1e91d3c2c4`. Narrow delivery-gate adjustment commit: `59324e631edc6b5ac32f3e8b503feff5fb75e6d7`; it permits only the new PT-001 diagnostic/fresh-server regression files in post-closeout checks. Each reviewed set passed `git diff --cached --check` and `python tools/check_publication_safety.py --staged` (`files=3`, `files=20`, and `files=1`, respectively; zero findings). They are local only. This report-only update records the final execution interval. No push occurred.

## Local commits and safety

Engineering artifact commit: `68b0d40816a0d200102aaf694c3a5a245d30df7e`. The final report/checker commit is separate. Both are local only; nothing was pushed. Scoped commit staging used an isolated index to preserve the shared pre-existing index. Each commit used an explicitly reviewed path list and passed `python tools/check_publication_safety.py --staged` with zero findings; `git diff --check` passed for those paths. Broader staged/unstaged/untracked project work remains untouched.


## PT-001 owner confirmation

The owner confirms that the delivered `workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena` now loads successfully. The prior PT-001 correction remains in force: the saved archive had an obsolete whole-source compatibility fingerprint; the current-format route continues to reject mismatches and report the differing server-side fields. No compatibility validation was weakened. The earlier recorded fresh-server 17/17 Load and Save/Load results and byte-preservation of the seven original projectile archives remain unchanged.

## PT-002–PT-005 — Being inspection and Action catalog

### Implemented presentation

- Being rows in the visible-entity list and Being markers on the map show only the observed Being name and type while hovered. The tooltip is removed on pointer leave, leaving the marker hit area, blur, or opening inspection. Existing click-to-inspect behavior remains. Tooltip content comes from observer-visible `entities` only; it never reads Reality, hidden objective state, or the NPC source specification.
- The Being dialog has exactly seven full-width collapsible sections in the requested order. Section I places Identity then Experience on the left and Hands then Condition on the right. Section III puts Abilities left and Skills right. Section V puts Carried Equipment left, Other Objects right, and carried weight/encumbrance across the bottom. Section VI is titled “Action program” and retains the existing composer. Section VII is titled “Generated NPC specification (cheating),” preserves the source-record boundary note/content for the player’s own specification, and defaults closed. The entire VII section collapses as one unit. Expand all/Collapse all persist each section state through `sessionStorage` for the browser session. The Object inspector’s existing Action-selector collapse behavior is retained.
- Being position components are displayed using one decimal place. This formatting is local to the presentation; the native position remains unrounded. Other Objects and Being identity/details are rendered only from the observer-owned view.
- The 65 stable native Action IDs are sorted into the owner’s ten requested groups. The supplemental multiple-action controls stay with Being/Object manipulation and do not create duplicate group headings. Categories are collapsible and retain the requested order while actionable-only filtering hides empty categories. Canonical actionable/total counts and native unavailability reasons remain. Each row identifies its selected Being/Object target or explains that it is a defensive, possession, perception, actor-state, or general/movement Action; Delay, Run, and Move are not represented as targeting the selected Being.

### PT-004 scenario 00 audit

The delivered file was loaded through the shipped `/api/generated/load` request handler. At time zero, inspecting `Tobe (Arena)` yields four available canonical Actions: **Delay, Run, Dodge, Move**. This exactly explains the owner’s “four entries” observation; it is four available entries, not an inventory missing 61 Actions. Dodge is natively selectable with zero derived strategy points, and its retained reason says those points derive from Dexterity, Tumble ranks, and armor. Delay is the native wait Action, Run is the first target-free activation Choice, and Move is the separate ordinary movement planner. The updated catalog labels each as general/movement or actor-state and explicitly says it does not target the inspected Being.

At time zero the Being-targeted Swing/Thrust choices require activation of the native Encounter. After the native `/api/generated/run` route, time remains zero but the Encounter is active; the target-specific catalog then exposes ten choices: Delay, Dodge, Charge, Swing at Being, Throw, Thrust at Being, Touch, Move, Change Facing, and Change Posture. Swing and Thrust are available at a measured 5.710426 m center separation (Dagger options, four seconds). Their native reason states that the weapon’s reach is handled by the Action evaluator; no declaration-time reach gate was added. The resolver remains authoritative at impact. Charge still requires the native movement plan/speed/reach requirements; Touch resolves contact at its boundary. The same 65 stable rows remain in both catalogs.

At time zero the production route returns the following exact native reasons for all 61 unavailable canonical Actions (stable ID first). These are observer-facing eligibility explanations; they do not disclose hidden objective data. Availability is reevaluated after native activation.

| Stable Action ID | Action | Exact native unavailability reason |
|---|---|---|
| `deflect` | Deflect | Deflect requires a free functional hand and nonzero Unarmed combat skill. |
| `pick-up` | Pick up | Select a currently perceived ground Object first. |
| `ready-object` | ready object | No other native Ready Object motion is currently available. |
| `shoot-fixed-location` | Shoot at Location | No held launcher and compatible carried ammunition are available. |
| `spot` | Spot | Spot is unavailable for generated Beings: the native Spot resolver requires target geometry; the generated candidate has none and resolves as unmodeled_target. |
| `block` | Block | No native shield is equipped in a functioning arm. |
| `parry` | Parry (armed) | Parry requires an actually held weapon with advanced weapon skill. |
| `parry-unarmed` | Parry (unarmed) | Unarmed Parry requires a functional arm and positive Unarmed skill. |
| `yield` | Yield | Choose a native destination away from the attacker before Yield. |
| `charge` | Charge | Move or choose Run to activate the native Encounter before attacking. |
| `coup-de-grace` | coup de grace | Activate the native Encounter before choosing Coup de grace. |
| `feint-armed` | feint (armed) | Activate the native Encounter before choosing Feint. |
| `feint-unarmed` | feint (unarmed) | Activate the native Encounter before choosing Feint. |
| `shield-bash` | Shield bash | Shield bash requires an eligible equipped shield, known dominant hand, and supported attack motion. |
| `shoot-object` | Shoot at Object | No held bow or crossbow and compatible ammunition are currently available. |
| `stun` | Stun | Select a currently perceived Being and acquire extraordinary Stun skill. |
| `subdue` | Subdue | Select a present Being and hold a represented bludgeon weapon. |
| `swing-at-being` | swing at being | Move or choose Run to activate the native Encounter before attacking. |
| `throw` | throw | ThrowAction requires explicitly selected native transactional progression |
| `thrust-at-being` | thrust at being | Move or choose Run to activate the native Encounter before attacking. |
| `touch` | Touch | Activate the native Encounter before choosing Touch. |
| `two-handed-swing-at-being` | two-handed swing at being | Select an aware opposing Being and a held weapon that passes the native two-handed hand, shield, timing, reach and skill checks. |
| `two-handed-thrust-at-being` | two-handed thrust at being | Select an aware opposing Being and a held weapon that passes the native two-handed hand, shield, timing, reach and skill checks. |
| `listen` | Listen | No unfamiliar participant has a supported source fact for this discovery Action. |
| `search` | Search | No unfamiliar participant has a supported source fact for this discovery Action. |
| `don-shield` | don shield | Select a currently perceived carried Shield. |
| `draw` | Draw | Select a currently perceived, carried Weapon first. |
| `drop` | Drop | Select an Object held in your functional hand. |
| `orient-tower-shield` | Orient Tower Shield | Select an owned planted Tower shield to choose its facing. |
| `plant-tower-shield` | Plant Tower Shield | Select a carried, unborne Tower shield to plant it at the current location. |
| `regrip` | Regrip | Select a held Object and an empty functional hand. |
| `remove-shield` | remove shield | Select a currently perceived carried Shield. |
| `break-weapon-armed` | break weapon (armed) | No currently perceived pending attack by this Being targets the player. |
| `disarm-armed` | disarm (armed) | Select a perceived weapon held by the opposing Being. |
| `disarm-unarmed` | disarm (unarmed) | Select a perceived weapon held by the opposing Being. |
| `swing-at-object` | swing at object | Select a currently perceived Object first. |
| `thrust-at-object` | thrust at object | Select a currently perceived Object first. |
| `two-handed-swing-at-object` | two-handed swing at object | Select an unattended Object and a held Weapon that passes native two-handed timing, size, reach, path, and hand checks. |
| `two-handed-thrust-at-object` | two-handed thrust at object | Select an unattended Object and a held Weapon that passes native two-handed timing, size, reach, path, and hand checks. |
| `break-hold` | break hold | Activate the native Encounter before physical-contact Actions. |
| `bull-rush` | bull rush | Activate the native Encounter before physical-contact Actions. |
| `end-run` | end-run | No currently clear exit hex is reachable through this Being at the selected ordinary movement rate. |
| `grab-being` | grab being | Activate the native Encounter before physical-contact Actions. |
| `grab-object` | grab object | Select a currently perceived weapon held by an opposing Being. |
| `grapple` | grapple | Activate the native Encounter before physical-contact Actions. |
| `grapple-escape` | grapple escape | Activate the native Encounter before physical-contact Actions. |
| `overrun` | overrun | Activate the native Encounter before physical-contact Actions. |
| `pin-from-above` | pin from above | Activate the native Encounter before physical-contact Actions. |
| `pin-from-below` | pin from below | Activate the native Encounter before physical-contact Actions. |
| `pull` | Pull | Pull requires an established physical Grip on the selected Being. |
| `release-grip` | release grip | You do not maintain a physical Grip on this Being. |
| `reverse` | reverse | Activate the native Encounter before physical-contact Actions. |
| `takedown` | takedown | Activate the native Encounter before physical-contact Actions. |
| `trip` | trip | Activate the native Encounter before physical-contact Actions. |
| `wrest` | wrest | Select a currently perceived weapon held by an opposing Being. |
| `nock` | Nock | Ready prepares only the selected motion; the benefit remains until this Weapon is used. |
| `break-weapon-unarmed` | break weapon (unarmed) | Unarmed Break weapon requires positive Unarmed combat skill. |
| `change-facing` | Change facing | Requires an active Encounter, positioned able Being, no existing player plan, and a represented eligible change. |
| `change-posture` | Change posture | Requires an active Encounter, positioned able Being, no existing player plan, and a represented eligible change. |
| `span-crossbow` | Span crossbow | Select a held crossbow with two functional hands. |
| `load-crossbow` | Load crossbow | Select a held crossbow with two functional hands. |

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
- Source and focused regression commit: `d420b06f8e9adcd07acd71840d7b8f245d82e17c` (`Implement Phase 3 Being inspection corrections`), local only. Delivery-gate allowlist commit: `354e19537b1e2541afe4d85f5881d003c24aef8f` (`Allow assigned Phase 3 UI closeout materials`), local only.
- Verification: 7 focused tests passed against the exact committed source snapshot; `python -m py_compile examples/arena_web.py tests/test_arena_playtest_ui.py` passed; `python tools/check_uact_delivery.py --report` passed the 65-DONE, R63/history and seven-archive gates. No full regression suite was run.
- The code commit's isolated staged paths were `examples/arena_web.py`, `tests/arena_action_filter_js_harness.swift`, `tests/arena_being_dialog_js_harness.swift`, and `tests/test_arena_playtest_ui.py`. `git diff --cached --check` and `python tools/check_publication_safety.py --staged` passed with zero findings.
- Task-entry checkout: `main` at `dd087c5b531f8728fe01020317b0538d191c5a8e`, tracking `origin/main`, 324 commits ahead. The shared index and worktree contained extensive pre-existing staging and unrelated modifications; only the reviewed UI/test, gate, TASKS, and report paths were committed through isolated indexes. The TASKS/report documentation commit is `ac9be781a2ca55b34f99c4047c97715d3242c253`; the prior report-only bookkeeping commit is `d66f988c7056018f3341749c331dee41b45719ce`. Both are local. The shared index and unrelated work remain preserved. No push occurred.


## PT-002–PT-005 continuation checkpoint

- This continuation adds the exact scenario-00 time-zero unavailability explanations above, derived from the delivered archive through the production `/api/generated/load` and `/api/generated/inspect` handlers. The focused route test and `python tools/check_uact_delivery.py --report` both passed; no suite-wide run was made.
- The 65 canonical IDs, four initially actionable entries, ten post-activation entries, and owner verification boundary are unchanged. TASKS.md continues to identify U-ACT-FULL-003 as the sole ACTIVE program and PT-002–PT-005 as OWNER VERIFY.
- Execution interval: Start `2026-11-30T22:26:26Z`; End `2026-11-30T22:28:14Z`; elapsed `PT1M48S`.
- Termination disposition: **COMPLETE** for this continuation; there is no remaining engineering work in the authorized PT-002–PT-005 corrections.
