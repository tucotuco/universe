"""Bounded deterministic horizontal Pull physics for Encounter resolution.

This module contains the force/motion calculation only. Callers remain
responsible for supplying native, represented masses, support and grip facts,
and for committing the returned velocity/position atomically.
"""
from dataclasses import dataclass
import math

POUNDS_TO_KILOGRAMS = 0.45359237
STANDARD_GRAVITY_M_S2 = 10.0
SUPPORT_TRACTION_COEFFICIENTS = {
    'ice': 0.10,
    'wet/slippery ground': 0.25,
    'loose ground': 0.40,
    'ordinary firm ground': 0.60,
    'high traction': 0.90,
}
OBJECT_STATIC_FRICTION = 0.50
OBJECT_KINETIC_FRICTION = 0.35
OBJECT_ROLLING_RESISTANCE = 0.05


def support_traction_coefficient(surface):
    try:
        return SUPPORT_TRACTION_COEFFICIENTS[surface]
    except (KeyError, TypeError) as exc:
        raise ValueError('Pull support surface has no adopted traction profile') from exc


def supported_mass_kg(body_mass_lb, equipment_masses_lb=()):
    """Convert represented body plus applicable carried equipment to kg."""
    values = (body_mass_lb, *tuple(equipment_masses_lb))
    if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0
           for value in values):
        raise ValueError('supported masses must be finite nonnegative pounds')
    return sum(values) * POUNDS_TO_KILOGRAMS


def intrinsic_reference_force_n(effective_strength):
    """R74 horizontal reference force from the adopted heavy-load table."""
    from movement_intent import effective_lift_limit_lb
    heavy_load_lb = effective_lift_limit_lb(effective_strength)
    if heavy_load_lb is None:
        raise ValueError('effective Strength is outside the adopted carrying-capacity table')
    return (heavy_load_lb * POUNDS_TO_KILOGRAMS * STANDARD_GRAVITY_M_S2)


@dataclass(frozen=True)
class PullMotion:
    position: tuple
    velocity: tuple
    acceleration: tuple
    clipped: bool
    sliding: bool
    rolling: bool


@dataclass(frozen=True)
class TugMotion:
    acceleration_m_s2: float
    tension_n: float
    clipped: bool
    force_a_n: float
    force_b_n: float


@dataclass(frozen=True)
class RopeCapture:
    """State immediately after an inelastic, axial slack-Rope capture."""
    velocity_a: tuple
    velocity_b: tuple
    velocity_rope: tuple
    axis: tuple


def resolve_slack_rope_capture(*, position_a, velocity_a, position_b,
                               velocity_b, rope_velocity, mass_a_kg,
                               mass_b_kg, rope_mass_kg):
    """Apply the one-axis inelastic capture impulse with half the Rope mass
    allocated to each endpoint. Tangential components remain unchanged.

    The caller detects the exact instant at which the available Rope span is
    reached. This function conserves axial momentum and makes endpoint axial
    velocities equal, so the unilateral constraint can remain taut.
    """
    vectors = (position_a, velocity_a, position_b, velocity_b, rope_velocity)
    if any(type(row) not in (tuple, list) or len(row) != 3 for row in vectors):
        raise ValueError('Rope capture requires finite three-vectors')
    vectors = tuple(tuple(float(value) for value in row) for row in vectors)
    if any(not math.isfinite(value) for row in vectors for value in row):
        raise ValueError('Rope capture requires finite three-vectors')
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in (mass_a_kg, mass_b_kg, rope_mass_kg)) or min(
               mass_a_kg, mass_b_kg) <= 0 or rope_mass_kg < 0:
        raise ValueError('Rope capture masses are outside their physical domain')
    pa, va, pb, vb, vr = vectors
    delta = tuple(pb[i] - pa[i] for i in range(3))
    distance = math.sqrt(sum(value * value for value in delta))
    if distance <= 1e-12:
        raise ValueError('Rope capture axis is undefined at coincident endpoints')
    axis = tuple(value / distance for value in delta)
    half_rope = float(rope_mass_kg) / 2
    total = float(mass_a_kg) + float(mass_b_kg) + 2 * half_rope
    axial = (float(mass_a_kg) * sum(va[i] * axis[i] for i in range(3))
             + float(mass_b_kg) * sum(vb[i] * axis[i] for i in range(3))
             + half_rope * sum(vr[i] * axis[i] for i in range(3)) * 2) / total

    def constrained(vector):
        current = sum(vector[i] * axis[i] for i in range(3))
        return tuple(vector[i] + (axial - current) * axis[i]
                     for i in range(3))

    return RopeCapture(constrained(va), constrained(vb), constrained(vr), axis)


def unit_horizontal(vector):
    if type(vector) not in (tuple, list) or len(vector) != 3:
        raise ValueError('Pull direction must be a three-component vector')
    values = tuple(float(value) for value in vector)
    if not all(math.isfinite(value) for value in values) or abs(values[2]) > 1e-12:
        raise ValueError('Pull direction must be finite and horizontal')
    magnitude = math.hypot(values[0], values[1])
    if magnitude <= 1e-12:
        raise ValueError('Pull direction must be nonzero')
    return (values[0] / magnitude, values[1] / magnitude, 0.0)


def sample_force_epsilon(rng):
    """Return an exactly reproducible discrete uniform sample in [-.01,.01]."""
    if not hasattr(rng, 'getrandbits'):
        raise TypeError('native RNG required')
    numerator = rng.getrandbits(53)
    return -0.01 + 0.02 * (numerator / ((1 << 53) - 1))


def varied_pull_force(nominal_force_n, direction, epsilon, *, transmission_limit_n=None):
    """Apply one participant's sampled variation, then enforce grip limits."""
    if (type(nominal_force_n) not in (int, float)
            or not math.isfinite(nominal_force_n) or nominal_force_n < 0
            or type(epsilon) not in (int, float) or not math.isfinite(epsilon)
            or not -0.01 <= epsilon <= 0.01):
        raise ValueError('Pull force and epsilon are outside their adopted domain')
    unit = unit_horizontal(direction)
    sampled = nominal_force_n * (1.0 + epsilon)
    applied, clipped = _limit_force(sampled, transmission_limit_n)
    return tuple(value * applied for value in unit), clipped


def combine_force_vectors(vectors):
    """Combine applied force vectors in caller-provided stable participant order."""
    total = [0.0, 0.0, 0.0]
    for vector in vectors:
        if type(vector) not in (tuple, list) or len(vector) != 3:
            raise ValueError('force vector must have three components')
        values = tuple(float(value) for value in vector)
        if not all(math.isfinite(value) for value in values):
            raise ValueError('force vector must be finite')
        for index, value in enumerate(values):
            total[index] += value
    return tuple(total)


def resolve_one_axis_tug(*, force_a_n, force_b_n, mass_a_kg,
                         mass_b_kg, rope_mass_kg=0.0,
                         grip_limit_a_n=None, grip_limit_b_n=None):
    """Resolve adopted taut, inextensible, one-axis rope tug mechanics.

    Forces are external ground forces. Internal rope tension is returned for
    validation but is never added to the system's net force a second time.
    """
    values = (force_a_n, force_b_n, mass_a_kg, mass_b_kg, rope_mass_kg)
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in values):
        raise ValueError('tug inputs must be finite numbers')
    if mass_a_kg <= 0 or mass_b_kg <= 0 or rope_mass_kg < 0:
        raise ValueError('tug masses are outside their physical domain')
    applied_a, clipped_a = _limit_force(float(force_a_n), grip_limit_a_n)
    applied_b, clipped_b = _limit_force(float(force_b_n), grip_limit_b_n)
    total_mass = mass_a_kg + mass_b_kg + rope_mass_kg
    acceleration = (applied_a - applied_b) / total_mass
    # Tension on A side is the force needed to accelerate A with the system;
    # opposite-side consistency follows from the same free-body equation.
    tension = applied_a - mass_a_kg * acceleration
    if tension < -1e-9:
        raise ValueError('the supplied taut-rope state implies negative tension')
    return TugMotion(acceleration, max(0.0, tension), clipped_a or clipped_b,
                     applied_a, applied_b)


def _limit_force(force, limit):
    if limit is None:
        return force, False
    if type(limit) not in (int, float) or not math.isfinite(limit) or limit < 0:
        raise ValueError('grip transmission limit must be nonnegative and finite')
    magnitude = abs(force)
    if magnitude <= limit:
        return force, False
    return math.copysign(limit, force), True


def resolve_horizontal_pull(*, position, velocity, force, mass_kg,
                            support_mass_kg, gravity_m_s2,
                            support_static_coefficient,
                            object_static_coefficient=OBJECT_STATIC_FRICTION,
                            object_kinetic_coefficient=OBJECT_KINETIC_FRICTION,
                            rolling_resistance_coefficient=OBJECT_ROLLING_RESISTANCE,
                            rolling=False, friction_mass_kg=None, duration_s=1.0,
                            transmission_limit_n=None):
    """Resolve one horizontal force over a bounded constant-force interval.

    Static support friction caps the applied horizontal force. Object friction
    is separate and only applies when an Object is already sliding/rolling or
    the force exceeds its static threshold. The stopping branch clamps before
    velocity reversal and uses the exact constant-acceleration displacement.
    """
    def vec(name, value):
        if type(value) not in (tuple, list) or len(value) != 3:
            raise ValueError(f'{name} must have three components')
        result = tuple(float(item) for item in value)
        if not all(math.isfinite(item) for item in result):
            raise ValueError(f'{name} must be finite')
        return result

    origin = vec('position', position)
    initial = vec('velocity', velocity)
    applied = vec('force', force)
    if abs(applied[2]) > 1e-9 or abs(initial[2]) > 1e-9:
        raise ValueError('this Pull solver supports horizontal contact only')
    numbers = (mass_kg, support_mass_kg, gravity_m_s2, support_static_coefficient,
               object_static_coefficient, object_kinetic_coefficient,
               rolling_resistance_coefficient, duration_s)
    if (any(type(value) not in (int, float) or not math.isfinite(value)
            for value in numbers if value is not None)
            or (support_static_coefficient is not None
                and (type(support_static_coefficient) not in (int, float)
                     or not math.isfinite(support_static_coefficient)))):
        raise ValueError('Pull physical inputs must be finite numbers')
    friction_mass = mass_kg if friction_mass_kg is None else friction_mass_kg
    if (mass_kg <= 0 or support_mass_kg < 0 or gravity_m_s2 < 0 or duration_s <= 0
            or type(friction_mass) not in (int, float)
            or not math.isfinite(friction_mass) or friction_mass < 0
            or (support_static_coefficient is not None and support_static_coefficient < 0)
            or min(object_static_coefficient,
                   object_kinetic_coefficient, rolling_resistance_coefficient) < 0):
        raise ValueError('Pull mass, time and resistance inputs are outside their physical domain')
    clipped = False
    force_length = math.hypot(applied[0], applied[1])
    if transmission_limit_n is not None:
        if (type(transmission_limit_n) not in (int, float)
                or not math.isfinite(transmission_limit_n) or transmission_limit_n < 0):
            raise ValueError('grip transmission limit must be nonnegative and finite')
        if force_length > transmission_limit_n:
            ratio = transmission_limit_n / force_length if force_length else 0.0
            applied = (applied[0] * ratio, applied[1] * ratio, 0.0)
            force_length = transmission_limit_n
            clipped = True
    support_limit = (None if support_static_coefficient is None else
                     support_static_coefficient * support_mass_kg * gravity_m_s2)
    if support_limit is not None and force_length > support_limit:
        ratio = support_limit / force_length if force_length else 0.0
        applied = (applied[0] * ratio, applied[1] * ratio, 0.0)
        force_length = support_limit
        clipped = True

    speed = math.hypot(initial[0], initial[1])
    obj_static = object_static_coefficient * friction_mass * gravity_m_s2
    moving = speed > 1e-12
    sliding = moving or force_length > obj_static
    if not sliding:
        return PullMotion(origin, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
                          clipped, False, False)
    if rolling:
        resistance = rolling_resistance_coefficient * friction_mass * gravity_m_s2
    elif moving:
        resistance = object_kinetic_coefficient * friction_mass * gravity_m_s2
    else:
        resistance = object_kinetic_coefficient * friction_mass * gravity_m_s2
    if moving:
        resistance_vector = (resistance * initial[0] / speed,
                             resistance * initial[1] / speed)
    elif force_length > 1e-12:
        resistance_vector = (resistance * applied[0] / force_length,
                             resistance * applied[1] / force_length)
    else:
        resistance_vector = (0.0, 0.0)
    ax = (applied[0] - resistance_vector[0]) / mass_kg
    ay = (applied[1] - resistance_vector[1]) / mass_kg
    acceleration_length = math.hypot(ax, ay)
    if moving and acceleration_length > 1e-12:
        opposing = -(ax * initial[0] + ay * initial[1])
        if opposing > 0:
            deceleration = opposing / speed
            stopping_time = speed / deceleration
            if stopping_time <= duration_s:
                distance = speed * stopping_time * 0.5
                direction = (initial[0] / speed, initial[1] / speed)
                final = (0.0, 0.0, 0.0)
                return PullMotion((origin[0] + direction[0] * distance,
                                   origin[1] + direction[1] * distance, origin[2]),
                                  final, (0.0, 0.0, 0.0), clipped, True, rolling)
    final = (initial[0] + ax * duration_s,
             initial[1] + ay * duration_s, 0.0)
    displacement = tuple((initial[i] + final[i]) * duration_s / 2 for i in range(2))
    # If an opposed constant force would reverse motion, stop at the exact
    # zero crossing and remain at rest for the rest of this interval.
    if moving and initial[0] * final[0] + initial[1] * final[1] < 0:
        delta = math.hypot(final[0] - initial[0], final[1] - initial[1])
        stop = speed / max(delta / duration_s, 1e-30)
        direction = (initial[0] / speed, initial[1] / speed)
        distance = speed * stop / 2
        return PullMotion((origin[0] + direction[0] * distance,
                           origin[1] + direction[1] * distance, origin[2]),
                          (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
                          clipped, True, rolling)
    return PullMotion((origin[0] + displacement[0], origin[1] + displacement[1], origin[2]),
                      final, (ax, ay, 0.0), clipped, True, rolling)
