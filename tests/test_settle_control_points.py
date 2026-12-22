import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import settle_control_points as sc  # noqa: E402


class Settle(unittest.TestCase):
    def test_only_a_point_in_solid_takes_the_source_position(self):
        doc = {"control_points": [{"id": 0, "position": [0, 0, 0], "origin": [0, 0, 0]},
                                  {"id": 1, "position": [500, 0, 0], "origin": [500, 0, 0]}]}
        world = {"control_points": [{"id": 0, "position": [0.0, 1.905, 0.0]}, {"id": 1, "position": [1.905, 0.0, 0.0]}]}
        moved = sc.settle(doc, world, lambda at: at != [0, 0, 0])
        self.assertEqual(moved, [0])
        self.assertEqual(doc["control_points"][0]["origin"], [0.0, 100.0, 0.0])
        self.assertEqual(doc["control_points"][1]["position"], [500, 0, 0])


if __name__ == "__main__":
    unittest.main()
