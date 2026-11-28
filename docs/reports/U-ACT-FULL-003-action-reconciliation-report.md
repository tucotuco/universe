# U-ACT-FULL-003 — R74 completion continuation report

## 1. Status and outcome

U-ACT-FULL-003 remains the sole ACTIVE program and is **NOT YET ACCEPTED**. Revision 74 decisions are adopted, generated into the operative reading copy, and linked from the Encounter rules README. The prior R74 execution completed crossbow cadence, two-handed Object strikes, represented Touch against Objects, Unarmed Parry, restored durable bounded Action closure, and reverified the original projectile-playtest archives. This continuation additionally completed bounded Change facing, Change posture, and Unarmed Break weapon mechanics, including compatible concurrent composition and pending Save/Load continuation. It did not complete every R74 or original physical-projectile acceptance criterion.

Root `AGENTS.md` was present in this fresh Codex conversation and loaded. The prior execution ended with executable work outstanding; its report did not give a cause, so the reason remains **unknown**. This report distinguishes implemented engineering evidence from owner-led visual review, which remains **OWNER VERIFY** and is not an engineering blocker.

## 2. R74 authority, Action inventory, and durable closure

The owner-adopted source is [R74 consistency decisions](../encounters/encounters-consistency-decisions-r74.md). The generated [operative R74 rules](../encounters/operative-encounter-rules-r74.md) were rebuilt from 19 adopted sources. `docs/encounters/README.md` points to R74 as current. The adopted crossbow timing, Touch Object procedure, provisional Pull model, catapult/trebuchet physical profiles, Unarmed Parry/Break rules, and in-situ facing/posture rules now govern implementation; no mechanics were inferred to fill remaining data gaps.

The [canonical Action inventory and implementation coverage](../encounters/action-implementation-coverage.md) retains the invariant 65-entry R73 catalog and reconciles its per-entry status through R74. The denominator remains fixed across Beings, gear, targets, Awareness, time, and persistence. Native eligibility remains the sole authority for selectable status.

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

Executable engineering work remains:

- Implement R74 Pull's adopted deterministic physical-force, traction/friction, continuous motion and bounded coupled tug model, with native Arena access and Save/Load continuation.
- Implement Catapult/Trebuchet Location-only Shoot using the adopted provisional profiles and existing physical-flight/collision pipeline. R74 leaves intermediate Heavy/Trebuchet crew counts and exact separate preparation/release split unspecified; full-crew and minimum-crew paths are adopted.
- Continue the assignment's broader projectile combinations for Being/Object contact, materials, shields, active/passive Block, armor, simultaneous chronology, failure rollback, and phase-specific deterministic persistence.

No newly identified R74 rule deficiency blocks these bounded implementations. The concrete data limitations remain: no represented Defense Level for some magically protected Objects, future/custom armor types outside the current explicit arm-coverage map are unsupported, and R74's stated intermediate crew/split-timing cases remain unspecified. These remain fail-closed or explicitly deferred, without invented facts. The owner-facing browser walkthrough and visual assessment remain OWNER VERIFY.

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

`python docs/encounters/tools/build_operative_rules.py`, focused `py_compile`, and `git diff --check` passed. The production application was served at `http://127.0.0.1:18056/` with:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py --port 18056
```

All seven original, unmodified `workspace/projectile-playtest/*.uarena` files returned HTTP 200 on Load, accepted Run and one-second Advance, and completed a production HTTP Save/Load continuation at t=1. Each source archive was read and byte-compared before and after; all seven remained unchanged. The loaded/continued catalog had 65 distinct stable IDs. The temporary server started for this check was stopped. Shipped JavaScript was exercised through the focused generated-Arena harness; no interactive browser walkthrough was performed by Codex.

## 5. Repository safety and continuation

The working tree contains pre-existing unrelated staged CAP archive deletions and U-THROW report rename, plus unrelated README and untracked assignment/design/data/archive files. They were preserved and excluded from U-ACT-FULL-003 staging. Original playtest archives were preserved. The independent `npc-generator` repository was read-only. No push or history rewrite occurred.

`TASKS.md` remains the sole live status register and records U-ACT-FULL-003 as the only ACTIVE program. `docs/ideas/inbox/` was checked and contained no entries. Three scoped local commits preserve the reviewed R74 work: `8ed8158` (14 implementation/test paths), `8d35451` (10 rules/process/task/report paths), and `3512345` (final TASKS/report evidence). Each isolated staged set passed `python tools/check_publication_safety.py --staged` with zero findings and `git diff --cached --check`; no unrelated path was included. Git object writes were initially denied by the default sandbox, then the authorized scoped operation passed the permission review. The real index still contains only the original CAP deletions and U-THROW rename among staged changes; committed paths were synchronized by path-scoped index updates without altering them.

**Engineering status:** partial; independently executable scopes remain. **Owner acceptance:** NOT YET ACCEPTED. **Next continuation point:** implement the R74 Pull solver (including bounded coupled tug), then Catapult/Trebuchet Location-only Shoot and remaining projectile combinations. In-situ facing/posture and Unarmed Break are verified and closed bounded. Preserve the current R74 rules, accepted DONE scopes, all seven archives, and local Git safety boundaries.

**Execution interval:** Start `2026-11-27T23:38:21-03:00` (`2026-11-28T02:38:21Z`). End `2026-11-28T01:11:48-03:00` (`2026-11-28T04:11:48Z`). Elapsed `PT1H33M27S`.
