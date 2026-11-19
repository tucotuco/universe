"""Pure exact contact queries for the native drag-free projectile model.

This reports geometry only. It never settles attacks, stops projectiles, changes
custody, applies damage, or decides which simultaneous contact physically wins.
Callers must supply immutable placements known to remain stationary for the
entire flight interval; this module deliberately has no authority to infer that
fact from a current Object position.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

from spatial.geometry import AxisAlignedBox, Geometry3D, OrientedPanel
from spatial.state import CartesianPosition
from throwing import ProjectileFlight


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

    Supported exactly: global-axis-aligned boxes (solid volume intervals) and
    existing oriented vertical panels (zero-thickness surface contacts). Sphere,
    other Geometry3D implementations, uncertain placement history and moving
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
