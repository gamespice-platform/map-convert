#!/usr/bin/env python3
"""Tests of the shared publish gate (tools/check_packs.py); the maps repositories keep their stage_packs.sh test.

    python3 tests/test_check_packs.py        # stdlib only; runs in CI (.github/workflows/check.yml)
"""
import json
import struct
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, HERE)
import check_packs  # noqa: E402

COVERAGE = {"lists": {"textures_unmapped": ["CS_ITALY/ORANGE", "COLOR/GOLDEN YELLOW"], "textures_flat": ["mustafar/blackbarrel"]},
            "textures": {"nearest_photo": ["props/cardboardbox001a"]}}


def put(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def make_pack(root, pid="m1"):
    for rel in ("%s.json", "%s.bin", "%s_lightmap.png"):
        put(os.path.join(root, rel % pid))
    put(os.path.join(root, "provides.json"), "{}")
    put(os.path.join(root, "licence.json"), "{}")
    put(os.path.join(root, "worlds", pid, pid + ".json"), "{}")
    put(os.path.join(root, "worlds", pid, pid + ".coverage.json"), json.dumps(COVERAGE))
    put(os.path.join(root, "worlds", pid, "textures", "fb_Concrete044D.webp"))
    put(os.path.join(root, "worlds", pid, "textures", "gen_flat.png"))
    put(os.path.join(root, "worlds", pid, "models", "polyhaven", "clock", "textures", "cs_italy_orange.jpg"))  # library name, not a source map


class CheckPacks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "m1")
        make_pack(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_clean_pack_passes(self):
        self.assertEqual(check_packs.check_pack(self.root, "m1"), [])

    def test_missing_or_empty_packs_dir_is_skipped(self):
        self.assertEqual(check_packs.main([os.path.join(self.tmp, "nope")]), 0)
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        self.assertEqual(check_packs.main([empty]), 0)

    def test_legacy_textures_tree_fails(self):
        put(os.path.join(self.root, "textures", "sky_up.png"))
        self.assertTrue(any("legacy textures/" in b for b in check_packs.check_pack(self.root, "m1")))

    def test_unmapped_name_fails_anywhere(self):
        put(os.path.join(self.root, "cs_italy_orange.png"))
        put(os.path.join(self.root, "worlds", "m1", "color_golden_yellow.png.import"))
        put(os.path.join(self.root, "props_cardboardbox001a.PNG"))
        bad = check_packs.check_pack(self.root, "m1")
        self.assertEqual(len([b for b in bad if "unmapped source texture" in b]), 3, bad)

    def test_fallback_names_pass_even_if_unmapped_name_is_inside(self):
        put(os.path.join(self.root, "worlds", "m1", "textures", "fb_cs_italy_orange.webp"))
        self.assertEqual(check_packs.check_pack(self.root, "m1"), [])

    def test_source_engine_and_sound_files_fail(self):
        put(os.path.join(self.root, "worlds", "m1", "x.vtf"))
        put(os.path.join(self.root, "boom.wav"))
        self.assertEqual(len(check_packs.check_pack(self.root, "m1")), 2)

    def test_import_marker_fails(self):
        put(os.path.join(self.root, "worlds", "m1", "textures", "fb_Concrete044D.webp.import"))
        self.assertTrue(any("import marker" in b for b in check_packs.check_pack(self.root, "m1")))

    def _world(self, surfaces, textures):
        put(os.path.join(self.root, "worlds", "m1", "m1.json"), json.dumps({"surfaces": surfaces, "licence": {"textures": textures}}))

    def test_resolving_materials_pass(self):
        self._world([{"free": "pbr:a"}, {"free": "pbr:a", "free2": "gen:g"}, {"free": "concrete"}],
                    [{"key": "pbr:a", "kind": "pbr", "fallback_file": "textures/fb_Concrete044D.webp"},
                     {"key": "gen:g", "kind": "generated", "file": "textures/gen_flat.png"}])
        self.assertEqual(check_packs.check_pack(self.root, "m1"), [])

    def test_material_without_a_file_fails(self):
        self._world([{"free": "pbr:a"}, {"free": "pbr:b"}, {"free": "gen:g"}],
                    [{"key": "pbr:a", "kind": "pbr", "fallback_file": "textures/fb_missing.webp"},
                     {"key": "gen:g", "kind": "generated", "file": "textures/gen_missing.png"}])
        bad = [b for b in check_packs.check_pack(self.root, "m1") if "draws flat" in b]
        self.assertEqual(len(bad), 3, bad)  # a: file missing, b: no row, g: file missing

    def test_world_bin_must_match_its_manifest(self):
        put(os.path.join(self.root, "worlds", "m1", "m1.bin"), b"mesh")
        sha = "0d6b5a1bd4f0f1a2ab1e3d2d9bd2f3e8a9b1d0f6d0b5b7b5e8f6c1a0f0e0d0c0"
        put(os.path.join(self.root, "worlds", "m1", "m1.json"), json.dumps({"bin": {"file": "m1.bin", "sha256": sha}}))
        self.assertTrue(any("does not match its manifest" in b for b in check_packs.check_pack(self.root, "m1")))
        import hashlib
        good = hashlib.sha256(b"mesh").hexdigest()
        put(os.path.join(self.root, "worlds", "m1", "m1.json"), json.dumps({"bin": {"file": "m1.bin", "sha256": good}}))
        self.assertEqual([b for b in check_packs.check_pack(self.root, "m1") if "m1.bin" in b], [])
        os.remove(os.path.join(self.root, "worlds", "m1", "m1.bin"))
        self.assertTrue(any("m1.bin is missing" in b for b in check_packs.check_pack(self.root, "m1")))

    def test_palette_uvs_outside_the_atlas_fail(self):
        def glb(u):
            doc = {"images": [{"uri": "Textures/colormap.png"}], "textures": [{"source": 0}],
                   "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
                   "meshes": [{"primitives": [{"attributes": {"TEXCOORD_0": 0}, "material": 0}]}],
                   "accessors": [{"bufferView": 0, "componentType": 5126, "count": 1, "type": "VEC2"}],
                   "bufferViews": [{"byteOffset": 0, "byteLength": 8}]}
            js = json.dumps(doc).encode()
            data = struct.pack("<3f", u, 0.5, 0)[:8]
            return (struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(data)) + struct.pack("<I4s", len(js), b"JSON") + js
                    + struct.pack("<I4s", len(data), b"BIN\x00") + data)
        rel = os.path.join(self.root, "worlds", "m1", "models", "k", "m.glb")
        put(rel, glb(0.8))
        self.assertEqual([b for b in check_packs.check_pack(self.root, "m1") if "rainbow" in b], [])
        put(rel, glb(2.5))
        self.assertEqual(len([b for b in check_packs.check_pack(self.root, "m1") if "rainbow" in b]), 1)

    def test_hollow_pack_fails(self):
        os.remove(os.path.join(self.root, "m1.bin"))
        self.assertTrue(any("hollow" in b for b in check_packs.check_pack(self.root, "m1")))


if __name__ == "__main__":
    unittest.main()
