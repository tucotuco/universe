# U-ACT-FULL-003 physical projectile continuation — next report

## Fresh-session continuation (2026-11-25)

**Root instructions:** Yes. The repository-root `AGENTS.md` was loaded in this fresh Codex conversation: the user supplied its full contents in the opening prompt. The live `docs/process/DEVELOPMENT-PROCESS.md`, `TASKS.md`, current assignment, R72 authority README, support acceptance matrix and handoff were also checked against the checkout.

**Prior execution stop cause:** **Unknown.** The previous continuation report ended with executable criteria remaining but did not record an interruption cause. No verified external dependency or missing rule was identified there. Do not infer a tool, context or usage interruption from the report boundary alone.

**Current checkout:** `main`, HEAD `a71f229e3abc2a343dabfe29e3e01900e97fde0b`; existing `origin/main` ref `074bed5c9a7ecdee1d4f77acc87ffa3402dbe71`; not pushed. User-owned staged CAP deletions and U-THROW archive rename remain staged and excluded. User-owned unstaged `README.md` and unrelated untracked assignment/design/support files remain untouched. `TASKS.md` contains the existing scoped reconciliation plus this update to U-ACT-029; a focused test-name/coverage edit is also in progress.

**Progress on the prior checkpoint's exact next step:** trajectory-complete awareness and post-Deflect physical contact were verified. Committed observer evidence across release/flight boundaries rejects a clear/reacquire gap; continuous represented opacity rejects obstructed and sub-20ms sightline intervals without consuming RNG. After successful Deflect the same Throw Object follows its redirected trajectory into a later Being, causes native HP loss, and the redirected-flight Save/fresh-process Load and rollback/retry paths reproduce its contact and RNG. This is a native path; browser success after Deflect is still open.

**Focused verification this continuation:**

- The awareness/privacy/contact selection: five focused `tests.test_projectile_deflect` cases passed in 3.528 s.
- Cross-path Throw Deflect, Throw Block, profiled Throw embed, tracked Shoot Block and Shoot pass-through→later embed: five focused cases passed in 15.222 s.
- Expanded the native Deflect matrix from success margins 0–4 to 0–5. Two native one-check / real-Encounter tests passed in 8.178 s; after the test names were clarified, the same tests passed again in 8.161 s.
- Seven focused tests for fixed/tracked targeting, moving-Being geometry, simultaneous Being/Object consequences, the 115 J wood/leather/steel profiles, planted tower interception and multi-shield allocation passed in 17.232 s.
- Eight projectile/Bow rollback and Save/Load regressions passed in a 9-test mixed command; the ninth unchanged-melee test initially used the wrong working directory and failed fixture dictionary loading. Rerunning that unchanged-melee case from `tests/` with its expected relative config paths passed in 0.034 s. No product test failed.
- `py_compile tests/test_projectile_deflect.py` and `git diff --check` passed.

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
| COL — supported physical response | PARTIAL | Prior profile-tagged stationary fixtures cover pass-through, embed, rebound and ordered same-ID contacts with receipts and parent movement. Moving/tissue contacts, full Throw parity, terminal custody and destroyed-object lifecycle remain open. |
| TIME — subsecond/shared chronology | PARTIAL | Deflect is attempted at actual subsecond reach entry, before later flight processing; its saved outgoing segment continues. Multiple Deflects, same-time missiles, ties and simultaneous shield/movement ordering are not accepted. |
| SAVE — persistence and rollback | PARTIAL | Successful Deflect receipt, trajectory and next-boundary continuation are tested across a fresh-process native Save/Load. An injected failure after staged Deflect publication restores flight, RNG and identity; recovery and deterministic retry pass. Broader pending/before/during/after states and fault-injection variants remain open. |
| ARENA — playable served controls | PARTIAL | Served JS/HTTP coverage verifies a valid direction payload is converted to a native Deflect readiness Action and checks malformed input. Manual generated encounter confirmed lawful action visibility; its Being lacked Unarmed skill. A manual selector interaction and complete projectile gameplay are unverified. |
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

1. Continue canonical contact response by adding explicit profile-backed Being/tissue impacts with correct effective mass and subsecond moving-target chronology; the current profile solver intentionally covers stationary profiled Objects only.
2. Prepare and verify a reproducible lawful Arena setup that makes successful Deflect reachable during the served browser interaction; the current fixed-seed browser scenario demonstrates the lawful failed roll, subsequent Being hit and landed-projectile feedback.
3. Continue the original matrix through carried shield/material impact profiles, Block/armor combinations, multiple same-boundary missiles, ties, terminal custody and unresolved destroyed aggregates. Expand Save/Load and fault injection across pending/before/during/after collision phases.
4. Run remaining focused R71 launcher, shield and unchanged-melee regressions at the relevant native/served boundaries. Preserve provisional profile labels and update task evidence only at verified boundaries.

## Continuation checkpoint

This execution ends **NOT YET ACCEPTED** because the original acceptance matrix still has independently executable gaps; no external dependency, missing adopted rule or other technical blocker was verified. Resume the same U-ACT-FULL-003 program at the first remaining Deflect criterion: represent and test the observer's uninterrupted awareness of the projectile across actual flight segments, including loss of sight, then demonstrate later collision after redirection. Continue the remaining native contact/shield paths and lawful served Arena walkthrough listed above; do not create a replacement assignment.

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
