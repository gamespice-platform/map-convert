"""tools/regen_worlds.sh finds a source BSP by the map id, hyphen or underscore, keeps settled fields but never the bin-bound
surface table, and fails a world whose table does not fit its bin. Run: python3 -P tests/test_regen_worlds.py"""

import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "tools", "regen_worlds.sh")
# A one-triangle world (.json + .bin) the fake regens write: three vertices, indices at byte 96.
WORLD = """
import json, struct
def world(out, doc, index=(0, 1, 2)):
    blob = struct.pack('<9f', 0, 0, 0, 1, 0, 0, 0, 1, 0) + struct.pack('<9f', *[0, 0, 1] * 3) + struct.pack('<6f', 0, 0, 1, 0, 0, 1)
    blob += struct.pack('<3I', *index)
    doc['surfaces'] = [{'material': 'm', 'vertex_count': 3, 'position_offset': 0, 'normal_offset': 36, 'uv_offset': 72,
                        'index_offset': 96, 'index_count': 3}]
    doc['bin'] = {'file': out.split('/')[-1] + '.bin', 'bytes': len(blob)}
    open(out + '.bin', 'wb').write(blob)
    json.dump(doc, open(out + '.json', 'w'))
"""
FAKE_BSP = """import os, sys
with open(os.path.join(os.path.dirname(sys.argv[0]), 'calls.log'), 'a') as f:
    f.write(' '.join(sys.argv[1:3]) + '\\n')
if 'regen' in sys.argv:
    world(sys.argv[sys.argv.index('--out') + 1], {})
""".replace("import os, sys", "import os, sys" + WORLD)


class RegenWorldsSource(unittest.TestCase):
    def run_regen(self, sources, ids):
        d = tempfile.mkdtemp()
        repo, fake = os.path.join(d, "repo"), os.path.join(d, "fake")
        os.makedirs(os.path.join(repo, "sources"))
        os.makedirs(os.path.join(repo, "model-library"))
        os.makedirs(fake)
        with open(os.path.join(fake, "bsp.py"), "w") as f:
            f.write(FAKE_BSP)
        for name in sources:
            open(os.path.join(repo, "sources", name), "w").close()
        env = dict(os.environ, GSBSP_PATH=fake, HEAVY="", TMPDIR=d, GSBSP_STORE=os.path.join(d, "nostore"))
        p = subprocess.run(["bash", SCRIPT, repo] + ids, env=env, capture_output=True, text=True)
        self.last_repo = repo
        calls = os.path.join(fake, "calls.log")
        log = ""
        if os.path.exists(calls):
            with open(calls) as f:
                log = f.read()
        return p, log

    def test_underscore_bsp_matches_hyphen_id(self):
        p, log = self.run_regen(["cp_orange_x3.bsp"], ["cp-orange-x3"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("NO SOURCE", p.stdout)
        self.assertIn("cp-orange-x3 exit 0", p.stdout)
        # the regen names the stored entry by the file's hash (sha256 of the empty fake source), not <game>/<name>
        self.assertIn("store %s" % os.path.join(self.last_repo, "sources", "cp_orange_x3.bsp"), log)
        self.assertIn("regen e3b0c44298fc1c14", log)

    def test_no_model_store_stops_the_run(self):
        # a worktree without .stores named ../../model-library, which was not there, and every lib/ prop drew as missing
        import shutil
        d = tempfile.mkdtemp()
        repo = os.path.join(d, "repo")
        os.makedirs(os.path.join(repo, "sources"))
        env = dict(os.environ, GSBSP_PATH=os.path.join(d, "fake"), HEAVY="", TMPDIR=d)
        p = subprocess.run(["bash", SCRIPT, repo, "w"], env=env, capture_output=True, text=True)
        shutil.rmtree(d)
        self.assertEqual(p.returncode, 1)
        self.assertIn("no model store", p.stderr)

    def test_hyphen_bsp_still_matches(self):
        p, _ = self.run_regen(["gg-woods.bsp"], ["gg-woods"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("gg-woods exit 0", p.stdout)

    def test_prefixed_source_beats_longer_name(self):
        # mansion was regenerated from dm-scarletdevilmansion.bsp: an id ending another map's name must not take it
        p, log = self.run_regen(["dm-scarletdevilmansion.bsp", "cs_mansion.bsp"], ["mansion"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("store %s" % os.path.join(self.last_repo, "sources", "cs_mansion.bsp"), log)
        self.assertNotIn("scarletdevil", log)

    def test_loose_suffix_still_found_last(self):
        p, log = self.run_regen(["dodmansion.bsp"], ["mansion"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("store %s" % os.path.join(self.last_repo, "sources", "dodmansion.bsp"), log)

    def test_missing_source_is_reported(self):
        p, _ = self.run_regen(["other.bsp"], ["cp-orange-x3"])
        self.assertEqual(p.returncode, 1)
        self.assertIn("cp-orange-x3 NO SOURCE", p.stdout)


REGEN_BSP = WORLD + """import sys, os
out = sys.argv[sys.argv.index('--out') + 1]
world(out, {'spawns': [{'yaw': 0}], 'skin_materials': [], 'props': [{'model': 'new'}]}, json.loads(os.environ.get('FAKE_INDEX', '[0, 1, 2]')))
"""


class RegenKeepsSettledFields(unittest.TestCase):
    def run_world(self, importer, index=None, code=0):
        import json
        d = tempfile.mkdtemp()
        repo, fake = os.path.join(d, "repo"), os.path.join(d, "fake")
        os.makedirs(os.path.join(repo, "sources"))
        os.makedirs(os.path.join(repo, "worlds", "w"))
        os.makedirs(os.path.join(repo, "model-library"))
        os.makedirs(fake)
        open(os.path.join(repo, "sources", "w.bsp"), "w").close()
        open(os.path.join(fake, "bsp.py"), "w").write(REGEN_BSP)
        # the old world's table points at another bin's layout (index_offset 0): kept, it drew garbage
        old_surfaces = [{"material": "old", "vertex_count": 3, "position_offset": 12, "normal_offset": 0, "uv_offset": 0,
                         "index_offset": 0, "index_count": 3}]
        json.dump({"spawns": [{"yaw": 90}], "skin_materials": ["tuned"], "props": [{"model": "old"}], "surfaces": old_surfaces},
                  open(os.path.join(repo, "worlds", "w", "w.json"), "w"))
        if importer:
            os.makedirs(os.path.join(repo, "maps", "w"))
            json.dump({}, open(os.path.join(repo, "maps", "w", "w.json"), "w"))
        env = dict(os.environ, GSBSP_PATH=fake, HEAVY="", TMPDIR=d, GSBSP_STORE=os.path.join(d, "nostore"))
        if index is not None:
            env["FAKE_INDEX"] = json.dumps(index)
        p = subprocess.run(["bash", SCRIPT, repo, "w"], env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        self.last_out = p.stdout
        return json.load(open(os.path.join(repo, "worlds", "w", "w.json")))

    def test_spawns_and_skins_survive_without_importer(self):
        doc = self.run_world(importer=False)
        self.assertEqual(doc["spawns"], [{"yaw": 90}])
        self.assertEqual(doc["skin_materials"], ["tuned"])
        self.assertEqual(doc["props"], [{"model": "new"}])

    def test_importer_run_keeps_settled_spawns(self):
        doc = self.run_world(importer=True)
        self.assertEqual(doc["spawns"], [{"yaw": 90}])

    def test_surfaces_follow_the_new_bin(self):
        # dust-factory 2026-12-05: the old table kept over a new bin drew a sand arch over a void
        doc = self.run_world(importer=False)
        self.assertEqual(doc["surfaces"][0]["material"], "m")
        self.assertEqual(doc["surfaces"][0]["index_offset"], 96)

    def test_table_that_does_not_fit_its_bin_fails_the_map(self):
        self.run_world(importer=False, index=[0, 1, 7], code=1)
        self.assertIn("w exit 1", self.last_out)
        self.assertIn("index 7 >= vertex_count 3", self.last_out)

    def test_licence_models_and_textures_regenerated(self):
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("kwf", os.path.join(os.path.dirname(HERE), "tools", "keep_world_fields.py")).load_module()
        new = {"licence": {"models": [1], "textures": ["new"], "pbr_store": "n"}, "surfaces": ["n"]}
        done = mod.keep({"licence": {"models": [0], "textures": ["old"], "pbr_store": "o"}, "surfaces": ["o"]}, new)
        self.assertEqual(new, {"licence": {"models": [1], "textures": ["new"], "pbr_store": "o"}, "surfaces": ["n"]})
        self.assertEqual(done, ["licence.pbr_store"])

    def test_bin_bound_field_refused_when_named(self):
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("kwf3", os.path.join(os.path.dirname(HERE), "tools", "keep_world_fields.py")).load_module()
        for field in ("surfaces", "licence.textures", "hulls"):
            with self.assertRaises(ValueError):
                mod.keep({field: ["o"]}, {field: ["n"]}, (field,))

    def test_empty_old_field_does_not_wipe_regenerated(self):
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("kwf2", os.path.join(os.path.dirname(HERE), "tools", "keep_world_fields.py")).load_module()
        new = {"volumes": [{"kind": "regenerate"}]}
        self.assertEqual(mod.keep({"volumes": []}, new), [])
        self.assertEqual(new, {"volumes": [{"kind": "regenerate"}]})


class StoreAlias(unittest.TestCase):
    GOOD = b"VBSP" + b"\0" * 2000

    def store(self, entries):
        import json
        d = tempfile.mkdtemp()
        index = {}
        for key, (h, body) in entries.items():
            os.makedirs(os.path.join(d, h))
            with open(os.path.join(d, h, "source.bsp"), "wb") as f:
                f.write(body)
            index[key] = h
        with open(os.path.join(d, "index.json"), "w") as f:
            json.dump(index, f)
        return d

    def pick(self, d, spec):
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("store_alias", os.path.join(os.path.dirname(HERE), "tools", "store_alias.py")).load_module()
        return mod.pick(d, spec)

    def test_hashed_alias_beats_bare(self):
        d = self.store({"arena/m": ("aa", self.GOOD), "arena/m~bb": ("bb", self.GOOD)})
        self.assertEqual(self.pick(d, "arena/m"), "arena/m~bb")

    def test_bare_alias_used_when_alone(self):
        d = self.store({"arena/m": ("aa", self.GOOD)})
        self.assertEqual(self.pick(d, "arena/m"), "arena/m")

    def test_corrupt_source_refused(self):
        d = self.store({"arena/m": ("aa", b"junk")})
        self.assertIsNone(self.pick(d, "arena/m"))
        d = self.store({"arena/m": ("aa", self.GOOD), "arena/m~bb": ("bb", b"junk")})
        self.assertEqual(self.pick(d, "arena/m"), "arena/m")

    def test_several_hashed_aliases_are_ambiguous(self):
        d = self.store({"arena/m~bb": ("bb", self.GOOD), "arena/m~cc": ("cc", self.GOOD)})
        self.assertIsNone(self.pick(d, "arena/m"))


class CheckWorldLicence(unittest.TestCase):
    def check(self, rows):
        import json
        import struct
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("cwm", os.path.join(os.path.dirname(HERE), "tools", "check_world_mesh.py")).load_module()
        out = os.path.join(tempfile.mkdtemp(), "w")
        open(out + ".bin", "wb").write(struct.pack("<9f", *[0] * 9) + struct.pack("<3I", 0, 1, 2))
        json.dump({"surfaces": [{"material": "m", "vertex_count": 3, "position_offset": 0, "index_offset": 36, "index_count": 3}],
                   "licence": {"textures": rows}}, open(out + ".json", "w"))
        return mod.problems(out)

    def test_pbr_row_without_metres_is_stale(self):
        # cp-lost 2026-12-05: a licence from before 6dd9870 drew Terrazzo010 at the fixed 2 m, huge on the walls
        found = self.check([{"generic": "pbr_Terrazzo010", "kind": "pbr"}])
        self.assertEqual(found, ["licence pbr_Terrazzo010: pbr row without metres (stale licence)"])

    def test_current_rows_pass(self):
        self.assertEqual(self.check([{"generic": "pbr_Concrete013", "kind": "pbr", "metres": 2.0},
                                     {"generic": "flat", "kind": "generated"}]), [])


if __name__ == "__main__":
    unittest.main()
