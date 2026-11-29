# U-ACT-FULL-003 — R76 Action closure checkpoint

**Program status:** ACTIVE / NOT YET ACCEPTED. This report records the current R76 engineering checkpoint; it does not close the overall program. The owner has accepted the corrected Generate/Load controls and approved local Git authorization arrangement. No push occurred.

## Assignment and current state

This execution follows [the R76 closure assignment](../assignments/U-ACT-FULL-003-R76-action-closure.md), repository-root [AGENTS.md](../../AGENTS.md), and [the permanent development process](../process/DEVELOPMENT-PROCESS.md). The adopted Encounter authority remains [R76](../encounters/README.md). `TASKS.md` is the only live task register; U-ACT-FULL-003 remains its sole ACTIVE program. The current canonical inventory has 65 stable Action IDs: **44 DONE (bounded), 21 PARTIAL, 0 OPEN, 0 BLOCKED**. PARTIAL rows name a concrete adopted behavior gap or material verification gap. Deferred future extensions and OWNER VERIFY do not count as blockers to an otherwise complete ordinary scope. Work remains in owner-directed Phase 1 (Action closure); Phase 2 reassessment and Phase 3 owner playtesting have not begun.

At this assignment checkpoint, the canonical matrix had 27 DONE (bounded), 38 PARTIAL, 0 OPEN and 0 BLOCKED. This execution closes 17 additional bounded scopes, ending at 44 DONE (bounded), 21 PARTIAL, 0 OPEN and 0 BLOCKED. At this execution entry, the checkout was branch `main`, HEAD `a5a15b190a72691269732d910da815a5df0ed42b`, tracking `origin/main`, 284 commits ahead. The pre-existing staged CAP removals and U-THROW archive rename, unstaged root/process edits, and unrelated untracked local files remain protected. The seven original `.uarena` archives remain byte-identical. No push, reset, clean, stash, or history rewrite occurred. The approved scoped local Git path remains the accepted authorization arrangement.

## Action closures and corrections

The prior R76 checkpoint already recorded bounded closures for **Pull; Delay; armed and unarmed Disarm; armed and represented Arm/Leg unarmed Feint; ordinary shield Don and Remove; Draw; Drop; Regrip; Being and Object Grab; Release grip; Pick up; and Bow Nock**. This continuation reconciles 17 additional PARTIAL rows to DONE (bounded): **armed Break Weapon, End Run, Run Action, Spot, Listen, Break Hold, ordinary Swing, ordinary Thrust, Stun, Subdue, held-shield Block, Dodge, armed Parry, Yield, Wrest, Move and unmounted Charge**. Each restored previously accepted scope retains its recorded bounds; unsupported or deferred variants were not inferred.

- R74–R76 Pull is DONE (bounded) for resisted lateral Being motion, free heavy Object motion, coupled R75 tug, R76 subsecond slack-to-taut capture, named Grip release and the production Arena Save/Load continuation. Flexible Rope shape, joining, changing length, shock-induced failure/injury and arbitrary environment profiles remain deferred or unadopted.
- The reported staggered two-Grip automatic Hold progression regression **does not reproduce**. `test_staggered_automatic_maintenance_keeps_each_grip_independent` passes; the two holds resolve independently at their separate due boundaries. Grapple remains PARTIAL for identified advanced simultaneous position/concurrency transitions.
- A concrete R76 Release grip settlement defect was fixed. Successful Being Grip release correctly expects a GrappleState receipt; Object/Rope release expects its ObjectGrip receipt. The existing native two-Grip Release regression now passes.
- Unmounted Charge is DONE (bounded) across its adopted culmination-speed threshold, hit/damage bonuses, same-second set-pole interception, and supported Bull Rush/Overrun continuations. Mounted/rider and concerted mounted cases remain deferred.
- Held-Object Grab settlement now validates the actual holder identity: an already-held Object remains with its holder, while a free Object/Rope anchor is held by the acting Being. This repairs the supported held-weapon Grab route without changing custody or Grip rules; the production HTTP/fresh-process integration check passes.
- Native Being movement restoration now accepts and restores the serialized `size_category` field. Fresh-process continuation compares the same Being state at boundaries 1→2→3, with repeatable RNG, observer history and native positions.
- Movement admission and continuation reconstruct the exact full-precision Arena hex center. The old two-decimal truncation violated R63 and rejected valid plans; no occupancy rules changed.
- Invalid test routes were corrected to choose a lawful path around the occupied Being. The authored ground Bow/Arrow fixture now routes through safe hexes, and the generated destination test selects a far legal destination. Existing blocked-path refusals remain in place.
- End Run pending/committed Save/Load exposed a strict checkpoint field-schema omission. The reviewed Action adapter now includes the declared exit/movement premises and committed phase fields; fresh-process continuation passes. The stale native test endpoint assertion now compares full-precision R63 state.
- Obsolete test assumptions were brought forward: the Grappling JavaScript assertion accepts the added grip-location parameter, the catalog test reflects that Hold is state rather than a selectable Action, and the Nock test uses the current Nock catalog row.

## Consolidated owner playtest delivery

[The playtest README](../../workspace/projectile-playtest/README.md) now combines the exact launch command, seven preserved archive scenarios and their seed/profile/action expectations, plus current Draw/Drop/Regrip, Pick up/shields, Bow Nock/Shoot, Disarm, Feint, Grab/Delay/Release and R75–R76 Pull/Rope recipes. It distinguishes seeded verified outcomes from roll-dependent combat results and limitations. The ordinary generator does not guarantee close-contact Grapple geometry. The seven original archives remain regression inputs and were not overwritten.

**OWNER VERIFY:** the owner may perform the consolidated interactive walkthrough. No browser authorization was needed or requested, and the accepted Generate/Load controls were not reopened.

## Verification record

The 19-test focused movement boundary passed, covering the 11-test `TestArenaGroundPickup`, exact-coordinate destination movement, the authored ground Bow/Arrow route, and all six `NativeMovementContinuationTests`. A separate 23-test focused closure invocation passed: armed Break Weapon native and Arena Load, End Run (including fresh-process pending/committed Load, passage/refusal/interruption/contention), completed Run Action persistence, Spot privacy/rollback, and authored Search/Listen continuation. Earlier selected Drop/Regrip, shield Don/Remove, Draw, Delay, armed/unarmed Feint, armed/unarmed Disarm, Grab and Rope HTTP/persistence checks passed.

The reported staggered-Hold regression test, the Being Grip Release regression, lateral Being Pull, free Object Pull, R75 taut Rope tug, R76 slack-to-taut capture, fresh-process Draw/Pick-up/shield/Feint, production Rope tug, and production Grab/Disarm/Feint routes passed. The 15-test native Object/Wrest integration batch also passed, including the held-Object Grab route and R75/R76 pull/rope persistence cases. The nine-test Charge batch passed for native threshold, bonuses, set-pole interception, continuations, generated Arena execution, and fresh-process persistence. The R76 native and production Arena cases reproduce same-identity continuation.

Move is **DONE (bounded)** for lawful generated-Arena destination movement, exact R63 position state, retained Being state and deterministic fresh-process continuation. Known occupied Being routes continue to refuse. The two test-fixture paths that had crossed a known occupant now use lawful routes. End Run is also DONE (bounded) after its strict Save/Load schema gap was corrected and the previously accepted movement cases passed again.

**Owner decision to retain as open:** R74 specifies positive siege launch energy and a 2% relative sigma but names no energy distribution. The current fixed-location siege profile has a distribution assumption; adopting a different or explicit distribution requires an owner rule decision. This does not block other supported Actions or owner playtest delivery. No other missing owner decision was established during this focused Phase 1 continuation.

The final structural gate is `python tools/check_uact_delivery.py --report`; it checks the 65 Action IDs/statuses, matching TASKS/report counts, current execution record, the contiguous code-commit chain from the task-entry checkpoint, documentation-only closeout commits, accepted bounded sentinels, archive hashes and R63/history invariants. It supplements focused verification and does not certify gameplay or owner acceptance.

## Execution record

Start: `2026-11-29T13:47:45-03:00` | End: `2026-11-29T14:30:37-03:00` | Elapsed: `PT42M52S`

Code checkpoint at task entry: `a5a15b190a72691269732d910da815a5df0ed42b`.

Engineering closeout commits: `e7a48930e08d3d88030db52f27a3bface94a92f4`, `ac30ca6c4559c14da22fb45371d727378cf7dfcd`, `28265a1096b65f8fba38355123ff6115077dd2fa`, `aa320a02c4aab246a8e1f2d94006ddaf61948f86`, `6c3e5d14b03533763cd2981ed0457f74c7a39ddf`

These contain the reviewed R76 implementation, test corrections and required structural-gate extension, built from isolated local indexes so unrelated staged files remain protected. A separate local documentation checkpoint records this consolidated status; no remote publication occurred.
