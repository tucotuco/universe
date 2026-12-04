"""Versioned reference profiles for the candidate physical archery rules.

Reference energies are engineering estimates, not measured weapon constants.
Each launched Object keeps its own configured mass; realized energy may be
overridden on an individual launcher with ``universe.archery_energy_j``.
"""
from dataclasses import dataclass
import math


ENERGY_TAG = 'universe.archery_energy_j'


@dataclass(frozen=True)
class BowProfile:
    weapon_type: str
    ammunition: tuple
    energy_j: float
    min_mass_kg: float
    max_mass_kg: float
    first_shot_seconds: int
    between_release_seconds: int
    increment_yards: int
    damage: int
    penetration: str
    minimum_strength: int | None
    mechanism: str


@dataclass(frozen=True)
class SiegeEngineProfile:
    """Owner-adopted R74 calibrated data for a location-only engine."""
    weapon_type: str
    reference_mass_kg: float
    reference_energy_j: float
    reference_velocity_m_s: float
    full_crew: int
    minimum_crew: int
    initial_aim_seconds: int
    directional_reaim_seconds: int
    full_crew_cycle_seconds: int
    minimum_crew_cycle_seconds: int
    angular_sigma_degrees: float = 0.25
    relative_energy_sigma: float = 0.02


SIEGE_ENGINE_PROFILES = {
    'Light catapult': SiegeEngineProfile('Light catapult', 1.5, 1200, 40, 2, 1,
        120, 120, 15, 60),
    'Heavy catapult': SiegeEngineProfile('Heavy catapult', 8, 8100, 45, 5, 2,
        240, 240, 24, 96),
    'Trebuchet': SiegeEngineProfile('Trebuchet', 15, 18750, 50, 5, 2,
        240, 240, 24, 96),
}


# R61 weapon timing, damage, penetration and increments are retained. Values
# for transferred energy, compatible mass envelope, first preparation and
# minimum Strength are proposed in the 2026-11-20 implementation supplement.
PROFILES = {
    'Shortbow': BowProfile('Shortbow', ('Arrow (light)', 'Arrow (war)'), 65, .045, .090, 2, 6, 20, 4, 'P', 8, 'hand-drawn'),
    'Pelletbow': BowProfile('Pelletbow', ('Pellet (stone)', 'Pellet (lead)'), 20, .020, .050, 2, 6, 30, 5, 'B', 8, 'hand-drawn'),
    'Longbow': BowProfile('Longbow', ('Arrow (light)', 'Arrow (war)'), 115, .045, .110, 2, 6, 30, 6, 'P', 10, 'hand-drawn'),
    'Composite shortbow': BowProfile('Composite shortbow', ('Arrow (light)', 'Arrow (war)'), 90, .045, .100, 2, 6, 20, 4, 'P', 8, 'hand-drawn'),
    'Composite longbow': BowProfile('Composite longbow', ('Arrow (light)', 'Arrow (war)'), 135, .050, .120, 2, 6, 30, 6, 'P', 8, 'hand-drawn'),
    'Hand crossbow': BowProfile('Hand crossbow', ('Bolt, hand crossbow (light)',), 15, .020, .045, 2, 7, 10, 4, 'P', None, 'manual-spanning'),
    'Light crossbow': BowProfile('Light crossbow', ('Bolt, light crossbow',), 70, .050, .110, 2, 8, 25, 8, 'P', None, 'manual-spanning'),
    'Heavy crossbow': BowProfile('Heavy crossbow', ('Bolt, heavy crossbow',), 180, .070, .150, 2, 9, 40, 10, 'P', None, 'mechanical-spanning'),
    'Repeating crossbow': BowProfile('Repeating crossbow', ('Bolt, repeating crossbow',), 20, .020, .050, 2, 4, 25, 8, 'P', None, 'six-bolt-magazine'),
    'Ballista': BowProfile('Ballista', ('Bolt, ballista', 'Dart, ballista'), 2200, .800, 1.800, 6, 18, 40, 15, 'B,P', None, 'mounted-crew-operated'),
}


def profile_for(weapon_type):
    return PROFILES.get(weapon_type)


def siege_engine_profile_for(weapon_type):
    return SIEGE_ENGINE_PROFILES.get(weapon_type)


def siege_prior_aim_position(universe, launcher):
    """Return the last released fixed Location that established this engine's aim."""
    prior = [event for event in universe.event_history.values()
        if getattr(event, 'event_type', None) == 'shoot'
        and getattr(event, 'launcher_id', None) == launcher.id
        and getattr(event, 'aim_mode', None) == 'fixed'
        and getattr(event, 'resolution', None) is not None
        and getattr(event.resolution, 'outcome', None) == 'released'
        and getattr(event, 'aim_position', None) is not None]
    if not prior:
        return None
    latest = max(prior, key=lambda row: (row.end_time, row.id))
    return tuple(latest.aim_position)


def siege_reference_velocity(profile):
    """Compute the adopted reference velocity from energy and payload mass."""
    if type(profile) is not SiegeEngineProfile:
        raise ValueError('an adopted R74 siege profile is required')
    return math.sqrt(2.0 * profile.reference_energy_j / profile.reference_mass_kg)


def siege_shoot_plan(universe, launcher, aim_position, crew_count):
    """Derive an adopted siege crew, aim and combined Shoot duration.

    A successful prior fixed-location Shoot is the durable mechanical aim
    record. A direction change or first shot requires full directional aim;
    same-direction operation may use the adopted minimum crew. No scatter or
    random aim error is stored here.
    """
    profile = siege_engine_profile_for(launcher.current.obj_type)
    if profile is None:
        raise ValueError('an adopted catapult or trebuchet profile is required')
    if type(aim_position) not in (tuple, list) or len(aim_position) != 3:
        raise ValueError('siege Shoot requires a fixed world-space Location')
    destination = tuple(float(value) for value in aim_position)
    if not all(math.isfinite(value) for value in destination):
        raise ValueError('siege Location coordinates must be finite')
    origin = launcher.get_position()
    if origin is None:
        raise ValueError('siege engine must have a represented emplacement')
    direction = tuple(destination[index] - origin.as_tuple()[index]
                      for index in range(3))
    horizontal = math.hypot(direction[0], direction[1])
    if horizontal <= 1e-9:
        raise ValueError('siege Location must lie away from its emplacement')
    direction = (direction[0] / horizontal, direction[1] / horizontal, 0.0)
    previous_location = siege_prior_aim_position(universe, launcher)
    same_aim = False
    if previous_location is not None:
        previous = previous_location
        previous_vector = tuple(previous[index] - origin.as_tuple()[index]
                                for index in range(3))
        previous_length = math.hypot(previous_vector[0], previous_vector[1])
        if previous_length > 1e-9:
            same_aim = (math.dist(direction, (previous_vector[0] / previous_length,
                previous_vector[1] / previous_length, 0.0)) <= 1e-6)
    full = crew_count == profile.full_crew
    minimum = crew_count == profile.minimum_crew
    if not (full or minimum):
        raise ValueError(f'{profile.weapon_type} Shoot requires exactly full or adopted minimum crew')
    if not same_aim and not full:
        raise ValueError('initial aim or directional re-aim requires the full crew')
    aiming_seconds = (0 if same_aim else (profile.initial_aim_seconds
                      if previous_location is None
                      else profile.directional_reaim_seconds))
    cycle_seconds = (profile.full_crew_cycle_seconds if full
                     else profile.minimum_crew_cycle_seconds)
    return {'same_aim': same_aim, 'aiming_seconds': aiming_seconds,
            'cycle_seconds': cycle_seconds,
            'duration_seconds': aiming_seconds + cycle_seconds,
            'direction_xy': direction[:2]}


def validate_pairing(weapon_type, ammunition_type, mass_kg):
    """Return the reference row after validating a concrete native pairing."""
    profile = profile_for(weapon_type)
    if profile is None:
        raise ValueError('unsupported launcher definition')
    if ammunition_type not in profile.ammunition:
        raise ValueError('launcher and ammunition types are incompatible')
    if type(mass_kg) not in (int, float) or mass_kg <= 0:
        raise ValueError('ammunition mass must be finite and positive')
    if not profile.min_mass_kg <= mass_kg <= profile.max_mass_kg:
        raise ValueError('ammunition mass is outside the supported launcher profile')
    return profile


def shoot_duration_seconds(profile, launcher, actor_id, strategy=None,
                           ammunition_id=None):
    """Return the independently timed release Action under adopted rules."""
    adjustment = 0 if strategy is None else strategy.timing_adjustment()
    if profile.mechanism == 'hand-drawn':
        from weapon import WeaponInstance, native_ready_preparation
        if type(launcher) is not WeaponInstance:
            raise ValueError('ordinary Bow Shoot requires its native launcher')
        prepared = native_ready_preparation(launcher)
        if ammunition_id is not None and (prepared is None
                or prepared.get('owner_id') != actor_id
                or prepared.get('motion') != 'nock'
                or prepared.get('nocked_ammunition_id') != ammunition_id
                or type(prepared.get('readying_seconds')) is not int):
            raise ValueError('ordinary Bow Shoot requires completed same-Being Nock of this arrow')
        return max(1, 4 - adjustment)
    return max(1, profile.first_shot_seconds-adjustment)


def bow_offhand_attack_adjustment(bow_handedness, dominant_hand, ambidextrous=False):
    """Resolve adopted R61 off-hand modifier from explicit orientation facts."""
    if bow_handedness not in ('left','right') or dominant_hand not in ('left hand','right hand'):
        return None
    if bow_handedness == dominant_hand.removesuffix(' hand') or ambidextrous:
        return 0
    return -3


def archery_strategy_pool(actor, launcher):
    """R61 archery pool: weapon skill plus DEX modifier, floored at zero."""
    try:
        skill = actor.get_weapon_skill_level(launcher.current.obj_type)
        from melee_defense import MeleeDefense
        dexterity = actor.current.abilities.DEX()
        modifier = MeleeDefense.dexterity_modifier(dexterity)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    if (type(skill) not in (int, float) or not math.isfinite(skill)
            or skill < 0 or not float(skill).is_integer()):
        return None
    strength = 0
    if launcher.current.obj_type in ("Composite shortbow", "Composite longbow"):
        try:
            strength = -5 if actor.current.abilities.STR() == 1 else (
                actor.current.abilities.STR() - 10) // 2
        except (AttributeError, TypeError, ValueError):
            return None
    magic_bonus = launcher.current.magic_bonus
    if type(magic_bonus) is not int or magic_bonus < 0:
        if launcher.current.is_magical:
            return None
        magic_bonus = 0
    return max(0, int(skill) + modifier + strength + magic_bonus)


def archery_strategy_limits(actor, launcher):
    """R61 categories supported by ordinary bow/crossbow Shoot Actions."""
    pool = archery_strategy_pool(actor, launcher)
    if pool is None:
        return {key: None for key in ("pool", "attack", "defense", "timing", "extra_damage")}
    from melee_defense import MeleeDefense
    weapon_skill = actor.get_weapon_skill_level(launcher.current.obj_type)
    dexterity = MeleeDefense.dexterity_modifier(actor.current.abilities.DEX())
    strength = max(-5, min(7, (actor.current.abilities.STR() - 10) // 2))
    composite = launcher.current.obj_type in ("Composite shortbow", "Composite longbow")
    timing = max(0, weapon_skill + dexterity)
    extra = max(0, weapon_skill + (strength if composite else 0))
    attack_base = weapon_skill + (strength if composite else 0)
    profile = profile_for(launcher.current.obj_type)
    if profile is not None and profile.mechanism == 'hand-drawn':
        from weapon import native_bow_handedness
        dominant = actor.current.tags.get('universe.native_dominant_hand')
        ambidextrous = ((actor.current.tags.get('universe.ambidexterity_advantage') is True)
            or (actor.get_skill_level('ambidexterity') or 0) > 0)
        offhand = bow_offhand_attack_adjustment(
            native_bow_handedness(launcher), dominant, ambidextrous)
        if offhand is None:
            return {key: None for key in
                    ("pool", "attack", "defense", "timing", "extra_damage",
                     "attack_base_level", "defense_base_level")}
        attack_base += offhand
    return {"pool": pool, "attack": pool, "defense": pool,
            "timing": timing, "extra_damage": extra,
            "attack_base_level": attack_base, "defense_base_level": 0}


def validate_archery_strategy(actor, launcher, strategy):
    """Reject allocations outside the current R61 bow/crossbow pool and caps."""
    limits = archery_strategy_limits(actor, launcher)
    pool = limits["pool"]
    allocations = (strategy.attack, strategy.defense, strategy.timing,
                   strategy.extra_damage)
    if pool is None or any(type(value) is not int or value < 0 for value in allocations):
        raise ValueError('archery Action strategy pool is unavailable or malformed')
    if sum(allocations) > pool:
        raise ValueError(f'archery Action strategy exceeds its {pool}-point weapon-skill/Dexterity pool')
    for name, value in zip(("attack", "defense", "timing", "extra_damage"), allocations):
        if value > limits[name]:
            raise ValueError(f'archery Action {name} allocation exceeds its current limit of {limits[name]}')
    return pool
