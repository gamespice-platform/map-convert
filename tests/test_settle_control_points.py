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

    def test_owner_and_order_follow_the_world(self):
        doc = {"control_points": [{"id": 1, "index": 1, "owner": "red", "order": 0}, {"id": 2, "index": 2, "owner": "blue", "order": 1}]}
        world = {"control_points": [{"id": 2, "owner": "red", "order": 0}, {"id": 1, "owner": "blue", "order": 1}]}
        self.assertEqual(sc.match_sides(doc, world), [1, 2])
        self.assertEqual([(p["id"], p["owner"], p["order"]) for p in doc["control_points"]], [(2, "red", 0), (1, "blue", 1)])
        self.assertEqual(sc.match_sides(doc, world), [])

    def test_one_defender_on_the_whole_line_follows_the_world(self):
        doc = {"control_points": [{"id": 1, "index": 1, "owner": "red", "order": 0}, {"id": 7, "index": 7, "owner": "", "order": 1}]}
        world = {"control_points": [{"id": 7, "owner": "red", "order": 0}, {"id": 1, "owner": "", "order": 1}]}
        self.assertEqual(sc.match_sides(doc, world), [1, 7])
        self.assertEqual([p["id"] for p in doc["control_points"]], [7, 1])

    def test_sides_stay_when_the_points_differ(self):
        doc = {"control_points": [{"id": 1, "owner": "red", "order": 0}]}
        self.assertEqual(sc.match_sides(doc, {"control_points": [{"id": 9, "owner": "blue", "order": 0}]}), [])
        self.assertEqual(doc["control_points"][0]["owner"], "red")


if __name__ == "__main__":
    unittest.main()
