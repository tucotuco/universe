import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'examples')]

from action import Action
from archery_physics import (launch_speed_m_s, projectile_mass_kg,
                             validate_profile)
from object import ObjectInstance


class ArcheryPhysicsTests(unittest.TestCase):
    def test_energy_mass_units_and_scaling(self):
        self.assertAlmostEqual(projectile_mass_kg(.3), .136077711)
        fixture = launch_speed_m_s(effective_energy_j=100,
                                   projectile_mass_kg_value=.09)
        self.assertAlmostEqual(fixture, math.sqrt(200/.09))
        self.assertAlmostEqual(fixture**2 / 10, 222.2222222222)
        self.assertAlmostEqual(launch_speed_m_s(effective_energy_j=400,
            projectile_mass_kg_value=.09), fixture * 2)
        self.assertAlmostEqual(launch_speed_m_s(effective_energy_j=100,
            projectile_mass_kg_value=.36), fixture / 2)
        second = launch_speed_m_s(effective_energy_j=180,
                                  projectile_mass_kg_value=.12)
        self.assertAlmostEqual(second, math.sqrt(3000))

    def test_profile_rejects_unknown_or_nonphysical_facts(self):
        profile = {'version': 1, 'effective_energy_j': 100.0,
            'ammunition_type': 'Arrow (ea.)', 'preparation_seconds': 2,
            'between_release_seconds': 6, 'strength_compatible': True,
            'release_height_m': 1.2,
            'elevation_degrees': 0.0, 'azimuth_degrees': 0.0,
            'landing_elevation_m': 0.0}
        self.assertEqual(validate_profile(profile), profile)
        for bad in (dict(profile, effective_energy_j=0),
                    dict(profile, release_height_m=float('nan')),
                    dict(profile, unknown=True)):
            with self.assertRaises(ValueError):
                validate_profile(bad)
        for energy, mass in ((0, .1), (100, 0), (float('inf'), .1), (100, float('nan'))):
            with self.assertRaises(ValueError):
                launch_speed_m_s(effective_energy_j=energy,
                                 projectile_mass_kg_value=mass)

    def test_between_release_interval_is_separate_from_preparation(self):
        from experimental_archery_native import build_scene, schedule_shot
        world, encounter, archer, bow, _arrow, _tower, rng, _shot = build_scene()
        encounter.step(2)
        first = schedule_shot(world, encounter, archer, bow,
                              world.get_object_by_id('archery/arrow'))
        encounter.step(2)
        self.assertEqual((first.start_time, first.end_time), (2, 4))
        second_arrow = ObjectInstance(
            world.library.object_dictionary.get_object_definition('Arrow (ea.)'),
            'Second arrow', id='archery/arrow-2')
        world.add_object(second_arrow)
        encounter.add_object(second_arrow.id)
        archer.add_possession(second_arrow.id)
        second_arrow.parent_container_id = archer.id
        too_soon = Action(world, 4, 6, 'experimental bow shot', archer.id,
            bow.id, second_arrow.id, parent_event_id=encounter.id,
            id='archery/too-soon')
        too_soon.end_time = 6
        with self.assertRaisesRegex(ValueError, 'between-release'):
            too_soon.prepare_schedule(encounter)
        later = Action(world, 8, 10, 'experimental bow shot', archer.id,
            bow.id, second_arrow.id, parent_event_id=encounter.id,
            id='archery/later')
        later.end_time = 10
        self.assertEqual(later.prepare_schedule(encounter).end_time, 10)
        self.assertNotEqual(rng.state, ())

    def test_reproducible_fresh_process_release_and_tower_save_load(self):
        result = subprocess.run([sys.executable, '-B',
            str(ROOT / 'examples/experimental_archery_native.py')],
            cwd=ROOT, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
            text=True, capture_output=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Fresh-process Save/Load', result.stdout)
        self.assertIn('boundary=4 arrow=archery/arrow state=in_flight', result.stdout)
        self.assertIn('boundary=5 arrow=archery/arrow state=landed outcome=shield_blocked',
                      result.stdout)
        self.assertIn('position_m=[0.009797226829647357, 0.0, 1.1999996734622993]',
                      result.stdout)

    def test_release_publication_fault_rolls_back_and_retries_same_arrow(self):
        from unittest.mock import patch
        import atomic_publication
        from atomic_publication import PublicationFailure
        from experimental_archery_native import build_scene, schedule_shot
        from spatial.state import CartesianPosition
        world, encounter, archer, bow, arrow, _tower, rng, _ = build_scene()
        encounter.step(2)
        shot = schedule_shot(world, encounter, archer, bow, arrow)
        encounter.step(1)
        before = (rng.state, tuple(encounter.__dict__['_atomic_interval_history']),
                  tuple(archer.possessions), arrow.get_position())
        publish = atomic_publication.publish_interval_candidate
        def fail_after_arrow(enc, candidate, **kwargs):
            if candidate.boundary == 4:
                kwargs['_fail_after'] = 'targets'
            return publish(enc, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate', fail_after_arrow):
            with self.assertRaises(PublicationFailure) as fault:
                encounter.step(1)
        self.assertEqual(encounter.time, 3)
        self.assertEqual(rng.state, before[0])
        self.assertEqual(tuple(encounter.__dict__['_atomic_interval_history']), before[1])
        self.assertEqual(tuple(archer.possessions), before[2])
        self.assertEqual(arrow.get_position(), before[3])
        self.assertNotIn('_projectile_flight', arrow.__dict__)
        self.assertIsNone(shot.resolution)
        encounter.recover_transactional_progression(fault.exception.recovery_token)
        encounter.step(1)
        self.assertEqual(shot.resolution.outcome, 'released')
        self.assertEqual(arrow.__dict__['_projectile_flight'].source_action_id, shot.id)


if __name__ == '__main__':
    unittest.main()
