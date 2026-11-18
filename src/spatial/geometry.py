#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Simple physical extents in Universe's continuous Cartesian space.

These primitives are independent of planetary cells and Encounter overlays.
Their reference point is the owning Entity's authoritative global position.
AxisAlignedBox axes currently follow the global frame; rotating bodies and
composite shapes are deliberately deferred.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import math
from typing import Optional, Tuple

from spatial.state import CartesianPosition


SegmentInterval = Tuple[float, float]  # entry/exit fractions along a finite segment


def _positive_finite(value, name):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError(f"{name} must be numeric") from exc
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and positive")
    from measured_values import truncate_measurement
    value = truncate_measurement(value)
    if value <= 0.0:
        raise ValueError(f"{name} is too small for authoritative hundredth-unit precision")
    return value


def _point(value, name):
    if not isinstance(value, CartesianPosition):
        raise TypeError(f"{name} must be a CartesianPosition")
    return value


@dataclass(frozen=True)
class Bounds3D:
    """World-axis-aligned bounding bounds, useful for candidate indexing."""

    minimum: CartesianPosition
    maximum: CartesianPosition

    def __post_init__(self):
        _point(self.minimum, "minimum")
        _point(self.maximum, "maximum")
        if any(low > high for low, high in zip(self.minimum.as_tuple(), self.maximum.as_tuple())):
            raise ValueError("minimum must not exceed maximum")

    def contains(self, point: CartesianPosition) -> bool:
        _point(point, "point")
        return all(low <= x <= high for low, x, high in zip(
            self.minimum.as_tuple(), point.as_tuple(), self.maximum.as_tuple()
        ))


class Geometry3D(ABC):
    """Immutable local shape measured relative to an Entity's global position."""

    @abstractmethod
    def bounds(self, center: CartesianPosition) -> Bounds3D:
        """Return world-aligned bounds for this shape at ``center``."""

    @abstractmethod
    def contains(self, point: CartesianPosition, center: CartesianPosition) -> bool:
        """Whether this shape occupies the given global point (boundary included)."""

    @abstractmethod
    def segment_interval(self, start: CartesianPosition, end: CartesianPosition,
                         center: CartesianPosition) -> Optional[SegmentInterval]:
        """Return entry/exit fractions along the *finite* global segment.

        Fractions are clamped to [0, 1]. A tangent returns a zero-length
        interval. None means there is no intersection. Geometry only: opacity
        and perception are evaluated separately.
        """

    @abstractmethod
    def to_dict(self) -> dict:
        """A JSON-compatible, explicitly typed shape description."""


@dataclass(frozen=True)
class Sphere(Geometry3D):
    """Sphere centered on its Entity's position, with radius in world units."""

    radius: float
    _MEASURED_ATTRIBUTES = frozenset(("radius",))

    def __post_init__(self):
        object.__setattr__(self, "radius", _positive_finite(self.radius, "radius"))

    def bounds(self, center):
        _point(center, "center")
        r = self.radius
        return Bounds3D(CartesianPosition(center.x-r, center.y-r, center.z-r),
                        CartesianPosition(center.x+r, center.y+r, center.z+r))

    def contains(self, point, center):
        _point(point, "point")
        _point(center, "center")
        return sum(c*c for c in point.relative_to(center)) <= self.radius**2

    def segment_interval(self, start, end, center):
        _point(start, "start")
        _point(end, "end")
        _point(center, "center")
        fx, fy, fz = start.relative_to(center)
        dx, dy, dz = end.relative_to(start)
        a = dx*dx + dy*dy + dz*dz
        c = fx*fx + fy*fy + fz*fz - self.radius*self.radius
        if a == 0.0:
            return (0.0, 0.0) if c <= 0.0 else None
        b = 2.0*(fx*dx + fy*dy + fz*dz)
        discriminant = b*b - 4.0*a*c
        if discriminant < 0.0:
            return None
        root = math.sqrt(discriminant)
        t0 = (-b-root)/(2.0*a)
        t1 = (-b+root)/(2.0*a)
        enter, exit = max(0.0, t0), min(1.0, t1)
        return (enter, exit) if enter <= exit else None

    def to_dict(self):
        return {"type": "sphere", "radius": self.radius}


@dataclass(frozen=True)
class AxisAlignedBox(Geometry3D):
    """Box with full x/y/z side lengths, aligned to global Cartesian axes.

    This initial primitive intentionally has no orientation model. The future
    oriented-box implementation must not alter the meaning of this class.
    """

    size_x: float
    size_y: float
    size_z: float
    _MEASURED_ATTRIBUTES = frozenset(("size_x", "size_y", "size_z"))

    def __post_init__(self):
        for name in ("size_x", "size_y", "size_z"):
            object.__setattr__(self, name, _positive_finite(getattr(self, name), name))

    def _halves(self):
        return (self.size_x/2.0, self.size_y/2.0, self.size_z/2.0)

    def bounds(self, center):
        _point(center, "center")
        cx, cy, cz = center.as_tuple()
        hx, hy, hz = self._halves()
        return Bounds3D(CartesianPosition(cx-hx, cy-hy, cz-hz),
                        CartesianPosition(cx+hx, cy+hy, cz+hz))

    def contains(self, point, center):
        _point(point, "point")
        _point(center, "center")
        return all(abs(coord) <= half for coord, half in
                   zip(point.relative_to(center), self._halves()))

    def segment_interval(self, start, end, center):
        _point(start, "start")
        _point(end, "end")
        _point(center, "center")
        offset = start.relative_to(center)
        direction = end.relative_to(start)
        low, high = 0.0, 1.0
        for p, d, half in zip(offset, direction, self._halves()):
            if d == 0.0:
                if abs(p) > half:
                    return None
                continue
            t0, t1 = (-half-p)/d, (half-p)/d
            if t0 > t1:
                t0, t1 = t1, t0
            low, high = max(low, t0), min(high, t1)
            if low > high:
                return None
        return (low, high)

    def to_dict(self):
        return {"type": "axis_aligned_box", "size_x": self.size_x,
                "size_y": self.size_y, "size_z": self.size_z}


@dataclass(frozen=True)
class OrientedPanel(Geometry3D):
    """Finite vertical, zero-thickness rectangular panel above its ground anchor.

    ``anchor`` is the center of the panel's bottom edge. ``facing`` uses the
    native 12-way horizontal convention and points along the panel normal.
    The rectangle spans ``width_m`` across its tangent and ``height_m`` above
    the anchor. It is a surface: no undocumented panel thickness is invented.
    """

    width_m: float
    height_m: float
    facing: int
    _MEASURED_ATTRIBUTES = frozenset(("width_m", "height_m"))
    _PLANE_EPSILON_M = 1e-9

    def __post_init__(self):
        object.__setattr__(self, "width_m", _positive_finite(self.width_m, "width_m"))
        object.__setattr__(self, "height_m", _positive_finite(self.height_m, "height_m"))
        from hex_facing import validate_facing
        object.__setattr__(self, "facing", validate_facing(self.facing))

    def _axes(self):
        from hex_facing import facing_vector
        nx, ny = facing_vector(self.facing)
        return (nx, ny), (-ny, nx)

    def bounds(self, center):
        _point(center, "center")
        _normal, tangent = self._axes()
        hx = abs(tangent[0]) * self.width_m / 2.0
        hy = abs(tangent[1]) * self.width_m / 2.0
        return Bounds3D(CartesianPosition(center.x-hx, center.y-hy, center.z),
                        CartesianPosition(center.x+hx, center.y+hy,
                                          center.z+self.height_m))

    def contains(self, point, center):
        _point(point, "point")
        _point(center, "center")
        normal, tangent = self._axes()
        dx, dy, dz = point.relative_to(center)
        scale = max(1.0, abs(dx), abs(dy), abs(dz), self.width_m, self.height_m)
        eps = max(self._PLANE_EPSILON_M, 16.0 * math.ulp(scale))
        return (abs(dx*normal[0] + dy*normal[1]) <= eps
                and abs(dx*tangent[0] + dy*tangent[1]) <= self.width_m/2.0 + eps
                and -eps <= dz <= self.height_m + eps)

    @staticmethod
    def _clip_interval(origin, delta, low, high, interval):
        left, right = interval
        if delta == 0.0:
            return interval if low <= origin <= high else None
        a, b = (low-origin)/delta, (high-origin)/delta
        if a > b:
            a, b = b, a
        left, right = max(left, a), min(right, b)
        return (left, right) if left <= right else None

    def segment_interval(self, start, end, center):
        _point(start, "start")
        _point(end, "end")
        _point(center, "center")
        normal, tangent = self._axes()
        sx, sy, sz = start.relative_to(center)
        ex, ey, ez = end.relative_to(center)
        nx0 = sx*normal[0] + sy*normal[1]
        nx1 = ex*normal[0] + ey*normal[1]
        dn = nx1 - nx0
        scale = max(1.0, abs(nx0), abs(nx1), self.width_m, self.height_m)
        eps = max(self._PLANE_EPSILON_M, 16.0 * math.ulp(scale))
        if abs(dn) <= eps:
            if abs(nx0) > eps:
                return None
            u0 = sx*tangent[0] + sy*tangent[1]
            u1 = ex*tangent[0] + ey*tangent[1]
            interval = self._clip_interval(u0, u1-u0, -self.width_m/2.0,
                                           self.width_m/2.0, (0.0, 1.0))
            if interval is None:
                return None
            return self._clip_interval(sz, ez-sz, 0.0, self.height_m, interval)
        t = -nx0 / dn
        if not -eps <= t <= 1.0 + eps:
            return None
        t = min(1.0, max(0.0, t))
        u0 = sx*tangent[0] + sy*tangent[1]
        u1 = ex*tangent[0] + ey*tangent[1]
        u, z = u0 + t*(u1-u0), sz + t*(ez-sz)
        return ((t, t) if abs(u) <= self.width_m/2.0 + eps
                and -eps <= z <= self.height_m + eps else None)

    def ballistic_intersection_time(self, release_position, velocity_m_s,
                                    duration_s, anchor, gravity_m_s2=10.0):
        """Return the first elapsed time a drag-free ballistic path meets panel.

        The represented path has constant horizontal velocity and vertical
        acceleration ``-gravity_m_s2``. This exact surface test does not sample
        one-second points, so a fast projectile cannot step through the panel.
        """
        _point(release_position, "release_position")
        _point(anchor, "anchor")
        if (type(velocity_m_s) not in (tuple, list) or len(velocity_m_s) != 3
                or any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in velocity_m_s)
                or type(duration_s) not in (int, float) or not math.isfinite(duration_s)
                or duration_s < 0
                or type(gravity_m_s2) not in (int, float)
                or not math.isfinite(gravity_m_s2) or gravity_m_s2 < 0):
            raise ValueError("ballistic path values must be finite and nonnegative where required")
        normal, tangent = self._axes()
        dx, dy, dz = release_position.relative_to(anchor)
        vx, vy, vz = (float(value) for value in velocity_m_s)
        signed = dx*normal[0] + dy*normal[1]
        normal_speed = vx*normal[0] + vy*normal[1]
        eps = self._PLANE_EPSILON_M
        if abs(normal_speed) > eps:
            elapsed = -signed / normal_speed
            if elapsed < -eps or elapsed > duration_s + eps:
                return None
            elapsed = min(float(duration_s), max(0.0, elapsed))
            across = (dx + vx*elapsed)*tangent[0] + (dy + vy*elapsed)*tangent[1]
            height = dz + vz*elapsed - 0.5*gravity_m_s2*elapsed*elapsed
            return (elapsed if abs(across) <= self.width_m/2.0 + eps
                    and -eps <= height <= self.height_m + eps else None)
        if abs(signed) > eps:
            return None
        # The trajectory lies in the panel plane. Intersect its horizontal
        # linear coordinate with the panel width, then partition the vertical
        # quadratic at both panel-height roots and choose its first valid time.
        tangent_start = dx*tangent[0] + dy*tangent[1]
        tangent_speed = vx*tangent[0] + vy*tangent[1]
        horizontal = self._clip_interval(tangent_start, tangent_speed,
            -self.width_m/2.0-eps, self.width_m/2.0+eps, (0.0, float(duration_s)))
        if horizontal is None:
            return None
        left, right = horizontal
        boundaries = {left, right}
        for level in (0.0, self.height_m):
            a, b, c = -0.5*gravity_m_s2, vz, dz-level
            if abs(a) <= eps:
                if abs(b) > eps:
                    root = -c/b
                    if left <= root <= right:
                        boundaries.add(root)
                continue
            discriminant = b*b - 4*a*c
            if discriminant < 0:
                continue
            root = math.sqrt(discriminant)
            for value in ((-b-root)/(2*a), (-b+root)/(2*a)):
                if left <= value <= right:
                    boundaries.add(value)
        ordered = sorted(boundaries)
        candidates = list(ordered)
        candidates.extend((first+last)/2.0 for first, last in zip(ordered, ordered[1:]))
        for elapsed in sorted(candidates):
            height = dz + vz*elapsed - 0.5*gravity_m_s2*elapsed*elapsed
            if -eps <= height <= self.height_m + eps:
                return max(0.0, elapsed)
        return None

    def to_dict(self):
        return {"type": "oriented_panel", "width_m": self.width_m,
                "height_m": self.height_m, "facing": self.facing}


def geometry_from_dict(data: dict) -> Geometry3D:
    """Restore one of the supported initial shapes without guessing geometry."""
    if not isinstance(data, dict):
        raise TypeError("geometry data must be a mapping")
    if data.get("type") == "sphere":
        return Sphere(data["radius"])
    if data.get("type") == "axis_aligned_box":
        return AxisAlignedBox(data["size_x"], data["size_y"], data["size_z"])
    if data.get("type") == "oriented_panel":
        return OrientedPanel(data["width_m"], data["height_m"], data["facing"])
    raise ValueError("unknown geometry type")
