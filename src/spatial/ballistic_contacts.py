"""Pure exact contact queries for the native drag-free projectile model.

This reports geometry only. It never settles attacks, stops projectiles, changes
custody, applies damage, or decides which simultaneous contact physically wins.
Callers must supply immutable placements known to remain stationary for the
entire flight interval; this module deliberately has no authority to infer that
fact from a current Object position.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from spatial.geometry import AxisAlignedBox, Geometry3D, OrientedPanel
from spatial.state import CartesianPosition
from throwing import ProjectileFlight


@dataclass(frozen=True)
class BallisticObjectPlacement:
    """Explicit stationary geometry input, valid throughout the queried flight."""
    object_id: str
    geometry: Geometry3D
    position: CartesianPosition

    def __post_init__(self):
        if type(self.object_id) is not str or not self.object_id:
            raise ValueError("Object placement requires a stable identity")
        if not isinstance(self.geometry, Geometry3D):
            raise TypeError("Object placement requires explicit Geometry3D")
        if not isinstance(self.position, CartesianPosition):
            raise TypeError("Object placement requires an explicit Cartesian position")


@dataclass(frozen=True)
class BallisticContact:
    projectile_id: str
    object_id: str
    entry_time: float
    exit_time: float
    entry_position: CartesianPosition
    exit_position: CartesianPosition


def _real_roots(a: float, b: float, c: float) -> tuple[float, ...]:
    """Finite exact-degree roots; stable quadratic form with tangent support."""
    if a == 0.0:
        return () if b == 0.0 else (-c / b,)
    d = b*b - 4*a*c
    if d < 0.0:
        return ()
    if d == 0.0:
        return (-b / (2*a),)
    root = math.sqrt(d)
    q = -0.5 * (b + math.copysign(root, b))
    if q == 0.0:
        return ((-b-root)/(2*a), (-b+root)/(2*a))
    return (q/a, c/q)


def _box_intervals(flight: ProjectileFlight, box: AxisAlignedBox,
                   center: CartesianPosition, start: float, end: float):
    """Partition at exact face roots and classify open intervals and boundaries."""
    vx, vy, vz = flight.velocity_m_s
    p0 = flight.release_position
    roots = {start, end}
    for origin, speed, c, half in (
        (p0.x, vx, center.x, box.size_x/2),
        (p0.y, vy, center.y, box.size_y/2),
    ):
        if speed:
            roots.update(((c-half-origin)/speed, (c+half-origin)/speed))
    for level in (center.z-box.size_z/2, center.z+box.size_z/2):
        roots.update(_real_roots(-5.0, vz, p0.z-level))
    cuts = sorted(t for t in roots if start <= t <= end)

    def inside(t):
        return box.contains(flight.position_at(t), center)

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


def query_ballistic_contacts(flight: ProjectileFlight,
                             placements: tuple[BallisticObjectPlacement, ...]):
    """Return deterministic geometric contacts over a lawful represented flight.

    Supported exactly: global-axis-aligned boxes (solid volume intervals) and
    existing oriented vertical panels (zero-thickness surface contacts). Sphere,
    other Geometry3D implementations, uncertain placement history and moving
    Objects are intentionally outside this input contract. Since placements
    carry no motion history, callers must verify stationarity before calling.

    Times are absolute Encounter seconds. Same-time contacts are both returned,
    ordered by string Object ID solely for reproducible presentation; order does
    not declare collision precedence. Panel entry/exit coincide at the exact
    surface time. Floating arithmetic uses binary64; box interval endpoints are
    partitioned at analytic face roots, with 1e-10 s used only to merge adjacent
    intervals around shared roots.
    """
    if not isinstance(flight, ProjectileFlight):
        raise TypeError("flight must be a native ProjectileFlight")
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
        if isinstance(geometry, AxisAlignedBox):
            intervals = _box_intervals(flight, geometry, placed.position, start, end)
        elif isinstance(geometry, OrientedPanel):
            t = geometry.ballistic_intersection_time(
                flight.release_position, flight.velocity_m_s, end-start,
                placed.position, gravity_m_s2=10.0)
            intervals = () if t is None else ((start+t, start+t),)
        else:
            raise NotImplementedError(
                f"continuous ballistic contact is unsupported for {type(geometry).__name__}")
        for entry, exit in intervals:
            contacts.append(BallisticContact(
                flight.source_action_id, placed.object_id, entry, exit,
                flight.position_at(entry), flight.position_at(exit)))
    return tuple(sorted(contacts, key=lambda c: (c.entry_time, c.object_id, c.exit_time)))
