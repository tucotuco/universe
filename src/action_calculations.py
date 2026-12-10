"""Native calculation kernels shared by live Actions and inactive proposals.

No world access or effects. Callers own the supplied dice/check/save functions.
"""
import math
from collections.abc import Mapping


def attack_hits(roll, attack, defense, difficulty):
    return roll + attack - defense >= difficulty


def saving_throw(roll, difficulty, experience_modifier):
    return roll == 20 or (roll != 1 and roll >= difficulty - experience_modifier)


def hit_outcome(difficulty, roll, hits, target_save, actor_save):
    value = roll('1d20')
    if value == 20:
        confirmation = roll('1d20')
        if confirmation == 20:
            return 'critical' if target_save(difficulty) else 'fatal'
        return 'critical' if hits(confirmation, difficulty) else 'normal'
    if value == 1:
        confirmation = roll('1d20')
        if confirmation == 1:
            return 'hit self'
        if not hits(confirmation, difficulty):
            return 'spectacular miss' if actor_save(difficulty) else 'drop weapon'
        return 'miss'
    return 'normal' if hits(value, difficulty) else 'miss'


def armor_impact(damage, defenses, penetration):
    """Resolve one coherent penetration profile against the armor.

    Select one coherent type by its actual wearer and armor consequences. The
    same selected type supplies both hardness and stopping power.
    """
    _, hardness, stopped = armor_penetration_profile(
        defenses, penetration, incoming_damage=damage)
    return max(0, damage - hardness), max(0, damage - stopped)


def armor_penetration_profile(defenses, penetration, incoming_damage=0):
    """Return the profile maximizing (wearer damage, armor damage), then order.

    ``penetration`` is already in authored weapon-motion order. Candidate
    consequences are evaluated without mutation on the same incoming damage.
    """
    candidates = []
    for kind in penetration.split(','):
        values = defenses.get(kind)
        if not isinstance(values, Mapping) or any(type(values.get(key)) not in (int, float)
                or values[key] < 0 for key in ('h', 'd')):
            return None, 0, 0
        hardness, stopped = values['h'], values['d']
        wearer_damage = max(0, incoming_damage - stopped)
        armor_damage = max(0, incoming_damage - hardness)
        candidates.append({
            'type': kind, 'hardness': hardness, 'stopping_power': stopped,
            'wearer_damage': wearer_damage, 'armor_damage': armor_damage,
        })
    if not candidates:
        return None, 0, 0
    # max() is stable: the first authored candidate wins an exact tie.
    selected = max(candidates, key=lambda row: (
        row['wearer_damage'], row['armor_damage']))
    return selected['type'], selected['hardness'], selected['stopping_power']


def armor_penetration_comparison(defenses, penetration, incoming_damage):
    """Return immutable-friendly evidence for the adopted consequence rule."""
    candidates = []
    for index, kind in enumerate(penetration.split(',')):
        values = defenses.get(kind)
        if not isinstance(values, Mapping) or any(type(values.get(key)) not in (int, float)
                or values[key] < 0 for key in ('h', 'd')):
            return ()
        candidates.append((kind, values['h'], values['d'],
            max(0, incoming_damage - values['d']),
            max(0, incoming_damage - values['h']), index))
    if not candidates:
        return ()
    winner = max(candidates, key=lambda row: (row[3], row[4], -row[5]))
    return tuple((kind, hardness, stopping, wearer, armor,
                  'selected' if row == winner else 'compared')
                 for row in candidates
                 for kind, hardness, stopping, wearer, armor, index in (row,))


def armor_penetration_selection_reason(comparison):
    """Describe which adopted priority selected the winning profile."""
    if not comparison:
        return 'no applicable penetration comparison'
    best_wearer = max(row[3] for row in comparison)
    wearer_ties = tuple(row for row in comparison if row[3] == best_wearer)
    if len(wearer_ties) == 1:
        return 'maximum damage passed to wearer'
    best_armor = max(row[4] for row in wearer_ties)
    armor_ties = tuple(row for row in wearer_ties if row[4] == best_armor)
    if len(armor_ties) == 1:
        return 'maximum armor durability damage among equal wearer damage'
    return 'identical consequences; first applicable authored weapon-motion type'


def shield_impact(damage, size, roll):
    intercepted = roll <= int(size) + 4
    return intercepted, max(0, damage - int(size)) if intercepted else damage


def check_succeeds(roll, rank, difficulty):
    return roll == 20 or (roll != 1 and roll + rank >= difficulty)


def run_outcome(displacement, minimum):
    return 'no_movement' if displacement == 0 else 'success' if displacement >= minimum else 'partial'


def defense_succeeds(defense_roll, defense_rank, defense_strategy,
                     attack_roll, attack_rank, attack_strategy):
    return defense_roll + defense_rank + defense_strategy >= attack_roll + attack_rank + attack_strategy


def damage_path(outcome, potential, extra, roll, shield, armor, body, *, damage_dice=1,
                weapon_damage_multiplier=1.0):
    """Distribute native ordinary/critical/self-hit damage through supplied sinks.

    Sinks may publish legacy effects or collect immutable proposals. Critical
    extra die is rolled before protection and bypasses both protection layers.
    Fatal has deliberately no ordinary damage path.
    """
    if outcome not in ('normal', 'critical', 'hit self'):
        return
    if type(damage_dice) is not int or damage_dice < 1:
        raise ValueError('damage_dice must be a positive integer')
    if (type(weapon_damage_multiplier) not in (int, float)
            or not math.isfinite(weapon_damage_multiplier)
            or weapon_damage_multiplier <= 0):
        raise ValueError('weapon damage multiplier must be finite and positive')
    ordinary = math.floor(sum(roll(f'1d{potential}') for _ in range(damage_dice))
                          * weapon_damage_multiplier)
    critical = roll(f'1d{potential}') if outcome == 'critical' else 0
    critical = math.floor(critical * weapon_damage_multiplier)
    body(armor(shield(ordinary + extra)), critical)


def least_armor_defense(defenses, penetration, attribute):
    values = []
    for kind in penetration.split(','):
        if kind not in defenses or attribute not in defenses[kind]:
            return 0
        values.append(defenses[kind][attribute])
    return min(values, default=1000)


def melee_path_status(distance, reach, path):
    if distance is None or distance == 0:
        return 'unplaced', distance
    if distance > reach:
        return 'out_of_reach', distance
    if path is None:
        return 'unplaced', distance
    if path.intersections:
        return 'blocked', distance
    if path.unmodeled_entity_ids:
        return 'uncertain_path', distance
    return 'in_reach', distance


def _distance_to_hex_prism(position, center, vertex_offsets):
    """Distance from a point to the target hex at its native position height."""
    px, py = position.x, position.y
    vertices = tuple((center.x + x, center.y + y) for x, y in vertex_offsets)
    crosses = []
    for first, second in zip(vertices, vertices[1:] + vertices[:1]):
        crosses.append((second[0] - first[0]) * (py - first[1])
                       - (second[1] - first[1]) * (px - first[0]))
    # Vertex order is counter-clockwise. The tolerance only stabilizes the
    # closed polygon edge; reach tangency itself remains a strict comparison.
    inside = all(value >= -1e-12 for value in crosses)
    planar = 0.0 if inside else math.inf
    if not inside:
        for first, second in zip(vertices, vertices[1:] + vertices[:1]):
            dx, dy = second[0] - first[0], second[1] - first[1]
            length2 = dx * dx + dy * dy
            fraction = max(0.0, min(1.0,
                ((px - first[0]) * dx + (py - first[1]) * dy) / length2))
            qx, qy = first[0] + fraction * dx, first[1] + fraction * dy
            planar = min(planar, math.hypot(px - qx, py - qy))
    return math.hypot(planar, position.z - center.z)


def melee_hex_occupancy_path_status(source, target, reach, path, layout):
    """Check reach to an occupied Being hex without imposing facing.

    Touch uses the native hex occupancy boundary, but revision 61 does not
    make Touch directional. Exact tangency is out of reach and path uncertainty
    remains conservative.
    """
    from spatial.state import CartesianPosition
    from arena_hex_map import HexAddress

    if (not isinstance(source, CartesianPosition)
            or not isinstance(target, CartesianPosition)):
        return 'unplaced', None
    distance = math.dist(source.as_tuple(), target.as_tuple())
    address = layout.cell_at_position(target)
    if type(address) is not HexAddress:
        return 'unplaced', distance
    center = layout.center_position(address, z=target.z)
    separation = _distance_to_hex_prism(source, center,
                                        layout.vertex_offsets_meters)
    if not separation < reach:
        return 'out_of_reach', distance
    if path is None:
        return ('uncertain_path' if source == target else 'unplaced'), distance
    if path.intersections:
        return 'blocked', distance
    if path.unmodeled_entity_ids:
        return 'uncertain_path', distance
    return 'in_reach', distance


def melee_hex_path_status(source, target, reach, path, layout, facing=None):
    """Resolve ordinary single-hex Being melee from center to center.

    The Arena hex is an occupancy and presentation reference, not a body
    footprint. Revision 62 explicitly retains center-to-center reach for
    ordinary single-hex Beings; the target's occupied hex is allowed in the
    strike path, but its polygon must not replace the adopted distance test.
    """
    from spatial.state import CartesianPosition
    import math
    from hex_facing import FacingSector, classify_vector, validate_facing
    if (not isinstance(source, CartesianPosition)
            or not isinstance(target, CartesianPosition)):
        return 'unplaced', None
    if layout.cell_at_position(target) is None:
        return 'unplaced', math.dist(source.as_tuple(), target.as_tuple())
    distance = math.dist(source.as_tuple(), target.as_tuple())
    status = 'unplaced' if distance == 0 else (
        'out_of_reach' if distance > reach else 'in_reach')
    if status == 'in_reach':
        if path is None:
            status = 'unplaced'
        elif path.intersections:
            status = 'blocked'
        elif path.unmodeled_entity_ids:
            status = 'uncertain_path'
    if status != 'in_reach':
        return status, distance
    if facing is None:
        return 'unplaced', distance
    try:
        validate_facing(facing)
        if classify_vector(facing,(target.x-source.x,target.y-source.y,target.z-source.z)) is not FacingSector.FRONT:
            return 'not_facing', distance
    except ValueError:
        return 'not_facing', distance
    return 'in_reach', distance
