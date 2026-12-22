#!/usr/bin/env python3
"""Light fittings keep the original's shape: a ceiling dome is not a desk lamp, a flush floor light not a searchlight, a
fluorescent tray not a rusty block. Run: python3 -P tests/test_light_fittings.py"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gsbsp import modelmap  # noqa: E402

WANT = {"props_c17/light_domelight02_on": "fxdomelight", "props_c17/light_domelight02_off": "fxdomelight",
        "props_lights/light_fluorescent_basement": "fxfluorotray", "props_interiors/lights_florescent01a": "fxfluorotray",
        "props_2fort/groundlight001": "fxfloorlight", "props_2fort/groundlight002": "fxfloorlightbig",
        "props_lights/walllight001a": "fxwallbar", "props_lab/walllight001a": "fxwallbarsteel",
        "props/de_nuke/wall_light": "fxtubestrip", "props_interiors/lightsconce01": "fxuplighter",
        "props_urban/wall_lamp": "fxbracketarm", "props/de_inferno/wall_lamp": "fxbracketarm",
        "props_lights/spotlight001a": "fxspotcan", "props_wasteland/prison_cagedlight001a": "ph_industrial_wall_lamp"}


class LightFittings(unittest.TestCase):
    def test_picks_and_categories_agree(self):
        with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
            rows = {r[0]: r for r in (ln.split("\t") for ln in f.read().splitlines()) if len(r) >= 12}
        cats = modelmap.categories()
        for name, ident in WANT.items():
            model = "models/%s.mdl" % name
            self.assertEqual(rows[model][1], ident, model)
            cat = modelmap.category_of(model[len("models/"):], cats)
            self.assertTrue(any(a.search(ident) for a in cat["lib"]), model)

    def test_every_own_fitting_has_a_builder(self):
        with open(os.path.join(ROOT, "tools", "models", "fixtures.py"), encoding="utf-8") as f:
            built = set(re.findall(r'"(fx\w+)": build_', f.read()))
        self.assertEqual({i for i in WANT.values() if i.startswith("fx")} - built, set())


if __name__ == "__main__":
    unittest.main()
