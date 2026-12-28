"""The inventory's counting and its state of a class (tools/io_inventory.py)."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import io_inventory as inv  # noqa: E402
from gsbsp import classes  # noqa: E402


def ent(cls, name="", outputs=()):
    return {"classname": cls, "targetname": name, "outputs": [{"output": o, "target": t, "input": i} for o, t, i in outputs]}


class Inventory(unittest.TestCase):
    def test_counts_maps_not_entities(self):
        maps = {"cp-a": [ent("func_respawnroom"), ent("func_door", "door_1"), ent("func_door", "door_2"),
                         ent("trigger_multiple", "", [("OnStartTouchAll", "door*", "Open"), ("OnStartTouchAll", "!activator", "Kill")])],
                "x": [ent("func_door")]}
        games, used, sent, raised = inv.count(maps)
        self.assertEqual((games["tf"], games["other"]), (1, 1))
        self.assertEqual(sum(used["func_door"].values()), 2)
        self.assertEqual(sent[("func_door", "open")], {"cp-a"})
        self.assertEqual(sent[("(the player)", "kill")], {"cp-a"})
        self.assertEqual(raised[("trigger_multiple", "onstarttouchall")], {"cp-a"})

    def test_curated_row_wins_and_prefix_applies(self):
        table = inv.curated()
        self.assertEqual(inv.state_of("func_respawnroomvisualizer", table, set())[0], "partial")
        self.assertEqual(inv.state_of("tf_logic_koth", table, set())[0], "dropped")

    def test_unanswered_input_makes_a_class_partial(self):
        self.assertEqual(inv.state_of("light", {}, set())[0], "works")
        self.assertEqual(inv.state_of("light", {}, {"setpattern"})[0], "partial")

    def test_every_curated_class_is_decided(self):
        for c in inv.curated():
            self.assertIsNotNone(classes.treatment(c.rstrip("*") + ("x" if c.endswith("*") else ""))[0], c)


if __name__ == "__main__":
    unittest.main()
