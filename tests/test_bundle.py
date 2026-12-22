"""bundle: a world's pack carries the library models it draws and points model_store at them.
Run: python3 -P tests/test_bundle.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import bundle  # noqa: E402


def make(root, rows):
    store = os.path.join(root, "store")
    for r in rows:
        os.makedirs(os.path.dirname(os.path.join(store, r)), exist_ok=True)
        if not r.startswith("gone"):
            open(os.path.join(store, r), "wb").write(b"glb")
    os.makedirs(os.path.join(root, "worlds", "w"))
    doc = {"licence": {"model_store": "../../store", "model_stand_ins": [{"stand_in": "lib/x", "store_file": r} for r in rows]}}
    json.dump(doc, open(os.path.join(root, "worlds", "w", "w.json"), "w"))
    return os.path.join(root, "worlds", "w")


class BundleTest(unittest.TestCase):
    def test_copies_used_models_and_repoints(self):
        with tempfile.TemporaryDirectory() as t:
            w = make(t, ["a/m.glb", "b/n.glb"])
            copied, missing = bundle.bundle_world(w, os.path.join(t, "out", "w"))
            self.assertEqual(copied, ["a/m.glb", "b/n.glb"])
            self.assertEqual(missing, [])
            self.assertTrue(os.path.isfile(os.path.join(t, "out", "w", "models", "a", "m.glb")))
            doc = json.load(open(os.path.join(t, "out", "w", "w.json")))
            self.assertEqual(doc["licence"]["model_store"], "models")

    def test_gltf_brings_its_bin_and_textures(self):
        with tempfile.TemporaryDirectory() as t:
            w = make(t, ["p/car/car.gltf"])
            os.makedirs(os.path.join(t, "store", "p", "car", "textures"))
            open(os.path.join(t, "store", "p", "car", "car.bin"), "wb").write(b"b")
            open(os.path.join(t, "store", "p", "car", "textures", "d.jpg"), "wb").write(b"j")
            bundle.bundle_world(w, os.path.join(t, "out", "w"))
            self.assertTrue(os.path.isfile(os.path.join(t, "out", "w", "models", "p", "car", "car.bin")))
            self.assertTrue(os.path.isfile(os.path.join(t, "out", "w", "models", "p", "car", "textures", "d.jpg")))

    def test_glb_brings_the_textures_folder_beside_it(self):
        with tempfile.TemporaryDirectory() as t:
            w = make(t, ["k/kit/m.glb"])
            os.makedirs(os.path.join(t, "store", "k", "kit", "Textures"))
            open(os.path.join(t, "store", "k", "kit", "Textures", "colormap.png"), "wb").write(b"p")
            bundle.bundle_world(w, os.path.join(t, "out", "w"))
            self.assertTrue(os.path.isfile(os.path.join(t, "out", "w", "models", "k", "kit", "Textures", "colormap.png")))

    def test_missing_file_is_reported_not_hidden(self):
        with tempfile.TemporaryDirectory() as t:
            w = make(t, ["a/m.glb", "gone/n.glb"])
            copied, missing = bundle.bundle_world(w, os.path.join(t, "out", "w"))
            self.assertEqual(missing, ["gone/n.glb"])

    def test_a_fixed_copy_missing_from_the_store_is_made_from_its_original(self):
        def fixed(src, store, rel):
            out = rel[:-4] + "_ns.glb"
            open(os.path.join(store, out), "wb").write(b"fixed")
            return out
        with tempfile.TemporaryDirectory() as t:
            w = make(t, ["gone/r_ns.glb"])
            os.makedirs(os.path.join(t, "store", "gone"), exist_ok=True)
            open(os.path.join(t, "store", "gone", "r.glb"), "wb").write(b"glb")
            with mock.patch.object(bundle.modelfix, "fixed_glb", fixed):
                copied, missing = bundle.bundle_world(w, os.path.join(t, "out", "w"))
            self.assertEqual((copied, missing), (["gone/r_ns.glb"], []))
            self.assertEqual(open(os.path.join(t, "out", "w", "models", "gone", "r_ns.glb"), "rb").read(), b"fixed")
            self.assertFalse(os.path.exists(os.path.join(t, "store", "gone", "r_ns.glb")))


class BundlePbrTest(unittest.TestCase):
    def test_sets_land_where_pbr_store_points(self):
        with tempfile.TemporaryDirectory() as t:
            store = os.path.join(t, "store")
            for sid in ("brick", "tile"):
                os.makedirs(os.path.join(store, sid, "2k"))
                open(os.path.join(store, sid, "2k", "albedo.webp"), "wb").write(b"x")
            w = os.path.join(t, "pack", "worlds", "w")
            os.makedirs(w)
            tex = [{"kind": "pbr", "file": "pbr/brick", "tier": "2k"}, {"kind": "pbr", "file": "pbr/gone", "tier": "2k"}, {"kind": "generated", "file": "gen_x.png"}]
            json.dump({"licence": {"pbr_store": "../../pbr-library", "textures": tex}}, open(os.path.join(w, "w.json"), "w"))
            copied, missing = bundle.bundle_pbr(os.path.join(t, "pack"), store)
            self.assertEqual(copied, [os.path.join("brick", "2k")])
            self.assertEqual(missing, [os.path.join("gone", "2k")])
            self.assertTrue(os.path.isfile(os.path.join(t, "pack", "pbr-library", "brick", "2k", "albedo.webp")))
            self.assertFalse(os.path.exists(os.path.join(t, "pack", "pbr-library", "tile")))


if __name__ == "__main__":
    unittest.main()
