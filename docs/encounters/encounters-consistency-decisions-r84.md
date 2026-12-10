# Revision 84 — coherent multi-type armor penetration selection

**Status:** Adopted by the owner on 2026-12-09 without modification to the proposed rule.

## Armor penetration choice

When one weapon motion lists multiple applicable damaging penetration types, evaluate each type as a single coherent profile against the same incoming damage and the same pre-settlement armor state. For each profile, use that type's authored hardness and stopping power together to determine prospective armor durability damage and damage passed to the wearer under the existing armor rules. Select the profile that, in order:

1. Maximizes damage passed through the armor to the wearer.
2. Among equal wearer damage, maximizes damage to the armor's durability.
3. Among identical consequences, selects the first applicable penetration type in the weapon motion's authored order.

This is a comparison of consequences, not independent selection of hardness and stopping power. Evaluation does not mutate candidate state, draw additional random values, split one blow, or apply effects more than once. The selected profile alone participates in ordinary settlement. Critical bypass, magic, shields, and other adopted armor interactions remain unchanged.

This decision resolves the previously failing closed equal-stopping/different-hardness case. The precise PT-096 candidate examples remain coverage evidence: Dagger P/S against Studded leather with damage 2 selects P (hardness 5, stopping power 1), producing armor loss 0 and wearer damage 1. Against Normal clothing P (4/0) versus S (0/0) and damage 2, S is selected for wearer damage 2 and armor damage 2. When both profiles fully stop damage but cause different armor loss, the profile causing greater armor loss wins. Only an exact consequence tie falls back to authored order.

## Scope

This rule applies to the existing penetration profiles and damage consequences. It creates no new penetration types, damage, rolls, armor attributes, or timing. Revision 83's provisional geometryless non-Being Object passability remains in effect. Other Phase 3 criteria and human owner playtesting remain separate acceptance boundaries.
