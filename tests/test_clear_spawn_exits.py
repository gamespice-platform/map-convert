import importlib.util
import os
import unittest

_spec = importlib.util.spec_from_file_location("clear_spawn_exits", os.path.join(os.path.dirname(__file__), "..", "tools", "clear_spawn_exits.py"))
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def doc(near_x, length=4.0):
    return {"spawns": [{"at": [-4, 1, 1]}],
            "movers": [{"classname": "func_door", "mins": [-0.05, 0, 0], "maxs": [0.05, 2.4, 2.0]}],
            "props": [{"stand_in": "lib/tank", "solid": 6, "bounds": {"at": [near_x + length / 2, 1, 1], "box": [length, 2, 2.4], "yaw": 0.0}}]}


class ClearSpawnExits(unittest.TestCase):
    def test_shallow_box_is_trimmed_to_the_corridor(self):
        d = doc(1.3)
        self.assertEqual(tool.clear(d), 1)
        c = d["props"][0]["collide"]
        self.assertAlmostEqual(c["at"][0] - c["box"][0] / 2, tool.CLEAR, places=3)
        self.assertEqual(tool.clear(d), 0)

    def test_deep_box_stays(self):
        d = doc(0.5)
        self.assertEqual(tool.clear(d), 0)
        self.assertNotIn("collide", d["props"][0])

    def test_open_doorway_stays(self):
        d = doc(1.3)
        d["props"][0]["bounds"]["box"][2] = 0.6
        self.assertEqual(tool.clear(d), 0)


if __name__ == "__main__":
    unittest.main()
