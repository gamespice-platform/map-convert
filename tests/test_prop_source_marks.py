"""A placed prop keeps what the original placement says: its pitch and roll turn the measured box (a lying barrel's
box is long and low), its skin is carried, and every measured prop gets the `bounds` the runtime seats its stand-in
in (a non-solid prop on its origin floated when the model's origin is not its bottom).
Run: python3 -P tests/test_prop_source_marks.py"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import props, standins  # noqa: E402

BARREL = "models/props_c17/oildrum001.mdl"


class FakeBsp:
    def __init__(self, entities, static=()):
        self.entities = entities
        self._static = list(static)

    def static_props(self):
        return self._static


def measure(lo, hi):
    return {"size": [b - a for a, b in zip(lo, hi)], "centre": [(a + b) / 2.0 for a, b in zip(lo, hi)],
            "min": list(lo), "max": list(hi)}


class Tilt(unittest.TestCase):
    def test_tilt_of_wraps_and_drops_noise(self):
        self.assertEqual(standins.tilt_of([0, 90, 0]), (0.0, 0.0))
        self.assertEqual(standins.tilt_of([270, 0, 0.004]), (-90.0, 0.0))
        self.assertEqual(standins.tilt_of([12.3456, 0, -190]), (12.35, 170.0))
        self.assertEqual(standins.tilt_of(None), (0.0, 0.0))

    def test_pitched_box_lies_down(self):
        # 0.6 m wide, 1.2 m tall, standing on its origin; pitched 90 degrees it is 1.2 m long and 0.6 m high
        m = measure((-0.3, 0.0, -0.3), (0.3, 1.2, 0.3))
        rec = {}
        standins._collide(rec, m, (0, 0, 0), 0.0, 1.0, 0.01905, 0.0, key="bounds", tilt=(90.0, 0.0))
        sx, sy, sz = rec["bounds"]["box"]
        self.assertAlmostEqual(sy, 0.6, places=3)
        self.assertAlmostEqual(max(sx, sz), 1.2, places=3)
        upright = {}
        standins._collide(upright, m, (0, 0, 0), 0.0, 1.0, 0.01905, 0.0, key="bounds")
        self.assertEqual(upright["bounds"]["box"], [0.6, 1.2, 0.6])
        self.assertAlmostEqual(upright["bounds"]["at"][1], 0.6, places=4)

    def test_turned_box_matches_rotation_of_corners(self):
        m = props.tilt_godot(30.0, 20.0)
        lo, hi = props.turned_box(m, [-1, -2, -3], [1, 2, 3])
        for i in range(3):
            self.assertAlmostEqual(lo[i], -hi[i], places=6)
        self.assertGreater(hi[1], 2.0)   # a tilt only grows the upright box


class Records(unittest.TestCase):
    def test_free_props_carry_bounds_tilt_and_skin(self):
        ents = [{"classname": "worldspawn"},
                {"classname": "prop_physics", "model": BARREL, "origin": "0 0 0", "angles": "90 0 0", "skin": "2"},
                {"classname": "prop_dynamic", "model": BARREL, "origin": "128 0 0", "angles": "0 45 0", "solid": "0"}]
        packed = {BARREL: measure((-0.3, 0.0, -0.3), (0.3, 0.9, 0.3))}
        out = standins.placements(FakeBsp(ents), shaped={}, packed=packed)
        by_x = {round(r["at"][0], 2): r for r in out}
        lying, upright = by_x[0.0], by_x[2.44]
        self.assertEqual(lying.get("tilt"), [90.0, 0.0])
        self.assertEqual(lying.get("skin"), 2)
        self.assertNotIn("tilt", upright)
        self.assertNotIn("skin", upright)
        self.assertNotIn("solid", upright)
        self.assertIn("bounds", upright)                       # measured but not solid: still seated in its box
        self.assertAlmostEqual(upright["bounds"]["box"][1], 0.9, places=3)
        box = lying.get("collide") or lying.get("bounds")
        self.assertAlmostEqual(box["box"][1], 0.6, places=3)   # lying down: as high as it is wide


if __name__ == "__main__":
    unittest.main()
