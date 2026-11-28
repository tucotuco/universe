# Adopted Encounter mechanics — Revision 75

**Owner decision date:** 2026-11-28
**Status:** Adopted by the rules owner. This supplement adds the generalized physical Grip and Rope lifecycle below. R74 remains controlling for Pull force, stochastic variation, traction, friction, stopping, and the bounded one-axis coupled solver.

## 1. Generalized physical Grips

**Grab establishes a persistent physical Grip on an Object, including a Being.** A Grip is a represented physical connection and does not inherently transfer possession or custody. Preserve the distinct applicable resolution rules for Grab Being and Grab Object. Multiple Beings may hold independent Grips on the same Object. A free Object may be gripped even when it is too heavy to Pick up; Grab does not perform the Pick up custody transfer or its capacity/timing procedure.

**Release grip** terminates the designated physical connection. Preserve the distinct Pick up, Wrest, and Break hold mechanics, and preserve automatic Hold maintenance. Releasing a Grip does not imply dropping or transferring an Object unless another adopted Action separately does so.

## 2. Rope and ordinary hand-held tug-of-war

A Rope is a persistent Object with represented length, mass, tensile strength, Grip locations, and slack/taut state. Ordinary hand-held tug-of-war uses existing Grab, Pull, and Release grip Actions. Tying a Rope to another Object through knots, fasteners, or other joining mechanisms is deferred.

For a taut, inextensible, one-axis tug, apply R74's coupled-system equation and constraints: participants and Rope move as one system; external ground forces determine acceleration; internal tension is not counted twice. Validate tensile strength, Grip limits, support, muscle limits, and transition between slack and taut states. Model slipping/dragging through coupled constraints; do not independently teleport participants.

## 3. Pull variation and deterministic motion

In every second of a continuing Pull contest, independently sample each participating Being's uniform force variation `epsilon ∈ [-0.01,+0.01]`. Apply it to nominal force, then enforce physical traction, Grip, and Rope tensile limits. Combine applied vectors before solving Object or Being motion. Apply R74 static/kinetic friction, rolling resistance, continuous displacement, and stopping without reversal. Preserve atomic rollback, stable RNG order, and deterministic Save/Load continuation.

## 4. Preserved scope

This supplement does not change R74 force calibration or its provisional numerical surface profiles; does not merge Grab, Pick up, Wrest, Break hold, or Release grip; does not add Rope joining mechanics; and does not revise the invariant Action catalog. Preserve all previously accepted bounded Action scopes unless concrete evidence supports reopening them.
