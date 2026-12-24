"""What a regeneration may not lose from a world manifest (tools/keep_world_fields.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import keep_world_fields as kept  # noqa: E402


class KeepWorldFields(unittest.TestCase):
    def test_vehicle_pads_survive(self):
        pads = [{"id": "a", "vehicle": "jeep", "pos": [1, 2, 3]}]
        new = {"spawns": [1]}
        self.assertEqual(kept.keep({"vehicle_pads": pads, "spawns": [1]}, new), ["vehicle_pads"])
        self.assertEqual(new["vehicle_pads"], pads)

    def test_a_world_without_them_gets_none(self):
        new = {}
        self.assertEqual(kept.keep({"vehicle_pads": []}, new), [])
        self.assertEqual(new, {})

    def test_fields_of_the_bin_are_refused(self):
        with self.assertRaises(ValueError):
            kept.keep({}, {}, ("surfaces",))


if __name__ == "__main__":
    unittest.main()
