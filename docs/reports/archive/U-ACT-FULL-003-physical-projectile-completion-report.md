# U-ACT-FULL-003 physical projectile completion — engineering report

**Recommendation: NOT YET ACCEPTED.** R72 remains adopted and no rule decision or external prerequisite blocks the work. This continuation advances the former helper-only collision solver into a narrow native flight path, but the original comprehensive assignment is not complete. The largest remaining acceptance gap is still the playable Deflect and Arena path.

## Problems first

1. **Deflect is not implemented as a native projectile Action.** The shipped Arena catalog refuses it with an awareness message. There is no lawful readied preparation, subsecond interruption, free-hand/weapon/reach checks, one-roll resolution, chosen 3-D direction control, outgoing flight, receipt, persistence or served control. `projectile_physics.py` contains mathematical helpers only. Both successful and failed playable Deflect acceptance cases remain unsupported.
2. **The new collision integration covers only explicit stationary Object profiles and is not demonstrated through canonical `ShootAction`.** A native experimental Bow shot test exercises the shared flight settlement route with Arrow Objects and explicitly profile-tagged boards. Moving targets are refused; there is no integrated Being/tissue response. Missing or unsupported profiles fall back to the prior bounded contact behavior, not a general physical response.
3. **Defense and contact chronology are incomplete.** The implemented same-boundary chain orders distinct supported contacts for one continuing projectile, but does not interleave a Deflect with later contacts, update moving-target momentum, reconcile carried shield/Block/armor with continued solver motion, or define arbitrary simultaneous profile-contact ties. Existing shield/armor consequences remain a separate bounded arrival path. Destroyed aggregate Objects, fragments-on-demand and terminal custody are not implemented.
4. **Arena controls and browser acceptance remain open.** The existing HTTP selector regression passes; it does not expose collision-profile outcomes, a Deflect direction selector or the complete served action/Save flow. No manual browser walkthrough was performed. A previously generated Shortbow/inspector view is setup evidence only.
5. **Persistence and rollback coverage is specific, not comprehensive.** Native and fresh-process Save/Load preserve the tested pass-through/embed receipt, trajectory segment, parent relation and position. Existing release/impact rollback tests remain, but this continuation adds no failure-injection test after a profile contact. Save/replay before, during and after redirection, rebound, passage and embed is not fully covered.
6. **Calibration remains provisional.** These are adopted provisional profile estimates, not measured universal constants. The native Object model's hundredth-pound precision could not represent exactly 80 g; the native 115 J fixtures use 0.18 lb (about 81.6 g). The helper-level exact-mass case is not substituted for this native fixture.

The first engineering checkpoint remains at [the original physical-projectile report](U-ACT-FULL-003-physical-projectile-revision-report.md). This continuation did not archive it, replace its assignment, create a new program, or reopen R72.

## Verified implementation

- Native `ObjectInstance` snapshots preserve an explicitly authored `universe.physical_projectile_collision_profile` tag and mass; no profile is inferred from a display/material name.
- Native `ProjectileFlight` now persists piecewise ballistic motion, physical collision receipts and an `embedded_in_target_id`. Receipt validation checks registered profile, allowed response, chronology, energy loss and momentum/support impulse accounting.
- The interval resolver queries actual 3-D flight geometry and, for the supported Arrow/Bolt versus stationary tagged Object pairs, applies the versioned 1-D solver. Pass-through and rebound continue under the same Object ID. Supported later contacts in the same one-second boundary are resolved chronologically, with an explicit 16-impact transaction limit. Unsupported moving-target profile contact refuses before publication.
- Embedded missiles keep their own identity and follow the containing Object's committed boundary position. Native checkpoint Save/Load and a fresh Python process restore the tested embedded state.
- The supported 115 J native examples produced bare-limewood pass-through, leather-faced-limewood embedding, and supported-steel rebound. Separate energy and momentum values are persisted in each receipt. Ordinary game damage remains a separate effect; HP is not converted to joules.
- A fixed projectile endpoint now publishes its staged position even when there is no damage outcome. This fixed a native state-position mismatch found while reviewing the flight route.
- `TASKS.md`, the action-coverage row and the concise `ACTIVE-PROGRESS.md` snapshot now describe this partial result and its actual remaining gates. U-ACT-FULL-003 remains the sole ACTIVE program; U-ACT-017 and U-ACT-022 remain PARTIAL; U-ACT-029 remains OPEN. No ideas-inbox Markdown files were present at either closeout inspection.

## Evidence against the original acceptance gates

| Gate | Status | Evidence and remaining gap |
|---|---|---|
| ACC — release, aim and physical contacts | PARTIAL | Existing physical Shoot/Throw dispersion and fixed/tracked foundations remain. This continuation adds actual supported profile contacts through the experimental Bow path, but not the complete modifier, feature, incidental-contact and canonical Shoot profile matrix. |
| DEF — readied Deflect | UNSUPPORTED | No native preparation/activation, awareness/reach eligibility, one-roll margin, selected direction, outgoing flight or UI. Helper tests do not satisfy the Action gate. |
| SHD — shield, Block and armor | PARTIAL | Prior bounded shield/tower/durability behavior remains. Continued profile collision is not reconciled with shield allocation, Active Block or armor; no new end-to-end shield-profile path is claimed. |
| COL — supported physical response | PARTIAL | Native stationary Object fixtures cover pass-through, embed and rebound with receipts; one same-boundary pass-through→embed chain and parent movement are tested. Moving/tissue targets, general Throw parity, terminal custody and aggregate lifecycle remain unsupported. |
| TIME — subsecond/shared chronology | PARTIAL | Distinct supported contacts are ordered in one boundary for a projectile that continues. Deflect versus later collision, multiple simultaneous missiles and profile-contact ties are not integrated. |
| SAVE — persistence and rollback | PARTIAL | Embedded and traversing receipt/segment state survives native Save/Load; embedded parent movement survives a fresh-process Load. No comprehensive redirection/replay or new collision fault-injection matrix. |
| ARENA — playable served controls | PARTIAL | Existing generated-Arena HTTP selector regression passes. There is no playable Deflect selector/control or end-to-end shot→profile outcome→Save walkthrough; manual browser is not verified. |
| REG — regression matrix | PARTIAL | Focused projectile, canonical Shoot, native Throw and served HTTP selector tests pass below. Full Bow/launcher, shield, persistence, rollback and unchanged-melee acceptance matrix was not run as one integrated gate in this continuation. |
| DOC — adopted rules and status | PASS | R72 and its provisional profile status were preserved. The one ACTIVE task program and stable action IDs were reconciled in the current checkout; this report records limits without claiming adoption of new rules. |

## Test evidence

Commands were run sequentially in the checkout's `.venv` to avoid checkpoint/read-set races from parallel test processes.

| Command | Result |
|---|---|
| `PYTHONPATH=src .venv/bin/python -B -m unittest tests.test_projectile_physics tests.test_canonical_shoot` | 42 tests passed (151.017 s). Includes supported profile continuation, embedded parent movement/Save/Load, the native 115 J profile examples and existing canonical Shoot cases. |
| `PYTHONPATH=src .venv/bin/python -B -m unittest tests.test_native_throw_arena` | 20 tests passed (37.924 s). |
| `PYTHONPATH=src .venv/bin/python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles` | 1 test passed (35.891 s). This is served HTTP/JavaScript coverage, not manual browser control. |
| `git diff --check` | PASS before scoped commits. |

The canonical/physics command was rerun against the final test source after restoring an existing geometry test to its original unprofiled fixture. No broad suite or human browser walkthrough is claimed. Earlier test results in the initial report remain historical evidence and are not presented as newly run this session.

## Exact remaining acceptance work

- Implement native readied Deflect and subsecond interception with R72 eligibility, awareness, reach, one-roll margin, deterministic spherical sampling, persistent outgoing flight and later-contact ordering.
- Add the Arena's working visual 3-D desired-direction selector and expose only observer-knowable contact results; perform the served launch, hit/miss, movement, success/failure Deflect, shield/Block, collision-profile, Save and fresh-process continuation flow. Record manual browser verification separately from HTTP tests.
- Prove profile collision through canonical Shoot and applicable Throw; implement or clearly refuse dynamic Being/tissue response without corrupting state. Reconcile physical continuation with shield, Block and armor consequences, simultaneous attacks and contact ties.
- Cover rollback/fault injection and fresh-process continuation across passage, rebound, embed and any Deflect redirection. Implement terminal custody and the remaining required object lifecycle before acceptance.
- Complete the original acceptance matrix, including the adopted Shoot modifiers, tracked/fixed paths, shield allocation and unchanged melee regressions. Keep provisional collision values labeled provisional and preserve R71 cadence.

## Git and scope

Work began from branch `main`, HEAD `93e5856177b2c661675e5fe0c9a1d9b2e1b40b05`; the local `origin/main` reference was `074bed5c9a7ecdee1d4f77acc87ffa3402dbe71` and the checkout was ahead by 102 commits. Implementation commit: `00f417a84ba89573bb7fb9553f64a43adb314426` (`Integrate provisional projectile contact chronology`), staged audit 6 files/0 findings. The documentation/report closeout is a separately audited following local commit. The ordinary index already contained unrelated staged CAP deletions and the U-THROW patch archive rename. Those staged changes and all pre-existing untracked assignment/support/design files were preserved; the implementation commit used an isolated index, and only task-owned paths were synchronized afterward. No push or history rewrite was performed; no save or independent repository was changed.

Work interval: began 2026-11-25 09:41:56 UTC; closeout occurred 2026-11-25 UTC. The final branch/HEAD/upstream/status was checked after the local documentation commit; no publication occurred.
