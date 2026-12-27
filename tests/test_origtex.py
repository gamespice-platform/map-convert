"""Original textures of an _orig pack: pakfile first, base game second, missing listed; internal marking."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gsbsp import origtex, vtf  # noqa: E402
from test_vpk import vtf_rgba  # noqa: E402


class FakeBsp:
    def __init__(self, pak):
        self.pak = pak

    def read_pak(self, notes, only=None):
        return self.pak


class NoGame:
    def __bool__(self):
        return False


class Cache:
    game = True

    def png(self, name):
        return b"PNGBASE" if name == "concrete/concretefloor001a" else None


class OrigTex(unittest.TestCase):
    def test_pak_then_base_then_missing(self):
        pak = {"materials/maps/m/wall.vmt": b'"LightmappedGeneric"\n{\n"$basetexture" "maps/m/wall"\n}\n',
               "materials/maps/m/wall.vtf": vtf_rgba()}
        doc = {"surfaces": [{"material": "maps/m/wall"}, {"material": "concrete/concretefloor001a"}, {"material": "nodraw/x"}]}
        with tempfile.TemporaryDirectory() as d:
            rec = origtex.ship(doc, FakeBsp(pak), d, cache=Cache())
            self.assertEqual((rec["from_pak"], rec["from_base"]), (1, 1))
            self.assertTrue(rec["internal_only"])
            self.assertEqual(rec["missing"], ["nodraw/x"])
            self.assertTrue(os.path.isfile(os.path.join(d, doc["surfaces"][0]["orig"])))
            self.assertNotIn("orig", doc["surfaces"][2])
            with open(os.path.join(d, doc["surfaces"][1]["orig"]), "rb") as f:
                self.assertEqual(f.read(), b"PNGBASE")

    def test_pak_vmt_drawing_a_base_game_vtf(self):
        pak = {"materials/custom/blend_wvt_patch.vmt": b'"LightmappedGeneric"\n{\n"$basetexture" "Stock/Grass"\n}\n'}
        cache = Cache()
        cache.game = {"materials/stock/grass.vtf": vtf_rgba()}
        doc = {"surfaces": [{"material": "custom/blend_wvt_patch"}]}
        with tempfile.TemporaryDirectory() as d:
            rec = origtex.ship(doc, FakeBsp(pak), d, cache=cache)
            self.assertEqual((rec["textures"], rec["missing"]), (1, []))

    def test_loose_content_folder_between_pak_and_base(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as addon:
            os.makedirs(os.path.join(addon, "Materials", "Custom"))
            with open(os.path.join(addon, "Materials", "Custom", "Wall.vtf"), "wb") as f:
                f.write(vtf_rgba())
            for named in (addon, os.path.join(addon, "Materials")):    # gb_batch's found.json names the materials folder itself
                doc = {"surfaces": [{"material": "custom/wall"}]}
                rec = origtex.ship(doc, FakeBsp({}), d, cache=Cache(), content=(named,))
                self.assertEqual((rec["from_content"], rec["missing"]), (1, []))
                self.assertTrue(os.path.isfile(os.path.join(d, doc["surfaces"][0]["orig"])))

    def test_an_authors_own_maps_folder_in_loose_content(self):
        """`clean_material` cuts `maps/<x>/` from a surface's name, so the file there must still be found."""
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as addon:
            folder = os.path.join(addon, "materials", "maps", "market")
            os.makedirs(folder)
            with open(os.path.join(folder, "wall_01.vmt"), "wb") as f:
                f.write(b'"LightmappedGeneric"\n{\n"$basetexture" "maps/market/wall_01"\n}\n')
            with open(os.path.join(folder, "wall_01.vtf"), "wb") as f:
                f.write(vtf_rgba())
            doc = {"surfaces": [{"material": "wall_01"}]}
            rec = origtex.ship(doc, FakeBsp({}), d, cache=Cache(), content=(addon,))
            self.assertEqual((rec["textures"], rec["missing"]), (1, []))

    def test_water_gets_its_own_colour_and_is_not_counted(self):
        cache = Cache()
        cache.game = {"materials/w/a.vmt": b'"Water"\n{\n// "$fogcolor" "{1 2 3}"\n"$fogcolor" "{18 14 12}"\n"srgb?$fogcolor" "{9 9 9}"\n}\n',
                      "materials/w/glass.vmt": b'"x"\n{\n"$refracttint" "[.5 .5 .6]"\n}\n',
                      "materials/w/lost.vmt": b'"x"\n{\n"$basetexture" "w/gone"\n"$fogcolor" "{1 2 3}"\n}\n',
                      "materials/w/none.vmt": b'"Water"\n{\n}\n'}
        doc = {"surfaces": [{"material": "w/" + n} for n in ("a", "glass", "lost", "none")]}
        with tempfile.TemporaryDirectory() as d:
            rec = origtex.ship(doc, FakeBsp({}), d, cache=cache)
            self.assertEqual((rec["textures"], rec["flat"], rec["missing"]), (0, ["w/a", "w/glass"], ["w/lost", "w/none"]))
            self.assertTrue(os.path.isfile(os.path.join(d, doc["surfaces"][0]["orig"])))
        self.assertEqual(origtex.flat_material([cache.game], "w/a"), (18, 14, 12))
        self.assertEqual(origtex.flat_material([cache.game], "w/glass"), (128, 128, 153))
        self.assertEqual(origtex.flat_colour('"$fogcolor" "[.05 .05 0]"'), (13, 13, 0))

    def test_full_size_unless_capped(self):
        # Two mips, smallest stored first: 4x4 then 8x8.
        head = bytearray(vtf_rgba(8, 8)[:80])
        head[56] = 2
        data = bytes(head) + bytes((1, 2, 3, 255)) * 16 + bytes((200, 40, 40, 255)) * 64
        self.assertEqual(vtf.read(data, 0)[:2], (8, 8))
        self.assertEqual(vtf.read(data, 4)[:2], (4, 4))
        pak = {"materials/w.vtf": data}
        self.assertEqual(origtex.pak_material(pak, "w")[:2], (8, 8))
        self.assertEqual(origtex.pak_material(pak, "w", 4)[:2], (4, 4))

    def test_second_terrain_layer(self):
        cache = Cache()
        cache.game = {"materials/stock/sand.vtf": vtf_rgba(), "materials/stock/grass.vtf": vtf_rgba(),
                      "materials/nature/hill.vmt": b'"WorldVertexTransition"\n{\n"$basetexture" "stock/grass"\n"$basetexture2" "Stock\\Sand"\n}\n',
                      "materials/nature/lost.vmt": b'"WorldVertexTransition"\n{\n"$basetexture" "stock/grass"\n"$basetexture2" "stock/gone"\n}\n'}
        cache.png = lambda _name: b"PNGBASE"
        pak = {"materials/maps/m/nature/hill_1_2_3.vmt": b'"patch"\n{\n"include" "materials/nature/hill.vmt"\n"insert"\n{\n"$envmap" "x"\n}\n}\n'}
        doc = {"surfaces": [{"material": "nature/hill", "alpha_offset": 0}, {"material": "nature/hill", "orig2": "stale"},
                            {"material": "nature/lost", "alpha_offset": 0}, {"material": "maps/m/nature/hill_1_2_3", "alpha_offset": 0}]}
        with tempfile.TemporaryDirectory() as d:
            rec = origtex.ship(doc, FakeBsp(pak), d, cache=cache)
            a, flat, lost, patched = doc["surfaces"]
            self.assertTrue(os.path.isfile(os.path.join(d, a["orig2"])))
            self.assertEqual(patched["orig2"], a["orig2"], "a patched copy follows its include")
            self.assertNotIn("orig2", flat, "a brush face has no blend alpha")
            self.assertNotIn("orig2", lost)
            self.assertEqual((rec["second_layers"], rec["missing"]), (2, ["nature/lost (second layer)"]))

    def test_only_orig_names(self):
        self.assertTrue(origtex.is_orig_name("bhop_amor_orig"))
        self.assertFalse(origtex.is_orig_name("bhop_amor"))


if __name__ == "__main__":
    unittest.main()
