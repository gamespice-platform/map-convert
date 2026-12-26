#!/usr/bin/env python3
"""Footstep surface words: names, $surfaceprop, hull tops, the written manifest and the backfill."""
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import backfill_surfaces  # noqa: E402
from gsbsp import footing, mesh  # noqa: E402


def box(x0, x1, y0, y1, z0, z1, kind="solid"):
    pts = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    planes = [(1, 0, 0, x1), (-1, 0, 0, -x0), (0, 1, 0, y1), (0, -1, 0, -y0), (0, 0, 1, z1), (0, 0, -1, -z0)]
    return {"brush": 0, "model": 0, "entity": None, "kind": kind, "points": pts, "planes": planes}


def floor(material, x0, x1, y, z0, z1):
    s = mesh.Surface(0, None, "worldspawn", "", material)
    for p in ((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)):
        s.vertex(p, (0.0, 1.0, 0.0), (p[0], p[2]))
    s.index = [0, 1, 2, 0, 2, 3]
    return s


class FootingTest(unittest.TestCase):
    def test_words(self):
        for name, want in (("wood/woodfloor005a", "wood"), ("metal/metalgrate001a", "grate"), ("metal/metalwall01", "metal"),
                           ("nature/snowfloor01", "snow"), ("stone/sandstonefloor", "concrete"), ("nature/sandfloor", "sand"),
                           ("nature/blendmudgrass", "mud"), ("tile/tilefloor01", "tile"), ("props/carpetfloor", "carpet"),
                           ("de_dust/officewall", ""), ("nature/water_canals", "")):
            self.assertEqual(footing.word_for(name), want, name)

    def test_surfaceprop_wins_over_the_name(self):
        self.assertEqual(footing.word_for("custom/floor_a", None, "wood_plank"), "wood")
        self.assertEqual(footing.word_for("concrete/floor", None, "metalgrate"), "grate")
        self.assertEqual(footing.word_for("wood/floor", None, "default"), "wood")

    def _mesh(self):
        m = mesh.Mesh()
        m.scale = 0.019
        m.surfaces = [floor("wood/floor", 0, 4, 1.0, 0, 4), floor("metal/plate", 10, 14, 1.0, 0, 4),
                      floor("carpet/red", 20, 21, 0.5, 0, 1)]
        m.hulls = [box(0, 4, 0, 1, 0, 4), box(10, 14, 0, 1, 0, 4), box(20, 21, 0, 1, 0, 1, "clip"),
                   box(30, 31, 0, 1, 0, 1), box(0, 4, -3, -2, 0, 4)]
        return m

    def test_written_hulls_take_the_face_on_top_and_backfill_agrees(self):
        with tempfile.TemporaryDirectory() as d:
            prefix = os.path.join(d, os.path.basename(d))
            doc = mesh.write(self._mesh(), prefix, {}, "t", {})
            want = ["wood", "metal", "carpet", None, None]
            self.assertEqual([h.get("surface") for h in doc["hulls"]], want)
            for h in doc["hulls"]:
                h.pop("surface", None)
            mesh.dump_manifest(doc, prefix + ".json")
            got = backfill_surfaces.backfill(prefix + ".json")
            self.assertEqual((got["hulls"], got["tagged"]), (5, 3))
            with open(prefix + ".json") as f:
                self.assertEqual([h.get("surface") for h in json.load(f)["hulls"]], want)
            _doc, back = mesh.read(prefix)
            self.assertEqual([h["surface"] for h in back.hulls], [w or "" for w in want])


if __name__ == "__main__":
    unittest.main()
