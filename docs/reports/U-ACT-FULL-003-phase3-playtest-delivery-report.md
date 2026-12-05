# U-ACT-FULL-003 Phase 3 — consolidated engineering report

**Status:** Engineering closeout is complete; human interface and playtest review remains **OWNER VERIFY**. U-ACT-FULL-003 overall is **NOT YET ACCEPTED** pending that owner review. This is not Phase 2 reassessment or additional Action development. All 65 canonical Action IDs and accepted bounded DONE scopes are preserved. No push or NPC Generator repository modification occurred.

## Assignment and current state

The current assignment is the owner-directed Universe integration with the current independent NPC Generator plus completion and verification of PT-058–PT-068 in the original tactical-interaction-and-feedback assignment. The Arena now generates and loads against the current public Generator API, and the final production scenario package and complete integration suite pass. Engineering work returns to the OWNER VERIFY boundary.

### Problems corrected

- **Current NPC Generator integration:** Previous Arena initialization depended on retired Arena-specific APIs (`engine_identity`, Arena candidate/readiness builders), making production Generate fail against the current independent Generator. Universe now ingests the documented public generation API and canonical exported record. It retains the actual generated source record, facts, deterministic request/result and only provenance the Generator supplies. Native Being construction maps supported generated facts into Universe; Arena initial equipment is separately authored and labeled as Universe policy. No Generator provenance is fabricated and no sibling-repository files were changed.
- **Initial Arena loadout:** The Arena's starting Dagger and worn Armor are now realized by a bounded Universe-owned policy from native Object definitions. Generator-reported possessions remain preserved in source representation and are not mislabeled as native Arena custody. Surplus unworn armor is excluded before Object creation, custody, weight and encumbrance. Creature abilities and unsupported Generator fields are not fabricated.
- **Second weapon Save defect:** A lawful additional-sheathed-weapon fixture exercises the existing Draw mechanism and stable native Object identity. Extending it through attack, Drop and Regrip exposed Save validation rejecting a successful receipt-backed Drop of an initial Arena weapon. Validation now accepts only the matching committed successful Drop for that owner and Object, with the persisted ground position and no remaining possession/hand custody. The integrated pending Save/Load path passes.
- **Duplicate Object labels:** Hover rendering previously always concatenated designation and recognized type, producing `Ring mail · Ring mail` and `Hand Weapons weapon · Hand Weapons weapon`. Equal labels now render once; distinct native Objects and identities remain separate. The original scenario's Dagger labels also refer to one Dagger per Being, with distinct identities, not a hidden second player Dagger.

## Action closures and adopted decisions

Universe alone owns compatibility with the current public NPC Generator API. Generator-specific Arena APIs, legacy checkouts, downgrade, compatibility shims for retired APIs, Generator writes and backward-compatible Arena Save migration are prohibited. The current Generator output is ingested directly; generated facts are distinguished from Arena realization. Current strict Save validation, identity, deterministic continuation and unsupported-version rejection remain mandatory.

Previously adopted Action rules remain operative and were not reopened; this includes the accepted **mean-corrected lognormal** siege launch-energy distribution at 2% relative standard deviation. The canonical Action status is **65 DONE (bounded), 0 PARTIAL, 0 OPEN, 0 BLOCKED**.

PT-058–PT-068 are implemented within the original assignment. This includes observer-owned Being designations, coordinated native Combat Strategy allocation, draft/Set/Commit/Undo state, map information, nonredundant descriptions, committed-event audiovisual presentation, surplus armor filtering, and lawful access to an additional weapon through the existing authored-sheath Draw. PT-065 presentation consumes native committed events and observer-owned evidence, does not advance time or consume simulation RNG, is silent on ordinary Load/rerender, and separates live deduplication from explicit replay consumption. Actual subjective browser, pointer, and audible playback review remains OWNER VERIFY; automated shipped-JavaScript/native verification is evidence, not a claim of human playtest.

General Retrieve Object and Stow Object Actions, container geometry, carrying feasibility, attachment, storage capacity and accessibility remain future objectives. No retrieval timing or additional physical model is invented. The independent NPC Generator and excluded NPC Generator measurement/Being-JSON tasks were not changed.

## Consolidated owner playtest delivery

All **17** current-format starts were regenerated from the final Arena implementation using the documented production HTTP Generate and Save routes. A separately freshly launched production server loaded each archive, returned its active time-zero view with the 65-Action catalog, and saved it byte-identically immediately after Load. No compatibility validation was relaxed. Scenario 00 has 11 immediately actionable entries and 54 unavailable entries with exact reasons in [the current availability snapshot](scenario-00-action-availability-current.json). After the native target preview, the shipped control set reflects 17 actionable entries. Scenario 00 includes one Arena Dagger and one worn Armor per Being; no surplus unworn armor or second player Dagger is present. The seven original historical projectile archives are checked byte-identically by the permanent gate.

## Verification record

- **Focused integration:** current Generator adapter and native Being construction; Arena initialization and deterministic same-input generation; current format Save/Load; strict schema and observer privacy; shipped-JavaScript feedback, Set/Undo/Commit, selector, hover and DOM integrity; additional weapon Draw/attack/Drop/Regrip/pending Save/Load; and the production scenario-00 controls.
- **Delivery:** production Generate/Save/Load/Save for all 17 starts after the last source change, plus fresh-server delivery regression for 17/17.
- **Static/source checks:** `compileall`, actual shipped inline JavaScript `node --check`, harness `node --check`, and `git diff --check` pass.
- **Full regression:** the final full integration run from `tests/`, using the current Generator and absolute `PYTHONPATH`, completed with **2,665 tests, zero failures and zero errors** in **2,617.783 seconds**. The preceding complete run surfaced one nondeterministic legacy exertion-test assertion: ability 20 is checked with strict `>` against a random d20, so a roll of 20 correctly fails. The test now pins the die to 19 and passes independently; no simulation code or rule changed. Complete raw output from the superseded one-failure and earlier diagnostic runs remains in local temporary artifacts named `uact-pt058-full-integration-final-final.log` and `uact-pt058-full-integration-final-correct-cwd.log`; neither is presented as the final successful run.
- **Permanent gate:** `python tools/check_uact_delivery.py --report` is run at final boundary. The gate verifies 65 canonical IDs/statuses, timing/report structure, retained bounded scopes, original archive hashes, and core persistence/R63 invariants; it supplements, and does not replace, functional verification.

### Current Generator and Arena realization evidence

The read-only sibling inspection confirmed that the current public API is supplied by `npcgen.api`, including `generate`, canonical record export, and `default_rules`. Universe validates and stores the canonical current record and maps supported race, age, physical values, abilities, classes, skills and possessions without labeling Universe policy as Generator output. Generated facts that are unsupported by native Encounter fields remain in the source record instead of being dropped or falsely realized. Stable Arena/native IDs are independently generated; Generator source provenance is only stated where supplied. Deterministic same-request source output and independent native identity are tested. The adapter and production generation use the current installed sibling checkout; no legacy API or compatibility branch exists.

## Execution record

- Authoritative assignment: [tactical interaction and feedback](../assignments/U-ACT-FULL-003-phase3-tactical-interaction-and-feedback.md); SHA-256 `d7b33e7f4e509f90d3564ee06322bdaa7339dde8a3e8393401ec3a2240b97da0`, verified before implementation and again at session resumption. Its contents remain verbatim.
- Repository root, branch `main`, entry HEAD `779160f678525c77b5f16fa3ec0e3d507d053358`. The worktree/index contained pre-existing staged, unstaged, moved, deleted, and untracked files; they were preserved without reset, clean, stash, or whole-index staging. The shared index was left untouched through an isolated temporary index.
- Code checkpoint at task entry: `779160f678525c77b5f16fa3ec0e3d507d053358`.
- Engineering closeout commits: `b1e7eb486c051761abcb55616984d3e9f8be37b8`
- Start: `2026-12-05T17:37:49-03:00` | End: `2026-12-05T19:54:11-03:00` | Elapsed: `PT2H16M22S`.
- Prior resumed session start: `2026-12-05T16:02:18-03:00`; its active duration is not recoverable from its durable checkpoint.
- Assignment-directory cleanup was already present in the entry worktree; original assignment files were preserved verbatim. No full report archive or unnecessary test output was added to the repository.
- Local raw test/regeneration logs remain outside Git. No push.

## Acceptance matrix and remaining boundary

The [atomic requirements closure matrix](U-ACT-FULL-003-phase3-requirements-closure-matrix.md) retains PT-001–PT-057 as coordinator-accepted R82 baseline without asserting historical test output as new evidence, and records per-criterion current evidence for PT-058–PT-068. The canonical Action matrix remains 65 DONE (bounded), 0 PARTIAL, 0 OPEN and 0 BLOCKED. There is no remaining owner rule or engineering dependency for this assignment. The only requested next step after engineering completion is owner verification of actual browser layout/pointer interaction, audible playback and gameplay feel.

**Regression disposition:** corrected one nondeterministic legacy test fixture; the final complete integration suite passed 2,665/2,665 with zero failures and errors. Earlier diagnostic output remains preserved and is superseded as stated above.

**Termination status:** COMPLETE. Engineering work and verification are complete; owner-facing browser, pointer, audible-playback and gameplay review remains OWNER VERIFY. No push occurred.
