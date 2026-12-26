"""The PBR library mapper: name categories, nearest colour in a category, shipping a set.
Run: python3 -P tests/test_pbrmap.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import licence, pbrmap  # noqa: E402

MANIFEST = "\n".join([
    "#h",
    "\t".join(("Bricks1", "ambientCG", "https://x/b1", "A", "CC0-1.0", "bricks", "0.5", "0.3", "0.2", "Bricks1_2K-JPG_Color.jpg,Bricks1_2K-JPG_NormalGL.jpg,Bricks1_2K-JPG_Roughness.jpg,Bricks1_2K-JPG_AmbientOcclusion.jpg")),
    "\t".join(("Bricks2", "ambientCG", "https://x/b2", "A", "CC0-1.0", "bricks", "0.8", "0.8", "0.8", "Bricks2_2K-JPG_Color.jpg,Bricks2_2K-JPG_NormalGL.jpg,Bricks2_2K-JPG_Roughness.jpg")),
    "\t".join(("Metal9", "ambientCG", "https://x/m9", "A", "CC0-1.0", "metal", "0.4", "0.4", "0.4", "Metal9_2K-JPG_Color.jpg,Metal9_2K-JPG_NormalGL.jpg,Metal9_2K-JPG_Roughness.jpg")),
    "\t".join(("pizza_1", "polyhaven", "https://x/p", "B", "CC0-1.0", "", "0.5", "0.5", "0.5", "pizza_1_diff_2k.jpg")),
]) + "\n"


class PbrMap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = self.tmp.name
        with open(os.path.join(self.lib, "manifest.tsv"), "w") as f:
            f.write(MANIFEST)
        d = os.path.join(self.lib, "ambientcg", "Bricks1")
        os.makedirs(d)
        for o in ("Bricks2", "Metal9"):
            os.makedirs(os.path.join(self.lib, "ambientcg", o))
        for fn in ("Bricks1_2K-JPG_Color.jpg", "Bricks1_2K-JPG_NormalGL.jpg", "Bricks1_2K-JPG_Roughness.jpg", "Bricks1_2K-JPG_AmbientOcclusion.jpg"):
            with open(os.path.join(d, fn), "wb") as f:
                f.write(b"x")

    def tearDown(self):
        self.tmp.cleanup()

    def test_name_category(self):
        self.assertEqual(pbrmap.category("brick/brickwall012a"), "brick")
        self.assertEqual(pbrmap.category("metal/metalfloor005a"), "metal")
        self.assertEqual(pbrmap.category("props/metaldoor001"), "metal")
        self.assertEqual(pbrmap.category("zz/qq", "tile_dark"), "tile")
        self.assertIsNone(pbrmap.category("zz/qq"))

    def test_town_facades_and_roofs_are_placed(self):
        # unplaced names took the nearest colour of ANY category: paving on facades, tiles on roofs
        self.assertEqual(pbrmap.category("building_template/building_template003b"), "plaster")
        self.assertEqual(pbrmap.category("composite/buildingset040a"), "plaster")
        self.assertEqual(pbrmap.category("storefront_template/storefront_template001d"), "plaster")
        self.assertEqual(pbrmap.category("props/tarpaperroof002a"), "roof")
        self.assertEqual(pbrmap.category("metal/milroof004"), "roof")
        self.assertEqual(pbrmap.category("building_template/courtyard_template006e"), "stone")

    def test_shipped_table_keeps_facades_off_paving(self):
        # gm_fork's town (pgc_fork) drew grey blocks; needs no BSP, the table is the contract
        rows = {}
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules", "pbr", "textures.tsv")) as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) > 1 and not c[0].startswith("#"):
                    rows[c[0]] = c[1]
        self.assertNotIn("PavingStones", rows["building_template/building_template003b"])
        self.assertNotIn("Tiles086", rows["props/rubberroof002a"])
        self.assertNotIn("square_tiles", rows["props/tarpaperroof002a"])
        self.assertNotIn("pavement", rows["building_template/courtyard_template006e"])

    def test_nearest_colour_inside_the_category_and_blocked_sets_left_out(self):
        lib = pbrmap.load_library(self.lib)
        self.assertNotIn("pizza_1", lib)
        self.assertEqual(pbrmap.pick(lib, "brick", (0.52, 0.3, 0.2))["id"], "Bricks1")
        self.assertEqual(pbrmap.pick(lib, "brick", (0.9, 0.9, 0.9))["id"], "Bricks2")
        self.assertEqual(pbrmap.pick(lib, "brick", (0.4, 0.4, 0.4))["id"], "Bricks1")

    def test_facade_set_loads_for_a_pin_and_is_never_picked(self):
        toks = pbrmap.PIN_ONLY_WORDS
        self.assertFalse(toks & pbrmap.BLOCK)
        root = os.path.join(self.lib, "ambientcg", "Facade002")
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(self.lib, "manifest.tsv"), "a", encoding="utf-8") as f:
            f.write("\t".join(("Facade002", "ambientCG", "u", "a", "CC0-1.0", "building,facade,brick", "0.52", "0.3", "0.2",
                               "x_Color.jpg,x_NormalGL.jpg,x_Roughness.jpg")) + "\n")
        lib = pbrmap.load_library(self.lib)
        self.assertIn("Facade002", lib)
        for cat in (None, "brick", "concrete", "plaster"):
            e = pbrmap.pick(lib, cat, (0.52, 0.3, 0.2), name="wall/x")
            self.assertNotEqual((e or {}).get("id"), "Facade002")

    def test_flat_black_dev_tile_gets_no_photo(self):
        pbrmap._cache[("auto", pbrmap.library_root())] = pbrmap.load_library(self.lib)
        self.addCleanup(pbrmap._cache.clear)
        self.addCleanup(setattr, pbrmap, "ENABLED", pbrmap.ENABLED)
        pbrmap.ENABLED = True
        self.assertIsNone(pbrmap.choose("ryan_dev/black", (0.04, 0.04, 0.04)))
        self.assertIsNotNone(pbrmap.choose("brick/x", (0.04, 0.04, 0.04)))

    def test_ship_copies_the_maps_and_replacement_names_the_file(self):
        out = os.path.join(self.lib, "out")
        pbrmap._cache.clear()
        d = pbrmap.ship("pbr_Bricks1", out, self.lib)
        self.assertEqual(sorted(os.listdir(d)), ["albedo.jpg", "ao.jpg", "normal.jpg", "roughness.jpg"])
        with self.assertRaises(ValueError):
            pbrmap.ship("pbr_Nope", out, self.lib)
        table = {"pbr_Bricks1": {"kind": "pbr", "source": "ambientCG", "url": "u", "author": "A", "licence": "CC0-1.0"}}
        r = licence.replacement("pbr_Bricks1", (0.5, 0.5, 0.5), table)
        self.assertEqual((r["file"], r["how"]), ("pbr/Bricks1", "table"))

    def test_shared_store_writes_a_set_once_per_tier_and_downsizes(self):
        from PIL import Image
        d = os.path.join(self.lib, "ambientcg", "Bricks1")
        for fn in os.listdir(d):
            Image.new("RGB", (1200, 1200), (120, 80, 60)).save(os.path.join(d, fn), "JPEG")
        store = os.path.join(self.lib, "store")
        pbrmap._cache.clear()
        a = pbrmap.ship_shared("pbr_Bricks1", store, "1k", self.lib)
        self.assertEqual(sorted(os.listdir(a)), ["albedo.webp", "ao.webp", "normal.webp", "roughness.webp"])
        with Image.open(os.path.join(a, "albedo.webp")) as im:
            self.assertEqual(im.size, (1024, 1024))
        stamp = os.path.getmtime(os.path.join(a, "albedo.webp"))
        pbrmap.ship_shared("pbr_Bricks1", store, "1k", self.lib)
        self.assertEqual(os.path.getmtime(os.path.join(a, "albedo.webp")), stamp)
        self.assertEqual((pbrmap.tier_for(0.2), pbrmap.tier_for(0.01)), ("2k", "1k"))


class RoadNames(unittest.TestCase):
    def test_road_names_never_place_in_wood_dirt_or_rock(self):
        for name in ("cs_assault/pavement001", "x/pavement_a", "x/sidewalk02", "x/road_dirty", "x/street_b", "x/asphalt01", "x/pavement_wood"):
            self.assertIn(pbrmap.category(name), ("concrete", "asphalt"), name)

    def test_the_shipped_table_maps_pavement001_to_concrete_pavement(self):
        with open(os.path.join(os.path.dirname(HERE), "rules", "pbr", "textures.tsv"), encoding="utf-8") as f:
            rows = dict(l.split("\t")[:2] for l in f if not l.startswith("#") and "\t" in l)
        self.assertEqual(rows["cs_assault/pavement001"], "pbr_concrete_pavement")

    def test_paving_stones_stay_stone(self):
        self.assertEqual(pbrmap.category("x/pavingstones01"), "stone")

    def test_the_shipped_table_keeps_road_names_off_wood_dirt_and_rock(self):
        import re
        road = re.compile(r"(?<![a-z])(road|street|asphalt|pavement|sidewalk)")
        wrong = re.compile(r"wood|plank|dirt|rock|mud|soil|sand|grass|gravel|bark", re.I)
        with open(os.path.join(os.path.dirname(HERE), "rules", "pbr", "textures.tsv"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or "\t" not in line:
                    continue
                name, generic = line.split("\t")[:2]
                if road.search(name.rsplit("/", 1)[-1]):
                    self.assertIsNone(wrong.search(generic), "%s -> %s" % (name, generic))


class Pins(unittest.TestCase):
    """A Kenney prototype grid is pin-only: never picked by colour, taken by a `pins.tsv` row."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        lib = self.lib = os.path.join(self.tmp.name, "lib")
        rows = [("Concrete1", "ambientCG", "concrete"), ("kenney_prototype_dark_01", "Kenney", "prototype,grid")]
        os.makedirs(lib)
        with open(os.path.join(lib, "manifest.tsv"), "w") as f:
            f.write("#h\n")
            for sid, src, tags in rows:
                files = [sid + s for s in ("_Color.png", "_NormalGL.png", "_Roughness.png")]
                d = os.path.join(lib, src.lower(), sid)
                os.makedirs(d)
                for fn in files:
                    open(os.path.join(d, fn), "wb").close()
                f.write("\t".join((sid, src, "https://x/" + sid, "A", "CC0-1.0", tags, "0.3", "0.3", "0.3", ",".join(files))) + "\n")
        world = os.path.join(self.tmp.name, "maps", "m", "world", "m")
        os.makedirs(world)
        doc = {"licence": {"textures": [{"kind": "generated", "generic": "concrete", "sources": ["dev/dev_measuregeneric01b", "concrete/wall01"]}]},
               "surfaces": [{"material": "dev/dev_measuregeneric01b", "colour": [0.3, 0.3, 0.3]}, {"material": "concrete/wall01", "colour": [0.3, 0.3, 0.3]}]}
        with open(os.path.join(world, "m.json"), "w") as f:
            json.dump(doc, f)
        open(os.path.join(world, "m.coverage.json"), "w").close()
        self.out = os.path.join(self.tmp.name, "pbr")

    def tearDown(self):
        self.tmp.cleanup()

    def _rows(self):
        with open(os.path.join(self.out, "textures.tsv")) as f:
            return dict(l.split("\t")[:2] for l in f if not l.startswith("#"))

    def test_a_kenney_set_is_never_picked_by_colour(self):
        lib = pbrmap.load_library(self.lib)
        self.assertEqual(lib["kenney_prototype_dark_01"]["cats"], set())
        self.assertEqual(pbrmap.pick(lib, "concrete", (0.3, 0.3, 0.3))["id"], "Concrete1")
        self.assertEqual(pbrmap.pick(lib, None, (0.3, 0.3, 0.3))["id"], "Concrete1")

    def test_build_takes_the_pinned_set_and_credits_it(self):
        os.makedirs(self.out)
        with open(os.path.join(self.out, "pins.tsv"), "w") as f:
            f.write("# name\tset\twhy\nDev/Dev_MeasureGeneric01b\tkenney_prototype_dark_01\tgrid\n")
        self.assertEqual(pbrmap.build([os.path.join(self.tmp.name, "maps")], self.lib, self.out), (2, 2))
        rows = self._rows()
        self.assertEqual(rows["dev/dev_measuregeneric01b"], "pbr_kenney_prototype_dark_01")
        self.assertEqual(rows["concrete/wall01"], "pbr_Concrete1")
        with open(os.path.join(self.out, "free_textures.tsv")) as f:
            self.assertIn("pbr_kenney_prototype_dark_01\tpbr\tKenney\thttps://x/kenney_prototype_dark_01\tA\tCC0-1.0\n", f.read())

    def test_a_pin_to_a_missing_set_fails(self):
        with self.assertRaises(ValueError):
            pbrmap.build([os.path.join(self.tmp.name, "maps")], self.lib, self.out, pins={"concrete/wall01": "Nope"})

    def test_the_shipped_pins_name_sets_of_the_shipped_tier(self):
        here = os.path.join(os.path.dirname(HERE), "rules", "pbr")
        pins = pbrmap.load_pins(os.path.join(here, "pins.tsv"))
        self.assertNotIn("dev/valuesand10", pins)    # drawn as its own speckle, never a photo
        with open(os.path.join(here, "textures.tsv"), encoding="utf-8") as f:
            rows = {l.split("\t")[0].lower(): l.split("\t")[1] for l in f if not l.startswith("#") and "\t" in l}
        with open(os.path.join(here, "free_textures.tsv"), encoding="utf-8") as f:
            free = {l.split("\t")[0] for l in f if not l.startswith("#")}
        for name, sid in pins.items():
            self.assertEqual(rows.get(name), pbrmap.GENERIC + sid, name)
            self.assertIn(pbrmap.GENERIC + sid, free)
        with open(os.path.join(here, "textures.tsv"), encoding="utf-8") as f:
            tints = {l.split("\t")[0].lower(): l.rstrip("\n").split("\t")[2] for l in f if not l.startswith("#") and l.count("\t") > 1}
        for name, tint in pbrmap.load_pin_tints(os.path.join(here, "pins.tsv")).items():
            self.assertEqual(tints.get(name), tint, name)

    def test_owner_footage_picks_stay_fixed(self):
        # Seen in play (modern-shootout): red brick as black noise, an office front as night-lit glass,
        # white wall tiles as a checker. Each was the colour match's pick against the decoded original.
        pins = pbrmap.load_pins(os.path.join(os.path.dirname(HERE), "rules", "pbr", "pins.tsv"))
        self.assertEqual({n: pins.get(n) for n in ("de_chateau/brickh", "composite/buildingset047a", "tile/tilewall009b")},
                         {"de_chateau/brickh": "red_bricks_04", "composite/buildingset047a": "Facade006",
                          "tile/tilewall009b": "long_white_tiles"})

    def test_daybreak_walls_are_plain_plaster_and_coursed_stone(self):
        # The roam judge read these as blurry blotches (holed white plaster tiled over a house) and floor slabs.
        pins = pbrmap.load_pins(os.path.join(os.path.dirname(HERE), "rules", "pbr", "pins.tsv"))
        self.assertEqual({n: pins.get(n) for n in ("plaster/plasterwall034a_c17", "stone/stonewall010", "stone/stonewall015")},
                         {"plaster/plasterwall034a_c17": "Plaster005", "stone/stonewall010": "rough_block_wall",
                          "stone/stonewall015": "broken_wall"})

    def test_a_lettered_set_never_stands_in_for_a_wall(self):
        # PaintedMetal017 is a DANGER DO NOT ENTER sign: on hangar's flipped cs_assault/metalwall001
        # faces it read as a mirrored, upside-down decal. A lettered set leaves the library at load.
        d = os.path.join(self.lib, "ambientcg", "PaintedMetal017")
        os.makedirs(d)
        files = ["PaintedMetal017_Color.jpg", "PaintedMetal017_NormalGL.jpg", "PaintedMetal017_Roughness.jpg"]
        for fn in files:
            with open(os.path.join(d, fn), "wb") as f:
                f.write(b"x")
        with open(os.path.join(self.lib, "manifest.tsv"), "a") as f:
            f.write("\t".join(["PaintedMetal017", "ambientCG", "https://x/PaintedMetal017", "A", "CC0-1.0", "",
                               "0.7", "0.6", "0.5", ",".join(files)]) + "\n")
        self.assertNotIn("PaintedMetal017", pbrmap.load_library(self.lib))

    def test_the_shipped_tier_maps_no_name_to_a_lettered_set(self):
        here = os.path.join(os.path.dirname(HERE), "rules", "pbr")
        lettered = {pbrmap.GENERIC + s for s in pbrmap.TEXT_SETS}
        with open(os.path.join(here, "textures.tsv"), encoding="utf-8") as f:
            bad = [l.split("\t")[0] for l in f if not l.startswith("#") and "\t" in l and l.split("\t")[1] in lettered]
        self.assertEqual(bad, [])
        self.assertFalse(set(pbrmap.load_pins(os.path.join(here, "pins.tsv")).values()) & pbrmap.TEXT_SETS)
        self.assertEqual(pbrmap.load_pins(os.path.join(here, "pins.tsv"))["cs_assault/metalwall001"], "MetalPlates009")


if __name__ == "__main__":
    unittest.main()
