"""bake_ffa_spawns finds free-for-all sites on the floor a world's hulls make, clear of walls, and none where there is no floor.
Run: python3 -P tests/test_bake_ffa_spawns.py
"""

import math
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import bake_ffa_spawns as bake  # noqa: E402


def box_world(boxes):
    """A world doc and blob of solid axis-aligned boxes [(lo, hi)] in metres."""
    blob, hulls = b"", []
    for lo, hi in boxes:
        pts = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        planes = [(1, 0, 0, hi[0]), (-1, 0, 0, -lo[0]), (0, 1, 0, hi[1]), (0, -1, 0, -lo[1]), (0, 0, 1, hi[2]), (0, 0, -1, -lo[2])]
        hulls.append({"kind": "solid", "entity": None, "point_count": 8, "point_offset": len(blob), "plane_count": 6,
                      "plane_offset": len(blob) + 96})
        blob += struct.pack("<24f", *[c for p in pts for c in p]) + struct.pack("<24f", *[c for p in planes for c in p])
    return {"hulls": hulls, "props": []}, blob


# a 20 x 20 m slab with its top at y = 0 and a 4 m wall across its middle (x from 9.5 to 10.5, z from 0 to 14)
SLAB = [((0, -1, 0), (20, 0, 20)), ((9.5, 0, 0), (10.5, 4, 14))]


def spawn(x, z):
    return {"origin": [x / bake.SCALE, 0.0, z / bake.SCALE], "yaw": 0.0}


# eight own spawns on the slab, the least bake_ffa_spawns trusts as proof the hulls carry the floor (MIN_SEATED)
SEATED = [spawn(x, z) for x in (2, 5, 8) for z in (2, 5, 8)][:bake.MIN_SEATED]


class Bake(unittest.TestCase):
    def test_sites_stand_on_the_floor_clear_of_the_wall_and_apart(self):
        world, blob = box_world(SLAB)
        rows, wrows, cells = bake.bake({"spawns": SEATED}, world, blob, len(SEATED) + 11)
        self.assertGreater(cells, 100)
        self.assertEqual(len(rows), 11)
        self.assertEqual(len(wrows), 11)
        pts = [tuple(r["at"]) for r in wrows]
        for x, y, z in pts:
            self.assertAlmostEqual(y, 0.0, delta=0.1)
            self.assertFalse(9.5 - bake.CLEAR < x < 10.5 + bake.CLEAR and z < 14 + bake.CLEAR, (x, z))
        for i, a in enumerate(pts):
            for b in pts[i + 1:]:
                self.assertGreater(math.dist(a, b), bake.MIN_GAP)
        self.assertEqual(rows[0]["origin"][1], round(wrows[0]["at"][1] / bake.SCALE, 1))

    def test_too_few_spawns_on_the_hulls_bake_none(self):
        # one seated spawn proves nothing about the rest of the map: the game's runtime search stays right for it
        world, blob = box_world(SLAB)
        self.assertEqual(bake.bake({"spawns": [spawn(3, 3)]}, world, blob, 12)[0], [])

    def test_a_map_with_enough_spawns_bakes_none(self):
        world, blob = box_world(SLAB)
        self.assertEqual(bake.bake({"spawns": [spawn(3, 3), spawn(15, 15)]}, world, blob, 2)[0], [])

    def test_target_zero_bakes_none(self):
        world, blob = box_world(SLAB)
        self.assertEqual(bake.bake({"spawns": [spawn(3, 3)]}, world, blob, 0)[0], [])

    def test_spawns_with_no_floor_in_the_hulls_bake_none(self):
        world, blob = box_world([((40, -1, 40), (45, 0, 45)), ((0, 5, 0), (1, 6, 1))])
        self.assertEqual(bake.bake({"spawns": [spawn(3, 3)]}, world, blob, 12)[0], [])

    def test_a_floor_thinner_than_a_sampling_step_counts(self):
        world, blob = box_world([((0, -0.02, 0), (20, 0, 20))])
        self.assertEqual(len(bake.bake({"spawns": SEATED}, world, blob, len(SEATED) + 5)[0]), 5)

    def test_colliding_terrain_is_floor_and_other_drawn_mesh_is_not(self):
        pts = [(0, 0, 0), (20, 0, 0), (0, 0, 20), (20, 0, 20)]
        blob = struct.pack("<12f", *[c for p in pts for c in p]) + struct.pack("<6I", 0, 2, 1, 1, 2, 3)
        s = {"vertex_count": 4, "position_offset": 0, "index_count": 6, "index_offset": 48, "entity": None, "displacement": True, "collide": True}
        self.assertEqual(len(bake.bake({"spawns": SEATED}, {"surfaces": [s]}, blob, len(SEATED) + 5)[0]), 5)
        self.assertEqual(bake.bake({"spawns": SEATED}, {"surfaces": [dict(s, collide=False)]}, blob, len(SEATED) + 5)[0], [])

    def test_a_spawn_hanging_over_its_floor_seeds_it(self):
        world, blob = box_world(SLAB)
        high = [dict(s, origin=[s["origin"][0], 1.4 / bake.SCALE, s["origin"][2]]) for s in SEATED]
        rows, wrows, _ = bake.bake({"spawns": high}, world, blob, len(SEATED) + 5)
        self.assertEqual(len(rows), 5)
        self.assertAlmostEqual(wrows[0]["at"][1], 0.0, delta=0.01)

    def test_a_solid_prop_blocks_its_measured_body_not_a_column_of_its_longest_side(self):
        world, blob = box_world(SLAB)
        world["props"] = [{"solid": 6, "size": 12.0, "at": [5, 0, 9.5], "collide": {"box": [12.0, 0.3, 0.3], "at": [5, 0.15, 9.5], "yaw": 0.0}}]
        self.assertEqual(len(bake.bake({"spawns": SEATED}, world, blob, len(SEATED) + 5)[0]), 5)
        s = bake.Solids(world, blob)
        self.assertIsNotNone(s.cast((5, 0.1, 5), (5, 0.1, 12)))
        self.assertIsNone(s.cast((5, 0.5, 5), (5, 0.5, 12)))

    def test_a_turned_prop_body_is_met_where_it_stands(self):
        s = bake.Solids({"props": [{"solid": 6, "collide": {"box": [4.0, 1.0, 0.2], "at": [10, 0.5, 10], "yaw": 90.0}}]}, b"")
        self.assertIsNotNone(s.cast((8, 0.5, 11.5), (12, 0.5, 11.5)))
        self.assertIsNone(s.cast((11.5, 0.5, 8), (11.5, 0.5, 12)))

    def test_apply_writes_and_removes_the_key(self):
        doc = {}
        bake.apply(doc, "ffa_spawns", [{"yaw": 1.0}])
        self.assertEqual(doc["ffa_spawns"], [{"yaw": 1.0}])
        bake.apply(doc, "ffa_spawns", [])
        self.assertNotIn("ffa_spawns", doc)


if __name__ == "__main__":
    unittest.main()
