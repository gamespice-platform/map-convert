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
from gsbsp import modelmap  # noqa: E402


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
                self.assertRaises(ValueError, sw.rules, {"closed": CLOSED}, f.name)

    @unittest.skipUnless(os.path.isfile(os.path.join(modelmap.library_root(), "manifest.tsv")), "no art library here")
    def test_every_id_is_in_the_library_and_free(self):
        sw.rules({m["id"]: m for m in modelmap.manifest(modelmap.library_root())})


if __name__ == "__main__":
    unittest.main()
