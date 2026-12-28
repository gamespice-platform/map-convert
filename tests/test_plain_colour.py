#!/usr/bin/env python3
"""Plain black and white textures and water undersides: drawn as what they are, never as the nearest photo."""

import csv
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gsbsp import licence, mesh, pbrmap, texgate  # noqa: E402

ROWS = os.path.join(ROOT, "rules", "pbr", "textures.tsv")


def rows():
    with open(ROWS, encoding="utf-8") as f:
        return [r for r in csv.reader(f, delimiter="\t") if r and not r[0].startswith("#")]


class Plain(unittest.TestCase):
    def setUp(self):    # a regen test before this one leaves the art library on
        self.addCleanup(setattr, pbrmap, "ENABLED", pbrmap.ENABLED)
        pbrmap.ENABLED = False

    def test_only_whole_plain_names(self):
        for n in ("cs_italy/black", "BLACK", "custom/fg_black", "proxychains/shaders/toolsblack_unlit", "nothing/blacknofog"):
            self.assertEqual(pbrmap.plain(n), pbrmap.PLAIN_BLACK, n)
        for n in ("cs_havana/white", "lights/white001_nochop", "strafe/whitelow", "devneons/white_neon"):
            self.assertEqual(pbrmap.plain(n), pbrmap.PLAIN_WHITE, n)
        for n in ("de_x/blackbrick", "a/tile_white", "cs_x/whitecastle", "a/roof2_black_diffuse", "models/blackhawk", "", None):
            self.assertIsNone(pbrmap.plain(n), n)

    def test_the_measured_colour_outranks_the_name(self):
        self.assertIsNone(pbrmap.plain("a/black", (0.5, 0.4, 0.3)))
        self.assertIsNone(pbrmap.plain("a/white", (0.5, 0.5, 0.5)))
        self.assertEqual(pbrmap.plain("a/white", (1.0, 1.0, 1.0)), (1.0, 1.0, 1.0))

    def test_replacement_is_the_flat_colour_whatever_the_row(self):
        table = licence.load()
        for generic in ("flat", "metal", None):
            self.assertEqual(licence._key(licence.replacement(generic, None, table, "cs_italy/black")), licence.BLACK_FREE)
        r = licence.replacement("flat", [1.0, 1.0, 1.0], table, "cs_havana/white")
        self.assertEqual(licence._key(r), "generated:flat:ffffff")

    def test_a_persons_pin_and_a_water_row_stay(self):
        table = licence.load()
        self.assertEqual(licence.replacement("metal", None, table, "a/black", pin="metal")["kind"], licence.replacement("metal", None, table, "a/steel")["kind"])
        self.assertEqual(licence.replacement("water", None, table, "a/black")["generic"], "water")

    def test_the_shipped_tier_gives_no_plain_name_or_underside_a_photo(self):
        pins = pbrmap.load_pins()
        bad = [r[0] for r in rows() if r[0].lower() not in pins and r[1].startswith(pbrmap.GENERIC)
               and (pbrmap.plain(r[0]) or pbrmap.WATER_UNDERSIDE.search(r[0].lower()))]
        self.assertEqual(bad, [])
        self.assertEqual([n for n in pins if pbrmap.WATER_UNDERSIDE.search(n)], [])


class Solid(unittest.TestCase):
    CYAN, WHITE = [0.0, 0.98, 0.94], [0.98, 1.0, 1.0]

    def test_neon_and_colour_swatches_keep_their_own_colour(self):
        table = licence.load()
        keys = [licence._key(licence.replacement(g, c, table, n)) for n, c, g in
                (("customs/texblau", self.CYAN, "flat"), ("customs/weiss_neon", self.WHITE, "flat"), ("neon/red", [1.0, 0.0, 0.0], "pbr_PaintedWood003"))]
        self.assertEqual(keys, [licence.flat_key(self.CYAN), licence.flat_key(self.WHITE), licence.flat_key([1.0, 0.0, 0.0])])

    def test_signs_dull_colours_and_pins_do_not(self):
        self.assertIsNone(pbrmap.solid_colour("a/neon_sign", self.CYAN))
        self.assertIsNone(pbrmap.solid_colour("a/wall", [0.5, 0.4, 0.3], "flat"))
        self.assertIsNone(pbrmap.solid_colour("a/orange_brick", [0.9, 0.5, 0.1], "brick"))
        r = licence.replacement("metal", self.CYAN, licence.load(), "a/blue_neon", pin="metal")
        self.assertNotEqual(r["generic"], "flat")


class Gate(unittest.TestCase):
    def flat(self, material, free, colour=None):
        doc = {"surfaces": [{"material": material, "free": free, "area": 10.0, "colour": colour}]}
        return list(texgate.classify(doc, {}, {})["flat"])

    def test_flat_is_right_only_in_the_originals_own_colour(self):
        self.assertEqual(self.flat("cs_italy/black", "generated:flat:000000"), [])
        self.assertEqual(self.flat("cs_havana/white", "generated:flat:ffffff", [1.0, 1.0, 1.0]), [])
        self.assertEqual(self.flat("a/space", "generated:flat:000000", [0.014, 0.014, 0.015]), [])
        self.assertEqual(self.flat("cs_italy/black", "generated:flat:808080"), ["cs_italy/black"])
        self.assertEqual(self.flat("a/black", "generated:flat:000000", [0.5, 0.4, 0.3]), ["a/black"])
        self.assertEqual(self.flat("a/dark_wall", "generated:flat:000000", [0.08, 0.08, 0.08]), ["a/dark_wall"])


class SolidAlpha(unittest.TestCase):
    def test_an_opaque_alpha_is_not_see_through(self):
        def res(kind, why):
            p = {"translucent": True, "alpha_test": False, "additive": False, "two_sided": False, "selfillum": False}
            return types.SimpleNamespace(properties=lambda n, f: p, kind=lambda n, g, q: (kind, why))
        s = types.SimpleNamespace(props=None, glass=None, generic="pbr_x", tint=None, two_sided=False)
        mesh._surface_props(s, res(None, "solid"), "a/space", 0)
        self.assertFalse(s.props["translucent"])
        s = types.SimpleNamespace(props=None, glass=None, generic="pbr_x", tint=None, two_sided=False)
        mesh._surface_props(s, res("glass", "translucent"), "a/pane", 0)
        self.assertTrue(s.props["translucent"])
        self.assertEqual(s.glass, "glass")


class CartoonArt(unittest.TestCase):
    def test_a_cartoon_sign_draws_its_own_colour_not_a_photo(self):
        c = [0.62, 0.47, 0.35]
        for n in ("simpsons/{99store", "simpsons/moesign", "spongebob/krusty_krab/sign"):
            r = licence.replacement("flat", c, licence.load(), n)
            self.assertEqual((r["kind"], r["generic"]), ("generated", "flat"), n)
        self.assertIsNone(pbrmap.solid_colour("cs_x/moesign", c, "flat"))
        self.assertIsNone(pbrmap.solid_colour("simpsons/street", c, "concrete"))


if __name__ == "__main__":
    unittest.main()
