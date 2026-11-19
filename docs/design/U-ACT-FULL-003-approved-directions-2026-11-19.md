# U-ACT-FULL-003 — Approved ranged-combat design directions (2026-11-19)

**Status: USER-APPROVED DIRECTION ONLY — NOT AN OPERATIVE NEW COMBAT RULE.**

**Provenance:** The user explicitly approved Option 1 for each of the three decision clusters in `docs/design/U-ACT-FULL-003-decision-brief.md` during Universe 10 coordination. The coordinator had specified that this approval would adopt the *directions*, **not yet unspecified numerical values or collision formulas**. This record is intended to prevent either losing that decision or overstating its scope.

## Approved directions

1. **Shoot — per-launcher/ammunition profiles.** Support explicitly specified launcher/ammunition pairs, with a launch speed or fully specified flight profile, release point/boundary, persistent ammunition identity and custody through outcome, and an explicit choice of applicable trajectory model. Unspecified pairings remain unsupported/fail-closed. The approved *approach* does not provide a speed, release timing, loading/reloading mechanics, or custody rule by itself.
2. **Deflect and Missing — continuous world-space displacement and awareness.** Establish a trajectory-relative 3-D d8 direction frame and physical miss displacement derived from attack margin plus explicit target extent; require observer-owned proof of continuous awareness of the relevant pre-Deflect path, refusing unknown occlusion/awareness. The approved *approach* does not provide the mapping, distances, target extents, proof algorithm or physical terminal/custody result.
3. **Throw at Objects / physical cover — geometry-gated targeting and first contact.** Require explicitly represented world-space Object geometry, position, target-size profile and attended state; connect adopted ranged attack and Object damage/saves where specified, with explicit continuous first-contact and projectile terminal consequences. Do not create Object hitboxes from display hexes or generic dimensions. The approved *approach* does not select collision stop/pass rules, damage/saves details for ambiguous cases, incidental-contact effects or target-size cutoffs.

## Authority and status boundary

- Current adopted Encounter rules and supplements remain authoritative for simulation mechanics; no existing revision is silently changed by this design-direction approval.
- Any *new* numerical speed, distance mapping, release/custody, Object collision/damage, or uncertainty convention must be written as a proposal and separately submitted for adoption **before** it controls actual native Action outcomes.
- `U-ACT-FULL-003` remains the only ACTIVE/PARTIAL program; `U-ACT-017` Shoot and `U-ACT-029` Deflect remain blocked on unspecified operative facts, while `U-ACT-022` Throw remains partial. `U-ACT-GATE-001` remains FUTURE/unpassed. `TASKS.md`, not this record, governs current task status.
- Reuse existing native Throw, tower panel, common-snapshot resolution, observer privacy, atomic rollback and fresh-process persistence. Refuse unsupported or unrepresented combinations without consuming committed RNG or mutating state.

**Next step:** `docs/assignments/U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md` directs Codex to implement a lawful geometry-only foundation where possible and draft a complete, clearly labeled *not-yet-adopted* operative specification for user review.
