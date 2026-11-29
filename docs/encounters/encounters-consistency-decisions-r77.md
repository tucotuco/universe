# Adopted Encounter mechanics — Revision 77

**Status:** Adopted by the owner on 29 November 2026 for Phase 1 closure of U-ACT-FULL-003.

## Bull Rush momentum transfer

On successful initial Bull Rush contact, the attacker and defender enter coupled axial motion. Let `mA` and `mB` be their actual moving masses, including carried equipment; let `uA` and `uB` be their pre-contact velocity components along the Bull Rush axis. Their common axial velocity is

`v = (mA × uA + mB × uB) / (mA + mB)`.

For example, a 90 kg attacker moving at 3 m/s contacting a stationary 45 kg defender gives both a 2 m/s axial velocity. This transfer conserves axial momentum. The existing Strength contests and modifiers determine whether contact/continuation succeeds; they do not supply additional momentum or a force model.

Each successful one-second continuation contest maintains the coupled motion and its momentum. A continuation does not repeat the collision or add momentum. Failure or tie ends the coupled Bull Rush. It does not erase either Being's velocity: subsequent motion and stopping follow applicable movement and stopping rules. Preserve Yield, Charge continuation, lawful occupancy, obstruction handling and R63 authoritative spatial precision. Do not add sustained compression, a Grip prerequisite, or Pull's force model. Concerted and mounted extensions remain outside this bounded Action closure.

## Unified Ready Object

Ready Weapon and Ready Object are one native Ready Action, retaining stable Action ID `ready-object`. Readiness preparation and its timing are properties of the actual Object and use-dependent operation. Existing weapon preparation durations and applicable modifiers remain in force. Zero preparation is distinct from unknown preparation; an Action never has zero duration. An Object whose preparation requirement or timing is unknown cannot be made Ready until those properties are defined.

Preserve separate Draw, Pick up, Nock, Span crossbow and Load crossbow Actions and their existing timing/resource rules. Ready retains its native prerequisites, scheduling, resource reservation, completion, consumption, invalidation, Delay and persistence semantics.

Throw follows the controlling R76 rule: preparation and release are included in the Throw Action's duration. A separate Ready Action is not required before Throw, and Throw preparation is not counted a second time. Weapon Throw uses the adopted ranged-attack timing where applicable; generic Object Throw retains its adopted weight-based timing and minimum one-second release.

For Object types without an adopted preparation property, the implementation records proposed values separately from adopted rules. Such proposals are not operative until explicitly approved. Until then, unknown preparation remains distinct from no preparation and the native Action fails closed.

## Search of Objects and areas

The existing deliberate six-second Search Action may search an explicitly authored, reachable or examinable Object or area. Each candidate has explicit Search premises and an applicable discovery difficulty (the adopted default remains DC 15 when none is specified). The searching Being need not select or know an undiscovered Object's identity.

Reality remains independent of each observer's Awareness and Observation. Success publishes only appropriate evidence to the searching observer. Failure publishes no hidden identity or property. Native scheduling, resolution, Arena access and deterministic Save/Load apply. This bounded extension does not require a general statistical generation or perception subsystem.

## Authority

This supplement changes only the stated ordinary Action behavior. It does not adopt speculative Object preparation times, general perception, environmental propagation, mounted or concerted Bull Rush, or deferred material/terrain mechanics. R63 continues to govern authoritative spatial precision.
