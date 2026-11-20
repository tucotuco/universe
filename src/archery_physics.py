"""Small, scenario-opt-in energy model for physical bow launches.

These inputs describe an individual realized launcher/ammunition pair. This
module defines no default bow calibration or canonical Shoot contract.
"""
import math

POUNDS_TO_KILOGRAMS = 0.45359237
ARCHERY_PROFILE_TAG = 'universe.experimental_archery_profile'


def projectile_mass_kg(weight_lb):
    if type(weight_lb) not in (int, float) or not math.isfinite(weight_lb) or weight_lb <= 0:
        raise ValueError('projectile weight must be finite positive pounds')
    return weight_lb * POUNDS_TO_KILOGRAMS


def launch_speed_m_s(*, effective_energy_j, projectile_mass_kg_value):
    energy = effective_energy_j
    mass = projectile_mass_kg_value
    if type(energy) not in (int, float) or not math.isfinite(energy) or energy <= 0:
        raise ValueError('effective transferred energy must be finite positive joules')
    if type(mass) not in (int, float) or not math.isfinite(mass) or mass <= 0:
        raise ValueError('projectile mass must be finite positive kilograms')
    return math.sqrt(2.0 * energy / mass)


def validate_profile(profile):
    """Validate an explicit per-instance experimental launcher profile."""
    required = {'version', 'effective_energy_j', 'ammunition_type',
                'preparation_seconds', 'between_release_seconds',
                'strength_compatible',
                'release_height_m', 'elevation_degrees', 'azimuth_degrees',
                'landing_elevation_m'}
    if type(profile) is not dict or set(profile) != required:
        raise ValueError('experimental bow profile has an unknown or incomplete schema')
    if profile['version'] != 1 or type(profile['ammunition_type']) is not str or not profile['ammunition_type']:
        raise ValueError('experimental bow profile version or ammunition pairing is invalid')
    if type(profile['strength_compatible']) is not bool:
        raise ValueError('experimental bow profile needs an explicit scenario compatibility fact')
    for key in ('effective_energy_j', 'preparation_seconds', 'between_release_seconds',
                'release_height_m',
                'elevation_degrees', 'azimuth_degrees', 'landing_elevation_m'):
        value = profile[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f'experimental bow profile {key} must be finite')
    if (profile['effective_energy_j'] <= 0 or profile['preparation_seconds'] <= 0
            or profile['between_release_seconds'] <= 0
            or profile['release_height_m'] <= 0
            or not 0 <= profile['elevation_degrees'] <= 90):
        raise ValueError('experimental bow profile values are outside supported bounds')
    return dict(profile)
