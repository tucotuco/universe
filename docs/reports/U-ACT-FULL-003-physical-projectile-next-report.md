# U-ACT-FULL-003 physical projectile continuation — next report

## Fresh-session continuation (2026-11-25)

**Root instructions:** Yes. The repository-root `AGENTS.md` was loaded in this fresh Codex conversation: the user supplied its full contents in the opening prompt. The live `docs/process/DEVELOPMENT-PROCESS.md`, `TASKS.md`, current assignment, R72 authority README, support acceptance matrix and handoff were also checked against the checkout.

**Prior execution stop cause:** **Unknown.** The previous continuation report ended with executable criteria remaining but did not record an interruption cause. No verified external dependency or missing rule was identified there. Do not infer a tool, context or usage interruption from the report boundary alone.

**Checkout at this continuation's start:** `main`, HEAD `a71f229e3abc2a343dabfe29e3e01900e97fde0b`; existing `origin/main` ref `074bed5c9a7ecdee1d4f77acc87ffa3402dbe71`. Local progress commit `960a4e89744b244a3a84ccd189dc9935200710ba` was added during this continuation; nothing was pushed. User-owned staged CAP deletions and U-THROW archive rename remain staged and excluded. User-owned unstaged `README.md` and unrelated untracked assignment/design/support files remain untouched.

**Progress on the prior checkpoint's exact next step:** trajectory-complete awareness and post-Deflect physical contact were verified. Committed observer evidence across release/flight boundaries rejects a clear/reacquire gap; continuous represented opacity rejects obstructed and sub-20ms sightline intervals without consuming RNG. After successful Deflect the same Throw Object follows its redirected trajectory into a later Being, causes native HP loss, and the redirected-flight Save/fresh-process Load and rollback/retry paths reproduce its contact and RNG. This is a native path; browser success after Deflect is still open.

The remaining chronology audit found and fixed two native-ordering defects. Deflect opportunities across several incoming flights now sort by actual earliest hand-reach event, with projectile source identity used only for a same-time stable order; previewing these opportunities consumes no RNG. A missile that contacts an unprofiled physical Object/Being before reaching a readied hand is no longer Deflected retroactively. Explicitly profiled pass-through/rebound contacts retain their later-flight eligibility. Exact simultaneous equality between a geometry contact and Deflect reach remains part of the still-open tie audit. Closure validation now accepts target/aim clearing only when a new successful Deflect receipt proves the redirect; a lawful generated wide-map Throw previously exposed this false rollback at the next boundary.

**Reproducible lawful served-Arena scenarios:** The earlier failed-roll browser scene uses XP `10000`, map `10 × 5`, seed `20262004`, unequipped protagonists, Player vs Arena, no opponent strategy and scenario `physical-projectile-deflect-demo`; polar `65°`, azimuth `210°` leaves the trajectory unchanged, then the Dagger hits the Being and is observed on the ground. The successful scene uses the same lawful settings with map `30 × 5`, seed `20262005`, and polar `90°`, azimuth `90°`. Wide-map generation places the generated Beings on native hex centers `(27,1)` and `(1,1)`, refreshes observer evidence, and retains the native opposing Dagger. Actual Chrome on the refreshed code at `http://127.0.0.1:8006/` ran it: browser UI accepted the direction, the readied native Deflect succeeded at `t=4.885255370492187`, and the same observed Object was inspected as `deflected` and `in_flight`, with its subsequent motion sample. The HTTP/fresh-process route is `TestGeneratedArenaBrowser.test_wide_authored_deflect_scenario_succeeds_and_persists_target_clear`.

**Explicit Being profile integration:** `Being` snapshots now carry only an explicitly tagged registered provisional collision profile. The stationary, unarmored `arrow_soft_tissue_030m` profile runs in the actual native Throw contact route and its embedded same-ID Arrow follows the Being after movement and fresh-process Save/Load. This does not infer tissue behavior for untagged or armored Beings; moving-Being contact with a profile is still explicitly refused because the current collision consequence does not yet apply a physical reaction to the Being.

**Focused verification this continuation:**

- The awareness/privacy/contact selection: five focused `tests.test_projectile_deflect` cases passed in 3.528 s.
- Cross-path Throw Deflect, Throw Block, profiled Throw embed, tracked Shoot Block and Shoot pass-through→later embed: five focused cases passed in 15.222 s.
- Expanded the native Deflect matrix from success margins 0–4 to 0–5. Two native one-check / real-Encounter tests passed in 8.178 s; after the test names were clarified, the same tests passed again in 8.161 s.
- Seven focused tests for fixed/tracked targeting, moving-Being geometry, simultaneous Being/Object consequences, the 115 J wood/leather/steel profiles, planted tower interception and multi-shield allocation passed in 17.232 s.
- Three served Arena scenarios (native Deflect practice, observed Throw Block and generated HTTP Shoot) passed in 19.690 s.
- Profile energy/momentum conservation, threshold equality, sensitivity, short-flight boundary and cap-area distribution: five tests passed in 0.005 s.
- After the subsecond chronology fix, `tests.test_projectile_deflect` plus native Throw Block and tracked Shoot Block focused regressions passed: 17 tests in 25.826 s. This includes out-of-reach/refusal/RNG checks, actual margins 0–5, actual later Being contact, multiple-flight Deflect priority and pre-reach Object contact refusal.
- Eight projectile/Bow rollback and Save/Load regressions passed in a 9-test mixed command; the ninth unchanged-melee test initially used the wrong working directory and failed fixture dictionary loading. Rerunning that unchanged-melee case from `tests/` with its expected relative config paths passed in 0.034 s. No product test failed.
- `py_compile tests/test_projectile_deflect.py` and `git diff --check` passed.
- This continuation's final focused integration group passed 21 tests in 38.743 s across Deflect, served generated Deflect, Throw/Being profile contact, profiled Object embed, Block and tracked Shoot Block. The Being profile case asserts actual Being HP loss, same-Arrow embedding and parent movement after a separate process loads the saved Encounter; its isolated run after the unarmored-only guard passed in 3.683 s.
- Manual browser interaction (separate evidence from the HTTP harness): on the updated server at port 8006, Generate, Start Encounter, inspect the opposing Being's action composer, add Deflect, set both visual direction sliders, Submit, advance to t=5, inspect the actual in-flight Dagger and verify `Observed projectile outcome: deflected`. The visual preview read polar 90° / azimuth 90°. The earlier seed-20262004 browser run remains the unsuccessful counterpart.

**Remaining acceptance status:** NOT YET ACCEPTED. These checks close the prior checkpoint's observer-awareness and later-contact verification item and expand native margin evidence. They do not close dynamic profile-backed Being response, successful manual-browser Deflect, full carried-shield/Block/material/armor variants, same-second multiple-missile chronology, destroyed aggregate/custody lifecycle, broad persistence phases, or remaining served Shoot/Throw play. The repository still has feasible engineering work; no blocker is asserted.

**Fresh-session interval:** Start `2026-11-25T19:04:24-03:00` (`2026-11-25T22:04:24Z`). End and elapsed are to be recorded when this execution interval actually ends.

---

**Recommendation: NOT YET ACCEPTED.** R72 remains adopted. This continuation delivers the first native prepared-Deflect-to-outgoing-flight path and a generated-Arena direction control, then adds a fresh-process continuation check. Substantial original acceptance gates remain open; no adopted-rule or external blocker was identified.

## Progress toward the overarching Universe objective

The playable Arena objective now has a native route where a real in-flight Throw can meet a readied Deflector at actual hand reach, resolve one Dexterity check, preserve the projectile's Object identity, and continue its physical flight in a user-selected direction. The generated Arena serves an accessible polar/azimuth selector and validates the selected values before native Action construction. A saved successful redirection can be restored and continued deterministically in a fresh process. This remains one narrow but end-to-end vertical slice inside the larger Arena project; it does not make ranged Actions generally complete.

## Problems first

1. **Observer history is incomplete for the adopted full-path awareness test.** The current interception gate checks that the Deflector's observer ledger contains the exact projectile ID at the boundary. It does not prove uninterrupted awareness of the missile throughout its trajectory, or model occlusion and lost sight over the whole path.
2. **The manual browser scene did not offer Deflect.** I opened the generated Arena, generated its native physical-archery encounter, and inspected the character's lawful Action catalog. That generated Being had no Unarmed skill, so Deflect was correctly unavailable. The served-page and session tests exercise the control and native request route, but a human browser selection of Deflect was not verified.
3. **Only a narrow native interception path is demonstrated.** A real native Throw is intercepted and keeps its ID; the integration test demonstrates success. Failed resolution is covered by a deterministic interception fixture. Margins 0–5 and cap radii are helper-level checks, not a native action matrix. Later contact after redirection is not demonstrated.
4. **Projectile interaction remains narrow.** Supported stationary Object profile impacts retain the prior provisional pass-through, embed, rebound, contact chronology and parent-following behavior. Moving Beings/tissue, general Throw profile parity, same-time multi-missile allocation, carried shield plus Block plus armor reconciliation, destroyed aggregates, terminal custody and on-demand realization are not completed.
5. **The full Arena demonstration is incomplete.** The UI has Shoot foundations and a direction selector, but this turn did not complete a legal served sequence covering Nock/Shoot, Throw, successful and unsuccessful Deflect, shield/Block, a profile impact and Save/Load. No claim of browser-based gameplay acceptance is made.

The earlier [physical-projectile revision report](U-ACT-FULL-003-physical-projectile-revision-report.md) and [previous completion checkpoint](U-ACT-FULL-003-physical-projectile-completion-report.md) remain historical evidence. This report continues the same U-ACT-FULL-003 program and does not replace the assignment or amend R72.

## Implemented in this continuation

- `MeleeDefense(kind="deflect")` is a target-free, one-second native preparation. It requires nonzero Unarmed skill, a positioned Being and a functional free hand. The committed ready Action persists in Encounter history and checkpoint fields.
- During a physical flight boundary, the resolver checks each ready Deflector's own Awareness of the projectile, its actual 3-D path against a sphere centered on the postmovement Being, current hand/skill/posture, carried weight plus projectile weight against the represented Strength light-load ceiling, armor penalty, and projectile speed. It attempts at the earliest eligible reach entry.
- The accepted short-flight penalty is applied once. The native attempt consumes one 3d6 check (three deterministic d6 draws under the Action identity); failure leaves velocity and trajectory unchanged. Success samples the selected spherical cap with ordered deterministic d100 quantiles, preserves speed magnitude, records a receipt, and appends outgoing flight to the same projectile Object. The outgoing segment continues through subsequent physical flight processing.
- The generated Arena action composer offers targetless Deflect only when its represented skill/hand prerequisites pass. It provides polar and azimuth sliders with an SVG preview, submits those values to the native Action, and rejects out-of-range/nonfinite directions.
- A native Throw interception is saved after successful redirection, loaded by a fresh Python process, advanced one boundary and compared with continuation from the original process. The comparison includes full `ProjectileFlight`, world position and RNG-dependent effects.

## Evidence against the original acceptance gates

| Gate | Status | Evidence and remaining gap |
|---|---|---|
| ACC — release, aim and physical contacts | PARTIAL | Existing physical Shoot/Throw dispersion, fixed/tracked foundations, and prior stationary profile contacts remain. The complete modifier, feature, incidental-contact, canonical Shoot profile and moving-Being matrices are not complete here. |
| DEF — readied Deflect | PARTIAL | Native readiness, eligible subsecond reach, short-flight/speed/armor checks, committed-boundary awareness plus represented continuous sightline occlusion, and one-roll outcomes at native margins 0–5 are covered. Same-ID redirected Throw later contacts and damages a Being; rollback and fresh-process continuation preserve contact, HP and RNG. A successful manual browser outcome and broader served-play matrix remain open. |
| SHD — shield, Block and armor | PARTIAL | Prior bounded shield/tower/durability coverage remains. No new profile-integrated carried-shield/Block/armor continuation route was completed. |
| COL — supported physical response | PARTIAL | Prior profile-tagged Object fixtures cover pass-through/embed/rebound and ordered same-ID contacts. A new explicitly tagged unarmored Being tissue profile produces a native Throw impact/embed and follows parent Being motion across fresh-process Save/Load. Moving-Being impact response, full shield/material parity, terminal custody and destroyed-object lifecycle remain open. |
| TIME — subsecond/shared chronology | PARTIAL | Deflect is attempted at actual subsecond reach entry, before later flight processing; its saved outgoing segment continues. Multiple Deflects, same-time missiles, ties and simultaneous shield/movement ordering are not accepted. |
| SAVE — persistence and rollback | PARTIAL | Successful Deflect receipt, trajectory and next-boundary continuation are tested across a fresh-process native Save/Load. An injected failure after staged Deflect publication restores flight, RNG and identity; recovery and deterministic retry pass. Broader pending/before/during/after states and fault-injection variants remain open. |
| ARENA — playable served controls | PARTIAL | Served JS/HTTP coverage and actual Chrome now verify the legal direction selector, successful native Deflect and continuing same-ID flight; the prior failed browser Deflect also verified physical Being contact and landed feedback. Full manual Shoot/Throw, shield/Block, profile-impact and Save/fresh-process Load walkthrough remains open. |
| REG — regression matrix | PARTIAL | Focused physics/Deflect/native Throw/served-Arena tests and Action-evaluation/checkpoint/settlement suites passed. The full launcher, shield, Bow cadence, fault-injection and unchanged-melee matrix was not run as a comprehensive gate. |
| DOC — adopted rules and status | PASS | R72 remains authoritative; provisional physical profiles remain provisional. `TASKS.md` keeps U-ACT-FULL-003 as the sole ACTIVE program and updates U-ACT-017, U-ACT-022 and U-ACT-029 without claiming completion. |

## Focused verification

Commands used the repository `.venv` from this checkout:

| Command | Result |
|---|---|
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest test_projectile_physics test_projectile_deflect test_native_throw_arena test_generated_arena_browser.TestGeneratedArenaBrowser.test_arena_serves_direction_selector_and_accepts_native_deflect_readiness` | 35 tests passed in 45.320 s. |
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest test_checkpoint_wire test_action_evaluation test_action_settlement` | 200 tests passed in 113.854 s. |
| `PYTHONPATH=src:examples:tests:../npc-generator .venv/bin/python -B -m unittest test_projectile_physics test_projectile_deflect test_generated_arena_browser.TestGeneratedArenaBrowser.test_arena_serves_direction_selector_and_accepts_native_deflect_readiness` | 18 tests passed in 4.140 s after adding out-of-reach/no-awareness/occupied-hand/overweight no-RNG cases, rollback/retry, and fresh-process continuation. |
| `git diff --check` and `python -m py_compile` on changed source and test modules | PASS. |
| `python tools/check_publication_safety.py --staged` with the alternate milestone index | 11 reviewed files, zero findings. |

## Remaining executable acceptance work

1. Extend explicit profile-backed Being contact to moving-target response with a physically applied reaction and chronological same-second contact ordering; current verified tissue profile requires a stationary target at collision.
2. Continue actual served Shoot/Throw and carried-shield/Block/armor combinations, including contact material profiles and pending/in-flight/post-impact Save/fresh-process Load browser walkthroughs.
3. Continue the original matrix through carried shield/material impact profiles, Block/armor combinations, multiple same-boundary missiles, ties, terminal custody and unresolved destroyed aggregates. Expand Save/Load and fault injection across pending/before/during/after collision phases.
4. Run remaining focused R71 launcher, shield and unchanged-melee regressions at the relevant native/served boundaries. Preserve provisional profile labels and update task evidence only at verified boundaries.

## Continuation checkpoint

This execution continues **NOT YET ACCEPTED** because the original acceptance matrix still has independently executable gaps; no external dependency, missing adopted rule or other technical blocker has been verified. Already verified this interval: interrupted-awareness rejection plus full-path sightline checks; subsequent native contact after Deflect; manual successful and failed served Deflect; stationary explicit Being profile embed with fresh-process parent movement. Continue first at moving-Being impact/reaction chronology, then same-second projectile ties, carried-shield material combinations and terminal custody/destroyed aggregates.

## Git, scope and continuation

- Implementation commit: `589721b` — `Implement native projectile Deflect interception`.
- Fresh-process continuation test: `74a2ba5` — `Verify Deflect fresh-process continuation`.
- Eligibility no-RNG checks: `4c7cb29` — `Cover Deflect reach and eligibility refusals`.
- Rollback and retry test: `31d868a` — `Verify Deflect rollback and retry`.
- `TASKS.md` and this report were committed separately after their staged audit.
- Work began on local `main` at `157e1a1`, upstream `origin/main` (`074bed5`); local commits were already 106 ahead. The last independent status snapshot before this final report-only closeout was local `main` at `31d868a`, 115 commits ahead. No push or history rewrite occurred.
- The implementation commit used an alternate Git index. Its 11 reviewed paths were staged and audited with zero findings; pre-existing staged CAP deletions and the U-THROW archive rename were not included. Existing unrelated untracked assignment, design and support files were left in place.
- `docs/ideas/inbox/` was checked at start and before closeout; no idea files were present. No independent `npcgen` repository, saved world or backup was modified.
- The original index still had unrelated staged CAP deletions and a U-THROW patch archive rename. After the isolated commits, only task-owned index entries were synchronized to the new HEAD; no unrelated staged path was touched. Existing unrelated untracked assignment, design and support files remain present.

**Work interval:** start 2026-11-25 11:21:42 America/Argentina/Salta (14:21:42 UTC); end 2026-11-25 12:11:28 America/Argentina/Salta (15:11:28 UTC); elapsed 49 minutes 46 seconds.
