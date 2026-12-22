"""A spawn box over team teleports turned pits: flagged over_pit, then moved out. Run: python3 -P tests/test_spawns_through_teleports.py"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), ROOT]

try:
    import check_spawns as cs  # noqa: E402
    import spawns_through_teleports as st  # noqa: E402
except ModuleNotFoundError as e:  # bsp_read lives in the private game-airdrift checkout, absent in CI
    raise unittest.SkipTest("no game-airdrift checkout (set AIRDRIFT_TOOLS): %s" % e)


class Box:
    """A room 0..256 in map units, open past x = 1000, its floor `floor` high with a pit under the spawn."""

    boxes, grid, disp_grid = [], {}, {}

    def __init__(self, destination=None):
        pit = {"kind": "RESPAWN", "min": [0, 0, 0], "max": [256, 12, 256]}
        if destination:
            pit["destination"] = destination
        self.zones = [pit]
        self.doc = {"zones": self.zones, "spawns": [{"origin": [64.0, 16.0, 64.0], "yaw": 0.0, "team": "blue"}]}

    def _cell(self, p):
        return 0

    def in_solid(self, q):
        return q[0] < 1000 and not all(0 <= c <= 256 for c in q)

    def out_of_bounds(self, q):
        return q[0] > 1200


def world(disabled=False):
    s = st.SCALE
    planes = [[-1, 0, 0, 0], [1, 0, 0, 256 * s], [0, -1, 0, -8 * s], [0, 1, 0, 14 * s], [0, 0, -1, 0], [0, 0, 1, 256 * s]]
    return {"volumes": [{"kind": "teleport", "target": "out", "disabled": disabled, "brushes": [planes]}],
            "destinations": {"out": {"at": [1100 * s, 0.0, 0.0], "yaw": 90.0}}}


class OverPit(unittest.TestCase):
    def test_a_spawn_over_a_pit_that_sends_nowhere(self):
        self.assertEqual(cs.over_pit(Box(), [64, 16, 64]), 12)
        self.assertIsNone(cs.over_pit(Box([1100, 0, 0]), [64, 16, 64]))
        self.assertIsNone(cs.over_pit(Box(), [1100, 16, 64]))

    def test_the_spawn_moves_to_the_teleport_destination(self):
        for disabled in (False, True):
            m = Box()
            self.assertEqual(st.move(m, world(disabled)), 1)
            self.assertEqual(m.doc["spawns"][0], {"origin": [1100.0, 0.0, 0.0], "yaw": 90.0, "team": "blue"})

    def test_a_spawn_over_no_pit_is_left_alone(self):
        self.assertEqual(st.move(Box([1100, 0, 0]), world()), 0)

    def test_a_teleport_the_logic_kills_loses_its_pit_and_keeps_the_spawn(self):
        w = world()
        w["volumes"][0]["targetname"] = "tele_base"
        dead = st.killed({"entities": [{"outputs": [{"input": "Kill", "target": "Tele_Base"}]}]})
        m = Box()
        self.assertEqual(st.drop_dead(m.doc, w, dead), 1)
        self.assertEqual(m.doc["zones"], [])
        self.assertEqual(st.drop_dead(Box().doc, w, set()), 0)


if __name__ == "__main__":
    unittest.main()
