"""tools/bake_prop_hulls.py: a stock prop's boxes go into a manifest's hull table, and what must stay open stays open.

Run: python3 -P tests/test_bake_prop_hulls.py"""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import bake_prop_hulls as B  # noqa: E402

AXES = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


def box(at, size=(2.0, 1.0, 12.0)):
    return [list(size), list(at)] + AXES


def prop(at, stand_in="lib/car", solid=6, **more):
    return dict({"at": list(at), "stand_in": stand_in, "solid": solid}, **more)


def manifest(**more):
    return dict({"id": "m", "spawns": [], "collision": {"hull_offset": 8, "hull_count": 1, "prop_hulls": 0,
                 "displacement_vertex_offset": 24, "displacement_index_offset": 27}}, **more)


BLOB = b"RENDERED" + struct.pack("<I3f", 1, 1.0, 2.0, 3.0) + b"DISP__"


class BakePropHulls(unittest.TestCase):
    def test_a_car_becomes_a_hull_after_the_maps_own(self):
        m = manifest()
        hulls, left = B.prop_hulls({"props": [prop((0, 1, 0))]}, m, {0: [box((0, 1, 0))]})
        self.assertEqual((len(hulls), sum(left.values())), (1, 0))
        out, col = B.bake(m, BLOB, hulls), m["collision"]
        self.assertEqual(out[:24], BLOB[:24])
        self.assertEqual((col["hull_count"], col["prop_hulls"]), (2, 1))
        self.assertEqual(struct.unpack_from("<I", out, 24)[0], 8)
        top = max(struct.unpack_from("<3f", out, 28 + 12 * i)[1] for i in range(8)) * B.SCALE
        self.assertAlmostEqual(top, 1.5, places=4)
        self.assertEqual(out[col["displacement_vertex_offset"]:], b"DISP__")
        self.assertEqual(col["displacement_index_offset"] - col["displacement_vertex_offset"], 3)

    def test_running_it_again_replaces_its_own_hulls(self):
        m = manifest()
        one = B.bake(m, BLOB, [B.corners(box((0, 1, 0)))] * 3)
        self.assertEqual(B.bake(m, one, [B.corners(box((0, 1, 0)))] * 3), one)
        self.assertEqual(m["collision"]["hull_count"], 4)
        self.assertEqual(B.bake(m, one, []), BLOB)

    def test_the_maps_own_hulls_stay_and_are_not_doubled(self):
        m = manifest()
        car, crate = box((0, 1, 0)), box((20, 1, 0), (0.5, 0.5, 0.5))
        blob = B.bake(m, BLOB, [B.corners(car), B.corners(crate)])
        del m["collision"]["stock_prop_hulls"]          # as the importer writes them: from the map's own models
        own = B.own_hulls(m, blob)
        self.assertEqual(len(own), 2)
        self.assertAlmostEqual(own[0][1][2], 6.0, places=4)
        world = {"props": [prop((0, 1, 0)), prop((20, 1, 0)), prop((40, 1, 0))]}
        boxes = {0: [car], 1: [box((20, 1, 0))], 2: [box((40, 1, 0))]}
        hulls, left = B.prop_hulls(world, m, boxes, own)
        self.assertEqual((len(hulls), dict(left)), (2, {"with the map's own hull": 1}))     # the crate is in a car
        out = B.bake(m, blob, hulls)
        col = m["collision"]
        self.assertEqual((col["hull_count"], col["prop_hulls"], col["stock_prop_hulls"]), (5, 4, 2))
        self.assertEqual(B.own_hulls(m, out), own)
        self.assertEqual(B.bake(m, out, hulls), out)

    def test_doors_spawns_and_rampless_stairs_stay_open(self):
        world = {"movers": [{"classname": "func_door", "mins": [9, 0, -1], "maxs": [11, 3, 1]}],
                 "props": [prop((10, 1, 0)), prop((0, 0.5, 0)), prop((30, 0, 0), "lib/stairs_none"), prop((40, 0, 0)),
                           prop((50, 0, 0), solid=0)]}
        m = manifest(spawns=[{"origin": [0, 0, 0]}])
        boxes = {0: [box((10, 1, 0))], 1: [box((0, 0.5, 0))], 2: [box((30, 0, 0))], 3: []}
        hulls, left = B.prop_hulls(world, m, boxes)
        self.assertEqual(hulls, [])
        self.assertEqual(dict(left), {"on a door": 1, "over a spawn": 1, "staircase with no ramp": 1, "no box": 1})

    def test_a_door_frame_stays_open_whatever_it_is_drawn_as(self):
        jamb, leaf = box((0.6, 1, 0), (0.1, 2.0, 0.1)), box((0, 1, 0), (1.0, 2.0, 0.1))
        bounds = {"at": [0, 1, 0], "box": [1.3, 2.0, 0.1]}
        frame = prop((0, 0, 0), model="models/x/doorframe_06a.mdl", bounds=bounds)
        hulls, left = B.prop_hulls({"props": [frame, frame]}, manifest(), {0: [jamb, leaf], 1: [jamb]})
        self.assertEqual((len(hulls), dict(left)), (1, {"across a doorway": 1}))     # no handle left standing in the opening
        door = prop((0, 0, 0), model="models/x/doorframe_01_door_01.mdl", bounds=bounds)
        self.assertEqual(len(B.prop_hulls({"props": [door]}, manifest(), {0: [leaf]})[0]), 1)

    def test_a_prop_round_a_control_point_is_left_out(self):
        m = manifest(control_points=[{"position": [0, 0, 0]}])
        world = {"props": [prop((0, 0.5, 0)), prop((50, 0.5, 0))]}
        hulls, left = B.prop_hulls(world, m, {0: [box((0, 0.5, 0))], 1: [box((50, 0.5, 0))]})
        self.assertEqual((len(hulls), dict(left)), (1, {"over a control point": 1}))

    def test_a_prop_that_closes_a_way_is_left_out(self):
        world = {"props": [prop((0, 1, 0)), prop((40, 1, 0))]}
        boxes = {0: [box((0, 1, 0))], 1: [box((40, 1, 0))]}
        hulls, left = B.prop_hulls(world, manifest(), boxes, closing=[1])
        self.assertEqual((hulls, dict(left)), ([B.corners(boxes[0][0])], {"closing a way": 1}))

    def test_a_free_for_all_spawn_gives_way_to_the_prop(self):
        m = manifest(ffa_spawns=[{"origin": [0, 0, 0]}, {"origin": [1000, 0, 0]}])
        self.assertEqual(B.clear_ffa(m, {0: [box((0, 0.5, 0))]}), 1)
        self.assertEqual(m["ffa_spawns"], [{"origin": [1000, 0, 0]}])

    def test_a_tilted_prop_and_one_at_head_height_block_a_spawn(self):
        feet = (0.0, 0.0, 0.0)
        # Lying on its side: its own y axis is the world's x, so the body reaches 0.3 m along it and 0.75 m along its x.
        lying = [[1.0, 1.0, 1.0], [0.7, 0.85, 0.0], [0, 1, 0], [-1, 0, 0], [0, 0, 1]]
        self.assertTrue(B.blocks(lying, feet))
        self.assertFalse(B.blocks([lying[0], [0.9, 0.85, 0.0]] + lying[2:], feet))
        self.assertTrue(B.blocks(box((0, 1.8, 0), (1.0, 0.5, 1.0)), feet))
        self.assertFalse(B.blocks(box((0, 1.9, 0), (1.0, 0.5, 1.0)), feet))
        self.assertFalse(B.blocks(box((0, 0.04, 0), (1.0, 0.1, 1.0)), feet))

    def test_a_solid_prop_the_log_lacks_is_an_error(self):
        with self.assertRaises(ValueError):
            B.prop_hulls({"props": [prop((0, 0, 0))]}, manifest(), {})

    def test_an_unfinished_log_is_an_error(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log") as f:
            f.write('PROPBOX {"id":"m","prop":0,"boxes":[]}\n')
            f.flush()
            with self.assertRaises(ValueError):
                B.read_boxes(f.name, "m")
            f.write("PROPBOXES failed=0\n")
            f.flush()
            self.assertEqual(B.read_boxes(f.name, "m"), {0: []})

    def test_one_log_of_many_worlds_is_judged_per_world(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log") as f:
            f.write('PROPBOX {"id":"m","prop":0,"boxes":[]}\nPROPBOXES id=m failed=0\nPROPBOXES id=n failed=2\nPROPBOXES failed=2\n')
            f.flush()
            self.assertEqual(B.read_boxes(f.name, "m"), {0: []})
            with self.assertRaises(ValueError):
                B.read_boxes(f.name, "n")


if __name__ == "__main__":
    unittest.main()
