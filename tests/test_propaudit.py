"""The convert-time prop fit pass (standins.fit_prop) and the converted-world prop audit (gsbsp/propaudit.py).
Run: python3 -P tests/test_propaudit.py
"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import propaudit, standins  # noqa: E402


def measure(x, y, z):
    return {"size": [x, y, z], "centre": [0.0, y / 2.0, 0.0]}


class FitPass(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith(("GS_PROP_FIT", "GS_PROP_MISFIT"))}
        standins.FIT_STATS.clear()

    def tearDown(self):
        for k in [k for k in os.environ if k.startswith(("GS_PROP_FIT", "GS_PROP_MISFIT"))]:
            del os.environ[k]
        os.environ.update(self._env)

    def fit(self, rec, m, sc=1.0):
        return standins.fit_prop(rec, m, (0.0, 0.0, 0.0), 0.0, sc, 0.01905, 0.0)

    def test_table_has_the_kit(self):
        self.assertEqual(standins.standin_dims("fence"), (1.0, 0.345, 0.07))
        self.assertIsNotNone(standins.standin_dims("factory/window"))

    def test_native_fence_is_rescaled_to_the_source(self):
        # exterior_fence002e: 9.77 m long; the kit fence is 1 m
        rec = self.fit({"stand_in": "fence", "model": "m.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0}, measure(9.77, 3.0, 0.2))
        self.assertAlmostEqual(rec["size"], 9.77)
        self.assertEqual(standins.FIT_STATS.get("rescaled"), 1)

    def test_a_fitting_prop_is_left_alone(self):
        rec = {"stand_in": "fence", "model": "m.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0, "size": 2.0}
        self.assertIs(self.fit(rec, measure(2.1, 0.8, 0.1)), rec)
        self.assertEqual(rec["size"], 2.0)

    def test_the_wrong_shape_becomes_a_labelled_block(self):
        # window1.mdl: 12.2 x 2.4 x 0.08 m drawn through factory/window (1 x 3 x 2) at its longest side
        rec = {"stand_in": "factory/window", "model": "window1.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0, "size": 12.19, "solid": 6}
        out = self.fit(rec, measure(12.2, 2.4, 0.08))
        self.assertEqual(out["misfit"], "factory/window")
        self.assertNotIn("box", out)                                 # a bare box draws flat grey
        self.assertTrue(out["stand_in"].startswith("lib/own_box_1220x240x8_"), out["stand_in"])
        self.assertEqual(out["collide"]["box"], [12.2, 2.4, 0.08])
        self.assertEqual(out["solid"], 6)
        self.assertEqual(out["model"], "window1.mdl")

    def test_a_large_open_misfit_keeps_its_stand_in_fitted_inside(self):
        # streetlight_traffic_rev.mdl: 5.8 x 7.7 x 1.3 m (pole and arm) through ceiling_light; a block of that is a slab
        native = standins.standin_dims("ceiling_light")
        rec = {"stand_in": "ceiling_light", "model": "streetlight.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0, "size": 7.7}
        out = self.fit(rec, measure(5.8, 7.7, 1.3))
        self.assertNotIn("box", out)
        self.assertEqual(out["misfit"], "ceiling_light")
        drawn = sorted(v * out["size"] / max(native) for v in native)
        for d, s in zip(drawn, sorted([5.8, 7.7, 1.3])):
            self.assertLessEqual(d, s + 0.01)
        self.assertEqual(standins.FIT_STATS.get("fitted_in"), 1)
        os.environ["GS_PROP_MISFIT"] = "box"
        self.assertIn("/own_box_", self.fit(dict(rec, size=7.7), measure(5.8, 7.7, 1.3))["stand_in"])
        os.environ["GS_PROP_MISFIT"] = "bogus"
        with self.assertRaises(ValueError):
            self.fit(dict(rec, size=7.7), measure(5.8, 7.7, 1.3))
        del os.environ["GS_PROP_MISFIT"]

    def test_trees_keep_their_height_fit_unless_far_off(self):
        rec = {"stand_in": "tree", "model": "t.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0, "size": 9.0}
        self.assertEqual(self.fit(rec, measure(12.0, 9.0, 12.0))["size"], 9.0)
        rec = {"stand_in": "lib/tree_pine", "model": "sky_cluster.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0, "size": 23.5}
        standins.standin_dims("tree")    # loads the table the patch adds to
        patch = mock.patch.dict(standins._STANDIN_DIMS, {"lib/tree_pine": (4.0, 12.0, 4.0)})
        patch.start()
        self.addCleanup(patch.stop)
        self.assertAlmostEqual(self.fit(rec, measure(0.5, 0.83, 0.5))["size"], 0.83)

    def test_off_and_fail_policies(self):
        rec = {"stand_in": "fence", "model": "m.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0}
        os.environ["GS_PROP_FIT"] = "off"
        self.assertNotIn("size", self.fit(dict(rec), measure(9.77, 3.0, 0.2)))
        os.environ["GS_PROP_FIT"] = "fail"
        with self.assertRaises(ValueError):
            self.fit(dict(rec), measure(9.77, 3.0, 0.2))
        os.environ["GS_PROP_FIT"] = "bogus"
        with self.assertRaises(ValueError):
            self.fit(dict(rec), measure(9.77, 3.0, 0.2))

    def test_thresholds_are_configurable(self):
        os.environ["GS_PROP_FIT_HIGH"] = "20"
        rec = self.fit({"stand_in": "fence", "model": "m.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0}, measure(0.2, 0.069, 0.014))
        self.assertEqual(rec["size"], 0.2)   # the block of the source (0.069 high, so boxed)

    def test_unmeasured_is_counted_not_guessed(self):
        rec = {"stand_in": "fence", "model": "stock.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0}
        self.assertIs(self.fit(rec, None), rec)
        self.assertEqual(standins.FIT_STATS.get("unmeasured"), 1)


class Audit(unittest.TestCase):
    def test_judge(self):
        ratio, flags, cause = propaudit.judge({"scale": 1.0}, (12.0, 3.0, 0.2), (1.0, 0.345, 0.07))
        self.assertIn("outlier", flags)
        self.assertEqual(cause, "native")
        ratio, flags, cause = propaudit.judge({"size": 12.19, "scale": 1.0}, (12.2, 2.4, 0.08), (4.06, 12.19, 8.13))
        self.assertEqual(flags, ["distorted"])
        self.assertEqual(cause, "standin")

    def test_world_audit_and_thresholds(self):
        doc = {"props": [
            {"stand_in": "fence", "model": "f.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0,
             "bounds": {"box": [12.0, 3.0, 0.2], "at": [0, 0, 0], "yaw": 0}},
            {"stand_in": "fence", "model": "g.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0, "size": 2.0,
             "bounds": {"box": [2.0, 0.7, 0.1], "at": [0, 0, 0], "yaw": 0}},
            {"box": [1, 1, 1], "model": "b.mdl", "at": [0, 0, 0], "yaw": 0, "scale": 1.0},
        ]}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "pgc_test.json")
            with open(p, "w") as f:
                json.dump(doc, f)
            r = propaudit.audit_world(p, propaudit.StandIns(lib_root=d, props=""), {})
        self.assertEqual(r["outliers"], 1)
        self.assertEqual(r["blobs"], 1)
        self.assertTrue(propaudit.failures([r], max_outliers=0, max_blobs=0) == [])
        self.assertEqual(len(propaudit.failures([r], max_outliers=0, max_blobs=0, max_offscale_share=0.4)), 1)


class Placement(unittest.TestCase):
    DIMS = {"crate.mdl": ([-0.5, 0.0, -0.5], [0.5, 1.0, 0.5], "packed"),
            "lamp.mdl": ([-0.2, -1.5, -0.2], [0.2, 0.0, 0.2], "packed")}

    def test_bounds_must_match_the_model_box(self):
        rec = {"model": "crate.mdl", "at": [0, 0, 0], "scale": 2.0, "bounds": {"box": [2.0, 2.0, 2.0], "at": [0, 1.0, 0], "yaw": 0}}
        self.assertEqual(propaudit.placement(rec, self.DIMS)[0], [])
        rec["bounds"]["box"] = [2.0, 2.1, 2.0]                     # 5% tall
        self.assertEqual(propaudit.placement(rec, self.DIMS)[0], ["bounds_off"])
        lying = {"model": "crate.mdl", "at": [0, 0, 0], "scale": 1.0, "tilt": [90.0, 0.0], "skin": 1,
                 "bounds": {"box": [1.0, 1.0, 1.0], "at": [0, 0.5, 0], "yaw": 0}}
        self.assertEqual(propaudit.placement(lying, self.DIMS)[0], ["tilted", "skinned"])

    def test_a_part_block_is_held_to_its_part_not_the_whole_model(self):
        parts = {"crate.mdl": [([0, 0, 0], [0.4, 1.0, 0.001]), ([0, 0, 0], [0.2, 0.3, 0.5])]}
        rec = {"model": "crate.mdl", "stand_in": "lib/own_box_40x100x2_888888", "shape": True, "at": [0, 0, 0], "scale": 1.0,
               "bounds": {"box": [0.4, 1.0, 0.02], "at": [0, 0.5, 0], "yaw": 0}}
        flags = lambda r: propaudit.placement(r, self.DIMS, parts=parts)[0]
        self.assertEqual(flags(rec), [])
        for wrong in ([0.4, 1.1, 0.02], [1.0, 1.0, 1.0], [0.4, 0.3, 0.5]):   # too tall, the whole model, sides of two parts
            self.assertEqual(flags({**rec, "bounds": {**rec["bounds"], "box": wrong}}), ["bounds_off"])
        big = {**rec, "bounds": {**rec["bounds"], "box": [0.8, 2.0, 0.02]}}
        self.assertEqual(flags(big), ["bounds_off"])
        self.assertEqual(flags({**big, "part_scale": 2.0}), [])
        self.assertEqual(flags({**rec, "part_tilt": [0.0, 90.0], "bounds": {**rec["bounds"], "box": [0.4, 0.02, 1.0]}}), [])

    def test_a_stand_in_on_an_origin_that_is_not_the_bottom_is_lifted(self):
        flags, bottom, src = propaudit.placement({"model": "lamp.mdl", "at": [0, 3.0, 0], "scale": 1.0}, self.DIMS)
        self.assertEqual(flags, ["lifted"])
        self.assertAlmostEqual(bottom - src, 1.5)
        self.assertEqual(propaudit.placement({"model": "crate.mdl", "at": [0, 0, 0]}, self.DIMS)[0], [])

    def test_support_finds_floating_and_hung(self):
        class Srf:
            collide, displacement = True, False
            verts = [((-10, 0, -10), None, None), ((10, 0, -10), None, None), ((0, 0, 10), None, None)]
            index = [0, 1, 2]

        class Mesh:
            hulls = []
            surfaces = [Srf()]

        floating = {"stand_in": "x", "model": "lamp.mdl", "at": [0, 1.5, 0], "scale": 1.0}   # its model's bottom is on the floor
        hung = {"stand_in": "x", "model": "crate.mdl", "at": [0, 2.0, 0], "scale": 1.0}
        crate = {"stand_in": "x", "model": "crate.mdl", "at": [3, 0, 0], "scale": 1.0, "solid": 6,
                 "collide": {"box": [1, 1, 1], "at": [3, 0.5, 0], "yaw": 0}}
        on_crate = {"stand_in": "x", "model": "crate.mdl", "at": [3, 1.0, 0], "scale": 1.0}
        doc = {"props": [floating, hung, crate, on_crate]}
        r = propaudit.audit_doc(doc, "t", propaudit.StandIns(lib_root="/nonexistent", props=""), self.DIMS,
                                support=propaudit.Support(Mesh(), doc["props"]))
        self.assertEqual((r["floating"], r["hung"], r["lifted"]), (1, 1, 1))
        self.assertEqual([p["model"] for p in r["placed"]], ["lamp.mdl"])
        self.assertEqual(propaudit.failures([r]), [])
        r["floating"] = 3
        self.assertEqual(len(propaudit.failures([r], max_floating=2)), 1)
        self.assertEqual(len(propaudit.failures([r], strict=True)), 2)   # floating and lifted
        # a held map: strict with a cap lets that many bounds_off through and nothing else
        self.assertEqual(len(propaudit.failures([r], strict=True, max_floating=3)), 1)   # lifted only
        r["floating"] = r["lifted"] = 0
        self.assertEqual(propaudit.failures([r], strict=True), [])
        r["bounds_off"] = 5
        self.assertEqual(len(propaudit.failures([r], strict=True)), 1)
        self.assertEqual(propaudit.failures([r], strict=True, max_bounds_off=5), [])
        r["bounds_off"] = 0
        r["support_skipped"] = "x.bin is stale"
        self.assertEqual(propaudit.failures([r], strict=True), [])
        self.assertEqual(len(propaudit.failures([r], require_support=True)), 1)

    def test_sunk_stacked_and_mounted_props_are_held(self):
        class Srf:
            collide, displacement = False, True
            verts = [((-10, 0, -10), None, None), ((10, 0, -10), None, None), ((0, 0, 10), None, None)]
            index = [0, 1, 2]

        class Mesh:
            hulls = []
            surfaces = [Srf()]

        def rec(y, solid=0, h=1.0):
            return {"stand_in": "x", "model": "crate.mdl", "at": [0, y, 0], "scale": 1.0, "solid": solid,
                    "bounds": {"box": [1, h, 1], "at": [0, y + h / 2, 0], "yaw": 0}}
        sunk = rec(-0.3)                                    # roots in the terrain
        base, stacked = rec(4.0, solid=6), rec(5.0)         # a bounds-only solid crate holds the one on it
        ceiling, lamp = rec(8.0, solid=6), rec(7.0)         # a lamp's top touching a solid box above
        doc = {"props": [sunk, base, stacked, ceiling, lamp]}
        sup = propaudit.Support(Mesh(), doc["props"])
        self.assertTrue(sup.holds(sunk, -0.3, 0.08))
        self.assertTrue(sup.holds(stacked, 5.0, 0.08))
        self.assertFalse(sup.holds(lamp, 7.0, 0.08))
        self.assertTrue(sup.mounted(lamp, 0.08))
        self.assertFalse(sup.mounted(stacked, 0.08))


class Filled(unittest.TestCase):
    def doc(self, *props):
        return {"props": list(props), "surfaces": []}

    def prop(self, model, sid, box, **more):
        return dict({"model": model, "stand_in": sid, "at": [0, 0, 0], "yaw": 0, "scale": 1.0,
                     "bounds": {"box": list(box), "at": [0, box[1] / 2, 0], "yaw": 0}}, **more)

    def test_worst_per_map_names_the_short_ones_once(self):
        short = self.prop("a/post.mdl", "lib/own_box_100x100x100_c0ffee", (5.0, 1.0, 1.0))
        good = self.prop("a/box.mdl", "lib/own_box_100x100x100_c0ffee", (1.0, 1.0, 1.0))
        out = propaudit.audit_doc(self.doc(short, dict(short), good), "m", propaudit.StandIns(), {})
        self.assertEqual((out["fitted"], out["underfilled"]), (3, 2))
        worst = propaudit.worst_per_map(out, 5)
        self.assertEqual([(w["model"], w["count"], w["fill"]) for w in worst], [("a/post.mdl", 2, 0.2)])

    def test_a_tile_is_boxed_at_its_share(self):
        dims = {"a/fence.mdl": ((-6.0, 0.0, -0.1), (6.0, 2.0, 0.1))}
        r = self.prop("a/fence.mdl", "fence", (3.0, 2.0, 0.2), tile=[0, 4, 0])
        self.assertNotIn("bounds_off", propaudit.placement(r, dims)[0])
        del r["tile"]
        self.assertIn("bounds_off", propaudit.placement(r, dims)[0])


if __name__ == "__main__":
    unittest.main()
