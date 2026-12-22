"""A map tier can set its sun and ambient light."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gsbsp import environment, rules  # noqa: E402


class SunOverride(unittest.TestCase):
    def test_an_override_wins_over_the_maps_hdr_value(self):
        env = {"sun": {"colour": [1, 1, 1, 200], "colour_hdr": [1, 1, 1, 400], "ambient_hdr": [1, 1, 1, 90]}}
        environment.apply_overrides(env, {"colour": [1, 0.9, 0.8, 100]})
        self.assertEqual(env["sun"]["colour"], [1, 0.9, 0.8, 100])
        self.assertIsNone(env["sun"]["colour_hdr"])
        self.assertEqual(env["sun"]["ambient_hdr"], [1, 1, 1, 90])

    def test_a_short_colour_is_refused(self):
        tier = type("Tier", (), {"environment": {}})()
        with self.assertRaises(ValueError):
            rules._environment(tier, {"colour": [1, 1, 1]}, "x")
        rules._environment(tier, {"ambient": [0.4, 0.4, 0.4, 100]}, "x")
        self.assertEqual(tier.environment["ambient"][3], 100)


if __name__ == "__main__":
    unittest.main()
