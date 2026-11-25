"""Versioned provisional physical-projectile sampling and collision laws.

All values in this module are engineering trial data, not measured universal
material constants.  Callers must select an explicit profile; there is no
material-name fallback.  Collision energy is kept separate from game HP.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from statistics import NormalDist

PROFILE_REGISTRY_VERSION = 1
CALIBRATION_STATUS = 'provisional engineering estimates'
COLLISION_PROFILE_TAG = 'universe.physical_projectile_collision_profile'
POUNDS_TO_KILOGRAMS = 0.45359237
G_M_S2 = 10.0
SHOOT_SIGMA0_DEGREES = 0.43
THROW_SIGMA_DEGREES = 1.0  # Explicit estimated profile; not Bow calibration.
UNDERDRAW_SIGMA_FRACTION = 0.05
UNDERDRAW_CAP_FRACTION = 0.10
MOMENTUM_TOLERANCE_KG_M_S = 1e-10
ENERGY_TOLERANCE_J = 1e-9


@dataclass(frozen=True)
class CollisionProfile:
    profile_id: str
    restitution: float
    entry_j: float = math.inf
    traverse_j: float = math.inf
    projectile_kind: str = 'any'
    target_kind: str = 'explicit'
    target_geometry: str = 'explicit'
    target_support: str = 'fixed or represented'
    status: str = CALIBRATION_STATUS

    def __post_init__(self):
        if (not self.profile_id or not 0 <= self.restitution <= 1
                or math.isnan(self.entry_j) or math.isnan(self.traverse_j)
                or self.entry_j < 0 or self.traverse_j < 0
                or (math.isfinite(self.entry_j) or math.isfinite(self.traverse_j))
                    and not (math.isfinite(self.entry_j) and
                             math.isfinite(self.traverse_j) and
                             0 <= self.entry_j < self.traverse_j)):
            raise ValueError('invalid provisional collision profile')

    @property
    def penetration_supported(self):
        return math.isfinite(self.entry_j) and math.isfinite(self.traverse_j)


# Explicit pair/profile rows from the approved collision-calibration handoff.
# Geometry/thickness/support conditions are part of each profile identity.
COLLISION_PROFILES = {
    row.profile_id: row for row in (
        CollisionProfile('wood_wood', .50, target_kind='wood', target_geometry='explicit wood body'),
        CollisionProfile('metal_metal', .65, target_kind='metal', target_geometry='explicit metal body'),
        CollisionProfile('stone_stone', .40, target_kind='stone', target_geometry='explicit stone body'),
        CollisionProfile('blunt_stone_wood', .30, projectile_kind='blunt stone',
                         target_kind='wood', target_geometry='explicit wood body'),
        CollisionProfile('arrow_wood_nonpenetrating', .10, projectile_kind='pointed arrow/bolt',
                         target_kind='9 mm limewood board', target_geometry='9 mm bare limewood'),
        CollisionProfile('arrow_metal_nonpenetrating', .15, projectile_kind='pointed arrow/bolt',
                         target_kind='1 mm supported iron/steel plate', target_geometry='1 mm supported plate'),
        CollisionProfile('elastic_ball_rigid', .75, projectile_kind='elastic ball',
                         target_kind='rigid surface', target_geometry='explicit rigid surface'),
        CollisionProfile('arrow_soft_tissue_030m', .05, 4.0, 80.0,
                         'pointed arrow/bolt', 'unarmored Being envelope', 'nominal 0.30 m traversal'),
        CollisionProfile('arrow_bare_limewood_9mm', .10, 10.0, 100.0,
                         'pointed arrow/bolt', 'limewood board', '9 mm bare board'),
        CollisionProfile('arrow_leather_limewood_9mm', .10, 15.0, 160.0,
                         'pointed arrow/bolt', 'leather-faced limewood', '9 mm wood + 2.5 mm leather'),
        CollisionProfile('arrow_supported_steel_1mm', .15, 130.0, 400.0,
                         'pointed arrow/bolt', 'iron/steel plate', '1 mm supported plate',
                         'firmly supported'),
        CollisionProfile('arrow_masonry_no_penetration', .10, projectile_kind='pointed arrow/bolt',
                         target_kind='masonry/thick stone', target_geometry='explicit masonry'),
        CollisionProfile('blunt_stone_wood_no_penetration', .30,
                         projectile_kind='blunt thrown stone', target_kind='wood/wooden shield',
                         target_geometry='explicit wood body'),
        CollisionProfile('blunt_stone_stone_no_penetration', .40,
                         projectile_kind='blunt thrown stone', target_kind='stone/stone shield',
                         target_geometry='explicit stone body'),
    )
}


@dataclass(frozen=True)
class CollisionResult:
    mode: str
    projectile_velocity_after_m_s: float
    target_velocity_after_m_s: float
    incoming_relative_speed_m_s: float
    outgoing_relative_speed_m_s: float
    relative_energy_before_j: float
    relative_energy_after_j: float
    dissipated_energy_j: float
    momentum_before_kg_m_s: float
    momentum_after_kg_m_s: float
    support_reaction_impulse_kg_m_s: float
    reduced_mass_kg: float
    profile_id: str


def _finite(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'{label} must be a finite number')
    return float(value)


def projectile_mass_kg(weight_lb):
    weight = _finite(weight_lb, 'Object weight')
    if weight <= 0:
        raise ValueError('Object weight must be positive')
    return weight * POUNDS_TO_KILOGRAMS


def rayleigh_deviation_degrees(*, quantile_d100, accuracy_points=0,
                              sigma_degrees=None):
    if type(quantile_d100) is not int or not 1 <= quantile_d100 <= 100:
        raise ValueError('Rayleigh magnitude requires one d100 result')
    if type(accuracy_points) is not int or accuracy_points < 0:
        raise ValueError('accuracy allocation must be a nonnegative integer')
    u = (quantile_d100 - .5) / 100.0
    sigma = (SHOOT_SIGMA0_DEGREES * 2.0 ** (-accuracy_points / 4.0)
             if sigma_degrees is None else _finite(sigma_degrees, 'Rayleigh sigma'))
    if sigma <= 0:
        raise ValueError('Rayleigh sigma must be positive')
    return sigma * math.sqrt(-2.0 * math.log1p(-u))


def half_normal_underdraw_fraction(*, quantile_d100):
    """Inverse half-normal quantile, clipped at 10% (point mass at cap)."""
    if type(quantile_d100) is not int or not 1 <= quantile_d100 <= 100:
        raise ValueError('underdraw variation requires one d100 result')
    u = (quantile_d100 - .5) / 100.0
    value = UNDERDRAW_SIGMA_FRACTION * NormalDist().inv_cdf((1.0 + u) / 2.0)
    return min(UNDERDRAW_CAP_FRACTION, max(0.0, value))


def perturb_velocity_direction(velocity_m_s, *, angular_degrees, heading_degrees):
    """Rotate a velocity by an uncapped 3-D angular error and preserve speed.

    Heading zero is the first deterministic perpendicular basis vector; the
    second is its right-handed cross product with the nominal direction.
    """
    if type(velocity_m_s) not in (tuple, list) or len(velocity_m_s) != 3:
        raise ValueError('velocity must have three components')
    vector = tuple(_finite(value, 'velocity component') for value in velocity_m_s)
    angle = math.radians(_finite(angular_degrees, 'angular error'))
    heading = math.radians(_finite(heading_degrees, 'angular heading'))
    if angle < 0 or heading < 0 or heading >= 360:
        raise ValueError('angular error or heading is outside its range')
    speed = math.sqrt(sum(value * value for value in vector))
    if speed <= 0:
        raise ValueError('velocity must be nonzero')
    axis = tuple(value / speed for value in vector)
    reference = (0.0, 0.0, 1.0) if abs(axis[2]) < .9 else (1.0, 0.0, 0.0)
    first = (axis[1]*reference[2]-axis[2]*reference[1],
             axis[2]*reference[0]-axis[0]*reference[2],
             axis[0]*reference[1]-axis[1]*reference[0])
    norm = math.sqrt(sum(value*value for value in first))
    first = tuple(value / norm for value in first)
    second = (axis[1]*first[2]-axis[2]*first[1],
              axis[2]*first[0]-axis[0]*first[2],
              axis[0]*first[1]-axis[1]*first[0])
    radial = tuple(math.cos(heading)*a + math.sin(heading)*b
                   for a, b in zip(first, second))
    outgoing = tuple(speed * (math.cos(angle)*a + math.sin(angle)*b)
                     for a, b in zip(axis, radial))
    return outgoing


def deflect_short_flight_penalty(seconds_since_release):
    elapsed = _finite(seconds_since_release, 'flight time to Deflector')
    if elapsed < 0:
        raise ValueError('flight time to Deflector cannot be negative')
    if elapsed >= 1.0 - 1e-12:
        return 0
    return max(0, math.ceil(10.0 * (1.0 - elapsed) - 1e-12))


def spherical_cap_direction(incoming_velocity, desired_polar_degrees, desired_azimuth_degrees,
                            margin, *, quantile_d100, heading_d100):
    """Sample uniform area on a margin-controlled cap around a desired vector.

    For margin zero the desired angles are ignored and the full sphere is used.
    """
    if type(margin) is not int or margin < 0:
        raise ValueError('Deflect margin must be a nonnegative integer')
    if any(type(value) is not int or not 1 <= value <= 100
           for value in (quantile_d100, heading_d100)):
        raise ValueError('cap sampling requires two d100 quantiles')
    incoming = tuple(_finite(value, 'incoming velocity') for value in incoming_velocity)
    if len(incoming) != 3:
        raise ValueError('incoming velocity must have three components')
    speed = math.sqrt(sum(value*value for value in incoming))
    if speed <= 0:
        raise ValueError('incoming velocity must be nonzero')
    # Desired polar direction is measured from incoming travel; polar zero
    # continues along the missile's current heading.
    axis = tuple(value/speed for value in incoming)
    if margin == 0:
        center_polar, center_azimuth, radius = 0.0, 0.0, 180.0
    else:
        center_polar = math.radians(_finite(desired_polar_degrees, 'desired polar direction'))
        center_azimuth = math.radians(_finite(desired_azimuth_degrees, 'desired azimuth direction'))
        if not 0 <= center_polar <= math.pi or not 0 <= center_azimuth < 2*math.pi:
            raise ValueError('desired polar/azimuth angles are outside their range')
        radius = math.radians(90.0 / (2 ** (margin - 1)))
    # Use 100 midpoint quantiles for cap cosine.  At m=0 the cosine is uniform
    # over [-1,1], which is the uniform-area distribution on the full sphere.
    u = (quantile_d100 - .5) / 100.0
    v = (heading_d100 - .5) / 100.0
    cos_radius = math.cos(radius)
    cos_offset = 1.0 - u * (1.0 - cos_radius)
    sin_offset = math.sqrt(max(0.0, 1.0 - cos_offset*cos_offset))
    azimuth = 2.0 * math.pi * v
    # Desired vector is expressed in a local frame: polar from forward, azimuth
    # around incoming. Build a stable orthonormal frame around the incoming axis.
    reference = (0.0, 0.0, 1.0) if abs(axis[2]) < .9 else (1.0, 0.0, 0.0)
    basis1 = (axis[1]*reference[2]-axis[2]*reference[1],
              axis[2]*reference[0]-axis[0]*reference[2],
              axis[0]*reference[1]-axis[1]*reference[0])
    norm = math.sqrt(sum(x*x for x in basis1)); basis1 = tuple(x/norm for x in basis1)
    basis2 = (axis[1]*basis1[2]-axis[2]*basis1[1],
              axis[2]*basis1[0]-axis[0]*basis1[2],
              axis[0]*basis1[1]-axis[1]*basis1[0])
    if margin == 0:
        desired = axis
    else:
        desired = tuple(math.cos(center_polar)*a + math.sin(center_polar)*
                        (math.cos(center_azimuth)*b + math.sin(center_azimuth)*c)
                        for a, b, c in zip(axis, basis1, basis2))
    reference = (0.0, 0.0, 1.0) if abs(desired[2]) < .9 else (1.0, 0.0, 0.0)
    tangent = (desired[1]*reference[2]-desired[2]*reference[1],
               desired[2]*reference[0]-desired[0]*reference[2],
               desired[0]*reference[1]-desired[1]*reference[0])
    norm = math.sqrt(sum(x*x for x in tangent)); tangent = tuple(x/norm for x in tangent)
    bitangent = (desired[1]*tangent[2]-desired[2]*tangent[1],
                 desired[2]*tangent[0]-desired[0]*tangent[2],
                 desired[0]*tangent[1]-desired[1]*tangent[0])
    direction = tuple(cos_offset*a + sin_offset*(math.cos(azimuth)*b +
                        math.sin(azimuth)*c)
                      for a, b, c in zip(desired, tangent, bitangent))
    # Avoid quantized samples producing an unchanged velocity for an incoming
    # direction exactly coincident with the chosen/cap center.
    dot = sum(a*b for a, b in zip(direction, tuple(x/speed for x in incoming)))
    if dot > 1.0 - 1e-14:
        direction = tuple(cos_radius*a + math.sin(radius)*b
                          for a, b in zip(desired, tangent))
    return tuple(speed*component for component in direction)


def resolve_collision_1d(*, projectile_mass, target_mass, projectile_velocity,
                         target_velocity, profile):
    """Resolve one contact-axis response. ``target_mass=None`` means anchored."""
    mp = _finite(projectile_mass, 'projectile mass')
    up = _finite(projectile_velocity, 'projectile velocity')
    ut = 0.0 if target_mass is None else _finite(target_velocity, 'target velocity')
    if mp <= 0 or type(profile) is not CollisionProfile:
        raise ValueError('collision requires positive projectile mass and explicit profile')
    anchored = target_mass is None
    mt = math.inf if anchored else _finite(target_mass, 'target mass')
    if not anchored and mt <= 0:
        raise ValueError('target mass must be positive or explicitly anchored')
    relative = up - ut
    if relative <= 0:
        raise ValueError('projectile must be approaching target on the chosen axis')
    mu = mp if anchored else mp*mt/(mp+mt)
    energy = .5*mu*relative*relative
    energy_tolerance = max(ENERGY_TOLERANCE_J, abs(energy)*1e-12)
    if energy <= profile.entry_j + energy_tolerance:
        mode = 'rebound' if profile.restitution > 0 else 'stop'
        after_relative = -profile.restitution*relative
    elif energy <= profile.traverse_j + energy_tolerance:
        mode, after_relative = 'embedded', 0.0
    else:
        mode = 'pass_through'
        after_relative = math.sqrt(max(0.0, relative*relative -
                                       2.0*profile.traverse_j/mu))
        if after_relative <= 0:
            raise ArithmeticError('pass-through profile did not produce positive relative speed')
    if anchored:
        up_after = after_relative
        ut_after = 0.0
        before_momentum = mp*up
        after_momentum = mp*up_after
        reaction = before_momentum-after_momentum
    else:
        center = (mp*up + mt*ut)/(mp+mt)
        up_after = center + mt/(mp+mt)*after_relative
        ut_after = center - mp/(mp+mt)*after_relative
        before_momentum = mp*up+mt*ut
        after_momentum = mp*up_after+mt*ut_after
        reaction = 0.0
    after_energy = .5*mu*after_relative*after_relative
    dissipated = energy-after_energy
    if (dissipated < -ENERGY_TOLERANCE_J
            or abs((before_momentum-after_momentum)-reaction) > MOMENTUM_TOLERANCE_KG_M_S):
        raise ArithmeticError('collision response violates energy or momentum accounting')
    if not anchored and abs(before_momentum-after_momentum) > MOMENTUM_TOLERANCE_KG_M_S:
        raise ArithmeticError('free collision does not conserve contact-axis momentum')
    return CollisionResult(mode, up_after, ut_after, relative, after_relative,
        energy, after_energy, max(0.0, dissipated), before_momentum,
        after_momentum, reaction, mu, profile.profile_id)


def sensitivity_profile(profile, *, work_scale=1.0, restitution_delta=0.0):
    if type(profile) is not CollisionProfile:
        raise TypeError('explicit provisional collision profile required')
    if (type(work_scale) not in (int, float) or not math.isfinite(work_scale)
            or work_scale <= 0 or type(restitution_delta) not in (int, float)
            or not math.isfinite(restitution_delta)):
        raise ValueError('invalid sensitivity parameters')
    return CollisionProfile(profile.profile_id + ':sensitivity',
        min(1.0, max(0.0, profile.restitution+restitution_delta)),
        profile.entry_j*work_scale, profile.traverse_j*work_scale,
        profile.projectile_kind, profile.target_kind, profile.target_geometry,
        profile.target_support, profile.status)
