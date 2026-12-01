# U-ACT-FULL-003 archery completion — engineering report

## Problems first

**The assigned complete-system acceptance is not met.** U-ACT-FULL-003 remains the sole ACTIVE program and U-ACT-017 remains PARTIAL. This execution adds a tested continuous ballistic contact query for stationary spheres and reconciles status records; it does not deliver a complete playable archery system. The geometry query is intentionally pure and is not yet connected to collision settlement.

- Misses still stop being advanced at the intended target plane and are recorded `miss_unresolved`; no reproducible physical miss displacement or represented terminal contact is resolved.
- Being targeting still uses the candidate point/height and fixed-radius approximation; native anthropometric collision volumes, posture-aware collision, and continuous target contact are not implemented.
- Object contact is still limited to the prior box-target path and does not apply adopted Strike-an-Object hardness/HP/save or a proposed missile durability result. Incidental-object precedence and ties are not integrated.
- Hand/light/heavy crossbow persistent span state, repeating crossbow's six distinct bolts and 30-second reload, and a usable crew-operated Ballista emplacement are absent. Profile release tests do not prove those mechanisms.
- Arena exposes opaque-handle Shoot selection through tested HTTP/session code when equipment is already held/carried. There is no supported user-facing archery scenario/loadout that supplies it. The existing HTTP test injects its equipment fixture; it is not a Chrome walkthrough.
- Native fresh-process released-flight continuation is covered. Arena Save/Load evidence remains same-process; pending-before-release, in-flight and terminal fresh-process equivalence plus Shoot-specific rollback/fault-injection are incomplete.
- Candidate energy and other proposed rules remain pending coordinator review/adoption. They are not historical measurements or effective adopted rules.

No external dependency or missing user decision prevented this execution; the above are unfinished engineering acceptance gates. No full repository suite or interactive Chrome walkthrough was run.

## Accomplishments

`src/spatial/ballistic_contacts.py` now supports a continuous ballistic path against a stationary `Sphere` in addition to the existing axis-aligned box and oriented panel. The sphere/path distance equation is quartic. A deterministic derivative-partition and bisection root isolator finds crossing intervals and retains tangent roots without arbitrary time-step sampling. Existing native history certification still requires the participating Object to be present, explicitly shaped and stationary for every committed boundary spanning the flight. The query reports geometry only: it does not decide collision priority, damage, custody, or publication.

The focused test now verifies entry/exit positions against an explicit stationary sphere and a tangent polynomial root. The test suite continues to exercise native-history certification, rejection of moving Objects, panel contacts, repeatability and fresh-process Save/Load equivalence.

The superseded untracked predecessor assignment was moved intact to `docs/assignments/archive/U-ACT-FULL-003-COMPLETE-PHYSICAL-ARCHERY.md`. SHA-256 before and after the move is `d42b964013e2cf01c2aaa143f74cf8372d683cbc09eafba8be43de81ca6c111f`. The top-level assignment directory now contains `README.md` and the active `U-ACT-FULL-003-ARCHERY-COMPLETION.md`; the user-supplied untracked design/process documents elsewhere in the repository were left untouched.

## Ten-row capability matrix

`Profile release` means the native candidate row and one compatible ammunition Object reached shared release in the catalogue test. It does **not** mean the launcher is operationally complete. `Arena` means an opaque-handle HTTP/session selector can submit Shoot when the player already has a held launcher and carried ammunition. No row currently meets all assigned usability, reload, contact, Arena and persistence gates.

| R61 launcher | Pair/release evidence | Span, reload or crew operation | Damage, contact and terminal result | Arena UI and persistence |
| --- | --- | --- | --- | --- |
| Short bow | Candidate Arrow pair; profile release covered | No nock/ammunition custody Action | Shared Being hit/hit-roll miss tests; misses unresolved | Selector requires pre-equipped kit; native released-flight fresh process, Arena same-process only |
| Pellet bow | Candidate stone/lead pellet; profile release covered | No pellet readying operation | No aerodynamic drag; shared miss/contact limitations | Same shared Arena/persistence limits |
| Long bow | Candidate Arrow pair; profile release covered | No nock/ammunition custody Action | Hit/miss and moving-target avoidance exercised; misses unresolved | Loopback Shoot fixture uses Longbow; no user-facing equipment scenario or browser walkthrough |
| Composite short bow | Candidate Arrow pair; profile release covered | No nock/ammunition custody Action | Profile damage/penetration retained; full collision gates open | Same shared Arena/persistence limits |
| Composite long bow | Candidate Arrow pair; profile release covered | No nock/ammunition custody Action | Profile damage/penetration retained; full collision gates open | Same shared Arena/persistence limits |
| Hand crossbow | Candidate light bolt; profile release covered | No persistent manual spanning or ready-state check | Can bypass unimplemented span mechanism; shared contact gaps | Same shared Arena/persistence limits |
| Light crossbow | Candidate light bolt; profile release covered | No persistent span state | Can bypass unimplemented span mechanism; shared contact gaps | Same shared Arena/persistence limits |
| Heavy crossbow | Candidate heavy bolt; profile release covered | No persistent mechanical span state | Can bypass unimplemented span mechanism; shared contact gaps | Same shared Arena/persistence limits |
| Repeating crossbow | Candidate repeating bolt; profile release covered | No six-bolt, distinct-identity magazine or 30-second reload | Depletion/reload sequence absent; shared contact gaps | Same shared Arena/persistence limits |
| Ballista | Candidate bolt/dart; profile release covered | No mounted emplacement, crew readiness or crew-operated route | A profile row can release, but no complete Ballista operation/contact contract | Same shared Arena/persistence limits |

Across rows, the current native path transfers the same ammunition Object ID into flight, uses `v = sqrt(2E/m)` with one pounds-to-kilograms conversion, and applies R61 damage/penetration and `T` in the candidate. The previously demonstrated shared routes include Being hit/miss, moving-target avoidance, tower-panel interception, box Object contact without durability damage, and native Save/Load. The profile values remain candidate estimates.

## Proposed rule/table status and provenance

The executable table remains `docs/encounters/archery-physical-profiles-candidate-2026-11-20.md`; this execution makes no new Encounter adoption. It retains Revision 61 launcher names, `T`, damage, penetration and accuracy increments, while proposing energy/mass-derived flight and increment-based hit difficulty without the former ten-increment physical ceiling. Candidate estimates include first preparation, compatibility/mass ranges and Strength constraints. Values are bounded game-design estimates with mostly low confidence; museum sources establish specimen/mechanism context but do not measure the table's per-row transferred energy. The candidate report documents provenance and limitations. Drag remains absent, so range is not presented as historical effective range.

The U-ACT-FULL-003 user-approved design direction permits a physically grounded proposed implementation but does not adopt particular energy, mass, preparation, Strength, miss-distance, crew or durability norms. The R61 `Missing` d8 is adopted, but its distance-to-continuous-displacement mapping remains unspecified. No ground plane is assumed. The 2026-11-18 tower-shield supplement remains effective and its existing panel path is preserved. No Throw equation or accepted persistence architecture was changed.

## Verification and reproduction

Commands ran under the checkout `.venv`, with `PYTHONPATH=src:examples` where Arena/NPC generation needs the independent `npcgen` package.

| Command | Result |
| --- | --- |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_ballistic_contacts` | PASS — 6 tests, 23.035 s |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_canonical_shoot tests.test_archery_physics tests.test_native_throw_arena tests.test_action_settlement tests.test_checkpoint_reconstruction` | PASS — 91 tests, 69.708 s |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles` | PASS — 1 loopback HTTP/session test, 12.386 s; no browser claim |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B examples/physical_archery_end_to_end.py` | PASS for its bounded scenarios: hit, target-plane unresolved miss, moving-target unresolved miss, tower intercept, box Object contact, and Longbow/Pelletbow speed comparison |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m py_compile src/spatial/ballistic_contacts.py tests/test_ballistic_contacts.py` | PASS |
| `git diff --check` | PASS |

The focused contact command initially failed due to a missing `Sphere` import, then exposed a test assertion that selected the tangent test's wrong Object center; both were corrected. The committed six-test run passed. The broader 91-test run and loopback test passed against the prior code state; they were not rerun after the isolated sphere-query change. No full repository suite was run.

The headless demo command is a reproduction of the bounded result, not the one-command complete-system demonstration required by the assignment. It does not exercise magazine depletion/reload, crossbow spanning, terminal misses, incidental obstruction, ordinary-shield settlement, or fresh-process Arena stages. The served Arena smoke is the exact loopback test above; a real Generate → equip → fire → advance → Save → fresh-process Load UI journey remains unverified and currently lacks a supported archery equipment scenario.

## `TASKS.md` and progress reconciliation

- `U-ACT-FULL-003`: ACTIVE/PARTIAL before → ACTIVE/PARTIAL after.
- `U-ACT-017 Shoot`: PARTIAL before → PARTIAL after; its entry now distinguishes the verified native/HTTP route and pure sphere query from unimplemented settlement/mechanism gates.
- `TASKS.md`'s top snapshot had stale text saying canonical Shoot and Arena controls were blocked; it now records the live partial implementation.
- `docs/reports/ACTIVE-PROGRESS.md` remains a concise derived view and records verified results, acceptance gates, focus and that the remaining blocker is engineering work, not an external dependency.
- No new ideas or task IDs were added. `docs/ideas/inbox/` is absent.

## Git, preservation and publication

- Start state verified: branch `main`, HEAD `80207d0db885f7f4eff8d012ad5824735f86207b`, local `origin/main` ref `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. `git ls-remote origin refs/heads/main` confirmed live remote `main` still at that hash. Before the final report closeout commit, local `main` was 44 commits ahead and zero behind; that scoped report commit brings it to 45 ahead. The work remains unpublished. No push, fetch, reset, clean, rebase or history rewrite was performed.
- Scoped local commits: `5e3a983` archives the completed predecessor assignment; `35e58b9` adds continuous ballistic sphere contact querying and its focused tests. Before each commit `python tools/check_publication_safety.py --staged` passed; the archive audit scanned 7 staged paths with 0 findings and the implementation audit scanned 8 staged paths with 0 findings (the index also held the unrelated pre-existing user stages).
- Existing staged U-CAP deletions and U-THROW archival rename remain staged and untouched. Untracked supplied design/process files and the active assignment remain unmodified. `.venv`, saves, `legacy/`, backups, and the independent `npc-generator` repository were not modified or published.
- The archived predecessor bytes were verified by the checksum above. Only the explicitly assigned archival destination was added.

## Where we stand

U-ACT-FULL-003 remains ACTIVE/PARTIAL. The sphere contact calculation is verified as a pure geometry query, while its use in physical outcomes remains unimplemented. The next acceptance outcome is a shared earliest-contact settlement path with reproducible misses and represented terminal surfaces, followed by launcher state, user-facing Arena equipment, cross-boundary persistence, and Shoot fault-injection proof. No external blocker was encountered, and no claim of full archery completion is made.

## Execution interval

- Start: 2026-11-20T12:50:56Z
- End: 2026-11-20T13:04:46Z
- Elapsed: PT13M50S
