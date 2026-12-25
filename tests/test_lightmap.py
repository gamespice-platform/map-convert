"""The lightmap reader: RGBE decode, RGB9E5 packing, placement, UV2 on a face (no map needed)."""
import gzip
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gsbsp import environment, lightmap, mesh, reader
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import synth  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import check_exposure  # noqa: E402


def unpack(v):
    v = int(v)
    e = (v >> 27) - 15 - 9
    return [((v >> s) & 511) * 2.0 ** e for s in (0, 9, 18)]


class FakeBsp:
    """One 3x2 face, lit: texel (x, y) holds mantissa 10*x+y and exponent 1, base sample only."""

    def __init__(self, flags=0):
        raw = bytearray()
        for y in range(2):
            for x in range(3):
                raw += bytes((10 * x + y, 10 * x + y, 10 * x + y, 1))
        self.light = bytes(raw)
        self.texinfo = [(1, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, flags, 0)]
        self.faces = [(0, 0, 0, 0, 4, 0, -1, 0, bytes((0, 255, 255, 255)), 0, 1.0, 0, 0, 2, 1, 0, 0, 0, 0)]

    def _lump(self, i):
        return self.light if i == 8 else b""


class LightmapTest(unittest.TestCase):
    def test_rgb9e5_round_trip(self):
        for v in (0.0, 0.001, 0.5, 1.0, 3.7, 250.0):
            got = unpack(lightmap.rgb9e5(np.array([[v, v * 0.5, 0.0]]))[0])
            self.assertAlmostEqual(got[0], v, delta=max(v / 256, 1e-4))
            self.assertAlmostEqual(got[1], v * 0.5, delta=max(v / 256, 1e-4))

    def test_decode_is_mantissa_times_exponent_over_255(self):
        b = FakeBsp()
        lx = lightmap.luxels(b, b.faces[0], (b.light, b.faces))
        self.assertEqual(lx.shape, (2, 3, 3))
        self.assertAlmostEqual(lx[1, 2, 0], 21 * 2 / 255.0)

    def test_nolight_face_has_no_luxels(self):
        b = FakeBsp(flags=lightmap.SURF_NOLIGHT)
        self.assertIsNone(lightmap.luxels(b, b.faces[0], (b.light, b.faces)))

    def test_uv2_hits_texel_centres_and_clamps(self):
        b = FakeBsp()
        a = lightmap.pack(b, b.faces)
        f, ti = b.faces[0], b.texinfo[0]
        page, (u, v) = lightmap.uv2(a, f, ti, (0, 0, 0))
        px, py = a.place[id(f)][1:]
        self.assertEqual(page, 0)
        self.assertAlmostEqual(u * lightmap.PAGE, px + 0.5)
        self.assertAlmostEqual(v * a.heights[0], py + 0.5)
        _, (u2, _v2) = lightmap.uv2(a, f, ti, (99, 0, 0))
        self.assertAlmostEqual(u2 * lightmap.PAGE, px + 2.5)
        texel = unpack(a.pages[0][py + 1, px + 2])[0]
        self.assertAlmostEqual(texel, 21 * 2 / 255.0, delta=0.001)

    def test_unlit_face_reads_white_patch(self):
        b = FakeBsp()
        a = lightmap.pack(b, b.faces)
        other = (0,) * 9 + (-1,) + (0,) * 9
        page, (u, v) = lightmap.uv2(a, other, b.texinfo[0], (5, 5, 5))
        self.assertEqual(unpack(a.pages[0][int(v * a.heights[0]), int(u * lightmap.PAGE)]), [1.0, 1.0, 1.0])

    def test_bake_that_lit_next_to_nothing_is_empty(self):
        floor = np.full(1000, 0.0004)
        self.assertTrue(lightmap.is_empty(floor))
        lamps = floor.copy()
        lamps[:24] = 1.0
        self.assertTrue(lightmap.is_empty(lamps))
        lamps[:470] = 1.0
        self.assertFalse(lightmap.is_empty(lamps))

    def test_burnt_bake_is_capped_with_hue_kept(self):
        bsp = FakeBsp()
        bsp.light = bytes((200, 100, 50, 4)) * 6    # 12.5, 6.2, 3.1 linear: far beyond the engine's range
        atlas = lightmap.pack(bsp, bsp.faces)
        self.assertEqual(atlas.burnt, 1.0)
        page, x, y = atlas.place[id(bsp.faces[0])]
        got = unpack(atlas.pages[page][y, x])
        self.assertAlmostEqual(got[0], 1.0, delta=0.01)
        self.assertAlmostEqual(got[1], 0.5, delta=0.01)

    def test_ordinary_bake_is_untouched(self):
        bsp = FakeBsp()
        bsp.light = bytes((200, 100, 50, 1)) * 6    # 1.57 at the brightest: bright but in range
        atlas = lightmap.pack(bsp, bsp.faces)
        self.assertEqual(atlas.burnt, 0.0)
        page, x, y = atlas.place[id(bsp.faces[0])]
        self.assertAlmostEqual(unpack(atlas.pages[page][y, x])[0], 200 * 2 / 255, delta=0.02)

    def scale_of(self, *texels):
        """The exposure of a bake whose six texels hold these mantissas at exponent 0."""
        bsp = FakeBsp()
        bsp.light = b"".join(bytes((t, t, t, 0)) for t in texels)
        return lightmap.pack(bsp, bsp.faces).scale

    def test_dim_bake_is_exposed_up(self):
        # mostly black with a little light at 0.078: a bake that sits under the renderer's floor
        self.assertAlmostEqual(self.scale_of(2, 2, 2, 2, 20, 20), 0.7 / (20 / 255), delta=0.05)

    def test_evenly_lit_dim_bake_stops_at_the_ordinary_median(self):
        # median 0.086, peak 0.16 (surf_2heaven_b1): the peak alone asks for 4.4
        got = self.scale_of(20, 22, 22, 22, 41, 41)
        self.assertAlmostEqual(got, lightmap.DIM_MEDIAN / (22 / 255), delta=0.01)
        self.assertEqual(self.scale_of(60, 60, 60, 60, 60, 60), 1.0)    # never dimmed

    def test_ordinary_bake_keeps_scale_one(self):
        bsp = FakeBsp()
        bsp.light = bytes((200, 100, 50, 1)) * 6
        self.assertEqual(lightmap.pack(bsp, bsp.faces).scale, 1.0)

    def test_unlit_compile_drops_bake_and_ambient(self):
        bsp = FakeBsp()
        bsp.light = bytes((204, 204, 204, 256 - 11)) * 6    # vrad's floor with no light entity: 0.0004 everywhere
        self.assertIsNone(lightmap.pack(bsp, bsp.faces))
        bsp.leafs = [(0, 0, 0, 0, 0, 0, 10, 10, 10)]
        bsp._lump = lambda i: bytes((1, 1, 1, 256 - 12)) * 6 if i == lightmap.LUMP_AMBIENT else bsp.light if i == 8 else b""    # 0.0002, as whitehouse
        self.assertEqual(lightmap.ambient(bsp, 1.0, 0.0), [])
        bsp._lump = lambda i: bytes((100, 100, 100, 256 - 8)) * 6 if i == lightmap.LUMP_AMBIENT else bsp.light if i == 8 else b""
        self.assertEqual(len(lightmap.ambient(bsp, 1.0, 0.0)), 1)

    def test_map_with_no_lighting_lump_is_fullbright(self):
        bsp = reader.Bsp("t", data=synth.build(faces=True, materials=("brick/brickwall001",))).load()
        m = mesh.build(bsp)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        doc = mesh.write(m, os.path.join(d, "w"))
        with gzip.open(os.path.join(d, "w.bin")) as f:
            blob = f.read()
        page = doc["lightmap"]["pages"][0]
        img = np.frombuffer(blob, "<u4", page["width"] * page["height"], page["offset"]).reshape(page["height"], page["width"])
        self.assertTrue(doc["lightmap"]["fullbright"])
        self.assertEqual(doc["lightmap"]["scale"], 1.0)
        for s in doc["surfaces"]:
            self.assertEqual(s["lightmap_page"], 0)
            uv = np.frombuffer(blob, "<f4", 2 * s["vertex_count"], s["uv2_offset"]).reshape(-1, 2)
            for u, v in uv:
                self.assertEqual(unpack(img[int(v * page["height"]), int(u * page["width"])]), [1.0, 1.0, 1.0])
        self.assertEqual(doc["lightmap"]["ambient"]["count"], 1)
        self.assertEqual(struct.unpack_from("<18f", blob, doc["lightmap"]["ambient"]["offset"] + 12), (1.0,) * 18)

    def test_empty_bake_is_not_fullbright(self):
        bsp = FakeBsp()
        bsp.light = bytes((204, 204, 204, 256 - 11)) * 6
        self.assertFalse(lightmap.fullbright(bsp))
        self.assertIsNone(lightmap.pack(bsp, bsp.faces))

    def test_unlit_map_keeps_no_horizontal_sun(self):
        ents = [{"classname": "worldspawn", "skyname": "sky_day01"}, {"classname": "light_environment", "pitch": "0", "_light": "255 255 255 200"}]
        sun = environment.environment(reader.Bsp("t", data=synth.build(entities=ents)).load())["sun"]
        self.assertEqual((sun["pitch"], sun["pitch_src"]), (-50.0, 0.0))
        lit = reader.Bsp("t", data=synth.build(entities=ents, extra_lumps={8: bytes(4)})).load()
        self.assertEqual(environment.environment(lit)["sun"]["pitch"], 0.0)

    def styled(self, style, entities=()):
        """A face lit by style 0 (mantissa 50) and `style` (mantissa 100), exponent 0."""
        bsp = FakeBsp()
        bsp.light = bytes((50, 50, 50, 0)) * 6 + bytes((100, 100, 100, 0)) * 6
        f = list(bsp.faces[0])
        f[8] = bytes((0, style, 255, 255))
        bsp.faces = [tuple(f)]
        bsp.entities = list(entities)
        atlas = lightmap.pack(bsp, bsp.faces)
        page, x, y = atlas.place[id(bsp.faces[0])]
        return unpack(atlas.pages[page][y, x])[0] * 255

    def test_light_styles_are_summed_at_their_starting_level(self):
        self.assertAlmostEqual(self.styled(9), 50 + 100 * lightmap.pattern_level("aaaaaaaazzzzzzzz"), delta=1)
        self.assertAlmostEqual(self.styled(20), 150, delta=1)
        named = {"classname": "light", "targetname": "lamp", "style": "32"}
        self.assertAlmostEqual(self.styled(32, [named]), 150, delta=1)
        self.assertAlmostEqual(self.styled(32, [dict(named, spawnflags="1")]), 50, delta=1)
        self.assertAlmostEqual(self.styled(32, [dict(named, spawnflags="1"), dict(named)]), 150, delta=1)

    def test_face_lit_only_by_a_style_is_not_unlit(self):
        bsp = FakeBsp()
        f = list(bsp.faces[0])
        f[8] = bytes((5, 255, 255, 255))
        bsp.faces = [tuple(f)]
        self.assertIsNotNone(lightmap.luxels(bsp, bsp.faces[0], (bsp.light, bsp.faces), lightmap.style_levels([])))

    def test_pattern_level(self):
        self.assertEqual(lightmap.pattern_level("m"), 1.0)
        self.assertEqual(lightmap.pattern_level("az"), 25 / 24)


class StaleExposureTest(unittest.TestCase):
    """tools/check_exposure.py reads a written world and says when the current rules would expose it differently."""

    def write(self, peak, scale):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        page = np.zeros((16, 16), dtype=np.uint32)
        page[8:, 8:] = lightmap.rgb9e5(np.full((8, 8, 3), peak))
        uv2 = np.array([[8, 8], [16, 8], [16, 16], [8, 16]], dtype="<f4") / 16
        index = np.array([0, 1, 2, 0, 2, 3], dtype="<u4")
        blob = page.astype("<u4").tobytes() + uv2.tobytes() + index.tobytes()
        with gzip.open(os.path.join(d, "w.bin"), "wb") as f:
            f.write(blob)
        path = os.path.join(d, "w.json")
        surface = {"lightmap_page": 0, "uv2_offset": 1024, "vertex_count": 4, "index_offset": 1056, "index_count": 6}
        with open(path, "w") as f:
            json.dump({"bin": {"file": "w.bin"}, "surfaces": [surface], "lightmap": {"scale": scale, "pages": [
                {"offset": 0, "width": 16, "height": 16}]}}, f)
        return path

    def test_lightless_bake_still_stored_is_stale(self):
        self.assertIn("drops", check_exposure.stale(self.write(0.0004, 1.0)))

    def test_dim_bake_without_its_exposure_is_stale(self):
        self.assertIn("gives 2.0", check_exposure.stale(self.write(0.08, 1.0)))
        self.assertIsNone(check_exposure.stale(self.write(0.08, 2.05)))

    def test_world_of_an_unlit_map_stored_with_no_lightmap_is_stale(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "w.json")
        for sha, lumps in (("a", {}), ("b", {8: bytes(4)})):
            os.mkdir(os.path.join(d, sha))
            with open(os.path.join(d, sha, "source.bsp"), "wb") as f:
                f.write(synth.build(extra_lumps=lumps))
            with open(path, "w") as f:
                json.dump({"bin": {"file": "w.bin"}, "source": {"sha256": sha}}, f)
            self.assertEqual("fullbright" in (check_exposure.unlit(path, d) or ""), sha == "a")

    def test_ordinary_bake_is_not_stale(self):
        self.assertIsNone(check_exposure.stale(self.write(0.8, 1.0)))

    def test_burnt_bake_stored_uncapped_is_stale(self):
        self.assertIn("uncapped", check_exposure.stale(self.write(8.0, 1.0)))


if __name__ == "__main__":
    unittest.main()
