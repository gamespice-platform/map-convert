"""How a stand-in fills the original's box: the runtime's fit, tiled runs, the stretch a record allows (gsbsp/propfit.py).
Run: python3 -P tests/test_propfit.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import propfit  # noqa: E402


def rec(model="props/fence01.mdl", box=(12.0, 2.0, 0.2), yaw=0.0, **more):
    return dict({"model": model, "stand_in": "lib/x", "at": [10.0, 0.0, 5.0], "yaw": yaw, "scale": 1.0,
                 "bounds": {"box": list(box), "at": [10.0, box[1] / 2.0, 5.0], "yaw": yaw}}, **more)


FENCE = (0.2, 2.0, 3.0)   # a glb's long side on z: the game turns every stand-in a quarter


class Fit(unittest.TestCase):
    def test_uniform_and_inside(self):
        drawn, turn = propfit.fit((2.0, 1.0, 1.0), (1.0, 1.0, 1.0))
        self.assertEqual(turn, 0)
        for d in drawn:
            self.assertAlmostEqual(d, 1.0)
        self.assertAlmostEqual(propfit.worst_side((2.0, 1.0, 1.0), drawn), 0.5)

    def test_quarter_turn_only_when_it_fits_better(self):
        self.assertEqual(propfit.fit((3.0, 2.0, 0.2), FENCE)[1], 0)
        self.assertEqual(propfit.fit((0.2, 2.0, 3.0), FENCE)[1], 90)

    def test_a_long_stand_in_is_stood_up(self):
        drawn, _ = propfit.fit((0.25, 2.0, 0.25), (4.0, 0.5, 0.5))
        self.assertAlmostEqual(propfit.worst_side((0.25, 2.0, 0.25), drawn), 1.0)
        laid, _ = propfit.fit((2.0, 0.25, 0.25), (0.5, 4.0, 0.5))
        self.assertAlmostEqual(propfit.worst_side((2.0, 0.25, 0.25), laid), 1.0)

    def test_only_a_straight_run_stretches_like_a_rod(self):
        self.assertEqual(propfit.stretch_of("props/pipe01.mdl", (0.1, 1.0, 0.1)), propfit.STRETCH_ROD)
        self.assertEqual(propfit.stretch_of("props/pipe_elbow.mdl", (0.4, 0.4, 0.2)), propfit.STRETCH_FLAT)

    def test_a_quarter_tilted_record_may_stretch_and_an_odd_one_may_not(self):
        recs = [rec(box=(4.0, 1.0, 0.2), tilt=[90.0, 0.0]), rec(box=(4.0, 1.0, 0.2), tilt=[30.0, 0.0])]
        self.assertEqual(propfit.mark_stretch(recs, lambda _sid: (0.2, 1.0, 1.0)), 1)
        self.assertNotIn("stretch", recs[1])

    def test_flat_is_none(self):
        self.assertIsNone(propfit.fit((1, 1, 1), (1, 0, 1)))

    def test_own_dims(self):
        self.assertEqual(propfit.own_dims("lib/own_box_120x80x40_c0ffee"), (1.2, 0.8, 0.4))
        self.assertIsNone(propfit.own_dims("lib/ph_crate"))


class Tiles(unittest.TestCase):
    def test_run_covers_the_box_without_gaps(self):
        for yaw in (0.0, 30.0, 90.0, 215.0):
            r = rec(yaw=yaw)
            row = propfit.tiles(r, FENCE)
            self.assertEqual(len(row), 4)
            self.assertAlmostEqual(sum(t["bounds"]["box"][0] for t in row), 12.0, places=3)
            for i, c in enumerate(r["bounds"]["at"]):
                self.assertAlmostEqual(sum(t["bounds"]["at"][i] for t in row) / 4, c, places=3)
            a, b = row[0]["bounds"]["at"], row[1]["bounds"]["at"]
            self.assertAlmostEqual(((a[0] - b[0]) ** 2 + (a[2] - b[2]) ** 2) ** .5, 3.0, places=3)
            self.assertGreater(propfit.record_fit(row[0], FENCE)[2], 0.95)

    def test_a_tile_carries_its_own_size(self):
        row = propfit.tiles(rec(size=12.0), FENCE)
        self.assertEqual([t["size"] for t in row], [3.0] * 4)   # not the whole run's

    def test_run_follows_the_box_yaw(self):
        row = propfit.tiles(rec(yaw=90.0), FENCE)
        self.assertAlmostEqual(row[0]["bounds"]["at"][0], 10.0, places=3)
        self.assertNotAlmostEqual(row[0]["bounds"]["at"][2], 5.0, places=1)

    def test_an_upright_truss_is_stacked(self):
        r = rec("props/truss02d.mdl", box=(0.6, 6.0, 0.6), tilt=[0.0, 90.0])
        row = propfit.tiles(r, (2.0, 0.45, 0.45))
        self.assertGreater(len(row), 1)
        self.assertAlmostEqual(sum(t["bounds"]["box"][1] for t in row), 6.0, places=3)
        self.assertAlmostEqual(sum(t["bounds"]["at"][1] for t in row) / len(row), 3.0, places=3)
        self.assertEqual({t["tile"][1] for t in row}, {len(row)})

    def test_left_whole(self):
        for r in (rec("props/fence_gate01.mdl"), rec("props/car01.mdl"), rec(tilt=[0, 90]), rec(loose=1), rec(follows=2),
                  rec(box=(3.0, 2.0, 0.2)), rec(box=(3.0, 2.0, 2.5))):
            self.assertEqual(propfit.tiles(r, FENCE), [r])

    def test_first_tile_keeps_the_index(self):
        recs = [rec("a/crate.mdl"), rec(), rec("b/crate.mdl")]
        self.assertEqual(propfit.tile(recs, lambda _s: FENCE), (1, 3))
        self.assertEqual([r["model"] for r in recs[:3]], ["a/crate.mdl", "props/fence01.mdl", "b/crate.mdl"])
        self.assertEqual([r["tile"][0] for r in recs if "tile" in r], [0, 1, 2, 3])
        self.assertEqual(propfit.tile(recs, lambda _s: FENCE), (0, 0))


class Stretch(unittest.TestCase):
    def test_limits_by_kind(self):
        self.assertEqual(propfit.stretch_of("props/crate01.mdl"), propfit.STRETCH_FLAT)
        self.assertEqual(propfit.stretch_of("props/tree_box.mdl"), propfit.STRETCH_LIVING)
        self.assertEqual(propfit.stretch_of("props/thing.mdl"), propfit.STRETCH)

    def test_stretched_stays_inside_box_and_limit(self):
        got = propfit.stretched((4.0, 1.0, 1.2), (1.0, 1.0, 1.0), 1.5)
        self.assertEqual([round(v, 3) for v in got], [1.5, 1.0, 1.2])

    def test_mark(self):
        cube = (1.0, 1.0, 1.0)
        recs = [rec("a/crate.mdl", (1, 1, 1)), rec("a/crate.mdl", (2, 1, 1)), rec("a/crate.mdl", (2, 1, 1), tilt=[0, 20]),
                rec("a/crate.mdl", (2, 1, 1), stand_in="lib/own_box_100x100x100_c0ffee")]
        self.assertEqual(propfit.mark_stretch(recs, lambda _s: cube), 1)
        self.assertEqual([r.get("stretch") for r in recs], [None, propfit.STRETCH_FLAT, None, None])


if __name__ == "__main__":
    unittest.main()
