#!/usr/bin/env python3
"""Tests of tools/check_model_store.py.   python3 -P tests/test_check_model_store.py   (stdlib only; runs in CI)"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check_model_store  # noqa: E402

STORE = "../../.stores/model-library"


def put(path, data=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data if data is not None else {}, f)


def world(root, mid, store=STORE, rows=None, props=None):
    lic = {"model_stand_ins": rows if rows is not None else [{"stand_in": "lib/tree", "store_file": "ph/tree/tree.gltf"}]}
    if store is not None:
        lic["model_store"] = store
    put(os.path.join(root, "worlds", mid, mid + ".json"),
        {"licence": lic, "props": props if props is not None else [{"stand_in": "lib/tree"}, {"box": [1, 1, 1]}, {"stand_in": "chest"}]})


class ModelStoreTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.r = self.t.name
        put(os.path.join(self.r, ".stores", "model-library", "ph", "tree", "tree.gltf"))
        world(self.r, "a")
        world(self.r, "b")

    def tearDown(self):
        self.t.cleanup()

    def test_ok(self):
        errs, _notes, st = check_model_store.check(self.r)
        self.assertEqual(errs, [])
        self.assertEqual((st["worlds"], st["props"], st["lib"], st["boxes"]), (2, 6, 2, 2))

    def test_store_dir_missing(self):
        # the regression: a world regenerated without .stores names a directory that is not there
        world(self.r, "b", store="../../model-library")
        errs, _n, _s = check_model_store.check(self.r)
        self.assertTrue(any("is not a directory" in e and e.startswith("b:") for e in errs), errs)
        self.assertTrue(any("1 world(s) name model_store '../../model-library'" in e for e in errs), errs)

    def test_flat_worlds_and_import_paths(self):
        r = os.path.join(self.r, "flat")
        model = os.path.join(r, "model-library", "ph", "tree", "tree.gltf")
        put(model)
        put(os.path.join(r, "worlds", "credits.json"))
        put(os.path.join(r, "worlds", "c.doc.json"))
        put(os.path.join(r, "worlds", "c.json"), {"licence": {"model_store": "../model-library", "model_stand_ins": [
            {"stand_in": "lib/tree", "store_file": "ph/tree/tree.gltf"}]}, "props": [{"stand_in": "lib/tree"}]})
        with open(os.path.join(r, "project.godot"), "w"):
            pass

        def marker(mount):
            with open(model + ".import", "w") as f:
                f.write('path="res://%s.godot/imported/t.scn"\nsource_file="res://%smodel-library/ph/tree/tree.gltf"\n' % (mount, mount))

        marker("")
        errs, _n, st = check_model_store.check(r)
        self.assertEqual((errs, st["worlds"], st["lib"]), ([], 1, 1))
        marker("dot_cloud/o/p/1.0.5/")
        errs, _n, _s = check_model_store.check(r)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("is not this pack's", errs[0])
        os.remove(model)
        errs, _n, _s = check_model_store.check(r)
        self.assertIn("is not in", errs[0])

    def test_store_file_absent(self):
        world(self.r, "a", rows=[{"stand_in": "lib/tree", "store_file": "ph/gone/gone.gltf"}])
        errs, _n, _s = check_model_store.check(self.r)
        self.assertEqual(len(errs), 1)
        self.assertIn("ph/gone/gone.gltf", errs[0])

    def test_no_row_and_no_store_named(self):
        world(self.r, "a", rows=[])
        world(self.r, "b", store=None)
        errs, _n, _s = check_model_store.check(self.r)
        self.assertTrue(any(e.startswith("a:") and "no model_stand_ins row" in e for e in errs), errs)
        self.assertTrue(any(e.startswith("b:") and "model_store is not set" in e for e in errs), errs)

    def test_ci_clone_without_store(self):
        os.rename(os.path.join(self.r, ".stores"), os.path.join(self.r, "gone"))
        errs, notes, st = check_model_store.check(self.r)
        self.assertEqual((errs, st["store"]), ([], "absent"))
        self.assertTrue(notes)
        # the disagreeing name is still caught with no store present
        world(self.r, "b", store="../../model-library")
        self.assertEqual(len(check_model_store.check(self.r)[0]), 1)
        # and a gate that needs the store fails without it
        world(self.r, "b")
        self.assertEqual(len(check_model_store.check(self.r, require_store=True)[0]), 2)

    def test_boxes_only_world_needs_no_store(self):
        world(self.r, "c", store=None, rows=[], props=[{"box": [1, 1, 1]}])
        self.assertEqual(check_model_store.check(self.r)[0], [])

    def test_main_exit(self):
        self.assertEqual(check_model_store.main([self.r]), 0)
        world(self.r, "a", rows=[{"stand_in": "lib/tree", "store_file": "x.glb"}])
        self.assertEqual(check_model_store.main([self.r, "a"]), 1)


if __name__ == "__main__":
    unittest.main()
