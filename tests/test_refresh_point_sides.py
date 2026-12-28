"""tools/refresh_point_sides.py brings a world's control points up to the rules of gsbsp.controlpoints, and check_control_points
counts only the spawns in use when the round starts."""
import importlib.util
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool, checker = _load("refresh_point_sides"), _load("check_control_points")


def spawn(team, y, point):
    return {"classname": "info_player_teamspawn", "TeamNum": team, "origin": "0 %d 0" % y, "controlpoint": point}


# red starts at y 1000; each side also has a spawn at the far point, for when it has taken it
ENTITIES = [{"classname": "team_control_point", "targetname": "blue_end", "point_index": "1", "point_default_owner": "3", "origin": "0 0 0"},
            {"classname": "team_control_point", "targetname": "red_end", "point_index": "2", "point_default_owner": "2", "origin": "0 1000 0"},
            spawn("2", 1100, "red_end"), spawn("2", 50, "blue_end"), spawn("3", -100, "blue_end"), spawn("3", 950, "red_end")]
DOC = {"entities": [{"index": i, "classname": e["classname"], "pairs": [list(p) for p in e.items()]} for i, e in enumerate(ENTITIES)]}


def world(**red):
    return {"control_points": [dict({"id": 1, "index": 1, "order": 0, "owner": "red", "position": [0.0, 0.0, 0.0]}),
                               dict({"id": 2, "index": 2, "order": 1, "owner": "blue", "position": [0.0, 0.0, -19.05]}, **red)]}


class RefreshPointSides(unittest.TestCase):
    def test_a_line_the_wrong_way_round_is_turned(self):
        w = world()
        self.assertEqual(len(tool.refresh(w, DOC)), 2)
        self.assertEqual([(p["id"], p["order"], p["owner"], p["entity"]) for p in w["control_points"]], [(2, 0, "red", 1), (1, 1, "blue", 0)])
        self.assertEqual(tool.refresh(w, DOC), [])

    def test_a_point_no_entity_stands_for_leaves_the_world_alone(self):
        w = world(position=[3.0, 0.0, 3.0])
        self.assertEqual(tool.refresh(w, DOC), [])
        self.assertEqual(w, world(position=[3.0, 0.0, 3.0]))


class SpawnsAtTheStart(unittest.TestCase):
    def test_a_spawn_of_a_later_point_does_not_count(self):
        spawns = [{"origin": [0.0, 0.0, z], "team": t} for t, z in (("red", -1100.0), ("red", -50.0), ("blue", 100.0), ("blue", -950.0))]
        now = checker.at_start(spawns, ENTITIES)
        self.assertEqual({t: [s["origin"][2] for s in v] for t, v in now.items()}, {"red": [-1100.0], "blue": [100.0]})
        self.assertEqual(len(checker.at_start(spawns, [])["red"]), 2)


if __name__ == "__main__":
    unittest.main()
