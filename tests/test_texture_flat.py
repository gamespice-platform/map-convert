"""texture_flat: flat glb materials gain a texture and box-projected UVs; a second run changes nothing.
Run: python3 -P tests/test_texture_flat.py
"""
import os, struct, sys, tempfile, unittest, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools", "models"))
import texture_flat as tf  # noqa: E402


def make_glb(path):
    """One 2 m wide quad facing +Y, UVs all zero, one plain-colour material."""
    pos = [(0, 0, 0), (2, 0, 0), (2, 0, 2), (0, 0, 2)]
    b = bytearray()
    for p in pos: b += struct.pack("<3f", *p)
    for _ in pos: b += struct.pack("<3f", 0, 1, 0)
    for _ in pos: b += struct.pack("<2f", 0, 0)
    b += struct.pack("<6H", 0, 1, 2, 0, 2, 3)
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
         "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [.5, .5, .5, 1]}}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"},
                       {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC3"},
                       {"bufferView": 2, "componentType": 5126, "count": 4, "type": "VEC2"},
                       {"bufferView": 3, "componentType": 5123, "count": 6, "type": "SCALAR"}],
         "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 48}, {"buffer": 0, "byteOffset": 48, "byteLength": 48},
                         {"buffer": 0, "byteOffset": 96, "byteLength": 32}, {"buffer": 0, "byteOffset": 128, "byteLength": 12}],
         "buffers": [{"byteLength": len(b)}]}
    tf._write(path, j, b)


class T(unittest.TestCase):
    def test_texture_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.glb")
            make_glb(p)
            self.assertEqual(tf.texture_glb(p), 1)
            j, b = tf._read(p)
            self.assertIn("baseColorTexture", j["materials"][0]["pbrMetallicRoughness"])
            self.assertEqual(bytes(b[j["bufferViews"][-1]["byteOffset"]:][:8]), b"\x89PNG\r\n\x1a\n")
            u, v = struct.unpack_from("<2f", b, 96 + 2 * 8)
            self.assertEqual((u, v), (2 / tf.TILE_M, 2 / tf.TILE_M))  # 2 m = 4 repeats, not stretched to 0..1
            before = open(p, "rb").read()
            self.assertEqual(tf.texture_glb(p), 0)
            self.assertEqual(open(p, "rb").read(), before)

    def test_the_noise_does_not_darken_the_colour(self):
        with tempfile.TemporaryDirectory() as d:
            for name, rgb in (("fp_brick", [.21, .04, .02]), ("tr_wood", [.1, .1, .1]), ("sheet_cloth", [.9, .45, .3])):
                p = os.path.join(d, "m.glb")
                make_glb(p)
                j, b = tf._read(p)
                j["materials"][0].update(name=name, pbrMetallicRoughness={"baseColorFactor": rgb + [1]})
                tf._write(p, j, b)
                tf.texture_glb(p)
                j, b = tf._read(p)
                got = j["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"]
                light = tf._light(tf._png(tf.SIZE, 1, tf._kind(name)))
                self.assertTrue(0.4 < light < 0.7, light)
                self.assertAlmostEqual(got[0], min(1.0, rgb[0] / light), 5)
                for a, c in zip(got, rgb):  # a colour too bright to raise fully keeps its hue
                    self.assertAlmostEqual(a / got[0], c / rgb[0], 5)

    def test_uvs_shared_with_a_textured_primitive_stay(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.glb")
            make_glb(p)
            j, b = tf._read(p)
            j["images"] = [{"uri": "Textures/colormap.png"}]
            j["textures"] = [{"source": 0}]
            j["materials"].insert(0, {"name": "colormap", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}})
            prim = j["meshes"][0]["primitives"][0]
            j["meshes"][0]["primitives"] = [dict(prim, material=0), {"attributes": dict(prim["attributes"]), "indices": 3, "material": 1}]
            tf._write(p, j, b)
            self.assertEqual(tf.texture_glb(p), 1)
            j, b = tf._read(p)
            palette, glass = j["meshes"][0]["primitives"]
            self.assertNotEqual(palette["attributes"]["TEXCOORD_0"], glass["attributes"]["TEXCOORD_0"])
            self.assertEqual(struct.unpack_from("<8f", b, 96), (0,) * 8)
            _, at, stride = tf._acc(j, glass["attributes"]["TEXCOORD_0"], 2)
            self.assertEqual(struct.unpack_from("<2f", b, at + 2 * stride), (2 / tf.TILE_M, 2 / tf.TILE_M))

    def test_wood_has_no_grid_and_an_old_grid_is_replaced(self):
        def image(path):
            j, b = tf._read(path)
            ref = j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            view = j["bufferViews"][j["images"][j["textures"][ref]["source"]]["bufferView"]]
            return bytes(b[view["byteOffset"]:][:view["byteLength"]])

        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.glb")
            make_glb(p)
            tf.texture_glb(p)  # nameless: the seamed panel grime, as every stand-in was textured before
            j, b = tf._read(p)
            j["materials"][0]["name"] = "crate_plank"
            tf._write(p, j, b)
            self.assertEqual(tf.texture_glb(p), 1)
            self.assertEqual(image(p), tf._png(tf.SIZE, 1, "wood"))
            before = open(p, "rb").read()
            self.assertEqual(tf.texture_glb(p), 0)
            self.assertEqual(open(p, "rb").read(), before)

    def test_a_brick_face_gets_running_bond_and_a_modelled_brick_does_not(self):
        raw = tf._png(tf.SIZE, 4, "brick")
        n = struct.unpack(">I", raw[33:37])[0]
        px = zlib.decompress(raw[41:41 + n])
        rows = [px[y * 65 + 1:y * 65 + 65] for y in range(64)]
        self.assertTrue(all(sum(rows[y]) < 0.85 * sum(rows[y + 3]) for y in range(0, 64, 8)))  # a bed joint every 6 cm
        joints = [{x for x in range(64) if sum(rows[y][x] for y in range(c * 8 + 1, c * 8 + 8)) < 0.8 * sum(
            rows[y][(x + 9) % 64] for y in range(c * 8 + 1, c * 8 + 8))} for c in range(8)]
        self.assertEqual(joints, [{0, 32}, {16, 48}] * 4)
        self.assertEqual([tf._kind(n) for n in ("fp_brick", "rw_brick", "brick", "brick2")], ["brick", "brick", "stone", "stone"])

    def test_the_grid_is_for_sheet_metal_only(self):
        kinds = {"hvac_duct": "panel", "": "panel", "rock_a": "stone", "br_conc": "stone", "hp_rope": "cloth", "bed_sheet": "cloth",
                 "fender_wale": "wood", "pipe": "soft", "pl_wire": "soft", "sr_board": "soft", "sheetrock": "soft", "brand_new": "soft"}
        self.assertEqual({n: tf._kind(n) for n in kinds}, kinds)

    def test_enamel_and_painted_sheet_stay_clean(self):
        self.assertEqual({tf._kind(n) for n in ("fridge", "cabinet_front", "toilet_china", "locker_door", "tray_white", "skin", "bottle_label", "door_steel")}, {"paint"})
        self.assertEqual({tf._kind(n) for n in ("cabinet_wood", "container_stone", "toilet_seat", "burlap")}, {"wood", "stone", "soft", "cloth"})

        def spread(kind):
            raw = tf._png(tf.SIZE, 1, kind)
            w = struct.unpack(">I", raw[16:20])[0] + 1
            px = sorted(v for i, v in enumerate(zlib.decompress(raw[41:41 + struct.unpack(">I", raw[33:37])[0]])) if i % w)
            return px[len(px) * 95 // 100] - px[len(px) * 5 // 100]
        self.assertTrue(8 < spread("paint") < spread("soft") / 3, (spread("paint"), spread("soft")))

    def test_an_old_grid_takes_its_typed_colour_and_its_kinds_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.glb")
            make_glb(p)
            tf.texture_glb(p)
            j, b = tf._read(p)
            j["materials"][0].update(name="rock_a", extras={"srgb": [0.5, 0.4, 0.3]})
            tf._write(p, j, b)
            _, at, stride = tf._acc(j, j["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"], 2)
            old = struct.unpack_from("<2f", b, at + 2 * stride)
            self.assertEqual(tf.texture_glb(p), 1)
            j, b = tf._read(p)
            light = tf._light(tf._png(tf.SIZE, 1, "stone"))
            got = j["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"]
            self.assertAlmostEqual(got[0], tf._linear(0.5) / light, 5)
            _, at, stride = tf._acc(j, j["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"], 2)
            new = struct.unpack_from("<2f", b, at + 2 * stride)
            self.assertAlmostEqual(new[0], old[0] * tf.TILE_M / tf.TILES["stone"], 5)
            self.assertEqual(tf.texture_glb(p), 0)

    def test_a_webp_textured_material_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.glb")
            make_glb(p)
            j, b = tf._read(p)
            j["materials"][0] = {"name": "crate_plank", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}
            j["images"] = [{"bufferView": 0, "mimeType": "image/webp"}]
            j["textures"] = [{"extensions": {"EXT_texture_webp": {"source": 0}}}]
            tf._write(p, j, b)
            before = open(p, "rb").read()
            self.assertEqual(tf.texture_glb(p), 0)
            self.assertEqual(open(p, "rb").read(), before)


if __name__ == "__main__":
    unittest.main()
