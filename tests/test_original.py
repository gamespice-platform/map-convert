"""`bsp.py original`: a map with its own textures, on synthetic data (no Valve or map file needed)."""
import io
import json
import os
import random
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gsbsp import mesh, original, reader, vpk, vtf  # noqa: E402
import synth  # noqa: E402
from test_vpk import build as vpk_file, vtf_rgba  # noqa: E402

MATS = ("TOOLS/TOOLSNODRAW", "own/wall", "maps/m/own/patched_1_2_3", "game/floor", "own/water", "game/gone")
VMT = b'"LightmappedGeneric"\n{\n"$basetexture" "%s"\n%s}\n'


def pak(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


def png_info(data):
    w, h, depth, kind = struct.unpack(">IIBB", data[16:26])
    at = data.index(b"IDAT")
    n = struct.unpack(">I", data[at - 4:at])[0]
    return w, h, kind, zlib.decompress(data[at + 4:at + 4 + n])


class Decoders(unittest.TestCase):
    def test_numpy_equals_the_plain_decoder(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("no numpy")
        rnd = random.Random(7)
        for fmt, (name, _n) in vtf.FORMATS.items():
            for w, h in ((8, 8), (16, 4), (2, 2), (6, 10)):
                raw = bytes(rnd.randrange(256) for _ in range(vtf._size(fmt, w, h)))
                want = bytes(v for c in vtf.decode(fmt, w, h, raw) for v in c)
                got = vtf._decode_np(np, fmt, w, h, raw)
                if got is not None:
                    self.assertEqual(got, want, "%s %dx%d" % (name, w, h))

    def test_packed_formats(self):
        self.assertEqual(vtf.decode(17, 1, 1, struct.pack("<H", 31 << 11)), [(255, 0, 0, 255)])
        self.assertEqual(vtf.decode(19, 1, 1, struct.pack("<H", 0x8F00)), [(255, 0, 0, 136)])
        self.assertEqual(vtf.decode(21, 1, 1, struct.pack("<H", 1 << 15 | 31)), [(0, 0, 255, 255)])

    def test_png_drops_a_shine_mask(self):
        w, h, rgba = vtf.read_bytes(vtf_rgba(4, 4), 0)
        self.assertEqual(png_info(vtf.png_bytes(w, h, rgba, alpha=False))[:3], (4, 4, 2))
        self.assertEqual(png_info(vtf.png_bytes(w, h, rgba))[3][1:5], bytes((200, 40, 40, 255)))


class Original(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name
        self.pak = {"materials/own/wall.vmt": VMT % (b"own/wall", b'"$alphatest" "1"\n'), "materials/own/wall.vtf": vtf_rgba(),
                    "materials/maps/m/own/patched_1_2_3.vmt": b'patch\n{\ninclude "materials/own/base.vmt"\ninsert\n{\n"$envmap" "x"\n}\n}\n',
                    "materials/own/base.vmt": VMT % (b"own/wall", b""), "materials/own/water.vmt": b'"Water"\n{\n"$fogcolor" "{1 2 3}"\n}\n'}
        for game, files in (("hl2", {"materials/other/x.vmt": b"x{}"}),
                            ("tf", {"materials/game/floor.vmt": VMT % (b"game/floor", b""), "materials/game/floor.vtf": vtf_rgba(8, 8),
                                    "materials/game/gone.vmt": VMT % (b"game/gone", b"")})):
            os.makedirs(os.path.join(self.dir, "base", "app", game))
            with open(os.path.join(self.dir, "base", "app", game, game + "_dir.vpk"), "wb") as f:
                f.write(vpk_file(files, False)[0])
        self.data = synth.build(materials=MATS, faces=True, extra_lumps={40: pak(self.pak)}, entities=[
            {"classname": "worldspawn"}, {"classname": "prop_dynamic", "model": "models/none.mdl", "origin": "8 8 8", "angles": "0 90 0"}])

    def convert(self, sub="out", **kw):
        out = os.path.join(self.dir, sub, "m")
        return original.build(reader.Bsp("m.bsp", data=self.data).load(), out, game=vpk.BaseGame(os.path.join(self.dir, "base")), **kw), out

    def test_textures_come_from_the_map_and_the_game(self):
        doc, out = self.convert()
        o, by = doc["original"], {s["material"]: s for s in doc["surfaces"]}
        self.assertEqual(o["game"], "tf")
        wall = by["own/wall"]
        self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(out), wall["orig"])))
        self.assertTrue(wall["alpha_test"])
        self.assertIn("orig", by["game/floor"])
        self.assertEqual(o["missing_textures"], {"game/gone": "no texture file game/gone.vtf"})
        self.assertNotIn("orig", by["game/gone"])
        self.assertIn("colour", by["game/gone"])                # a viewer paints a missing texture in the original's average colour
        self.assertEqual(list(o["no_texture"]), ["own/water"])
        self.assertEqual(o["textured"], 3)                      # wall, the patched copy of it, the game's floor
        self.assertEqual(o["triangles"]["total"], sum(s["index_count"] // 3 for s in doc["surfaces"] if not s["material"].startswith("tools/")))
        with open(out + ".json") as f:
            self.assertEqual(json.load(f)["original"], json.loads(json.dumps(o)))

    def test_a_model_that_is_nowhere_keeps_its_place(self):
        doc, _ = self.convert()
        self.assertEqual(list(doc["original"]["missing_models"]), ["models/none.mdl"])
        self.assertEqual([p["model"] for p in doc["props"]], ["models/none.mdl"])
        self.assertNotIn("stand_in", doc["props"][0])
        self.assertEqual((doc["original"]["placements"], doc["original"]["placements_drawn"]), (1, 0))

    def test_a_run_time_texture_is_no_gap(self):
        self.pak["materials/own/wall.vmt"] = VMT % (b"_rt_Camera", b"")
        self.data = synth.build(materials=MATS, faces=True, extra_lumps={40: pak(self.pak)}, entities=[{"classname": "worldspawn"}])
        o = self.convert()[0]["original"]
        self.assertIn("own/wall", o["no_texture"])
        self.assertNotIn("own/wall", o["missing_textures"])

    def test_names_with_backslashes_and_double_slashes(self):
        pakked = {k.replace("/", "\\"): v for k, v in self.pak.items()}
        pakked["materials\\own\\wall.vmt"] = VMT % (b"own//wall.vtf", b"")
        pakked["materials//own/water.vmt"] = pakked.pop("materials\\own\\water.vmt")
        self.data = synth.build(materials=("own/wall.vmt",) + MATS[2:], faces=True, extra_lumps={40: pak(pakked)}, entities=[{"classname": "worldspawn"}])
        o = self.convert()[0]["original"]
        self.assertEqual(list(o["missing_textures"]), ["game/gone"])
        self.assertEqual(o["textured"], 3)

    def test_the_cache_is_shared_and_gives_the_same_files(self):
        cache = os.path.join(self.dir, "cache")
        a, pa = self.convert("a", cache=cache)
        b, pb = self.convert("b", cache=cache)
        name = a["surfaces"][0]["orig"] if "orig" in a["surfaces"][0] else next(s["orig"] for s in a["surfaces"] if "orig" in s)
        files = [open(os.path.join(os.path.dirname(p), name), "rb") for p in (pa, pb)]
        self.assertEqual(files[0].read(), files[1].read())
        for f in files:
            f.close()

    def test_refuses_a_git_checkout(self):
        os.makedirs(os.path.join(self.dir, "repo", ".git"))
        with self.assertRaises(ValueError):
            self.convert("repo/x")


class Games(unittest.TestCase):
    def test_game_of(self):
        self.assertEqual(vpk.game_of("/x/232330/cstrike/cstrike_pak_dir.vpk"), "cstrike")
        self.assertEqual(vpk.game_of("/x/4020/sourceengine/content_hl2_dir.vpk"), "hl2")

    def test_a_map_reads_the_stock_colour_of_its_own_game(self):
        """tf and hl2 both ship game/floor: whichever archive sorted first coloured every map. dod has no floor: it draws HL2's."""
        def flat(rgb):
            head = vtf_rgba(4, 4)
            return head[:80] + bytes(rgb + (255,)) * ((len(head) - 80) // 4)
        floor = VMT % (b"game/floor", b"")
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for app, game, rgb, only in (("1", "tf", (200, 160, 120), "barn"), ("2", "hl2", (100, 100, 100), "pipe"), ("3", "dod", None, "sand")):
            os.makedirs(os.path.join(t.name, app, game))
            with open(os.path.join(t.name, app, game, game + "_dir.vpk"), "wb") as f:
                files = {"materials/game/floor.vmt": floor, "materials/game/floor.vtf": flat(rgb)} if rgb else {}
                f.write(vpk_file(dict(files, **{"materials/game/%s.vmt" % only: b"x{}"}), False)[0])

        def colour(other, packed=None):
            b = reader.Bsp("m.bsp", data=synth.build(materials=("game/floor", other, "game/floor"), faces=True,
                                                     extra_lumps={40: pak(packed or {})})).load()
            with mock.patch.dict(os.environ, GS_BASEGAME=t.name):
                got = {s.material: s for s in mesh.build(b, lighting=False).surfaces}
            return [round(c * 255) for c in got["game/floor"].colour[:3]]
        self.assertEqual(colour("game/barn"), [200, 160, 120])
        self.assertEqual(colour("game/pipe"), [100, 100, 100])      # also after a tf map: a view changes nothing shared
        self.assertEqual(colour("game/sand"), [100, 100, 100])
        self.assertEqual(colour("game/barn", {"materials/game/barn.vmt": b"x{}"}), [100, 100, 100])   # packed says nothing
        self.assertEqual(colour("tools/barn"), [100, 100, 100])


if __name__ == "__main__":
    unittest.main()
