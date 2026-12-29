#!/usr/bin/env python3
"""tools/swap_standins.py: only stand-ins that are not free works change, yaw follows the new model's turns, credits stay whole.
Run: python3 -P tests/test_swap_standins.py"""
import copy
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import swap_standins as sw  # noqa: E402
from gsbsp import kinds, modelmap  # noqa: E402


def work(i, lic, dims=(1.0, 1.0, 1.0)):
    return {"id": i, "licence": lic, "author": "a", "source": "s", "url": "https://example.org/" + i, "file": i + ".glb", "dims": list(dims),
            "category": "x"}


OPEN, CLOSED = work("open", "CC0-1.0"), work("closed", "CC-BY-4.0")


def row(m, n):
    return dict({k: m[k] for k in ("author", "licence", "source", "url", "file")}, stand_in="lib/" + m["id"], count=n, files=[])


def doc():
    return {"props": [{"model": "models/a.mdl", "stand_in": "lib/closed", "yaw": 90.0, "size": 2.0, "misfit": 1},
                      {"model": "models/b.mdl", "stand_in": "lib/open", "yaw": 10.0, "size": 3.0}],
            "licence": {"models": [{"model": "models/a.mdl", "stand_in": "lib/closed"}, {"model": "models/b.mdl", "stand_in": "lib/open"}],
                        "model_stand_ins": [row(CLOSED, 1), row(OPEN, 1)]}}


class Swap(unittest.TestCase):
    def setUp(self):
        self.keep = sw.choose, sw.propfit.mark_stretch
        sw.choose = lambda *a: (OPEN, 1.5, 1)
        sw.propfit.mark_stretch = lambda *a: None

    def tearDown(self):
        sw.choose, sw.propfit.mark_stretch = self.keep

    def test_only_the_closed_one_changes(self):
        d = doc()
        other = copy.deepcopy(d["props"][1])
        done = sw.swap(d, [], {}, {}, {}, {"models/a.mdl": {"turns": 3}})
        self.assertEqual(done, {"models/a.mdl": ("lib/closed", "lib/open", 1)})
        self.assertEqual(d["props"][1], other)
        self.assertEqual(d["props"][0], {"model": "models/a.mdl", "stand_in": "lib/open", "yaw": 270.0, "size": 1.5})
        self.assertEqual([(r["stand_in"], r["count"]) for r in d["licence"]["model_stand_ins"]], [("lib/open", 2)])
        self.assertEqual({r["stand_in"] for r in d["licence"]["models"]}, {"lib/open"})
        self.assertFalse(sw.not_free(d))
        self.assertEqual(sw.swap(d, [], {}, {}, {}, {}), {})

    def test_the_turns_the_box_shows_win(self):
        self.assertEqual(sw.old_turns({"model": "m", "yaw": 190.0, "collide": {"yaw": 10.0}}, {"m": {"turns": 1}}), 2)


class Turned(unittest.TestCase):
    STAIRS = "lib/kenney_building-kit_stairs-center-short"

    def test_only_an_upright_staircase_turns_and_once(self):
        def rec(**k):
            return dict({"model": "models/s.mdl", "stand_in": self.STAIRS, "yaw": 90.0, "bounds": {"yaw": 90.0}}, **k)
        d = {"props": [rec(), rec(tilt=[5.0, 0.0]), rec(stand_in="lib/open"), rec(model="models/t.mdl")]}
        picks = {"models/s.mdl": {"stand_in": self.STAIRS, "turns": 2}, "models/t.mdl": {"stand_in": self.STAIRS, "turns": 0}}
        self.assertEqual(sw.turned(d, picks), {"models/s.mdl": (self.STAIRS, self.STAIRS, 1)})
        self.assertEqual([r["yaw"] for r in d["props"]], [270.0, 90.0, 90.0, 90.0])
        self.assertEqual(sw.turned(d, picks), {})


class Unlisted(unittest.TestCase):
    def test_only_a_listing_with_no_row_and_no_prop_is_renamed(self):
        d = {"licence": {"models": [{"model": "door", "stand_in": "lib/gone"}, {"model": "placed", "stand_in": "lib/bare"},
                                    {"model": "kept", "stand_in": "lib/held"}, {"model": "box", "stand_in": "parts"}],
                         "model_stand_ins": [{"stand_in": "lib/held"}]},
             "props": [{"stand_in": "lib/bare"}]}
        self.assertEqual(sw.unlisted(d), ["door"])
        self.assertEqual([r["stand_in"] for r in d["licence"]["models"]], ["placeholder_box", "lib/bare", "lib/held", "parts"])


class Rules(unittest.TestCase):
    def test_rows_parse_and_no_row_hides_a_later_one(self):
        seen = []
        with open(sw.RULES, encoding="utf-8") as f:
            for line in f.read().splitlines():
                if line.strip() and not line.startswith("#"):
                    rx, ids = line.split("\t")
                    re.compile(rx)
                    self.assertTrue(all(ids.split(",")), line)
                    self.assertNotIn(rx, seen)
                    seen.append(rx)
        self.assertTrue(seen)

    def test_a_closed_or_missing_id_raises(self):
        import tempfile
        for want in ("closed", "nothere"):
            with tempfile.NamedTemporaryFile("w", suffix=".tsv") as f:
                f.write("a\t%s\n" % want)
                f.flush()
                self.assertRaises(ValueError, kinds.rows, {"closed": CLOSED}, f.name)

    @unittest.skipUnless(os.path.isfile(os.path.join(modelmap.library_root(), "manifest.tsv")), "no art library here")
    def test_every_id_is_in_the_library_and_free(self):
        lib = {m["id"]: m for m in modelmap.manifest(modelmap.library_root())}
        kinds.rows(lib, sw.RULES)
        kinds.rows(lib)
        kinds.rows(lib, kinds.REFITS)


FRAME, LAMP = work("frame", "CC0-1.0", (0.5, 1.0, 0.1)), work("lamp", "MIT", (0.5, 4.0, 0.5))
TABLE = [(re.compile("door_?frame", re.I), [FRAME], None), (re.compile("streetlight", re.I), [LAMP], 5.0)]


class Kinds(unittest.TestCase):
    def setUp(self):
        self.keep = sw.propfit.mark_stretch, sw.standins._LISTED
        sw.propfit.mark_stretch = lambda *a: None
        sw.standins._LISTED = {"models/pole/streetlight.mdl": ((-0.5, 0.0, -0.5), (1.5, 8.0, 0.5))}

    def tearDown(self):
        sw.propfit.mark_stretch, sw.standins._LISTED = self.keep

    def test_a_frame_is_seated_in_its_box_and_the_list_keeps_its_order(self):
        short = {"author": "k", "licence": "CC0-1.0", "source": "s", "url": "u", "files": []}
        d = {"props": [{"model": "models/x/door.mdl", "stand_in": "factory/door", "at": [0, 0, 0], "yaw": 0.0},
                       {"model": "models/x/doorframe01.mdl", "stand_in": "factory/door", "at": [5.0, 0.3, 5.0], "yaw": 90.0, "scale": 1.0, "stretch": 2.5,
                        "collide": {"at": [5.0, 1.0, 5.0], "box": [1.0, 2.0, 0.2], "yaw": 90.0}},
                       {"model": "models/pole/streetlight.mdl", "stand_in": "tree", "at": [0.0, 0.0, 0.0], "yaw": 90.0, "scale": 1.0},
                       {"model": "models/pole/streetlight2.mdl", "stand_in": "tree", "at": [0, 0, 0], "yaw": 0.0, "tile": [0, 2, 0], "tilt": [30.0, 0.0]},
                       {"model": "models/x/doorframe02.mdl", "stand_in": "factory/door", "at": [0, 0, 0], "yaw": 0.0}],
             "licence": {"models": [{"model": "models/x/doorframe01.mdl", "stand_in": "factory/door"}],
                         "model_stand_ins": [dict(short, stand_in="factory/door", count=3), dict(short, stand_in="tree", count=2)]}}
        kept = copy.deepcopy([d["props"][i] for i in (0, 3, 4)])
        done = sw.right_kinds(d, TABLE)
        self.assertEqual(sorted(done), ["models/pole/streetlight.mdl", "models/x/doorframe01.mdl"])
        self.assertEqual([d["props"][i] for i in (0, 3, 4)], kept)     # a door, a leaning tile, and a frame of unknown size
        frame, lamp = d["props"][1:3]
        self.assertEqual((frame["stand_in"], frame["at"], frame["yaw"] % 180.0, frame["size"]), ("lib/frame", [5.0, 0.0, 5.0], 0.0, 2.0))    # a library model faces a quarter turn round
        self.assertNotIn("stretch", frame)
        self.assertEqual((lamp["stand_in"], lamp["at"]), ("lib/lamp", [0.0, 0.0, -0.5]))    # its middle is half a metre along its own x
        self.assertEqual(lamp["bounds"], {"at": [0.0, 4.0, -0.5], "box": [2.0, 8.0, 1.0], "yaw": 90.0})
        self.assertEqual({r["stand_in"]: r["count"] for r in d["licence"]["model_stand_ins"]},
                         {"factory/door": 2, "tree": 1, "lib/frame": 1, "lib/lamp": 1})
        self.assertEqual(sw.right_kinds(d, TABLE), {})

    def test_each_of_a_row_draws_the_model_that_fills_its_own_share(self):
        """A tile's box is its share of the original: the original's listed measure would draw every one at the whole length."""
        def tile(i, x, side):
            return {"model": "models/pole/streetlight.mdl", "stand_in": "tree", "at": [x, 0.0, 0.0], "yaw": 0.0, "scale": 1.0, "size": 9.0,
                    "tile": [i, 2, 0], "collide": {"at": [x, 1.0, 0.0], "box": [side, 2.0, side], "yaw": 0.0}}
        d = {"props": [tile(0, 0.0, 1.0), tile(1, 3.0, 0.5)],
             "licence": {"models": [], "model_stand_ins": [{"author": "k", "licence": "CC0-1.0", "source": "s", "url": "u", "files": [], "stand_in": "tree", "count": 2}]}}
        sw.right_kinds(d, TABLE)
        a, b = d["props"]
        self.assertEqual((a["stand_in"], b["stand_in"], a["tile"], b["at"]), ("lib/lamp", "lib/lamp", [0, 2, 0], [3.0, 0.0, 0.0]))
        self.assertLess(b["size"], a["size"])

    def test_a_model_that_leaves_the_box_empty_is_refitted_where_it_stands(self):
        run, bench = work("run", "CC0-1.0", (0.5, 0.5, 4.0)), work("bench", "CC0-1.0")
        table = [(re.compile("piperun"), [run], None)]
        box = {"at": [1.0, 0.25, 1.0], "box": [4.0, 0.5, 0.5], "yaw": 0.0}
        rec = {"model": "models/x/piperun.mdl", "stand_in": "lib/bench", "at": [1.0, 0.0, 1.0], "yaw": 0.0, "size": 4.0, "misfit": 1, "bounds": box}
        side = kinds.choose(rec["model"], table, box["box"])
        d = {"props": [copy.deepcopy(rec), dict(copy.deepcopy(rec), tile=[0, 2, 0], tilt=[30.0, 0.0]), dict(copy.deepcopy(rec), stand_in="tree"),
                       dict(copy.deepcopy(rec), tilt=[30.0, 0.0], yaw=90.0 * (side[2] + 1))],
             "licence": {"models": [], "model_stand_ins": [row(bench, 3), dict(row(bench, 1), stand_in="tree")]}}
        kept = copy.deepcopy(d["props"][1:])
        self.assertEqual(sw.refit(d, table, {}), {rec["model"]: ("lib/bench", "lib/run", 1)})
        got = d["props"][0]
        self.assertEqual((got["stand_in"], got["at"], got["size"], got["yaw"]), ("lib/run", rec["at"], 4.0, 90.0 * side[2]))
        self.assertNotIn("misfit", got)
        self.assertEqual(d["props"][1:], kept)      # a leaning row, a name table shape, a leaning one that would need another turn
        self.assertEqual({r["stand_in"]: r["count"] for r in d["licence"]["model_stand_ins"]}, {"lib/bench": 2, "lib/run": 1, "tree": 1})
        self.assertEqual(sw.refit(d, table, {}), {})

    def test_one_of_a_row_draws_the_model_that_fills_its_share(self):
        whole, piece, bench = work("whole", "CC0-1.0", (4.0, 2.0, 0.1)), work("piece", "CC0-1.0", (0.5, 2.0, 0.1)), work("bench", "CC0-1.0")
        table = [(re.compile("fence"), [whole, piece], None)]
        rec = {"model": "models/x/fence.mdl", "stand_in": "lib/bench", "at": [0.0, 0.0, 0.0], "yaw": 0.0, "size": 2.0, "stretch": 2.5}
        d = {"props": [dict(rec, tile=[0, 8, 0], bounds={"at": [0.0, 1.0, 0.0], "box": [0.5, 2.0, 0.1], "yaw": 0.0}),
                       dict(rec, bounds={"at": [0.0, 1.0, 0.0], "box": [4.0, 2.0, 0.1], "yaw": 0.0})],
             "licence": {"models": [], "model_stand_ins": [row(bench, 2)]}}
        sw.refit(d, table, {})
        self.assertEqual([r["stand_in"] for r in d["props"]], ["lib/piece", "lib/whole"])
        self.assertEqual(d["props"][0]["tile"], [0, 8, 0])
        self.assertNotIn("stretch", d["props"][0])

    def test_the_name_table_reads_words_not_folders(self):
        from gsbsp import standins
        for name, want in (("props_street/stopsign01.mdl", None), ("boreas/bunker/artefact.mdl", None), ("props/cs_militia/bunkbed.mdl", "bed"),
                           ("uc/props_unioncity/bathroom_stalls.mdl", None), ("props_foliage/tree_pine01.mdl", "tree"), ("props/police_car01.mdl", "vehicles/sedan"),
                           ("props_foliage/oaktree1_street.mdl", "tree")):
            row = standins.models().get(name)
            self.assertEqual(row and row["stand_in"], want, name)


if __name__ == "__main__":
    unittest.main()
