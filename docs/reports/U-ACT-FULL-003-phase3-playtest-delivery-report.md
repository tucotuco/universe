# U-ACT-FULL-003 — consolidated Phase 3 engineering report

**Disposition: COMPLETE for this assigned engineering increment; return to OWNER VERIFY.** The U-ACT-FULL-003 program remains ACTIVE and NOT YET ACCEPTED, with **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. Owner review remains pending.

## Assignment and current state

Phase 1 remains accepted at R77, Phase 2 at R78, and all 65 canonical Actions remain DONE within their accepted bounded scopes. This increment restores native-backed scenario 00 Action availability and implements adopted R79 Delay behavior. Owner visual/gameplay verification remains pending.

## Action closures and adopted decisions

The owner’s original scenario 00 failure was reproduced before correction: Swing at Being and Thrust at Being rendered disabled and gray with an Unavailable label while a held Dagger and a perceived opposing Being existed. The action-only filter also failed to represent that a lawful target/weapon combination was available. The catalog treated an empty current target selection as if no lawful configuration existed, instead of preflighting the observer’s currently observed opposing Beings and their held weapon configurations. This conflated Action availability with completion of one declaration.

Native availability now enumerates current observer evidence, checks each opposing Being’s held weapon options through the existing native preflight, and marks each attack available when a lawful combination exists. It preserves resolution-time reach and path checks. Exactly one target/weapon configuration is selected independently for Swing and Thrust. With multiple candidates, the Action remains available and the fresh popup leaves each target selector blank until the owner chooses. No target or weapon is fabricated when none is lawfully available.

The integrated Set failure case exposed a second defect in the shared native Action-program path: it accepted `weapon_handle` as a selector but ignored it during melee preflight, silently substituting the default weapon. The native composition now resolves an explicitly selected weapon only through its current observer-owned handle and validates it with the same melee preflight as the direct route. The shipped Set test now submits an invalid weapon handle and confirms the request is refused, the popup draft remains open, and the previous committed Action and time remain unchanged. A valid Dagger replacement then succeeds atomically.

The earlier incomplete Swing draft could reach Set/Commit without both required selectors. The shipped composer now stops an incomplete melee/Object-strike draft before submission and leaves it available for correction. This check is limited to declaration completeness; native preflight remains authoritative for legality.

## Consolidated owner playtest delivery

The evidence below comes from loading the actual delivered `00-free-play-baseline.uarena` through a production HTTP handler and running the shipped page JavaScript in JavaScriptCore with a strict parent/child DOM harness. This is automated rendered-interface evidence, not a final real-browser or visual walkthrough.

| Acceptance criterion | Observed result |
|---|---|
| Load final scenario 00 | Active Encounter at `t=0`; `action_programs` is empty; no action is initiated by Load. |
| Open player Being | First section is `I. Actions`; default “Show only currently actionable Actions” checkbox is checked. |
| Swing at Being | DOM button text `swing at being`; enabled, class `available`; no duration suffix or standalone status/Target label. |
| Thrust at Being | DOM button text `thrust at being`; enabled, class `available`; no duration suffix or standalone status/Target label. |
| Unique target and weapon | Each attack has a distinct target selector with `Tobe (Arena) · Elf · present` selected, plus a distinct weapon/grip selector with `Dagger · one-handed · 4s` selected. |
| Available-only filter | `11 / 65 actionable`; all 11 shown controls have native available status. Unchecking shows 65; checking again returns to 11. The actionable IDs are `delay`, `run`, `dodge`, `swing-at-being`, `thrust-at-being`, `listen`, `search`, `drop`, `move`, `change-facing`, and `change-posture`. The 54 others remain unavailable for their recorded current reasons in the [observer-projected 65-entry snapshot](scenario-00-action-availability-current.json). |
| All Action controls | The DOM assertion checks all 65 controls, including the three relocated controls, for visible Available/Unavailable/Target labels and button timing suffixes; none are present. CSS source sets Action buttons to weight `700`, available green `#176438`, and unavailable gray `#737b86`. Computed browser styles were not measured. |
| Delay | Exact button text `Delay`; exact caption `Defer completion of the current Action or initiation of a new Action by one second.` No allocation/mode selector, numeric control, or timing suffix. |
| Set Swing | Shipped Set calls the live native Action-program route and is accepted. The committed projection identifies target Tobe (Arena), shows `in 4s (t=4)`, and leaves Encounter time at 0. The separately selected lawful movement destination remains. |
| Undo | Undo after staging another draft sends no request and preserves the committed Action. |
| Advance | Four ordinary one-second advances resolve the scheduled melee at `t=4`; movement does not overlap the occupied target hex. The observed outcome was `not_facing`, not a forced hit. A separate explicit movement-away case resolved `out_of_reach` at the same boundary. |
| Replacement | There is no Replace toggle. A malformed selected weapon is rejected by native preflight; the old Delay Action, time, and replacement availability remain. A valid Dagger Swing replaces it in one native transaction. |
| Parameter and target negatives | A fresh multiple-target view has two candidates, leaves both attack targets unselected, keeps both buttons available, and stores different Swing and Thrust target choices independently. With no current observed target evidence, Swing is disabled with one empty selector option and no hidden target identity. A separate Drop route removes the held Dagger; subsequent Swing is unavailable because no held weapon configuration is lawful. An incomplete Swing draft is not submitted and remains open. |
| Repeated rendering | Repeated popup renders and successive observed-state projections pass strict parent/child assertions; all selectors, row placement, filter counts, and current Being content are rebuilt without stale target or identity content. |
| Delay and Save/Load | Focused scheduler verification covers no-current-Action waiting, rejection of stale allocation/mode payloads without mutation, repeated deferral, retention of a prior `defense=3` Being allocation and the same running Action identity, and deterministic current-format Save/Load continuation. Momentum-dependent and spellcasting restrictions remain. |

The initial browser failure was reproduced in the owner’s earlier Chrome workflow before the correction. No final interactive browser session or visual assessment was performed for this increment; those remain **OWNER VERIFY**.

## Adopted rules and delivery

R79 is recorded in [the adopted decision](../encounters/encounters-consistency-decisions-r79.md), linked from the Encounter authority, and regenerated into the consolidated operative rules. The accepted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation remains in the operative package. Delay now defers a current completion or new initiation by one ordinary second; it creates no defensive allocation, bonus, pool, mode, or additional Action. Existing allocations and deferred Action identity, duration, reservations and resources are preserved. The prior Delay pool question is closed. Existing unpausable activity restrictions remain.

All 17 current-format starts were regenerated through production HTTP Generate/Save after the final source change. The final package was checked on a newly launched production server by the permanent HTTP Load/Save/Load regression. Scenario 00 has 11 actionable controls; scenario 01 retains its ground-equipment profile. The seven original historical projectile archives are unchanged.

## Verification record

- Focused shipped-interface/production-route bundle: **9 tests passed**. It covers scenario 00 rendered controls, unique/multiple/no-target cases, target-free availability, filter behavior, incomplete drafts, invalid and successful replacement, Set/Undo/Commit, movement plus melee progression, Drop, and Delay refusal/deferral/persistence.
- Permanent scenario-delivery regression: **1 test passed; 17/17 scenarios loaded and round-tripped through a fresh production HTTP server** at `t=0`, with all 65 Action entries retained.
- `python tools/check_uact_delivery.py --report`: **PASS**; 65 Action IDs match, 65 DONE / 0 PARTIAL / 0 OPEN / 0 BLOCKED, accepted bounded-scope guards, report timing, sole active program, R63/history invariants, and all seven original archive hashes.
- Python compilation, shipped Node harness syntax, and `git diff --check`: **PASS**.
- No full suite was run. The change was confined to Arena availability/composition and R79 Delay; the affected production-route, shipped-JavaScript, scheduler/persistence, and fresh-package checks were run.
- No owner rule decision remains for this increment. Previously recorded Phase 3 findings and the known Follow-reach/geometry limits remain unchanged.

## Execution record

Termination status: **COMPLETE** for the assigned implementation, scenario delivery, focused acceptance verification, and reporting. Owner review remains pending at **OWNER VERIFY**. No push or Phase 2/Phase 3 scope change occurred.

Earlier execution starts recorded in the continuation checkpoint were `2026-12-02T06:47:09-03:00` and `2026-12-02T07:34:39-03:00`; the corresponding end timestamps were not preserved, so their elapsed durations and the assignment-wide active-time sum cannot be established. This closeout interval: Start: `2026-12-02T11:04:47-03:00` | End: `2026-12-02T11:39:37-03:00` | Elapsed: `PT0H34M50S`.

Code checkpoint at task entry: `9a50ea2218ce68e2e2bf5e8770582e51924e4b97`.

Entry branch: `main`, upstream `origin/main`, ahead 362 at inspection; the scoped engineering commit is local and no push occurred. The worktree had pre-existing staged, unstaged, and untracked changes; unrelated paths were preserved. No push was attempted. Engineering closeout commits: `646e44bcdcd75261e81f41ee9331755019f75066`
