"""Fixed copies of library models that draw wrong as they are (gsbsp/modelfix.py).
Run: python3 -P tests/test_modelfix.py
"""

import importlib.util
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from gsbsp import modelfix  # noqa: E402

os.environ["GS_MODEL_FETCH"] = "0"


def texture_flat_png(seed=1):
    spec = importlib.util.spec_from_file_location("texture_flat", os.path.join(ROOT, "tools", "models", "texture_flat.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._png(64, seed)


def glb(png=None):
    """One triangle 2 long on x, 0.44 high, textured with `png` when given."""
    pos = struct.pack("<9f", -1.0, 0.0, -0.22, 1.0, 0.0, 0.22, 1.0, 0.44, 0.0)
    uv = struct.pack("<6f", 0, 0, 4, 0, 4, 4)
    binary = bytearray(pos + uv)
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
           "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1.0]}}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [-1, 0, -0.22], "max": [1, 0.44, 0.22]},
                         {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC2"}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 36}, {"buffer": 0, "byteOffset": 36, "byteLength": 24}],
           "buffers": [{"byteLength": len(binary)}]}
    if png:
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(png)})
        binary += png
        doc["images"] = [{"bufferView": 2, "mimeType": "image/png"}]
        doc["textures"] = [{"source": 0}]
        doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
    return modelfix._glb(doc, binary)


class Fixed(unittest.TestCase):
    def fixed(self, name, data):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        rel = "%s/%s.glb" % (name, name)
        os.makedirs(os.path.join(d.name, name))
        with open(os.path.join(d.name, rel), "wb") as f:
            f.write(data)
        out = modelfix.fixed_glb(os.path.join(d.name, rel), d.name, rel)
        return rel, out, modelfix._read(os.path.join(d.name, out))

    def test_a_truss_is_braced_on_four_sides(self):
        _rel, out, (doc, _b) = self.fixed("dm_truss", glb())
        self.assertEqual(out, "dm_truss/dm_truss_4f.glb")
        self.assertEqual(len(doc["nodes"]), 2)
        self.assertEqual(doc["scenes"][0]["nodes"], [0, 1])
        self.assertEqual(doc["nodes"][1]["translation"], [0.0, 0.22, -0.22])
        self.assertLess(doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][0], 0.3)

    def test_a_truss_with_its_colour_already_linear_is_not_darkened(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.glb")
            with open(src, "wb") as f:
                f.write(glb())
            doc, binary = modelfix._read(src)
        doc["materials"][0]["extras"] = {"srgb": [0.7, 0.7, 0.7]}
        _rel, _out, (doc, _b) = self.fixed("dm_truss", modelfix._glb(doc, binary))
        self.assertEqual(doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][0], 0.5)

    def test_the_ivy_curtain_gets_mottled_leaves_even_without_uvs(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        src = os.path.join(d.name, "in.glb")
        with open(src, "wb") as f:
            f.write(glb())
        doc, binary = modelfix._read(src)
        prim = doc["meshes"][0]["primitives"][0]
        del prim["attributes"]["TEXCOORD_0"]
        prim["attributes"]["NORMAL"] = 0
        rel, out, (doc, binary) = self.fixed("dm_ivy_curtain", modelfix._glb(doc, binary))
        self.assertEqual(out, "dm_ivy_curtain/dm_ivy_curtain_lv.glb")
        pbr = doc["materials"][0]["pbrMetallicRoughness"]
        self.assertIn("baseColorTexture", pbr)
        self.assertEqual(pbr["baseColorFactor"][0], 1.0)  # 0.5 raised by what the noise takes away, clipped
        acc = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"]]
        view = doc["bufferViews"][acc["bufferView"]]
        uv = struct.unpack_from("<6f", binary, view["byteOffset"])
        self.assertGreater(max(uv) - min(uv), 0.5)

    def test_broken_masonry_gets_real_concrete_and_dark_rebar(self):
        # an old glb's factors are the typed colours; a rebuilt one's are linear, its typed colours in `srgb`
        for stem, rebuilt in [(s, r) for s in modelfix.MASONRY for r in (False, True)]:
            with tempfile.TemporaryDirectory() as d:
                folder = os.path.join(d, "pbr-library", modelfix.MASONRY_SET, "1k")
                store, rel = os.path.join(d, "model-library"), "dotmap/%s/%s.glb" % (stem, stem)
                os.makedirs(folder)
                os.makedirs(os.path.join(store, os.path.dirname(rel)))
                for slot in ("albedo", "normal"):
                    with open(os.path.join(folder, slot + ".webp"), "wb") as f:
                        f.write(slot.encode())
                src = os.path.join(store, rel)
                with open(src, "wb") as f:
                    f.write(glb(texture_flat_png()))
                doc, binary = modelfix._read(src)
                conc = doc["materials"][0]
                conc["name"] = "cw_conc"
                conc["pbrMetallicRoughness"]["baseColorFactor"] = [0.6, 0.59, 0.56, 1.0]
                doc["materials"].append({"name": "cw_rebar", "pbrMetallicRoughness": {"baseColorFactor": [0.35, 0.22, 0.14, 1.0]}})
                for m in doc["materials"] if rebuilt else ():
                    c = m["pbrMetallicRoughness"]["baseColorFactor"]
                    m["extras"] = {"srgb": c[:3]}
                    c[:3] = [modelfix._linear(v) for v in c[:3]]
                with open(src, "wb") as f:
                    f.write(modelfix._glb(doc, binary))
                with mock.patch.dict(os.environ):
                    os.environ.pop("GS_PBR_STORE", None)
                    out = modelfix.fixed_glb(src, store, rel)
                self.assertEqual(out, rel[:-4] + "_cr.glb")
                doc, binary = modelfix._read(os.path.join(store, out))
                conc, rebar = doc["materials"]
                tex = doc["textures"][conc["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
                view = doc["bufferViews"][doc["images"][tex["extensions"]["EXT_texture_webp"]["source"]]["bufferView"]]
                self.assertEqual(bytes(binary[view["byteOffset"]:view["byteOffset"] + view["byteLength"]]), b"albedo")
                self.assertIn("normalTexture", conc)
                self.assertAlmostEqual(rebar["pbrMetallicRoughness"]["baseColorFactor"][0], 0.1005, 3)  # rust, not orange
                self.assertAlmostEqual(conc["pbrMetallicRoughness"]["baseColorFactor"][0], 0.7008, 3)

    def test_a_rock_loses_its_seams_and_nothing_else_does(self):
        _rel, out, (doc, binary) = self.fixed("dm_rockcliff1", glb(texture_flat_png()))
        self.assertEqual(out, "dm_rockcliff1/dm_rockcliff1_ns.glb")
        at = doc["bufferViews"][doc["images"][0]["bufferView"]]
        png = bytes(binary[at["byteOffset"]:at["byteOffset"] + at["byteLength"]])
        self.assertFalse(modelfix._seamed(png))
        self.assertEqual(struct.unpack(">II", png[16:24]), (256, 256))
        self.assertEqual(struct.unpack_from("<2f", binary, 36 + 8), (1.0, 0.0))
        for name, data in (("dm_crate", glb(texture_flat_png())), ("dm_rocket", glb(texture_flat_png())),
                           ("dm_rockcliff2", glb(modelfix.seamless_noise(64)))):
            rel, out, _ = self.fixed(name, data)
            self.assertEqual(out, rel)


@unittest.skipUnless(importlib.util.find_spec("PIL"), "needs Pillow to compose the alpha map")
class Leaves(unittest.TestCase):
    def test_a_leaf_albedo_gets_its_alpha(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as lib, tempfile.TemporaryDirectory() as store:
            os.makedirs(os.path.join(lib, "textures"))
            Image.new("RGB", (8, 8), (40, 90, 30)).save(os.path.join(lib, "textures", "fern_diff_1k.jpg"))
            Image.new("L", (8, 8), 0).save(os.path.join(lib, "textures", "fern_alpha_1k.png"))
            doc = {"materials": [{"name": "leaf", "alphaMode": "BLEND",
                                  "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
                   "textures": [{"source": 0}], "images": [{"uri": "textures/fern_diff_1k.jpg"}]}
            src = os.path.join(lib, "fern_1k.gltf")
            with open(src, "w") as f:
                json.dump(doc, f)
            os.makedirs(os.path.join(store, "fern"))
            out = modelfix.cutout_leaves(src, store, "fern/fern_1k.gltf")
            self.assertEqual(out, "fern/fern_1k_a.gltf")
            with open(os.path.join(store, out)) as f:
                got = json.load(f)
            self.assertEqual(got["materials"][0]["alphaMode"], "MASK")
            png = os.path.join(store, "fern", got["images"][0]["uri"])
            self.assertEqual(Image.open(png).getpixel((0, 0))[3], 0)

    def test_without_an_alpha_map_the_model_is_left(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "bush.gltf")
            with open(src, "w") as f:
                json.dump({"materials": [{"alphaMode": "MASK", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
                           "textures": [{"source": 0}], "images": [{"uri": "textures/bush_diff_1k.jpg"}]}, f)
            self.assertEqual(modelfix.cutout_leaves(src, d, "bush/bush.gltf"), "bush/bush.gltf")


if __name__ == "__main__":
    unittest.main()
