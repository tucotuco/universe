# Owner-adopted NPC Generator and Arena integration direction

**Adopted:** 2026-12-05 by the owner as an implementation boundary for U-ACT-FULL-003 Phase 3.

The NPC Generator is an independent project. Universe is wholly responsible for compatibility with its current public API and output representation. The Generator has no obligation to expose Arena-specific APIs or preserve compatibility with Universe.

Universe must ingest the current public Generator contract directly. It must not modify the Generator, select a legacy checkout, downgrade the dependency, preserve a retired Arena-specific API through a compatibility layer, or add backward-compatible Arena Save migration.

Generated facts and Arena realization are separate authorities. Preserve the actual canonical Generator output and deterministic request/result semantics. Record Generator version/rules provenance only when the public Generator supplies that information. Do not fabricate Generator provenance or label Universe-owned initial equipment, Arena policy, or native Encounter state as Generator output. Arena initialization may map supported generated facts into native Being state and apply explicitly Universe-owned realization policy.

This direction does not authorize generic retrieval/storage mechanics. General Retrieve Object and Stow Object Actions, container geometry, physical carrying feasibility, attachment, storage capacity, and accessibility remain future development objectives. Do not invent retrieval durations or require those systems for the current lawful Draw pathway for a weapon with explicit sheath provenance.

This is a bounded Universe integration and provenance decision. It does not change NPC Generator output, adopted Encounter mechanics, canonical Action identities, or current-format persistence requirements.
