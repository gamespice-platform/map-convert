"""check_spawns: a func_door's volume is passable for the sealed flood, and stacked spawns match by floor. Run: python3 -P tests/test_check_spawns_doors.py"""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), ROOT]

try:
    import check_spawns  # noqa: E402
except ModuleNotFoundError as e:  # bsp_read lives in the private game-airdrift checkout, absent in CI
    raise unittest.SkipTest("no game-airdrift checkout (set AIRDRIFT_TOOLS): %s" % e)


def bsp(ents, bounds):
    return types.SimpleNamespace(entities=ents, model_bounds=lambda i: bounds[i])


class Door(unittest.TestCase):
    def test_origin_brush_door_box_in_godot_axes(self):
        e = {"classname": "func_door", "model": "*1", "origin": "0 2064 64"}
        box = check_spawns.door_boxes(bsp([e], {1: ((-96, -64, -16), (96, 64, 16))}))[0]
        self.assertEqual((box["min"], box["max"]), ([-96.0, 48.0, -2128.0], [96.0, 80.0, -2000.0]))

    def test_other_brush_entities_are_not_doors(self):
        e = {"classname": "func_wall", "model": "*1"}
        self.assertEqual(check_spawns.door_boxes(bsp([e], {1: ((0, 0, 0), (1, 1, 1))})), [])


class Stacked(unittest.TestCase):
    def test_of_two_source_spawns_on_one_spot_the_one_on_the_same_floor_matches(self):
        src = [([48.0, -500.0, 144.0], "red", False), ([48.0, -396.0, 144.0], "blue", False)]
        self.assertEqual([check_spawns.nearest_source(src, [48.2, y, 144.0])[1] for y in (-519.0, -415.0)], ["red", "blue"])


if __name__ == "__main__":
    unittest.main()
