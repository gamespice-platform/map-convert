"""The stand-in coverage report: tiers, ranking, stale picks, strict exit.
Run: python3 -P tests/test_standinreport.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import standinreport  # noqa: E402


def world(path, models):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"licence": {"models": [{"model": m, "stand_in": s, "count": n} for m, s, n in models]}}, f)


class Report(unittest.TestCase):
    def test_tiers(self):
        t = standinreport.tier
        self.assertEqual(t("lib/ph_chair"), "free")
        self.assertEqual(t("lib/sf_lamp_ab12"), "free")
        self.assertEqual(t("lib/dm_wood_crate_cube"), "free")
        self.assertEqual(t("lib/kenney_food-kit_mug"), "kenney")
        self.assertEqual(t("lib/own_box_1x1x1_ffffff"), "generated")
        self.assertEqual(t("placeholder_box"), "placeholder")
        self.assertEqual(t("detail"), "placeholder")
        self.assertEqual(t("tree"), "kenney")
        self.assertEqual(t("dropped"), "dropped")
        self.assertEqual(t("skybox"), "dropped")

    def test_rank_and_stale(self):
        with tempfile.TemporaryDirectory() as d:
            world(os.path.join(d, "a.json"), [("m/a.mdl", "lib/kenney_x", 5), ("m/b.mdl", "lib/ph_b", 9)])
            world(os.path.join(d, "b.json"), [("m/a.mdl", "lib/kenney_x", 2)])
            with open(os.path.join(d, "none.json"), "w") as f:
                json.dump({"x": 1}, f)
            rep = standinreport.build(standinreport.manifests([d]), {"m/a.mdl": "ph_better", "m/b.mdl": "ph_b"})
        self.assertEqual(rep["worlds"], 2)
        self.assertEqual([e["model"] for e in rep["models"]], ["m/a.mdl", "m/b.mdl"])
        a = rep["models"][0]
        self.assertEqual((a["maps"], a["instances"], a["tier"], a["stale"]), (2, 7, "kenney", True))
        self.assertFalse(rep["models"][1]["stale"])
        self.assertEqual(rep["instances"]["free"], 9)

    def test_real_picks_parse(self):
        self.assertGreater(len(standinreport.picks()), 1000)

    def test_wants_pick(self):
        # a keyword built-in (flat Kenney `tree`) over a model picks.tsv or a category picks is listed; lib picks,
        # placeholders and models with no pick are not
        with tempfile.TemporaryDirectory() as d:
            world(os.path.join(d, "w.json"), [("m/pine.mdl", "tree", 185), ("m/bush.mdl", "bush", 3), ("m/odd.mdl", "chest", 1),
                                              ("m/ok.mdl", "lib/ph_ok", 2), ("m/box.mdl", "placeholder_box", 1),
                                              ("m/door.mdl", "parts", 9)])
            per = standinreport.wants_pick(standinreport.manifests([d]), {"m/pine.mdl": "sf_pine", "m/door.mdl": "own_set"},
                                           lambda m: "ph_shrub" if m == "m/bush.mdl" else None)
        self.assertEqual(per, {"w": [("m/pine.mdl", "tree", "stale", "sf_pine"), ("m/bush.mdl", "bush", "unpicked", "ph_shrub")]})

    def test_real_pines_picked(self):
        # snowbridge-explode's unranked pines drew 185 flat Kenney trees (fc-video-1214-maps): they have a library pick
        p = standinreport.picks()
        for m in ("models/props_foliage/tree_pine_01.mdl", "models/props_foliage/tree_pine_03.mdl"):
            self.assertEqual(p.get(m), "sf_pine_tree_d45218", m)

    def test_known_cap(self):
        import argparse
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            world(os.path.join(d, "w.json"), [("m/bush.mdl", "bush", 3)])
            known = os.path.join(d, "known.txt")
            with open(known, "w") as f:
                json.dump({"w": 1}, f)
            args = argparse.Namespace(paths=[os.path.join(d, "w.json")], known=known, top=0)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(standinreport.wants_pick_cmd(args, lambda m: "ph_shrub"), 0)
                args.known = None
                self.assertEqual(standinreport.wants_pick_cmd(args, lambda m: "ph_shrub"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
