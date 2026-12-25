"""A trigger_teleport between two nav floors becomes a nav.teleports row; one that lands on no floor does not."""
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "adapters", "zombie-zone-maps")]
os.environ.setdefault("GSBSP_PATH", ROOT)

sys.path.append(os.path.join(os.path.dirname(ROOT), "zombie-zone-maps", "tools"))
try:
    import import_bsp as I  # noqa: E402
except ImportError:
    I = None


def source(dest):
    """One 128-unit teleport at the origin sending to `dest` (Source units)."""
    return types.SimpleNamespace(doc={
        "models": [{"index": 1, "mins": [-64.0, -64.0, 0.0], "maxs": [64.0, 64.0, 96.0]}],
        "entities": [
            {"index": 0, "classname": "trigger_teleport", "model_index": 1, "origin": [0.0, 0.0, 0.0],
             "keys": {"classname": "trigger_teleport", "target": "out"}},
            {"index": 1, "classname": "info_teleport_destination",
             "keys": {"classname": "info_teleport_destination", "targetname": "out", "origin": "%g %g %g" % dest}},
        ]})


@unittest.skipIf(I is None, "zombie-zone-maps is not checked out beside this repository")
class Teleports(unittest.TestCase):
    def setUp(self):
        k = I.S
        self.floors = [[-200 * k, -200 * k, 200 * k, 200 * k, 0.0], [800 * k, -200 * k, 1200 * k, 200 * k, 2.0]]

    def test_pad_and_destination_stand_on_floors(self):
        rows = I.teleport_links(source((1000.0, 0.0, 2.0 / I.S + 16.0)), self.floors, 0.0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:3], [0.0, 0.0, 0.0])
        self.assertAlmostEqual(rows[0][3], 1000.0 * I.S, places=2)
        self.assertEqual(rows[0][4], 2.0)

    def test_destination_off_the_floor_gives_no_link(self):
        self.assertEqual(I.teleport_links(source((3000.0, 0.0, 64.0)), self.floors, 0.0), [])


if __name__ == "__main__":
    unittest.main()
