"""find_closing_hulls: props on a cut stretch. Run: python3 -P tests/test_find_closing_hulls.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import find_closing_hulls as fch  # noqa: E402

AXES = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


def box(size, at):
    return [size, at] + AXES


class Closing(unittest.TestCase):
    # 5 hangs overhead, 7 is floor to step on, 9 stands elsewhere
    boxes = {3: [box([1, 1, 1], [0, 0.5, 0])], 5: [box([1, 1, 1], [0, 4, 0])], 7: [box([2, 0.05, 2], [0, 0.02, 0])],
             9: [box([1, 1, 1], [5, 0.5, 0])]}

    def test_only_props_a_body_on_the_line_touches(self):
        self.assertEqual(fch.closers(self.boxes, [[[0.9, 0, 0]], [[20, 0, 0]]]), [{3}, set()])
        self.assertEqual(fch.closers(self.boxes, [[[0.9, 0, 0]]], skip={3}), [set()])

    def test_greedy_covers_every_stretch_and_counts_the_bare(self):
        self.assertEqual(fch.greedy([{1, 2}, {2, 3}, {4}, set()]), ([2, 4], 1))


if __name__ == "__main__":
    unittest.main()
