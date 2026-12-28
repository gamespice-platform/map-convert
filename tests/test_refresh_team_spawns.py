import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gsbsp import controlpoints as cps, units  # noqa: E402
from tools import refresh_team_spawns as tool  # noqa: E402


def spawn(x, **keys):
    return {"classname": "info_player_teamspawn", "origin": "%d 0 0" % x, **keys}


ENTITIES = [
    spawn(0, TeamNum="2"),
    spawn(1000, TeamNum="3"),
    spawn(2000, TeamNum="2", StartDisabled="1"),
    spawn(3000, TeamNum="0", round_redspawn="b"),
    spawn(4000, TeamNum="0", round_bluespawn="b"),
    spawn(5000, TeamNum="0"),
]


def data(entities):
    doc = {"entities": [{"classname": e["classname"], "pairs": [[k, v] for k, v in e.items() if k != "classname"]} for e in entities]}
    world = {"spawns": [{"classname": e["classname"], "yaw": 90.0, "at": [int(e["origin"].split()[0]) * units.VISUAL, 0.0, 0.0]} for e in entities]}
    return world, doc


class Refresh(unittest.TestCase):
    def test_sides(self):
        sides = cps.spawn_sides(ENTITIES)
        self.assertEqual({i: s for i, (s, _l) in sides.items()}, {0: "red", 1: "blue", 2: "red", 3: "red", 4: "blue"})
        self.assertTrue(sides[2][1])

    def test_adds_only_the_missing_ones_at_the_end(self):
        world, doc = data(ENTITIES[:3])
        have = [{"origin": [0, 0, 0], "yaw": 0.0, "team": "red"}, {"origin": [1000, 0, 0], "yaw": 0.0, "team": "blue"}]
        new = tool.missing({"spawns": have}, world, doc)
        self.assertEqual([(s["origin"][0], s["team"], s["later"]) for s in new], [(2000.0, "red", True)])
        self.assertEqual(tool.missing({"spawns": have + new}, world, doc), [])

    def test_a_map_without_sides_is_left_alone(self):
        world, doc = data(ENTITIES[:3])
        self.assertEqual(tool.missing({"spawns": [{"origin": [0, 0, 0]}]}, world, doc), [])


if __name__ == "__main__":
    unittest.main()
