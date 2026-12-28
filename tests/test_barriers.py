"""Team barriers: which team each stops, whose room it takes it from, and what the manifest carries.
Run: python3 -P tests/test_barriers.py"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import synth  # noqa: E402
from gsbsp import barriers, reader  # noqa: E402

BOX = (0, 0, 0, 128, 16, 96)


def load(*entities, **kw):
    world = [{"classname": "worldspawn"}] + list(entities)
    return reader.Bsp("synth.bsp", data=synth.build(entities=world, entity_box=BOX, **kw)).load()


def room(name="room", **keys):
    return dict({"classname": barriers.ROOM, "targetname": name, "model": "*1"}, **keys)


def visualizer(**keys):
    return dict({"classname": barriers.VISUALIZER, "model": "*1", "respawnroomname": "Room"}, **keys)


class Barriers(unittest.TestCase):
    def only(self, bsp, cls=barriers.VISUALIZER):
        rows = [r for r in barriers.barriers(bsp) if r["classname"] == cls]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_a_visualizer_stops_the_other_team(self):
        for team, stopped in (("2", 3), ("3", 2)):
            rec = self.only(load(room(TeamNum=team), visualizer()))
            self.assertEqual((rec["stops"], rec["room"], rec["disabled"]), (stopped, 1, False))

    def test_the_first_room_of_a_name_wins(self):
        self.assertEqual(self.only(load(room(TeamNum="3"), room(TeamNum="2"), visualizer()))["stops"], 2)

    def test_a_room_without_a_team_takes_that_of_a_spawn_inside(self):
        spawn = {"classname": "info_player_teamspawn", "TeamNum": "3", "origin": "64 8 10"}
        self.assertEqual(self.only(load(room(TeamNum="0"), visualizer(), spawn))["stops"], 2)
        far = dict(spawn, origin="900 8 10")
        self.assertEqual(self.only(load(room(TeamNum="z"), visualizer(), far))["stops"], 0)

    def test_not_solid_or_no_room_is_no_barrier(self):
        self.assertEqual(barriers.barriers(load(room(TeamNum="2"), visualizer(solid_to_enemies="0"))), [])
        self.assertEqual(barriers.barriers(load(room("other", TeamNum="2"), visualizer())), [])

    def test_a_wall_stops_the_team_it_names(self):
        wall = {"classname": "func_team_wall", "blockteam": "3", "model": "*1", "StartDisabled": "1"}
        rec = self.only(load(wall), "func_team_wall")
        self.assertEqual((rec["stops"], rec["disabled"]), (3, True))
        block = {"classname": "func_teamblocker", "TeamNum": "2", "model": "*1", "parentname": "lift"}
        rec = self.only(load(block), "func_teamblocker")
        self.assertEqual((rec["stops"], rec["parentname"]), (2, "lift"))

    def test_brushes_are_metres_in_godot_axes(self):
        planes = self.only(load(room(TeamNum="2"), visualizer()))["brushes"][0]
        inside = lambda p: all(p[0] * a + p[1] * b + p[2] * c <= d + 1e-6 for a, b, c, d in planes)  # noqa: E731
        s = barriers._units.VISUAL
        self.assertTrue(inside((64 * s, 48 * s, -8 * s)))
        self.assertFalse(inside((64 * s, 48 * s, 8 * s)))
        self.assertFalse(inside((64 * s, 100 * s, -8 * s)))


if __name__ == "__main__":
    unittest.main()
