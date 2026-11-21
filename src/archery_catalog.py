"""Versioned reference profiles for the candidate physical archery rules.

Reference energies are engineering estimates, not measured weapon constants.
Each launched Object keeps its own configured mass; realized energy may be
overridden on an individual launcher with ``universe.archery_energy_j``.
"""
from dataclasses import dataclass


ENERGY_TAG = 'universe.archery_energy_j'


@dataclass(frozen=True)
class BowProfile:
    weapon_type: str
    ammunition: tuple
    energy_j: float
    min_mass_kg: float
    max_mass_kg: float
    first_shot_seconds: int
    between_release_seconds: int
    increment_yards: int
    damage: int
    penetration: str
    minimum_strength: int | None
    mechanism: str


# R61 weapon timing, damage, penetration and increments are retained. Values
# for transferred energy, compatible mass envelope, first preparation and
# minimum Strength are proposed in the 2026-11-20 implementation supplement.
PROFILES = {
    'Shortbow': BowProfile('Shortbow', ('Arrow (light)', 'Arrow (war)'), 65, .045, .090, 2, 6, 20, 4, 'P', 8, 'hand-drawn'),
    'Pelletbow': BowProfile('Pelletbow', ('Pellet (stone)', 'Pellet (lead)'), 20, .020, .050, 2, 6, 30, 5, 'B', 8, 'hand-drawn'),
    'Longbow': BowProfile('Longbow', ('Arrow (light)', 'Arrow (war)'), 115, .045, .110, 2, 6, 30, 6, 'P', 10, 'hand-drawn'),
    'Composite shortbow': BowProfile('Composite shortbow', ('Arrow (light)', 'Arrow (war)'), 90, .045, .100, 2, 6, 20, 4, 'P', 8, 'hand-drawn'),
    'Composite longbow': BowProfile('Composite longbow', ('Arrow (light)', 'Arrow (war)'), 135, .050, .120, 2, 6, 30, 6, 'P', 8, 'hand-drawn'),
    'Hand crossbow': BowProfile('Hand crossbow', ('Bolt, hand crossbow (light)',), 15, .020, .045, 1, 7, 10, 4, 'P', None, 'manual-spanning'),
    'Light crossbow': BowProfile('Light crossbow', ('Bolt, light crossbow',), 70, .050, .110, 1, 8, 25, 8, 'P', None, 'manual-spanning'),
    'Heavy crossbow': BowProfile('Heavy crossbow', ('Bolt, heavy crossbow',), 180, .070, .150, 1, 9, 40, 10, 'P', None, 'mechanical-spanning'),
    'Repeating crossbow': BowProfile('Repeating crossbow', ('Bolt, repeating crossbow',), 20, .020, .050, 2, 2, 25, 8, 'P', None, 'six-bolt-magazine'),
    'Ballista': BowProfile('Ballista', ('Bolt, ballista', 'Dart, ballista'), 2200, .800, 1.800, 6, 18, 40, 15, 'B,P', None, 'mounted-crew-operated'),
}


def profile_for(weapon_type):
    return PROFILES.get(weapon_type)


def validate_pairing(weapon_type, ammunition_type, mass_kg):
    """Return the reference row after validating a concrete native pairing."""
    profile = profile_for(weapon_type)
    if profile is None:
        raise ValueError('unsupported launcher definition')
    if ammunition_type not in profile.ammunition:
        raise ValueError('launcher and ammunition types are incompatible')
    if type(mass_kg) not in (int, float) or mass_kg <= 0:
        raise ValueError('ammunition mass must be finite and positive')
    if not profile.min_mass_kg <= mass_kg <= profile.max_mass_kg:
        raise ValueError('ammunition mass is outside the supported launcher profile')
    return profile
