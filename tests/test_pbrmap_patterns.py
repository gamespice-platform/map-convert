"""Colour must not pick a patterned or misread library set, and tool textures get no set at all.
Footage 2026-12-05: cp-lost's concrete walls drew as huge terrazzo, cream walls as an oversized hex mosaic,
harrington's hills as Rock062 (reads as water caustics), and 43 maps' toolsblack backdrops as a ground photo.
Run: python3 -P tests/test_pbrmap_patterns.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from gsbsp import mesh, pbrmap, reader, texturemap  # noqa: E402

SETS = [  # id, tags, colour
    ("Concrete8", "concrete,wall", (0.55, 0.55, 0.52)),
    ("Terrazzo010", "terrazzo,concrete,floor", (0.6, 0.6, 0.58)),
    ("Tiles071", "tiles,hexagon,mosaic", (0.85, 0.83, 0.78)),
    ("Tiles02", "tiles", (0.7, 0.7, 0.7)),
    ("Rock062", "rock", (0.45, 0.47, 0.44)),
    ("Rock01", "rock", (0.3, 0.28, 0.25)),
    ("Rock026", "rock", (0.63, 0.63, 0.62)),
    ("rock_tile_floor_02", "rock,tiles", (0.3, 0.27, 0.23)),
]


class Patterns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        lib = self.tmp.name
        with open(os.path.join(lib, "manifest.tsv"), "w") as f:
            f.write("#h\n")
            for sid, tags, col in SETS:
                files = [sid + s for s in ("_Color.jpg", "_NormalGL.jpg", "_Roughness.jpg")]
                os.makedirs(os.path.join(lib, "ambientcg", sid))
                f.write("\t".join((sid, "ambientCG", "https://x/" + sid, "A", "CC0-1.0", tags) + tuple("%.2f" % c for c in col) + (",".join(files),)) + "\n")
        self.lib = pbrmap.load_library(lib)

    def tearDown(self):
        self.tmp.cleanup()

    def test_terrazzo_only_for_a_terrazzo_name(self):
        self.assertEqual(self.lib["Terrazzo010"]["pattern"], {"terrazzo"})
        self.assertEqual(pbrmap.pick(self.lib, "concrete", (0.6, 0.6, 0.58), name="concrete/computerwall011")["id"], "Concrete8")
        self.assertEqual(pbrmap.pick(self.lib, "concrete", (0.6, 0.6, 0.58), name="concrete/terrazzofloor01")["id"], "Terrazzo010")

    def test_hex_mosaic_only_for_a_hex_name(self):
        self.assertTrue(self.lib["Tiles071"]["pattern"])
        self.assertEqual(pbrmap.pick(self.lib, "tile", (0.85, 0.83, 0.78), name="tile/tilefloor001a")["id"], "Tiles02")
        self.assertEqual(pbrmap.pick(self.lib, "tile", (0.85, 0.83, 0.78), name="tile/hex_mosaic_floor")["id"], "Tiles071")

    def test_rock062_is_never_picked_by_colour(self):
        for name in ("bauer/bauer_stonewall001", "nature/rockfloor_hex_mosaic", None):
            self.assertNotEqual(pbrmap.pick(self.lib, "stone", (0.45, 0.47, 0.44), name=name)["id"], "Rock062")

    def test_a_rock_face_takes_solid_rock_never_a_laid_floor(self):
        for name in ("de_dust/rockwall01", "nature/cliffface001a", "nature/cliff_path01a"):
            self.assertTrue(pbrmap.rock_face(name))
            self.assertEqual(pbrmap.pick(self.lib, "stone", (0.3, 0.27, 0.23), "rock", name)["id"], "Rock026")
        for name in ("cncr04s/rock/stonebricks1", "rock/rock_tile_floor", "props/rocket"):
            self.assertFalse(pbrmap.rock_face(name))

    def test_rock_tint_is_the_original_over_the_set(self):
        self.assertEqual(pbrmap.tint_of((0.315, 0.9, 0.31), (0.63, 0.6, 0.62)), "0.5,1,0.5")

    def test_tool_textures_get_no_set(self):
        self.assertFalse(pbrmap.wants_set("tools/toolsblack"))
        self.assertFalse(pbrmap.wants_set("TOOLS\\TOOLSINVISIBLEDISPLACEMENT"))
        self.assertTrue(pbrmap.wants_set("concrete/computerwall011"))
        pbrmap._cache[("auto", pbrmap.library_root())] = self.lib
        self.addCleanup(pbrmap._cache.clear)
        self.addCleanup(setattr, pbrmap, "ENABLED", pbrmap.ENABLED)
        pbrmap.ENABLED = True
        self.assertIsNone(pbrmap.choose("tools/toolsblack", (0.3, 0.3, 0.3)))
        self.assertIsNotNone(pbrmap.choose("concrete/computerwall011", (0.6, 0.6, 0.58)))


class ShippedTier(unittest.TestCase):
    """The committed tier holds no tool row, no Rock062 and no patterned set for a name without the pattern
    unless `pins.tsv` asks for it."""

    def test_tier_rows(self):
        pins = pbrmap.load_pins()
        bad = []
        with open(os.path.join(ROOT, "rules", "pbr", "textures.tsv")) as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) < 2 or c[0].startswith("#") or c[0] in pins:
                    continue
                name, sid = c[0].lower(), c[1]
                sid = sid[4:] if sid.startswith("pbr_") else sid
                if name.startswith("tools/") or sid in pbrmap.MISREAD or sid.startswith(pbrmap.CUT_OUT):
                    bad.append((name, sid))
                    continue
                toks = pbrmap._tokens(sid)
                need = {pbrmap.PATTERNED[w] for w in toks if w in pbrmap.PATTERNED}
                if not all(w in name for w in need):
                    bad.append((name, sid))
        self.assertEqual(bad, [])


class SetMetres(unittest.TestCase):
    """Every pbr licence row carries the world width of one repeat of its set, so the runtime tiles it at
    the set's real size (footage: stretched brick, oversized tile and terrazzo at the fixed 2 m)."""

    def test_measured_family_and_clamped(self):
        self.assertEqual(pbrmap.set_metres("stone_tile_wall"), 2.0)       # Polyhaven dimensions
        self.assertEqual(pbrmap.set_metres("aerial_ground_rock"), 8.0)    # 20 m, clamped
        self.assertEqual(pbrmap.set_metres("Terrazzo010"), 0.75)           # ambientCG family
        self.assertEqual(pbrmap.set_metres("Bricks113A"), 1.5)
        self.assertEqual(pbrmap.set_metres("Fabric086"), 0.5)
        self.assertEqual(pbrmap.set_metres("Zz9"), pbrmap.DEFAULT_METRES)

    def test_every_shipped_polyhaven_set_is_measured(self):
        pbrmap.set_metres("x")
        missing = []
        with open(os.path.join(ROOT, "rules", "pbr", "free_textures.tsv")) as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) > 2 and c[2] == "polyhaven" and c[0][4:] not in pbrmap._metres:
                    missing.append(c[0])
        self.assertEqual(missing, [])

    def test_licence_rows_carry_metres(self):
        from gsbsp import licence
        table = {"pbr_Terrazzo010": {"kind": "pbr", "source": "ambientCG", "url": "u", "author": "A", "licence": "CC0-1.0"}}
        r = licence.replacement("pbr_Terrazzo010", (0.5, 0.5, 0.5), table)
        self.assertEqual((r["file"], r["metres"]), ("pbr/Terrazzo010", 0.75))


class ToolFaces(unittest.TestCase):
    def test_texturemap_rows(self):
        tm = texturemap.load()
        self.assertEqual(tm.lookup("TOOLS/TOOLSINVISIBLEDISPLACEMENT")[0], "invisible")
        self.assertEqual(tm.lookup("TOOLS/TOOLSPLAYERCLIP")[0], "invisible")
        self.assertEqual(tm.lookup("TOOLS/TOOLSBLACK")[0], "flat")

    def test_only_a_tool_displacement_is_a_hidden_collider(self):
        hit = ("invisible",)
        disp, brush = [0] * 7, [0] * 7
        disp[6], brush[6] = 3, -1
        self.assertTrue(mesh._hidden_collider("tools/toolsinvisibledisplacement", disp, hit))
        self.assertFalse(mesh._hidden_collider("tools/toolsinvisible", brush, hit))
        self.assertFalse(mesh._hidden_collider("tools/toolsinvisibledisplacement", disp, ("flat",)))
        self.assertFalse(mesh._hidden_collider("glass/invisible_thing", disp, hit))

    HORIZON = "/home/gamedev/projects/mapsrc/incoming/gb/69843/x/_7096-.zip.d/cp_orange_horizon/cp_orange_horizon.bsp"

    @unittest.skipUnless(os.path.exists(HORIZON), "cp_orange_horizon.bsp not on this box")
    def test_horizon_invisible_terrain_collides_but_is_hidden(self):
        # 34% of cp-orange-horizon's drawn area was white tiles: toolsinvisibledisplacement given a photo set.
        m = mesh.build(reader.Bsp(self.HORIZON).load())
        tools = [s for s in m.surfaces if s.material.lower().startswith("tools/toolsinvisible")]
        self.assertTrue(tools)
        for s in tools:
            self.assertTrue(s.displacement and s.hidden, s.material)
        # A displacement Source flags no-physics stays non-colliding; the rest are the walkable terrain.
        self.assertGreater(sum(s.collide for s in tools), len(tools) // 2)
        with tempfile.TemporaryDirectory() as d:
            mesh.write(m, os.path.join(d, "w"), credit={"author": "a"}, name="w")
            _doc, back = mesh.read(os.path.join(d, "w"))
        self.assertEqual(sum(s.hidden for s in back.surfaces), len(tools))


if __name__ == "__main__":
    unittest.main()
