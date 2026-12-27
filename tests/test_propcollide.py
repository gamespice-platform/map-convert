"""gsbsp/propcollide.py, the ratchet on its counts, and the hulls bake_prop_hulls.py drops for them.

Run: python3 -P tests/test_propcollide.py"""
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import bake_prop_hulls as B  # noqa: E402
from gsbsp import coverage, propcollide as C  # noqa: E402

AXES = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
FLOOR = ([-20.0, -0.5, -20.0], [20.0, 0.0, 20.0], "solid", False)
GROUND = ([-20.0, 0.0, -20.0], [20.0, 0.0, 20.0], 1, 1.0)


def prop(at=(0.0, 0.0, 0.0), box=(1.0, 1.0, 1.0), **more):
    return dict({"at": list(at), "stand_in": "lib/x", "solid": 6, "yaw": 0.0,
                 "bounds": {"box": list(box), "at": [at[0], at[1] + box[1] / 2.0, at[2]]}}, **more)


def hull(lo, hi, kind="solid", is_prop=True):
    return list(map(float, lo)), list(map(float, hi)), kind, is_prop


class PropCollide(unittest.TestCase):
    def test_a_solid_prop_with_no_hull_is_counted_and_the_floor_is_not_its_hull(self):
        rs = [prop(), prop((5, 0, 0)), prop((9, 0, 0), solid=0)]
        self.assertEqual(C.bare_props(rs, [FLOOR, hull((-.5, 0, -.5), (.5, 1, .5))]), [1])

    def test_a_low_prop_and_one_the_game_finds_too_small_are_not_missed(self):
        self.assertEqual(C.bare_props([prop(box=(1, 0.2, 1))], [FLOOR]), [])
        self.assertEqual(C.bare_props([prop()], [FLOOR], {0: []}), [])
        self.assertEqual(C.bare_props([prop(box=(9, 5, 9))], [FLOOR], {0: []}), [0])

    def test_the_games_own_box_says_where_to_look(self):
        tree, trunk = [prop(box=(8, 9, 8))], hull((-.3, 0, -.3), (.3, 4, .3))
        self.assertEqual(C.bare_props(tree, [FLOOR, trunk]), [0])
        self.assertEqual(C.bare_props(tree, [FLOOR, trunk], {0: [[[.6, 4.0, .6], [0, 2.0, 0]] + AXES]}), [])

    def test_a_door_frame_drawn_shut_is_left_open_and_is_no_miss(self):
        frame = [prop(box=(1.4, 2.4, 0.2), model="models/props/doorframe_01.mdl")]
        shut = {0: [[[1.4, 2.4, 0.2], [0, 1.2, 0]] + AXES]}
        self.assertEqual(C.bare_props(frame, [FLOOR], shut), [])
        self.assertEqual(C.bare_props([prop(box=(1.4, 2.4, 0.2), model="models/props/wall.mdl")], [FLOOR], shut), [0])

    def test_a_body_and_a_prop_left_out_on_purpose_are_no_miss(self):
        rs = [prop(phys={"kind": "crate"}), prop((5, 0, 0)), prop((9, 0, 0))]
        self.assertEqual(C.bare_props(rs, [FLOOR], None, {1}), [2])
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "tools"))
            with open(os.path.join(d, "tools", "prop_hulls_leave_out.json"), "w") as f:
                json.dump({"x": [1]}, f)
            self.assertEqual(C.left_out(os.path.join(d, "maps", "x", "x.json")), {1})
            self.assertEqual(C.left_out(os.path.join(d, "maps", "x.json")), {1})
            self.assertEqual(C.left_out(os.path.join(d, "maps", "y.json")), set())

    def test_a_hull_with_nothing_drawn_is_a_ghost_only_where_it_can_be_reached(self):
        at, far = hull((3, 0, 3), (4, 2, 4)), hull((3, 9, 3), (4, 11, 4))
        self.assertEqual(C.undrawn([], [at, far], [GROUND]), [0])
        self.assertEqual(C.undrawn([prop((3.5, 0, 3.5))], [at], [GROUND]), [])
        self.assertEqual(C.undrawn([], [hull((3, 0, 3), (4, 2, 4), "sky")], [GROUND]), [])

    def test_a_drawn_thin_panel_is_no_ghost(self):
        panel = hull((3, 0, 3), (3.05, 2, 5), is_prop=False)
        faces = [([3.0, 0, 3], [3.0, 2, 5], 0, -1.0), ([3.05, 0, 3], [3.05, 2, 5], 0, 1.0)]
        self.assertEqual(C.undrawn([], [panel], faces + [GROUND]), [])

    def test_a_hull_far_past_its_prop_is_oversized(self):
        rs = [prop()]
        self.assertEqual(C.oversized(rs, [hull((-.5, 0, -.5), (.5, 1, .5)), hull((-2, 0, -2), (2, 3, 2))]), [1])
        self.assertEqual(B.stale_own([([-2., 0., -2.], [2., 3., 2.])], rs, {}), {0})

    def test_drop_own_takes_the_hull_out_and_moves_what_follows(self):
        one = lambda x: struct.pack("<I3f", 1, x, x, x)     # noqa: E731
        m = {"collision": {"hull_offset": 2, "hull_count": 3, "prop_hulls": 2, "displacement_vertex_offset": 50}}
        out = B.drop_own(m, b"RR" + one(1) + one(2) + one(3) + b"DISP", {0})
        self.assertEqual(out, b"RR" + one(1) + one(3) + b"DISP")
        self.assertEqual(m["collision"], {"hull_offset": 2, "hull_count": 2, "prop_hulls": 1, "displacement_vertex_offset": 34})

    def test_a_body_drops_its_baked_hull(self):
        m = {"collision": {"hull_offset": 0, "hull_count": 1, "prop_hulls": 0}}
        world = {"props": [prop((9, 0, 0)), prop(model="a.mdl", phys={"kind": "crate"})]}
        boxes = {0: [[[1.0] * 3, [9, .5, 0]] + AXES], 1: [[[1.0] * 3, [0, .5, 0]] + AXES]}
        spans = {}
        hulls, _left = B.prop_hulls(world, m, boxes, spans=spans)
        B.bake(m, struct.pack("<I3f", 1, 0, 0, 0), hulls)
        self.assertEqual(B.set_phys_props(m, world, [], spans, boxes), 1)
        self.assertEqual((m["phys_props"][0]["drop"], m["phys_props"][0]["prop"]), ([2], 1))

    def test_a_body_drops_the_clip_drawn_round_it_and_not_one_a_static_prop_stands_in(self):
        blob = b"".join(struct.pack("<I6f", 2, *[v / C.phys.UNIT for v in lo + hi]) for lo, hi in
                        (([-.4, .1, -.4], [.4, .9, .4]), ([4.6, .1, -.4], [5.4, .9, .4]), ([-.1, .1, -.1], [.1, .3, .1]), ([-9.0, -1.0, -9.0], [9.0, 2.0, 9.0])))
        m = {"collision": {"hull_offset": 0, "hull_count": 4, "prop_hulls": 0, "hull_kinds": {"clip": [0, 1, 2, 3]}}}
        boxes = {i: [[[1.0] * 3, [x, .5, 0]] + AXES] for i, x in enumerate((0, 5, 5))}
        self.assertEqual(B.wrapped_clips(m, blob, boxes, {0, 1}), {0: [0]})
        world = {"props": [prop(model="a.mdl", phys={"kind": "crate"})]}
        B.set_phys_props(m, world, [], None, {0: boxes[0]}, {0: [0]})
        self.assertEqual(m["phys_props"][0]["drop"], [0])

    def test_the_ratchet_holds_the_counts(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.json")
            with open(path, "w") as f:
                json.dump({"counts": {}}, f)
            counts = lambda a, b: {"props_without_collision": a, "undrawn_collision": b, "other": 1}     # noqa: E731
            self.assertEqual(coverage.hold_collision(path, counts(5, 3)), [])
            self.assertEqual(coverage.hold_collision(path, counts(4, 3)), [])
            self.assertEqual(len(coverage.hold_collision(path, counts(5, 3))), 1)
            with open(path) as f:
                self.assertEqual(json.load(f)["collision"], {"props_without_collision": 4, "undrawn_collision": 3})


if __name__ == "__main__":
    unittest.main()
