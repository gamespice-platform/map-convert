"""tools/orig_rebuild.py: which packs are stale, and when a rebuilt one may replace the old. Synthetic, no game file.

    python3 -P tests/test_orig_rebuild.py
"""
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import orig_rebuild    # noqa: E402


def doc(missing=(), textures=5):
    return {"source": {"sha256": "ab"}, "surfaces": [{"material": "b", "orig": 0}], "original_textures": {"missing": list(missing), "textures": textures, "max_side": 1024}}


class Rebuild(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        d = self.dir.name
        self.o = orig_rebuild.Originals(types.SimpleNamespace(mapsrc=d, work=os.path.join(d, "work"), stores="s"))
        self.write(self.o.root, doc(["a"]))

    def write(self, root, d):
        p = self.o.doc("m", root)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f)

    def run_with(self, new, rc=0):
        def regen(cmd, **_kw):
            self.cmd = cmd
            if new:
                self.write(self.o.a.work, new)
            return types.SimpleNamespace(returncode=rc)
        with mock.patch.object(orig_rebuild.subprocess, "run", regen):
            return self.o.rebuild("m")

    def live(self):
        return orig_rebuild.load(self.o.doc("m"))["original_textures"]

    def test_a_pack_no_worse_replaces_the_old_and_keeps_its_texture_size(self):
        self.assertEqual(self.run_with(doc(["a", "b (second layer)"], 9)), "")
        self.assertEqual(self.live()["textures"], 9)
        self.assertEqual(self.cmd[self.cmd.index("--orig-max-side") + 1], "1024")
        self.assertEqual(os.listdir(self.o.root), ["m_orig"])

    def test_a_pack_that_lost_a_texture_is_refused(self):
        self.assertIn("b", self.run_with(doc(["a", "b"], 9)))
        self.assertEqual(self.live()["textures"], 5)

    def test_a_texture_the_old_pack_never_had_does_not_refuse(self):
        self.assertEqual(self.run_with(doc(["a", "fog"], 9)), "")    # the old one lacked it too, without listing it

    def test_loose_content_is_found_by_the_map_file_when_its_name_differs(self):
        gb = os.path.join(self.dir.name, "incoming", "gb", "7")
        os.makedirs(os.path.join(gb, "materials"))
        for name, data in (("cs_m.bsp", b"map"), ("cs_n.bsp", b"mop")):
            with open(os.path.join(gb, name), "wb") as f:
                f.write(data)
        with open(os.path.join(gb, "found.json"), "w", encoding="utf-8") as f:
            json.dump({"bsps": [os.path.join(gb, "cs_m.bsp")], "content_roots": [os.path.join(gb, "materials")]}, f)
        o = orig_rebuild.Originals(self.o.a)
        for data, want in ((b"map", [os.path.join(gb, "materials")]), (b"mop", [])):
            self.write(o.root, dict(doc(), source={"bytes": 3, "sha256": hashlib.sha256(data).hexdigest()}))
            self.assertEqual(o.content("m"), want)

    def test_a_rebuilt_pack_is_unroamed_until_its_sheet_is_newer(self):
        self.assertEqual(self.o.unroamed(), [])    # no second layer, so its sheet is not affected
        d = doc()
        d["original_textures"]["second_layers"] = 3
        self.write(self.o.root, d)
        sheet = os.path.join(self.dir.name, "roam", "screenshots", "map_roam", "m_orig", "roam_fp_sheet.png")
        os.makedirs(os.path.dirname(sheet))
        open(sheet, "w").close()
        built = os.path.getmtime(self.o.doc("m"))
        os.utime(sheet, (built - 9, built - 9))
        self.assertEqual(self.o.unroamed(), ["m"])
        os.utime(sheet, (built + 9, built + 9))
        self.assertEqual(self.o.unroamed(), [])

    def test_a_failed_regen_leaves_the_old_pack(self):
        self.assertIn("exit 1", self.run_with(None, 1))
        self.assertEqual(self.live()["textures"], 5)

    def test_only_terrain_that_should_have_a_second_texture_and_lacks_it_is_stale(self):
        d = doc(["gone (second layer)"])
        rows = [("done", {"orig": 1, "orig2": 2}), ("gone", {"orig": 1}), ("one", {"orig": 1}), ("stale", {"orig": 1}), ("bare", {})]
        d["surfaces"] = [dict(s, material=m, displacement=1) for m, s in rows] + [{"material": "wall", "orig": 1}]
        self.write(self.o.root, d)
        bsp = mock.Mock()
        bsp.load.return_value = bsp
        bsp.read_pak.return_value = {}
        bsp.pak_names.return_value = []
        game = mock.Mock()
        with mock.patch.object(orig_rebuild.reader, "Bsp", return_value=bsp), mock.patch.object(orig_rebuild.origmodels, "stock_names"), \
                mock.patch.object(orig_rebuild.origmodels, "Sources"), mock.patch.object(orig_rebuild.original, "patched_names"), \
                mock.patch.object(orig_rebuild.original, "second_path", lambda _s, m, _p: None if m == "one" else "x.vtf"):
            self.assertEqual(self.o.undrawn("m", game), ["stale"])


if __name__ == "__main__":
    unittest.main()
