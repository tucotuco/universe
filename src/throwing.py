"""Pure reference throwing-velocity calculations.

This module does not schedule or resolve a Throw Action. It implements the
adopted smooth velocity equation for callers that already supply the
projectile's weight and the Being's heavy-load reference.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from spatial.state import CartesianPosition
from melee_combat import reference_arm_length_inches


REFERENCE_ARM_LENGTH_INCHES = {
    'D': 3.5,
    'T': 7.0,
    'S': 14.0,
    'M': 28.0,
    'L': 56.0,
    'H': 112.0,
    'G': 224.0,
    'C': 448.0,
}
_CATEGORY_NAMES = {
    'diminutive': 'D',
    'tiny': 'T',
    'small': 'S',
    'medium': 'M',
    'large': 'L',
    'huge': 'H',
    'gargantuan': 'G',
    'colossal': 'C',
}
HEAVY_LOAD_FRACTION = 0.08081
WEIGHT_RESPONSE_EXPONENT = 0.6010
EFFECTIVE_ADJACENT_THROW_THRESHOLD_YD_S = 5.0
REFERENCE_ARM_DENOMINATOR_INCHES = 28.0

# Explicit rows of the adopted revision-61 Throwing and Carrying Capacity
# tables. General native Object Throw supports only their shared 3–23 range;
# weapon profiles remain governed by their authored four-second R attack.
_MAX_THROW_WEIGHT_LB = {
    3: 15, 4: 20, 5: 25, 6: 30, 7: 35, 8: 40, 9: 45, 10: 50,
    11: 58, 12: 65, 13: 75, 14: 88, 15: 100, 16: 115, 17: 130,
    18: 150, 19: 175, 20: 200, 21: 230, 22: 265, 23: 300,
}
_LIGHT_LOAD_UPPER_LB = {
    3: 10, 4: 13, 5: 16, 6: 20, 7: 23, 8: 26, 9: 30, 10: 33,
    11: 38, 12: 43, 13: 50, 14: 58, 15: 66, 16: 76, 17: 86,
    18: 100, 19: 116, 20: 133, 21: 153, 22: 173, 23: 200,
}


def maximum_throwable_weight_lb(strength):
    """Return the published absolute Throw limit for a tabulated Strength."""
    if type(strength) is not int or strength not in _MAX_THROW_WEIGHT_LB:
        raise ValueError('Throw maximum weight is unsupported outside Strength 3–23')
    return _MAX_THROW_WEIGHT_LB[strength]


def heavy_load_throw_reference_lb(strength):
    """Return the adopted Throw formula normalizer for represented Strength."""
    maximum_throwable_weight_lb(strength)
    from movement_intent import _HEAVY_LOAD_UPPER_LB
    value = _HEAVY_LOAD_UPPER_LB.get(strength)
    if type(value) is not int:
        raise ValueError('Throw heavy-load reference is unavailable')
    return value


def object_throw_preparation_seconds(strength, projectile_weight_lb):
    """Apply the adopted Object Throw timing brackets to represented inputs."""
    weight = _finite_number(projectile_weight_lb, 'projectile weight', positive=True)
    maximum = maximum_throwable_weight_lb(strength)
    light_limit = _LIGHT_LOAD_UPPER_LB[strength]
    heavy_limit = heavy_load_throw_reference_lb(strength)
    if weight > maximum:
        raise ValueError('Object exceeds the adopted maximum throwable weight')
    if weight <= light_limit / 10:
        return 4
    if weight <= light_limit / 5:
        return 5
    if weight <= heavy_limit / 10:
        return 6
    return 7


def _finite_number(value, label, *, positive=False, nonnegative=False):
    if type(value) not in (int, float):
        raise ValueError(f'{label} must be a finite numeric value')
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f'{label} must be a finite numeric value') from exc
    if (not math.isfinite(result)
            or (positive and result <= 0)
            or (nonnegative and result < 0)):
        qualifier = 'positive' if positive else 'nonnegative' if nonnegative else 'finite'
        raise ValueError(f'{label} must be finite and {qualifier}')
    return result


def _throw_skill_modifier(throw_skill_level):
    if type(throw_skill_level) is not int or throw_skill_level < 0:
        raise ValueError('Throw skill level must be a nonnegative integer')
    return 1 if throw_skill_level >= 1 else 0


def maximum_throw_velocity_yd_s(strength, throw_skill_level):
    """Return the adopted maximum velocity in yards/second.

    Throw skill contributes a one-time +1 modifier at any acquired level; its
    numeric level does not repeatedly increase maximum velocity.
    """
    strength = _finite_number(strength, 'Strength', positive=True)
    modifier = _throw_skill_modifier(throw_skill_level)
    return 5.0 * (strength + modifier - 2.0) / 2.0


def reference_arm_inches(*, height_inches=None, length_inches=None,
                         size_category=None):
    """Return the measured reference arm or an explicitly known category value.

    Full category names and the existing one-letter category codes are
    accepted. No category is inferred from geometry or an unimplemented
    native category stub. Positive measured dimensions take precedence.
    """
    if isinstance(size_category, str):
        category = _CATEGORY_NAMES.get(size_category.strip().lower(),
                                       size_category.strip().upper())
    else:
        category = size_category
    return reference_arm_length_inches(
        height_inches=height_inches,
        length_inches=length_inches,
        size_category=category)


def release_velocity_yd_s(*, strength, throw_skill_level,
                          projectile_weight_lb, heavy_load_reference_lb,
                          height_inches=None, length_inches=None,
                          size_category=None):
    """Return smooth-model projectile release speed in yards/second.

    The supplied heavy-load value is only the equation's historical numeric
    normalizer. This function does not apply the separate absolute throwability
    limit, trajectory calculation, or any Throw Action semantics.
    """
    projectile_weight_lb = _finite_number(
        projectile_weight_lb, 'projectile weight', nonnegative=True)
    heavy_load_reference_lb = _finite_number(
        heavy_load_reference_lb, 'heavy-load reference', positive=True)
    arm_inches = reference_arm_inches(
        height_inches=height_inches,
        length_inches=length_inches,
        size_category=size_category)
    maximum = maximum_throw_velocity_yd_s(strength, throw_skill_level)
    ratio = projectile_weight_lb / heavy_load_reference_lb
    try:
        weight_exponent = (ratio / HEAVY_LOAD_FRACTION) ** WEIGHT_RESPONSE_EXPONENT
    except OverflowError:
        weight_exponent = math.inf
    weight_factor = math.exp(-weight_exponent)
    arm_factor = math.sqrt(arm_inches / REFERENCE_ARM_DENOMINATOR_INCHES)
    return maximum * weight_factor * arm_factor


def is_effective_adjacent_throw(release_velocity_yd_s_value):
    """Whether release velocity meets the adopted 5 yd/s adjacent-hex floor."""
    velocity = _finite_number(release_velocity_yd_s_value, 'release velocity')
    return velocity >= EFFECTIVE_ADJACENT_THROW_THRESHOLD_YD_S


@dataclass(frozen=True)
class DragFreeTrajectoryProjection:
    """Pure flight projection; it is not authoritative Encounter state."""

    release_velocity_yd_s: float
    velocity_m_s: tuple
    release_position: CartesianPosition
    landing_position: CartesianPosition
    flight_time_s: float
    horizontal_range_m: float
    horizontal_range_yd: float
    gravity_m_s2: float = field(default=10.0, init=False)

    def position_at(self, elapsed_s):
        """Return projected position from release through (not after) impact."""
        elapsed_s = _finite_number(elapsed_s, 'elapsed flight time', nonnegative=True)
        if elapsed_s > self.flight_time_s:
            raise ValueError('elapsed time is after projected landing')
        if elapsed_s == self.flight_time_s:
            return self.landing_position
        vx, vy, vz = self.velocity_m_s
        origin = self.release_position
        return CartesianPosition(
            origin.x + vx * elapsed_s,
            origin.y + vy * elapsed_s,
            origin.z + vz * elapsed_s - 0.5 * self.gravity_m_s2 * elapsed_s ** 2,
        )


@dataclass(frozen=True)
class ProjectileFlight:
    """Immutable authoritative launch facts for the bounded drag-free model."""
    source_action_id: str
    release_time: float
    impact_time: float
    release_position: CartesianPosition
    landing_position: CartesianPosition
    velocity_m_s: tuple
    landing_elevation_m: float
    source_effect_identity: tuple = ()
    status: str = 'in_flight'
    landing_recorded_at: float | None = None
    target_id: str | None = None
    attack_bonus: int = 0
    range_dc_adjustment: int = 0
    source_moving: bool = False
    attacker_id: str | None = None
    extra_damage: int = 0
    damage_potential: int | None = None
    damage_penetration: str = 'B'
    impact_outcome: str | None = None
    miss_direction: int | None = None
    coup_de_grace: bool = False
    is_missile: bool = False
    collision_time: float | None = None
    collision_position: CartesianPosition | None = None
    collision_object_id: str | None = None
    collision_object_ids: tuple = ()
    aim_arrival_time: float | None = None
    aim_mode: str = 'tracked'
    aim_position: tuple | None = None
    release_aim_position: tuple | None = None
    aim_radius_m: float | None = None
    accuracy_total: int | None = None
    accuracy_dc: int | None = None
    accuracy_success: bool | None = None
    accuracy_outcome: str | None = None
    failure_margin: int | None = None
    aim_miss_direction: int | None = None
    prediction_samples: tuple = ()
    prediction_velocity: tuple = (0.0, 0.0, 0.0)
    prediction_acceleration: tuple = (0.0, 0.0, 0.0)
    prediction_uncertainty_m: float = 0.0
    aim_feature_id: str | None = None
    accuracy_model: str | None = None
    dispersion_sigma_degrees: float | None = None
    dispersion_angle_degrees: float | None = None
    dispersion_heading_degrees: float | None = None
    underdraw_fraction: float = 0.0
    dispersion_quantile_d100: int | None = None
    underdraw_quantile_d100: int | None = None
    # Piecewise ballistic motion after a committed subsecond redirection or
    # profile-supported collision. Rows are (start_time, x, y, z, vx, vy, vz).
    # The initial launch remains in the legacy fields above for provenance.
    trajectory_segments: tuple = ()
    # Immutable physical impact receipts; each row records the provisional
    # profile and the solver's scalar energy/momentum audit values.
    collision_receipts: tuple = ()
    embedded_in_target_id: str | None = None

    def __post_init__(self):
        if not self.source_action_id or self.status not in ('in_flight', 'landed', 'miss_unresolved'):
            raise ValueError('invalid native projectile flight identity/status')
        if self.target_id is not None and type(self.target_id) is not str:
            raise ValueError('projectile target must be a native Being identity')
        if (type(self.attack_bonus) is not int or type(self.range_dc_adjustment) is not int
                or self.range_dc_adjustment < 0 or type(self.source_moving) is not bool
                or self.attacker_id is not None and type(self.attacker_id) is not str
                or type(self.extra_damage) is not int
                or self.damage_potential is not None and (type(self.damage_potential) is not int
                    or self.damage_potential <= 0)
                or type(self.damage_penetration) is not str or not self.damage_penetration
                or self.impact_outcome not in (None, 'hit', 'feature_miss_incidental', 'simultaneous_contact', 'miss', 'fatal', 'target_moved', 'shield_blocked', 'object_contact', 'terminal_surface_contact', 'location_reached', 'accurate_no_contact')
                or type(getattr(self, 'is_missile', False)) is not bool
                or self.miss_direction is not None and (type(self.miss_direction) is not int
                    or self.miss_direction not in range(1,9))
                or self.impact_outcome == 'miss' and self.miss_direction is None
                or self.impact_outcome != 'miss' and self.miss_direction is not None
                or type(getattr(self, 'coup_de_grace', False)) is not bool):
            raise ValueError('invalid targeted projectile impact result')
        if ((self.collision_time is None) != (self.collision_position is None)
                or (self.collision_time is None) != (self.collision_object_id is None)
                or self.collision_object_id is not None and
                    (type(self.collision_object_id) is not str or not self.collision_object_id)
                or self.collision_time is not None
                and (type(self.collision_time) not in (int, float)
                     or not math.isfinite(self.collision_time)
                     or not self.release_time < self.collision_time <= self.impact_time)
                or self.collision_position is not None
                and type(self.collision_position) is not CartesianPosition
                or type(self.collision_object_ids) is not tuple
                or any(type(value) is not str or not value
                       for value in self.collision_object_ids)
                or len(set(self.collision_object_ids)) != len(self.collision_object_ids)
                or self.collision_object_ids and self.collision_object_id not in self.collision_object_ids):
            raise ValueError('invalid committed projectile obstacle contact')
        if (type(self.source_effect_identity) is not tuple or len(self.source_effect_identity) != 5
                or self.source_effect_identity[2] != self.source_action_id):
            raise ValueError('projectile must retain its native release effect identity')
        for value in (self.release_time, self.impact_time, self.landing_elevation_m):
            _finite_number(value, 'projectile flight value')
        if (self.aim_arrival_time is not None
                and (type(self.aim_arrival_time) not in (int, float)
                     or not math.isfinite(self.aim_arrival_time)
                     or not self.release_time < self.aim_arrival_time
                     or (not self.collision_receipts
                         and self.aim_arrival_time > self.impact_time))):
            raise ValueError('projectile aim-arrival receipt is invalid')
        if self.aim_mode not in ('tracked', 'fixed'):
            raise ValueError('projectile aim mode is invalid')
        if (self.aim_feature_id is not None and
                (self.aim_mode != 'tracked' or self.target_id is None
                 or type(self.aim_feature_id) is not str or not self.aim_feature_id)):
            raise ValueError('projectile feature aim receipt is invalid')
        if self.aim_mode == 'fixed' and (
                self.aim_position is None or self.release_aim_position is None
                or type(self.aim_radius_m) not in (int, float)
                or not math.isfinite(self.aim_radius_m) or self.aim_radius_m <= 0
                or not ((type(self.accuracy_total) is int
                    and type(self.accuracy_dc) is int
                    and type(self.accuracy_success) is bool)
                    or (self.accuracy_model == 'rayleigh-d100-v1'
                        and self.accuracy_total is None
                        and self.accuracy_dc is None
                        and self.accuracy_success is None))
                or (type(self.accuracy_success) is bool and not self.accuracy_success and (
                    type(self.failure_margin) is not int or self.failure_margin < 1
                    or type(self.aim_miss_direction) is not int
                    or self.aim_miss_direction not in range(1,9)))):
            raise ValueError('fixed-location aim receipt is incomplete')
        if (self.accuracy_model not in (None, 'rayleigh-d100-v1',
                                       'estimated-throw-rayleigh-d100-v1')
                or type(self.underdraw_fraction) not in (int, float)
                or not math.isfinite(self.underdraw_fraction)
                or not 0 <= self.underdraw_fraction <= .10):
            raise ValueError('projectile accuracy/underdraw receipt is invalid')
        for value in (self.dispersion_sigma_degrees,
                      self.dispersion_angle_degrees,
                      self.dispersion_heading_degrees):
            if value is not None and (type(value) not in (int, float)
                    or not math.isfinite(value)):
                raise ValueError('projectile dispersion receipt is invalid')
        if (self.dispersion_angle_degrees is not None
                and self.dispersion_angle_degrees < 0
                or self.dispersion_heading_degrees is not None
                and not 0 <= self.dispersion_heading_degrees < 360):
            raise ValueError('projectile dispersion receipt is outside its range')
        if (self.dispersion_quantile_d100 is not None
                and (type(self.dispersion_quantile_d100) is not int
                     or self.dispersion_quantile_d100 not in range(1, 101))):
            raise ValueError('projectile d100 dispersion quantile is invalid')
        if (self.underdraw_quantile_d100 is not None
                and (type(self.underdraw_quantile_d100) is not int
                     or self.underdraw_quantile_d100 not in range(1, 101))):
            raise ValueError('projectile d100 underdraw quantile is invalid')
        if (self.underdraw_fraction > 0
                and self.underdraw_quantile_d100 is None):
            raise ValueError('untrained Bow underdraw lacks its d100 quantile')
        if (type(self.trajectory_segments) is not tuple
                or any(type(row) is not tuple or len(row) != 7
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in row)
                    for row in self.trajectory_segments)
                or any(row[0] <= self.release_time for row in self.trajectory_segments)
                or tuple(row[0] for row in self.trajectory_segments)
                   != tuple(sorted(set(row[0] for row in self.trajectory_segments)))
                or type(self.collision_receipts) is not tuple
                or any(type(row) is not tuple or
                    (len(row) != 16 and not (row and row[0] == 'deflect'
                        and len(row) in (14, 20)))
                    or type(row[0]) is not str or not row[0]
                    or type(row[1]) is not str or not row[1]
                    or type(row[2]) is not str or not row[2]
                    or (row[0] != 'deflect'
                        and type(row[3]) not in (int, float))
                    or type(row[4]) not in (int, float)
                    or (row[0] != 'deflect' and row[4] < row[3])
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in (row[4:] if row and row[0] == 'deflect'
                                         else row[3:]))
                    for row in self.collision_receipts)):
            raise ValueError('projectile physical continuation/receipt is malformed')
        if self.collision_receipts:
            from projectile_physics import COLLISION_PROFILES
            for row in self.collision_receipts:
                if row[0] == 'deflect':
                    if (row[1] not in ('deflected', 'deflect_failed')
                            or row[3] == '' or row[4] <= self.release_time):
                        raise ValueError('projectile Deflect receipt is invalid')
                    continue
                (profile_id, mode, _target_id, at, exits, _x, _y, _z,
                 speed_before, speed_after, energy_before, energy_after,
                 dissipated, momentum_before, momentum_after, support_impulse) = row
                if (profile_id not in COLLISION_PROFILES
                        or mode not in ('rebound', 'stop', 'embedded', 'pass_through')
                        or at <= self.release_time
                        or speed_before <= 0
                        or min(energy_before, energy_after, dissipated) < 0
                        or not math.isclose(energy_before-energy_after, dissipated,
                            rel_tol=1e-9, abs_tol=1e-8)
                        or not math.isclose(momentum_before-momentum_after,
                            support_impulse, rel_tol=1e-9, abs_tol=1e-8)):
                    raise ValueError('projectile collision receipt fails its physical audit')
            receipt_time = lambda row: row[4] if row[0] == 'deflect' else row[3]
            continuation_times = tuple(receipt_time(row) for row in self.collision_receipts
                if row[1] in ('pass_through', 'rebound', 'deflected'))
            if (tuple(row[0] for row in self.trajectory_segments)
                    != continuation_times
                    or tuple(receipt_time(row) for row in self.collision_receipts)
                       != tuple(sorted(set(receipt_time(row) for row in self.collision_receipts)))):
                raise ValueError('projectile collision chronology and motion segments disagree')
        elif self.trajectory_segments:
            raise ValueError('projectile motion segment lacks a collision receipt')
        if (self.embedded_in_target_id is not None
                and (type(self.embedded_in_target_id) is not str
                     or not self.embedded_in_target_id
                     or self.status != 'landed'
                     or not self.collision_receipts
                     or self.collision_receipts[-1][1] != 'embedded'
                     or self.collision_receipts[-1][2] != self.embedded_in_target_id)):
            raise ValueError('embedded projectile target relationship is malformed')
        if (self.accuracy_model is not None
                and (self.dispersion_sigma_degrees is None
                     or self.dispersion_angle_degrees is None
                     or self.dispersion_heading_degrees is None
                     or self.dispersion_quantile_d100 is None)):
            raise ValueError('physical projectile accuracy receipt is incomplete')
        if self.accuracy_outcome is not None and self.accuracy_outcome not in (
                'normal', 'critical', 'fatal', 'miss', 'spectacular miss',
                'drop weapon', 'hit self'):
            raise ValueError('projectile accuracy outcome is invalid')
        if self.accuracy_success is not None and (
                type(self.accuracy_success) is not bool
                or type(self.accuracy_total) is not int
                or type(self.accuracy_dc) is not int
                or self.accuracy_outcome is None
                or self.accuracy_success != (self.accuracy_outcome in
                    ('normal', 'critical', 'fatal'))
                or (not self.accuracy_success and (
                    type(self.failure_margin) is not int or self.failure_margin < 1
                    or self.aim_miss_direction not in range(1, 9)))
                or (self.accuracy_success and
                    (self.failure_margin is not None or self.aim_miss_direction is not None))):
            raise ValueError('projectile accuracy receipt is inconsistent')
        if self.aim_radius_m is not None and (
                type(self.aim_radius_m) not in (int, float)
                or not math.isfinite(self.aim_radius_m) or self.aim_radius_m <= 0):
            raise ValueError('projectile aim radius is invalid')
        if (self.aim_miss_direction is not None
                and (type(self.aim_miss_direction) is not int
                     or self.aim_miss_direction not in range(1, 9))):
            raise ValueError('projectile aim miss direction is invalid')
        if (type(self.prediction_samples) is not tuple
                or len(self.prediction_samples) > 3
                or any(type(row) is not tuple or len(row) != 4
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in row) for row in self.prediction_samples)
                or any(type(vector) is not tuple or len(vector) != 3
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in vector) for vector in (
                        self.prediction_velocity, self.prediction_acceleration))
                or type(self.prediction_uncertainty_m) not in (int, float)
                or not math.isfinite(self.prediction_uncertainty_m)
                or self.prediction_uncertainty_m < 0):
            raise ValueError('projectile prediction receipt is malformed')
        for point in (self.aim_position, self.release_aim_position):
            if point is not None and (type(point) is not tuple or len(point) != 3
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in point)):
                raise ValueError('projectile aim point is invalid')
        if self.impact_time <= self.release_time:
            raise ValueError('projectile impact must follow release')
        if type(self.velocity_m_s) is not tuple or len(self.velocity_m_s) != 3:
            raise ValueError('projectile velocity must be a three-component tuple')
        for value in self.velocity_m_s:
            _finite_number(value, 'projectile velocity')
        if self.status == 'landed' and self.landing_recorded_at is None:
            raise ValueError('landed projectile requires its publication boundary')
        if self.status == 'miss_unresolved' and (self.landing_recorded_at is not None
                or self.impact_outcome != 'miss'):
            raise ValueError('unresolved projectile miss cannot claim a landing boundary')

    def position_at(self, time):
        time = _finite_number(time, 'projectile time')
        if self.collision_time is not None and time >= self.collision_time:
            return self.collision_position
        segment = next((row for row in reversed(self.trajectory_segments)
                        if time >= row[0]), None)
        if segment is None:
            origin, velocity, start_time = (self.release_position,
                self.velocity_m_s, self.release_time)
        else:
            start_time, *values = segment
            origin = CartesianPosition(*values[:3])
            velocity = tuple(values[3:])
        elapsed = max(time - start_time, 0.0)
        if self.impact_outcome != 'miss' or self.status != 'in_flight':
            elapsed = min(elapsed, max(0.0, self.impact_time - start_time))
        vx, vy, vz = velocity
        return CartesianPosition(origin.x + vx * elapsed,
            origin.y + vy * elapsed,
            origin.z + vz * elapsed - 5.0 * elapsed * elapsed)

    def active_motion_at(self, time):
        """Return the persisted ballistic origin, epoch and velocity at time."""
        segment = next((row for row in reversed(self.trajectory_segments)
                        if time >= row[0]), None)
        if segment is None:
            return self.release_time, self.release_position, self.velocity_m_s
        return segment[0], CartesianPosition(*segment[1:4]), tuple(segment[4:7])


@dataclass(frozen=True)
class ProjectileBoundaryState:
    """Target-owned committed position/status and source-Action causality."""
    source_action_id: str
    boundary: int
    position: CartesianPosition
    status: str
    impact_time: float | None = None
    source_effect_identity: tuple = ()
    impact_outcome: str | None = None
    miss_direction: int | None = None
    impact_damage: float = 0
    collision_object_id: str | None = None


def project_drag_free_trajectory(*, release_velocity_yd_s, release_position,
                                 landing_elevation_m, elevation_degrees,
                                 azimuth_degrees=0.0):
    """Project an authored point-mass launch onto a flat horizontal plane.

    Inputs are explicit scenario/calculation values. Coordinates and trajectory
    state use meters; the supplied velocity and reported horizontal range use
    yards/second and yards respectively. No collision, drag, wind, damage,
    bounce, RNG, or authoritative mutation is modeled.
    """
    release_velocity_yd_s = _finite_number(
        release_velocity_yd_s, 'release velocity', positive=True)
    if type(release_position) is not CartesianPosition:
        raise ValueError('release_position must be a native CartesianPosition in meters')
    landing_elevation_m = _finite_number(landing_elevation_m, 'landing elevation')
    elevation_degrees = _finite_number(elevation_degrees, 'elevation angle', nonnegative=True)
    azimuth_degrees = _finite_number(azimuth_degrees, 'azimuth angle')
    if elevation_degrees > 90.0:
        raise ValueError('elevation angle must be in the supported range 0..90 degrees')
    height = release_position.z - landing_elevation_m
    if height <= 0:
        raise ValueError('release point must be above the flat landing plane')

    speed_m_s = release_velocity_yd_s * 0.9144
    elevation = math.radians(elevation_degrees)
    azimuth = math.radians(azimuth_degrees)
    horizontal = speed_m_s * math.cos(elevation)
    velocity = (horizontal * math.cos(azimuth),
                horizontal * math.sin(azimuth),
                speed_m_s * math.sin(elevation))
    gravity = 10.0
    vz = velocity[2]
    flight_time = (vz + math.sqrt(vz * vz + 2.0 * gravity * height)) / gravity
    dx, dy = velocity[0] * flight_time, velocity[1] * flight_time
    landing = CartesianPosition(release_position.x + dx,
                                release_position.y + dy,
                                landing_elevation_m)
    horizontal_range_m = math.hypot(dx, dy)
    return DragFreeTrajectoryProjection(
        release_velocity_yd_s=release_velocity_yd_s,
        velocity_m_s=velocity,
        release_position=release_position,
        landing_position=landing,
        flight_time_s=flight_time,
        horizontal_range_m=horizontal_range_m,
        horizontal_range_yd=horizontal_range_m / 0.9144,
    )


def project_trajectory_from_velocity(*, velocity_m_s, release_position,
                                     landing_elevation_m):
    """Project a sampled 3-D launch vector to an explicit elevation plane."""
    if type(velocity_m_s) not in (tuple, list) or len(velocity_m_s) != 3:
        raise ValueError('projectile velocity must have three components')
    velocity = tuple(_finite_number(v, 'velocity component') for v in velocity_m_s)
    if type(release_position) is not CartesianPosition:
        raise TypeError('projectile launch requires a Cartesian release position')
    landing_elevation = _finite_number(landing_elevation_m, 'landing elevation')
    vx, vy, vz = velocity
    gravity = 10.0
    discriminant = vz*vz + 2.0*gravity*(release_position.z-landing_elevation)
    if discriminant < 0:
        raise ValueError('trajectory cannot reach the explicit landing elevation')
    flight_time = (vz + math.sqrt(max(0.0, discriminant))) / gravity
    if not math.isfinite(flight_time) or flight_time <= 0:
        raise ValueError('trajectory has no positive landing time')
    landing = CartesianPosition(release_position.x + vx*flight_time,
        release_position.y + vy*flight_time, landing_elevation)
    speed = math.sqrt(sum(v*v for v in velocity))
    horizontal_range = math.hypot(landing.x-release_position.x,
                                  landing.y-release_position.y)
    return DragFreeTrajectoryProjection(speed/0.9144, velocity,
        release_position, landing, flight_time, horizontal_range,
        horizontal_range/0.9144)


def aim_drag_free_trajectory_at_point(*, release_velocity_yd_s,
                                     release_position, target_position):
    """Return the lower ballistic arc to an explicitly represented point.

    This solves only the adopted drag-free point-mass equation. It does not
    establish a body silhouette, collision volume, line of sight, or hit.
    """
    if type(target_position) is not CartesianPosition:
        raise ValueError('target_position must be an explicit native CartesianPosition in meters')
    velocity = _finite_number(release_velocity_yd_s, 'release velocity', positive=True) * 0.9144
    dx = target_position.x - release_position.x
    dy = target_position.y - release_position.y
    dz = target_position.z - release_position.z
    horizontal_range = math.hypot(dx, dy)
    if horizontal_range <= 0:
        raise ValueError('target point must have a positive horizontal separation')
    gravity = 10.0
    discriminant = velocity**4 - gravity * (gravity * horizontal_range**2 + 2 * dz * velocity**2)
    if discriminant < 0:
        raise ValueError('target point is outside the supported ballistic reach at this launch speed')
    roots = ((velocity**2 - math.sqrt(discriminant)) / (gravity * horizontal_range),
             (velocity**2 + math.sqrt(discriminant)) / (gravity * horizontal_range))
    # A targeted throw may need an initially descending trajectory when its
    # explicit target is below the release point. The smaller ballistic root
    # is the shortest-time solution and remains within the point-mass model.
    tangent = min(roots)
    elevation = math.degrees(math.atan(tangent))
    azimuth = math.degrees(math.atan2(dy, dx))
    elevation_radians = math.radians(elevation)
    azimuth_radians = math.radians(azimuth)
    horizontal_speed = velocity * math.cos(elevation_radians)
    vx = horizontal_speed * math.cos(azimuth_radians)
    vy = horizontal_speed * math.sin(azimuth_radians)
    vz = velocity * math.sin(elevation_radians)
    flight_time = horizontal_range / horizontal_speed
    projection = DragFreeTrajectoryProjection(
        release_velocity_yd_s=release_velocity_yd_s,
        velocity_m_s=(vx, vy, vz),
        release_position=release_position,
        landing_position=target_position,
        flight_time_s=flight_time,
        horizontal_range_m=horizontal_range,
        horizontal_range_yd=horizontal_range / 0.9144)
    return elevation, azimuth, projection


def aim_drag_free_trajectory_or_max_range(*, release_velocity_yd_s,
                                         release_position, target_position):
    """Aim at a represented point, using the maximum-range arc if unreachable.

    This preserves an intended target while keeping the released Object on a
    physical trajectory when the point lies beyond the drag-free ballistic
    envelope. The fallback uses the 45-degree same-level maximum-range arc on
    the target's horizontal bearing; actual contacts still come from geometry.
    """
    try:
        return aim_drag_free_trajectory_at_point(
            release_velocity_yd_s=release_velocity_yd_s,
            release_position=release_position,
            target_position=target_position)
    except ValueError as exc:
        if 'outside the supported ballistic reach' not in str(exc):
            raise
        azimuth = math.degrees(math.atan2(
            target_position.y - release_position.y,
            target_position.x - release_position.x))
        projection = project_drag_free_trajectory(
            release_velocity_yd_s=release_velocity_yd_s,
            release_position=release_position,
            landing_elevation_m=target_position.z,
            elevation_degrees=45.0,
            azimuth_degrees=azimuth)
        return 45.0, azimuth, projection
