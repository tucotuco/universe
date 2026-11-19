# U-ACT-FULL-003 contact validation — engineering report

## Problems first

- The previous geometry-and-contracts report correctly recorded its bounded 37-test run and Save/Load evidence, but it did not test nonzero Encounter release times. Its time-zero route could not expose that box face roots were elapsed seconds while the clipping interval was absolute time. A focused release-at-14 test confirmed the defect; the roots now shift by `flight.release_time` before clipping.
- The earlier record field `projectile_id` incorrectly contained `source_action_id`. Contact evidence now preserves both identities: the caller supplies the native projectile Object ID, and the flight contributes its source Action ID.
- Position history is now checked at every whole-second boundary from `floor(release_time)` through `ceil(impact_time)`. Moving or incomplete placement history refuses. Native persistence does not retain geometry-replacement history; the native path has no geometry-changing Action, and callers must not mutate the authored immutable shape outside committed Encounter work. This remains an explicit limitation.
- Rules still do not authorize general Object-hit/collision consequences, Shoot, or full Deflect. No combat-resolution or Arena response behavior was enabled. Proposed numbers and outcomes remain **NOT ADOPTED**.
- The coordinator-review companion was absent from the checkout at start; a new non-authoritative review aid records source observations and points to the adoption proposal. `docs/ideas/inbox/` did not exist at start or closeout; no pending idea files were found. The one existing processed idea remains in place.

## Implemented and demonstrated

`src/spatial/ballistic_contacts.py` now computes continuous ballistic intervals against explicit stationary global-axis `AxisAlignedBox` volumes and contact times against the existing zero-thickness `OrientedPanel`. The native adapter validates identity and committed position coverage before producing query placements; a forged placement without its certificate is rejected. Horizontal slab crossings and vertical quadratic face roots are evaluated in binary64, and elapsed root times are translated to absolute Encounter time before interval clipping. Boundary membership uses a documented `1e-9 m` binary64 tolerance; adjacent intervals within `1e-10 s` are merged. These tolerances describe numerical handling, not symbolic exactness. Contacts contain the projectile Object ID, source Action ID, contacted Object ID, absolute entry/exit times and the positions from native `flight.position_at()` at each endpoint. Stable ID ordering at equal times is reporting-only.

The test fixture uses the actual native Throw action. It advances an otherwise quiescent Encounter to t=10, schedules the four-second Throw, releases at t=14, and places a 0.2 m explicit box around the path at t=14.3. It proves interval endpoints lie on the represented trajectory, the path is outside that box at the flight midpoint, a distant box misses, and the same query reproduces in an independent Python process after ordinary native Save/Load. It also tests a start-inside volume, boundary-grazing contact, later contacts, simultaneous ties, sphere refusal, a moving Object-history refusal and purity (state, flight, RNG, HP/current records and interval history unchanged).

The native planted-tower regression still resolves protection through the existing shield path. It additionally compares `_first_tower_shield_path_intersection()` with the pure panel query and checks the same tower ID and contact time. Query results are not fed into combat settlement. The existing served Throw test continues to verify opaque handles and that responses omit private Being/Object IDs.

## Variant status

| Variant | Status | Evidence / remaining condition |
|---|---|---|
| Continuous AABB query | PASS (bounded) | Native Throw released at t=14; narrow box contact around t=14.3; entry/exit and Cartesian points checked. |
| Continuous panel query | PASS (bounded) | Query contact agrees with existing exact `OrientedPanel.ballistic_intersection_time`; native tower winner/ProtectionEffect unchanged. |
| Stable identity and tie ordering | PASS (geometry evidence) | Projectile Object ID and source Action ID separately preserved; same-time records sorted by Object ID without choosing collision winner. |
| Stationary history validation | PASS (position only) | Native committed boundary history must cover the complete flight; moving, missing, uncommitted and decoy Object cases refuse. Geometry-change history itself is not recorded. |
| Pure query and fresh-process equivalence | PASS | Existing native Save/Load of the lawful Throw and explicit placed Objects; independent Python process recomputes identical records. |
| Sphere ballistic / unsupported shapes | BLOCKED / refused | No analytic ballistic sphere solver added. |
| General Object attack/collision, Shoot and Deflect | BLOCKED/PARTIAL | Operative outcome rules are absent; code and Arena behavior remain unchanged. |
| Observer privacy | PASS (regression) | Existing served opaque-handle Throw test passes; contact identity remains an internal geometry result. |
| Atomic rollback | PASS (regression) | Native Throw publication rollback route re-run; geometry query itself makes no publication. |

## Verification

Repository: `~/Projects/universe`. Final focused command:

```text
PYTHONDONTWRITEBYTECODE=1 python -m unittest tests.test_ballistic_contacts tests.test_spatial_geometry tests.test_native_throw_arena tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_action_program_declares_targeted_throw_by_opaque_handles
FAIL — 41 tests attempted; served test blocked at initial generate request with HTTP 409
"install the npcgen package before Arena initialization"; native/spatial/contact tests passed in 57.500 s before that failure.
PYTHONDONTWRITEBYTECODE=1 python -m unittest tests.test_ballistic_contacts tests.test_spatial_geometry tests.test_native_throw_arena
PASS — 40 tests in 57.742 s.
PYTHONDONTWRITEBYTECODE=1 python -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_action_program_declares_targeted_throw_by_opaque_handles
FAIL — 1 test; same HTTP 409 dependency refusal (0.003 s).
python -m py_compile src/spatial/ballistic_contacts.py tests/test_ballistic_contacts.py tests/test_native_throw_arena.py
PASS
git diff --check
PASS
```

The passing group includes the nonzero-time/fresh-process contact tests, spatial primitives and full native Throw/tower/shield/rollback/fresh-process group. The served privacy route could not initialize because the required `npcgen` package is absent; no dependency was installed and no independent repository was accessed. Source inspection confirms `query_ballistic_contacts` is imported only by its tests and the native tower regression, not by Arena response code. No full HTTP-inclusive suite or manual browser walkthrough is claimed.

## Proposal and task reconciliation

The existing [`U-ACT-FULL-003-geometry-and-contracts-report.md`](U-ACT-FULL-003-geometry-and-contracts-report.md) remains valid for its stated routes; this report adds targeted verification that it lacked and does not relabel its tests as newly run. [`U-ACT-FULL-003-mechanics-adoption-proposal.md`](../design/U-ACT-FULL-003-mechanics-adoption-proposal.md) now separates the adopted six-second bow `T` between shots from proposed loading/preparation, uses one configured Longbow/Arrow pair and labels 40 m/s an estimate, specifies continuous Deflect awareness plus a continuing gravity path, and distinguishes target attacks from incidental Object contact. The new [`coordinator review aid`](../design/U-ACT-FULL-003-coordinator-review-2026-11-19.md) is explicitly non-authoritative.

`TASKS.md` before and after remains: U-ACT-FULL-003 ACTIVE/PARTIAL, U-ACT-017 Shoot BLOCKED, U-ACT-022 Throw PARTIAL, U-ACT-029 Deflect BLOCKED, U-ACT-GATE-001 FUTURE/unpassed, U-NET-001 DEFERRED and U-PER-003 separate UI VERIFY. No status was promoted because geometric evidence does not adopt combat effects. The completed geometry-and-contracts assignment was archived once; top-level `docs/assignments/` contains only `README.md` and this active contact-validation assignment. No idea inbox was present at either required check.

## Git and execution closeout

At start: branch `main`, HEAD `a219f73a637671703ed2ab71cd3245c51945ecc8`, `origin/main` `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. The checkout was ahead 29 commits. Pre-staged CAP deletions and U-THROW archive operation, plus unrelated `docs/process/ENGINEERING-REVIEW-STANDARD.md`, were preserved and excluded. The supplied active assignment was reviewed and retained byte-for-byte as untracked user data; it is not part of the commit. No private saves were moved or committed. Final scoped staged audits and commit SHAs are recorded below after closeout. No push/history rewrite.

The development process requires an ISO execution interval. Exact start time was not captured when work began; record that omission rather than estimate. The actual closeout end time and commit SHAs are appended below; elapsed duration cannot be computed without a verified start.

## Where we stand

The time-zero blind spot is corrected and a native, identity-preserving geometric-evidence route is verified at a nonzero Encounter time and across fresh-process Save/Load. Current operative rules still leave Shoot, Deflect's continuous awareness/destination, generic Object attacks and collision terminal effects unresolved. Recommend coordinator review of the compact decision table and proposal; keep those variants fail-closed pending explicit adoption.

## Final closeout details

Start time: not captured at execution start. End time: `2026-11-19T16:56:52Z`. Active elapsed duration: cannot be computed because start is unavailable. Assignment archive, companion review note, adoption proposal and current task link are included in the documentation commit. `docs/ideas/inbox/` was checked again before final `TASKS.md` commit and remained absent.

Scoped commits: `e22c8d854e898a265431c77aa9992c90cf298da3` (solver and native tests); `ff1fdbfdc0bb06c08f922d49eabd688acaa2c6bd` (archive, proposal/review note, task/progress and report); final report closeout commit has parent `ff1fdbfdc0bb06c08f922d49eabd688acaa2c6bd`. Staged publication-safety audits passed with zero findings for the implementation stage (11 indexed paths, including unrelated preserved staged entries) and documentation stage (15 indexed paths). Final pre-closeout HEAD was `ff1fdbfdc0bb06c08f922d49eabd688acaa2c6bd` on `main`; `origin/main` remains `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`, local main is ahead 31 commits. No push occurred.

Final `git status -sb` retains only the pre-existing staged U-CAP deletions and U-THROW archive operation plus untracked supplied `U-ACT-FULL-003-CONTACT-VALIDATION.md` and unrelated `ENGINEERING-REVIEW-STANDARD.md`. The supplied assignment remains byte-for-byte untracked. Top-level assignments contain exactly `README.md` and `U-ACT-FULL-003-CONTACT-VALIDATION.md`.
