# U-ACT-FULL-003 Phase 3 — consolidated engineering report

**Termination status: COMPLETE.** Engineering work for the assigned Phase 3 final closure is complete. U-ACT-FULL-003 remains the sole ACTIVE program and is **NOT YET ACCEPTED**; the 65 canonical Actions remain DONE within their bounded scopes. The owner playtest boundary is **OWNER VERIFY**. No Action scope or Phase 2 decision was reopened. No unresolved rule decision blocks this closure.

**Action matrix totals:** **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. These accepted bounded Action statuses are separate from the Phase 3 requirements matrix.

## Assignment and current state

Repository root: the repository root; branch: `main`; entry HEAD: `f28be670f4880eaca85302c72ba03f4f88051569`. Active assignment: `docs/assignments/U-ACT-FULL-003-phase3-final-engineering-closure.md`. Coordinator/owner-authored originals are retained verbatim; the tactical-controls assignment is 60 lines with SHA-256 `edabd0274d14340470ac4ad3351f4170e2bdbd49d083d563986a1f0d8600930f`. Permanent provenance language is present in the repository-root operating contract and development process. The previous report's claim that this assignment was absent remains unexplained by available evidence; it was not reconstructed.

Revision 77's accepted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation remains authoritative and was not reopened.

## Findings and disposition

- The recovered interrupted regression was `Ran 2655 tests`, with **55 failures and 38 errors**. Its raw output is `uact-phase3-requirements-full-suite.log` in local temporary artifacts. Every reported case was reconciled by shared cause; the final full-source run below is green.
- The interrupted failures clustered around (1) 21 fixtures that still assumed the pre-PT-004 inactive-on-load Arena or used bounded Run/Spot checkpoints after the Encounter had become active; (2) 13 tests that directly mutated native participant, position, target, or awareness state outside a committed receipt; (3) eight subprocess/import setup failures from relative `PYTHONPATH`/missing `npcgen` in changed working directories; (4) six real Save reconstruction failures where attack-associated movement did not rebind to the restored native Action identity; and (5) the remaining 45 superseded assertions or harness assumptions. These included the former PT-030 geometryless-Object refusal, pre-PT-004 activation/Spot expectations, old Run/Draw/status labels and source-string assertions, old Delay parameters, old availability results, invalid direct-state fixtures, and a JavaScript harness that lacked shipped-DOM selector/parent semantics. Fixtures and assertions now use adopted behavior and valid transaction paths; the native movement-plan reconstruction defect and strict DOM harness were corrected. No failure was hidden by a skip or timeout.
- The first complete current-source run then exposed one real Object designation defect: clearing an Object's observer label incorrectly followed the Being no-op path. The reset is now entity-specific: blank Object labels restore its native observed name, while blank Being labels remain no-ops. Its focused regression and the final full suite pass.
- The reported 64-action persistence “stall” is CPU-bound history/snapshot reconstruction, not a deadlock or I/O wait. The previously measured large-history save and fresh-process load/resave were 4.938 s and 18.820 s; the 64-resolution resume case completed in about 5m24s in the monitored run and passed again in the final full suite. No arbitrary timeout or history truncation was introduced. The full suite itself completed in 3,481.491 s.
- The reported `src/location.py:57` IndentationError does not reproduce in the current checkout: `python -m compileall -q src examples tests` succeeds. The legacy `Location.to_lat_long`, `from_lat_long`, and `to_ne` methods explicitly raise `NotImplementedError`, and no source/example/test call site invokes those methods. Their absent conversion behavior is outside the Encounter closure; the current source is syntactically valid and was not discarded.
- The PT-030 and PT-057 questions are resolved by adopted R81 decisions. Ordinary Being movement may pass through non-Being Object reference hexes; Being, terrain, environmental, Grip, and independently modeled physical restrictions remain. The Grapple opposed check receives no Strategy allocation effect and retains the adopted `3d6 + Improved Grapple + better Strength/Dexterity bonus + situational modifiers`. There is no remaining owner decision for this assignment. General resolution-on-demand Object geometry and clearance is a separate future objective, U-IDEA-054; NPC Generator work is excluded.

## Consolidated owner playtest delivery

The current delivered archive was loaded through a freshly launched production HTTP server and its shipped Arena session. At time zero, **11/65** Actions are actionable: Delay, Run, Dodge, Swing at Being, Thrust at Being, Listen, Search, Drop, Move, Change Facing, and Change Posture. The complete 65-entry production snapshot contains the current reason for every unavailable Action at [scenario-00-action-availability-current.json](scenario-00-action-availability-current.json). Those reasons identify the actual missing target, equipment, skill, custody, posture, reach, or physical representation prerequisites. Target-free Search and Listen and the held-Dagger Drop selection are available without inspecting or naming a target.

The integrated production-route test exercises the reported scenario through the shipped JavaScript: incomplete drafts do not submit; target selection supplies native parameters; Undo restores the draft; invalid replacement preserves the active Action; Set leaves time at zero and refreshes the title to `in 4s (t=4)`; Commit advances through the native boundary. On the explicit fixed-destination branch the attack resolves `not_facing` without damage. On the separate target-tracked branch the player's facing changes natively from heading 5 to 6, the same observed Being identity is retained, and Swing resolves at t=4 as `normal` with committed damage. No hit or RNG outcome is forced. Observer-owned history records the target's movement/stopping and later condition change; no hidden objective facts are supplied to the player projection.

## Action closures and adopted decisions

Phase 1 and Phase 2 remain accepted. All 65 Action IDs remain DONE (bounded). R81/R82 adopt the native north-zero clockwise heading convention, the bounded ordinary non-Being Object movement passability rule, and no Strategy allocation effect on the Grapple opposed check. All PT-001–PT-057 criteria are dispositioned in the [atomic acceptance matrix](U-ACT-FULL-003-phase3-requirements-closure-matrix.md). General resolution-on-demand Object geometry and clearance is retained separately as future U-IDEA-054. No Phase 2 reassessment or new Action scope was initiated.

## Verification record

- Full final integration command, run from `tests/` with absolute repository-root-derived `src`, `examples`, and `tests` entries plus the caller-supplied read-only `NPCGEN_PATH`: `python -u -m unittest discover -v` — **2,660 tests passed, zero failures, zero errors, 3,481.491 seconds**. Complete raw output: `uact-phase3-final-full-regression-final.log` in local temporary artifacts.
- Final-source focused delivery verification: **4 tests passed**. It uses a freshly launched production server and verifies all 17 current-format scenario files through HTTP Load, immediate Save, second Load and second Save; both Saves are byte-identical to the source archive, with saved time at zero, all 65 Action IDs, Run/Search/Listen available, and no pending Action programs. Raw output: `uact-phase3-final-focused-delivery.log` in local temporary artifacts. The same permanent delivery regression also passes within the 2,660-test run.
- `python -m compileall -q src examples tests` and `git diff --check` pass. The full test run includes current-format schema rejection, deterministic fresh-process continuation, observer privacy, all four Object-strike variants, physical Throw and projectile identity, heading/facing, Action availability, native movement, Save reconstruction, and shipped JavaScript.
- The subprocess regression setup now derives the read-only NPC Generator import path from `NPCGEN_PATH` instead of embedding a machine-specific temporary directory. Four representative fresh-process persistence tests across Arena, Ready, Wrest and native persistence passed after this portability correction.
- The permanent `python tools/check_uact_delivery.py --report` structural gate passes. It checks the 65 stable Action IDs/statuses, timing record, accepted bounded scopes, original archive hashes, and core persistence/R63 invariants.
- Seven original projectile playtest archives remain protected and byte-identical. Current scenario files were regenerated after the final implementation fingerprint change. Historical artifacts remain unchanged.
- Automated native, HTTP, deterministic-persistence, and shipped-JavaScript/DOM harness evidence is engineering verification. No interactive browser visual inspection or human pointer/playtest walkthrough is claimed; those are the requested owner boundary only.

## Execution record

**Termination outcome: COMPLETE.** No independently executable engineering criterion remains. The only outstanding work is the explicitly human owner browser/pointer/playtest and acceptance step. No Phase 3 acceptance is claimed.

Start: `2026-12-03T18:01:22-03:00` | End: `2026-12-03T22:06:22-03:00` | Elapsed: `PT4H5M0S`.

Code checkpoint at task entry: `f28be670f4880eaca85302c72ba03f4f88051569`

Engineering closeout commits: `9b99e1e62ac8db5ca9889b00e5830ada7db10f1c`, `dc8bedf245afb0fbf1270c4ea5e105c24a0945eb`, `2cb484e7c4be973c614dfdb5c39464cf3ee482c2`
