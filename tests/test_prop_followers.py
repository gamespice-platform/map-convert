"""A prop parented to a mover rides it: it keeps no solid of its own and names the mover (cp_lost's spawn doors, a
prop_dynamic door on a func_door, stayed solid in the doorway after the door slid open).
Run: python3 -P tests/test_prop_followers.py"""

import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import movers, propfit, standins  # noqa: E402

DOOR = "models/props_gameplay/door_slide_large_door.mdl"


class FakeBsp:
    def __init__(self, entities):
        self.entities = entities

    def static_props(self):
        return []


def entities():
    return [
        {"classname": "worldspawn"},
        {"classname": "func_door", "targetname": "spawn_door", "model": "*1"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "0 0 0", "solid": "6", "parentname": "spawn_door"},
        {"classname": "info_target", "targetname": "hinge", "parentname": "spawn_door"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "64 0 0", "solid": "6", "parentname": "hinge"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "128 0 0", "solid": "6"},
        {"classname": "prop_dynamic", "model": DOOR, "origin": "192 0 0", "solid": "6", "parentname": "lamp"},
        {"classname": "prop_dynamic", "targetname": "lamp", "model": DOOR, "origin": "256 0 0"},
    ]


class BrushBsp(FakeBsp):
    """Brush models as {index: (mins, maxs, drawn)}."""
    def __init__(self, entities, brushes):
        super().__init__(entities)
        self.models = [None] * (max(brushes) + 1)
        self._brushes = brushes

    def model_bounds(self, mi):
        return self._brushes[mi][:2]

    def model_faces(self, mi):
        return [mi]

    def face_material(self, f):
        return ("METAL/DOOR", 0) if self._brushes[f][2] else ("TOOLS/TOOLSINVISIBLE", 0)


class Followers(unittest.TestCase):
    def test_parent_chain_reaches_the_mover_through_still_parents(self):
        self.assertEqual(movers.followers(entities()), {2: 1, 3: 1, 4: 1})

    def test_riding_props_drop_their_solid_and_name_the_mover(self):
        shaped = {DOOR: {"stand_in": "lib/door", "centre": [0.0, 0.0, 0.0], "base": 0.0, "turns": 0, "size": 3.3}}
        out = standins.placements(FakeBsp(entities()), shaped=shaped, packed={})
        by_x = {round(r["at"][0], 2): r for r in out}
        self.assertEqual(sorted(by_x), [0.0, 1.22, 2.44, 3.66, 4.88])
        for x in (0.0, 1.22):
            self.assertEqual(by_x[x].get("follows"), 1, by_x[x])
            self.assertNotIn("solid", by_x[x])
        for x in (2.44, 3.66):                       # unparented, and parented to a prop that never moves
            self.assertEqual(by_x[x].get("solid"), 6, by_x[x])
            self.assertNotIn("follows", by_x[x])

    def test_a_door_leaf_only_its_animation_opens_is_left_out(self):
        def prop(name, x):
            return {"classname": "prop_dynamic", "targetname": name, "model": DOOR, "origin": "%d 0 0" % x, "solid": "6"}

        def out(target, inp, param=""):
            return "%s,%s,%s,0,-1" % (target, inp, param)
        ents = [
            {"classname": "worldspawn"},
            {"classname": "func_door", "targetname": "gate", "model": "*1", "OnOpen": out("leaf_a", "SetAnimation", "open")},
            prop("leaf_a", 0),
            {"classname": "func_door", "targetname": "gate_b", "model": "*2"},
            prop("leaf_b", 64),
            {"classname": "trigger_multiple", "OnStartTouch": out("gate_b", "Open") + "\n" + out("leaf_b", "SetAnimation", "open")},
            prop("locker", 128),
            {"classname": "trigger_multiple", "OnStartTouch": out("locker", "SetAnimation", "open")},
        ]
        self.assertEqual(movers.animated_doors(ents), {2: 1, 4: 3})
        shaped = {DOOR: {"stand_in": "lib/door", "centre": [0.0, 0.0, 0.0], "base": 0.0, "turns": 0, "size": 3.3}}
        drawn = standins.placements(FakeBsp(ents), shaped=shaped, packed={})
        self.assertEqual([(round(r["at"][0], 2), r.get("solid")) for r in drawn], [(2.44, 6)])

    def test_a_door_nobody_sees_wears_the_leaf_its_prop_was(self):
        """cp_station and cp_glacier: the door brush is hidden and an animated prop was the door the player saw."""
        def door(name, model, **more):
            return dict({"classname": "func_door", "targetname": name, "model": model}, **more)

        def leaf(name, x):
            return {"classname": "prop_dynamic", "targetname": name, "model": DOOR, "origin": "%d 0 0" % x}
        opens = "\n".join("%s,Open,,0,-1" % d for d in ("a", "b", "c", "d"))
        plays = "\n".join("%s,SetAnimation,open,0,-1" % p for p in ("pa", "pb", "pc", "pd", "frame"))
        ents = [{"classname": "worldspawn"}, door("a", "*1"), door("b", "*2"), door("c", "*3"),
                door("d", "*4", rendermode="10"), leaf("pa", 0), leaf("pb", 500), leaf("pc", 1000), leaf("pd", 1500),
                leaf("frame", 8), {"classname": "logic_relay", "OnTrigger": opens + "\n" + plays}]
        brushes = {1: ([-64, -4, 0], [64, 4, 128], False), 2: ([496, -64, 0], [504, 64, 128], False),
                   3: ([936, -4, 0], [1064, 4, 128], True), 4: ([1436, -4, 0], [1564, 4, 128], True)}
        out = {r["follows"]: r for r in standins.placements(BrushBsp(ents, brushes), shaped={}, packed={})}
        self.assertEqual(sorted(out), [1, 2, 4], "one leaf per unseen door, none for the drawn one")
        self.assertEqual([out[i]["yaw"] for i in (1, 2, 4)], [0.0, 90.0, 0.0], "along the brush's long side")
        self.assertEqual(out[1]["bounds"]["box"], [2.438, 2.438, 0.152])
        self.assertEqual(out[2]["at"], [9.525, 0.0, 0.0])
        self.assertTrue(all(r["leaf"] and "solid" not in r for r in out.values()))

    def test_a_prop_whose_mover_is_not_built_stands_solid(self):
        """modern-shootout's gates (an NPC clip brush) and cp_train's wheels (a rotator with no brush at all)."""
        shaped = {DOOR: {"stand_in": "lib/door", "centre": [0.0, 0.0, 0.0], "base": 0.0, "turns": 0, "size": 3.3}}

        def riding(ents, built):
            out = standins.placements(FakeBsp(ents), shaped=shaped, packed={}, built=built)
            return [(r.get("follows"), r.get("solid")) for r in out if round(r["at"][0], 2) in (0.0, 1.22)]
        self.assertEqual(riding(entities(), {1}), [(1, None)] * 2)
        self.assertEqual(riding(entities(), set()), [(None, 6)] * 2)
        opened = entities() + [{"classname": "trigger_multiple", "OnTrigger": "spawn_door,Open,,0,-1"}]
        self.assertEqual(riding(opened, set()), [(None, None)] * 2, "a way the map opens is not closed for good")

    def door_on_brush(self, brush, count=1, model=DOOR, drawn=False, yaw=0):
        """The records of `count` door props (3.505 x 2.265 x 0.521 m, 13 units off the brush's middle) on one func_door."""
        ents = [{"classname": "worldspawn"}, {"classname": "func_door", "targetname": "d", "model": "*1"}]
        ents += [{"classname": "prop_dynamic", "model": model, "origin": "0 0 0", "angles": "0 %d 0" % yaw, "solid": "6",
                  "parentname": "d"}] * count
        packed = {model: {"size": [3.505, 2.265, 0.521], "centre": [0.0, 1.1325, 0.0],
                          "min": [-1.7525, 0.0, -0.2605], "max": [1.7525, 2.265, 0.2605]}}
        bsp = BrushBsp(ents, {1: brush + (drawn,)})
        return standins.placements(bsp, shaped={}, packed=packed)

    LOST = ([-96, -19, 0], [96, 13, 128])     # cp_lost: 3.658 x 2.438 x 0.61 m

    def test_a_door_panel_fills_its_doorway_and_stays_inside_the_wall(self):
        rec = self.door_on_brush(self.LOST)[0]
        self.assertEqual(rec["bounds"]["box"], [3.658, 2.438, 0.521])
        self.assertEqual(rec["bounds"]["at"], [0.0, 1.2192, 0.0572])
        propfit.mark_stretch([rec], standins.standin_dims)
        fit = propfit.record_fit(rec, standins.standin_dims("factory/door"))[0]
        drawn = propfit.stretched(rec["bounds"]["box"], fit, rec["stretch"])
        self.assertGreater(drawn[0], 3.65)
        self.assertGreater(drawn[1], 2.43)
        half = drawn[2] / 2.0
        self.assertGreater(0.3048 - half, 0.03, "inside both wall faces")

    def test_a_turned_door_fills_its_doorway_too(self):
        rec = self.door_on_brush(([-19, -96, 0], [13, 96, 128]), yaw=90)[0]
        self.assertEqual(rec["bounds"]["box"], [3.658, 2.438, 0.521])

    def test_a_door_prop_that_is_not_the_whole_panel_keeps_its_box(self):
        own = [3.505, 2.265, 0.521]
        for name, recs in {"thin brush (cp_train)": self.door_on_brush(([-66, -2, 0], [66, 2, 119])),
                           "two leaves": self.door_on_brush(self.LOST, count=2),
                           "half a door": self.door_on_brush(([-192, -19, 0], [192, 13, 128])),
                           "a drawn brush": self.door_on_brush(self.LOST, drawn=True),
                           "no door": self.door_on_brush(self.LOST, model="models/props_junk/wood_crate001a.mdl")}.items():
            self.assertTrue(recs, name)
            self.assertEqual([r["bounds"]["box"] for r in recs], [own] * len(recs), name)

    SHUTTER = (3.08, 2.4, 0.3001)

    def leaf_on(self, hi, library=True):
        """The leaf of one unseen brush door reaching from 0 0 0 to `hi` (map units)."""
        ents = [{"classname": "worldspawn"}, {"classname": "func_door", "targetname": "d", "model": "*1",
                                              "OnOpen": "p,SetAnimation,open,0,-1"},
                {"classname": "prop_dynamic", "targetname": "p", "model": DOOR, "origin": "0 0 0"}]
        real = standins.standin_dims
        dims = lambda ident: (self.SHUTTER if library else None) if ident == standins.LEAF_WIDE else real(ident)  # noqa: E731
        with mock.patch.object(standins, "standin_dims", dims):
            rec, = standins.placements(BrushBsp(ents, {1: ([0, 0, 0], hi, False)}), shaped={}, packed={})
            propfit.mark_stretch([rec], dims)
        drawn = propfit.record_fit(rec, dims(rec["stand_in"]))[0]
        return rec, propfit.stretched(rec["bounds"]["box"], drawn, rec.get("stretch", 1.0))

    def test_a_wide_leaf_is_a_shutter_that_fills_its_doorway(self):
        """cp_station's 3.66 m doors, 15 cm thick, wore a one-person door that reached 44% of the width."""
        for name, hi in {"cp_station": [192, 8, 120], "cp_corporation": [192, 16, 128], "ctf_well2": [320, 11, 128],
                         "cp_treehouse": [300, 5, 128], "along y": [8, 192, 120]}.items():
            rec, drawn = self.leaf_on(hi)
            box = rec["bounds"]["box"]
            self.assertEqual(rec["stand_in"], standins.LEAF_WIDE, name)
            self.assertGreater(min(drawn[0] / box[0], drawn[1] / box[1]), 0.99, name)

    def test_a_narrow_leaf_and_a_missing_library_keep_the_door(self):
        self.assertEqual(self.leaf_on([48, 8, 108])[0]["stand_in"], "factory/door")
        self.assertEqual(self.leaf_on([192, 8, 120], library=False)[0]["stand_in"], "factory/door")

    def test_only_a_doors_face_counts_toward_its_stretch_limit(self):
        """A thin box shrinks the whole stand-in; growing it back evenly bends nothing."""
        self.assertEqual(propfit.door_stretch([4.0, 8.0, 0.15], [0.4, 0.8, 0.15]), 10.0)
        self.assertEqual(propfit.door_stretch([8.0, 2.0, 0.3], [1.0, 2.0, 0.3]), 4.0)


if __name__ == "__main__":
    unittest.main()
