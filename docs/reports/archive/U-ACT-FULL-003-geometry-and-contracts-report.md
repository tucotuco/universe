# U-ACT-FULL-003 geometry and contracts — engineering report

## Problems first

- The accepted high-level Shoot, Deflect/Missing and Object-contact directions still do not adopt the operative values or terminal outcomes. No production Shoot, full Deflect, generic Object damage/collision, or resolved continuous Missing destination was introduced. See the review-ready but explicitly **NOT ADOPTED** [mechanics proposal](../design/U-ACT-FULL-003-mechanics-adoption-proposal.md).
- The geometry slice is intentionally bounded: exact ballistic contact is implemented for explicitly placed stationary global-axis AABBs and the existing oriented zero-thickness panel. Ballistic spheres, other geometry subclasses, moving placements, contact normals, damage, physical winner selection and collision settlement are unsupported. Callers must establish that supplied placement was stationary over the entire flight; the pure API cannot prove history from a current Object.
- The current native Throw flight has no contact consequence from this query. It is evidence only. Tower cover remains on its pre-existing adopted shield-resolution path; the query does not replace it.
- No effective Encounter rule revision was amended. `docs/ideas/inbox/` is absent; only the processed biota idea file was present under `docs/ideas/`.

## Implemented behavior

Added `src/spatial/ballistic_contacts.py`. `query_ballistic_contacts()` accepts an immutable native `ProjectileFlight` and a tuple of explicit `BallisticObjectPlacement` values. AABB contact is partitioned at analytic horizontal face times and exact quadratic vertical face roots; intervals classify boundary grazing and entry/exit without time-step sampling. Existing `OrientedPanel.ballistic_intersection_time()` supplies exact panel-surface time. Results contain source Action/projectile identity, Object ID, absolute time interval, world entry/exit positions. Contacts sort by `(entry_time, object_id, exit_time)`; same-time identity order is for stable reporting only and makes no physical precedence claim. Unsupported shapes raise `NotImplementedError`; malformed/duplicate placements refuse.

The test builds an actual native lawful Throw from the shared example, advances the Encounter through release and landing, creates explicit world Objects, and queries a box hit plus a distant miss. It checks result repeatability, state/flight/RNG/receipt-count nonmutation, same-time panel records and conservative sphere refusal. Native Save/Load round-trips the existing flight and geometry; the derived query gives identical records after restore. The query is not wired to Arena responses, so there is no new player-facing Object-ID surface. Existing tower combat behavior was regression-tested unchanged.

## Variant status

| Variant | Status | Evidence / remaining condition |
|---|---|---|
| Native generic Object Throw preparation/release/flight | PARTIAL | Existing adopted weight/timing and native transaction remain; see [U-ACT-FULL-003 continuation report](U-ACT-FULL-003-continuation-report.md). |
| Pure ballistic contact: explicit stationary AABB | PASS (bounded) | Analytic continuous entry/exit, native flight, identity, deterministic result and Save/Load equivalence; no combat consequences. |
| Pure ballistic contact: existing oriented panel | PASS (bounded) | Exact surface query and simultaneous report ordering; no physical winner claim. |
| Ballistic Sphere / unknown shape | BLOCKED / safely refused | Exact quartic/other supported solver not supplied; no approximation. |
| Moving Object contact | BLOCKED / safely refused by contract | This API requires caller-proven stationary placement over the flight interval; no retroactive use of current placement. |
| Tower shield protection/cover | PASS (existing bounded special case) | Existing native Throw/tower tests run; special-case interception path unchanged. |
| Generic Object-target Throw, durability and incidental obstacle outcome | PARTIAL | Requires adopted target eligibility, damage and terminal/custody rules. |
| Shoot | BLOCKED | No adopted launcher/ammo flight profile, release boundary or custody facts. |
| Deflect / physical Missing destination | BLOCKED | No adopted continuous displacement mapping and continuous observer evidence contract. |
| Observer privacy | PASS (no new surface) | Query is a private pure spatial module; no Arena response/catalog path changed. |
| Native persistence | PASS (derived query) | No schema or persistent fact changed; same contacts after ordinary Save/Load tested. |

## Verification

Repository: `~/Projects/universe`. Focused command:

```text
PYTHONDONTWRITEBYTECODE=1 python -m unittest tests.test_ballistic_contacts tests.test_spatial_geometry tests.test_native_throw_arena
PASS — 37 tests, 40.094 s (native Throw, tower/shield and fresh-process persistence regressions included)
python -m py_compile src/spatial/ballistic_contacts.py tests/test_ballistic_contacts.py
PASS
git diff --check -- [edited Python and documentation paths]
PASS
```

No full-suite or manual-browser claim is made. No serialization code changed; the added ordinary native Save/Load round-trip checks that existing saved flight/geometry inputs derive equivalent contact output.

## Register and archival reconciliation

- `TASKS.md` remains the sole task/idea register. U-ACT-FULL-003 stays ACTIVE/PARTIAL, Shoot and Deflect blocked, Throw partial, and U-ACT-GATE-001 FUTURE/unpassed. The derived progress report now records this bounded geometry evidence and remaining adoption gates.
- Archived the completed superseded `docs/assignments/U-ACT-FULL-003-CONTINUE.md` as `docs/assignments/archive/U-ACT-FULL-003-CONTINUE.md`, retaining its bytes and history. Maintained assignment README, archive index, and current task link were updated. The top level is intended to contain only `README.md` and the current geometry-and-contracts assignment.
- The earlier staged U-CAP deletions and U-THROW report archive operation, unrelated untracked engineering standard, and user-supplied approved-direction file are outside this change and must remain preserved. No saves were moved or committed. No push or history rewrite.
- Initial checkout was branch `main`, HEAD `817b2fdbeb73c6279ed1d147c92cf30c57157921`, `origin/main` `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. Local main was ahead 26 commits before this phase. Final commit SHA and exact status are recorded in the final closeout below.

## Where we stand

The user-approved directions now have a reusable exact geometry-evidence foundation for represented stationary box/panel placements, while existing native Throw/tower outcomes and privacy remain unchanged. Recommend review and explicit adoption or correction of the three complete contracts in the proposal. Until then, keep Shoot, Deflect, physically resolved Missing and generic Object collision consequences fail-closed. U-ACT-FULL-003 remains ACTIVE/PARTIAL.

## Final local closeout

Commits created locally: `7a7be6d` (pure contact implementation/tests), `fd34a57` (assignment, proposal, register, report and references), and this report/archival closeout commit (parent `fd34a57`). At report drafting, HEAD was `fd34a57387045ce683b2dd96852adc68808598e9`; remote `origin/main` remains `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`; no push occurred. The checkout remains on `main`; the final closeout adds one commit to the pre-existing 26-commit ahead range. The top-level assignment listing contains exactly `README.md` and `U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md`.

Pre-existing staged U-CAP-002/U-CAP-003 deletions and U-THROW report archival remain staged and excluded from these commits. The unrelated untracked `docs/process/ENGINEERING-REVIEW-STANDARD.md` remains untouched. The completed continuation's source deletion is included with this archival closeout commit so that its already-committed archive copy is a tracked move in final history. No other changes remain in this assignment's working paths.
