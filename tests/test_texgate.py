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


class TestWorlds(unittest.TestCase):
    def test_both_repository_layouts(self):
        """Zombie Zone packs each world on its own; the gate read none of its 44."""
        with tempfile.TemporaryDirectory() as root:
            for rel in ("worlds/dm_a/dm_a.json", "world/zz_world_zm_b/zm_b.json", "world/zz_world_zm_b/zm_b.coverage.json", "world/zz_world_zm_b/x.json"):
                path = os.path.join(root, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("{}")
            got = texgate.worlds(root)
            self.assertEqual([(m, bool(c)) for m, _p, c in got], [("zm_b", True), ("dm_a", False)])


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

    def lib(self, *rows):
        lib = {i: {"id": i, "colour": c, "cats": {cat}, "idcats": {cat}, "toks": set(toks.split())} for i, c, cat, toks in rows}
        old = pbrmap.library
        pbrmap.library = lambda: lib
        self.addCleanup(setattr, pbrmap, "library", old)

    def test_the_textures_say_which_layer_is_the_base(self):
        """sunken_resort, gm_balkans, gm_bigisland: the name's order drew sand as cliff and rock as grass."""
        sand, cliff = "nature/sandfloor009a", "nature/cliffface002a"
        self.assertEqual([c for c, _w in pbrmap.layers("nature/blendrocksand008d", [sand, cliff])], ["ground", "stone"])
        self.assertEqual([c for c, _w in pbrmap.layers("nature/blendrocksand008d", [cliff, sand])], ["stone", "ground"])
        self.assertEqual([c for c, _w in pbrmap.layers("nature/blendrocksand008d")], ["stone", "ground"])
        self.assertEqual([c for c, _w in pbrmap.layers("lg/blend_terre04_4_roche02", ["lg/roche/roche02", "lg/terre/terre04_4"])],
                         ["stone", "ground"])
        # a layer the name leaves out comes from its texture
        self.assertEqual([c for c, _w in pbrmap.layers("x/blend_grass", ["x/dirt01", "x/grass01"])], ["ground", "grass"])

    def test_colour_tells_rock_from_snow(self):
        """gm_boreas drew 75 km2 of dark rock as snow; its pak has no VMT to read the textures from."""
        self.lib(("Snow", (0.9, 0.9, 0.95), "snow", "snow"), ("Rocky", (0.3, 0.3, 0.3), "stone", "stone"))
        ids = lambda c: [e["id"] for e in pbrmap.choose_layers("nature/blendsnowcave02", c)]  # noqa: E731
        self.assertEqual(ids((0.29, 0.27, 0.26)), ["Rocky", "Snow"])
        self.assertEqual(ids((0.8, 0.8, 0.85)), ["Snow", "Rocky"])

    def test_second_layer_takes_its_own_colour(self):
        self.lib(("sand", (0.7, 0.7, 0.6), "ground", "sand"), ("green", (0.25, 0.33, 0.15), "grass", "grass"),
                 ("dry", (0.5, 0.45, 0.3), "grass", "grass"))
        got = lambda c2: pbrmap.choose_layers("n/blendsandgrass", (0.7, 0.7, 0.6), None, c2)[1]["id"]  # noqa: E731
        self.assertEqual((got(None), got((0.5, 0.46, 0.32))), ("green", "dry"))

    def test_misleading_source_texture_names_give_way_to_the_material_name(self):
        """cp-balloon-race: TF2's `nature/grass_01` is orange dirt, so its name drew grass where the ground is."""
        self.lib(("path", (0.45, 0.4, 0.3), "grass", "grass"), ("dirt", (0.7, 0.47, 0.27), "ground", "ground"),
                 ("turf", (0.27, 0.36, 0.16), "grass", "grass"))
        got = pbrmap.choose_layers("nature/blendgroundtograss002", (0.66, 0.5, 0.29), ["nature/grass_01", "nature/grass_02"])
        self.assertEqual([e["id"] for e in got], ["dirt", "turf"])

    def test_a_far_category_gives_way_to_a_near_one(self):
        """rp_southside's tar roofs drew as red clay tiles: `roof` holds nothing grey."""
        self.lib(("clay_roof", (0.6, 0.35, 0.25), "roof", "clay roof"), ("Asphalt", (0.25, 0.25, 0.25), "asphalt", "asphalt"),
                 ("Grate002", (0.2, 0.2, 0.2), "metal", "grate"), ("Sheet", (0.8, 0.8, 0.8), "metal", "metal"))
        self.assertEqual(pbrmap.choose("city/roof02", (0.24, 0.24, 0.23))["id"], "Asphalt")
        self.assertEqual(pbrmap.choose("city/roof02", (0.58, 0.36, 0.27))["id"], "clay_roof")
        self.assertEqual(pbrmap.choose("city/grate01", (0.8, 0.8, 0.8))["id"], "Grate002")

    def test_sets_that_read_as_one_thing_need_its_name(self):
        for i, name, ok in (("ThatchedRoof002A", "props/roof_concrete", False), ("ThatchedRoof002A", "x/thatch01", True),
                            ("Grate001", "lg/conteneur_gris1", False), ("Grate001", "metal/metalgrate013a", True)):
            self.assertEqual(pbrmap.pickable({"id": i, "toks": set()}, name), ok, (i, name))
        wall = {"id": "concrete_wall_004", "toks": {"concrete", "wall"}}
        self.assertFalse(pbrmap.pickable(wall, "concrete/concretefloor031a"))
        self.assertTrue(pbrmap.pickable(wall, "concrete/concretewall031a"))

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
