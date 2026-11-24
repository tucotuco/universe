"""R71 carrying-capacity and individual-Object pickup timing table."""
import unittest

from movement_intent import effective_lift_limit_lb, pickup_duration_seconds


class R71PickupTimingTests(unittest.TestCase):
    def test_w60_threshold_table_and_overweight_refusal(self):
        cases = ((0, 1), (10, 1), (10.000001, 2), (20, 2), (30, 3),
                 (40, 4), (50, 5), (60, 6), (60.000001, None))
        for weight, expected in cases:
            with self.subTest(weight=weight):
                self.assertEqual(pickup_duration_seconds(weight, 60), expected)

    def test_other_lift_limits_and_fatigue_adjusted_strength_values(self):
        self.assertEqual(effective_lift_limit_lb(3), 30)
        self.assertEqual(pickup_duration_seconds(10, 30), 2)
        self.assertEqual(effective_lift_limit_lb(10), 100)
        self.assertEqual(pickup_duration_seconds(50, 100), 3)
        # Effective STR 8 represents, for example, STR 10 after the adopted
        # tired-state −1 and weary-state −2 adjustment path as appropriate.
        self.assertEqual(effective_lift_limit_lb(8), 80)
        self.assertEqual(pickup_duration_seconds(20, 80), 2)

    def test_invalid_weight_or_capacity_fails_closed(self):
        for weight in (-1, float('nan'), float('inf'), '1'):
            self.assertIsNone(pickup_duration_seconds(weight, 60))
        for limit in (0, -1, float('nan'), float('inf'), None):
            self.assertIsNone(pickup_duration_seconds(1, limit))
        for strength in (0, -1, 23.5, 24, None):
            self.assertIsNone(effective_lift_limit_lb(strength))


if __name__ == '__main__':
    unittest.main()
