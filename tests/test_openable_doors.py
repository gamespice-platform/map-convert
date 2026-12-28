"""openable_doors: the doors a map opens in play, and not its bhop blocks. Run: python3 -P tests/test_openable_doors.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import movers  # noqa: E402


def door(name, flags="0"):
    return {"classname": "func_door", "targetname": name, "spawnflags": flags}


class Openable(unittest.TestCase):
    def test_trigger_opened_and_tall_touch_doors_only(self):
        spawn, gate, block, keypad = door("spawn_door"), door("", "1024"), door("", "1024"), door("vault")
        trigger = {"classname": "trigger_multiple", "OnStartTouch": "spawn_door,Open,,0,-1"}
        heights = {id(gate): 128.0, id(block): 16.0}
        got = movers.openable_doors([spawn, gate, block, keypad, trigger], lambda e: heights.get(id(e), 128.0))
        self.assertEqual([id(e) for e in got], [id(spawn), id(gate)])


if __name__ == "__main__":
    unittest.main()
