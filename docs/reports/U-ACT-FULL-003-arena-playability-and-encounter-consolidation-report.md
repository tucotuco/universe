# U-ACT-FULL-003 — Arena playability and Encounter consolidation

## Progress toward the Universe goal

U-ACT-FULL-003 remains the sole ACTIVE/PARTIAL program. Existing ranged-combat work remains supported by its focused native and HTTP reports. This execution reconciled the current effective Encounter sources into one regenerable read and brought the hand/equipment gaps into the active progress view. It did not complete the ordinary generated-Arena equipment workflow; the program remains open.

## Problems first

- **Verified implementation gap:** native R64 `PickUpAction` succeeds by adding the Object ID to `Being.possessions`; `atomic_publication` sets `parent_container_id` and clears spatial state, but assigns no hand. This conflicts with the 2026-11-22 owner-directed requirement that newly acquired Objects occupy suitable available hands or stay on the ground. The owner direction is the intended product behavior; the operative R64 text and current native implementation still need a formal rules reconciliation and code change.
- **Verified implementation gap:** no native voluntary Drop Action was found; `DropObjectEffect` is currently used for projectile/drop settlement and does not provide a player-declared Drop Action. The Arena cannot free a Dagger-occupied hand through an ordinary user action.
- **Verified implementation gap:** represented `body_parts` record hand occupancy, but there is no independent native functional/disabled-hand fact. New hand capacity, reservation, load/pickup suitability, persistence and owner UI are not implemented as one model. Ground-picked weapons have no supported lawful wield transition; existing `ReadyWeaponAction` is a two-second Draw from an authored sheath.
- **Rule decisions still pending:** Drop, same-Being regrip and bow-nock durations have no adopted timing. The supplied direction asks for a reviewed provisional convention but does not set its number. A bow's two-hand custody/readiness representation and launcher-owned arrow binding also need an explicit persisted data contract. These proposals are isolated in the pending decision packet; they are not called operative.
- **Verification limit:** native CUA inventory found no browser session and reported the native pipe unavailable. No human Arena click-through was possible. This execution did not run behavioral tests for the incomplete hand workflow.

## Accomplishments

- Added a regenerable, verbatim consolidated read of the adopted R61 baseline, effective R62/R63/R64/R65/R67/R68/R69/R70 supplements, R62 issue supplement, and the adopted 2026-11-15/18 shield supplements. It makes current precedence clear, preserves source provenance, excludes historical R66 as operative rules, and excludes pending archery rules.
- Added a distinct decision/adoption packet for owner-directed hand/equipment behavior. It separates adopted rules, approved-in-substance direction, actual code gaps, proposed numeric conventions, an end-to-end bow example and unresolved data-contract questions.
- Updated the Encounter index, sole `TASKS.md` program row, and derived `ACTIVE-PROGRESS.md`. U-ACT-FULL-003 remains the only ACTIVE/PARTIAL program.
- Archived the superseded U-ACT-FULL-003 playable-delivery assignment as `SUPERSEDED / NOT ACCEPTED`; it had been supplied untracked, so the archive preserves the file content without claiming prior Git history. The archived assignment remains an untracked user file, intentionally excluded from the scoped commit to preserve its original trailing whitespace unchanged. Its engineering report remains active and unaccepted.
- Built a review ZIP containing the consolidated adopted rules, pending equipment packet and the still-pending physical-archery proposal. The ZIP is a handoff copy, not a source of authority.

## Acceptance matrix

| Gate | Status | Evidence / remaining work |
|---|---|---|
| Source-of-truth and repo audit | VERIFIED | `main`, HEAD `45c0f83c2fbf6fb9c49e9f6a35246c3d34d2c8c4`, `origin/main` ref `074bed5c9a7ecdee1d4f77acc87ffa3402adbe71`; preserved all pre-existing staged and unrelated untracked paths. |
| Consolidated adopted Encounter read | VERIFIED (documentation) | `docs/encounters/operative-encounter-rules-r70.md`; reproducible with `python docs/encounters/tools/build_operative_rules.py`. |
| Pending equipment/archery decisions separated from rules | VERIFIED (proposal only) | `docs/design/U-ACT-FULL-003-arena-equipment-adoption-packet-2026-11-22.md`; physical archery remains unadopted. |
| Prior unaccepted assignment archive | VERIFIED | `docs/assignments/archive/U-ACT-FULL-003-PLAYABLE-DELIVERY-AND-REPORT-ARCHIVE.md`, labelled superseded/not accepted in archive index. |
| Generated Arena ordinary Drop → pickup → wield → bow nock → Shoot | NOT IMPLEMENTED | No native Drop Action or hand-aware pickup/wield path; requires continued implementation. |
| Hand injury, bulk/two-hand pickup, crossbow hand constraints and readiness custody | NOT IMPLEMENTED / NOT VERIFIED | Current body-parts representation has no functional-hand state; assignment criteria remain open. |
| Hex-background observer-safe list and recognition | NOT IMPLEMENTED / NOT VERIFIED | No human UI session; layered hex listing and broad/fine recognition work remain. |
| Native persistence and rollback for new hand Actions | NOT IMPLEMENTED / NOT VERIFIED | No new hand Actions or state were added. |
| Human browser acceptance | MANUAL VERIFY | CUA found no browser and native pipe unavailable. |
| Program completion/coordinator acceptance | OPEN | Keep U-ACT-FULL-003 ACTIVE/PARTIAL; no acceptance claimed. |

## Rule status

R61 through effective R70 and the adopted 2026-11-15/18 shield decisions are included in the consolidated read without changing source rules. The 2026-11-22 direction is retained as owner-approved design requirements. Drop/regrip/nock timings, the bow two-hand state contract, and unspecified crossbow load cadence remain proposals. The 2026-11-20 physical-archery proposal remains pending and was included in the ZIP only as a clearly named proposal.

## Tests and verification

- `python docs/encounters/tools/build_operative_rules.py` — PASS in 0.17 s; generated 15 adopted source sections. SHA-256 of output: `e99e46771f6a17ef768ba324920c1cc71f6ef7b2b6731a09f8a63455b886c399`.
- `python -m compileall -q docs/encounters/tools/build_operative_rules.py` — PASS in 0.18 s.
- `git diff --check` — PASS in 0.02 s; isolated staged diff check and `python tools/check_publication_safety.py --staged` — PASS (9 reviewed paths, 0 findings).
- No native or browser behavior tests were run; this change set is documentation and archival metadata only.
- Browser evidence: MANUAL VERIFY unavailable. CUA returned running Chrome/Brave apps but no browser control surface and `native pipe path unavailable`.

## Changes, state and next

The relevant program state is **U-ACT-FULL-003: ACTIVE/PARTIAL before → ACTIVE/PARTIAL after**. No new task ID or second task register was introduced. `TASKS.md` and `ACTIVE-PROGRESS.md` now point at the current assignment and describe the verified gaps. The program must continue through native Drop, hand availability/injury resources, hand-aware pickup/wield, bow/crossbow readiness, observer-safe hex interaction, persistence, and integration acceptance.

**Commits:** `df0e8f57e900c03d74a939aa8d8672858842643e` (`Consolidate adopted Encounter rules and hand decisions`), followed by a report-evidence commit. Both use isolated indexes; the pre-existing user index is preserved. No push occurred. Local `main` remains ahead of local `origin/main`; the remote-tracking ref is a local snapshot only.

**Execution interval:** Start was not recorded at assignment entry. First contemporaneous timestamp: `2026-11-22T21:53:54-03:00`. End and elapsed from that recorded point will be recorded after the report-evidence commit immediately before closeout. This recorded interval is a lower bound on active execution time.
