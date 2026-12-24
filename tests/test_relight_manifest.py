"""tools/relight_manifest.py: the unbaked-map and fog rules on a manifest that is already there."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import relight_manifest as rm  # noqa: E402


class RelightTest(unittest.TestCase):
    NOON = {"sun": {"colour": [1.0, 1.0, 1.0], "brightness": 300.0, "ambient_colour": [1.0, 1.0, 1.0]}, "sky_faces": {"up": "u.png"}}

    def test_unbaked_map_is_dimmed_once(self):
        once = rm.relight(self.NOON, 20000.0, False)
        self.assertLess(once["sun"]["brightness"], 100.0)
        self.assertEqual(once["sky_faces"], self.NOON["sky_faces"])
        self.assertEqual(rm.relight(once, 20000.0, False), once)
        self.assertEqual(self.NOON["sun"]["brightness"], 300.0)

    def test_baked_map_is_left_alone(self):
        self.assertEqual(rm.relight(self.NOON, 20000.0, True), self.NOON)

    def test_missing_sun_gets_the_default_and_keeps_it(self):
        once = rm.relight({"sky_name": "tides"}, 20000.0, False)
        self.assertTrue(once["sun"]["default"])
        self.assertEqual(rm.relight(once, 20000.0, False), once)


if __name__ == "__main__":
    unittest.main()
