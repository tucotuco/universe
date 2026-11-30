# U-ACT-FULL-003 — Phase 3 playtest delivery

## Result and boundary

**Execution disposition: COMPLETE** for preparing the owner-ready Phase 3 playtest package. Phase 1 and Phase 2 remain accepted; this work did not begin owner-led playtesting or claim visual/gameplay acceptance. Stop at the owner playtest boundary. The walkthrough is ready for the owner to start, and U-ACT-FULL-003 remains the sole ACTIVE program pending that review.

Deliverables:

- [Owner walkthrough and diagnostic workflow](../../workspace/encounter-playtest/README.md)
- [65-Action scenario index](../../workspace/encounter-playtest/scenario-action-index.md)
- [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json), [ground loadout profile](../../examples/arena_profiles/action-playtest-ground-kit.json), and 17 current-format starts in `workspace/encounter-playtest/scenarios/`
- [Updated live register](../../TASKS.md), with Phase 3 current under the existing ACTIVE program
- [Archived Phase 2 assignment](../assignments/archive/U-ACT-FULL-003-phase2-comprehensive-reassessment.md) and [accepted Phase 2 report](archive/U-ACT-FULL-003-phase2-reassessment-report.md)

The seven original projectile-playtest archives remain historical evidence and pass the existing byte-hash gate. The new starts are separate current-format files.

## Repository and scope

Execution start: `2026-11-30T14:18:37-03:00`

Execution end: `2026-11-30T15:09:20-03:00`

Elapsed: `PT50M43S`.

At task entry the checkout was `main`, HEAD `d0a4bfe646e2100e43cabbd0a0ff05fbaaa71929`, upstream `origin/main`, 318 commits ahead, and had extensive staged, unstaged, and untracked project work. Existing index and unrelated work were preserved. Local reviewed artifacts use an isolated Git index. No independent `npc-generator` files were changed. No push occurred.

The accepted R78 rules and all 65 bounded Action statuses are unchanged. The only runtime addition is an authored, five-Being Bull Rush playtest setup and its strict current-format scenario recognition; it changes no Action resolution or adopted rule. The authored placements are committed before initial observer evidence is seeded, so the target and aligned Being obstruction are visible with independent observer-owned evidence. The setup retains a Heavy Catapult emplacement outside the axial lane and keeps the full crew within the profile's 1.5 m station.

## Scenarios and owner workflow

The 17 starts cover: an unstructured generated free-play encounter; equipped ground Objects/weapons/shields; unarmed contact and positional control; Dagger Draw; fixed/tracked Bow Shoot; Light and repeating crossbows; seeded Deflect success/failure references and Dodge; Spot/Search/Listen; free Object Pull; two-participant Rope tug with pending Save/Load; Light/Heavy Catapult and Trebuchet full/minimum crews; and the R78 one-target sequential-Being-obstruction Bull Rush alignment.

Each row in the [scenario manifest](U-ACT-FULL-003-phase3-scenario-manifest.json) records its seed, setup, XP/map, equipment/controller setup, Action catalog count, initial actionable count, time-zero state, archive byte size and HTTP Generate/Save/Load result. Every file begins at Encounter time 0 and projects all 65 canonical Action IDs. The dedicated Bull Rush scenario names the attacker, one designated target and next Being obstruction, keeps all five Beings observable, and loads in a fresh process with identity intact. It authors a starting alignment, not a successful contest or guaranteed motion; the walkthrough explains that choice sequence and outcomes control whether the coupled sequence occurs.

The walkthrough gives exact start files, actor labels/state, UI steps, observable expectations, optional follow-ups, prerequisites and seeded-result qualifications. It explicitly notes paths that are conditional or unavailable at start, including Grapple Escape, Coup de grace, same-Being Multiple-action skill, and unrepresented profiles. Catalog presence is not presented as immediate eligibility. The recommended first handful precedes projectile and physical-work scenarios.

Launch from the repository root:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py \
  --port 8053 \
  --ground-loadout-profile examples/arena_profiles/action-playtest-ground-kit.json
```

Open `http://127.0.0.1:8053/`. Load a supplied `.uarena` with **Load Encounter**; save owner progress under a new filename using **Save Encounter**. The README documents restart/hard-refresh and stopping only the launched process. The server was also launched by the actual command with port `0` for a nonconflicting loopback check; it served the shipped page and exited cleanly when stopped.

## Reproducible diagnostics

The owner workflow is in the README: save a current-format “before” archive, record scenario/actor/Action/parameters/boundary plus expected and actual observable behavior, and save an “after” archive if possible. Repeat from the before archive with the same ordered choices to check deterministic reproduction. Share those native Saves and factual notes privately. The existing current-format history and RNG state support on-demand diagnosis; `--trace-ui` is an optional bounded trace. No telemetry, duplicate history or general replay service was added. Player-facing notes do not expose hidden objective facts.

## Verification

- **17 current-format scenario files:** each was generated and saved through production Arena Generate/Save, loaded through production HTTP Load, and restored in a fresh Python process. The added Bull Rush start was verified again through the same production routes after its authored alignment was added. All begin at time 0 with 65 catalog entries; manifest sizes match on-disk archives.
- **Shipped server:** the actual `examples/generated_arena_browser.py` launcher, supplied ground profile, IPv4 loopback page and shipped Load/Action-selector JavaScript were checked. This was an HTTP/server check, not a browser walkthrough.
- **Focused automated verification:** 8 tests passed. This included the new Bull Rush fixture's five-Being/visibility/axial-placement/current-format identity round trip; the existing Heavy Catapult/Trebuchet Save/Load path; shipped page initialization/obsolete-load rejection; Action-catalog reconciliation; shipped-JavaScript scheduling order; and all 3 persistence-capability-matrix tests.
- **Structural delivery gate:** `python tools/check_uact_delivery.py --report` passed: 65 IDs, 65 DONE (bounded), no other statuses, retained closure sentinels, current report structure, sole ACTIVE program, R63/history invariants and all seven original archive hashes.
- `git diff --check` and the required `python tools/check_publication_safety.py --staged` were run for scoped commits; counts/results are recorded in the final commit section below.
- **No full regression suite was run**; the coordinator-accepted Phase 2 result remains 2,619 tests with zero failures/errors. No interactive browser or visual assessment was claimed.

Exact focused commands:

```sh
PYTHONPATH=../npc-generator .venv/bin/python -m unittest \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_r78_authored_bull_rush_obstruction_scenario_has_visible_lawful_axial_roster \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_r74_generated_heavy_catapult_and_trebuchet_full_crew_save_load \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_shipped_page_initialization_generate_and_obsolete_load_rejection \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_action_catalog_reconciles_native_controls_without_duplicate_rows \
  tests.test_generated_arena_browser.TestGeneratedArenaBrowser.test_actual_shipped_javascript_handlers_order_sprint_update_before_immediate_advance \
  tests.test_persistence_capability_matrix
python tools/check_uact_delivery.py --report
```

Result: `Ran 8 tests ... OK`; delivery gate `PASS`.

## `TASKS.md` and acceptance state

- U-ACT-FULL-003 remains the sole ACTIVE program / NOT YET ACCEPTED overall; Phase 1 and Phase 2 remain accepted and Phase 3 owner-playtest preparation is complete.
- U-ACT-039 remains DONE (bounded). The 65-ID/65-DONE coverage matrix was not reopened.
- No owner rule decision remains open. The next required work is the owner's interactive playtest and concrete observation review; it is deliberately outside this execution.

## Local commits and safety

Engineering artifact commit: `68b0d40816a0d200102aaf694c3a5a245d30df7e`. The final report/checker commit is separate. Both are local only; nothing was pushed. Scoped commit staging used an isolated index to preserve the shared pre-existing index. Each commit used an explicitly reviewed path list and passed `python tools/check_publication_safety.py --staged` with zero findings; `git diff --check` passed for those paths. Broader staged/unstaged/untracked project work remains untouched.
