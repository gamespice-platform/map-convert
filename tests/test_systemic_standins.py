#!/usr/bin/env python3
"""Stand-ins that were wrong on many maps (2026-12-22): hedges were teal blocks (or 27k-triangle shrubs), cattails a potted
plant, rock piles a chainlink fence, and own blocks drew rust or tiles. Run: python3 -P tests/test_systemic_standins.py"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gsbsp import modelmap  # noqa: E402

WANT = {"props_foliage/hedge_medium": r"fxhedge", "props_foliage/hedge_256_128high": r"fxhedge",
        "props_foliage/hedge_128": r"fxhedge", "props_foliage/cattails": r"fxcattails$",
        "props_swamp/cattails_ref01": r"fxcattails$", "props_debris/barricade_tall02a": r"own_",
        "props_debris/barricade_tall04a": r"own_"}


class SystemicStandins(unittest.TestCase):
    def test_picks(self):
        with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
            rows = {r[0]: r for r in (ln.split("\t") for ln in f.read().splitlines()) if len(r) >= 12}
        for name, ident in WANT.items():
            self.assertRegex(rows["models/%s.mdl" % name][1], "^" + ident)

    def test_every_picked_foliage_has_a_builder(self):
        with open(os.path.join(ROOT, "tools", "models", "fixtures.py"), encoding="utf-8") as f:
            built = set(re.findall(r'"(fx\w+)": build_', f.read()))
        with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
            used = set(re.findall(r"\t(fxhedge\w*|fxcattails)\t", f.read()))
        self.assertTrue(used)
        self.assertEqual(used - built, set())

    def test_own_blocks_are_one_clean_surface(self):
        for rgb in ((0x3c, 0x46, 0x56), (0xc8, 0xc8, 0xc0), (0x7a, 0x50, 0x30)):
            sid, factor = modelmap.own_set(rgb)
            self.assertEqual(sid, modelmap.OWN_SET)
            for want, f, mean in zip(rgb, factor, modelmap.OWN_SET_MEAN):
                self.assertAlmostEqual(f * mean, want / 255, places=2)


if __name__ == "__main__":
    unittest.main()
