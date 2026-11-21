"""Explicit, instance-authored physical regions for precise Shoot targets.

Regions are opt-in data on a Being's mutable current definition and include
explicit observer IDs allowed to aim at them. They never infer anatomy from
race or catalogue dimensions. The current spatial model translates regions
with the Being and leaves their axes world-aligned.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

FEATURE_REGIONS_TAG = 'universe.archery_feature_regions'


def _finite_vector(values, label):
    if (type(values) not in (tuple, list) or len(values) != 3
            or any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in values)):
        raise ValueError(f'{label} must be a finite three-component vector')
    return tuple(float(value) for value in values)


def validate_feature_regions(value):
    """Return canonical authored feature rows; reject ambiguous tag data."""
    if type(value) is not dict:
        raise ValueError('archery feature regions must be a dictionary')
    result = {}
    for feature_id, row in value.items():
        if (type(feature_id) is not str or not feature_id.strip()
                or type(row) is not dict
                or set(row) != {'offset_m', 'radius_m', 'observer_ids'}):
            raise ValueError('archery feature entry has an invalid ID or schema')
        offset = _finite_vector(row['offset_m'], 'feature offset')
        radius = row['radius_m']
        if (type(radius) not in (int, float) or not math.isfinite(radius)
                or radius <= 0):
            raise ValueError('archery feature radius must be finite and positive')
        observer_ids = row['observer_ids']
        if (type(observer_ids) not in (tuple, list) or not observer_ids
                or any(type(identity) is not str or not identity.strip()
                       for identity in observer_ids)
                or len(set(observer_ids)) != len(observer_ids)):
            raise ValueError('archery feature needs unique authorized observer IDs')
        result[feature_id] = {'offset_m': offset, 'radius_m': float(radius),
                              'observer_ids': tuple(observer_ids)}
    return result


def define_archery_feature(being, feature_id, *, offset_m, radius_m, observer_ids):
    """Attach an explicit spherical region to one Being instance.

    `offset_m` is measured from the Being's position using world-aligned x/y/z
    axes. A parent-position change carries the region; rotation is unsupported.
    Only Beings named in `observer_ids` may choose this region as an aim point.
    """
    from being import BeingInstance
    if type(being) is not BeingInstance:
        raise TypeError('archery feature owner must be a native BeingInstance')
    if type(feature_id) is not str or not feature_id.strip():
        raise ValueError('archery feature requires a stable nonempty ID')
    offset = _finite_vector(offset_m, 'feature offset')
    if type(radius_m) not in (int, float) or not math.isfinite(radius_m) or radius_m <= 0:
        raise ValueError('archery feature radius must be finite and positive')
    if (type(observer_ids) not in (tuple, list) or not observer_ids
            or any(type(identity) is not str or not identity.strip()
                   for identity in observer_ids)
            or len(set(observer_ids)) != len(observer_ids)):
        raise ValueError('archery feature needs unique authorized observer IDs')
    tags = being.current.tags
    existing = validate_feature_regions(tags.get(FEATURE_REGIONS_TAG, {}))
    if feature_id in existing:
        raise ValueError(f'archery feature {feature_id!r} is already defined')
    existing[feature_id] = {'offset_m': offset, 'radius_m': float(radius_m),
                            'observer_ids': tuple(observer_ids)}
    tags[FEATURE_REGIONS_TAG] = existing
    return existing[feature_id]


def feature_region_for(being_or_tags, feature_id):
    """Resolve a validated region from a Being or its authored tag mapping."""
    if type(feature_id) is not str or not feature_id:
        return None
    tags = (being_or_tags.current.tags if hasattr(being_or_tags, 'current')
            else being_or_tags)
    if type(tags) is not dict:
        return None
    try:
        return validate_feature_regions(tags.get(FEATURE_REGIONS_TAG, {})).get(feature_id)
    except ValueError:
        return None


def feature_center(parent_position, region):
    """Translate an authored region by its committed parent position."""
    from spatial.state import CartesianPosition
    if type(parent_position) is not CartesianPosition:
        raise ValueError('feature owner position is unavailable')
    if (not isinstance(region, Mapping)
            or set(region) != {'offset_m', 'radius_m', 'observer_ids'}):
        raise ValueError('feature region is malformed')
    dx, dy, dz = _finite_vector(region['offset_m'], 'feature offset')
    return CartesianPosition(parent_position.x + dx, parent_position.y + dy,
                             parent_position.z + dz)
