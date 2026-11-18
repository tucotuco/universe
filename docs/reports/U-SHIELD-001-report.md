# U-SHIELD-001 — Shield capability report

**Status: ACTIVE; acceptance is not complete.** This report records the current verified implementation and the adoption-dependent variants that still prevent a finished capability. It does not mark U-SHIELD-001 done.

## Problems first

### Tower shield placed as cover — BLOCKED pending rule adoption

Revision 61 permits a tower shield to stand on the ground for cover, but does not specify the placement timing, a complete panel height/width and orientation, how incoming paths intersect the panel, or the attack/protection/durability consequence. Table length alone does not define a complete 3-D extent. No placement control or cover outcome has been invented. A concrete model is recorded in [tower-shield cover proposal](../design/tower-shield-cover-proposal.md) for adoption or revision.

### Magical shield bonuses — PARTIAL pending authoritative data and allocation semantics

The adopted text describes +1…+5 magic shields and permits distributing the bonus per Action to diminish shield size and/or timing. The native weapon/Object model currently records only whether an Object is magical; it has no numeric weapon/shield bonus and no per-Action allocation. The implementation now preserves ordinary shield protection against a nonmagical attack while preventing that attack from damaging a magic shield. A magic weapon versus magic shield durability interaction refuses before mutation because the required numeric comparison is unavailable. A proposed size/timing point mapping has been sent for adoption; no unadopted mapping is implemented.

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

## Variant acceptance matrix

| Variant | Result | Evidence and limit |
| --- | --- | --- |
| Single ordinary shield | PASS | Existing common-snapshot interception, absorption, durability, critical bypass, missed interception and zero-HP regressions pass in the full action-evaluation suite. |
| Multiple passive shields | PASS for represented melee and targeted Throw | Explicit unique attack assignment, per-shield capacity and independent durability; no random priority or combined interception. `test_multiple_shields_require_unique_explicit_allocations_and_keep_durability_separate`; `test_multi_shield_projectile_arrival_uses_prior_visible_flight_allocation`. |
| Buckler | PASS for represented variants | Same-arm attack/Throw penalties, free hand, shield Bash and native custody distinctions covered by `test_action_evaluation.py`, `test_native_throw_arena.py` and Arena readiness tests. Unmodeled attachment variants remain outside this evidence. |
| Active Block | PASS for selected-shield interaction | Multi-shield Block uses one explicit shield and does not stack passive protection from another shield on that strike. Native pending Block plus shielded-strike Save/Load regression passes. |
| Tower shield while borne | PASS for adopted prohibitions | Native Bash, Charge, Overrun and Bull rush restrictions covered by tower-shield tests. |
| Tower shield planted for cover | BLOCKED | Placement timing, complete panel extent/orientation, path criterion and attack consequence await adoption. Proposal is linked above. |
| Magic shield, nonmagical attacker | PASS for durability immunity | Shield can protect, but its HP does not decrease from a nonmagical strike. |
| Magic shield, magical attacker / bonus distribution | PARTIAL | Fails closed for missing numeric enhancement and Action allocation facts; proposed mapping awaits decision. |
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

The first `test_perception.py` invocation from the repository root failed because that legacy test loads configuration relative to its working directory; the documented retry from `tests/` passed. The first Arena readiness run also exposed missing `PYTHONPATH` setup in five existing child-process calls; the harness was corrected, and the full shield-filtered cohort then passed. These were test invocation/harness issues, not production behavior failures.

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

All commits are local. No push or history rewrite occurred. The pre-existing staged U-CAP assignment/report deletions and U-THROW patch archive move remain staged. Pre-existing untracked persistence drafts, Arena save files and engineering-review standard remain untouched. No other repository was modified.

## Where we stand

Implemented ordinary and multi-shield protection, supported buckler and Block interactions, observer-safe projectile allocation, and pending projectile allocation continuation through native fresh-process Load. U-SHIELD-001 remains the sole ACTIVE program until the tower-cover model and magic shield size/timing allocation semantics/data are adopted or explicitly deferred, followed by final cross-variant review and acceptance.
