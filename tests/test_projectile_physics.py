import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from projectile_physics import (
    COLLISION_PROFILES,
    CollisionProfile,
    deflect_short_flight_penalty,
    half_normal_underdraw_fraction,
    perturb_velocity_direction,
    projectile_mass_kg,
    rayleigh_deviation_degrees,
    resolve_collision_1d,
    sensitivity_profile,
    spherical_cap_direction,
)


class ProjectilePhysicsTests(unittest.TestCase):
    def test_reference_80g_115j_supported_targets(self):
        mass = .08
        velocity = math.sqrt(2*115/mass)
        bare = resolve_collision_1d(projectile_mass=mass, target_mass=None,
            projectile_velocity=velocity, target_velocity=0,
            profile=COLLISION_PROFILES['arrow_bare_limewood_9mm'])
        leather = resolve_collision_1d(projectile_mass=mass, target_mass=None,
            projectile_velocity=velocity, target_velocity=0,
            profile=COLLISION_PROFILES['arrow_leather_limewood_9mm'])
        steel = resolve_collision_1d(projectile_mass=mass, target_mass=None,
            projectile_velocity=velocity, target_velocity=0,
            profile=COLLISION_PROFILES['arrow_supported_steel_1mm'])
        self.assertEqual(bare.mode, 'pass_through')
        self.assertAlmostEqual(bare.projectile_velocity_after_m_s, 19.364916731, places=7)
        self.assertEqual(leather.mode, 'embedded')
        self.assertEqual(steel.mode, 'rebound')
        self.assertAlmostEqual(steel.projectile_velocity_after_m_s, -8.042853971, places=7)
        self.assertAlmostEqual(bare.dissipated_energy_j, 100.0, places=8)
        self.assertAlmostEqual(steel.dissipated_energy_j, 112.4125, places=7)

    def test_free_target_conserves_momentum_and_loses_selected_work(self):
        profile = COLLISION_PROFILES['arrow_bare_limewood_9mm']
        result = resolve_collision_1d(projectile_mass=.08, target_mass=8.0,
            projectile_velocity=math.sqrt(2*115/.08), target_velocity=0,
            profile=profile)
        self.assertEqual(result.mode, 'pass_through')
        self.assertAlmostEqual(result.projectile_velocity_after_m_s, 19.054, places=2)
        self.assertAlmostEqual(result.target_velocity_after_m_s, .346, places=2)
        self.assertAlmostEqual(result.momentum_before_kg_m_s,
                               result.momentum_after_kg_m_s, places=10)
        self.assertAlmostEqual(result.dissipated_energy_j, 100.0, places=8)
        self.assertEqual(result.support_reaction_impulse_kg_m_s, 0)

    def test_anchored_surface_records_environment_reaction(self):
        row = resolve_collision_1d(projectile_mass=1, target_mass=None,
            projectile_velocity=10, target_velocity=0,
            profile=COLLISION_PROFILES['wood_wood'])
        self.assertEqual(row.mode, 'rebound')
        self.assertEqual(row.projectile_velocity_after_m_s, -5)
        self.assertEqual(row.support_reaction_impulse_kg_m_s, 15)
        self.assertAlmostEqual(row.momentum_before_kg_m_s-
                               row.momentum_after_kg_m_s, 15)

    def test_threshold_equality_and_zero_restitution_do_not_embed(self):
        profile = CollisionProfile('test', 0, 10, 100)
        at_entry = resolve_collision_1d(projectile_mass=1, target_mass=None,
            projectile_velocity=math.sqrt(20), target_velocity=0, profile=profile)
        at_traverse = resolve_collision_1d(projectile_mass=1, target_mass=None,
            projectile_velocity=math.sqrt(200), target_velocity=0, profile=profile)
        above = resolve_collision_1d(projectile_mass=1, target_mass=None,
            projectile_velocity=math.sqrt(200+2e-5), target_velocity=0, profile=profile)
        self.assertEqual(at_entry.mode, 'stop')
        self.assertEqual(at_entry.projectile_velocity_after_m_s, 0)
        self.assertEqual(at_traverse.mode, 'embedded')
        self.assertEqual(above.mode, 'pass_through')
        self.assertGreater(above.outgoing_relative_speed_m_s, 0)

    def test_low_speed_supported_nonpenetrating_pairs_apply_explicit_restitution(self):
        for profile_id in ('wood_wood', 'metal_metal', 'stone_stone',
                           'elastic_ball_rigid'):
            with self.subTest(profile=profile_id):
                profile = COLLISION_PROFILES[profile_id]
                result = resolve_collision_1d(projectile_mass=1.25,
                    target_mass=None, projectile_velocity=2.2,
                    target_velocity=0, profile=profile)
                self.assertEqual(result.mode, 'rebound')
                self.assertAlmostEqual(result.projectile_velocity_after_m_s,
                    -profile.restitution*2.2)
                expected_loss = .5*1.25*2.2**2*(1-profile.restitution**2)
                self.assertAlmostEqual(result.dissipated_energy_j, expected_loss)
                self.assertGreaterEqual(result.dissipated_energy_j, 0)

    def test_sensitivity_profiles_change_outcomes_without_changing_base_data(self):
        base = COLLISION_PROFILES['arrow_bare_limewood_9mm']
        half = sensitivity_profile(base, work_scale=.5)
        double = sensitivity_profile(base, work_scale=2)
        plus_restitution = sensitivity_profile(base, restitution_delta=.15)
        zero_restitution = sensitivity_profile(base, restitution_delta=-.15)

        def anchored_result(energy_j, profile):
            return resolve_collision_1d(projectile_mass=.08, target_mass=None,
                projectile_velocity=math.sqrt(2*energy_j/.08),
                target_velocity=0, profile=profile)

        self.assertEqual(anchored_result(75, base).mode, 'embedded')
        self.assertEqual(anchored_result(75, half).mode, 'pass_through')
        self.assertEqual(anchored_result(15, base).mode, 'embedded')
        self.assertEqual(anchored_result(15, double).mode, 'rebound')
        ordinary_rebound = anchored_result(5, base)
        higher_restitution = anchored_result(5, plus_restitution)
        zero_restitution_result = anchored_result(5, zero_restitution)
        self.assertEqual((ordinary_rebound.mode, higher_restitution.mode,
                          zero_restitution_result.mode),
                         ('rebound', 'rebound', 'stop'))
        self.assertNotEqual(ordinary_rebound.projectile_velocity_after_m_s,
                            higher_restitution.projectile_velocity_after_m_s)
        self.assertEqual(base.traverse_j, 100)
        self.assertEqual(base.restitution, .10)

    def test_nonapproaching_zero_and_unsupported_profiles_fail_closed(self):
        with self.assertRaises(ValueError):
            resolve_collision_1d(projectile_mass=1, target_mass=1,
                projectile_velocity=1, target_velocity=1, profile=COLLISION_PROFILES['wood_wood'])
        with self.assertRaises(ValueError):
            projectile_mass_kg(0)
        with self.assertRaises(ValueError):
            CollisionProfile('invalid', .5, 5, 5)
        self.assertNotIn('generic_wood', COLLISION_PROFILES)

    def test_shoot_rayleigh_d100_and_uncapped_3d_unit_direction(self):
        low = rayleigh_deviation_degrees(quantile_d100=1, accuracy_points=0)
        high = rayleigh_deviation_degrees(quantile_d100=100, accuracy_points=0)
        improved = rayleigh_deviation_degrees(quantile_d100=100, accuracy_points=4)
        self.assertLess(low, high)
        self.assertAlmostEqual(improved, high/2)
        velocity = (3.0, 4.0, 5.0)
        result = perturb_velocity_direction(velocity,
            angular_degrees=high, heading_degrees=359)
        self.assertAlmostEqual(math.dist((0,0,0), result), math.dist((0,0,0), velocity))
        cosine = sum(a*b for a,b in zip(velocity, result)) / (
            math.dist((0,0,0), velocity)**2)
        self.assertAlmostEqual(math.degrees(math.acos(cosine)), high)

    def test_underdraw_half_normal_quantiles_and_cap(self):
        values = [half_normal_underdraw_fraction(quantile_d100=q)
                  for q in (1, 25, 50, 75, 99, 100)]
        self.assertEqual(values, sorted(values))
        self.assertGreater(values[0], 0)
        self.assertLessEqual(values[-1], .10)
        self.assertEqual(values[-1], .10)

    def test_deflect_short_flight_penalty_boundaries(self):
        self.assertEqual([deflect_short_flight_penalty(t) for t in
                          (1.0,.95,.80,.55,.30)], [0,1,2,5,7])
        self.assertEqual(deflect_short_flight_penalty(1-1e-13), 0)

    def test_deflect_cap_margin_radii_preserve_speed_and_change_direction(self):
        incoming = (10.0, 0.0, 0.0)
        for margin, radius in ((0,180),(1,90),(2,45),(3,22.5),(4,11.25),(5,5.625)):
            vector = spherical_cap_direction(incoming, 90, 270, margin,
                quantile_d100=50, heading_d100=75)
            self.assertAlmostEqual(math.dist((0,0,0), vector), 10, places=10)
            self.assertGreater(math.dist(vector, incoming), 0)
            if margin:
                # For this basis/polar/azimuth declaration the desired vector
                # is +Z; the sampled cap is centered there, not on incoming.
                dot = vector[2] / 10
                angle = math.degrees(math.acos(max(-1,min(1,dot))))
                self.assertLessEqual(angle, radius+1e-10)

    def test_deflect_d100_quantiles_are_uniform_in_spherical_cap_area(self):
        incoming = (10.0, 0.0, 0.0)
        for margin in (1, 2, 3, 4, 5):
            radius = math.radians(90.0 / (2 ** (margin - 1)))
            expected_mean_cosine = (1.0 + math.cos(radius)) / 2.0
            samples = []
            for quantile in range(1, 101):
                outgoing = spherical_cap_direction(incoming, 90, 90, margin,
                    quantile_d100=quantile, heading_d100=50)
                # Incoming +X with this selected local direction gives the
                # cap center -Z; projection onto that axis recovers cos(offset).
                samples.append(-outgoing[2] / 10.0)
            self.assertAlmostEqual(sum(samples) / len(samples),
                                   expected_mean_cosine, places=12)
            self.assertGreaterEqual(min(samples), math.cos(radius)-1e-12)

    def test_sensitivity_stays_explicitly_profile_scoped(self):
        base = COLLISION_PROFILES['arrow_bare_limewood_9mm']
        half = sensitivity_profile(base, work_scale=.5, restitution_delta=.15)
        double = sensitivity_profile(base, work_scale=2, restitution_delta=-.15)
        self.assertEqual((half.entry_j,half.traverse_j), (5,50))
        self.assertEqual((double.entry_j,double.traverse_j), (20,200))
        self.assertEqual(half.status, base.status)
        self.assertAlmostEqual(half.restitution, .25)
        self.assertAlmostEqual(double.restitution, 0)

    def test_r72_profile_table_matches_versioned_runtime_registry(self):
        expected = {
            'wood_wood': (.50, math.inf, math.inf),
            'metal_metal': (.65, math.inf, math.inf),
            'stone_stone': (.40, math.inf, math.inf),
            'blunt_stone_wood': (.30, math.inf, math.inf),
            'arrow_wood_nonpenetrating': (.10, math.inf, math.inf),
            'arrow_metal_nonpenetrating': (.15, math.inf, math.inf),
            'elastic_ball_rigid': (.75, math.inf, math.inf),
            'arrow_soft_tissue_030m': (.05, 4, 80),
            'arrow_bare_limewood_9mm': (.10, 10, 100),
            'arrow_leather_limewood_9mm': (.10, 15, 160),
            'arrow_supported_steel_1mm': (.15, 130, 400),
            'arrow_masonry_no_penetration': (.10, math.inf, math.inf),
            'blunt_stone_wood_no_penetration': (.30, math.inf, math.inf),
            'blunt_stone_stone_no_penetration': (.40, math.inf, math.inf),
        }
        self.assertEqual(set(COLLISION_PROFILES), set(expected))
        for profile_id, (restitution, entry, traverse) in expected.items():
            profile = COLLISION_PROFILES[profile_id]
            self.assertEqual((profile.restitution, profile.entry_j,
                              profile.traverse_j), (restitution, entry, traverse))
            self.assertEqual(profile.status, 'provisional engineering estimates')
        adopted = (ROOT / 'docs/encounters/encounters-consistency-decisions-r72.md').read_text()
        operative = (ROOT / 'docs/encounters/operative-encounter-rules-r72.md').read_text()
        for profile_id in expected:
            self.assertIn(f'`{profile_id}`', adopted)
            self.assertIn(f'`{profile_id}`', operative)
        self.assertIn('THROW_SIGMA_DEGREES = 1.0', adopted)
        self.assertIn('0.43°', adopted)


if __name__ == '__main__':
    unittest.main()
