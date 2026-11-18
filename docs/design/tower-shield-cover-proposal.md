# Tower-shield ground-cover model — adopted parameters

**Status:** adopted by the user on 2026-11-18; controlling supplement: `docs/encounters/encounters-adopted-supplement-2026-11-18.md`.

The shield is planted at the wielder's post-movement position after a two-second Action. Its same Object ID becomes a vertical, opaque panel extending five feet upward from the ground. The reviewed implementation model uses a 2.5-foot width centered at the anchor. The player chooses one of the three 12-way headings in the actor's forward sector. The panel remains at that facing when its wielder turns; reorientation is a separate two-second Action.

Use continuous 3-D path intersection. For the currently supported Throw Action, evaluate the exact ballistic curve before the target and use the ordinary size-5 shield interception and durability procedure when the path intersects. Keep one shield per attack, separate shield identity/durability, and simultaneous common-snapshot settlement. Placing the tower removes borne protection; pickup restores the same Object identity and clears its panel geometry.

For missile combat, the planted shield is an obstacle. A represented missile path that intersects the panel stops there and applies the ordinary size-5 shield durability consequence. This does not supply a hit/miss result against a target behind the panel. The native Action registry currently has no general launched-missile attack contract, so this collision is available only to a future/explicitly classified missile flight with authoritative path and damage facts; absent those facts the resolver refuses safely.
