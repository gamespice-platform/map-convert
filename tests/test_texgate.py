"""Texture gate: per-map classes of missing, flat and wrong textures, the known-list ratchet, and the blend's first layer by colour.
Run: python3 -P tests/test_texgate.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import pbrmap, texgate  # noqa: E402

SETS = {
    "sand_light": ((0.65, 0.58, 0.45), "polyhaven"),
    "sand_wet": ((0.36, 0.33, 0.27), "polyhaven"),
    "grid": ((0.5, 0.5, 0.5), "kenney"),
}


def surf(material, free, colour=(0.65, 0.58, 0.45), area=10.0, free2=None):
    s = {"material": material, "free": free, "colour": list(colour), "area": area}
    if free2:
        s["free2"] = free2
    return s


class TestClassify(unittest.TestCase):
    def test_classes(self):
        doc = {"surfaces": [
            surf("a/none", None),
            surf("a/flat", "generated:flat:aabbcc"),
            surf("a/grid", "pbr:pbr_grid", colour=(0.5, 0.5, 0.5)),
            surf("tools/toolsblack", "generated:flat:000000"),
            surf("a/good", "pbr:pbr_sand_light"),
            surf("a/dark", "pbr:pbr_sand_wet"),
            surf("a/tiny", "pbr:pbr_sand_wet", area=1.0),
            # a blend is judged by its first layer, the one its colour describes
            surf("a/blend", "pbr:pbr_sand_wet", free2="pbr:pbr_sand_light"),
        ]}
        cov = {"lists": {"textures_unmapped": ["A/GOOD"], "surfaces_opaque": ["a/flat"]}}
        rep = texgate.classify(doc, cov, SETS)
        self.assertEqual(list(rep["untextured"]), ["a/none"])
        self.assertEqual(list(rep["flat"]), ["a/flat"])
        self.assertEqual(list(rep["devgrid"]), ["a/grid"])
        self.assertEqual(list(rep["unmapped"]), ["a/good"])
        self.assertEqual(list(rep["opaque"]), ["a/flat"])
        self.assertEqual(sorted(rep["wrong"]), ["a/blend", "a/dark"])
        self.assertEqual(rep["wrong"]["a/dark"], 10.0)

    def test_ratchet(self):
        with tempfile.TemporaryDirectory() as repo:
            os.makedirs(os.path.join(repo, "worlds", "m"))
            doc = {"surfaces": [surf("a/dark", "pbr:pbr_sand_wet", area=30.0), surf("a/good", "pbr:pbr_sand_light", area=10.0)]}
            with open(os.path.join(repo, "worlds", "m", "m.json"), "w") as f:
                json.dump(doc, f)
            res = texgate.run(repo, sets=SETS)
            self.assertEqual(res["m"]["new"], {"wrong": ["a/dark"]})
            self.assertEqual(res["m"]["wrong_share"], 0.75)
            known = texgate.known_of(res)
            self.assertEqual(texgate.run(repo, known=known, sets=SETS)["m"]["new"], {})
            # a fixed entry leaves the known list without failing; a fresh one fails
            self.assertEqual(texgate.new_entries({"wrong": {}}, known["m"]), {})
            # zero-floor classes are never accepted, even when a known list names them
            self.assertEqual(texgate.new_entries({"devgrid": {"a/grid": 5.0}}, {"devgrid": ["a/grid"]}), {"devgrid": ["a/grid"]})
            self.assertNotIn("devgrid", texgate.known_of({"m": {"classes": {c: ({"a/grid": 5.0} if c == "devgrid" else {}) for c in texgate.CLASSES}}})["m"])
            self.assertEqual(texgate.new_entries({"flat": {"b/x": 1.0}}, known["m"]), {"flat": ["b/x"]})


class TestNeverSkips(unittest.TestCase):
    """A run without the art library once passed with `wrong` and `devgrid` empty."""

    def test_snapshot_colours_without_the_library(self):
        with tempfile.TemporaryDirectory() as d:
            sets = texgate.load_sets(d)
            self.assertGreater(len(sets), 1000)
            self.assertTrue(any(src in texgate.GRID_SOURCES for _c, src in sets.values()))

    def test_a_set_without_a_colour_is_reported(self):
        doc = {"surfaces": [surf("a/new", "pbr:pbr_NotYetListed", free2="pbr:pbr_sand_wet"), surf("a/gen", "generated:flat:000000")]}
        self.assertEqual(texgate.uncoloured(doc, SETS), ["NotYetListed"])


class TestPinTint(unittest.TestCase):
    def test_tint_is_drawn_unless_it_leaves_the_original(self):
        door = {"generic": "pbr_planks", "free": "pbr:pbr_planks", "tint": [0.5, 1.0, 0.5], "colour": [0.3, 0.6, 0.3]}
        self.assertEqual(texgate.drawn_colour(door, [0.6, 0.6, 0.6]), [0.3, 0.6, 0.3])
        self.assertEqual(texgate.drawn_colour(dict(door, colour=[0.6, 0.6, 0.6]), [0.6, 0.6, 0.6]), [0.6, 0.6, 0.6])
        self.assertEqual(texgate.drawn_colour(dict(door, generic="plaster"), [0.6, 0.6, 0.6]), [0.6, 0.6, 0.6])
        verge = dict(door, generic="pbr_grass+pbr_gravel", free="pbr:pbr_grass", free2="pbr:pbr_gravel")
        self.assertEqual(texgate.drawn_colour(verge, [0.6, 0.6, 0.6]), [0.3, 0.6, 0.3])
        self.assertEqual(texgate.drawn_colour(dict(verge, free2="pbr:pbr_rock"), [0.6, 0.6, 0.6]), [0.6, 0.6, 0.6])


class TestOwnDrawnSets(unittest.TestCase):
    def test_hazard_stripes_are_no_grid(self):
        sets = {"gs_hazard_yellow": ((0.48, 0.38, 0.16), "gamespice")}
        doc = {"surfaces": [{"material": "props/hazardstrip001a", "area": 9.0, "colour": [0.48, 0.4, 0.2],
                             "free": "pbr:pbr_gs_hazard_yellow"}]}
        self.assertEqual(texgate.classify(doc, {}, sets)["devgrid"], {})


class TestBlendFirstLayer(unittest.TestCase):
    def test_colour_picks_first_layer_only(self):
        lib = {
            "sand_light": {"id": "sand_light", "colour": (0.65, 0.58, 0.45), "cats": {"ground"}, "idcats": {"ground"}, "toks": {"sand", "light"}},
            "sand_wet": {"id": "sand_wet", "colour": (0.40, 0.38, 0.32), "cats": {"ground"}, "idcats": {"ground"}, "toks": {"sand", "wet"}},
            "grass_a": {"id": "grass_a", "colour": (0.25, 0.33, 0.15), "cats": {"grass"}, "idcats": {"grass"}, "toks": {"grass"}},
        }
        old = pbrmap.library
        pbrmap.library = lambda: lib
        try:
            self.assertEqual(pbrmap.layers("nature/blendsandgrass008a"), [("ground", "sand"), ("grass", "grass")])
            got = [e["id"] for e in pbrmap.choose_layers("nature/blendsandgrass008a", (0.65, 0.62, 0.5))]
            self.assertEqual(got, ["sand_light", "grass_a"])
            # without a colour each layer is its category's typical set, as before
            self.assertEqual(pbrmap.choose_layers("nature/blendsandgrass008a")[0]["id"], "sand_wet")
        finally:
            pbrmap.library = old

    def test_open_ground_never_takes_a_laid_floor(self):
        def e(i, colour, cat, *toks):
            return {"id": i, "colour": colour, "cats": {cat}, "idcats": {cat}, "toks": set(toks)}
        lib = {x["id"]: x for x in (
            e("grass_concrete_pavement", (0.65, 0.58, 0.50), "grass", "grass", "concrete", "pavement"),
            e("grass_path_3", (0.45, 0.41, 0.30), "grass", "grass", "path"),
            e("rock_tile_floor_02", (0.31, 0.27, 0.22), "rock", "rock", "tile", "floor"),
            e("Rock031", (0.36, 0.30, 0.22), "rock", "rock"))}
        old = pbrmap.library
        pbrmap.library = lambda: lib
        try:
            for name, colour, want in (("nature/blendgrass001a", (0.61, 0.585, 0.52), "grass_path_3"),
                                       ("de_chateau/rockf_blend", (0.31, 0.27, 0.22), "Rock031"),
                                       ("de_x/rocktile_blend", (0.31, 0.27, 0.22), "rock_tile_floor_02")):
                self.assertEqual(pbrmap.choose_layers(name, colour)[0]["id"], want, name)
        finally:
            pbrmap.library = old


if __name__ == "__main__":
    unittest.main()
