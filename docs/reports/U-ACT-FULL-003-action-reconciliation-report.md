# U-ACT-FULL-003 — R76 Action closure checkpoint

**Program status:** ACTIVE / NOT YET ACCEPTED. This report records the current R76 engineering checkpoint; it does not close the overall program. The owner has accepted the corrected Generate/Load controls and approved local Git authorization arrangement. No push occurred.

## Assignment and current state

This execution follows [the R76 closure assignment](../assignments/U-ACT-FULL-003-R76-action-closure.md), repository-root [AGENTS.md](../../AGENTS.md), and [the permanent development process](../process/DEVELOPMENT-PROCESS.md). The adopted Encounter authority remains [R76](../encounters/README.md). `TASKS.md` is the only live task register; U-ACT-FULL-003 remains its sole ACTIVE program. The current canonical inventory has 65 stable Action IDs: **27 DONE (bounded), 38 PARTIAL, 0 OPEN, 0 BLOCKED**. PARTIAL rows name an adopted behavior gap or material verification gap. Deferred future extensions and OWNER VERIFY do not count as blockers to an otherwise complete ordinary scope.

At task entry, the checkout was branch `main`, HEAD `3537b3900eefede1c1bb7bdb906b12bdf87bf96e`, tracking `origin/main`, 282 commits ahead. The pre-existing staged CAP removals and U-THROW archive rename, unstaged root/process edits, and unrelated untracked local files remain protected. The seven original `.uarena` archives remain byte-identical. No push, reset, clean, stash, or history rewrite occurred. The approved scoped local Git path remains the accepted authorization arrangement.

## Action closures and corrections

The canonical status matrix and this report now align on these newly closed ordinary scopes: **Pull; Delay; armed and unarmed Disarm; armed and represented Arm/Leg unarmed Feint; ordinary shield Don and Remove; Draw; Drop; Regrip; Being and Object Grab; Release grip; Pick up; and Bow Nock**. Their bounded scope, evidence, and remaining unsupported limits are stated in the [coverage matrix](../encounters/action-implementation-coverage.md). Previously accepted DONE scopes were retained.

- R74–R76 Pull is DONE (bounded) for resisted lateral Being motion, free heavy Object motion, coupled R75 tug, R76 subsecond slack-to-taut capture, named Grip release and the production Arena Save/Load continuation. Flexible Rope shape, joining, changing length, shock-induced failure/injury and arbitrary environment profiles remain deferred or unadopted.
- The reported staggered two-Grip automatic Hold progression regression **does not reproduce**. `test_staggered_automatic_maintenance_keeps_each_grip_independent` passes; the two holds resolve independently at their separate due boundaries. Grapple remains PARTIAL for identified advanced simultaneous position/concurrency transitions.
- A concrete R76 Release grip settlement defect was fixed. Successful Being Grip release correctly expects a GrappleState receipt; Object/Rope release expects its ObjectGrip receipt. The existing native two-Grip Release regression now passes.
- Arena movement-plan checkpoints previously rounded canonical hex centers to two decimals, contrary to R63. The checkpoint now preserves full precision. Movement remains PARTIAL because the focused fresh-process continuation suite still encounters a native Being movement-state schema mismatch; the remaining gap is recorded in the matrix. Ordinary map movement and moving while carrying a Picked-up Object pass.
- Obsolete test assumptions were brought forward: pickup movement assertions now compare the actual full-precision map center, the Grappling JavaScript assertion accepts the added grip-location parameter, the catalog test reflects that Hold is state rather than a selectable Action, and the Nock test uses the current Nock catalog row. The authored ground Bow/Arrow workflow still has a fixture path blocked by a known occupied Being hex; no movement exception was added.

## Consolidated owner playtest delivery

[The playtest README](../../workspace/projectile-playtest/README.md) now combines the exact launch command, seven preserved archive scenarios and their seed/profile/action expectations, plus current Draw/Drop/Regrip, Pick up/shields, Bow Nock/Shoot, Disarm, Feint, Grab/Delay/Release and R75–R76 Pull/Rope recipes. It distinguishes seeded verified outcomes from roll-dependent combat results and limitations. The ordinary generator does not guarantee close-contact Grapple geometry. The seven original archives remain regression inputs and were not overwritten.

**OWNER VERIFY:** the owner may perform the consolidated interactive walkthrough. No browser authorization was needed or requested, and the accepted Generate/Load controls were not reopened.

## Verification record

Focused native, shipped Arena HTTP/session, fresh-process Save/Load and deterministic continuation checks were run. The combined 35-test invocation completed with 34 passing and one stale catalog assertion (`shoot being`); the test was updated to the adopted `Shoot at Object` label, and `test_ordinary_bow_nock_commits_the_same_arrow_as_launcher_state` then passed separately. The complete 12-test `TestArenaGroundPickup` class passed after its old two-decimal coordinate expectation was removed. Both voluntary Drop tests passed. The selected Drop/Regrip, shield Don/Remove, Draw, Delay, armed/unarmed Feint, armed/unarmed Disarm, Grab and Rope HTTP/persistence checks passed.

The reported staggered-Hold regression test, the Being Grip Release regression, lateral Being Pull, free Object Pull, R75 taut Rope tug, R76 slack-to-taut capture, fresh-process Draw/Pick-up/shield/Feint, production Rope tug, and production Grab/Disarm/Feint routes passed. The R76 native and production Arena cases reproduce same-identity continuation.

Movement verification is **PARTIAL**. `NativeMovementContinuationTests` ran six tests: one passed, three failed and two errored at Being checkpoint reconstruction (`Being checkpoint has missing or unsupported movement state fields`). The prior R63 two-decimal destination truncation was removed, but the reconstruction gap is not claimed fixed. `test_destination_movement_activates_without_action_and_arrives_from_native_commits` selected a path through a known occupied Being hex and received the native `409 occupied_path` refusal; this is recorded as a stale test route expectation, not permission to pass through a known occupant. The composite authored Bow/Arrow ground workflow also could not move directly to its Arrow because a known Being occupied the path; no movement exception was added. Other ground Pick-up routes and movement while carrying passed.

The final structural gate is `python tools/check_uact_delivery.py --report`; it checks the 65 Action IDs/statuses, matching TASKS/report counts, current execution record, current Git checkpoint, accepted bounded sentinels, archive hashes and R63/history invariants. It supplements focused verification and does not certify gameplay or owner acceptance.

## Execution record

Start: `2026-11-29T13:02:04-03:00` | End: `2026-11-29T13:38:54-03:00` | Elapsed: `PT36M50S`

Code checkpoint at task entry: `3537b3900eefede1c1bb7bdb906b12bdf87bf96e`.

Engineering closeout commit: `5352a237fd2a607b946219b26e12e3406b39b468`. This contains the reviewed code, matrix, task register, playtest guide, checker and execution report. The End timestamp was sampled after this engineering commit; this final report-only commit records that closeout metadata. No remote publication occurred.
