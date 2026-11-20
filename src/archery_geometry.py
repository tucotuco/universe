"""Candidate physical envelope for a Being targeted by native Shoot.

This is an explicit engineering estimate, not adopted anatomy or continuous
collision settlement. It provides a posture-aware capsule for the existing
arrival-point check while the shared path-contact implementation remains open.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from spatial.state import CartesianPosition


POUNDS_TO_KILOGRAMS = 0.45359237
INCHES_TO_METERS = 0.0254


@dataclass(frozen=True)
class BeingHitEnvelope:
    """A capsule represented by its axis segment and radius, in meters."""

    axis_start: CartesianPosition
    axis_end: CartesianPosition
    radius_m: float
    posture: str

    def contains(self, point: CartesianPosition, *, tolerance_m=1e-9) -> bool:
        if type(point) is not CartesianPosition:
            raise TypeError('point must be a native CartesianPosition')
        if (type(tolerance_m) not in (int, float)
                or not math.isfinite(tolerance_m) or tolerance_m < 0):
            raise ValueError('tolerance must be finite and nonnegative')
        a, b = self.axis_start.as_tuple(), self.axis_end.as_tuple()
        p = point.as_tuple()
        axis = tuple(y-x for x, y in zip(a, b))
        length2 = sum(value*value for value in axis)
        projection = (0.0 if length2 == 0 else
            max(0.0, min(1.0, sum((p[i]-a[i])*axis[i] for i in range(3))/length2)))
        nearest = tuple(a[i]+projection*axis[i] for i in range(3))
        distance2 = sum((p[i]-nearest[i])**2 for i in range(3))
        limit = self.radius_m+tolerance_m
        return distance2 <= limit*limit


def being_hit_envelope(*, position: CartesianPosition, height_inches,
                       weight_lb, posture='standing', facing=None):
    """Derive the current candidate capsule from recorded height and weight.

    The radius is `clamp(0.22*(mass_kg/(70*height_m))**(1/3), .12, .35)`.
    Upright capsules use recorded stature; sitting and kneeling shorten their
    vertical axis by explicit proposed ratios. Lying/prone uses the recorded
    12-way heading as the horizontal body axis and requires that heading.
    """
    if type(position) is not CartesianPosition:
        raise TypeError('position must be a native CartesianPosition')
    for label, value in (('height', height_inches), ('weight', weight_lb)):
        if (type(value) not in (int, float) or not math.isfinite(value)
                or value <= 0):
            raise ValueError(f'{label} must be finite and positive')
    if type(posture) is not str:
        raise ValueError('posture must be a represented string')
    stature_m = height_inches*INCHES_TO_METERS
    mass_kg = weight_lb*POUNDS_TO_KILOGRAMS
    radius = max(.12, min(.35, .22*(mass_kg/(70.0*max(.5, stature_m)))**(1/3)))
    if posture in ('standing', 'upright'):
        axis_height = stature_m
        start = CartesianPosition(position.x, position.y,
                                  position.z+min(radius, axis_height/2))
        end = CartesianPosition(position.x, position.y,
                                position.z+max(axis_height-radius, axis_height/2))
    elif posture in ('kneeling', 'sitting'):
        factor = .70 if posture == 'kneeling' else .55
        axis_height = max(2*radius, stature_m*factor)
        start = CartesianPosition(position.x, position.y,
                                  position.z+min(radius, axis_height/2))
        end = CartesianPosition(position.x, position.y,
                                position.z+max(axis_height-radius, axis_height/2))
    elif posture in ('lying', 'prone'):
        if type(facing) is not int or not 0 <= facing < 12:
            raise ValueError('lying Being requires a represented 12-way heading')
        from hex_facing import facing_vector
        dx, dy = facing_vector(facing)
        half_segment = max(0.0, stature_m/2-radius)
        center = CartesianPosition(position.x+dx*stature_m/2,
                                   position.y+dy*stature_m/2,
                                   position.z+radius)
        start = CartesianPosition(center.x-dx*half_segment,
                                  center.y-dy*half_segment, center.z)
        end = CartesianPosition(center.x+dx*half_segment,
                                center.y+dy*half_segment, center.z)
    else:
        raise ValueError(f'unsupported represented posture: {posture}')
    return BeingHitEnvelope(start, end, radius, posture)
