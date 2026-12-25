"""No survivor starts deep under water: wet starts are dropped, or moved to dry ground when too few remain."""
import unittest

from test_zombie_teleports import I

WATER = [{"at": [0.0, -5.0, 0.0], "size": [20.0, 10.0, 20.0]}]  # surface at y = 0


@unittest.skipIf(I is None, "no adapter")
class DrySpawns(unittest.TestCase):
    def test_wet_start_is_dropped_when_enough_remain(self):
        spawns = [{"at": [30.0, 0.1, 0.0]}, {"at": [0.0, -8.0, 0.0]}, {"at": [0.0, -0.4, 0.0]}]
        self.assertEqual(I.dry_spawns(spawns, WATER, 2, []), [spawns[0], spawns[2]])  # ankle deep stays

    def test_wet_start_moves_to_the_nearest_dry_ground(self):
        out = I.dry_spawns([{"at": [0.0, -3.0, 0.0], "yaw": 90}], WATER, 1, [[1.0, -4.0, 0.0], [12.0, 0.0, 0.0]])
        self.assertEqual(out, [{"at": [12.0, 0.1, 0.0], "yaw": 90}])


if __name__ == "__main__":
    unittest.main()
