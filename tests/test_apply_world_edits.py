"""apply_world_edits applies an in-game editor patch by identity, idempotently, the way GSSpawnWorldPatch.apply does.
Run: python3 -P tests/test_apply_world_edits.py
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "tools", "apply_world_edits.py")
sys.path.insert(0, os.path.dirname(TOOL))

import apply_world_edits as edits  # noqa: E402


def world():
    return {
        "format": "gs-bsp-mesh",
        "spawns": [
            {"at": [1.0, 0.0, 2.0], "classname": "info_player_teamspawn", "team": "red", "yaw": 90.0},
            {"at": [5.0, 0.0, 6.0], "classname": "info_player_teamspawn", "team": "blue", "yaw": 0.0},
        ],
        "control_points": [{"id": "cp_a", "at": [0.0, 0.0, 0.0], "radius": 3.6}],
        "volumes": [{"entity": 85, "classname": "func_regenerate", "min": [0, 0, 0], "max": [1, 1, 1]}],
        "entities": [{"entity": 12, "classname": "item_healthkit_small", "at": [3.0, 0.0, 3.0]}],
    }


def patch(ops):
    return {"format": "gs-world-edits", "version": 1, "map": "test", "ops": ops}


# a patch as the editor writes it: GDScript numbers come back as floats (85.0) and the converter's at as rounded values
OPS = [
    {"op": "set", "list": "spawns", "index": 1.0, "match": {"at": [5.00001, 0.0, 6.0], "classname": "info_player_teamspawn"},
     "set": {"yaw": 180.0, "modes": ["ffa", "cp"]}, "unset": ["team"]},
    {"op": "remove", "list": "volumes", "index": 0, "match": {"entity": 85.0, "classname": "func_regenerate"}},
    {"op": "add", "list": "control_points", "item": {"id": "cp_b", "at": [9.0, 0.0, 9.0], "radius": 4.0}},
    {"op": "set", "list": "control_points", "index": 0, "match": {"id": "cp_a"}, "set": {"radius": 5.0}, "unset": []},
]


class Apply(unittest.TestCase):
    def test_ops_apply_by_identity(self):
        w = world()
        self.assertEqual(edits.apply(w, patch(OPS)), (4, 0, []))
        blue = w["spawns"][1]
        self.assertEqual(blue["yaw"], 180.0)
        self.assertEqual(blue["modes"], ["ffa", "cp"])
        self.assertNotIn("team", blue)
        self.assertEqual(w["volumes"], [])
        self.assertEqual([c["id"] for c in w["control_points"]], ["cp_a", "cp_b"])
        self.assertEqual(w["control_points"][0]["radius"], 5.0)

    def test_a_props_body_is_set_and_taken_off_for_every_later_regen(self):
        w = {"props": [{"model": "models/a.mdl", "at": [1, 0, 1]}, {"model": "models/b.mdl", "at": [2, 0, 2], "phys": {"mass": 9}}]}
        body = {"kind": "barrel", "mass": 40.0, "explode": {"damage": 150.0, "radius": 6.0, "force": 12.0}}
        ops = [{"op": "set", "list": "props", "match": {"model": "models/a.mdl", "at": [1.0, 0.0, 1.0]}, "set": {"phys": body}},
               {"op": "set", "list": "props", "match": {"model": "models/b.mdl", "at": [2.0, 0.0, 2.0]}, "unset": ["phys"]}]
        self.assertEqual(edits.apply(w, patch(ops)), (2, 0, []))
        self.assertEqual((w["props"][0]["phys"], w["props"][0]["phys_edit"]), (body, body))
        self.assertEqual((w["props"][1].get("phys"), w["props"][1]["phys_edit"]), (None, False))
        self.assertEqual(edits.apply(w, patch(ops)), (0, 2, []))

    def test_a_prop_is_never_removed(self):
        w = {"props": [{"model": "models/a.mdl", "at": [1, 0, 1]}]}
        got = edits.apply(w, patch([{"op": "remove", "list": "props", "match": {"model": "models/a.mdl", "at": [1, 0, 1]}}]))
        self.assertEqual((got[:2], len(got[2]), len(w["props"])), ((0, 0), 1, 1))

    def test_a_second_apply_changes_nothing(self):
        w = world()
        edits.apply(w, patch(OPS))
        once = copy.deepcopy(w)
        self.assertEqual(edits.apply(w, patch(OPS)), (0, 4, []))
        self.assertEqual(w, once)

    def test_a_reordered_list_still_matches(self):
        w = world()
        w["spawns"].reverse()
        applied, _, errors = edits.apply(w, patch(OPS[:1]))
        self.assertEqual((applied, errors), (1, []))
        self.assertEqual(w["spawns"][0]["yaw"], 180.0)
        self.assertEqual(w["spawns"][1]["yaw"], 90.0)

    def test_removals_drop_the_right_items(self):
        w = world()
        ops = [{"op": "remove", "list": "spawns", "index": i, "match": {"at": s["at"], "classname": s["classname"]}}
               for i, s in enumerate(world()["spawns"])]
        self.assertEqual(edits.apply(w, patch(ops)), (2, 0, []))
        self.assertEqual(w["spawns"], [])

    def test_a_set_whose_item_is_gone_is_an_error(self):
        w = world()
        bad = {"op": "set", "list": "spawns", "index": 0, "match": {"at": [40.0, 0.0, 40.0], "classname": "x"}, "set": {"yaw": 1.0}}
        _, _, errors = edits.apply(w, patch([bad]))
        self.assertEqual(len(errors), 1)
        self.assertIn("no spawns item", errors[0])

    def test_format_version_list_and_op_are_checked(self):
        self.assertTrue(edits.apply(world(), {"format": "other"})[2])
        self.assertTrue(edits.apply(world(), dict(patch([]), version=2))[2])
        self.assertTrue(edits.apply(world(), patch([{"op": "add", "list": "surfaces", "item": {}}]))[2])
        self.assertTrue(edits.apply(world(), patch([{"op": "move", "list": "spawns"}]))[2])

    def test_bools_are_not_numbers(self):
        self.assertFalse(edits.same(True, 1))
        self.assertTrue(edits.same(85, 85.0004))
        self.assertFalse(edits.same(85, 85.001))

    def test_cli_writes_only_on_change_and_fails_loudly(self):
        with tempfile.TemporaryDirectory() as d:
            wp, ep = os.path.join(d, "t.json"), os.path.join(d, "t.edits.json")
            json.dump(world(), open(wp, "w"))
            json.dump(patch(OPS), open(ep, "w"))
            run = subprocess.run([sys.executable, "-P", TOOL, ep, wp], capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout.strip()), (0, "applied 4 already 0"))
            before = os.stat(wp).st_mtime_ns
            run = subprocess.run([sys.executable, "-P", TOOL, ep, wp], capture_output=True, text=True)
            self.assertEqual(run.stdout.strip(), "applied 0 already 4")
            self.assertEqual(os.stat(wp).st_mtime_ns, before)
            json.dump(patch([{"op": "set", "list": "spawns", "match": {"at": [99, 0, 99]}, "set": {}}]), open(ep, "w"))
            run = subprocess.run([sys.executable, "-P", TOOL, ep, wp], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("no spawns item", run.stderr)


if __name__ == "__main__":
    unittest.main()
