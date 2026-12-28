"""tools/refresh_door_state.py brings a world's movers up to the rules of gsbsp.movers from its entity document."""
import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("refresh_door_state", Path(__file__).resolve().parent.parent / "tools/refresh_door_state.py")
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


def doc(*entities):
    return {"entities": [{"index": i, "classname": c, "pairs": [["classname", c]] + [list(p) for p in keys.items()]} for i, (c, keys) in enumerate(entities)]}


class RefreshDoorState(unittest.TestCase):
    def test_a_shot_button_is_no_longer_pressed_by_hand(self):
        world = {"movers": [{"entity": 0, "classname": "func_button", "use": True, "touch": False, "toggle": False, "locked": False, "start_open": False}]}
        changed = tool.refresh(world, doc(("func_button", {"spawnflags": "512"})))
        self.assertEqual([c[0] for c in changed], [0])
        self.assertFalse(world["movers"][0]["use"])
        self.assertEqual(tool.refresh(world, doc(("func_button", {"spawnflags": "512"}))), [])

    def test_spawnpos_opens_a_door_and_other_classes_are_left(self):
        world = {"movers": [{"entity": 0, "classname": "func_door", "start_open": False}, {"entity": 1, "classname": "func_tracktrain"}]}
        tool.refresh(world, doc(("func_door", {"spawnpos": "1"}), ("func_tracktrain", {})))
        self.assertTrue(world["movers"][0]["start_open"])
        self.assertEqual(world["movers"][1], {"entity": 1, "classname": "func_tracktrain"})

    def test_a_lip_larger_than_the_door_sends_it_the_other_way(self):
        door = {"entity": 0, "classname": "func_door", "distance": 0.0, "speed": 11.43, "travel_time": 0.0, "direction": [0.0, -1.0, 0.0],
                "mins": [0.0, 0.0, 0.0], "maxs": [0.1524, 2.4384, 2.4384]}
        world = {"units": {"metres_per_unit": 0.01905}, "movers": [door]}
        tool.refresh(world, doc(("func_door", {"movedir": "90 0 0", "lip": "256"})))
        self.assertAlmostEqual(door["distance"], (256 - 126) * 0.01905, 3)
        self.assertEqual([round(v) for v in door["direction"]], [0, 1, 0])

    def test_a_document_of_another_map_is_refused(self):
        with self.assertRaises(ValueError):
            tool.refresh({"movers": [{"entity": 0, "classname": "func_door"}]}, doc(("func_button", {})))


if __name__ == "__main__":
    unittest.main()
