"""gsbsp.ramps: a solid staircase prop in a worlds/ regen collides as one ramp hull where the game draws it.
Run: python3 -P tests/test_ramps.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import ramps  # noqa: E402

STAIRS = "lib/kenney_furniture-kit_stairs"
# cp_orange_x3's first staircase as the regen places it (metres, Godot axes), and the wall it climbs (brush 240).
REC = {"at": [9.1338, -39.1097, -101.2698], "stand_in": STAIRS, "size": 6.457, "scale": 1.0, "yaw": 450.0, "solid": 6}
M = 0.01905
WALL = ([252 * M, -2073 * M, -5585 * M], [310 * M, -1804 * M, -5050 * M])


class Ramps(unittest.TestCase):
    def test_hull_replaces_the_tread_boxes(self):
        rec, hulls = dict(REC), []
        done = ramps.add_ramp_hulls([rec, {"stand_in": STAIRS, "at": [0, 0, 0], "yaw": 0, "size": 6}], hulls)
        self.assertEqual(len(done), 1)       # the second is not solid: drawn, no ramp
        self.assertEqual(len(hulls), 1)
        self.assertNotIn("solid", rec)       # the game boxes no treads for it
        self.assertTrue(rec["ramp"])
        h = hulls[0]
        self.assertEqual((h["kind"], h["model"], len(h["points"]), len(h["planes"])), ("solid", 0, 8, 6))
        for p in h["points"]:
            for nx, ny, nz, d in h["planes"]:
                self.assertLessEqual(nx * p[0] + ny * p[1] + nz * p[2], d + 1e-6)
        # bottom on the floor, top 249 u up, flush with the wall face (x = 310 u)
        ys = [p[1] for p in h["points"]]
        self.assertAlmostEqual(min(ys), REC["at"][1], places=4)
        self.assertAlmostEqual(max(ys) - min(ys), 249 * M, delta=0.02)
        self.assertAlmostEqual(min(p[0] for p in h["points"]), 310 * M, delta=0.02)

    def test_landing_gap(self):
        pts = ramps.godot_points(REC, ramps.WALK_RAMPS[STAIRS])
        self.assertEqual(ramps.landing_gap(pts, [WALL]), 0.0)
        far = ([WALL[0][0] - 3.0, WALL[0][1], WALL[0][2]], [WALL[1][0] - 3.0, WALL[1][1], WALL[1][2]])
        self.assertAlmostEqual(ramps.landing_gap(pts, [far]), 3.0 - ramps.LANDING_REACH, delta=0.06)
        self.assertIsNone(ramps.landing_gap(pts, []))

    # ctf_pirate_ship's lower stair: the original climbs toward its own -x, and the next one starts where this one ends
    SHIP = {"at": [-3.5045, 2.28, 8.7246], "bounds": {"at": [-3.5045, 3.0474, 8.7247], "box": [2.067, 1.535, 1.23], "yaw": 90.0},
            "scale": 1.0, "size": 2.0984, "solid": 6, "stand_in": "lib/kenney_building-kit_stairs-center-short", "stretch": 2.5}

    def test_a_ramp_fills_the_originals_box(self):
        pts = ramps.godot_points(dict(self.SHIP, yaw=270.0), ramps.WALK_RAMPS[self.SHIP["stand_in"]])
        foot, crest = pts[0:2], pts[4:6]
        self.assertAlmostEqual(foot[0][1], 2.28, delta=0.01)
        self.assertAlmostEqual(crest[0][1], 2.28 + 1.535, delta=0.01)
        self.assertGreater(crest[0][2], foot[0][2] + 1.5)                       # up toward +z
        self.assertAlmostEqual(max(p[2] for p in pts), 8.7247 + 2.067 / 2, delta=0.01)
        self.assertAlmostEqual(max(p[0] for p in pts) - min(p[0] for p in pts), 1.23, delta=0.01)
        climb = (crest[0][1] - foot[0][1]) / (crest[0][2] - foot[0][2])
        self.assertLess(climb, 0.8)
        back = ramps.godot_points(dict(self.SHIP, yaw=90.0), ramps.WALK_RAMPS[self.SHIP["stand_in"]])
        self.assertLess(back[4][2], back[0][2])

    def test_every_ramp_is_convex_and_walkable(self):
        for name, ramp in ramps.WALK_RAMPS.items():
            pts = ramps.local_points(ramp)
            for nx, ny, nz, d in ramps.planes(pts):
                for p in pts:
                    self.assertLessEqual(nx * p[0] + ny * p[1] + nz * p[2], d + 1e-6, name)
            self.assertLess(pts[4][1], (ramp["crest"] - ramp["foot"]) * 0.85, name)


if __name__ == "__main__":
    unittest.main()
