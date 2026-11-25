# U-ACT-FULL-003 physical projectile revision — engineering report

**Status: NOT YET ACCEPTED.** The current checkout implements and tests release dispersion and selected physical-flight calculations, but it does not deliver the full playable projectile system required by the assignment. No push or history rewrite occurred. There are no unresolved owner-rule decisions or external blockers; the remaining gates are engineering work, so this report records a progress checkpoint, not assignment completion.

## Progress toward the overarching Universe objective

A reproducible physical launch path now replaces legacy d20/d8 projectile resolution in the implemented Shoot and Throw release variants. Fixed world-space aim stays distinct from observer-evidence-backed tracked aim; an actual sampled 3-D velocity defines the flight. A replaceable collision-profile registry and one-dimensional momentum/energy solver encode the approved provisional estimates. This is a useful native foundation, but combat outcomes are not yet a coherent sequence of physical contacts, defenses, post-impact motion and user-directed Deflect. R72 is adopted; the overall U-ACT-FULL-003 objective remains ACTIVE/PARTIAL.

## Problems first

1. **No native Deflect Action exists.** The code has isolated short-flight and spherical-cap helpers, but no one-second preparation, continuous awareness/reach eligibility, single native roll, subsecond interception, outgoing native flight, direction widget, observer-safe receipt or persistence. The assignment's DEF-01–08 core is therefore unsupported as a playable capability.
2. **Collision mathematics is not integrated into impact settlement.** `resolve_collision_1d` passes standalone reference and invariant tests, but native impact still uses the existing represented arrival path. There is no complete ordered contact chain, no same-ID passage/rebound continuation, no `embedded_in` state transition/inherited motion, and no terminal custody or aggregate destroyed-object handling. A single-contact result is not a full physical combat system.
3. **Shield and Being damage are not yet reconciled with continued physical flight.** Existing shield/durability/armor routes and tower-panel geometry remain bounded, but the new solver is not applied to supported carried-shield profiles, and continued flight after a shield episode cannot be truthfully represented end to end.
4. **The served browser path is incomplete.** Actual browser control generated the physical Shortbow scenario and opened the shooter inspector. I could not complete a user-level Shoot-and-impact sequence or exercise the required Deflect control because that control is absent. This is a browser acceptance gap, not a rule blocker.
5. **The approved estimates remain provisional.** No claim of empirical material calibration is made. Throw's 1° dispersion is a separate estimate, not the adopted Shoot calibration.

The acceptance criteria come from the user's approved assignment and owner decisions, because the full objective matters to playable, deterministic projectile combat. The old R62 implementation note saying native Throw was absent is historical evidence only; R72 explicitly records that prior implementation-status notes do not constrain current rules or establish current capability.

## Implemented and verified in this checkout

- Native Shoot applies Rayleigh angular magnitude `σ = 0.43° × 2^(−M/4)` with d100 quantile and independent uniform heading, keeps uncapped 3-D angular error, and derives flight from the resulting velocity. Nominal aim is solved before optional untrained Bow underdraw; the d100 half-normal draw reduction is capped at 10%.
- Native Throw follows the physical trajectory path with a separately labeled 1° estimated Rayleigh profile. Its current effective accuracy input and sampled receipt are checked at settlement.
- Physical missile release and represented flight no longer rely on d20 hit, natural 1/20, d8 miss displacement, or target Defense Level to determine contact. Existing melee paths are not changed by the physical missile branch.
- Existing observer-private in-flight evidence, shield allocation, tower-panel geometry, Being/Object geometry and armor/HP consequences remain available in their bounded routes. A failed native publication/impact path is transactionally checked in existing regressions.
- `src/projectile_physics.py` version 1 contains explicit, provisional collision profiles, mass conversion, a 1-D incoming-axis solver, d100 Rayleigh/underdraw functions, short-flight Deflect penalty, spherical-cap sampling and sensitivity-profile helpers. No fallback material profile is selected implicitly.
- R72 and its runtime-registry parity table are included in the current consolidated rules. The Shoot/Throw/Deflect rows of `docs/encounters/action-implementation-coverage.md`, `TASKS.md`, and `docs/reports/ACTIVE-PROGRESS.md` now reflect R72 and the actual remaining gates.
- Local browser: generated the shipped `physical-archery-shortbow` Arena and inspected the Being's observer-visible panel. No complete shot was committed in the browser, and no Deflect widget exists. This is **actual browser inspection**, not a full manual acceptance pass.

## Acceptance matrix

`PASS` means the assignment's user-visible native/Arena criterion is demonstrated, not merely that a helper works.

| Gate | Result | Evidence / remaining gap |
|---|---|---|
| ACC-01 | PARTIAL | d100 and σ scaling helper tests; full lawful M modifier matrix and skill 0–20 allocation sweep are not demonstrated. |
| ACC-02 | PARTIAL | d100 endpoints/uncapped direction are tested; no complete release-to-impact endpoint suite proving no automatic hit/fumble. |
| ACC-03 | PARTIAL | Half-normal d100 and cap tested; complete frozen-aim versus impact comparison is not established across native persistence. |
| ACC-04 | PARTIAL | Fixed/tracked release path exists; exact doorway-versus-moving-target/incidental comparison is missing. |
| ACC-05 | PARTIAL | Authored feature/Being envelope routes exist; apple/small-feature/incidental Being contact matrix is incomplete. |
| ACC-06 | PARTIAL | Misses can continue through represented flights; later distinct collision and custody are not resolved as a general chain. |
| DEF-01–08 | UNSUPPORTED | Helpers only; native readied Deflect, timing, reach, awareness, success margin, outgoing control and Arena direction UI are absent. |
| SHD-01–03 | PARTIAL | Existing shield, Block, tower and durability routes have bounded regressions; the complete R72 Active Block/durability and concurrent shield matrix is not demonstrated. |
| SHD-04 | UNSUPPORTED | No supported-profile carried-shield impact followed by truthful same-ID post-impact flight. |
| COL-01–03 | PARTIAL | Standalone 80 g / 115 J reference fixtures calculate expected passage, embed and rebound values; no native relationship/flight integration. |
| COL-04–07 | PARTIAL | Unit tests cover restitution, free momentum, anchored reaction and boundary behavior; chronological world contact/application is absent. |
| COL-08–09 | UNSUPPORTED | No sequential second impact, embedded-parent motion or destroyed aggregate Object lifecycle. |
| COL-10 | PARTIAL | Helpers reject invalid pairs and registry has no generic fallback; end-to-end unsupported-contact diagnostics are incomplete. |
| COL-11 | PARTIAL | Sensitivity profiles are tested as changed inputs; the complete outcome sensitivity matrix is not. |
| TIME-01 | UNSUPPORTED | No unified same-second movement/Deflect/Block/multiple-contact chronology. |
| SAVE-01 | UNSUPPORTED | Existing flight Save/Load does not cover Deflected, embedded, traversed and destroyed aggregate states. |
| SAVE-02 | PARTIAL | Existing release/impact rollback tests remain; no injected failure across Deflect or profile-integrated continuation. |
| ARENA-01 | PARTIAL | Browser generated the selected physical Bow scenario and opened actor inspection; there is no Deflect control or completed Shoot/Throw/Shield/Save acceptance sequence. |
| REG-01 | PARTIAL | Focused launcher/canonical, Throw and projectile suites ran; this report does not certify the broader melee, all launcher, browser and persistence matrix together. |
| DOC-01 | PASS | R72 README/operative rules, adopted supplement, registry parity and TASKS status were reconciled; report records limits and provisional data. |

## Rule delta and adoption state

R72 is the current adopted source. Compared with legacy projectile resolution it removes d20-vs-Defense hit, natural-one/twenty projectile outcomes, d8 miss displacement, projectile Defense-Level avoidance, abstract projectile Dodge/Parry, and first-contact-stop interpretation. It keeps ordinary melee rolls unchanged. Physical Dodge means actual movement. Deflect is an adopted prepared Action with one roll and margin-limited direction; it is not implemented. Carried-shield interception remains probabilistic; Block's old −4 to a projectile attack roll is inapplicable and Block adds no additional shield HP cost. R71 Bow Nock/Shoot cadence and crossbow/hand rules remain controlling.

The 0.43° Shoot baseline is adopted. Untrained Bow underdraw is the supplied provisional estimate. Throw's `1.0°` dispersion remains an explicitly estimated separate profile. R72 includes exact registry parity for restitution `.50/.65/.40/.30/.10/.15/.75` and the explicit penetration pairs `4/80 J`, `10/100 J`, `15/160 J`, `130/400 J`, with geometry/support conditions. They remain provisional trial inputs; HP/hardness is not joules. No unrelated candidate archery tables were adopted.

## Commands and verification

| Command | Result |
|---|---|
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_projectile_physics -v` | 11 tests passed, including exact R72 profile-table/runtime parity (0.005 s). |
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_native_throw_arena tests.test_projectile_physics -v` | 31 tests passed (39.813 s). |
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_canonical_shoot -v` | 28 tests passed (151.226 s). |
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_npc_encounter_arena_web -v` | 4 tests passed (4.992 s). |
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest tests.test_generated_arena_browser -v` | 84 tests passed (214.148 s), including fresh-process and shipped-JavaScript HTTP regressions. |
| `python -B docs/encounters/tools/build_operative_rules.py` | Generated operative R72 from 17 adopted sources; registry-parity assertions passed. |
| `git diff --check` | PASS on the reviewed worktree diff before documentation commit. |
| `python tools/check_publication_safety.py --staged` | Code/test commit `b1548b6` staged audit: 3 files, 0 findings, PASS. Documentation audit is pending; no push authorized. |

A mistakenly guessed test module invocation (`tests.test_arena_web`, `tests.test_arena_browser_session`) returned `ModuleNotFoundError`; the actual files are `test_npc_encounter_arena_web.py` and `test_generated_arena_browser.py`, which were then invoked. This does not represent a product test failure.

## Persistence, identity, sensitivity and browser evidence

Existing native checkpoints retain release flight identity and receipt-backed observer evidence, with prior fresh-process and rollback checks in the affected suites. This report does **not** extend that evidence to embedding, continuation after profile-driven passage/rebound, Deflect RNG/state or terminal Object custody. Standalone solver fixtures preserve contact-axis momentum for free pairs, record anchored support reaction, and enforce nonnegative energy loss; profile sensitivity construction does not itself verify every resulting native outcome. No fragment Objects are created by the helper.

The browser was controlled through the actual served local Arena. It generated the shortbow scenario with an integer root seed and exposed only the player's visible inspection data. The shooter Action list showed fixed-location Shoot, but the full control/commit path was not successfully completed. The complete generated-Arena JavaScript/HTTP suite passed (84 tests); that harness is not a manual user walkthrough. Human verification of the full browser acceptance remains **MANUAL VERIFY** after missing UI and native behavior are implemented.

## Task register, Git and report interval

- Stable IDs retained; U-ACT-FULL-003 remains the sole ACTIVE program. U-ACT-017 Shoot and U-ACT-022 Throw are PARTIAL under R72; U-ACT-029 Deflect is OPEN, not BLOCKED. No new task ID was needed. The ideas inbox was empty on initial inspection; it will be checked again before the final TASKS commit.
- Branch: `main`. Implementation commits already present: `590ef62 Add provisional projectile physics profiles`, `2a4d413 Apply physical projectile dispersion to native flights`, and `b1548b6 Align projectile tests with adopted physical outcomes`, and `da96962 Adopt R72 physical projectile rules and report status`. The standard index contained unrelated staged CAP deletions/archive rename and stale staged deletions for paths committed through an isolated audited index. Those unrelated staged operations remain preserved. Further local commits will use scoped paths; no push/history rewrite.
- Start: `2026-11-25T00:48:57-03:00`.
- End and elapsed: to be captured immediately before closeout.
- The idea inbox was empty at both initial and pre-`TASKS.md`-commit inspections. No intake mapping or pending exception exists.
- End: `2026-11-25T02:03:45-03:00`; elapsed: `PT1H14M48S` (captured immediately before final documentation review/commit).
- Final documentation commit staged audit: 8 files, 0 findings, PASS. No push was authorized. Existing unrelated staged CAP deletions/archive rename and user untracked files were preserved; final status is verified after commit.
