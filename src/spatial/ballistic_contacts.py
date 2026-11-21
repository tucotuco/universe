"""Pure exact contact queries for the native drag-free projectile model.

This reports geometry only. It never settles attacks, stops projectiles, changes
custody, applies damage, or decides which simultaneous contact physically wins.
Callers must supply immutable placements known to remain stationary for the
entire flight interval; this module deliberately has no authority to infer that
fact from a current Object position.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import math

from spatial.geometry import AxisAlignedBox, Geometry3D, OrientedPanel, Sphere
from spatial.state import CartesianPosition
from throwing import ProjectileFlight


@dataclass(frozen=True)
class _CapsuleGeometry:
    """Interval-local capsule used for the proposed Being hit envelope."""
    axis_start: CartesianPosition
    axis_end: CartesianPosition
    radius: float


@dataclass(frozen=True)
class _NativeStationarityProof:
    object_identity: int
    object_id: str
    geometry_identity: int
    position: CartesianPosition
    covered_boundaries: tuple[int, ...]


@dataclass(frozen=True)
class BallisticObjectPlacement:
    """History-certified stationary placement, built by the native adapter."""
    object_id: str
    geometry: Geometry3D
    position: CartesianPosition
    covered_boundaries: tuple[int, ...]
    native_object_identity: int
    _proof: object = field(repr=False, compare=False)

    def __post_init__(self):
        if type(self.object_id) is not str or not self.object_id:
            raise ValueError("Object placement requires a stable identity")
        if not isinstance(self.geometry, Geometry3D):
            raise TypeError("Object placement requires explicit Geometry3D")
        if not isinstance(self.position, CartesianPosition):
            raise TypeError("Object placement requires an explicit Cartesian position")
        if (type(self._proof) is not _NativeStationarityProof
                or self._proof.object_identity != self.native_object_identity
                or self._proof.object_id != self.object_id
                or self._proof.geometry_identity != id(self.geometry)
                or self._proof.position != self.position
                or self._proof.covered_boundaries != self.covered_boundaries
                or type(self.covered_boundaries) is not tuple
                or not self.covered_boundaries):
            raise ValueError("placement must be certified from native committed history")


@dataclass(frozen=True)
class BallisticSegmentPlacement:
    """Explicit shape translation over one frozen movement segment."""

    object_id: str
    geometry: Geometry3D
    start_position: CartesianPosition
    velocity_m_s: tuple = (0.0, 0.0, 0.0)

    def __post_init__(self):
        if type(self.object_id) is not str or not self.object_id:
            raise ValueError('segment placement requires a stable Object ID')
        if not isinstance(self.geometry, (Geometry3D, _CapsuleGeometry)):
            raise TypeError('segment placement requires explicit Geometry3D')
        if type(self.start_position) is not CartesianPosition:
            raise TypeError('segment placement requires a Cartesian start position')
        if (type(self.velocity_m_s) is not tuple or len(self.velocity_m_s) != 3
                or any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in self.velocity_m_s)):
            raise ValueError('segment velocity must be a finite 3-vector')


@dataclass(frozen=True)
class BallisticContact:
    projectile_id: str
    source_action_id: str
    object_id: str
    entry_time: float
    exit_time: float
    entry_position: CartesianPosition
    exit_position: CartesianPosition


def _real_roots(a: float, b: float, c: float) -> tuple[float, ...]:
    """Finite exact-degree roots; stable quadratic form with tangent support."""
    if a == 0.0:
        return () if b == 0.0 else tuple(x for x in (-c / b,) if math.isfinite(x))
    d = b*b - 4*a*c
    if d < 0.0:
        return ()
    if d == 0.0:
        root = -b / (2*a)
        return (root,) if math.isfinite(root) else ()
    root = math.sqrt(d)
    q = -0.5 * (b + math.copysign(root, b))
    if q == 0.0:
        return tuple(x for x in ((-b-root)/(2*a), (-b+root)/(2*a))
                     if math.isfinite(x))
    return tuple(x for x in (q/a, c/q) if math.isfinite(x))


def _poly_value(coefficients, x):
    value = 0.0
    for coefficient in reversed(coefficients):
        value = value*x + coefficient
    return value


def _polynomial_roots_in(coefficients, low, high):
    """Isolate every real root of a degree <= 4 polynomial on an interval.

    Recursive derivative partitioning makes each open partition monotonic, so
    sign-change bisection finds every crossing and derivative roots retain
    tangent contacts. This small deterministic solver is used only for the
    quartic sphere/path equation; it avoids sampling fast projectiles at
    arbitrary time steps.
    """
    coefficients = list(coefficients)
    while len(coefficients) > 1 and coefficients[-1] == 0.0:
        coefficients.pop()
    degree = len(coefficients)-1
    if degree <= 0 or low > high:
        return ()
    if degree == 1:
        root = -coefficients[0]/coefficients[1]
        return (root,) if low <= root <= high and math.isfinite(root) else ()

    derivative = tuple(index*coefficients[index]
                       for index in range(1, len(coefficients)))
    critical = _polynomial_roots_in(derivative, low, high)
    cuts = [low]
    cuts.extend(root for root in critical if low < root < high)
    cuts.append(high)
    scale = max(1.0, *(abs(value) for value in coefficients),
                abs(low), abs(high))
    value_tolerance = 2e-12*scale
    roots = []
    for point in (*cuts, *critical):
        if low <= point <= high and abs(_poly_value(coefficients, point)) <= value_tolerance:
            roots.append(point)
    for left, right in zip(cuts, cuts[1:]):
        f_left = _poly_value(coefficients, left)
        f_right = _poly_value(coefficients, right)
        if f_left == 0.0 or f_right == 0.0 or (f_left < 0) == (f_right < 0):
            continue
        lo, hi = left, right
        sign_left = f_left < 0
        for _ in range(80):
            mid = (lo+hi)/2.0
            if mid == lo or mid == hi:
                break
            f_mid = _poly_value(coefficients, mid)
            if (f_mid < 0) == sign_left:
                lo = mid
            else:
                hi = mid
        roots.append((lo+hi)/2.0)
    roots.sort()
    unique = []
    for root in roots:
        if not unique or abs(root-unique[-1]) > 2e-10:
            unique.append(root)
    return tuple(unique)


def _sphere_intervals(flight, sphere, center, start, end):
    """Exact-degree ballistic sphere intervals, partitioned at quartic roots."""
    p0 = flight.release_position
    vx, vy, vz = flight.velocity_m_s
    dx, dy, dz = p0.x-center.x, p0.y-center.y, p0.z-center.z
    r = sphere.radius
    # Relative path is (dx+vx*t, dy+vy*t, dz+vz*t-5*t^2).
    coefficients = (
        dx*dx + dy*dy + dz*dz-r*r,
        2.0*(dx*vx + dy*vy + dz*vz),
        vx*vx + vy*vy + vz*vz - 10.0*dz,
        -10.0*vz,
        25.0,
    )
    elapsed_start, elapsed_end = start-flight.release_time, end-flight.release_time
    roots = _polynomial_roots_in(coefficients, elapsed_start, elapsed_end)
    cuts = sorted(set((elapsed_start, elapsed_end, *roots)))

    def inside(elapsed):
        return _poly_value(coefficients, elapsed) <= 1e-9

    pieces = []
    for left, right in zip(cuts, cuts[1:]):
        if inside((left+right)/2.0):
            pieces.append([left, right])
    for elapsed in cuts:
        if inside(elapsed):
            if pieces and elapsed <= pieces[-1][1]+1e-10:
                pieces[-1][1] = max(pieces[-1][1], elapsed)
            else:
                pieces.append([elapsed, elapsed])
    pieces.sort()
    merged = []
    for left, right in pieces:
        if merged and left <= merged[-1][1]+1e-10:
            merged[-1][1] = max(merged[-1][1], right)
        else:
            merged.append([left, right])
    return tuple((flight.release_time+left, flight.release_time+right)
                 for left, right in merged)


def _box_intervals(flight: ProjectileFlight, box: AxisAlignedBox,
                   center: CartesianPosition, start: float, end: float):
    """Partition at analytic face roots and classify intervals and boundaries."""
    vx, vy, vz = flight.velocity_m_s
    p0 = flight.release_position
    roots = {start, end}
    for origin, speed, c, half in (
        (p0.x, vx, center.x, box.size_x/2),
        (p0.y, vy, center.y, box.size_y/2),
    ):
        if speed:
            roots.update(flight.release_time + elapsed for elapsed in
                         ((c-half-origin)/speed, (c+half-origin)/speed))
    for level in (center.z-box.size_z/2, center.z+box.size_z/2):
        roots.update(flight.release_time + elapsed for elapsed in
                     _real_roots(-5.0, vz, p0.z-level))
    cuts = sorted(t for t in roots if start <= t <= end)

    def inside(t):
        point = flight.position_at(t)
        # 1e-9 m boundary tolerance absorbs binary64 root roundoff only.
        eps_m = 1e-9
        return all(abs(coord - origin) <= half + eps_m for coord, origin, half in
                   zip(point.as_tuple(), center.as_tuple(), box._halves()))

    pieces = []
    for left, right in zip(cuts, cuts[1:]):
        mid = (left + right)/2
        if inside(mid):
            pieces.append([left, right])
    for t in cuts:
        if inside(t):
            if pieces and (t <= pieces[-1][1] + 1e-10):
                pieces[-1][1] = max(pieces[-1][1], t)
            else:
                pieces.append([t, t])
    pieces.sort()
    merged = []
    for left, right in pieces:
        if merged and left <= merged[-1][1] + 1e-10:
            merged[-1][1] = max(merged[-1][1], right)
        else:
            merged.append([left, right])
    return tuple((a, b) for a, b in merged)


def _capsule_intervals(flight, capsule, start, end):
    """Exact quartic capsule contact, split at segment-axis projection roots."""
    a, b = capsule.axis_start.as_tuple(), capsule.axis_end.as_tuple()
    axis = tuple(y-x for x, y in zip(a, b))
    length2 = sum(value*value for value in axis)
    if length2 <= 1e-24:
        return _sphere_intervals(flight, Sphere(capsule.radius),
            capsule.axis_start, start, end)
    origin = flight.release_position
    q = (origin.x-a[0], origin.y-a[1], origin.z-a[2])
    velocity = flight.velocity_m_s
    # q(t) coefficients for x/y/z; vertical acceleration is -10 m/s².
    components = tuple((q[index], velocity[index], -5.0 if index == 2 else 0.0)
                       for index in range(3))
    dot_qq = [0.0]*5
    dot_axis = [0.0]*3
    for component, direction in zip(components, axis):
        for i, left in enumerate(component):
            for j, right in enumerate(component):
                dot_qq[i+j] += left*right
            dot_axis[i] += component[i]*direction
    radial = [dot_qq[i] - capsule.radius*capsule.radius*length2
              for i in range(5)]
    for i, left in enumerate(dot_axis):
        for j, right in enumerate(dot_axis):
            radial[i+j] -= left*right
    projection_poly = tuple(value/length2 for value in dot_axis)
    low, high = start-flight.release_time, end-flight.release_time
    cuts = {low, high}
    cuts.update(_polynomial_roots_in(radial, low, high))
    cuts.update(_real_roots(projection_poly[2], projection_poly[1],
                            projection_poly[0]))
    cuts.update(_real_roots(projection_poly[2], projection_poly[1],
                            projection_poly[0]-1.0))
    ordered = sorted(value for value in cuts if low <= value <= high)
    inside = []
    for left, right in zip(ordered, ordered[1:]):
        middle = (left+right)/2.0
        projection = _poly_value(projection_poly, middle)
        if (0.0 <= projection <= 1.0
                and _poly_value(radial, middle) <= 1e-9*length2):
            inside.append((left, right))
    for point in ordered:
        projection = _poly_value(projection_poly, point)
        if (0.0 <= projection <= 1.0
                and _poly_value(radial, point) <= 1e-9*length2):
            inside.append((point, point))
    # The finite cylinder and its two spherical caps are a closed union.
    inside.extend((left-flight.release_time, right-flight.release_time)
        for left, right in _sphere_intervals(flight, Sphere(capsule.radius),
                                             capsule.axis_start, start, end))
    inside.extend((left-flight.release_time, right-flight.release_time)
        for left, right in _sphere_intervals(flight, Sphere(capsule.radius),
                                             capsule.axis_end, start, end))
    inside.sort()
    merged = []
    for left, right in inside:
        if merged and left <= merged[-1][1]+1e-10:
            merged[-1][1] = max(merged[-1][1], right)
        else:
            merged.append([left, right])
    return tuple((flight.release_time+left, flight.release_time+right)
                 for left, right in merged)


def certify_native_stationary_placements(encounter, flight: ProjectileFlight,
        objects: tuple[object, ...]) -> tuple[BallisticObjectPlacement, ...]:
    """Build query inputs only after native history proves stationary positions.

    Every integral Encounter boundary from floor(release) through ceil(impact)
    must be present and have the same recorded position. Geometry types are
    immutable values, and this native path has no geometry-changing Action; the
    caller must not mutate ``Object.geometry`` outside committed Encounter work.
    """
    if not isinstance(flight, ProjectileFlight):
        raise TypeError("flight must be a native ProjectileFlight")
    if type(objects) is not tuple or not objects:
        raise TypeError("objects must be a nonempty tuple of native Objects")
    start_boundary = math.floor(flight.release_time)
    end_boundary = math.ceil(flight.impact_time)
    required = tuple(range(start_boundary, end_boundary + 1))
    committed = encounter.inspect_committed()
    if committed.latest_boundary < end_boundary:
        raise ValueError("committed history does not cover the full flight interval")
    placements = []
    seen_ids = set()
    for obj in objects:
        if obj.id in seen_ids:
            raise ValueError("placement Object identities must be unique")
        seen_ids.add(obj.id)
        if obj.id not in encounter.non_being_object_list:
            raise ValueError("Object must participate in the native Encounter")
        if encounter.universe.get_object_by_id(obj.id) is not obj:
            raise ValueError("Object identity must resolve to this native instance")
        if obj.geometry is None or obj.get_position() is None:
            raise ValueError("Object requires explicit geometry and a world position")
        history = committed.target_history(obj.id)
        by_boundary = {row.boundary: row for row in history}
        if any(boundary not in by_boundary for boundary in required):
            raise ValueError("committed Object position history has an interval gap")
        positions = tuple(by_boundary[boundary].position for boundary in required)
        if any(position is None for position in positions) or len(set(positions)) != 1:
            raise ValueError("Object position was not stationary for the entire flight")
        if obj.get_position() != positions[-1]:
            raise ValueError("current Object placement disagrees with committed history")
        proof = _NativeStationarityProof(
            id(obj), obj.id, id(obj.geometry), positions[0], required)
        placements.append(BallisticObjectPlacement(
            obj.id, obj.geometry, positions[0], required, id(obj), proof))
    return tuple(placements)


def query_ballistic_contacts(flight: ProjectileFlight,
                             placements: tuple[BallisticObjectPlacement, ...], *,
                             projectile_id: str):
    """Return deterministic geometric contacts over a lawful represented flight.

    Supported exactly: global-axis-aligned boxes (solid volume intervals),
    spheres (quartic ballistic intervals), and existing oriented vertical
    panels (zero-thickness surface contacts). Other Geometry3D implementations,
    uncertain placement history and moving
    Objects are intentionally outside this input contract. Placements are
    accepted only from ``certify_native_stationary_placements``, which checks
    committed history at every whole-second boundary spanning the flight.

    Times are absolute Encounter seconds. Same-time contacts are both returned,
    ordered by string Object ID solely for reproducible presentation; order does
    not declare collision precedence. Panel entry/exit coincide at the exact
    surface time. Floating arithmetic uses binary64; box interval endpoints are
    partitioned at analytic face roots. Boundary classification allows 1e-9 m
    numerical tolerance; 1e-10 s only merges adjacent intervals around shared
    roots.
    """
    if not isinstance(flight, ProjectileFlight):
        raise TypeError("flight must be a native ProjectileFlight")
    if type(projectile_id) is not str or not projectile_id:
        raise ValueError("stable projectile Object ID is required")
    if type(placements) is not tuple or any(
            not isinstance(p, BallisticObjectPlacement) for p in placements):
        raise TypeError("placements must be a tuple of explicit placements")
    ids = [p.object_id for p in placements]
    if len(ids) != len(set(ids)):
        raise ValueError("placement Object identities must be unique")
    if flight.status not in ("in_flight", "landed"):
        raise ValueError("only represented resolved flight intervals can be queried")
    start, end = flight.release_time, flight.impact_time
    contacts = []
    for placed in placements:
        geometry = placed.geometry
        if type(geometry) is AxisAlignedBox:
            intervals = _box_intervals(flight, geometry, placed.position, start, end)
        elif type(geometry) is Sphere:
            intervals = _sphere_intervals(flight, geometry, placed.position, start, end)
        elif type(geometry) is _CapsuleGeometry:
            intervals = _capsule_intervals(flight, geometry, start, end)
        elif type(geometry) is OrientedPanel:
            t = geometry.ballistic_intersection_time(
                flight.release_position, flight.velocity_m_s, end-start,
                placed.position, gravity_m_s2=10.0)
            intervals = () if t is None else ((start+t, start+t),)
        else:
            raise NotImplementedError(
                f"continuous ballistic contact is unsupported for {type(geometry).__name__}")
        for entry, exit in intervals:
            if (not math.isfinite(entry) or not math.isfinite(exit) or entry > exit):
                raise ValueError("contact solver returned an invalid time interval")
            entry_position, exit_position = flight.position_at(entry), flight.position_at(exit)
            contacts.append(BallisticContact(
                projectile_id, flight.source_action_id, placed.object_id,
                entry, exit,
                entry_position, exit_position))
    return tuple(sorted(contacts, key=lambda c: (c.entry_time, c.object_id, c.exit_time)))


def query_ballistic_segment_contacts(flight: ProjectileFlight,
        placements: tuple[BallisticSegmentPlacement, ...], *,
        projectile_id: str, start_time: float, end_time: float):
    """Find exact first-contact intervals against shapes translating linearly.

    Each placement is valid for this one movement segment only. Relative motion
    turns the projectile/shape pair into a drag-free ballistic path against a
    stationary shape, allowing the existing exact sphere, box and panel roots
    to be reused. This query is geometry evidence; native interval staging owns
    the authority to choose and publish a physical consequence.
    """
    if not isinstance(flight, ProjectileFlight):
        raise TypeError('flight must be a native ProjectileFlight')
    if type(projectile_id) is not str or not projectile_id:
        raise ValueError('stable projectile Object ID is required')
    if (type(start_time) not in (int, float) or not math.isfinite(start_time)
            or type(end_time) not in (int, float) or not math.isfinite(end_time)
            or start_time < flight.release_time or end_time <= start_time
            or end_time > flight.impact_time):
        raise ValueError('query interval must be a positive subinterval of the flight')
    if (type(placements) is not tuple or any(
            type(row) is not BallisticSegmentPlacement for row in placements)):
        raise TypeError('placements must be a tuple of explicit segment placements')
    ids = tuple(row.object_id for row in placements)
    if len(set(ids)) != len(ids):
        raise ValueError('segment placement Object identities must be unique')

    actual_start = flight.position_at(start_time)
    contacts = []
    origin = CartesianPosition(0.0, 0.0, 0.0)
    for row in placements:
        object_at_start = row.start_position
        relative_origin = CartesianPosition(*(
            point-center for point, center in zip(
                actual_start.as_tuple(), object_at_start.as_tuple())))
        flight_elapsed = start_time-flight.release_time
        projectile_velocity_at_start = (flight.velocity_m_s[0],
            flight.velocity_m_s[1], flight.velocity_m_s[2]-10.0*flight_elapsed)
        relative_velocity = tuple(a-b for a,b in zip(
            projectile_velocity_at_start, row.velocity_m_s))
        duration = end_time-start_time
        rel_end = CartesianPosition(
            relative_origin.x+relative_velocity[0]*duration,
            relative_origin.y+relative_velocity[1]*duration,
            relative_origin.z+relative_velocity[2]*duration-5.0*duration*duration)
        relative = replace(flight, release_time=start_time, impact_time=end_time,
            release_position=relative_origin, landing_position=rel_end,
            velocity_m_s=relative_velocity, status='in_flight',
            landing_recorded_at=None, impact_outcome=None, miss_direction=None,
        collision_time=None, collision_position=None, aim_arrival_time=None)
        geometry = row.geometry
        if type(geometry) is AxisAlignedBox:
            intervals = _box_intervals(relative, geometry, origin,
                                       start_time, end_time)
        elif type(geometry) is Sphere:
            intervals = _sphere_intervals(relative, geometry, origin,
                                          start_time, end_time)
        elif type(geometry) is _CapsuleGeometry:
            intervals = _capsule_intervals(relative, geometry,
                                           start_time, end_time)
        elif type(geometry) is OrientedPanel:
            elapsed = geometry.ballistic_intersection_time(
                relative_origin, relative_velocity, duration, origin,
                gravity_m_s2=10.0)
            intervals = (() if elapsed is None else
                         ((start_time+elapsed, start_time+elapsed),))
        else:
            raise NotImplementedError(
                f'continuous ballistic contact is unsupported for {type(geometry).__name__}')
        for entry, exit in intervals:
            contacts.append(BallisticContact(projectile_id,
                flight.source_action_id, row.object_id, entry, exit,
                flight.position_at(entry), flight.position_at(exit)))
    return tuple(sorted(contacts,
        key=lambda row:(row.entry_time, row.object_id, row.exit_time)))
