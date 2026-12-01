# U-ACT-FULL-003 physical archery — engineering report

## Problems first

- Revision 61 does not supply a canonical bow release/custody contract or an
  arrow flight/target-arrival contract. This work therefore adds no production
  Shoot behavior and does not establish Action Completeness.
- The native demo is an explicitly scenario-authored `experimental bow shot`:
  two-second preparation, explicit release height/direction, a z=0 scene
  endpoint, a configured bow energy tag, and an explicit
  `strength_compatible=true` fact for this Being/bow pair. These are not adopted
  defaults or a general Strength threshold.
- There is no observer-safe generated-Arena control for this experimental
  Action. The existing served Arena initializes with HTTP 409 because the
  supported `npcgen` package is absent. It was not installed and the
  independent NPC-generator repository was not accessed.
- Fresh-process `native_history.capture` initially rejected a targetless
  `shield_blocked` missile impact as foreign effect provenance. Inspection now
  accepts that adopted impact effect only when the persisted flight is
  explicitly missile-classified. The focused history/persistence group passes.

## Outcome and variant status

| Variant | Status | Evidence and boundary |
|---|---|---|
| Launcher/ammunition speed | **PASS** | Per-instance effective energy and the same native Arrow's pounds-to-kilograms mass produce `sqrt(2E/m)`. No Throw formula, fixed velocity, Strength-to-energy rule, or second efficiency factor is used. Invalid/missing profiles refuse. |
| Native experimental release and flight | **PASS (experimental)** | Exact native base `Action` (`experimental bow shot`) enters the normal ChoiceBook, common-snapshot evaluation, atomic Object release, native `ProjectileFlight`, and one-second boundary history. Arrow ID remains `archery/arrow`; speed is derived from its Longbow profile and configured Arrow mass. |
| Adopted tower interception | **PASS (represented missile)** | The actual two-second `ShieldEquipmentAction` plants a tower. The arrow crosses its continuous panel path, resolves at the next Encounter boundary, stops at the calculated panel contact, and applies ordinary size-5 durability. The projectile's collision time and position persist in native Save/Load. |
| Bows Table T=6 | **PASS (experimental constraint)** | A two-second scenario preparation is separate from the six-second minimum between releases. A second release four seconds later is refused; one six seconds after the first is accepted. No global loading time is inferred. |
| Persistence and same-process publication | **PASS (bounded)** | One clean interpreter saves before release; another restores, schedules and releases; a second clean interpreter restores in flight and continues through the tower outcome. IDs, Action outcome, speed, receipt-prefix, projectile history, RNG values and tower durability are checked. A publication-fault test proves rollback and identical retry. |
| Canonical Shoot at Being/Object | **BLOCKED** | No adopted release boundary, loaded-ammunition custody, aimed trajectory/target contract, general terminal facts, or ordinary hit/miss consequence. The demo has no Being target and is not a Shoot Action. |
| Observer-safe Arena Action | **BLOCKED (environment / control absent)** | No experimental archery selector was added. Existing Arena smoke remains unavailable because `npcgen` is missing; no UI PASS is claimed. |
| Moving-target nonretroactivity | **PARTIAL** | Experimental flight freezes launch direction and has no target ID, so it cannot home toward later coordinates. A targeted Being hit/miss route and its moving-target rule remain blocked with canonical Shoot. |
| General Object collision, Deflect, wind/drag, physical reach policy | **BLOCKED / deferred** | Only the adopted represented tower obstacle is applied. General Object consequences and Deflect's continuous awareness/Missing destination are not inferred. Ten bow range increments remain an adopted eligibility cap for production Shoot, separate from physical trajectory. |

## Reproducible behavior

Run from the repository root:

```text
PYTHONDONTWRITEBYTECODE=1 python -B examples/experimental_archery_native.py
```

Observed output:

```text
Fresh-process Save/Load: pre-release preparation continued to release; in-flight Save/Load continued to planted-tower interception.
boundary=2 arrow=archery/arrow state=carried
boundary=4 arrow=archery/arrow state=in_flight speed_m_s=38.337298 position_m=[0.0, 0.0, 1.2]
boundary=5 arrow=archery/arrow state=landed outcome=shield_blocked position_m=[0.9999999999999863, 0.0, 1.1965980572250001] tower_hp=55
```

The scene records 100 J on its individual Longbow and reads the unmodified
configured Arrow at 0.3 lb (`0.136077711 kg`), giving 38.337298 m/s. Release is
at nonzero Encounter time 4. The tower is anchored at x=1 m. Boundary 5 records
the same arrow at the exact continuous collision position. This endpoint and
launch setup are explicit properties of the fixture, not global terrain or aim
rules. A separate tested calculation uses 100 J / 0.090 kg (`47.140 m/s`,
ideal equal-height maximum range `222.222 m` at `g=10`); 180 J / 0.120 kg gives
54.772 m/s. These are reproducibility inputs, not calibration claims.

## Source and rules reconciliation

- Effective rules are controlled by `docs/encounters/README.md`, Revision 61
  plus later supplements. Revision 61's Bows Table has Long Bow `T=6`, `D=6`,
  `P`, 30 yd increments, and a maximum of ten increments. `Shoot` says timing
  is weapon timing and cross-refers to Archery; it does not specify arrow
  velocity, flight duration, release/custody, or terminal collision.
- `src/config/weapons.tsv` has Longbow `R=(6,6,P)`; no Shortbow row is
  configured despite the adopted table listing one. `src/config/objects.tsv`
  sets Arrow to 0.3 lb. No data row was changed.
- Throw-specific height, velocity, loading, and aiming were not reused as bow
  rules. Adopted `g=10 m/s²` is reused only for the explicit drag-free scene.
- The 2026-11-15 multi-shield rule remains prior-round perceptibility based;
  this Action does not expose a new observer allocation handle. The
  2026-11-18 tower supplement supplies the two-second plant, panel geometry,
  missile-stop, and size-5 durability rule used here.
- The user-approved physical-archery direction is a design direction, not
  adoption of scenario values. See the detailed **PROPOSAL / NOT ADOPTED**
  [calibration and rule delta](../design/U-ACT-FULL-003-physical-archery-calibration-and-rule-delta.md).

## Verification

Focused test command and result:

```text
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest tests.test_archery_physics tests.test_native_throw_arena.NativeThrowTests.test_represented_missiles_stop_at_first_tower_and_persist_damage tests.test_native_throw_arena.NativeThrowTests.test_release_failure_rolls_back_and_deterministic_retry_commits tests.test_checkpoint_reconstruction tests.test_action_settlement tests.test_throwing
PASS — 74 tests in 18.193 s.
```

This includes unit conversion, square-root scaling, profile refusal, T=6 vs
preparation, atomic release rollback/retry, native tower collision and
durability, checkpoint reconstruction, action settlement, Throw regressions,
two fresh Python continuations, Save equality after restore, receipt-prefix
preservation, and post-impact native-history capture.

Neighboring group command:

```text
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest tests.test_ballistic_contacts tests.test_spatial_geometry tests.test_native_throw_arena tests.test_arena_ready_weapon tests.test_action_choices
FAILED — 133 tests attempted: 103 passed; 30 errored in generated-Arena setup because `npcgen` is unavailable.
```

The Arena environment refusal was independently reproduced:

```text
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_tower_shield_plant_uses_http_route_and_shipped_facing_control
FAILED — 1 test; HTTP 409: `install the npcgen package before Arena initialization`.
```

No manual Chrome run or HTTP archery route is claimed. The repository's
existing tower and privacy controls were not changed. No external package was
installed.

## Register and archive reconciliation

- `TASKS.md` remains the sole current-state register. U-ACT-FULL-003 remains
  the only ACTIVE/PARTIAL program; U-ACT-017 remains BLOCKED for canonical
  Shoot. U-ACT-GATE-001 remains FUTURE/unpassed, U-NET-001 DEFERRED, and
  U-PER-003 separate VERIFY.
- `docs/reports/ACTIVE-PROGRESS.md` is a concise derived verified/gates/focus/
  blocker summary. The coverage matrix now distinguishes experimental native
  release from canonical Shoot and reflects the adopted tower-contact stop.
- The accepted contact-validation assignment was moved to
  `docs/assignments/archive/`. It was untracked before the move; its bytes are
  preserved, but it had no earlier Git history to retain. The assignment
  archive index links it. The current physical-archery assignment remains at
  top level pending coordinator acceptance.
- `docs/ideas/inbox/` is absent; no pending idea files were available. The
  user-supplied direction record remains preserved. No duplicate archive was
  found.

## Git and closeout

At start: branch `main`, HEAD
`871cd08f5fd94c698c297f797eabccd1f3bf0d11`, `origin/main`
`074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`; local main was ahead 32 commits.
No fetch, push, or history rewrite was performed for this assignment.

Pre-existing staged CAP assignment/report deletions and the U-THROW report
archive rename were preserved and excluded from scoped commits. Untracked
`docs/process/ENGINEERING-REVIEW-STANDARD.md`, the supplied active assignment,
and supplied direction record were preserved and excluded. The contact
assignment archive is an in-scope add because its supplied file was untracked.

Execution start time was not captured; do not estimate elapsed time. End time,
scoped commit IDs, staged-safety results, final branch/status and any remaining
untracked user files are appended after commits.

Implementation commit: `f8a4674` (`Add experimental native archery flight`).
Before it, the staged safety audit examined 19 indexed paths (including the
preserved pre-existing staged CAP/THROW changes), reported zero findings, and
passed. The scoped commit included only the 13 listed source/example/test paths;
no unrelated staged operation was committed.

Documentation/archive commit: `abfbe4d` (`Document experimental physical
archery slice`). Its staged audit examined 14 indexed paths, including the
still-preserved unrelated staged operations, with zero findings. The final
remaining staged-entry scan covered six pre-existing CAP/THROW operations and
passed with zero findings; these remain staged and untouched. `git diff
--check` passes. At this closeout the branch is `main`, the report's parent
HEAD is `abfbe4d8b7ab739e17732178de393dbd3d29a841`, `origin/main` remains
`074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`, and no push or history rewrite was
performed. The supplied active assignment, direction record, and unrelated
engineering review file remain untracked and byte-preserved. The archived
contact-validation assignment is committed at its one archive path.

Final execution end: `2026-11-20T07:42:02Z`. Start was not captured at execution
start; elapsed time cannot be computed and is not estimated. The final report
closeout is a separate small local commit after the implementation and
documentation commits above.

## Where we stand

There is now a runnable, energy-derived native bow/arrow release and trajectory
with adopted tower interception, atomic custody, and fresh-process continuation.
Canonical Shoot, Being target outcomes, and observer-safe Arena controls remain
outside this result; current adopted rules stay authoritative pending an
explicit rules adoption.
