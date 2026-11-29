# U-ACT-FULL-003 — R74/R75 completion continuation report

## 1. Status and outcome

U-ACT-FULL-003 remains the sole ACTIVE program and is **NOT YET ACCEPTED**. Revisions 74 and 75 are adopted and included in the generated operative read. Prior work and accepted bounded Action scopes are retained. This continuation adds native non-custodial free-Object Grip, heavy Object Pull/displacement and Release grip; a two-Puller taut-Rope solver with independent force samples, support/tensile limits, Rope-surface friction and stopping; a lawful production-HTTP Arena Object Pull path; and corrected compact-history Arena Load. Native tests verify deterministic Save/Load for Object and taut Rope motion; the Arena HTTP route verifies free-Object Grab/Pull, path refusal, continuing displacement and deterministic Save/Load. Remaining R75 gaps are slack-to-taut transitions, dynamic Rope grip/slip, custom support/environment inputs, coupled path/occupancy constraints and a two-controller Arena tug route. The seven original playtest archives loaded unchanged in the corrected served application. On the reproducible five-Being t=265 siege cut, production Generate/Action APIs plus native interval progression and the full Arena Save/Load wrapper took 219.521 s to Save and 316.274 s to Load; the pending Action and RNG continued identically. The original HTTP Load refusal was traced to a redundant post-Load inventory recapture and is corrected without changing limits or strict validation. Heavy Catapult/Trebuchet production-Arena Shoot and the accepted mean-corrected lognormal distribution remain intact. Original projectile work remains PARTIAL for specific material, chronology and persistence edges in the coverage matrix.

Root `AGENTS.md` was present in this fresh Codex conversation and loaded. The prior execution ended with executable work outstanding; its report did not give a cause, so the reason remains **unknown**. This report distinguishes implemented engineering evidence from owner-led visual review, which remains **OWNER VERIFY** and is not an engineering blocker.

## 2. R74 authority, Action inventory, and durable closure

The owner-adopted sources are [R74 consistency decisions](../encounters/encounters-consistency-decisions-r74.md) and [R75 consistency decisions](../encounters/encounters-consistency-decisions-r75.md). The generated [operative R75 rules](../encounters/operative-encounter-rules-r75.md) were rebuilt from 20 adopted sources. `docs/encounters/README.md` points to R75 as current. The adopted crossbow timing, Touch Object procedure, provisional Pull model, catapult/trebuchet physical profiles, Unarmed Parry/Break rules, in-situ facing/posture rules, and generalized physical Grips/Rope now govern implementation; no mechanics were inferred to fill remaining data gaps.

The [canonical Action inventory and implementation coverage](../encounters/action-implementation-coverage.md) retains the invariant 65-entry R73 catalog and reconciles its per-entry status through R75. At this checkpoint the 65 rows account for **11 DONE (bounded), 54 PARTIAL, 0 OPEN and 0 BLOCKED**. The DONE rows are Touch; Unarmed Parry; two-handed Being Swing and Thrust; two-handed Object Swing and Thrust; Unarmed Break weapon; Change facing; Change posture; Span crossbow; and Load crossbow. The other 54 catalog entries are PARTIAL: Deflect, Delay, Pick up, Ready Object, Run, Shoot at Location, Spot, Block, Dodge, armed Parry, Yield, Charge, Coup de grace, armed Feint, unarmed Feint, Shield Bash, Shoot at Object, Stun, Subdue, Being Swing, Throw, Being Thrust, Listen, Search, Don Shield, Draw, Drop, Orient Tower Shield, Plant Tower Shield, Regrip, Remove Shield, armed Break weapon, armed Disarm, unarmed Disarm, Object Swing, Object Thrust, Break Hold, Bull Rush, End Run, Grab Being, Grab Object, Grapple, Grapple Escape, Overrun, Pin from Above, Pin from Below, Pull, Release Grip, Reverse, Takedown, Trip, Wrest, Nock, and Move. Each PARTIAL catalog row now names its specific remaining functional gap; rows retain previously accepted bounded DONE scopes in TASKS.md and do not upgrade broader Actions to FULL. The denominator remains fixed across Beings, gear, targets, Awareness, time, and persistence. Native eligibility remains the sole authority for selectable status. A consistency check confirmed exactly 65 unique inventory IDs, 65 coverage rows, and no generic per-Action placeholder gaps.

`TASKS.md` restores accepted bounded closure rather than letting later variants reopen earlier scopes:

- U-ACT-002 is DONE for accepted armed Break weapon branches; the adopted Unarmed Break variant is now DONE (bounded) for unarmored and configured single-armor forms.
- U-ACT-008 Disarm and U-ACT-010 Feint remain DONE for their accepted U-CAP-006/U-ARENA-018D forms.
- U-ACT-023 Touch is DONE bounded for represented Being, unprotected Object, and protected-Object-by-Being cases; an absent magic Defense Level remains unavailable.
- U-ACT-025 two-handed Being and Object strikes, U-ACT-039 catalog, crossbow Span/Load, represented Unarmed Parry, the Change facing/posture entries and Unarmed Break are DONE bounded.
- U-CAP-006, U-ARENA-018, U-PER-SCALE-001 and U-SHIELD-001 retain their accepted DONE scopes. U-ACT-FULL-003 remains open.

## 3. Implementation and remaining deficiencies

Implemented in this continuation:

- Crossbow Hand/Light/Heavy/Repeating Span, Load and Shoot timings; repeating crossbow per-bolt Span and twenty-second cartridge Load persist through Save/Load. Normal six-bolt cycle is 44 seconds.
- Two-handed Swing and Thrust at Objects use native hand, shield/buckler, size and grip checks, hardness-adjusted Object damage, and the adopted 1.5 multiplier only where ordinary rules require it. The Arena selector carries the choice into native scheduling and persistence.
- One-second Touch supports unprotected Objects as willing and carried Objects as unwilling against their protecting Being's Defense Level. Observer-aware selection and actual physical path/Reach checks remain in force.
- Unarmed Parry uses a designated functional arm, positive Unarmed skill, arm Swing−1 timing (three seconds by default), the adopted 5%-body-weight/three-times eligibility limit, retained readiness and the existing +2 defense effect. The served catalog exposes preparation and assignment controls without a client-side eligibility rule.
- Unarmed Break weapon uses the native Arm Swing and Unarmed skill, a free functional arm, exact observed pending target weapon, ordinary Reach and timing, snapshot hardness/HP comparison, and reciprocal body injury reduced by Constitution when the fist is less durable. Configured arm-covering armor substitutes its hardness and HP; configured torso-only/no-cover armor leaves the fist profile. An Arena route and composer selector use the same native Choice; pending Save/Load into two sessions produced equal receipts, target HP and RNG. Unknown custom coverage remains fail-closed.
- Change facing and Change posture are one-second native in-situ Actions. Facing composes with a compatible simultaneous Delay; the scheduler does not automatically repeat these one-shot destination changes. Lying→standing requires an intermediate kneel unless Tumble applies. Pending Save/Load resumes the same facing Action, with no translation.
- The permanent process documents retain bounded DONE status and classify interactive UI checks as OWNER VERIFY.

The R74 Pull work now includes a playable native one-second Being Action that requires an already established receipt-backed physical Grip. Readiness and direction are checked in the native schedule preflight; Arena offers a native-eligibility-backed direction/willingness selector. Successful same-second Pulls for one Being are grouped in stable Action order, their vectors are combined once, each Puller receives an independent deterministic ±1% force sample and the adopted Strength-to-newton reference is capped by ordinary-firm-ground traction. A resisting Being first participates in the ordinary opposed Strength contest and, on a successful Pull, contributes one separately sampled opposing force under their traction cap. Exactly one Target-owned `PullMotionEffect` publishes the resulting Being velocity atomically. Later Encounter intervals displace the Being from that velocity. Native Save/Load and a fresh-process continuation reproduce the resulting position, velocity and RNG state. Focused tests also demonstrate two cooperating Pullers moving their target and two opposing Pullers nearly cancelling.

Pull remains **PARTIAL**. The generated-Arena HTTP test establishes a real receipt-backed Being Grip, inspects the target, confirms the native catalog marks Pull available, submits a one-second direction/willingness program, saves the pending program, restores it, and compares later displacement, velocity and RNG. Focused native checks show successful same-boundary vectors combine once, cooperating Pullers move a Being, opposing Pullers nearly cancel, a resisting Being contributes separately, and a fresh Python process resumes the same position, velocity and RNG.

Pull remains **PARTIAL**. R75 now represents independent non-custodial Grip receipts on free Objects, including Objects too heavy to Pick up, and native continuous Object displacement plus Release grip. Production HTTP verifies `physical-pull-object-demo`: lawful explicit geometry and Object profile, generation, pre-start unavailability, Encounter start, Grab, rejection of the through-body pull path, lateral Pull, Save/Load, and repeatable later displacement/velocity/RNG. The native taut-Rope test represents a persistent Rope Object, two Grip locations, independently clipped participant forces, endpoint tensile limits, Rope-mass static/kinetic friction, coupled velocity and deterministic Save/Load. Focused physics tests verify stopping without reversal and preserve that friction during the Rope continuation. The earlier report text that no such state/routes existed was stale and is superseded by these results. Actual remaining R75 gaps are slack-to-taut evolution, dynamic Grip slip/release, custom support/environment inputs, full coupled path/occupancy treatment and a two-controller Arena tug route. The generated-NPC Beings still lack general body geometry; the authored Object Pull fixture uses explicit encounter-only geometry and does not infer general anatomy.

Catapult/Trebuchet Location-only Shoot now has a native physical-flight path. The native evaluator accepts contained positive-mass payloads, requires adopted full/minimum distinct crew, holds fixed world-space Location aim with mechanically retained direction, derives launch velocity from reference profile energy/payload mass, samples positive 2% energy variation and 0.25-degree angular dispersion, then uses the R72 physical-flight pipeline and publishes the same payload Object in flight. The Arena composer exposes represented ground engine and contained payload identities by opaque handles and submits fixed Location plus known crew. Lawful Heavy Catapult and Trebuchet generated scenarios now create five distinct nearby Beings and two separately identified contained stones. The second stone is available after the first full-crew shot establishes aim, permitting the adopted same-direction minimum-crew repeat.

Focused native checks verify Light, Heavy Catapult and Trebuchet full-crew initial and minimum-crew same-direction repeated releases; Heavy/Trebuchet both physically collide with a profile-tagged wooden Object and apply ordinary damage. Generated-Arena tests verify Heavy/Trebuchet full-crew Action selection and pending Save/Load. A production HTTP request sequence additionally verifies pending Save/Load for Heavy full-crew Shoot. The two-payload layout closes the previous Arena payload gap. Production HTTP verified Heavy Catapult full-crew fixed-Location initial shot, minimum-crew same-direction repeat using the second stone, pending Save at t=265 (2,358,395-byte archive), Load restoring the pending 96-second Shoot and invariant 65-entry catalog, and a further Advance to t=266 with 95 seconds remaining. Native Heavy/Trebuchet tests cover both profiles; generated-Arena Save/Load tests cover full-crew pending routes for both. The siege scope remains **PARTIAL** only for any mechanically supported setting/range adjustment not represented by current engine facts, plus the broader R72 projectile collision/armor/chronology/persistence matrix. R74 specifies positive energy and 2% relative sigma but does not name a distribution; the current mean-corrected lognormal is an explicit implementation inference, not adopted lore. No magic contact or historical performance facts are inferred. Intermediate crew counts and a distinct preparation/release split remain unspecified, so they are neither invented nor required.

Original projectile work still has the specific gaps in the matrix: supported material and armor variants outside evidenced profiles, broader collision tie ordering, and phase-specific failure/Save/Load cases. The focused Deflect, projectile-physics and Throw suite passed 47 tests in this interval, including complete-flight observer awareness, reach and one-roll direction control, failed attempts, same-projectile later contact, landing, and fresh-process cases. The native Throw chronology and canonical Shoot suites passed 73 focused tests in 388.935 seconds, as recorded below. No R74 decision deficiency was identified in the adopted full/minimum siege-crew cases. Unknown magical Defense Levels and future/custom armor coverage remain fail-closed where no represented facts exist. Owner visual walkthrough remains OWNER VERIFY, not an engineering blocker.

## 4. Verification performed

Focused native checks passed:

```text
python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_unarmed_parry_requires_functional_arm_skill_and_is_ready_after_three_seconds \
  tests.test_action_evaluation.TestActionEvaluation.test_revision61_parry_uses_explicit_defender_weapon_motion_timing \
  tests.test_action_evaluation.TestActionEvaluation.test_touch_unprotected_object_and_opposed_touch_of_being_protected_object \
  tests.test_action_evaluation.TestActionEvaluation.test_two_handed_object_strike_uses_native_grip_and_damage_multiplier
# 4 passed
```

The following shipped HTTP/JavaScript and persistence-focused tests passed:

```text
PYTHONPATH="../npc-generator:tests" python -m unittest \
  tests.test_action_choices \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_in_situ_facing_and_posture_change_without_translation \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_in_situ_facing_and_posture_are_selectable_native_http_actions \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_action_filter_counts_refreshes_and_restores_session_preference
# 67 passed
```

The in-situ HTTP test composes Change facing with Delay in one native Choice, saves the pending group, restores it in a new `GeneratedArenaSession`, and advances to commit the new facing while checking the Being position is unchanged. It then exercises Change posture via the native HTTP route. The native test covers lying→standing refusal without Tumble, the ordinary lying→kneeling→standing path, and the adopted Tumble exception. Shipped Action-filter JavaScript ran through the JavaScriptCore harness; the generated page source also exposes the new composer component type.


```text
PYTHONPATH="../npc-generator:tests" python -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_unarmed_parry_is_exposed_and_prepared_through_native_http_route \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_object_strike_has_shipped_selector_and_native_http_choice
# 2 passed

python -m unittest \
  tests.test_canonical_shoot.CanonicalShootTests.test_repeating_crossbow_uses_two_second_span_and_twenty_second_reload
# 1 passed

PYTHONPATH="../npc-generator:tests" python -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_action_filter_counts_refreshes_and_restores_session_preference \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_unarmed_parry_is_exposed_and_prepared_through_native_http_route \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_authored_archery_loadouts_expose_real_native_shoot_and_crossbow_ready
# 3 passed
```

The current Pull native route and cooperating/opposing aggregation passed focused tests:

```text
PYTHONPATH=src .venv/bin/python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_pull_requires_grip_moves_a_being_and_retains_velocity \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_cooperating_pullers_aggregate_before_motion \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_opposing_pullers_nearly_cancel_before_motion \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_action_catalog_reconciles_native_controls_without_duplicate_rows \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_action_inventory_is_invariant_across_beings_targets_time_and_save_load \
  tests.test_pull_physics -q
# 14 passed; Pull continuation is compared across a fresh Python process, including exact RNG state.
```

This interval's focused vertical-slice tests:

```text
PYTHONPATH=../npc-generator:tests .venv/bin/python -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_pull_native_http_composer_accepts_established_grip -q
# 1 passed: real generated-Arena HTTP Action-program submission, pending Save/Load,
# matching resolution, later Being displacement/velocity and session RNG.

PYTHONPATH=src .venv/bin/python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_light_catapult_full_crew_releases_location_only_physical_flight -q
# 1 passed: full-crew initial aim/cycle and actual minimum-crew repeated release.

PYTHONPATH=../npc-generator:tests .venv/bin/python -m unittest \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_siege_shoot_is_exposed_with_lawful_full_crew_route -q
# 1 passed: Arena Light Catapult Location-only Choice and pending Save/Load continuation.
```

```text
PYTHONPATH=src:examples:../npc-generator:tests .venv/bin/python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_siege_repeat_uses_last_released_fixed_location \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_generated_heavy_catapult_and_trebuchet_full_crew_save_load -q
# 2 passed: a repeat previews the last released fixed Location; generated full crew, two payloads, and pending Save/Load.

PYTHONPATH=src:examples .venv/bin/python -m unittest \
  tests.test_projectile_deflect tests.test_projectile_physics tests.test_throwing -q
# 47 passed: Deflect, flight physics, Throw, observer awareness, stable tie ordering, later contact, landing, and persistence.

PYTHONPATH=src:examples .venv/bin/python -m unittest \
  tests.test_native_throw_arena tests.test_canonical_shoot -q
# 73 passed in 388.935 seconds: canonical Shoot, native Throw chronology, shield/Block/armor, physical contact, and Save/Load.

PYTHONPATH=src:examples:../npc-generator:tests .venv/bin/python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_pull_requires_grip_moves_a_being_and_retains_velocity \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_cooperating_pullers_aggregate_before_motion \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_opposing_pullers_nearly_cancel_before_motion \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_pull_native_http_composer_accepts_established_grip \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_siege_shoot_is_exposed_with_lawful_full_crew_route -q
# 5 passed: Pull effects and Arena submission, plus generated Light siege route.
```

The Heavy Catapult and Trebuchet full/minimum-crew native physical-flight test passed in 597.284 seconds; both launches contacted their profile-tagged wooden target and applied damage. A production HTTP sequence verified Heavy Catapult full-crew initial shot, second-payload same-direction minimum-crew selection/submission, pending Save/Load and one-second post-load continuation. The native full/minimum physical-flight/contact test covers both Heavy Catapult and Trebuchet; generated-Arena full-crew pending Save/Load covers both scenarios. Earlier fixture failures were corrected: crew moved out of the firing line, a supported stone profile was supplied, and Pull Beings were positioned on-map. These were fixture corrections, not product defects.

All seven untouched `workspace/projectile-playtest/*.uarena` regression files loaded with HTTP 200 at time zero through the current production Arena at `http://127.0.0.1:18059/`; their SHA-256 hashes were unchanged. The same service accepted a Heavy Catapult fixed-Location Shoot and saved/reloaded its pending native state at t=1 with the invariant 65-entry catalog. At t=265, after the full-crew initial shot and minimum-crew repeat were accepted through production HTTP, Save returned 200 with a 2,358,395-byte compressed archive. The production Load endpoint restored the scenario at t=265, with the pending 96-second Shoot accepted and all 65 Action IDs; a subsequent HTTP Advance reached t=266 with 95 seconds remaining. The long-history Save and Load each exceeded the first client timeout but completed server-side; the restored state remained usable. The temporary service was stopped after these checks.

The siege Save refusal was caused by the Arena perception checkpoint validator's intentional rule that visible carried Object ownership must resolve to a participating Being (except known crossbow ammunition). A siege stone is authoritatively contained by a ground WeaponInstance, so the old observer sidecar tried to serialize that engine ID as Being ownership and failed with `visible carried Object owner is not a participating native Being`. The correction keeps the native Object parent/custody identity in the saved graph, but omits the Object-parent ID from the observer ledger; checkpoint validation only permits that hidden owner for a positioned, participating adopted siege engine containing a tagged payload. It does not relax unknown custody or general compatibility rejection. The full 264-second initial action then exposed a second limit: complete native history exceeded the preexisting 64 MiB uncompressed history bound even with the lawful minimum five-Beings crew. The native history/save payload limit and bounded Arena nested-native decoder were raised to 128 MiB; the portable Arena archive/upload cap remains 64 MiB and the strict validators remain enabled. Production full-crew-to-minimum-crew Save/Load now passes under those limits. The native payload is compressed in the portable envelope; actual t=265 archive size is 2,358,395 bytes. Long-history Save and Load each exceeded a six-minute client request timeout, but a subsequent state request confirmed completion and correct restoration, so this path is functional with a long response time. The seven earlier original archives remained byte-identical and loadable.

The focused R74 physical-kernel and compatibility checks performed in the latest continuation passed:

```text
PYTHONPATH=src .venv/bin/python -m unittest tests.test_pull_physics -v
# 9 passed

PYTHONPATH=../npc-generator:tests .venv/bin/python -m unittest \
  test_arena_persistence.TestArenaPersistence.test_segmented_reader_migrates_only_exact_pre_catalog_fingerprint -v
# 1 passed; exact legacy fingerprint migration and strict unknown-fingerprint rejection
```

`python docs/encounters/tools/build_operative_rules.py`, focused `py_compile`, and `git diff --check` passed. The production application was served at `http://127.0.0.1:18056/` with:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py --port 18056
```

All seven original, unmodified `workspace/projectile-playtest/*.uarena` files previously returned HTTP 200 on Load, accepted Run and one-second Advance, and completed a production HTTP Save/Load continuation at t=1. In this continuation, after adding the R74 reference siege profiles, the production HTTP loader again accepted each original file at t=0; each source archive's SHA-256 was unchanged. The temporary server at `http://127.0.0.1:18056/` was stopped. Shipped JavaScript was exercised through prior focused generated-Arena harnesses; no interactive browser walkthrough was performed by Codex.

## 5. Repository safety and continuation

The working tree contains pre-existing unrelated staged CAP archive deletions and U-THROW report rename, plus unrelated README and untracked assignment/design/data/archive files. They were preserved and excluded from U-ACT-FULL-003 staging. Original playtest archives were preserved. The independent `npc-generator` repository was read-only. No push or history rewrite occurred.

`TASKS.md` remains the sole live status register and records U-ACT-FULL-003 as the only ACTIVE program. `docs/ideas/inbox/` was checked and contained no entries. Earlier scoped commits are `8ed8158`, `8d35451`, `3512345`, `3b25aec`, and `7d7e727`. The current checkout HEAD is `91c8f20` (descendant of the accepted `6e76222` baseline); prior audited commits `12f4e3f` and `6e76222` are retained. No new commit was made in this interval: a scoped alternate-index staging attempt failed with `Operation not permitted` while writing the repository `.git` object/index database. The main index and all pre-existing unrelated staged/unstaged/untracked paths were left untouched. No push or history rewrite occurred.

**Engineering status:** partial; independently executable acceptance remains. **Owner acceptance:** NOT YET ACCEPTED. R75 free-Object non-custodial Grip/Pull/Release is verified in native tests and in the production HTTP Arena using the authored explicit-geometry Object scenario. The HTTP test verifies the native catalog and choice flow, path rejection, actual continuous Object displacement, pending Save/Load and deterministic later position/velocity/RNG. Native taut-Rope tests verify independently sampled Pullers, coupled motion and deterministic Save/Load. The Arena still lacks simultaneous control of both Rope Pullers; slack-to-taut transition, active-tug Release/slip, evolving tensile/Grip constraints, coupled friction/traction/stopping/environment and complete path/occupancy rules remain open. Seven preserved original archives were previously loaded against the served production application with HTTP 200 and unchanged file hashes. The direct-native benchmark shows a 7.2% total improvement over the matched legacy-recorder workload, but Save and Load remain about 72 s and 218 s respectively, and the generated-NPC production-Arena performance case remains unverified after the optimization.

The previous history recorder serialized and hashed the complete prefix before and after every committed second and fully revalidated the chain every 32 quiet seconds, in addition to full validation at Save/Load. Append now authenticates the fixed initial anchor and newly appended boundary/receipt locally, validates every Action boundary, and retains full-chain validation at Save/Load. This removes repeated growing-prefix hashing and periodic full-chain scans without relaxing archive checks. `examples/benchmark_r75_siege_history.py` now accepts `--legacy-recorder-workload` to reapply precisely those redundant recorder scans to the same deterministic direct-native encounter (seed 74004, five Human Beings, adopted 264-second Heavy Catapult full-crew initial cycle, then one pending minimum-crew second at t=265). The legacy comparison is a benchmark-only emulation of the prior recorder workload, not a run from a second source checkout.

Matched direct-native measurements: the permanent `--legacy-recorder-workload` run completed full-crew progression in 305.349 s and the t=265 boundary in 2.322 s; native history encoded to 10,955,853 bytes in 2.208 s; Save took 61.947 s, Load 239.445 s, and the native archive was 11,915,152 bytes. Total measured progression/Save/Load was 609.063 s. The incremental-recorder run completed full-crew progression in 273.809 s and the t=265 boundary in 1.925 s; history was the same 10,955,853 bytes in 2.739 s; Save took 72.598 s, Load 221.188 s, and the archive was 11,915,172 bytes. Total was 569.520 s. The append/progression path was 31.937 s faster (10.4%); total elapsed was 39.543 s faster (6.5%), with no history-size reduction. Save/Load together differed by only 7.606 s (2.5%); the individual Save and Load timings moved in opposite directions and have high run-to-run variation, so no repeatable Save/Load improvement is established. Both runs restored t=265 with exactly one pending Action and deterministic RNG. This confirms that repeated prefix work existed and was removed; it does not explain the original generated-NPC Arena result by itself.

The owner's original production-Arena siege workload previously produced uncompressed history above 64 MiB and Save/Load each exceeded six-minute client timeouts. The compact factual-history graph is still used by the direct-native save route: R75 export sets compact boundary/entity-context/receipt/publication/recipient/projectile sections when their exact facts are available, and the benchmark reported a 10,955,853-byte history at t=265 rather than repeated full state snapshots. The confirmed append CPU cost was repeated full-prefix serialization/hash and periodic full-chain validation; Save/Load continue to perform strict whole-graph and full-history capture, validation and reconstruction. Those passes remain a measured cost, not a correctness regression. The exact generated-NPC Arena route has not been remeasured after the correction; its >64 MiB component-level source is therefore not established, and this performance acceptance remains open. The compact architecture is not bypassed in the measured direct-native case; whether a specific generated Arena save falls back from compaction is unknown without its matched route trace. No size cap or client timeout was increased in this continuation. Do not present the native benchmark as proof that the generated-NPC six-minute requirement is resolved.

The last known-good local commit before this interval was `91c8f20` (the accepted R74 baseline in the chain includes `6e76222`). No new commit was made: a scoped alternate-index staging attempt failed with `Operation not permitted` while writing the repository `.git` object/index database. The shared index and pre-existing staged/unstaged/untracked paths remain untouched. The temporary production server `http://127.0.0.1:18059/` was stopped after the HTTP checks; the downloaded temporary verification archive was removed. The cause of the previous execution ending with work outstanding remains **unknown**. This continuation is not acceptance.

**Execution intervals:**

1. Start `2026-11-27T23:38:21-03:00` (`2026-11-28T02:38:21Z`). End `2026-11-28T01:11:48-03:00` (`2026-11-28T04:11:48Z`). Elapsed `PT1H33M27S`.
2. Start `2026-11-28T01:17:29-03:00` (`2026-11-28T04:17:29Z`). End `2026-11-28T01:37:43-03:00` (`2026-11-28T04:37:43Z`). Elapsed `PT20M14S`.
3. Start `2026-11-28T08:32:36-03:00` (`2026-11-28T11:32:36Z`). End `2026-11-28T12:33:09-03:00` (`2026-11-28T15:33:09Z`). Elapsed `PT4H00M33S`.
4. Start `2026-11-28T12:35:17-03:00` (`2026-11-28T15:35:17Z`). End `2026-11-28T12:52:27-03:00` (`2026-11-28T15:52:27Z`). Elapsed `PT17M10S`.
5. Start `2026-11-28T13:30:29-03:00` (`2026-11-28T16:30:29Z`). End `2026-11-28T14:46:35-03:00` (`2026-11-28T17:46:35Z`). Elapsed `PT1H16M06S`.

The first five intervals sum to `PT7H27M30S`.

This fresh Codex conversation loaded the repository-root `AGENTS.md` and followed its permanent operating contract. It also read the relevant development-process requirements, checked the idea inbox at start, preserved the staged CAP deletions and U-THROW rename, and did not modify or push history. Focused verification in this interval:

```text
PYTHONPATH=src:examples:../npc-generator:tests .venv/bin/python -m unittest \
  test_action_evaluation.TestActionEvaluation.test_r75_grab_pull_and_release_free_heavy_object_with_persistent_displacement \
  test_action_evaluation.TestActionEvaluation.test_r75_taut_rope_tug_couples_two_pullers_and_persists \
  test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_cooperating_pullers_aggregate_before_motion \
  test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_opposing_pullers_nearly_cancel_before_motion \
  test_native_history.NativeHistoryTests.test_recorder_refuses_a_mutated_cached_prefix_before_incremental_append \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_pull_native_http_composer_accepts_established_grip \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_action_filter_counts_refreshes_and_restores_session_preference -v
# 7 passed in 22.474 s

PYTHONPATH=src:examples:../npc-generator:tests .venv/bin/python -m py_compile \
  src/action.py src/action_evaluation.py src/action_settlement.py \
  src/atomic_publication.py src/arena_browser_session.py src/native_history.py \
  tests/test_action_evaluation.py tests/test_generated_arena_browser.py \
  examples/arena_web.py
PYTHONPATH=src:examples:../npc-generator .venv/bin/python -u \
  examples/benchmark_r75_siege_history.py
# t=265 Save/Load completed; first run caught a fixture guard referencing a
# nonexistent lifecycle attribute, corrected to inspect pending_action_list
python docs/encounters/tools/build_operative_rules.py
# Wrote docs/encounters/operative-encounter-rules-r75.md from 20 adopted sources
git diff --check
```

The generated production application at `http://127.0.0.1:18061/` returned HTTP 200 for all seven untouched projectile-playtest archives at t=0, each with exactly 65 Action entries. The server was stopped. Their current SHA-256 values are recorded by `sha256sum workspace/projectile-playtest/*.uarena`; this execution did not write any of those archives. No new commit was made because this checkout's scoped alternate-index writes to `.git` were previously rejected with `Operation not permitted`; the same main index with unrelated staged paths was preserved. Last known-good commit remains `91c8f20`. `docs/ideas/inbox/` contained no entries on the existing start check; it will be rechecked at this interval's closeout.

### Current continuation (2026-11-28)

**Start:** `2026-11-28T18:00:28Z` (`2026-11-28T15:00:28-03:00`). Root `AGENTS.md` and the relevant permanent process were verified from this fresh Codex session. The execution started at HEAD `91c8f20`, then created audited local implementation commit `a0ae658`; the shared staged CAP deletions/U-THROW rename and unrelated unstaged/untracked work were preserved. No push or history rewrite occurred.

Focused R75 verification passed:

```text
PYTHONPATH=src:examples:../npc-generator:tests .venv/bin/python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r75_grab_pull_and_release_free_heavy_object_with_persistent_displacement \
  tests.test_action_evaluation.TestActionEvaluation.test_r75_taut_rope_tug_couples_two_pullers_and_persists \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_cooperating_pullers_aggregate_before_motion \
  tests.test_action_evaluation.TestActionEvaluation.test_r74_simultaneous_opposing_pullers_nearly_cancel_before_motion \
  test_native_history.NativeHistoryTests.test_recorder_refuses_a_mutated_cached_prefix_before_incremental_append \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r75_authored_object_pull_arena_path_and_http_save_load_continuation \
  test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_pull_native_http_composer_accepts_established_grip -v
# 7 passed in 26.765 s
```

The actual served production app at `http://127.0.0.1:18065/` loaded each original seven `.uarena` input via `/api/generated/load`; each returned HTTP 200 at time 0 with 65 Action entries. Before/after SHA-256 checks showed the input files unchanged. The temporary service was stopped and ports 18065, 18062, 18061 and 18059 were checked closed. The README now gives Generate selections and steps for the free-heavy-Object Pull and full/minimum-crew Heavy Catapult/Trebuchet scenarios. It provides the native taut-Rope regression command and explicitly records that a two-controller Arena tug route is not implemented.

The generated-NPC performance route was then exercised through the production server at `http://127.0.0.1:18066/`, root seed `74031`, authored five-Being Heavy Catapult. After the full-crew Location Shoot, the minimum-crew same-direction repeat was accepted at t=265. The 264 one-second production HTTP Advance requests took 784.4 s. Save returned HTTP 409 with `native history exceeds portable byte limit`; no archive was published, so fresh-process Load/continuation could not be tested on this route. The native history limit remained 128 MiB and no timeout was changed. This demonstrates that the remaining production performance failure is also an oversized canonical fact history, not simply a slow successful Save/Load. The temporary service was stopped and port 18066 verified closed. A same-seed in-process recorder capture is running to measure top-level factual-history section sizes.

`py_compile`, the operative R75 rules regeneration from 20 adopted sources, and `git diff --check` passed. The first benchmark invocation failed at strict Save checkpoint validation because a whitespace-only edit to a Python source file changed the source-compatibility fingerprint while that run was still active. This was a verification-run race, not a gameplay defect or accepted performance result. After Python sources were stable, the reproducible legacy-recorder rerun completed successfully with the measurements recorded above; no partial values from the failed run were used.

### Siege history follow-up and closeout evidence (2026-11-28 continuation)

After the production failure, transactional Arena activation was changed to attach the native incremental Recorder before its first committed boundary. This prevents a later Arena Save from reconstructing the history through the deferred `capture()` fallback. The change is committed as `454e18c` with a focused assertion in the authored Object-Pull HTTP test. It does **not** resolve the siege Save refusal: the served production application at `http://127.0.0.1:18067/` again accepted the same-seed five-Being Heavy Catapult full-crew Shoot through t=264 and the pending minimum-crew repeat at t=265, but returned HTTP 409 at Save with `native history exceeds portable byte limit`. The 264 one-second HTTP advances took 1,357.3 seconds in this run; a subsequent Save request failed in 6.9 seconds. No archive was produced, so fresh-process Load on this exact production cut remains unverified. The temporary server was stopped.

A direct-native diagnostic on the same Arena-generated seed/scenario and same t=265 pending minimum-crew repeat completed full-crew progression in 526.212 seconds. Its canonical factual-history record was 105,774,270 bytes, including 105,620,697 bytes in `entity_context` (about 99.85% of the record), 91,380 bytes in boundary facts, 32,098 bytes initial state, and 29,853 bytes observer knowledge. Strict Save **passed** in 394.356 seconds and emitted a 2,354,228-byte compressed archive in memory. That probe did not perform Load and did not use Arena's one-second HTTP progression path. An earlier production HTTP run before Recorder attachment also refused Save with the same oversized-history error; the run after attachment proves that recorder bypass was not the sole cause. The exact production-versus-direct per-section byte delta is unknown. Evidence therefore indicates that generated-Being entity context is the dominant factual-history size source and repeated whole-history validation/reconstruction is a major processing cost, while the compact factual-history architecture remains in use. It does not establish a precise cause for the production-only excess or resolve production Save/Load performance. No byte limit, archive limit, request timeout, history fact, identity, Action, or RNG requirement was relaxed.

The permanent matched direct-native seed-74004 baseline remains: full-crew progression 305.349 s, t=265 boundary 2.322 s, Save 61.947 s, Load 239.445 s; the incremental-recorder comparison was 273.809 s, 1.925 s, 72.598 s, and 221.188 s. Same canonical history size (10,955,853 bytes), 11,915,152 vs 11,915,172-byte native archive, and one pending Action after Load. This improves append/progression by 10.4%; Save/Load together differed only 2.5% in opposite directions, not a demonstrated repeatable improvement. The generated-NPC production case remains materially slower and now has a reproduced Save refusal despite the Recorder attachment. Reducing authenticated `entity_context` size and the whole-archive processing cost without loss or limit changes remains executable work; U-ACT-004 stays PARTIAL / U-ACT-FULL-003 ACTIVE.

The Recorder attachment and focused persistence route passed the focused native/HTTP checks recorded above; the exact seven original `workspace/projectile-playtest/*.uarena` files also loaded through the served application at port 18065 with HTTP 200, time zero, and 65 Action entries, and their hashes were unchanged. Ports 18065, 18066, 18067, 18062, 18061, and 18059 were stopped/checked closed. `docs/ideas/inbox/` was empty at closeout. The R75 source/rule coverage remains 11 DONE (bounded), 54 PARTIAL, 0 OPEN, and 0 BLOCKED of the 65 invariant Actions. The governing matrix and `TASKS.md` now describe the production-size failure and direct-native measurements without representing the latter as production acceptance. The latest scoped implementation commit is `454e18c`; R75 implementation and reconciliation commits are `a0ae658` and `5ae5737`. The shared index and unrelated staged/unstaged/untracked work remain preserved; no push or history rewrite occurred.

#### Arena native-Load node-limit correction (2026-11-28 continuation)

The t=265 actual production HTTP round trip saved successfully but its Load endpoint returned HTTP 409: `embedded native Save refused for Arena restoration: inventory graph node limit exceeded`. The same-seed current serving session’s Recorder export succeeded and had 105,774,270 canonical history bytes, 105,620,697 in compact `entity_context`, 91,380 boundary bytes, 32,098 initial bytes, 29,853 observer-knowledge bytes, and 265 boundaries. Inspection located the exact failure: `arena_persistence.decode()` called strict `native_persistence.load_save()` and then unnecessarily called `arena_native_snapshot.capture()` on the already restored roots. This expanded the validated compact history into a second detached Arena inventory and tripped `_Inventory.value()`’s existing 250,000-node bound. `GeneratedArenaSession.load_encounter_bytes()` consumes the restored native roots directly; it does not need that second projection. The decoder now leaves `decoded_native` empty for this native-session schema and returns the strictly loaded roots. It neither changes graph limits nor skips any compatibility/history checks.

The same seed-74031 five-Being Heavy Catapult scenario was rerun after the fix through production Generate/Action APIs, native interval progression, and the full Arena Save/Load wrapper. The t=265 state had the full-crew initial release completed and the minimum-crew repeat accepted. Progression took 439.899 s; wrapper Save took 219.521 s; wrapper Load took 316.274 s; native history remained 105,774,270 bytes and the Arena archive was 2,356,336 bytes. The pending Action resolved identically after restore and the session RNG matched. This is the first successful exact-cut Arena wrapper Load evidence; the earlier 409 now has an established cause. Both Save and Load completed under six minutes on this matched API/progression route. The archive remains subject to strict compatibility/history validation; no timeout or size limit was changed in this continuation. Focused production Arena persistence and R75 Object/Rope tests passed after the correction.

The native taut-Rope path now passes the coupled system through the existing constant-force friction resolver, with total coupled inertia and Rope mass used separately, default static/kinetic coefficients, force/tensile clipping, continuous displacement, and no friction-induced reversal. A focused native test confirms an unmodeled Object on the Rope path refuses the coupled motion before velocity publication. The regression uses the adopted ordinary Object friction profile and a represented 0.05 lb Rope; it introduces no test-only mechanics. Twelve focused Pull/physics tests pass, including fresh Save/Load continuation and the path refusal. Slack-to-taut capture remains open; a reproduction after prior displacement showed the current endpoint geometry no longer exactly matches the represented Grip separation, so the next step must implement a persistent slack/tension state transition rather than treating every later Pull as an initially taut Rope.

After the Load correction, the current production Arena was served at `http://127.0.0.1:18069/`. All seven original playtest archives returned HTTP 200 at t=0 and exposed 65 unique Action IDs. The archives' exact SHA-256 values match the previously recorded originals. The temporary server was stopped. Ports 18069 and the earlier task-owned verification ports were closed; port 8053 remains open from the prior owner-facing process and was not started or stopped in this continuation.

The execution report records **11 DONE (bounded), 54 PARTIAL, 0 OPEN, and 0 BLOCKED** of 65 Actions. U-ACT-FULL-003 remains ACTIVE/PARTIAL and owner acceptance remains NOT YET ACCEPTED. The specific remaining R75 work is slack-to-taut transitions and evolving grip/tension/slip, multi-actor Arena tug selection/submission, and environment/path/occupancy integration beyond the verified blocker. The canonical inventory lists a specific remaining functionality for every PARTIAL Action. Interactive walkthrough and visual assessment are OWNER VERIFY. This fresh conversation loaded repository-root `AGENTS.md`; the earlier execution's stop cause remains **unknown**.

Audited local commits created in this continuation: `e3bd7e9` (Arena Load recapture fix, regression, and reproducible benchmarks), `fbca103` (status/matrix/report/playtest reconciliation), `fa82b54` (R75 coupled Rope friction), `3d0100f` (ordinary-default Rope fixture), `fc6a310` (coupled Rope path guard), and `6c3e520` (final status/matrix/report/playtest reconciliation). Each used a separate index and passed `python tools/check_publication_safety.py --staged`; no push or history rewrite occurred. The shared index and unrelated staged, unstaged, and untracked work were preserved. `docs/ideas/inbox/` was empty at closeout.

**Execution Start:** `2026-11-28T18:00:28Z` (`2026-11-28T15:00:28-03:00`). **End:** `2026-11-28T23:29:25Z` (`2026-11-28T20:29:25-03:00`). **Elapsed:** `PT5H28M57S`. **Next executable step:** implement the one-axis slack-to-taut transition with persistent Grip/tension state, then add multi-actor Arena Pull declaration for a reproducible Rope scenario; keep U-ACT-FULL-003 ACTIVE until those scopes and the remaining matrix entries are closed.

### Taut Rope boundary correction — 2026-11-28 continuation

The follow-up failure trace showed that the independently integrated and centimeter-truncated positions of both Beings and the Rope could progressively shorten an initially taut 1.2 m endpoint span: after one second, the actors were at `(-0.61, 0, 0)` and `(0.58, 0, 0)` while the Rope was at `(-0.01, 0, 0)`. Their velocity vectors were identical; the error came from truncating each absolute coordinate independently. The next Pull then failed its taut precondition. This was an implementation defect in continuous translation, distinct from the still-unspecified slack-to-taut transition.

Interval staging now recognizes a represented two-Grip taut Rope system when its three members share one velocity, quantizes the common displacement once, and applies that translation to the committed offsets. This prevents centimeter rounding from progressively shortening the represented taut span. The Pull evaluator now returns the legal `unavailable` outcome rather than an out-of-contract `rope_not_taut` result if a future state does not meet its supported taut geometry. This does not infer slack capture or add Rope joining.

Focused verification passed 14 tests: the native taut-Rope persistence/repeated-Pull test, free heavy-Object Grip/Pull/Release persistence, cooperating and opposing Pullers, plus all ten `tests.test_pull_physics` cases. The Rope test directly checks the taut group selection and preserves 1.2 m span after committed displacement; it still verifies deterministic fresh-process continuation. `py_compile` and `git diff --check` passed. The production Arena at `http://127.0.0.1:18070/` returned HTTP 200 for each of the seven untouched original playtest archives; SHA-256 remained unchanged for all seven, and the temporary server was stopped with its port confirmed closed. This was production HTTP verification, not interactive browser acceptance.

R75 Pull remains PARTIAL: slack-to-taut capture, explicit persistent slack/taut lifecycle, active tug Release/slip, evolving tensile/Grip constraints, general coupled environment/path occupancy, and two-controller Arena composition remain. The Action inventory/status accounting remains 65 entries: **11 DONE (bounded), 54 PARTIAL, 0 OPEN, 0 BLOCKED**. No unrelated Action was broadened or closed by the Rope correction. The original seven archives and unrelated pre-existing Git state remain untouched.

No local commit was made for this change because the repository permission profile grants `.git` read access only; prior scoped alternate-index commit staging also returned `Operation not permitted`. This was treated as an authorization boundary, not bypassed. The current `HEAD` is `12cfc23`; shared staged and unstaged content was preserved. `docs/ideas/inbox/` was empty at closeout. No temporary verification server remains open; the pre-existing owner-facing port 8053 was not changed. No push or history rewrite occurred.

**Supplemental verification interval:** Start `2026-11-28T23:29:25Z`; End `2026-11-28T23:44:04Z`; Elapsed `PT14M39S`.

### Factual-history size and processing correction — 2026-11-28 continuation

The matched seed-74031 Heavy Catapult wrapper benchmark confirmed that compact factual history still contained duplicated EntityInspection preimages: each `entity_context` value change stored both the prior value and replacement value even though ordered patch application checks path presence and each reconstructed state is authenticated by its existing SHA-256. The recorder now omits only that duplicated preimage in new entity-context patches. Boundary receipt patches retain their existing preimage checks; context patch replay validates path/presence, full reconstructed state digests, source-receipt consistency and whole-archive integrity. The reader continues to accept legacy patches with full preimages. No factual values, history limits, timeouts, identities, pending Actions, or RNG state were removed or relaxed.

Using the same root seed `74031`, generated five-Being Heavy Catapult scenario, 264-second full-crew initial cycle and pending minimum-crew repeat at t=265 through the production Generate/Action APIs, native interval progression and full Arena Save/Load wrapper, the prior implementation measured 439.899 s progression, 219.521 s Save, 316.274 s Load, 105,774,270 history bytes (105,620,697 in `entity_context`), and a 2,356,336-byte Arena archive. The new encoding measured 311.860 s progression, 148.589 s Save, 244.285 s Load, 53,274,670 history bytes (53,121,097 in `entity_context`), and a 1,515,300-byte archive. Thus encoded history fell 49.6%, progression time 29.1%, Save time 32.3%, Load time 22.8%, and combined Save/Load time 26.7% on this matched run. The same pending Action resolved identically after Load and RNG matched. Save and Load each completed under five minutes on this reproducible wrapper route.

Verification: all 38 `tests.test_native_history.NativeHistoryTests` passed, including prior-schema migration and tamper rejection; three focused native persistence tests passed for one-copy EntityInspection reconstruction, source-receipt corruption rejection and the prior compact-graph writer migration. The Rope/Object Pull focused set of 14 tests passed, including taut-span preservation through repeated Pull, Save/Load continuation and blocker refusal. The matched benchmark passed its strict Save/Load and continuation checks. The original seven `.uarena` files had each previously returned HTTP 200 in the current production application, retained their exact listed hashes after verification, and were not modified. The temporary port-18070 server was stopped; no task-owned server remains.

The compact factual-history architecture had not been bypassed; repeated before-values inside its EntityInspection delta encoding were the measured source of avoidable growth and reconstruction/serialization work. This correction retains ordered factual changes and digests while nearly halving the matched canonical history. The exact served production HTTP t=265 reproduction then returned Save HTTP 200 and Load HTTP 200 with restored time 265: progression 871.716 s, Save 225.611 s, Load 372.845 s, archive 1,963,959 bytes. The HTTP Save refusal is resolved and Save is below six minutes; HTTP Load took 372.845 s, or 12.845 s over six minutes, so production performance acceptance remains open. No limit or timeout changed. The production server was stopped. The invariant Action matrix remains **11 DONE (bounded), 54 PARTIAL, 0 OPEN, 0 BLOCKED**. R75 slack-to-taut state capture, grip/tension/slip evolution, generalized coupled environment/path rules, and two-controller Arena tug remain open. Material contact pairings without adopted physical profiles remain genuine rule deficiencies and are not inferred.

**Supplemental verification interval:** Start `2026-11-28T23:44:04Z`; End `2026-11-29T00:31:46Z`; Elapsed `PT47M42S`. The checkout HEAD is `12cfc23`; no local commit was possible under the repository's read-only `.git` permission. No push or history rewrite occurred.

### Single-copy factual-context replay and production HTTP retest — 2026-11-29

The first production HTTP cut after compact preimage encoding successfully saved and loaded at t=265, but Load took 372.845 s, 12.845 s beyond the prior six-minute threshold. The validated EntityInspection replay repeatedly deep-copied the entire accumulated context before applying each one-boundary patch. `_apply` now supports in-place replay on a caller-owned detached state. EntityContext validation/query paths clone the initial projection once, then apply ordered patches to that copy; they continue validating all path-presence preconditions, every reconstructed full-state SHA-256, source receipt consistency and strict outer archive checks. Legacy preimage-bearing patches remain readable, and public query results remain detached.

Focused native verification passed six tests for compact patch round-trip, per-entity queries, corrupted digest/preimage rejection, one-copy native Save reconstruction, altered source-receipt rejection, and migration from the previous compact graph writer. The complete 38-test native-history class and three focused persistence tests had passed immediately before this in-place change; the six directly affected history/persistence tests passed after it. The focused 14-test Object/Rope Pull/physics set passed. `py_compile` and `git diff --check` passed.

The same seed-74031 generated Heavy Catapult t=265 wrapper benchmark after in-place replay recorded 53,274,670 history bytes, 351.790 s progression, 152.502 s Save, 185.730 s Load, and a 1,510,724-byte archive. After compact preimages but before in-place replay, the matched wrapper measured 311.860 s progression, 148.589 s Save and 244.285 s Load. The repeated progression and Save values varied in the slower direction; wrapper Load improved by 58.555 s (24.0%). Both wrapper runs restored the same pending Action result and RNG.

The actual served production application then reloaded all seven original playtest archives with HTTP 200 and unchanged SHA-256. Its exact production HTTP t=265 sequence returned Save HTTP 200, Load HTTP 200 at restored Encounter time 265, and a 1,990,763-byte archive. It measured 1,157.102 s HTTP progression, 290.090 s Save and 324.251 s Load. Relative to the immediately prior served HTTP run (871.716 s progression, 225.611 s Save, 372.845 s Load, 1,963,959-byte archive), Save and Load both now complete below six minutes; Load improved by 48.594 s (13.0%). Progression and Save were slower in this repeat, so no HTTP progression speedup is claimed. The existing byte and timeout limits were unchanged. The t=265 archive loaded under strict validation, and the native wrapper continuation test verified the pending Action and RNG after restore. The seven original archive hashes are unchanged.

This closes the reproduced production Save refusal and the >6-minute HTTP Save/Load times on the repeated measured run, while recording slow and variable production progression explicitly. History fell from 105,774,270 bytes (105,620,697 in `entity_context`) to 53,274,670 bytes (53,121,097 in `entity_context`) in the matched wrapper capture, below 64 MiB; the compressed HTTP archive remained under the existing 64 MiB cap. The compact architecture was in use throughout. The source was repeated full-value preimages in EntityInspection deltas, and the processing cost was repeatedly copying the full accumulated entity context for every patch. No facts were discarded. The task remains ACTIVE/PARTIAL for functional gaps. Pull still lacks adopted slack capture, persistent slack/taut lifecycle, evolving tension/slip and two-controller Arena composition; several projectile material/armor/contact pairs remain unsupported because no adopted profiles exist; the Action matrix remains 11 DONE (bounded), 54 PARTIAL, 0 OPEN, 0 BLOCKED.

Production servers on ports 18070, 18071, 18072 and 18073 were stopped and confirmed closed; owner-facing port 8053 was untouched. `docs/ideas/inbox/` remained empty. No local commit was made because the repository permission profile grants `.git` read access only; HEAD is `12cfc23`, with all shared staged/unstaged/untracked work preserved. No push or history rewrite occurred.

**Final continuation interval:** Start `2026-11-29T00:31:46Z`; End `2026-11-29T01:15:36Z`; Elapsed `PT43M50S`.

### Registered physical contact profile completion — resumed continuation (2026-11-29)

**Execution timing record:** the exact Start timestamp was not captured at this continuation's turn entry. The previous recorded interval closed at `2026-11-29T01:15:36Z`; this continuation's first clock observation was `2026-11-29T01:25:39Z`. End is recorded as `2026-11-29T01:28:30Z`; exact elapsed execution time is unknown. No elapsed duration is inferred from these observations.

The accepted R72 registry already contained `wood_wood`, `metal_metal`, `stone_stone`, and `elastic_ball_rigid` rows, but the chronological flight collision gate rejected every one: only arrow/bolt rows and the separate siege-stone row were recognized. Native Throw now accepts those exact registered profile IDs only when the projectile's native Object type identifies the profile's named material/kind and the contacted Object explicitly carries that collision profile ID. The profile registry still supplies the restitution and physical solver; this does not add material-name fallback, modify the profile values, or infer a missing pair. The two adopted `blunt_stone_wood_no_penetration` and `blunt_stone_stone_no_penetration` profile IDs now likewise resolve actual thrown-stone contact. Passage/rebound retains the same Object identity and continues its physical flight.

Focused verification passed:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples:../npc-generator:tests \
  .venv/bin/python -m unittest \
  test_native_throw_arena.NativeThrowTests.test_native_throw_routes_registered_material_profile_pairs \
  test_native_throw_arena.NativeThrowTests.test_native_throw_resolves_explicit_nonpenetrating_stone_profiles \
  test_canonical_shoot.CanonicalShootTests.test_115_j_native_impacts_cover_wood_leather_and_metal_profiles -v
# 3 tests passed in 24.935 s (four generic pairs plus two thrown-stone profile subcases)
```

The Shoot profile test now exercises bare limewood passage, leather-faced wood embedding, generic explicit wood rebound, nonpenetrating metal rebound, supported-steel rebound, and explicit masonry rebound. Existing tissue, shield/Block/armor, siege and continuation tests remain the evidence for their separate cases. `py_compile` and `git diff --check` passed.

The production Arena service was started on `http://127.0.0.1:18074/`. All seven original workspace playtest files were POSTed unchanged to `/api/generated/load`; every file returned HTTP 200. Before/after SHA-256 manifest comparison was empty, so the archives were not modified. The temporary server was stopped and port 18074 was confirmed closed. This is production HTTP integration evidence, not interactive browser testing.

`TASKS.md` U-ACT-004 now records the latest wrapper and served HTTP performance measurements together with the actual sources of growth/cost; U-ACT-017 and U-ACT-022 describe the newly exercised registered contact profiles; the canonical coverage matrix was reconciled. The Action accounting remains 11 DONE (bounded), 54 PARTIAL, 0 OPEN, and 0 BLOCKED of 65. Genuine remaining deficiencies include Rope slack-to-taut capture/state evolution, dynamic Grip/tensile slip and Arena two-controller tug composition; projectile pairs without an adopted profile (including armored-Being tissue interaction), additional ordering and phase-specific persistence/failure cases. No rule mechanics were invented. Owner interactive review remains OWNER VERIFY.

No commit was created: this repository's `.git` permission is read-only in this environment, as recorded in prior scoped-commit attempts. Current `HEAD` remains `12cfc23`; the shared staged and unstaged unrelated work was preserved, and no push/history rewrite was attempted. `docs/ideas/inbox/` was rechecked and is empty. The assignment remains ACTIVE/PARTIAL and NOT YET ACCEPTED.

**Supplemental closeout verification:** `2026-11-29T01:28:30Z`–`2026-11-29T01:33:53Z` (`PT5M23S`). The focused profile tests were rerun after the final test-table change: 3 passed in 24.935 s. Inventory verification confirmed 65 unique TSV IDs and 65 matching canonical matrix rows; all seven original archive hashes still matched their baseline. The first attempt at this inventory script used the wrong table delimiter and raised `IndexError`; its parser was corrected, and the corrected check passed.

The thrown-stone persistence test was then strengthened to advance both the live and restored Encounter through the next boundary after the explicit-profile rebound. It now compares the complete projectile-flight record, same Object position and RNG state after continuation. That focused test passed in 6.106 s. Supplemental verification interval: `2026-11-29T01:33:53Z`–`2026-11-29T01:37:17Z` (`PT3M24S`).

Additional focused chronology checks passed: `test_three_simultaneous_throws_combine_observed_deflect_block_and_movement`, `test_simultaneous_being_and_object_contacts_publish_both_consequences`, and `test_deflect_can_extend_flight_past_prior_impact_boundary` (3 passed in 16.612 s). These confirm the new collision-pair routing did not regress same-boundary Throw/Deflect/Block/movement, simultaneous Being/Object contact, or post-Deflect continuation past a prior impact boundary. Supplemental verification interval: `2026-11-29T01:37:17Z`–`2026-11-29T01:39:31Z` (`PT2M14S`).

The explicit unsupported-profile diagnostic and all four newly routed registered material pairs passed together (2 test methods, 6.486 s). Wrong projectile/profile pairs still refuse with the bounded native diagnostic; no general fallback was introduced. Supplemental verification interval: `2026-11-29T01:39:31Z`–`2026-11-29T01:41:10Z` (`PT1M39S`).

### Continuation checkpoint

The exact current registry collision rows now have native physical contact paths: all seven arrow profiles, four generic calibrated material/kind profiles, the siege-stone wood profile, and both adopted blunt-thrown-stone no-penetration profiles. Their respective Shoot/Throw paths preserve outcome receipts and the same projectile identity; the thrown-stone test also compares post-rebound Save/Load continuation and RNG. Remaining projectile work is limited to physical pairs for which no adopted profile data exists (notably armored Being tissue), any remaining specifically identified chronology/persistence boundary, and final matrix closure—not universal material behavior.

The R75 Rope solver remains bounded to an already-taut, inextensible one-axis system. R75 requires slack-to-taut transition, but the adopted R74 source specifies only the already-taut equation and says the solver does not claim arbitrary flexible-body dynamics. The source does not state slack-path geometry, how Rope mass is distributed during capture, or the capture impulse. An owner clarification has been requested for a specific inextensible capture constraint. **Exact next executable step:** apply the owner's answer; if adopted, implement that capture state and its deterministic Save/Load/production-route test, then continue dynamic Grip slip and any remaining R75 scope. If deferred, document the gap as an owner-rule blocker and continue every other independently executable original criterion. No slack-capture behavior has been fabricated.

The repository process permits small audited local commits, but this environment grants `.git` read access only; scoped commit creation is therefore unavailable. `HEAD` is `12cfc23`. All uncommitted changes and the shared index, including unrelated existing staged/deleted/renamed paths, remain untouched beyond the scoped workspace files described above. No push, reset, or history rewrite occurred. The seven original `.uarena` files retain their baseline hashes and return HTTP 200 from the current production Load route. No temporary verification service remains. The task is still ACTIVE/PARTIAL and NOT YET ACCEPTED.
