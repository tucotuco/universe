# Adopted Arena playtest corrections — PT-022–PT-030 (2026-12-01)

**Authority:** Owner-adopted Arena behavior and interface requirements for the U-ACT-FULL-003 Phase 3 increment. These corrections preserve the current R78 Action rules and add no generalized collision or perception system.

## Intent-driven movement and ordinary obstruction

- A fixed destination is selected with separate map-bounded horizontal and vertical hex-coordinate controls. Authoritative continuous Cartesian position remains unrounded.
- A Follow intention names only an Object or Being currently perceived by the observer, through an opaque observer-owned handle. The native plan retains the target's stable identity and selected/default movement rate. Each committed movement interval uses current observer evidence; loss of current evidence retains only the last lawful position and is shown as loss of tracking. Save/Load preserves the plan and deterministic continuation.
- A reach-dependent melee Action establishes an associated native approach to that declared Being target, using the Action's actual adopted reach and the selected/default movement rate. The approach uses observer evidence, shares ordinary movement and occupancy constraints, and ends when the Action resolves or is cancelled. It does not guarantee contact or a hit, extend the Action, or apply to Shoot, Throw, or other attacks without adopted physical reach.
- A lawful movement intention hindered by an occupied Being hex commits the Encounter second, stops at the last physically lawful continuous position, retains the intention where appropriate, and records an observable obstruction outcome. Invalid declarations and exceptional transaction failures remain fail-closed. No overlapping occupancy, passage through immovable obstacles, or new collision physics is adopted.
- Replacing unfinished Actions is a single native scheduling transaction. Preview evaluates resource and compatibility constraints with selected unfinished reservations excluded, without changing time, RNG, or committed state. Successful replacement records cancellation and releases the replaced reservations and associated approach. Invalid replacement leaves the old commitments intact. Completed effects and elapsed time are not rolled back. A committed multi-Action Choice must be replaced as a whole.

## Arena presentation and commitment

- Action buttons contain the canonical Action name; enabled state and distinct selected state communicate availability and draft selection. Explanations retain useful eligibility and timing details. Target and parameter drafts remain independent per Action.
- Set validates and commits through the native Action path, keeps the popup open, refreshes the committed baseline, and does not advance time. Undo restores only edits after the most recent successful Set or Commit. Commit uses the same path and closes on success. Failed submission preserves the draft; dismissal creates no Action.
- The player's current Action title and hover may show each currently committed Action's discernible target and exact scheduled resolution boundary. Other Beings' Action timing is an observer-supported estimate only. Future intentions and hidden targets are not projected.
- Every displayed spatial position and velocity component uses one decimal place; native state, Save data, and diagnostics retain full precision.

## Explicit unresolved rule value

The adopted Encounter rules define reach for particular Actions, but do not establish a general ordinary contact reach for a target-free Follow intention. Until an owner adopts such a value, Follow must not claim generic reach. The current implementation continues lawful approach, reports this limitation, and treats only exact co-location as established contact. This does not affect a melee-associated approach, which uses its selected native Action's adopted reach.

## Scope exclusions

No general perception/statistical model, new collision resolution, hidden-target tracking, automatic ranged approach, extra Action, attack extension, compatibility migration, or change to other bounded Action scopes is adopted here.
