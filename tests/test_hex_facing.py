import math
import unittest

from hex_facing import facing_vector, nearest_facing, classify_vector, vector_is_behind


class TestAdoptedHeadingConvention(unittest.TestCase):
    def test_all_twelve_headings_are_north_zero_clockwise_and_round_trip(self):
        expected = ((0, 1), (0.5, math.sqrt(3) / 2),
                    (math.sqrt(3) / 2, 0.5), (1, 0),
                    (math.sqrt(3) / 2, -0.5), (0.5, -math.sqrt(3) / 2),
                    (0, -1), (-0.5, -math.sqrt(3) / 2),
                    (-math.sqrt(3) / 2, -0.5), (-1, 0),
                    (-math.sqrt(3) / 2, 0.5), (-0.5, math.sqrt(3) / 2))
        for heading, vector in enumerate(expected):
            with self.subTest(heading=heading):
                actual = facing_vector(heading)
                self.assertAlmostEqual(actual[0], vector[0])
                self.assertAlmostEqual(actual[1], vector[1])
                self.assertEqual(nearest_facing((*actual, 0)), heading)

    def test_cardinal_points_wrap_and_relative_sectors(self):
        self.assertEqual([nearest_facing((*v, 0)) for v in
                          ((0, 1), (1, 0), (0, -1), (-1, 0))], [0, 3, 6, 9])
        self.assertEqual(nearest_facing(facing_vector(11) + (0,)), 11)
        self.assertEqual(nearest_facing(facing_vector(12 - 1) + (0,)), 11)
        self.assertTrue(vector_is_behind(0, (0, -1, 0)))
        self.assertFalse(vector_is_behind(0, (0, 1, 0)))
        self.assertEqual(classify_vector(0, (0.5, math.sqrt(3) / 2, 0)).value, "front")


if __name__ == "__main__":
    unittest.main()
