"""face_world_spawns counts a solid prop as a wall: a crate or tree in a spawn's face turns it.
Run: python3 -P tests/test_face_world_spawns.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import face_world_spawns  # noqa: E402


def doc(*props):
    return {"hulls": [], "props": list(props)}


class PropColumns(unittest.TestCase):
    def test_a_solid_prop_blocks_the_view_at_eye_height(self):
        # yaw 0 looks along -z; a 2 m crate 3 m ahead stops the view at its near face (2 m)
        s = face_world_spawns.Solids(doc({"solid": True, "size": 2.0, "at": [0.0, 0.0, -3.0]}), b"")
        self.assertAlmostEqual(s.clearance((0.0, 0.0, 0.0), 0.0), 2.0, delta=0.01)
        self.assertEqual(s.clearance((0.0, 0.0, 0.0), 180.0), face_world_spawns.MAXD)

    def test_a_prop_shorter_than_the_eye_or_not_solid_does_not(self):
        low = {"solid": True, "size": 1.0, "at": [0.0, 0.0, -3.0]}       # top at 1 m, eye at 1.22 m
        ghost = {"solid": False, "size": 4.0, "at": [0.0, 0.0, -3.0]}
        for p in (low, ghost):
            self.assertEqual(face_world_spawns.Solids(doc(p), b"").clearance((0.0, 0.0, 0.0), 0.0), face_world_spawns.MAXD)

    def test_a_prop_without_a_size_is_skipped(self):
        s = face_world_spawns.Solids(doc({"solid": True, "at": [0.0, 0.0, -3.0]}), b"")
        self.assertEqual(s.hulls, [])


class Manifest(unittest.TestCase):
    def test_a_spawn_with_no_better_direction_keeps_its_yaw(self):
        import gzip
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            world = {"bin": {"file": "w.bin.gz"}, "hulls": [], "spawns": [{"at": [0.0, 0.0, 0.0], "yaw": -20.0}],
                     "props": [{"solid": True, "size": 4.0, "at": [0.0, 0.0, 0.0]}]}     # the eye is inside it
            (d / "w.json").write_text(json.dumps(world))
            (d / "w.bin.gz").write_bytes(gzip.compress(b""))
            self.assertEqual(face_world_spawns.main([str(d / "w.json"), "--check"]), 0)

    def test_a_turned_spawn_is_turned_in_the_manifest_too(self):
        import gzip
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            world = {"bin": {"file": "w.bin.gz"}, "hulls": [], "spawns": [{"at": [0.0, 0.0, 0.0], "yaw": 0.0}],
                     "props": [{"solid": True, "size": 2.0, "at": [0.0, 0.0, -2.0]}]}
            (d / "w.json").write_text(json.dumps(world))
            (d / "w.bin.gz").write_bytes(gzip.compress(b""))
            (d / "m.json").write_text(json.dumps({"kind": "arena", "spawns": [{"origin": [0, 0, 0], "yaw": 0.0}]}, indent=1))
            self.assertEqual(face_world_spawns.main([str(d / "w.json"), "--manifest", str(d / "m.json")]), 0)
            w, m = json.loads((d / "w.json").read_text()), json.loads((d / "m.json").read_text())
            self.assertIn('"kind": "arena"', (d / "m.json").read_text())  # the game finds a manifest by this text
            self.assertNotEqual(m["spawns"][0]["yaw"], 0.0)
            self.assertEqual(m["spawns"][0]["yaw"], w["spawns"][0]["yaw"])

    def test_a_manifest_yaw_a_solid_prop_blocks_takes_the_worlds(self):
        import gzip
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            world = {"bin": {"file": "w.bin.gz"}, "hulls": [], "spawns": [{"at": [0.0, 0.0, 0.0], "yaw": 180.0}],
                     "props": [{"solid": True, "size": 2.0, "at": [0.0, 0.0, -1.4]}]}
            (d / "w.json").write_text(json.dumps(world))
            (d / "w.bin.gz").write_bytes(gzip.compress(b""))
            (d / "m.json").write_text(json.dumps({"spawns": [{"origin": [0, 0, 0], "yaw": 0.0}]}))
            args = [str(d / "w.json"), "--manifest", str(d / "m.json"), "--near", "0"]
            self.assertEqual(face_world_spawns.main(args + ["--check"]), 1)
            self.assertEqual(face_world_spawns.main(args), 0)
            self.assertEqual(json.loads((d / "m.json").read_text())["spawns"][0]["yaw"], 180.0)
            self.assertEqual(json.loads((d / "w.json").read_text()), world)
            self.assertEqual(face_world_spawns.main(args + ["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
