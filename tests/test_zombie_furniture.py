#!/usr/bin/env python3
"""The zombie zone importer leaves out box furniture that a textured world prop already covers.

    python3 -P tests/test_zombie_furniture.py
"""
import json
import os
import sys
import tempfile
import unittest

ADAPTER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "adapters", "zombie-zone-maps")
sys.path.insert(0, ADAPTER)
import furniture  # noqa: E402

SIZES = {"furniture_chair": [0.5, 1.0, 0.5], "furniture_cardboard_box": [0.5, 0.5, 0.5], "crate": [1.0, 1.0, 1.0]}
MODELS = {"models/Chair.mdl": "furniture_chair", "models/box.mdl": "furniture_cardboard_box", "models/crate.mdl": "crate"}


def world(model, x, z, stand_in="lib/chair"):
    return {"model": model, "stand_in": stand_in, "at": [x, 0, z], "bounds": {"at": [x, 0.5, z], "box": [0.5, 1.0, 0.5], "yaw": 0}}


def piece(cid, x, z):
    return {"id": cid, "at": [x, 0, z], "yaw": 0}


def run(props, worlds, solids=True, items=(), world_built=True):
    with tempfile.TemporaryDirectory() as root:
        doc = {"id": "m", "world": "zz_world_m", "props": [dict(p) for p in props], "items": list(items),
               "solid_props": [[p["at"][0], 0.5, p["at"][2], 0.5, 1.0, 0.5] for p in props] if solids else []}
        if world_built:
            os.makedirs(os.path.join(root, "world", "zz_world_m"))
            with open(os.path.join(root, "world", "zz_world_m", "m.json"), "w") as f:
                json.dump({"props": worlds}, f)
        gone = furniture.drop_covered(doc, root, MODELS, SIZES)
        assert len(doc["props"]) + len(gone) == len(props), doc
        return [(p["id"], p["at"][0]) for p in gone]


class Furniture(unittest.TestCase):
    def test_judge(self):
        chair = piece("furniture_chair", 1, 1)
        twin = world("models//chair.mdl", 1, 1)
        cases = [
            ("a covered chair goes", run([chair], [twin]), [("furniture_chair", 1)]),
            ("an untextured twin keeps it", run([chair], [world("models/chair.mdl", 1, 1, "props/chair")]), []),
            ("no source twin keeps it", run([chair], [world("models/other.mdl", 1, 1)]), []),
            ("without collision it stays", run([chair], [twin], solids=False), []),
            ("an item on it keeps it", run([chair], [twin], items=[{"at": [1, 1.0, 1]}]), []),
            ("a map with no world keeps all", run([chair], [twin], world_built=False), []),
            ("a container stays", run([piece("furniture_cardboard_box", 1, 1)], [world("models/box.mdl", 1, 1)]), []),
            ("cover stays", run([piece("crate", 1, 1)], [world("models/crate.mdl", 1, 1)]), []),
            ("sharing a kept prop's spot keeps it", run([chair, piece("crate", 1, 1)], [twin]), []),
        ]
        for name, got, want in cases:
            with self.subTest(name):
                self.assertEqual(got, want)

    def test_importer_drops_before_writing(self):
        with open(os.path.join(ADAPTER, "import_bsp.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertTrue(0 <= src.find("furniture.drop_covered(doc") < src.rfind("write_hulls(doc, out_dir)"))


if __name__ == "__main__":
    unittest.main()
