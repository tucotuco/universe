"""Explicit one-boundary movement intent and adopted movement-rate arithmetic.

This module derives native rate limits and a destination-directed velocity for
one transactional Encounter boundary. It does not model path clearance,
collisions, body geometry, acceleration, or arrival.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from being import BeingInstance
from object import ObjectInstance
from spatial.state import CartesianPosition
from hex_facing import FacingSector, classify_vector, nearest_facing, validate_facing


YARDS_TO_METERS = 0.9144
FEET_PER_YARD = 3.0

_CATEGORY_RATIO = {
    "sprint": 1.0,
    "run": 2.0 / 3.0,
    "jog": 1.0 / 2.0,
    "hustle": 1.0 / 3.0,
    "walk": 1.0 / 4.0,
}
_FATIGUE_MAX_CATEGORY = ("sprint", "run", "jog", "hustle", "walk", None)
_HEAVY_LOAD_UPPER_LB = {
    1: 10, 2: 20, 3: 30, 4: 40, 5: 50, 6: 60, 7: 70, 8: 80, 9: 90,
    10: 100, 11: 115, 12: 130, 13: 150, 14: 175, 15: 200, 16: 230,
    17: 260, 18: 300, 19: 350, 20: 400, 21: 460, 22: 520, 23: 600,
}


def effective_lift_limit_lb(effective_strength):
    """Return the adopted heavy-load maximum for an integral effective STR.

    R61 tabulates Strength 1–23 and doubles capacity for each further +5.
    Unsupported fractional/intermediate values fail closed.
    """
    if type(effective_strength) is not int or effective_strength < 1:
        return None
    if effective_strength in _HEAVY_LOAD_UPPER_LB:
        return _HEAVY_LOAD_UPPER_LB[effective_strength]
    if effective_strength > 23 and (effective_strength - 23) % 5 == 0:
        return 600 * (2 ** ((effective_strength - 23) // 5))
    return None


def pickup_duration_seconds(weight_lb, lift_limit_lb):
    """R71 individual-Object pickup duration; return None for invalid/ineligible."""
    import math
    if (type(weight_lb) not in (int, float) or not math.isfinite(weight_lb)
            or weight_lb < 0 or type(lift_limit_lb) not in (int, float)
            or not math.isfinite(lift_limit_lb) or lift_limit_lb <= 0
            or weight_lb > lift_limit_lb):
        return None
    return max(1, math.ceil(6 * weight_lb / lift_limit_lb))
_RACE_DIVISOR = {
    "human": 2.0,
    "elf": 2.0,
    "half-elf": 2.0,
    "half-orc": 2.0,
    "dwarf": 3.0,
    "gnome": 3.0,
    "halfling": 3.0,
}


class MovementIntentRefusal(ValueError):
    """A movement request lacks a supported native prerequisite."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class MovementRateConditions:
    """Explicit Arena environmental/action premises; posture is native state.

    These have no neutral defaults. A caller must establish terrain,
    hampering, and any concurrent demanding-action classification before
    requesting an intent. Facing-relative direction is derived from its
    destination and native facing. Posture and other Being-derived values are
    read from the common native snapshot.
    """

    terrain_multiplier: float | None = None
    hampered_multiplier: float | None = None
    posture: str | None = None
    direction: str | None = None
    concurrent_demanding_action: bool | None = None


@dataclass(frozen=True)
class NativeMovementInputs:
    race: str
    fitness: float
    strength: float
    run_level: int
    physical_fatigue_level: int
    fatigue_ability_adjustment: int | None
    encumbrance_lb: float


@dataclass(frozen=True)
class MovementIntent:
    """A single-boundary target decision, independent of the Action ChoiceBook."""

    actor_id: str
    destination: CartesianPosition
    rate: str
    decision_id: str
    boundary: int
    facing_policy: str = "maintain"
    target_facing: int | None = None


@dataclass(frozen=True)
class MovementRateResult:
    rate: str
    run_level: int
    physical_fatigue_level: int
    encumbrance_lb: float
    sprint_yards_per_second: float
    requested_yards_per_second: float
    maximum_yards_per_second: float
    yards_per_second: float
    meters_per_second: float


@dataclass(frozen=True)
class PreparedMovementIntent:
    intent: MovementIntent
    start_position: CartesianPosition
    velocity_meters_per_second: tuple[float, float, float]
    rate_result: MovementRateResult
    facing_update: int | None = None
    arrival_time_seconds: float | None = None
    blocked_by_occupied_hex: bool = False


def _segment_hex_interval(start, end, center, vertices):
    """Closed interval where a planar segment intersects one closed hex."""
    dx, dy = end.x-start.x, end.y-start.y
    low, high = 0.0, 1.0
    absolute = tuple((center.x+x, center.y+y) for x, y in vertices)
    for (ax, ay), (bx, by) in zip(absolute, absolute[1:] + absolute[:1]):
        ex, ey = bx-ax, by-ay
        value = ex*(start.y-ay)-ey*(start.x-ax)
        slope = ex*dy-ey*dx
        if abs(slope) < 1e-15:
            if value < -1e-12:
                return None
            continue
        crossing = -value/slope
        if slope > 0:
            low = max(low, crossing)
        else:
            high = min(high, crossing)
        if low > high + 1e-12:
            return None
    return max(0.0, low), min(1.0, high)


def _movement_hexes(start, end, layout):
    intervals = []
    touched = set()
    for address in layout.addresses():
        center = layout.center_position(address, z=start.z)
        interval = _segment_hex_interval(start, end, center,
                                         layout.vertex_offsets_meters)
        if interval is not None:
            intervals.append(interval)
            touched.add(address)
    intervals.sort()
    covered = -1e-12
    for low, high in intervals:
        if low > covered + 1e-9:
            raise MovementIntentRefusal("unknown_path", "movement crosses outside modeled Arena cells")
        covered = max(covered, high)
    if covered < 1.0 - 1e-9:
        raise MovementIntentRefusal("unknown_path", "movement exits the modeled Arena footprint")
    return frozenset(touched)


def _validate_arena_routes(routes, snapshot, *, terminal_object_cells=None,
                           passage_targets=None):
    from arena_hex_map import layout_from_encounter_map
    layout = layout_from_encounter_map(snapshot.encounter_map)
    if layout is None:
        return
    terminal_object_cells = {} if terminal_object_cells is None else dict(terminal_object_cells)
    passage_targets = {} if passage_targets is None else dict(passage_targets)
    moving = set(routes)
    occupied_routes = {}
    trajectories = {}
    for actor_id, (start, end) in routes.items():
        start_cell = layout.cell_at_position(start)
        if start_cell is None or layout.cell_at_position(end) is None:
            raise MovementIntentRefusal("unknown_path", "movement endpoint is outside modeled Arena cells")
        occupied_routes[actor_id] = (start_cell, _movement_hexes(start, end, layout))
        trajectories[actor_id] = (start, end)

    stationary = {}
    ground_objects = {}
    for entity_id in snapshot.participant_ids:
        if entity_id in moving:
            continue
        entity = snapshot.entity(entity_id)
        if entity.position is None:
            continue
        cell = layout.cell_at_position(entity.position)
        if cell is None:
            continue
        if entity.category == "being":
            stationary.setdefault(cell, []).append((entity_id, entity))
        elif entity.data.get("parent_container_id") is None:
            ground_objects.setdefault(cell, []).append(entity_id)
    for actor_id, (origin, route) in occupied_routes.items():
        for cell in route - {origin}:
            occupants = stationary.get(cell, ())
            if occupants:
                passage_target = passage_targets.get(actor_id)
                target = (snapshot.entity(passage_target)
                          if passage_target is not None else None)
                target_cell = (None if target is None or target.position is None
                               else layout.cell_at_position(target.position))
                if not (passage_target is not None and cell == target_cell
                        and len(occupants) == 1
                        and occupants[0][0] == passage_target):
                    raise MovementIntentRefusal("occupied_path", "movement passes through a known occupied Being hex")
            for object_id in ground_objects.get(cell, ()):
                obstacle = snapshot.entity(object_id)
                if obstacle.geometry is None:
                    # R81 adopts temporary ordinary-Object passability:
                    # reference-hex occupancy alone is not a collision.
                    # Unknown geometry stays unknown; only represented geometry
                    # can establish an independent physical obstruction.
                    continue
                if obstacle.segment_intersection(*trajectories[actor_id]) is not None:
                    raise MovementIntentRefusal("blocked_path", "movement intersects a modeled ground Object")
        for other_id, (other_origin, other_route) in occupied_routes.items():
            if actor_id == other_id:
                continue
            if other_origin != origin and other_origin in route:
                raise MovementIntentRefusal("conflicting_routes", "simultaneous route enters another mover's occupied starting hex")
            shared = (route - {origin}) & (other_route - {other_origin})
            if shared:
                raise MovementIntentRefusal("conflicting_routes", "simultaneous routes claim the same Arena hex")


def validate_arena_movement_paths(prepared, snapshot):
    """Check one-second intent routes against known Arena occupancy.

    Hexes are a one-yard-across-flats occupancy/presentation reference only;
    no Being footprint or body clearance is inferred. The same starting cell
    may contain a contact/grip already represented by the Encounter.
    """
    from arena_hex_map import layout_from_encounter_map
    layout = layout_from_encounter_map(snapshot.encounter_map)
    from dataclasses import replace
    rows = list(prepared)
    routes = {}
    occupied_being_cells = set()
    if layout is not None:
        for identity in snapshot.participant_ids:
            entity = snapshot.entity(identity)
            if entity.category == "being" and entity.position is not None:
                cell = layout.cell_at_position(entity.position)
                if cell is not None:
                    occupied_being_cells.add(cell)
    route_rows = {}
    for index, row in enumerate(rows):
        end = (row.intent.destination
               if row.arrival_time_seconds is not None
               and row.arrival_time_seconds <= 1.0 else CartesianPosition(
                   row.start_position.x + row.velocity_meters_per_second[0],
                   row.start_position.y + row.velocity_meters_per_second[1],
                   row.start_position.z + row.velocity_meters_per_second[2]))
        if layout is not None and occupied_being_cells:
            start_cell = layout.cell_at_position(row.start_position)
            first_block = None
            for cell in occupied_being_cells:
                if cell == start_cell:
                    continue
                center = layout.center_position(cell, z=row.start_position.z)
                interval = _segment_hex_interval(row.start_position, end, center,
                                                 layout.vertex_offsets_meters)
                if interval is not None and interval[0] < 1.0 - 1e-10:
                    first_block = interval[0] if first_block is None else min(first_block, interval[0])
            if first_block is not None:
                fraction = max(0.0, first_block - 1e-8)
                clipped = CartesianPosition(
                    row.start_position.x + (end.x-row.start_position.x)*fraction,
                    row.start_position.y + (end.y-row.start_position.y)*fraction,
                    row.start_position.z + (end.z-row.start_position.z)*fraction)
                # End just before the occupied hex. This is a spatial stop
                # within the interval, not a new collision or force model.
                velocity = tuple((b-a) for a,b in zip(row.start_position.as_tuple(),
                                                       clipped.as_tuple()))
                rows[index] = replace(row, velocity_meters_per_second=velocity,
                                      arrival_time_seconds=None,
                                      blocked_by_occupied_hex=True)
                end = clipped
                row = rows[index]
        route_rows[row.intent.actor_id] = (index, row, row.start_position, end)

    # Resolve competing one-second paths as occupied-hex obstructions. Every
    # route was proposed from the same pre-movement snapshot, so a Being does
    # not vacate its starting hex early for another route. If two paths still
    # touch a common reference hex, stop each just before entering it. This
    # commits lawful partial progress and time without overlap, passage,
    # inferred body geometry, or a force/collision response model.
    blocked_fractions = {}
    if layout is not None:
        route_cells = {}
        route_intervals = {}
        actor_ids = sorted(route_rows)
        for actor_id in actor_ids:
            _index, _row, start, end = route_rows[actor_id]
            origin = layout.cell_at_position(start)
            cells = _movement_hexes(start, end, layout)
            route_cells[actor_id] = (origin, cells)
            for cell in cells - {origin}:
                center = layout.center_position(cell, z=start.z)
                interval = _segment_hex_interval(start, end, center,
                                                 layout.vertex_offsets_meters)
                if interval is not None:
                    route_intervals[(actor_id, cell)] = interval
        for left_index, actor_id in enumerate(actor_ids):
            origin, cells = route_cells[actor_id]
            for other_id in actor_ids[left_index + 1:]:
                other_origin, other_cells = route_cells[other_id]
                shared = (cells - {origin}) & (other_cells - {other_origin})
                for cell in sorted(shared, key=lambda value: (value.column, value.row)):
                    for identity in (actor_id, other_id):
                        interval = route_intervals.get((identity, cell))
                        if interval is None:
                            continue
                        fraction = max(0.0, interval[0] - 1e-8)
                        blocked_fractions[identity] = min(
                            blocked_fractions.get(identity, 1.0), fraction)
    for actor_id, fraction in blocked_fractions.items():
        index, row, start, end = route_rows[actor_id]
        clipped = CartesianPosition(
            start.x + (end.x-start.x)*fraction,
            start.y + (end.y-start.y)*fraction,
            start.z + (end.z-start.z)*fraction)
        velocity = tuple(b-a for a,b in zip(start.as_tuple(), clipped.as_tuple()))
        rows[index] = replace(row, velocity_meters_per_second=velocity,
                              arrival_time_seconds=None,
                              blocked_by_occupied_hex=True)
        route_rows[actor_id] = (index, rows[index], start, clipped)
    routes = {actor_id: (start, end)
              for actor_id, (_index, _row, start, end) in route_rows.items()}
    terminal_object_cells = {}
    for row in prepared:
        if layout is None:
            continue
        cell = layout.cell_at_position(row.intent.destination)
        if cell is None:
            continue
        if any(entity.category in ("object", "weapon", "armor")
               and entity.data.get("parent_container_id") is None
               and entity.position is not None
               and layout.cell_at_position(entity.position) == cell
               and entity.geometry is None
               for entity in snapshot.entities.values()):
            terminal_object_cells[row.intent.actor_id] = cell
    _validate_arena_routes(routes, snapshot, terminal_object_cells=terminal_object_cells)
    return tuple(rows)


def validate_end_run_path(actor_id, target_id, start, end, snapshot):
    """Validate a single adopted passage through its named occupied hex."""
    if (type(actor_id) is not str or type(target_id) is not str
            or actor_id == target_id
            or type(start) is not CartesianPosition or type(end) is not CartesianPosition):
        raise MovementIntentRefusal('invalid_end_run_path', 'End Run requires native Being identities and positions')
    _validate_arena_routes({actor_id: (start, end)}, snapshot,
                           passage_targets={actor_id: target_id})


def validate_arena_velocity_paths(velocities, snapshot, duration):
    """Apply the same occupancy contract to direct native Being velocities."""
    routes = {}
    for actor_id, vector in velocities.items():
        entity = snapshot.entity(actor_id)
        if entity.category != "being":
            continue
        if entity.position is None:
            raise MovementIntentRefusal("unplaced_actor", "moving Being lacks a native reference position")
        start = entity.position
        end = CartesianPosition(start.x + vector[0]*duration,
                                start.y + vector[1]*duration,
                                start.z + vector[2]*duration)
        routes[actor_id] = (start, end)
    _validate_arena_routes(routes, snapshot)


def _finite_factor(value, name):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not 0 <= value <= 1):
        raise MovementIntentRefusal("unknown_movement_limit",
                                    f"{name} must be an explicit finite factor in [0, 1]")
    return float(value)


def _native_carried_weight_lb(being, universe, snapshot_data=None, snapshot=None):
    """Sum represented native gear weights; refuse incomplete item references."""
    from being import BeingInstance
    from universe import Universe

    if type(universe) is not Universe or universe.get_object_by_id(being.id) is not being:
        raise MovementIntentRefusal("invalid_native_owner", "Being must belong to the supplied native Universe")
    if (type(being.possessions) is not list or type(being.weapons) is not list
            or type(being.current.body_parts) is not dict):
        raise MovementIntentRefusal("unknown_encumbrance", "native inventory references are not modeled")

    references = list(being.possessions) + list(being.weapons)
    references.extend(value for value in being.current.body_parts.values() if value is not None)
    if being.current.armor_id is not None:
        references.append(being.current.armor_id)
    if snapshot_data is not None:
        snapshot_references = (
            tuple(snapshot_data.get("possessions", ())),
            tuple(snapshot_data.get("weapons", ())),
            dict(snapshot_data.get("body_parts", {})),
            snapshot_data.get("armor_id"),
        )
        native_references = (
            tuple(being.possessions), tuple(being.weapons),
            dict(being.current.body_parts), being.current.armor_id,
        )
        if native_references != snapshot_references:
            raise MovementIntentRefusal(
                "stale_native_context", "native inventory changed after the pre-action snapshot")
    if any(type(reference) is not str for reference in references):
        raise MovementIntentRefusal("unknown_encumbrance", "inventory references must be native Object IDs")

    to_visit = list(dict.fromkeys(references))
    visited = set()
    total = 0.0
    while to_visit:
        item_id = to_visit.pop()
        if item_id in visited:
            continue
        visited.add(item_id)
        if snapshot is not None:
            try:
                item_view = snapshot.entity(item_id)
            except Exception as exc:
                raise MovementIntentRefusal(
                    "unknown_encumbrance", f"inventory Object {item_id!r} is unavailable in snapshot") from exc
            if item_view.category in ("being", "statistical_group"):
                raise MovementIntentRefusal("unknown_encumbrance", f"inventory Object {item_id!r} is not gear")
            weight = item_view.data.get("weight")
            children = (view.id for view in snapshot.entities.values()
                        if view.data.get("parent_container_id") == item_id)
        else:
            item = universe.get_object_by_id(item_id)
            if not isinstance(item, ObjectInstance) or isinstance(item, BeingInstance):
                raise MovementIntentRefusal("unknown_encumbrance", f"inventory Object {item_id!r} is unavailable")
            weight = item.current.weight
            registry = universe.get_object_registry().object_instances
            children = (child_id for child_id, child in registry.items()
                        if getattr(child, "parent_container_id", None) == item_id)
        if (isinstance(weight, bool) or not isinstance(weight, (int, float))
                or not math.isfinite(weight) or weight < 0):
            raise MovementIntentRefusal("unknown_encumbrance", f"inventory Object {item_id!r} has no known pound weight")
        total += float(weight)
        if not math.isfinite(total):
            raise MovementIntentRefusal("unknown_encumbrance", "total carried weight is not finite")
        # Native parent_container_id records represented contents. Include each
        # contained object once; unsupported/cyclic inventory terminates safely.
        to_visit.extend(children)
    return total


def derive_native_movement_inputs(being, universe, *, skill_dictionary=None,
                                  pre_action_snapshot=None) -> NativeMovementInputs:
    """Read movement inputs that current native Being state actually defines."""
    from skill import SkillDictionary

    if not isinstance(being, BeingInstance):
        raise MovementIntentRefusal("invalid_actor", "native BeingInstance required")
    if skill_dictionary is None:
        if universe is None or not hasattr(universe, "get_skill_dictionary"):
            raise MovementIntentRefusal("unknown_run_skill", "native Run SkillDictionary is unavailable")
        skill_dictionary = universe.get_skill_dictionary()
    if not isinstance(skill_dictionary, SkillDictionary):
        raise MovementIntentRefusal("unknown_run_skill", "native Run SkillDictionary is unavailable")
    run_definition = skill_dictionary.get_skill_definition("run")
    if (type(run_definition) is not dict or run_definition.get("is_ordinary") is not True
            or run_definition.get("is_progressive") is not True):
        raise MovementIntentRefusal(
            "unknown_run_skill", "native dictionary lacks adopted ordinary progressive skill 'run'")
    snapshot_data = None
    if pre_action_snapshot is not None:
        from action_evaluation import EvaluationSnapshot
        if type(pre_action_snapshot) is not EvaluationSnapshot:
            raise MovementIntentRefusal("invalid_native_snapshot", "native pre-action EvaluationSnapshot required")
        view = pre_action_snapshot.entity(being.id)
        if view.category != "being":
            raise MovementIntentRefusal("invalid_actor", "movement snapshot actor is not a Being")
        snapshot_data = view.data
        race = snapshot_data.get("race")
        abilities = snapshot_data.get("abilities")
        skills = snapshot_data.get("skills")
        adjustments = snapshot_data.get("fatigue_adjustments")
        if not all(hasattr(value, "get") for value in (abilities, skills, adjustments)):
            raise MovementIntentRefusal("unknown_movement_input", "pre-action snapshot lacks native movement fields")
        fitness, strength = abilities.get("FIT"), abilities.get("STR")
        run_level = skills.get("run")
        fatigue = snapshot_data.get("fatigue_level")
        fatigue_entry = adjustments.get(fatigue)
        if not hasattr(fatigue_entry, "get"):
            raise MovementIntentRefusal("unknown_fatigue", "pre-action snapshot lacks current PFL effects")
        ability_adjustment = fatigue_entry.get("ability_adjustment")
    else:
        race = being.current.race
        fitness = being.FIT()
        strength = being.STR()
        run_level = being.get_skill_level("run")
        fatigue = being.get_fatigue_level()
        fatigue_entry = being.exertion.fatigue_levels.get(fatigue)
        ability_adjustment = (fatigue_entry.get("ability_adjustment")
                              if type(fatigue_entry) is dict else None)
    if run_level is None:
        run_level = 0
    if type(run_level) is not int or run_level < 0:
        raise MovementIntentRefusal("unknown_run_skill", "native Run skill level must be a nonnegative integer")

    if type(fatigue) is not int or not 0 <= fatigue <= 5:
        raise MovementIntentRefusal("unknown_fatigue", "native physical fatigue level is unavailable")
    if type(race) is not str or not race.strip():
        raise MovementIntentRefusal("unsupported_race", "native Being race is unavailable")
    if (isinstance(fitness, bool) or not isinstance(fitness, (int, float))
            or not math.isfinite(fitness) or fitness <= 0):
        raise MovementIntentRefusal("unknown_fitness", "positive native Fitness is required")
    if (isinstance(strength, bool) or not isinstance(strength, (int, float))
            or not math.isfinite(strength)):
        raise MovementIntentRefusal("unknown_strength", "native Strength is required for heavy-load limit")
    if type(ability_adjustment) is not int and not (fatigue == 5 and ability_adjustment is None):
        raise MovementIntentRefusal("unknown_fatigue", "native fatigue ability adjustment is unavailable")
    return NativeMovementInputs(
        race, float(fitness), float(strength), run_level, fatigue, ability_adjustment,
        _native_carried_weight_lb(being, universe, snapshot_data, pre_action_snapshot))


def evaluate_movement_rate(being, rate: str,
                           conditions: MovementRateConditions, *, universe,
                           skill_dictionary=None, pre_action_snapshot=None) -> MovementRateResult:
    """Derive a movement category's current speed from r61 and supplied limits.

    Run skill adds one foot per second per level to maximum sprint speed; the
    adopted category ratios are then applied. The result is capped by the
    r61 maximum movement rate, fatigue category, posture, direction and
    concurrent-demanding-action limits.
    """
    if type(rate) is not str or rate not in _CATEGORY_RATIO:
        raise MovementIntentRefusal("invalid_rate", "select sprint, run, jog, hustle, or walk")
    if type(conditions) is not MovementRateConditions:
        raise MovementIntentRefusal("unknown_movement_limit", "explicit MovementRateConditions required")

    missing = [name for name in (
        "terrain_multiplier", "hampered_multiplier", "direction",
        "concurrent_demanding_action")
        if getattr(conditions, name) is None]
    if missing:
        raise MovementIntentRefusal(
            "unknown_movement_limit", "movement limits are unknown: " + ", ".join(missing))

    terrain = _finite_factor(conditions.terrain_multiplier, "terrain multiplier")
    hampered = _finite_factor(conditions.hampered_multiplier, "hampered multiplier")
    if type(conditions.concurrent_demanding_action) is not bool:
        raise MovementIntentRefusal("unknown_movement_limit", "concurrent demanding-action status must be explicit")

    if conditions.posture is not None:
        raise MovementIntentRefusal(
            "caller_posture_forbidden", "movement posture must come from the common native Being snapshot")
    if pre_action_snapshot is None:
        raise MovementIntentRefusal(
            "missing_native_snapshot", "movement rate requires the common pre-action Being snapshot")
    try:
        posture = pre_action_snapshot.entity(being.id).data.get("posture")
    except Exception as exc:
        raise MovementIntentRefusal(
            "invalid_native_snapshot", "movement posture is unavailable in the common Being snapshot") from exc
    if posture not in ("standing", "crouching", "kneeling", "lying"):
        raise MovementIntentRefusal("unknown_posture", "native Being posture is unknown")
    if posture == "kneeling":
        raise MovementIntentRefusal("kneeling_rate_unmodeled",
            "adopted movement rates do not specify locomotion while kneeling")
    direction = conditions.direction
    if direction not in ("forward", "backward", "sideways", "non_forward"):
        raise MovementIntentRefusal(
            "unsupported_direction", "direction must be facing-relative or an explicit legacy rate premise")

    native = derive_native_movement_inputs(
        being, universe, skill_dictionary=skill_dictionary,
        pre_action_snapshot=pre_action_snapshot)
    fatigue = native.physical_fatigue_level
    run_level = native.run_level
    encumbrance = native.encumbrance_lb
    max_fatigue_category = _FATIGUE_MAX_CATEGORY[fatigue]
    if max_fatigue_category is None:
        raise MovementIntentRefusal("incapacitated", "fatigue level 5 permits no physical activity")

    ability_adjustment = native.fatigue_ability_adjustment
    if type(ability_adjustment) is not int:
        raise MovementIntentRefusal("unknown_fatigue", "native fatigue ability adjustment is unsupported")

    race_key = native.race.strip().casefold()
    divisor = _RACE_DIVISOR.get(race_key)
    if divisor is None:
        raise MovementIntentRefusal("unsupported_race", f"no adopted sprint formula for race {race!r}")
    effective_fitness = native.fitness + ability_adjustment
    effective_strength = native.strength + ability_adjustment
    if effective_fitness <= 0:
        raise MovementIntentRefusal("invalid_fitness", "fatigue-adjusted Fitness must be positive")
    if effective_strength != math.floor(effective_strength):
        raise MovementIntentRefusal("unsupported_strength", "carrying-capacity table requires integer Strength")
    heavy_load_limit = _HEAVY_LOAD_UPPER_LB.get(int(effective_strength))
    if heavy_load_limit is None:
        raise MovementIntentRefusal("unsupported_strength", "carrying-capacity table supports Strength 1..23")
    if encumbrance > 2 * heavy_load_limit:
        raise MovementIntentRefusal("unsupported_encumbrance", "r61 load factor is negative above twice heavy load")

    sprint = effective_fitness / divisor + run_level / FEET_PER_YARD
    requested = sprint * _CATEGORY_RATIO[rate]
    maximum = sprint * terrain * hampered * (1 - fatigue / 5.0)
    maximum *= (2 * heavy_load_limit - encumbrance) / (2 * heavy_load_limit)
    fatigue_cap = sprint * _CATEGORY_RATIO[max_fatigue_category]
    caps = [maximum, fatigue_cap]
    if posture == "crouching":
        caps.append(1.0)  # r61: at most one yard/second while crouching.
    elif posture == "lying":
        caps.append(0.5)  # r61: at most one yard every two seconds.
    if direction in ("backward", "sideways", "non_forward"):
        caps.append(1.0)  # r61: ordinary non-forward movement is at most one yard/second.
    if conditions.concurrent_demanding_action:
        caps.append(1.0)  # r61: ordinary movement during another demanding Action.
    allowed = min([requested] + caps)
    if not math.isfinite(allowed) or allowed <= 0:
        raise MovementIntentRefusal("no_movement_rate", "the supplied conditions permit no positive movement rate")
    return MovementRateResult(rate, run_level, fatigue, encumbrance, sprint, requested,
                              min(caps), allowed, allowed * YARDS_TO_METERS)


def prepare_movement_intent(encounter, intent: MovementIntent,
                            conditions: MovementRateConditions, *, duration=1.0,
                            pre_action_snapshot) -> PreparedMovementIntent:
    """Read-only preflight for a fresh one-boundary destination intent.

    This derives only the direction and legal scalar speed. It makes no path,
    obstacle, collision, arrival, or geometry claim.
    """
    from encounter import Encounter
    from transactional_progression import mode_of

    if type(encounter) is not Encounter:
        raise MovementIntentRefusal("invalid_encounter", "native Encounter required")
    if type(intent) is not MovementIntent:
        raise MovementIntentRefusal("invalid_intent", "native MovementIntent required")
    if not encounter.initiated:
        raise MovementIntentRefusal("uninitiated", "movement cannot activate an Encounter")
    if mode_of(encounter) != "transactional":
        raise MovementIntentRefusal("nontransactional", "movement intent requires native transactional progression")
    if type(intent.actor_id) is not str or not intent.actor_id:
        raise MovementIntentRefusal("invalid_actor", "actor ID must be nonempty")
    if type(intent.decision_id) is not str or not intent.decision_id.strip():
        raise MovementIntentRefusal("invalid_decision", "decision reference must be nonempty")
    if type(intent.boundary) is not int or intent.boundary < 1:
        raise MovementIntentRefusal("invalid_boundary", "movement boundary must be a positive integer")
    if (isinstance(duration, bool) or not isinstance(duration, (int, float))
            or not math.isfinite(duration) or duration != 1.0):
        raise MovementIntentRefusal("unsupported_duration", "movement intents currently cover exactly one second")
    if (encounter.active_boundary is not None
            or encounter.time != encounter.last_processed_boundary
            or intent.boundary != encounter.last_processed_boundary + 1):
        raise MovementIntentRefusal("stale_boundary", "movement decision must target the next untouched boundary")
    from action_evaluation import EvaluationSnapshot
    if (type(pre_action_snapshot) is not EvaluationSnapshot
            or pre_action_snapshot.encounter_id != encounter.id
            or pre_action_snapshot.boundary != intent.boundary
            or intent.actor_id not in pre_action_snapshot.participant_ids):
        raise MovementIntentRefusal("stale_native_context", "movement requires this boundary's common pre-action snapshot")

    actor = encounter.get_being(intent.actor_id)
    if not isinstance(actor, BeingInstance):
        raise MovementIntentRefusal("invalid_actor", "movement actor must be a participating Being")
    actor_view = pre_action_snapshot.entity(intent.actor_id)
    if actor_view.category != "being":
        raise MovementIntentRefusal("invalid_actor", "movement snapshot actor must be a Being")
    if actor_view.hp <= 0:
        raise MovementIntentRefusal("ineligible_actor", "a Being at 0 HP or below cannot choose voluntary movement")
    start = actor_view.position
    if not isinstance(start, CartesianPosition):
        raise MovementIntentRefusal("unpositioned_actor", "movement actor requires native Cartesian position")
    if not isinstance(intent.destination, CartesianPosition):
        raise MovementIntentRefusal("invalid_destination", "destination must be a native CartesianPosition")
    delta = tuple(end - begin for begin, end in zip(start.as_tuple(), intent.destination.as_tuple()))
    distance = math.sqrt(sum(component * component for component in delta))
    if not math.isfinite(distance):
        raise MovementIntentRefusal("invalid_destination", "destination distance is not finite")
    if distance == 0:
        raise MovementIntentRefusal("zero_distance", "destination must differ from current position")
    if intent.facing_policy not in ("maintain", "turn"):
        raise MovementIntentRefusal("invalid_facing_policy", "facing policy must be maintain or turn")
    facing_update = None
    facing = actor_view.data.get("hex_facing")
    if actor.hex_facing != facing:
        raise MovementIntentRefusal("stale_native_context", "native facing changed after the common pre-action snapshot")
    if facing is not None:
        try:
            validate_facing(facing)
        except ValueError as exc:
            raise MovementIntentRefusal("invalid_facing", str(exc)) from exc
    if intent.facing_policy == "maintain":
        if intent.target_facing is not None:
            raise MovementIntentRefusal("invalid_facing_policy", "maintain-facing intent cannot supply a target facing")
        if facing is None:
            raise MovementIntentRefusal("unknown_facing", "maintain-facing movement requires explicitly established native facing")
        effective_facing = facing
    else:
        try:
            effective_facing = nearest_facing(delta)
            if intent.target_facing is not None:
                authored = validate_facing(intent.target_facing)
        except ValueError as exc:
            raise MovementIntentRefusal("invalid_facing", str(exc)) from exc
        if intent.target_facing is not None and authored != effective_facing:
            raise MovementIntentRefusal(
                "non_nearest_target_facing",
                "turn-and-move facing must be the adopted nearest destination heading")
        facing_update = effective_facing if effective_facing != facing else None

    try:
        sector = classify_vector(effective_facing, delta)
    except ValueError as exc:
        raise MovementIntentRefusal("invalid_direction", str(exc)) from exc
    if intent.facing_policy == "turn" and sector is not FacingSector.FRONT:
        raise MovementIntentRefusal("incompatible_target_facing", "authored target facing must place movement inside its front sector")
    derived_conditions = MovementRateConditions(
        conditions.terrain_multiplier, conditions.hampered_multiplier,
        conditions.posture,
        "forward" if sector is FacingSector.FRONT else "non_forward",
        conditions.concurrent_demanding_action)
    rate = evaluate_movement_rate(
        actor, intent.rate, derived_conditions, universe=encounter.universe,
        pre_action_snapshot=pre_action_snapshot)
    unit = tuple(component / distance for component in delta)
    velocity = tuple(component * rate.meters_per_second for component in unit)
    arrival_time = (distance / rate.meters_per_second
                    if distance <= rate.meters_per_second * duration else None)
    return PreparedMovementIntent(intent, start, velocity, rate, facing_update, arrival_time)


def validate_grip_relative_movement(prepared_rows, snapshot):
    """Refuse only destination plans that increase separation through a live Hold.

    No body geometry or grip-force limit is adopted, so a movement plan that
    lengthens the represented connection cannot be proven legal. Co-motion,
    stationary partners, and movement that maintains/reduces their separation
    remain governed by the ordinary movement rules.
    """
    by_actor = {row.intent.actor_id: row for row in prepared_rows}
    for control in snapshot.grapple_controls:
        if len(control) > 6 and control[6] in ('pin_top', 'pin_bottom'):
            mover = by_actor.get(control[2])
            if mover is not None:
                raise MovementIntentRefusal('pinned',
                    'a Being in an adopted native Grapple pin cannot move before the control position changes')
    for grip in snapshot.physical_grips:
        _, holder, held, *_ = grip
        holder_pos, held_pos = snapshot.entity(holder).position, snapshot.entity(held).position
        if holder_pos is None or held_pos is None:
            raise MovementIntentRefusal('grip_unplaced',
                'movement through a physical Hold cannot be verified without both native positions')
        before = math.dist(holder_pos.as_tuple(), held_pos.as_tuple())
        after_positions = {holder: holder_pos, held: held_pos}
        for actor_id in (holder, held):
            row = by_actor.get(actor_id)
            if row is None:
                continue
            if row.arrival_time_seconds is not None:
                end = row.intent.destination
            else:
                end = CartesianPosition(*(value + velocity for value, velocity in
                    zip(row.start_position.as_tuple(), row.velocity_meters_per_second)))
            after_positions[actor_id] = end
        after = math.dist(after_positions[holder].as_tuple(),after_positions[held].as_tuple())
        if after > before + 1e-9:
            raise MovementIntentRefusal('grip_limit',
                'destination would increase separation across an active physical Hold; native geometry and force limits are unspecified')
