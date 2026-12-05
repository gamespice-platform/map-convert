"""A prop parented to a mover rides it: it keeps no solid of its own and names the mover (cp_lost's spawn doors, a
prop_dynamic door on a func_door, stayed solid in the doorway after the door slid open).
Run: python3 -P tests/test_prop_followers.py"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import movers, standins  # noqa: E402

DOOR = "models/props_gameplay/door_slide_large_door.mdl"


class FakeBsp:
    def __init__(self, entities):
        self.entities = entities

    def static_props(self):
        return []


def entities():
    return [
        {"classname": "worldspawn"},
        {"classname": "func_door", "targetname": "spawn_door", "model": "*1"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "0 0 0", "solid": "6", "parentname": "spawn_door"},
        {"classname": "info_target", "targetname": "hinge", "parentname": "spawn_door"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "64 0 0", "solid": "6", "parentname": "hinge"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "128 0 0", "solid": "6"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "192 0 0", "solid": "6", "parentname": "lamp"},
        {"classname": "prop_dynamic", "targetname": "lamp", "model": DOOR, "origin": "256 0 0"},
    ]


class Followers(unittest.TestCase):
    def test_parent_chain_reaches_the_mover_through_still_parents(self):
        self.assertEqual(movers.followers(entities()), {2: 1, 3: 1, 4: 1})

    def test_riding_props_drop_their_solid_and_name_the_mover(self):
        shaped = {DOOR: {"stand_in": "lib/door", "centre": [0.0, 0.0, 0.0], "base": 0.0, "turns": 0, "size": 3.3}}
        out = standins.placements(FakeBsp(entities()), shaped=shaped, packed={})
        by_x = {round(r["at"][0], 2): r for r in out}
        self.assertEqual(sorted(by_x), [0.0, 1.22, 2.44, 3.66, 4.88])
        for x in (0.0, 1.22):
            self.assertEqual(by_x[x].get("follows"), 1, by_x[x])
            self.assertNotIn("solid", by_x[x])
        for x in (2.44, 3.66):                       # unparented, and parented to a prop that never moves
            self.assertEqual(by_x[x].get("solid"), 6, by_x[x])
            self.assertNotIn("follows", by_x[x])


if __name__ == "__main__":
    unittest.main()
