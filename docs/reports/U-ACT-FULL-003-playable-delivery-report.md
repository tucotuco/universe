# U-ACT-FULL-003 — playable delivery and report archive

## Problems first

**Implementation acceptance evidence is substantially complete; manual browser verification remains VERIFY.** Native Shoot and all ten launcher rows have broad passing evidence. Explicit terminal-surface geometry and same-identity terminal custody are implemented under the user's scenario-authored-surface decision. Fresh-process Arena tests now cover pending Shoot, pending/completed Light-crossbow span, in-flight continuation and post-impact custody. Remaining acceptance gates are manual browser verification and coordinator adoption of the pending Encounter proposal.

1. **Arena manual VERIFY — incomplete.** A prior live local browser session generated the authored Shortbow scenario and exposed fixed-location Shoot options. That inspection did not surface the tracked-feature option and did not select a file in the Load chooser. The authored practice marker is now explicitly placed 1 m above its Being ground reference, independent of stature; service/JavaScript tests pass the tracked-feature route. Manual follow-up remains for fixed aim, tracked feature aim, Light crossbow, repeater, Save and fresh-process file Open. This run could not perform native UI clicks: the Mac was locked and the browser inventory had no active local Arena tab.
2. **Rules adoption — coordinator gate.** The all-ten launcher profile/ammunition tables match the runtime catalogue and native operation tests cover spans, cadence, repeater reload and Ballista crew. The proposed Encounter supplement and revised tables remain pending coordinator adoption; no operative rules were changed.

These gaps do not reopen accepted U-PER-SCALE-001 persistence architecture or bounded U-SHIELD-001 scope. No operative Encounter rule was changed. Candidate mechanics remain pending coordinator adoption as required.

## Accepted-report archive audit

The 2026-11-20 archive audit moved **zero** accepted reports because all qualifying seed reports were already archived. The archive index preserves acceptance scope and caveats, including bounded acceptance.

| Original report | Archived report | Acceptance evidence and scope |
| --- | --- | --- |
| `docs/reports/U-OBS-001-report.md` | `docs/reports/archive/U-OBS-001-report.md` | DONE (bounded), current `TASKS.md`; remaining perception limits retained. |
| `docs/reports/U-ACT-FULL-001-report.md` | `docs/reports/archive/U-ACT-FULL-001-report.md` | DONE (bounded), current `TASKS.md`; 52-row coverage and ordinary shield controls only. |
| `docs/reports/U-ACT-FULL-002-report.md` | `docs/reports/archive/U-ACT-FULL-002-report.md` | DONE (bounded), current `TASKS.md`; single-shield passive protection only. |
| `docs/reports/U-PER-SCALE-001-report.md` | `docs/reports/archive/U-PER-SCALE-001-report.md` | User accepted DONE under revised full-capability criteria on 2026-11-18; separate manual Chrome Save/Open remains VERIFY. |
| `docs/reports/U-SHIELD-001-report.md` | `docs/reports/archive/U-SHIELD-001-report.md` | Coordinator accepted DONE within executable shield scope on 2026-11-18; this does not accept native Shoot. |
| `docs/reports/U-ARENA-001-report.md` | `docs/reports/archive/U-ARENA-001-report.md` | Already archived in the 2026-11-13 sweep; current register groups U-ARENA-001–005 as bounded foundation. |

U-OPS-007 remains OPEN. The grouped U-REPO-001/003/004 register entries have no matching top-level reports; similarly named later archived reports were not misattributed. The eight pre-existing top-level U-ACT-FULL-003 reports document incomplete/experimental slices and have no full-outcome acceptance, so they remain active. No duplicate archive was created. Maintained links were checked against `docs/reports/archive/README.md` and `docs/reports/README.md`.

## Implemented operation matrix

| Launcher | Compatible native ammunition and verified path |
| --- | --- |
| Shortbow | Arrow (light), Arrow (war); ordinary release, authored Arena loadout and feature-aim service route. |
| Pelletbow | Pellet (stone), Pellet (lead); profile pairing and native release. |
| Longbow | Arrow (light), Arrow (war); native release, physical speed/mass, continued flight and native checkpoint continuation. |
| Composite shortbow | Arrow (light), Arrow (war); profile pairing and native release. |
| Composite longbow | Arrow (light), Arrow (war); profile pairing and native release. |
| Hand crossbow | Hand-crossbow light bolt; native span, release, post-shot reset and refusal before re-span. |
| Light crossbow | Light-crossbow bolt; Arena authored kit, four-second span and subsequent legal release. |
| Heavy crossbow | Heavy-crossbow bolt; native span, release, post-shot reset and refusal before re-span. |
| Repeating crossbow | Six individually identified repeating bolts, two-second release interval, empty refusal, 30-second six-bolt reload and fresh-process magazine restore; Arena next-bolt selector. |
| Ballista | Distinct ballista bolt and dart; mounted launcher, three reserved able Beings, six-second operation, 18-second release interval and fresh-process crew/emplacement/missile restore. |

`test_all_ten_launcher_variants_release_their_compatible_object` exercises all non-Ballista rows, including crossbow span/refusal/re-span; `test_ballista_is_a_mounted_six_second_three_person_crew_operation` exercises Ballista. `test_all_ten_proposed_bow_rows_match_runtime_profiles_and_ammo` and `test_proposed_ammunition_reference_masses_match_object_catalogue` reconcile the proposal’s catalogue and mass data. The profile suite verifies executable release pairs; it is not a claim that every compatible pair has separately demonstrated terminal damage.

## Aim, contact and consequences

| Gate | Evidence | Status |
| --- | --- | --- |
| Fixed world-space point/region has no target identity; arrival motion does not change its release solution | `test_fixed_location_shot_has_no_target_identity_and_persists_aim_receipt`, `test_fixed_location_aim_is_motion_independent_but_contact_is_physical` | Verified |
| Tracked aim uses actor-owned observations and refuses awareness without position evidence | `test_tracked_shot_refuses_awareness_without_observer_position_evidence`, observed-position and acceleration tests | Verified |
| Authored feature identity is observer-gated; intended feature hit and incidental Being contact differ | `test_authored_feature_contact_and_incidental_body_contact_are_distinct`, authored Arena feature selector/Save/Load test | Verified in native/service tests; live manual option needs VERIFY |
| Deterministic d8 dispersion varies by failure margin; projectile continues physically | `test_distinct_accuracy_margins_produce_distinct_seeded_dispersion`, miss-flight tests | Verified |
| Earliest contact with moving Being capsule, Object sphere/box and tower panel | `test_continuous_being_capsule_contact_stops_shoot`, `test_earlier_object_geometry_stops_shoot_before_nominal_target`, `test_planted_tower_intercepts_before_shot_target` | Verified |
| Ordinary shield durability and armor follow-through | `test_shoot_contact_applies_ordinary_shield_durability_and_armor` | Verified |
| Simultaneous same-snapshot contact and persistence | `test_simultaneous_object_contacts_resolve_against_one_snapshot`, `test_simultaneous_being_and_object_contacts_publish_both_consequences` | Verified for Object ties and one Being/Object tie with shield protection |
| Authored terminal impact and same-identity custody | `test_terminal_surface_requires_explicit_finite_box_geometry`, `test_authored_terminal_surface_stops_and_persists_the_same_missile`; generated Arena loadout test asserts an explicit slab and top at z=0 | Verified for explicit authored box slab; legacy 2-D map does not imply a surface |

Ordinary Object hardness/HP effects, tower durability, critical/Being damage, shield allocation data, stable aim receipts, native persistence and rollback are covered by the cited canonical Shoot, interval, atomic-publication and settlement suites. Missing future observations never enter the tracked predictor; release freezes the aim and prediction receipt. The terminal-surface schema accepts only explicit finite positive 3-D box geometry with unique stable IDs; first contact lands the same missile Object at its collision coordinate.

## Arena workflow and persistence

The shipped page exposes authored held Shortbow, Light-crossbow and loaded-repeater scenarios, Generate, action composition, fixed coordinates/region prompts, opaque equipment handles, Advance, Save Encounter and Load Encounter. HTTP and shipped-JavaScript tests exercise generated feature-aim Shoot, crossbow spanning, repeater ammunition selection, portable file routes and atomic replacement. The expanded authored-loadout test also fresh-process restores a pending Shoot, pending span, completed span, mid-flight state and post-impact terminal custody; the latter verifies the same missile ID and contact position. Manual browser steps remain VERIFY: Generate each authored scenario; inspect the opposing Being; choose tracked practice marker and fixed location in separate shots; for Light crossbow, span then Shoot; fire repeater bolts and inspect depletion/reload; Save; start a fresh Arena and Open that file; confirm the same missile and launcher state continue. Native UI automation was unavailable in this run because the Mac was locked.

Native persistence tests cover pending Shoot, flight, Object contact/post-impact, crossbow span readiness, repeater reload state and Ballista crew/emplacement. Failure injection at release and impact verifies exact rollback and deterministic retry. The accepted persistence architecture and existing saved Object-mass contract were not changed.

## Rules and reporting reconciliation

`docs/encounters/proposed-archery-revision-2026-11-20.md` remains the single consolidated proposal for two aim modes, accuracy/margin-to-dispersion, physical flight/contact, launcher preparation/cadence, all ten Bows rows, typed ammunition and adoption steps. Its runtime gate now records explicit authored terminal slabs and their persistence/contact evidence. `docs/encounters/README.md` continues to link it as **pending**, not controlling; the current Encounter supplement list and R61 text remain unchanged. The proposal and per-row numerical estimates are not adopted rules.

`TASKS.md` remains the sole current-state register and retains U-ACT-FULL-003 as the only ACTIVE/PARTIAL program. `ACTIVE-PROGRESS.md` is a concise derived summary. The archived assignment cleanup and accepted-report archive audit were already complete; this closeout creates no duplicate archive and does not archive this unaccepted report.

## Verification and checkout state

- Integrated native command: `PYTHONPATH=tests .venv/bin/python -m unittest test_canonical_shoot test_proposed_archery_table_consistency test_ballistic_contacts test_interval_staging test_atomic_publication test_action_settlement -v` — **211 passed**, 176.212 s. The complete focused Shoot+table command after adding authored terminal surfaces was `PYTHONPATH=tests .venv/bin/python -m unittest test_canonical_shoot test_proposed_archery_table_consistency -v` — **29 passed**, 112.771 s.
- Latest focused native Shoot+table run after explicit authored surfaces: `PYTHONPATH=tests .venv/bin/python -m unittest test_canonical_shoot test_proposed_archery_table_consistency -v` — **29 passed**, 112.771 s, including first-contact, landed-custody and native Save/Load identity.
- Latest focused schema/contact/Arena scenario run: `PYTHONPATH=tests .venv/bin/python -m unittest test_generated_arena_browser.TestGeneratedArenaBrowser.test_authored_archery_loadouts_expose_real_native_shoot_and_crossbow_ready test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles test_canonical_shoot.CanonicalShootTests.test_authored_terminal_surface_stops_and_persists_the_same_missile test_arena_hex_map.TestArenaHexMap.test_terminal_surface_requires_explicit_finite_box_geometry -v` — **4 passed**, 50.022 s.
- Expanded fresh-process Arena checkpoint route: `PYTHONPATH=tests .venv/bin/python -m unittest test_generated_arena_browser.TestGeneratedArenaBrowser.test_authored_archery_loadouts_expose_real_native_shoot_and_crossbow_ready -v` — **1 passed**, 24.077 s. Covers pending Shoot, pending/completed span, three-scenario tracked flight continuation, and same-ID terminal custody after Arena Load.
- Arena/service/persistence command: `PYTHONPATH=tests .venv/bin/python -m unittest test_canonical_shoot.CanonicalShootTests.test_simultaneous_being_and_object_contacts_publish_both_consequences test_canonical_shoot.CanonicalShootTests.test_shoot_contact_applies_ordinary_shield_durability_and_armor test_generated_arena_browser.TestGeneratedArenaBrowser.test_authored_archery_loadouts_expose_real_native_shoot_and_crossbow_ready test_generated_arena_browser.TestGeneratedArenaBrowser.test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles test_generated_arena_browser.TestGeneratedArenaBrowser.test_empty_page_and_state_offer_native_load_without_an_active_encounter test_generated_arena_browser.TestGeneratedArenaBrowser.test_http_save_and_load_use_binary_portable_file_and_atomic_replacement -v` — **6 passed**, 48.064 s.
- Direct shield/body regression: `PYTHONPATH=tests .venv/bin/python -m unittest test_canonical_shoot.CanonicalShootTests.test_shoot_contact_applies_ordinary_shield_durability_and_armor -v` — **1 passed**, 1.033 s.
- Mixed Being/Object tie regression after adding the shield-bearing snapshot: `PYTHONPATH=tests .venv/bin/python -m unittest test_canonical_shoot.CanonicalShootTests.test_simultaneous_being_and_object_contacts_publish_both_consequences -v` — **1 passed**, 2.088 s.
- Exact Arena launch command: `PYTHONPATH=src:examples .venv/bin/python -c 'from arena_web import serve_local; from arena_browser_session import GeneratedArenaSession; serve_local(8767, session=GeneratedArenaSession())'`; local page: `http://127.0.0.1:8767/`.
- Live browser observation: Generate succeeded for “Physical archery · held Shortbow and six war arrows.” The selected target’s inspected action menu showed fixed-location options; the Load control did not produce a selected file path. The practice-marker placement was corrected afterward and service tests passed, but the manual browser route was not rerun.
- Final code/test verification checkpoint: branch `main`, HEAD `4ba546ec2b03442dbfc5cafa340094ca502fdf67`, `origin/main` `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71` (local `main` ahead by 82 commits). This work added local commits `552c22e` (authored terminal surfaces), `a9b9c35` (progress/report reconciliation), and `4ba546e` (Arena fresh-process checkpoints); the history audit passed. No push or history rewrite was performed. Pre-existing staged CAP deletions and THROW archive rename, plus supplied untracked assignment/design/process files, are user data and were preserved.

## Where we stand

The playable native and service-level archery system now includes explicitly authored finite terminal surfaces and same-identity terminal custody; legacy maps remain surface-free. U-ACT-FULL-003 remains ACTIVE/PARTIAL pending manual browser VERIFY and coordinator adoption. The fresh-process Arena pending/release/readiness/post-impact matrix and 211-test native integration gate pass. The proposal remains pending and operative Encounter rules were not modified.
