#!/usr/bin/env python3
"""Table defects that showed on many maps (2026-12-22): trees drawn as palms, open doorways drawn as closed doors,
light shafts drawn as opaque ground."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gsbsp import modelmap, ownset, rules, standins  # noqa: E402


def picks():
    with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
        return {r[0]: r for r in (ln.split("\t") for ln in f.read().splitlines()) if len(r) >= 12}


def category(stem):
    return next(c for c in modelmap.categories() if c["name"].search(stem))


class Systemic(unittest.TestCase):
    def test_no_broadleaf_or_pine_is_a_palm(self):
        bad = [m for m, r in picks().items()
               if re.search(r"tree|baum|pine", m.rsplit("/", 1)[-1]) and not re.search(r"palm|coco|christmas", m)
               and re.search(r"palm|coconut", r[1])]
        self.assertEqual(bad, [])

    def test_tree_category_keeps_palms_for_palms(self):
        oak, palm = category("big_tree_x")["lib"], category("du_palm_x")["lib"]

        def allows(lib, ident):
            return any(a.search(ident.replace("-", "_")) for a in lib)
        self.assertFalse(allows(oak, "sf_coconut_tree_d14194"))
        self.assertFalse(allows(oak, "kenney_nature-kit_tree_palm"))
        self.assertTrue(allows(oak, "ph_island_tree_01"))
        self.assertTrue(allows(palm, "kenney_pirate-kit_palm-straight"))

    def test_doorways_are_open_frames(self):
        rows, sets = picks(), ownset.load()
        for name in ("doorway16_stone", "doorway16_stone_arched", "doorway16_wood"):   # placed piece by piece
            self.assertTrue(standins.has_parts("models/props_doors/%s.mdl" % name), name)
        for name in ("02a", "05a", "07a"):
            self.assertIn(rows["models/props_doors/doorframe_%s.mdl" % name][1], sets, name)

    def test_light_shafts_glow(self):
        r = rules.RuleSet([rules.load_tier("converter", os.path.join(ROOT, "rules"))])
        for name in ("models/effects/vol_light001", "dormantlemon/vol_light001"):
            self.assertEqual((r.material(name, None) or {}).get("kind"), "glow", name)


if __name__ == "__main__":
    unittest.main()
