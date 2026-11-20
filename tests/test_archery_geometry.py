import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from archery_geometry import being_hit_envelope
from spatial.state import CartesianPosition


class ArcheryGeometryTests(unittest.TestCase):
    def test_radius_uses_recorded_mass_and_height_with_documented_clamps(self):
        position = CartesianPosition(0, 0, 0)
        average = being_hit_envelope(position=position, height_inches=69,
                                     weight_lb=180)
        lighter = being_hit_envelope(position=position, height_inches=69,
                                     weight_lb=90)
        self.assertGreater(average.radius_m, lighter.radius_m)
        self.assertGreaterEqual(lighter.radius_m, .12)
        self.assertLessEqual(average.radius_m, .35)
        expected = .22*((180*.45359237)/(70*(69*.0254)))**(1/3)
        self.assertAlmostEqual(average.radius_m, expected)

    def test_upright_capsule_uses_continuous_axis_distance(self):
        envelope = being_hit_envelope(position=CartesianPosition(0, 0, 0),
            height_inches=69, weight_lb=180)
        self.assertTrue(envelope.contains(CartesianPosition(0, 0, 1.0)))
        self.assertFalse(envelope.contains(CartesianPosition(.5, 0, 1.0)))
        self.assertFalse(envelope.contains(CartesianPosition(0, 0, 2.1)))

    def test_posture_changes_exposed_volume_and_requires_heading_when_prone(self):
        origin = CartesianPosition(0, 0, 0)
        standing = being_hit_envelope(position=origin, height_inches=69,
            weight_lb=180, posture='standing')
        kneeling = being_hit_envelope(position=origin, height_inches=69,
            weight_lb=180, posture='kneeling')
        lying = being_hit_envelope(position=origin, height_inches=69,
            weight_lb=180, posture='lying', facing=0)
        self.assertFalse(kneeling.contains(CartesianPosition(0, 0, 1.5)))
        self.assertTrue(standing.contains(CartesianPosition(0, 0, 1.5)))
        self.assertTrue(lying.contains(CartesianPosition(.8, 0, lying.axis_start.z)))
        self.assertFalse(lying.contains(CartesianPosition(0, .8, lying.axis_start.z)))
        with self.assertRaisesRegex(ValueError, 'heading'):
            being_hit_envelope(position=origin, height_inches=69,
                weight_lb=180, posture='lying')

    def test_bad_physical_facts_fail_closed(self):
        with self.assertRaises(ValueError):
            being_hit_envelope(position=CartesianPosition(0, 0, 0),
                height_inches=0, weight_lb=180)
        with self.assertRaises(ValueError):
            being_hit_envelope(position=CartesianPosition(0, 0, 0),
                height_inches=69, weight_lb=math.inf)


if __name__ == '__main__':
    unittest.main()
