# Arena Observation and Movement presentation — Revision 80

**Adopted:** 2026-12-02 by the owner. This revision records PT-038–PT-048 and governs the bounded Arena observation and movement presentation. It preserves R79 Delay, action availability, atomic replacement, native movement, observer-owned evidence, and current-format Save/Load.

## PT-038 — Read-only actions targeting an inspected Being

An inspected Being's `Your Actions targeting [Being]` section is a collapsible, read-only summary of committed Actions by player-controlled Beings that target that identity. Each row identifies its actor, Action, instrument when applicable, and the remaining time or scheduled resolution boundary. An empty summary states that no such committed Action currently exists. This section appears before that Being's own observer-limited apparent Actions. It must not contain an Action catalog, draft, resource allocation, or editable composer. A player's own Being popup continues to expose that player's Actions and resources. Opponent activity remains limited to evidence available to the observer.

## PT-039 — Observer-owned Facing, travel direction, movement category, and posture

For an observed Being, Facing, travel direction, movement category, posture, and position are separate observer-owned facts. Facing is the observed hex orientation; travel direction comes only from an observed adjacent-hex motion interval. A stationary Being is distinguished from a Being with unknown or stale motion. Movement category is shown only when supported by observed motion. Current and last-known evidence are labeled with their observation time. Native movement destinations, schedules, and private plans are not observation evidence.

## PT-040 — Consistent observed equipment and hands

The interface presents one observer-evidence projection for visible equipment, hand occupancy, wielding, and readiness. When evidence identifies an Object as held or wielded in a particular hand, the Hands section uses that same Object and hand. Unknown laterality remains unknown, and an empty hand is shown only when directly established. Hidden Object identity, type, name, and equipment state remain private.

## PT-041 — Follow uses current evidence

An Object-targeted Follow tracks persistent Object identity from the latest committed observer evidence. At each committed observation boundary, the displayed tracked destination immediately reflects the newly observed position; the next movement interval uses that same evidence. A completed interval is not retroactively changed. A fixed Location destination never moves with an Object. Follow stopping distance uses the following Being's own unarmed Touch reach; attack-associated approach uses the applicable selected weapon reach. Follow can target a Being or a non-Being Object. If observation is lost, movement retains only the last-known position and labels the tracking state stale. Existing explicit movement precedence and lawful movement restrictions remain.

## PT-042 — Distinct Location and Object movement intent

The Arena presents a fixed two-dimensional hex Location destination separately from an Object-targeted movement intention. An Object target is designated by observer-evidenced identity and retains native precise coordinates; coordinate coincidence does not turn one intent into the other. The player-facing title shows committed Action and target/timing separately from active movement category and its Location or target name. The interface does not reveal an opponent's hidden destination. Existing current-format Save/Load, pause-in-reach, loss-of-tracking, cancellation, and independent lawful movement behavior remain.

## PT-043 — Display precision

Presented metric position and velocity values use at most one decimal place and avoid negative zero when practical. Formatting does not round, replace, or otherwise change authoritative native R63 spatial values.

## PT-044 — Perceived Action outcomes in Observation History

The observer's Observation History may show a committed Action outcome only when the Action and relevant participants were supported by that observer's evidence at the committed boundary. A row identifies the Action, actor, target, instrument when observed, outcome, and damage to each affected Being, armor, shield, weapon, or Object only to the extent supported by the observer evidence and native committed effects. It uses committed native facts and observer evidence; JavaScript does not reconstruct damage and public presentation does not read unrestricted Reality. A successful melee strike is shown as a hit; a missed result is shown as its committed outcome. Perceived injury category follows PT-045. If an exact detail is not perceptible, it remains unknown or qualitative. Simultaneous aggregate damage is not divided among Actions without native attribution. Existing observer history is not retroactively expanded. Current-format Save/Load and deterministic continuation do not duplicate History rows. Redundant action-result narration below the map is removed; errors and transaction feedback remain.

## PT-045 — Categorical injury

For a Being with positive maximum hit points, injury loss percentage is calculated from the native current and maximum hit points before display rounding:

`100 × max(0, maximum hit points − current hit points) / maximum hit points`.

Less than 5% is **essentially unaffected**; 5% to less than 20% is **slightly wounded**; 20% to less than 70% is **wounded**; 70% or more is **heavily wounded**. Negative hit points remain in the highest injury category. Death, unconsciousness, and subdual are displayed separately. Recovery can lower the category. The category is shown in Conditions, hover, and History only when supported by the observer's evidence. Opponent raw hit points remain private. Injury categorization requires no additional random roll.

## PT-046 — Map hover

Pointer hover on the map and observer-evidence list presents the relevant Being's evidenced position, current committed Action and remaining boundary, movement, and observed condition. Player and opponent Beings are supported. Leaving the marker removes the hover; clicking continues to open the inspector. Hover is refreshed when the map redraws or the Being moves, uses only observer-owned information for opponents, and does not block marker selection.

## PT-047 — Player title reflects committed activity

An idle player Being title reads `[name] (select an action)`. A committed Action shows its target and actual remaining time or resolution boundary; active movement appears separately as `Move: [category] → [hex/location or target name]`. Draft text is never presented as committed state. After resolution or cancellation, the title returns to its current committed activity or idle label. R79 Delay remains unchanged.

## PT-048 — Canonical Action labels

All 65 canonical Action controls use their canonical present display names with the first letter uppercase, stable Action IDs, and adopted grouping/counts. Available controls remain bold green and unavailable controls bold gray. The catalog filter and independent per-Action selector behavior remain. Action rows do not add a separate `Target` label, status word, or timing suffix.
