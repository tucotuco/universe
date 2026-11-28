import random
import unittest

from pull_physics import (combine_force_vectors, resolve_horizontal_pull,
                          resolve_one_axis_tug, sample_force_epsilon)
from archery_catalog import (SIEGE_ENGINE_PROFILES,
                             siege_engine_profile_for, siege_reference_velocity)


class PullPhysicsTests(unittest.TestCase):
    def test_static_and_kinetic_friction_use_separate_thresholds(self):
        stationary = resolve_horizontal_pull(position=(0, 0, 0), velocity=(0, 0, 0),
            force=(99, 0, 0), mass_kg=20, support_mass_kg=70,
            gravity_m_s2=10, support_static_coefficient=.6)
        self.assertFalse(stationary.sliding)
        self.assertEqual(stationary.position, (0, 0, 0))

        moving = resolve_horizontal_pull(position=(0, 0, 0), velocity=(0, 0, 0),
            force=(200, 0, 0), mass_kg=20, support_mass_kg=70,
            gravity_m_s2=10, support_static_coefficient=.6)
        self.assertTrue(moving.sliding)
        self.assertAlmostEqual(moving.acceleration[0], 6.5)
        self.assertAlmostEqual(moving.velocity[0], 6.5)
        self.assertAlmostEqual(moving.position[0], 3.25)

    def test_support_cap_is_hard_and_reported(self):
        result = resolve_horizontal_pull(position=(0, 0, 0), velocity=(0, 0, 0),
            force=(1000, 0, 0), mass_kg=10, support_mass_kg=5,
            gravity_m_s2=10, support_static_coefficient=.6)
        self.assertTrue(result.clipped)
        self.assertFalse(result.sliding)

    def test_friction_stops_without_reversal_and_rolling_uses_rolling_resistance(self):
        stopped = resolve_horizontal_pull(position=(0, 0, 0), velocity=(2, 0, 0),
            force=(0, 0, 0), mass_kg=20, support_mass_kg=70,
            gravity_m_s2=10, support_static_coefficient=.6)
        self.assertEqual(stopped.velocity, (0, 0, 0))
        self.assertAlmostEqual(stopped.position[0], 2 / 3.5)

        rolling = resolve_horizontal_pull(position=(0, 0, 0), velocity=(1, 0, 0),
            force=(0, 0, 0), mass_kg=20, support_mass_kg=70,
            gravity_m_s2=10, support_static_coefficient=.6, rolling=True)
        self.assertTrue(rolling.rolling)
        self.assertAlmostEqual(rolling.acceleration[0], -.5)

    def test_epsilon_draw_is_deterministic_and_bounded(self):
        first, second = random.Random(11), random.Random(11)
        samples = [sample_force_epsilon(first) for _ in range(64)]
        self.assertEqual(samples, [sample_force_epsilon(second) for _ in range(64)])
        self.assertGreaterEqual(min(samples), -.01)
        self.assertLessEqual(max(samples), .01)
        self.assertGreater(len(set(samples)), 1)

    def test_force_vectors_combine_and_equal_tug_forces_balance(self):
        self.assertEqual(combine_force_vectors(((120, 0, 0), (-120, 0, 0))),
                         (0.0, 0.0, 0.0))
        balanced = resolve_one_axis_tug(force_a_n=120, force_b_n=120,
            mass_a_kg=70, mass_b_kg=65)
        self.assertEqual(balanced.acceleration_m_s2, 0)
        self.assertEqual(balanced.tension_n, 120)
        moving = resolve_one_axis_tug(force_a_n=120, force_b_n=60,
            mass_a_kg=70, mass_b_kg=65, rope_mass_kg=5)
        self.assertAlmostEqual(moving.acceleration_m_s2, 60 / 140)
        self.assertAlmostEqual(moving.tension_n, 90)

    def test_adopted_siege_profiles_match_reference_energy_calibration(self):
        self.assertEqual(tuple(SIEGE_ENGINE_PROFILES),
                         ('Light catapult', 'Heavy catapult', 'Trebuchet'))
        expected = {'Light catapult': 40, 'Heavy catapult': 45, 'Trebuchet': 50}
        for weapon_type, velocity in expected.items():
            profile = siege_engine_profile_for(weapon_type)
            self.assertEqual(profile.reference_velocity_m_s, velocity)
            self.assertAlmostEqual(siege_reference_velocity(profile), velocity)
        self.assertEqual(siege_engine_profile_for('Ballista'), None)


if __name__ == '__main__':
    unittest.main()
