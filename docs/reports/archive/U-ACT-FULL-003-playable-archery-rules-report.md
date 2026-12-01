# U-ACT-FULL-003 playable archery rules — engineering report

## Problems first

**This assignment's complete playable-system acceptance is not met.** U-ACT-FULL-003 remains the sole ACTIVE program; U-ACT-017 remains PARTIAL. This execution supplies the requested integrated, detailed proposed Encounter revision and tables, exposes them from the Encounter README as pending rather than operative, verifies all ten documented table rows against runtime reference profiles and ammunition masses, and archives the superseded assignment/candidate. It does not implement the two aiming modes or the wider system.

- The live `ShootAction` still accepts a target ID and derives a point aim for a Being or box Object. No fixed-location typed aim, target-feature reference, observer-backed motion/acceleration prediction, doorway-versus-Orc distinction, or margin-based physical dispersion is connected to the runtime.
- The continuous sphere query remains geometry-only. Universal earliest contact, moving-body/Object contact, objective unseen-obstacle settlement, intended-versus-incidental accounting, Being envelope, Object durability, and terminal custody are not integrated. Normal Shoot miss still produces `miss_unresolved` at the target-plane stage.
- Crossbow span state and operation, repeating six-identity magazine/reload, Ballista crew/emplacement, and a supported Arena scenario/loadout are absent. Arena selector tests still rely on a controlled fixture; no actual served UI journey or fresh-process Arena continuation at all three stages was exercised in this assignment.
- Shoot publication/impact failure injection, deterministic rollback/retry, all-ten-row operation sequences, door/Orc paired acceptance, small-feature/apples-on-princesses tests, and the complete one-command demo remain unimplemented.
- The proposed operative numeric rules below are **not adopted**. R61 remains effective. The existing code and the proposed table are consistent on tested reference values, but this is not a runtime conformance pass for new aim, collision, operation or persistence behavior.

No external dependency or unresolved user decision stopped this execution; these are unfinished implementation gates. No full integration suite or browser walkthrough ran. I have not marked the assignment DONE.

## Accomplishments

Created [the consolidated proposed Encounter archery revision](../encounters/proposed-archery-revision-2026-11-20.md). It contains a complete ten-row proposed Bows Table, a compatible Ammunition Table with gram/pound masses and calculated speeds, operation and custody wording, the two approved aim modes, the doorway-versus-Orc example, observer-only prediction, roll/contact separation, proposed Missing d8 dispersion, geometry/contact/damage/terminal rules, source/confidence distinctions, R61 change reconciliation, and concrete coordinator adoption steps.

The proposal specifies exact conventions to review: 0.10 m point-aim diameter; feature-size and motion-prediction DC additions; prediction from up to three observer-owned positions; dispersion `0.10 m + 0.25 m × failure deficit`; an anthropometric capsule estimate; crossbow span durations 3/4/6 seconds; six distinct repeating-bolt Objects with a 30-second reload; three-person Ballista crew; and explicit collision/tie/custody rules. These are proposed numeric/game conventions and have no implementation evidence yet. The values are surfaced for one coordinator decision rather than described as established authority.

The proposal's tables preserve the existing runtime energies, compatible ammunition, first preparation, R61 `T`, increment, `D` and `PT` rows. Speeds are calculated from actual reference masses and use the pounds-to-kilograms factor once. A focused table test also checks the proposed Ammo Table's reference mass in both units against `src/config/objects.tsv`.

The Encounter README now contains a prominent **Pending proposal — not operative** link. Its effective `Controlling rules` list remains unchanged, and its text explicitly states that R61 still governs Shoot. The superseded standalone profile candidate was moved to [`docs/encounters/archive/archery-physical-profiles-candidate-2026-11-20.md`](../encounters/archive/archery-physical-profiles-candidate-2026-11-20.md); its old path remains a pointer, preserving older report links without a second current table. The preceding incomplete assignment was archived at [`docs/assignments/archive/U-ACT-FULL-003-ARCHERY-COMPLETION.md`](../assignments/archive/U-ACT-FULL-003-ARCHERY-COMPLETION.md), checksum verified unchanged: `287f9f73057c6a663f8084b8e49b367aecbfbff1771b86a44c6f6187239d8a9b`.

## Ten-row capability and acceptance matrix

`Profile release` is the prior native catalogue smoke evidence; this assignment's new test validates table/configuration agreement. Neither means the full operational variant passed. Arena evidence below is inherited bounded loopback evidence and is not a manual browser walkthrough.

| Launcher | Native operation | Miss/contact | Arena | Persistence |
| --- | --- | --- | --- | --- |
| Short bow | Profile release only; automatic nock/release operation incomplete | Shared target-plane miss remains unresolved; no universal earliest contact | Shoot selector requires existing held/carried fixture | Prior native released-flight fresh-process test only |
| Pellet bow | Profile release only; drag treatment absent | Same shared contact gaps | No user-facing archery scenario | Same shared persistence limit |
| Long bow | Profile release and bounded hit/miss examples | Tower and box examples exist; misses do not continue to terminal | Prior loopback selector uses injected Longbow fixture | Same-process Arena flight continuation only |
| Composite short bow | Profile release only | Same shared contact gaps | No complete equipped workflow | Same shared persistence limit |
| Composite long bow | Profile release only | Same shared contact gaps | No complete equipped workflow | Same shared persistence limit |
| Hand crossbow | Profile release only; no persistent span/ready cycle | Same shared contact gaps | No accessible span control | Span state is absent |
| Light crossbow | Profile release only; no persistent span/ready cycle | Same shared contact gaps | No accessible span control | Span state is absent |
| Heavy crossbow | Profile release only; no mechanical span cycle | Same shared contact gaps | No accessible span control | Span state is absent |
| Repeating crossbow | Profile release only; no six-bolt magazine/reload | Depletion and reload untested/unimplemented | No magazine UI | Magazine state absent |
| Ballista | Profile release only; no emplacement or crew route | No full contact/damage contract | No mounted scenario | Crew/emplacement state absent |

### Two-mode targeting and trajectory acceptance matrix

| Approved direction | Proposed rule text | Runtime and demonstration |
| --- | --- | --- |
| Fixed location/region, including a doorway | Typed stable world point/region, no hidden Object/Being requirement, no moving-target penalty, and actual trajectory/contact independent of an expected Orc | Not implemented; no fixed aim API or door/Orc pair test |
| Tracked Being/Object/feature | Stable identity/feature, evidence-backed motion estimate, precision DC and frozen release solution; future movement cannot home or create a hit | Not implemented; no eye/apple/dragon-feature, acceleration, or observation-privacy paired test |

## Encounter rules and tables reconciliation

| Existing rule | Proposed revision | Runtime evidence | Authority |
| --- | --- | --- | --- |
| R61 bow-group physical ceiling `10 × increment` | Replace with energy/mass trajectory reach; keep increment as accuracy DC bands | Existing launch speed and range-band code is profile-based; the full targeting/contact contract is incomplete | R61 still controls; replacement pending |
| R61 has no Bows/Ammunition physical profile table | Add one integrated table for all ten launchers and compatible missiles | Two consistency tests compare table energy, ammo compatibility, preparation, `T`, increment, `D`, `PT`, speed and Object masses | Values remain estimates and proposed conventions |
| R61 composite-bow Strength effect adds range increment; damage modifier retained | Remove Strength range addition; keep composite damage bonus and add explicit proposed use threshold | Existing runtime profile has Strength gates and composite damage modifier; no coordinator adoption | Pending |
| R61 `T` is between releases; repeating `2(30)` includes cartridge reload | Preserve `T`; document separate first preparation, spans, cartridge reload and Ballista operation | Profile values match, operational state/actions absent | `T` remains adopted; added operations pending |
| R61 Missing d8 supplies directional categories but not this 3-D numeric mapping | Preserve d8 and propose local-frame `0.10 + 0.25×deficit` dispersion | Runtime still records unresolved miss; no dispersion | d8 adopted; mapping pending |
| No distinction in operative rules for fixed coordinate versus target identity/feature | Add typed modes, evidence-backed prediction, precise feature DC, nonhoming release, and separate roll/contact receipts | New proposal only; no runtime/API contract yet | Two-mode design direction user-approved; numeric/operative model pending |
| Adopted tower panel/shield rules apply to represented missile paths | Preserve tower precedence and shield durability, extend to actual first-contact path | Existing planted-panel path tests exist; general earliest contact is absent | Existing supplement adopted; proposed generalization pending |

The evidence sources distinguish historical measurements/context from proposed estimates: Mary Rose Trust specimen counts, draw-weight estimates and arrow records; The Met crossbow-bolt variety; museum evidence for the repeating mechanism; and a published arrow-mass/ballistics study for model context. None establishes the per-row energies in the table. Full citations and derivation limits are in the proposal: [Mary Rose Trust](https://maryrose.org/discover/collections/the-weaponry-of-the-mary-rose/longbows-and-arrows/), [The Met study](https://resources.metmuseum.org/resources/metpublications/pdf/A_Deadly_Art_European_Crossbows_1250_1850.pdf), [repeating-crossbow museum description](https://www.musee-archerie-valois.fr/en/2021/10/01/repeating-crossbow/), and [published arrow-mass study](https://doi.org/10.1080/10255842.2020.1715006).

## Verification and demonstrations

| Command | Result |
| --- | --- |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -B -m unittest tests.test_proposed_archery_table_consistency` | PASS — 2 tests, 0.001 s; all ten profile rows and ammunition masses agree with the proposed table/runtime data |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_canonical_shoot` | PASS — 9 existing native Shoot tests, 18.873 s |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B -m unittest tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles` | PASS — 1 served HTTP handler test, 11.659 s; fixture-based only, not an equipped player journey |
| Four focused `NativePersistenceTests` for fresh-process shield contact, unresolved miss, target movement and simultaneous projectile arrivals | PASS — 4 tests, 21.187 s; these preserve evidence of the bounded persistence behavior and existing miss limitation |
| `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B examples/physical_archery_end_to_end.py` | PASS as a bounded existing demonstration — completed in 4.3 s and showed hit, unresolved miss, moving-target avoidance, tower interception and box-object contact; it also confirmed the unresolved-miss limitation below |
| `python docs/encounters/tools/generate_outstanding_todo.py` | PASS — regenerated the outstanding-only file; no resulting content diff |
| `python docs/encounters/tools/update_encounters_toc.py` | PASS — current TOC; script defaults to historical R60 |
| `git diff --check` | PASS |
| `python tools/check_publication_safety.py --staged` | PASS — 8 staged paths, 0 findings. This audited pre-existing staged user paths as well as repository index state; no unrelated staged path was added or altered by this assignment. |

The first attempt at the test's ammo-label mapping failed; the parser was corrected to the exact displayed table labels and the focused test reran successfully. The Encounter README previously pointed to nonexistent root-level generator paths; the actual scripts are under `docs/encounters/tools/`, and the README now gives those paths.

Existing bounded demo command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:examples .venv/bin/python -B examples/physical_archery_end_to_end.py
```

This command is **not** the required complete native demonstration. It still produces a target-plane unresolved miss and does not run fixed-location aim, target tracking/prediction, crossbow operation, magazine reload, incidental obstacle, or terminal-fresh-process acceptance. The prior loopback served-handler check was `tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles`; it is not a new served UI journey and still used injected equipment. A complete served procedure cannot be offered as a verified path until the user-facing archery loadout and operation controls exist. Manual Chrome click status therefore is not the only remaining Arena gate.

Save/Load architecture was not changed. Prior bounded native release-flight persistence and same-process Arena restore evidence remain documented in the earlier [archery report](U-ACT-FULL-003-archery-completion-report.md). This assignment ran no pending-release/flight/terminal Arena fresh-process equivalence, magazine/span Save/Load, or Shoot fault-injection rollback test.

## `TASKS.md`, assignment archive, and progress

- `U-ACT-FULL-003`: ACTIVE/PARTIAL before → ACTIVE/PARTIAL after.
- `U-ACT-017 Shoot`: PARTIAL before → PARTIAL after. Its summary now distinguishes proposed rules/table coverage from the still-missing runtime implementations.
- No additional task or idea IDs were added. `docs/ideas/inbox/` is absent.
- `docs/reports/ACTIVE-PROGRESS.md` remains a derived concise view with verified table-consistency evidence and actual remaining runtime gates.
- The superseded [playable-archery rules assignment](../assignments/archive/U-ACT-FULL-003-PLAYABLE-ARCHERY-RULES.md) is archived as incomplete. At this report update, the active top-level assignments are `README.md` and `U-ACT-FULL-003-PLAYABLE-DELIVERY-AND-REPORT-ARCHIVE.md`.

## Git, workspace preservation, and publication

- Start checkout: branch `main`, HEAD `6af26680d6498f6b1c56a3b0a0cd63763b58c703`, local `origin/main` `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. The earlier live remote check confirmed remote `main` at `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`; this work was not pushed.
- Scoped local commits: `81161a2` records the prior incomplete assignment; `ee5de24` records the consolidated pending-rules proposal, tables, consistency test, report and state summaries. The superseded candidate table is archived with a pointer at its old path. No reset, clean, rebase or history rewrite occurred.
- The pre-existing staged U-CAP deletions and U-THROW archive move are preserved. The unrelated untracked design/process files and current assignment remain untouched. Private saves, `.venv`, backups, `npc-generator`, geology and older Universe checkouts were not accessed.
- Current branch `main`. HEAD was `ee5de247df9bf919cc32ab32afb1c70b277c71aa` for the live remote comparison; subsequent local commits only updated this report with verification evidence. Live remote `origin/main` remains `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`. The pre-existing staged deletions/archive move and unrelated untracked user documents remain in the worktree. No push is authorized.

## Where we stand

The complete proposed Encounter package is reviewable from the README, and its ten profile rows match tested runtime reference data. It is not yet operative. U-ACT-FULL-003 remains ACTIVE/PARTIAL because the actual native/Arena capability is still missing both typed aim modes, contact settlement and miss flight, launcher operation state, user-facing equipment access, full persistence, and rollback proof. No external blocker was encountered; those are substantive engineering gates to continue under this same program.

## Execution interval

- Start: 2026-11-20T20:06:24Z
- End: 2026-11-20T21:46:17Z (UTC; progress-report checkpoint, not assignment completion)
- Elapsed: 1 h 39 min 53 sec
