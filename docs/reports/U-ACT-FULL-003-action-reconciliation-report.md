# U-ACT-FULL-003 — R77 Action closure engineering report

**Program status: ACTIVE / NOT YET ACCEPTED.** Phase 1 remains underway. The owner-directed Phase 2 comprehensive reassessment and Phase 3 owner-led Arena playtesting have not started.

## R77 continuation update — 29 November 2026

This update supersedes the three R76 gap descriptions below where they conflict. The owner adopted R77 decisions for Bull Rush axial inelastic momentum transfer, unified native Ready, and six-second Search of explicitly authored reachable/examinable Objects and areas. The exact adopted rules are in [R77](../encounters/encounters-consistency-decisions-r77.md), and the operative rules were regenerated at [R77 consolidated rules](../encounters/operative-encounter-rules-r77.md). R76 Throw timing was checked directly: preparation and release remain inside the Throw Action duration; no separate Ready is required and no preparation is counted twice.

The [canonical 65-Action matrix](../encounters/action-implementation-coverage.md#current-canonical-inventory-and-per-entry-status) remains **62 DONE (bounded), 3 PARTIAL, 0 OPEN, 0 BLOCKED**. No accepted DONE scope was reopened. Current implementation gaps are:

1. **Bull Rush:** evaluation still publishes only the Strength contest. Momentum transfer, coupled velocity/displacement, continuation without a second collision, failure/tie termination that preserves velocity, lawful obstruction handling and deterministic persistence are not implemented.
2. **Ready Object:** the native mechanism still accepts weapon motions and adopted crossbow operations only. Generic Object-intrinsic preparation properties and unified scheduling/resource/completion/consumption/invalidation/Delay/persistence/Arena behavior are not implemented. The complete [198-entry readiness inventory](../encounters/object-readiness-inventory-r77.md) records existing profiles and unresolved proposals.
3. **Search:** target-free discovery still only admits Being candidates. Object/area candidates, authored premises/DC resolution, observer-private evidence, Arena projection and deterministic persistence are not implemented.

The inventory proposes one second for a simple preparation of an already-held ordinary tool/item, with Draw, Pick up, retrieval and the use Action remaining distinct. This is not adopted. Owner decisions remain: approve/revise that proposed value per eligible type; define use-specific preparation properties/timing for food, drink, medicine, ingredients, clothing and materials where Ready is desired; and confirm the not-applicable treatment for creature/anatomical definitions and No armor. Until those properties are approved, unknown preparation stays distinct from no preparation and fail-closed. No further owner decision is needed for the adopted Bull Rush or Search mechanics.

The delivery checker’s PARTIAL sentinels were updated to require the new implementation gaps rather than the resolved R76 Bull Rush decision gap. `python tools/check_uact_delivery.py --report` passes with 65 IDs, 62 DONE, 3 PARTIAL, sole active program, accepted-scope sentinels, R63/history invariants and seven original archive hashes. This is a structural check only. No focused Bull Rush, generic Ready, or Object/area Search implementation verification has yet been performed because those code paths remain to be implemented. Phase 2 and Phase 3 remain unstarted, pending coordinator review of Phase 1 closeout.

### R77 execution interval

Start: `2026-11-29T17:03:26-03:00` | End: `2026-11-29T17:19:19-03:00` | Elapsed: `PT15M53S`.

This is an engineering continuation checkpoint, not Phase 1 disposition or acceptance. Termination cause: unknown; no external blocker was verified. Last known-good commit: `5fa4b1071e61e1eb30bbeb832b5c6e4fe611fc7f`. The pre-existing staged deletions/rename and unrelated unstaged/untracked files remain preserved. Next executable work: implement and focus-verify Bull Rush momentum/coupled movement first, then generic Ready and Search, updating this report and matrix at verified boundaries. No push occurred.

## Assignment and current state

This continuation follows the [R76 Action-closure assignment](../assignments/U-ACT-FULL-003-R76-action-closure.md), repository [AGENTS.md](../../AGENTS.md), and [permanent development process](../process/DEVELOPMENT-PROCESS.md). `TASKS.md` remains the only live register and U-ACT-FULL-003 remains the sole ACTIVE program. The [current canonical matrix](../encounters/action-implementation-coverage.md#current-canonical-inventory-and-per-entry-status) accounts for all 65 stable Action IDs: **62 DONE (bounded), 3 PARTIAL, 0 OPEN, 0 BLOCKED**. PARTIAL identifies a concrete adopted behavior deficiency. Deferred extensions and OWNER VERIFY are not closure requirements.

At the previous checkpoint, 44 DONE and 21 PARTIAL Actions were accepted as the working baseline. This continuation closes 18 more bounded scopes. Checkout entry was branch `main`, HEAD `d1092fad79a1023c5a351a1f3af8eeb42d8566b2`, tracking `origin/main` and 291 commits ahead. The original shared stage (CAP assignment/report removals and the U-THROW archive rename), unrelated unstaged root/process edits, and unrelated untracked repository/local Arena files were preserved. The seven original projectile-playtest archives were not changed. No push, reset, clean, stash, or history rewrite occurred. Current implementation commit: `b33113a23f6471547a0238c744d04e44376514e8`.

## Action closures and adopted decisions

The 18 newly DONE bounded entries are **Deflect; Shoot at Location; Shoot at Object; Coup de grace; Shield Bash; Throw; Plant Tower Shield; Orient Tower Shield; ordinary Swing at Object; ordinary Thrust at Object; Grapple; Grapple Escape; Overrun; Pin from Above; Pin from Below; Reverse; Takedown; and Trip.** The previously accepted 44 DONE scopes remain intact.

- Grapple and its position Actions now have focused evidence for receipt-backed control, independent physical Holds, same-second conflicts, Escape, Pin direction, Reverse, Takedown and Trip. Trip success/tie, contact prerequisites, same-second attacks, later-second interruption and fresh-process state are covered. Overrun separately implements the adopted four-second stationary same-hex contest, tie, represented stability/shield modifiers, Tower-shield refusal, prone result, and Charge/Bull-Rush continuation. It introduces no ordinary Overrun force-to-motion rule.
- Ordinary one-handed Swing/Thrust at Objects use the same bounded stationary, unattended, known-hardness damage route as the already accepted two-handed variants. This reconciles the status inconsistency: shared unsupported attached, attended, animated, magical/unknown-material and path cases apply to both grip variants and do not reopen the accepted two-handed rows.
- Shield Bash uses represented shield weapon profiles and adopted hand/size constraints; a borne Tower Shield is refused. Plant/Orient Tower Shield preserve the same ground Object and its discrete panel state; represented panel and projectile interactions remain in the adopted bounded scope.
- Projectile Action rows were reviewed for actual adopted omissions. Deflect, represented Throw contacts, Shoot at Object, fixed-Location siege Shoot and melee/thrown/tracked-Bow Coup de grace have specific implemented outcomes. Bow Coup de grace is now a shipped control only for an aware helpless Being; the native release retains its flag through checkpoints and applies the Coup consequence only if flight contacts the intended target. Incidental collision does not receive the Coup effect. No remaining projectile permutation was classified as a required gap; unsupported physical profiles still fail closed.
- The owner-approved mean-corrected lognormal siege-energy distribution is now durable in [R74 decisions](../encounters/encounters-consistency-decisions-r74.md): with relative standard deviation `r = 0.02`, `sigma_log² = ln(1+r²)`, `mu_log = ln(E_mean) - sigma_log²/2`, and `E = exp(mu_log + sigma_log·Z)`. This preserves the arithmetic mean and positive launch energy. The operative rules were rebuilt, the R74 summary updated, and a regression assertion checks the sampled formula. The earlier supposed distribution decision blocker is removed.
- Movement fixture paths that crossed an occupied Being were corrected to lawful routes. The R63 regression checks now compare exact native projectile collision positions rather than truncating them to two decimals. Native movement reconstruction retains Being `size_category` and exact Arena hex-center coordinates without relaxing occupancy rules.

Three rows remain PARTIAL for distinct reasons:

1. **Bull Rush — one genuine owner rule decision.** R61 says a resisted success forces the target forward and repeats the contest each second, but states no displacement amount or rate for that resisted success. The exact decision needed is: *What legal forward displacement amount/rate applies after each successful resisted Bull Rush contest and continuation, and is that displacement constrained by ordinary movement rate?* The implemented contest, Yield behavior, represented size/stability/shield modifiers and Charge continuation remain available. No Pull force model was borrowed or extended.
2. **Ready Object — general native feature gap.** Native `ReadyPreparationAction` supports weapon motions and adopted crossbow operations. R69 says another Object's preparation and timing come from applicable rules or referee adjudication; the native action does not yet accept and persist such an explicit adjudicated general-Object preparation with its use/Delay lifecycle. No generic preparation duration was invented.
3. **Search — Object/area capability gap.** The six-second target-free route currently resolves one authored accessible Being. R61 also permits searching reachable/examinable Objects or areas during the same attempt; no native Object/area candidate, discovery-DC resolution, and observer-owned evidence route exists. This is implementation work, not an owner decision.

No owner decision was identified for Shoot, Throw, Deflect or Coup de grace within the represented ordinary profiles. Future mounts, magical and custom material profiles, and other deferred extensions were not made mandatory.

## Consolidated owner playtest delivery

The [playtest README](../../workspace/projectile-playtest/README.md) contains the consolidated launch instructions, original seven archive scenarios, and current recipes for the closed Action clusters, including projectile, shield and movement interactions. Those seven original `.uarena` files remain regression inputs. The README records that ordinary generation does not guarantee close Grapple geometry.

**OWNER VERIFY:** the owner may perform the consolidated interactive walkthrough. This report does not claim an owner-led playtest or visual acceptance; the accepted Generate/Load controls were not reopened.

## Verification record

Focused verification recorded during this continuation:

- A 25-test native/Arena batch passed for Grapple/Trip, Overrun, Tower Shield, Shield Bash, Object strikes, Bow Coup, fresh-process Shoot and Tower missile collision (68.676 s).
- Two R74 siege tests passed for the mean-corrected energy sample and same-direction range adjustment/minimum-crew cycle (73.674 s).
- The generated Bow Coup plus thrown Coup fresh-process checks passed (2 tests, 5.325 s). The shipped Action-filter JavaScript harness plus generated Bow Coup integration passed (2 tests, 5.255 s).
- Focused cross-boundary native and generated-Arena groups described above passed. `python -m py_compile` passed for the changed Python modules, and `git diff --check` passed before commit.
- `tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles` could not bind localhost in this environment (`PermissionError: [Errno 1] Operation not permitted`). It is an environment limitation, not a product failure. Other generated HTTP/session checks passed; no unavailable browser control was requested or retried. The full test suite was not run.

The required final structural gate is `python tools/check_uact_delivery.py --report`. It checks the 65 IDs/status counts, current report and execution interval, retained bounded DONE scopes, sole ACTIVE program, archive hashes, and core persistence/R63 invariants. It supplements functional checks and does not certify gameplay acceptance.

## `TASKS.md` transitions

- U-ACT-FULL-003 remains the sole ACTIVE program, Phase 1, NOT YET ACCEPTED.
- U-ACT-039 retains its DONE (bounded) catalog scope; its summary now records the 62/3 matrix and this continuation's Action closures.
- The matrix and root summary both record **62 DONE (bounded), 3 PARTIAL, 0 OPEN, 0 BLOCKED**. No other stable Action status was reopened or changed.

## Publication audit and Git safety

The implementation commit used a separate `GIT_INDEX_FILE`, contained only the nine reviewed source/test paths, and passed `python tools/check_publication_safety.py --staged` with 9 files and 0 findings, plus cached whitespace checks. The normal shared index retained its pre-existing staged paths. No push occurred.

## Execution record

Code checkpoint at task entry: `d1092fad79a1023c5a351a1f3af8eeb42d8566b2`.
Engineering closeout commits: `b33113a23f6471547a0238c744d04e44376514e8`, `2f93dbe8e6b0e1cdb1a31629a0d9cdafff7d4232`, `16d93fb66a7819e24c2382145c00f4c1cc3b3402`, `5fa4b1071e61e1eb30bbeb832b5c6e4fe611fc7f`, `c973f6691a17a0afae067371a4609a62d045ad1f`

1. Start: `2026-11-29T13:47:45-03:00` | End: `2026-11-29T14:30:37-03:00` | Elapsed: `PT42M52S`
2. Start: `2026-11-29T14:53:44-03:00` | End: `2026-11-29T15:43:12-03:00` | Elapsed: `PT49M28S`

Summed active execution time: `PT1H32M20S`. Calendar span from the first Start to the last End: `PT1H55M27S`. The prior R74/R75 execution history is preserved in the [archived reconciliation history](archive/U-ACT-FULL-003-action-reconciliation-history-through-2026-11-29.md). This current report is an engineering checkpoint, not owner acceptance or authorization to begin Phase 2 or Phase 3.
