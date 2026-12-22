#!/usr/bin/env python3
"""index_models.py keeps every existing manifest row: hand-added ones (dm_) stay, existing lines only change with --update, new ones append."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "index_models.py")


class Keep(unittest.TestCase):
    def test_keeps_rows(self):
        with tempfile.TemporaryDirectory() as d:
            models = os.path.join(d, "models")
            cache = {}
            for mid in ("own_fix", "own_new", "own_box_1x1x1"):
                os.makedirs(os.path.join(models, "own", mid))
                glb = os.path.join(models, "own", mid, mid + ".glb")
                open(glb, "w").close()
                cache[f"own/{mid}/{mid}.glb"] = [os.path.getmtime(glb), [1, 2, 3]]  # cached: no mesh library needed
                with open(os.path.join(models, "own", mid, "model.json"), "w") as f:
                    json.dump({"id": mid, "url": "u", "author": "a", "licence": "CC0-1.0", "tags": ["box"], "file": mid + ".glb"}, f)
            with open(os.path.join(d, "bbox_cache.json"), "w") as f:
                json.dump(cache, f)
            dm = "dm_crate\tDot\tu\ta\tCC0-1.0\tcrate\t1\t1\t1\tdotmap/dm_crate/dm_crate.glb"
            stale = "own_fix\tSketchfab\tu\ta\tCC0-1.0\tbox\t9\t9\t9\town/own_fix/own_fix.glb"
            manifest = os.path.join(models, "manifest.tsv")
            with open(manifest, "w") as f:
                f.write("# header\n" + stale + "\n" + dm + "\n")
            with open(manifest) as f:
                before = f.read()
            env = dict(os.environ, ART_MODELS=models, ART_TOOLS=d, ART_KENNEY=os.path.join(d, "none"))
            out = os.path.join(d, "dry.tsv")
            subprocess.run([sys.executable, "-P", SCRIPT, "--out", out], env=env, check=True, capture_output=True)
            with open(manifest) as f:
                self.assertEqual(f.read(), before, "a dry run writes nothing else")
            subprocess.run([sys.executable, "-P", SCRIPT], env=env, check=True, capture_output=True)
            with open(manifest) as f:
                lines = f.read().splitlines()
            with open(out) as f:
                self.assertEqual(f.read().splitlines(), lines)
            self.assertEqual([l.split("\t")[0] for l in lines], ["# header", "own_fix", "dm_crate", "own_new"])
            self.assertEqual(lines[1:3], [stale, dm])
            with open(manifest + ".bak") as f:
                self.assertEqual(f.read(), before)
            subprocess.run([sys.executable, "-P", SCRIPT, "--update"], env=env, check=True, capture_output=True)
            with open(manifest) as f:
                lines = f.read().splitlines()
            self.assertEqual(lines[1].split("\t")[6], "1.0000")
            self.assertEqual(lines[2], dm)


if __name__ == "__main__":
    unittest.main()
