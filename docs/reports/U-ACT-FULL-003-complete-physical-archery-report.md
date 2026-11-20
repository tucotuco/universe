# U-ACT-FULL-003 complete physical archery — engineering report

## Problems first

**The complete assignment acceptance is not met.** U-ACT-FULL-003 remains the sole `ACTIVE/PARTIAL` program; this is a material native Shoot implementation and integration result, not a claim that every promised archery path is finished or adopted.

- A miss is recorded at the aimed target plane as `miss_unresolved`; it does not continue through arbitrary represented geometry to a real terminal surface. A collision with other ordinary Objects is not queried as a universal earliest contact.
- Being collision uses the candidate 0.35 m-radius vertical cylinder from base to represented height. Posture and anatomy do not change it. It is an explicit rough proxy, not the requested anthropometric body-volume implementation.
- Incidental box-object contact stops the same missile without Object damage. A complete adopted Object attack/durability rule is not inferred.
- Repeating crossbows do not yet own a six-bolt magazine/reload Action. Crossbow spanning has no separate persistent equipment state. Ballista crew/emplacement operation is not implemented; the row currently proves profile-based release only.
- Native Save/Load has fresh-process continuation after release and during flight. Arena Save/Load has same-process in-flight restore and matching continuation through terminal contact. Fresh-process Arena Save at pending release, in flight, and after impact, and injected Shoot-publication rollback/RNG retry are still acceptance gates.
- A generated Arena loopback HTTP route is tested with a controlled native bow/ammunition fixture. No Chrome visual walkthrough is claimed. The candidate physical rules remain pending coordinator adoption under the repository's adoption process.

## Accomplishments

The native `ShootAction` is registered in the transactional Action, Choice, scheduler, common-snapshot, observer proposal, persistence, and atomic settlement paths. It names one held launcher and one carried missile Object, validates the pairing and actual Object mass, uses realized launcher energy (or the profile estimate), freezes the perceived target and release state, and transfers the *same Object ID* into native projectile flight. A normal action-program entry exposes compatible launcher/ammunition pairs by observer-owned handles. Shoot can now progress a session-owned flight after the preparation Action ends.

A ten-row candidate catalogue is shared by validation and evaluation. All ten R61 launcher names have a native mapped weapon definition, at least one compatible native ammunition Object, a reference energy, a supported mass envelope, first-shot preparation, between-release interval, increment, damage, penetration and usability/mechanism predicate. Existing `Arrow (ea.)` and existing hand-bolt definitions were preserved; new mass-specific ammunition rows were added. Save readers retain an existing Object's saved mass instead of rebuilding it from the candidate catalogue.

The candidate preserves R61 damage, penetration, increments and `T`, while treating increments as attack-difficulty bands rather than a ten-increment physics ceiling. Launch speed is computed as `sqrt(2E/m)` after the single pounds-to-kilograms conversion. Strategy timing reduces first preparation by the engine's timing adjustment with a one-second floor. R61 `T` is still checked between releases, separately from preparation. A focused test checks a refused early second shot, the exact legal interval, and a timing allocation.

## Ten-row executable profile matrix

The focused native catalogue test instantiates every row, selects its listed compatible missile and observes the shared native release. This verifies a real profile and ammo pairing; it does **not** mean that every row has full spanning, reload, crew, terminal-contact or combat coverage.

| R61 launcher | Compatible runtime ammunition | First preparation / R61 `T` | Native profile release | Outstanding row-specific operation |
|---|---|---:|---|---|
| Short bow | Arrow (light), Arrow (war) | 2 s / 6 s | PASS | None beyond shared gates |
| Pellet bow | Pellet (stone), Pellet (lead) | 2 s / 6 s | PASS | Drag remains unmodeled |
| Long bow | Arrow (light), Arrow (war) | 2 s / 6 s | PASS | None beyond shared gates |
| Composite short bow | Arrow (light), Arrow (war) | 2 s / 6 s | PASS | Candidate minimum Strength and damage modifier require review |
| Composite long bow | Arrow (light), Arrow (war) | 2 s / 6 s | PASS | Candidate minimum Strength and damage modifier require review |
| Hand crossbow | Bolt, hand crossbow (light) | 3 s / 7 s | PASS | Separate spanning state absent |
| Light crossbow | Bolt, light crossbow | 4 s / 8 s | PASS | Separate spanning state absent |
| Heavy crossbow | Bolt, heavy crossbow | 5 s / 9 s | PASS | Mechanical spanning state absent |
| Repeating crossbow | Bolt, repeating crossbow | 2 s / 2 s | PASS | Six-bolt magazine and R61 30 s cartridge reload absent |
| Ballista | Bolt, ballista; Dart, ballista | 6 s / 18 s | PASS | Crew, emplacement and operating group absent |

`docs/encounters/archery-physical-profiles-candidate-2026-11-20.md` contains the candidate before/after table, units, mass ranges, estimates, confidence and provenance. It is not an adopted replacement for Revision 61. The R61 weapon names/definitions already existed in `weapons.tsv`, so this change adds no duplicate launcher rows. New distinct ammunition rows are in `objects.tsv`.

## Reproduction and observed outcomes

From the repository root, using the checked-in environment:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B examples/physical_archery_end_to_end.py
```

Observed native demo transcript (Encounter boundary 3 is release):

```text
hit: weapon=Longbow ... outcome=hit status=landed target_hp=4
miss: weapon=Longbow ... outcome=miss status=miss_unresolved target_hp=10
moving-avoidance: weapon=Longbow ... outcome=miss status=miss_unresolved target_hp=10
tower-intercept: weapon=Longbow ... outcome=shield_blocked status=landed target_hp=10 panel_contact=(1.0, 0.0, 1.2788360403511538)
box-object-contact: weapon=Longbow ... outcome=object_contact status=landed target_hp=5
profile comparison: Longbow/80g arrow=53.619 m/s; Pelletbow/35g pellet=33.806 m/s
Known limitation: miss custody is unresolved after target-plane contact; no terminal surface was fabricated.
```

These are live Encounter outcomes with stable projectile identities, not a mocked collision. `tests.test_canonical_shoot` also runs the same demo as a subprocess, releases all ten profile rows, confirms compatibility refusal, compares speeds, saves a released flight and compares fresh-process continuation with same-process continuation. The tower case reuses the adopted continuous panel collision and durability settlement.

The new Arena integration test starts a real loopback `ThreadingHTTPServer` with the generated Arena handler. With `.venv` and `PYTHONPATH=src:examples`, it calls Generate, Run, Advance, Inspect, submits a one-component Shoot Action program, advances through release, verifies only an opaque projectile handle is returned, saves/restores the Arena mid-flight, compares same-process continuations through a terminal outcome, and reloads a terminal Arena Save. The bow/ammunition are explicitly installed as a test fixture on the generated native Being; the independent NPC generator is not modified. This proves the HTTP/session endpoints and shipped page composer source, not a manual browser click-through.

## Physical calibration and rule authority

- Revision 61 remains the effective adopted rule source for D, PT, `T`, increments and the named weapon rows. This implementation changes no Throw equation.
- The numeric transferred energies, new reference masses, first-preparation periods, Strength thresholds, launch elevations/aim points, 0.35 m Being collision cylinder and range-DC interpretation are **candidate conventions**, not historical measurements and not yet adopted Encounter rules.
- Candidate sources: [Mary Rose Trust, longbows and arrows](https://maryrose.org/discover/collections/the-weaponry-of-the-mary-rose/longbows-and-arrows/) documents varied bow/arrow evidence; [The Met, *A Deadly Art*](https://resources.metmuseum.org/resources/metpublications/pdf/A_Deadly_Art_European_Crossbows_1250_1850.pdf) documents crossbow bolt variation and specimen masses; [Musée de l'Archerie et du Valois, repeating crossbow](https://www.musee-archerie-valois.fr/en/2021/10/01/repeating-crossbow/) documents magazine/lever mechanism. These sources do not substantiate the per-row energy constants; the table labels those constants low-confidence design estimates.
- The model is drag-free with `g=10 m/s²`; ideal range is not presented as measured or effective historical range. Pellet/arrow drag and missile material effects remain outside the current implementation.
- Legacy `Arrow (ea.)` stays at 0.3 lb. New arrows, pellets, bolts and ballista darts have distinct Object definitions. Existing serialized masses are preserved.

## Verification

All times below are wall-clock durations emitted by the test commands. Tests ran under the repository `.venv`; default system Python lacks `npcgen`, while the supported `.venv` generation route succeeds with `PYTHONPATH=src:examples`.

| Command | Result |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_canonical_shoot tests.test_archery_physics tests.test_native_throw_arena tests.test_action_settlement tests.test_checkpoint_reconstruction` | PASS — 91 tests, 64.266 s |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_generated_arena_browser` | PASS — 81 tests, 149.571 s |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_canonical_shoot tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_actual_shipped_javascript_runs_fresh_authored_draw_scenario tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_passive_refresh_accepts_supported_spherical_geometry` | PASS — 12 tests, 28.195 s |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles` | PASS — 1 loopback HTTP/Save-Load test, 10.746 s (including terminal Save reload) |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B examples/physical_archery_end_to_end.py` | PASS — hit, miss, moving-target avoidance, tower interception, box contact and two-speed comparison |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m py_compile src/arena_browser_session.py src/action.py src/action_evaluation.py src/action_settlement.py src/activities.py src/archery_catalog.py src/checkpoint_fields.py src/checkpoint_inventory.py src/interval_staging.py src/native_graph_snapshot.py src/observer_proposals.py src/scheduling.py src/throwing.py src/transactional_progression.py examples/arena_web.py examples/physical_archery_end_to_end.py tests/test_canonical_shoot.py tests/test_generated_arena_browser.py` | PASS |
| `git diff --check` | PASS |

The browser suite's former failing geometry test assumed `Sphere` was unsupported even though the geometry engine accepts it; it was corrected to verify successful spherical-geometry passive refresh. The shipped Draw JS check expected the words “awaiting two seconds”; the interface now states the pending Draw boundary in that form and its fresh JavaScriptCore test passes. No full repository suite was run.

### Acceptance matrix

| Gate | Result and evidence |
|---|---|
| Catalogue | PARTIAL: 10/10 profile release mappings and typed ammo pass; candidate calibration/provenance exists. No adopted replacement table yet. |
| Physics | PARTIAL: mass/energy speeds and two pairings pass; aiming is frozen; range increments adjust DC with no ten-increment reach cap. Drag and full cylinder/path collision are absent. |
| Real Shoot | PARTIAL: scheduled, atomic same-ID release and candidate first prep/T enforcement pass. Magazine reload, spanning state and Shoot rollback fault injection remain. |
| Combat/contact | PARTIAL: Being hit/miss, moving avoidance, native damage/protection and tower stop pass. Miss terminal travel and complete Object damage/interception are absent. |
| Multiple weapons | PARTIAL: ten profiles release; Longbow demo, Shortbow fixture, Pelletbow speed, crossbow/repeating row smoke pass. Full crossbow/repeater/Ballista operations are not proven. |
| Controls | PARTIAL: generated Arena endpoint exercised over loopback HTTP with opaque handles and fixture equipment. No Chrome/browser walkthrough or user-equipment authoring flow is demonstrated. |
| Persistence | PARTIAL: native fresh-process released-flight continuation and same-process Arena in-flight/terminal restore match. Native pending-before-release/after-impact and fresh-process Arena stages remain. |
| Usability | PARTIAL: one-command headless demo works; generated HTTP Shoot path works. Served visual Arena walkthrough and complete operation paths remain. |
| Regression | PASS for the exact focused groups above; no full-repository suite run. |

## `TASKS.md` reconciliation

- U-ACT-FULL-003: ACTIVE/PARTIAL before → ACTIVE/PARTIAL after, accurately reflecting the implemented shared Shoot route and remaining milestone acceptance work.
- U-ACT-017 Shoot: BLOCKED (canonical Action contract) before → PARTIAL after, based on the new native and loopback HTTP evidence. It is not DONE.
- U-ACT-GATE-001: FUTURE/unpassed before → unchanged. U-NET-001 remains DEFERRED and U-PER-003 remains separate manual-browser VERIFY.
- No new task IDs or idea inbox items were added. The `docs/ideas/inbox/` directory is absent. `TASKS.md` remains the sole register; Active Progress is the concise derived view. At closeout the local branch is `main`, the local `origin/main` ref remains `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`, and `main` is 41 commits ahead after this final report update. No push occurred. Final worktree status contains only the originally staged U-CAP/THROW changes and the originally supplied untracked assignment/design/process documents; no implementation or report file is left uncommitted.
- The previously accepted physical-archery slice assignment is archived once at `docs/assignments/archive/U-ACT-FULL-003-PHYSICAL-ARCHERY.md`; the current complete assignment remains at the top level with `README.md`.

## Git, safety and publication

- Start state was branch `main`, HEAD `3ba14fe0ecd9e3aa24c50de00702e37b24062078`, with `origin/main` verified at `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. The checkout also contained pre-staged U-CAP/THROW archive changes and user-provided untracked assignment/design/process files. Those independent stages and untracked user documents were preserved and excluded from implementation commits.
- Local archival source/rename commits: `4c49eb6` (record completed predecessor assignment) and `def4ebb` (archive the accepted physical-archery slice). No push, rebase, reset or history rewrite occurred.
- Implementation commit: `292d42a` (`Implement canonical native physical Shoot profiles`). Documentation/archive commit: `b8dc76c` (`Record physical Shoot verification and remaining gates`). Final audit/interval metadata is recorded in the latest scoped report commit on `main`. The isolated staged-content audits passed: source 19/0, docs 7/0, and final report follow-up 1/0 files/findings. Main-index scans before the source/docs commits passed 10/0 and 9/0; the final main-index report-stage scan passed 7/0. The original U-CAP/THROW staged changes remain staged and excluded from both commits. No remote publication is authorized or performed.

## Where we stand

U-ACT-FULL-003 remains ACTIVE/PARTIAL and U-ACT-GATE-001 remains unpassed. The best next acceptance proof is a fresh-process Arena Shoot save/continue at pending release, in flight, and after collision, plus failure-injected rollback and a real browser walkthrough. Closing the remaining miss/Object geometry and repeating-magazine/spanning gaps will still be required before this assignment can be accepted.

## Execution intervals

- Start: 2026-11-20T09:02:56Z
- End: 2026-11-20T10:06:12Z
- Elapsed: PT1H3M16S
