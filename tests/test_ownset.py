"""Generated stand-ins made of a few blocks in the original's shape.
Run: python3 -P tests/test_ownset.py
"""

import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import modelmap, ownset  # noqa: E402

SIDES = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def box(x0, y0, z0, x1, y1, z1):
    """One closed box as a mesh in source axes."""
    vs = [(x, y, z, 0, 0, 1, 0, 0) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    return ("m", vs, [i for t in SIDES for i in t])


TABLE_MESH = [box(0, 0, 28, 60, 30, 30)] + [box(x, y, 0, x + 2, y + 2, 28) for x in (0, 58) for y in (0, 28)]


def glb(path):
    with open(path, "rb") as f:
        g = f.read()
    return json.loads(g[20:20 + struct.unpack("<I", g[12:16])[0]])


class Blocks(unittest.TestCase):
    def test_a_table_is_a_top_and_legs(self):
        got = ownset.blocks(ownset.surface(TABLE_MESH))
        self.assertEqual(len(got), 5)
        self.assertLess(sum((b[3] - b[0]) * (b[4] - b[1]) * (b[5] - b[2]) for b in got), 0.4)
        self.assertTrue(any(b[3] - b[0] > 0.95 and b[5] - b[2] > 0.95 and b[1] > 0.85 for b in got), got)   # the top
        for k in range(3):     # together they still span the original's box
            self.assertAlmostEqual(min(b[k] for b in got), 0.0, 2)
            self.assertAlmostEqual(max(b[k + 3] for b in got), 1.0, 2)

    def test_a_crate_stays_one_block(self):
        self.assertEqual(ownset.blocks(ownset.surface([box(0, 0, 0, 40, 30, 20)])), [])

    def test_a_pipe_without_ends_is_solid_and_a_railing_keeps_its_openings(self):
        import math
        ring = [(math.cos(i * math.pi / 8) * 10, math.sin(i * math.pi / 8) * 10, z) for z in (0, 60) for i in range(16)]
        pipe = ("m", ring, [k for i in range(16) for j in [(i + 1) % 16] for k in (i, j, 16 + i, j, 16 + j, 16 + i)])
        self.assertEqual(ownset.blocks(ownset.surface([pipe])), [])
        rail = [box(0, 0, 0, 100, 4, 4), box(0, 0, 46, 100, 4, 50), box(0, 0, 0, 4, 4, 50), box(96, 0, 0, 100, 4, 50)]
        got = ownset.blocks(ownset.surface(rail))
        self.assertEqual(len(got), 4)
        self.assertLess(sum((b[3] - b[0]) * (b[4] - b[1]) * (b[5] - b[2]) for b in got), 0.35)

    def test_a_picket_fence_keeps_its_narrow_gaps(self):
        fence = [box(0, 0, z, 250, 2, z + 4) for z in (10, 90)] + [box(x, 0, 0, x + 8, 2, 120) for x in range(0, 242, 12)]     # gaps over two cells: the finest kept
        got = ownset.shape(fence)
        across = [b for b in got if b[1] < 0.5 < b[4]]     # what a level line at half height passes through
        self.assertEqual(len(across), 21)
        self.assertLess(sum(b[5] - b[2] for b in across), 0.85)
        self.assertEqual(ownset.shape([box(0, 0, 0, 250, 2, 120)]), [])     # a solid panel stays one block

    def test_no_triangles_no_blocks(self):
        self.assertEqual(ownset.blocks(ownset.surface([])), [])
        self.assertEqual(ownset.blocks(ownset.surface([("m", [(0, 0, 0)], [0])])), [])

    def test_a_block_stands_where_the_game_turns_it_onto_the_original(self):
        # a floor plate with a post at high source x, low source y: glb z is source x, glb x is source y
        got = ownset.blocks(ownset.surface([box(0, 0, 0, 40, 20, 1), box(38, 0, 0, 40, 2, 40)]))
        post = max(got, key=lambda b: b[4])
        self.assertGreater(post[2], 0.8)
        self.assertLess(post[3], 0.2)


class Models(unittest.TestCase):
    MODEL = "models/props/Table01.mdl"
    SIZE = (2.0, 1.0, 0.5)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        rules = mock.patch.object(ownset.modeldims, "RULES", self.tmp.name)
        rules.start()
        self.addCleanup(rules.stop)
        self.path = os.path.join(self.tmp.name, ownset.TABLE)
        self.id = modelmap.set_id(self.MODEL, self.SIZE, "303030")
        ownset.write({self.id: (self.MODEL, [(0, 0.5, 0, 1, 1, 1), (0, 0, 0.75, 0.5, 0.5, 1)])}, self.path)

    def test_the_table_round_trips_and_keeps_other_rows(self):
        ownset.write({"own_set_1x1x1_000000_b": ("b", [(0, 0, 0, 1, 1, 1)])}, self.path)
        got = ownset.load()
        self.assertEqual(len(got), 2)
        self.assertEqual(got[self.id], (self.MODEL, [(0, 0.5, 0, 1, 1, 1), (0, 0, 0.75, 0.5, 0.5, 1)]))

    def test_own_model_draws_the_set_at_the_box_s_size(self):
        r = modelmap.own_model(self.tmp.name, "box", self.SIZE, "303030", model=self.MODEL)
        self.assertEqual(r["id"], self.id)
        self.assertEqual(r["dims"], (0.5, 1.0, 2.0))
        acc = glb(os.path.join(self.tmp.name, r["file"]))["accessors"][1]
        self.assertEqual((acc["min"], acc["max"]), ([-0.25, 0.0, -1.0], [0.25, 1.0, 1.0]))
        self.assertEqual(acc["count"], 48)

    def test_a_set_regenerates_from_its_id_and_an_unknown_one_says_so(self):
        path = modelmap.ensure_own(self.tmp.name, self.id)
        self.assertEqual(glb(path)["accessors"][1]["count"], 48)
        with self.assertRaises(ValueError):
            modelmap.ensure_own(self.tmp.name, "own_set_50x100x200_303030_gone000000")

    def test_a_set_measured_again_takes_a_new_id_that_replaces_the_old(self):
        path = os.path.join(self.tmp.name, "sets.tsv")
        first, other = [(0, 0, 0, 1, 1, 1)], [(0, 0, 0, 1, 0.5, 1)]
        ownset.write({self.id: (self.MODEL, first)}, path)
        self.assertEqual(ownset.revision(self.id, first, path), self.id)
        new = ownset.revision(self.id, other, path)
        self.assertNotEqual(new, self.id)
        self.assertTrue(modelmap.OWN_ID.match(new))
        ownset.write({new: (self.MODEL, other)}, path)
        self.assertEqual(list(ownset.load(path)), [new])
        self.assertEqual(ownset.current(self.id, path), new)

    def test_a_model_without_blocks_or_of_another_size_stays_a_box(self):
        for size, model in ((self.SIZE, "models/other.mdl"), ((2.0, 1.0, 0.6), self.MODEL)):
            self.assertTrue(modelmap.own_model(self.tmp.name, "set", size, "303030", model=model)["id"].startswith("own_box_"))

    def test_shipped_picks_name_only_sets_the_table_has(self):
        rules = os.path.join(os.path.dirname(HERE), "rules", "models")
        table = ownset.load(os.path.join(rules, ownset.TABLE))
        with open(os.path.join(rules, modelmap.PICKS), encoding="utf-8") as f:
            rows = [c for c in (line.split("\t") for line in f) if len(c) > 1 and c[1].startswith("own_set_")]
        named = {}
        for c in rows:
            named.setdefault(c[1], set()).add(c[0])
        # an _interior twin may share its exterior's set: the set's model must be one of the models picking it
        self.assertEqual({i: models for i, models in named.items() if i not in table or table[i][0] not in models}, {})


class Hedgehog(unittest.TestCase):
    def test_three_beams_fill_the_box_and_rebuild_from_the_id(self):
        pos, nor, _uv, idx = modelmap._hog_mesh(2.3, 2.2, 2.5)
        self.assertEqual(len(idx), 9 * 36)
        for axis, (low, high) in enumerate(((-1.15, 1.15), (0.0, 2.2), (-1.25, 1.25))):
            self.assertAlmostEqual(min(p[axis] for p in pos), low)
            self.assertAlmostEqual(max(p[axis] for p in pos), high)
        self.assertTrue(all(abs(sum(v * v for v in n) - 1) < 1e-6 for n in nor))
        with tempfile.TemporaryDirectory() as root:
            self.assertTrue(os.path.isfile(modelmap.ensure_own(root, "own_hog_230x220x250_5a4a40")))


if __name__ == "__main__":
    unittest.main()
