# U-ACT-FULL-003 — consolidated Phase 3 engineering report

**Execution status: BLOCKED only for the conditional NPC Generator precision/birth-time sub-scope, which requires an unavailable sibling-repository write grant and an exact adopted representation. The Universe Arena implementation and verification criteria in the current assignment are complete; return to OWNER VERIFY. U-ACT-FULL-003 remains ACTIVE and **NOT YET ACCEPTED** by the coordinator. Phase 1 remains accepted at R77 and Phase 2 at R78; all 65 canonical Action scopes remain DONE (bounded).

## Assignment and current state

The current assignment is [Phase 3 tactical controls and observation](../assignments/U-ACT-FULL-003-phase3-tactical-controls-and-observation.md), reconstructed from the owner’s complete request because the named file was absent at entry. The canonical inventory remains **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**. The owner-adopted controls use existing R61/R74 Combat Strategy and Change Facing rules and preserve Revision 80 observer evidence, R63 precision, R79 Delay, independent draft selection, atomic replacement, chronology, current-format persistence and deterministic continuation. The exact external NPC Generator precision/time representation is not present in the checkout and is tracked as U-NPC-003 BLOCKED; no sibling repository files were written.

## Tactical controls and observation increment

- **Autonomous facing:** attack-only controller now schedules a native one-second in-place `Change Facing` Action when observed melee is otherwise eligible but fails only for facing. No translation or hidden destination is introduced. Focused test Save/Loads the pending facing Action, advances both uninterrupted and restored Encounters, and compares time, action result, position and facing.
- **Combat Strategy:** ordinary one-handed and two-handed melee selectors render attack, defense, timing and extra-damage allocation fields, with pool/category limits sourced from the selected native weapon/target. A capitalization-sensitive name check had omitted the editor; the UI comparison is now case-insensitive. Native validation rejects an over-budget allocation without time or state mutation.
- **Hex hover:** the separate Visible entities panel and its stale render reference are removed. Shipped map hover lists current perceived Beings and Objects at that cell, including known held/worn owner-cell associations, and refreshes the same tooltip after state redraw. The strict DOM test verifies repeated update, pointer movement/leave and no stale or hidden identities. Actual interactive pointer behavior remains OWNER VERIFY.
- **Observation History:** presentation describes only categories in the native evidence delta. A native comparator with mismatched tuple widths had generated redundant unchanged samples; the projections now compare the same observed state fields, and a no-op boundary test asserts no added rows. Native committed Action outcome/damage evidence remains authoritative and deduplicates through current-format Save/Load.
- **Catalog and map controls:** canonical labels capitalize consistently; catalog count uses actionable canonical entries and excludes supplemental controls; destination options use the map’s authored column/row ranges and update rows on column change. Scenario 00 remains 11/65 actionable.
- **NPC Generator:** read-only inspection confirms the sibling v2 source has numeric age/height/weight and calendar month/day, but no birth-time-of-day field. Current sibling access is read-only, and no precise adopted field/representation is available in this Universe checkout. U-NPC-003 remains blocked; no values were invented and the independent project was not changed.

## Action closures and adopted decisions

The R80 decision and dated adoption record control this increment; the consolidated operative rules were rebuilt. The accepted mean-corrected lognormal siege launch-energy distribution with 2% relative standard deviation remains part of the operative rules. PT-038–PT-048 introduces no additional owner decision. No bounded Action status was reopened.

The owner’s stale opponent-inspector controls were reproduced in the shipped page: an opponent Being inspection inherited the player’s previous Action draft, so Set, Undo and stale draft guidance remained visible. The inspector now clears the player draft before rendering the read-only Being summary. No opponent Action catalog, resource allocation, draft, or editable composer is shown. The strict JavaScript harness asserts this state transition and DOM integrity. A real-browser check on the fresh production page confirmed that inspecting Tobe shows the read-only summary and observer evidence, with Close/X but no Set/Undo.

## Consolidated owner playtest delivery

| Criterion | Result and evidence |
|---|---|
| PT-038 — inspected Being’s targeted Actions | **PASS.** Native committed-action projection, empty state, read-only inspector rendering, and player-to-opponent draft clearing verified in focused tests, strict shipped-JavaScript harness, and a real-browser inspection. |
| PT-039 — observer-facing movement state | **PASS.** Facing, travel direction, movement category, posture, position, current/stale labels and privacy are exercised by native projection and shipped-JavaScript fixtures. Fixtures demonstrate different facing and travel sectors, stationary current evidence, and stale evidence without current activity disclosure. Real-browser inspection showed current stationary travel and facing. |
| PT-040 — equipment and hand evidence | **PASS.** The inspector’s Dagger/right-hand occupancy agrees with the observer projection; unknown opposite-hand laterality and private raw HP remain unknown. Focused native and rendered-inspector checks pass. |
| PT-041 — Object Follow | **PASS.** A committed target movement updates the observer projection and Follow destination together; the next native interval uses it. Added focused cases cover stale evidence using the last observed point for that interval, distinct unarmed Touch reaches, a non-Being Object target, and persistent native target identity through current-format Save/Load. |
| PT-042 — fixed Location and identity target movement | **PASS.** Fixed hex movement and identity-targeted Follow remain distinct in the projection and title; native continuation tests cover occupied-hex stops, reach pauses, replacement/cancellation, target tracking and persistence. No opponent destination or plan is exposed. |
| PT-043 — display precision | **PASS.** Shipped JavaScript presents metric values at one decimal place (including no negative zero in formatting fixtures) while native R63 coordinates remain exact. Rendered inspector and history fixtures pass. |
| PT-044 — Observation History | **PASS.** Native committed effects and observer evidence produce Action, actor, target, instrument, hit outcome, attributable damage and injury in the adjacent-hit fixture; current-format Save/Load preserves one deduplicated row. JavaScript does not reconstruct damage or inspect unrestricted Reality. The exact delivered scenario 00 route resolves its scheduled melee as `not_facing`; that is reported as its actual outcome, not as a hit. |
| PT-045 — categorical injury | **PASS.** Exact adopted unrounded boundaries at 5%, 20% and 70%, cumulative/negative HP cases, positive maximum and unknown zero-maximum handling pass focused fixtures. Opponent raw HP remains private. |
| PT-046 — map hover | **Harness PASS; browser pointer OWNER VERIFY.** Actual shipped JavaScript fixtures exercise player/opponent pointer-enter and pointer-leave, redraw, stale evidence, current action/movement, condition and privacy. The production browser was used to load scenario 00 and inspect the Being, but the available browser controls provide no pointer-move-only interaction; actual map-pointer hover was therefore not browser-verified. |
| PT-047 — player title | **PASS.** Idle, committed Action boundary and movement destination presentation are exercised in the shipped-interface/native-route test; drafts do not claim commitment, and R79 Delay remains intact. |
| PT-048 — canonical Action controls | **PASS.** The actual shipped JavaScript harness validates all 65 canonical IDs, display labels and grouping/filter behavior, independent parameters, Available/Unavailable style, and absence of duplicate status/target/timing labels. |

### Integrated scenario 00 evidence

The final `00-free-play-baseline.uarena` was regenerated through production Generate/Save. The integrated shipped-JavaScript test loaded that exact file through the production HTTP Load route; at `t=0` it selected the observed Tobe target, previewed eligibility, exercised draft Undo and invalid replacement retention, committed via Set, preserved movement, and resolved the native melee at `t=4`. Its actual outcome remained `not_facing`, so the report does not claim a successful hit in this exact start. The separate native evidence test completes a successful adjacent Thrust, shows the attributed outcome/damage/injury in History and proves no duplicate row after Save/Load. A separate attack-only scenario places an eligible opponent in reach, schedules the native facing Action and proves pending Save/Load continuation. The automated hover harness executes the shipped map code; Codex did not perform interactive browser pointer testing.

Moving-target Follow, stale-evidence handling, one-interval retargeting, unequal Touch reach, and non-Being Object identity were tested through native session and current-format persistence paths. Browser inspection was not used to drive Follow or the melee hit fixture.

## Verification record

Final source validation: Python compilation and `node --check` for both shipped-JavaScript Node harnesses passed; the implementation checkpoint passes `git show --check`. A repository-wide `git diff --check` reports trailing whitespace in pre-existing modified archived assignment files outside this increment; those archives were left untouched. Operative rules were regenerated from 30 adopted sources.

Focused final command (`PYTHONPATH=src:examples:tests:../npc-generator python -m unittest ... -v`) ran 28 selected tests in **80.726 s**, all passed: no-op History boundaries; autonomous native facing and current-format continuation; native Strategy allocation validation; observer outcome History and Save/Load; shipped hex hover and valid destination options; shipped Action grouping, capitalization, availability count and Strategy inputs; integrated scenario 00 Set/Undo/Commit; and the scenario package delivery test. No full regression suite was run.

All 17 scenario starts were regenerated from the manifest using the documented production launcher, server-side ground profile, production HTTP Generate and Save routes, and current-format archives. The final fresh-production-server regression passed: each of 17 files returned HTTP 200 on Load, Save, and a second Load; each restored at `t=0` with all 65 canonical Actions. Scenario 00 reports 11 actionable entries. `python tools/check_uact_delivery.py --report` passed its archive, persistence and R63 invariants. The seven original historical projectile archives remain byte-identical.

No real-browser pointer/visual assessment was performed in this increment; automated shipped-JavaScript execution is distinguished from OWNER VERIFY. No full suite was run.
## Remaining review

No Encounter rule decision was reopened. The exact delivered scenario 00 melee resolves `not_facing`; a successful native adjacent-hit path and History evidence are verified separately. Actual interactive map-pointer/visual review remains **OWNER VERIFY**. The sibling NPC Generator requirements remain the sole engineering blocker; their precise adopted representation and actual sibling write authorization are unavailable. Earlier real-browser evidence for PT-038–PT-048 remains historical; no new live browser interaction is claimed here.

## Execution record

Termination status: **BLOCKED** for U-NPC-003 only. All independently executable Universe Arena acceptance work for this assignment is complete; return the Arena increment to **OWNER VERIFY**. The conditional NPC Generator precision and birth-time work cannot be completed safely from this workspace: the sibling repository is read-only under the current authorization, and this checkout does not contain the precise adopted public-field contract. No sibling files were changed. U-ACT-FULL-003 remains ACTIVE and **NOT YET ACCEPTED** by the coordinator. No push occurred.

Execution interval: Start: `2026-12-02T22:47:13-03:00` | End: `2026-12-02T23:49:32-03:00` | Elapsed: `PT1H2M19S`. The prior execution’s timing records remain historical; a reliable assignment-wide active-time total cannot be reconstructed because at least one earlier interval end was not preserved.

Code checkpoint at task entry: `a527caf9f3a7d8f7a0048464e19a8d490332a491`.

Entry branch `main`, upstream `origin/main`, ahead by 368 commits. Staged, unstaged and untracked changes were already present at entry. They were preserved; this closeout uses an isolated Git index and stages only reviewed files for this assignment. No push was attempted.

Engineering closeout commits: `e4bb9010e0b8d55fac2abc61e0b46b945079ff95`
