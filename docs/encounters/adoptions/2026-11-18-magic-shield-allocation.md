# Numeric magic-shield allocation adoption — 2026-11-18

The user adopted the documented +1…+5 numeric magic-bonus property for magical weapons and shields and accepted the proposed allocation mapping after reviewing a +3 Medium Block example.

- Each magical weapon/shield carries its numeric bonus. A legacy magical Object without a numeric bonus remains unknown and is not silently treated as +0.
- Each Action using a magic shield may allocate no more points than the shield bonus. A point assigned to size reduces effective size by one; a point assigned to timing shortens the Action by one second; each result floors at one. Unused points have no effect. Choices are persisted with the Action.
- Example: a +3 Medium shield ordinarily takes 3 seconds to Block. Allocate 1 size point and 2 timing points: effective size 2, Block duration 1 second. Active Block's usual +1 interception and +2 damage stopped remain. Durability uses effective size 2. Passive allocation is a zero-time response, so its applicable allocation is to size only.
- Nonmagical weapons cannot damage magic shields. A magical weapon damages a magic shield only when its numeric bonus is at least the shield's bonus. This comparison governs durability, not protection.

The underlying Revision 61 rule is `docs/encounters/encounters-working-draft-adopted-r61.md`, Shields, “Magic shields”. This adoption supplies the missing point-to-unit mapping and explicit native data requirement; it does not alter the underlying rule.
