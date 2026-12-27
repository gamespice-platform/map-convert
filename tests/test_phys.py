"""gsbsp/phys.py and tools/mark_phys.py: which props become bodies, with which numbers, and which static rows they replace.

Run: python3 -P tests/test_phys.py"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import mark_phys  # noqa: E402
from gsbsp import phys  # noqa: E402

BARREL = "models/props_c17/oildrum001.mdl"
BOOM = "models/props_c17/oildrum001_explosive.mdl"
CRATE = "models/props_junk/wood_crate001a.mdl"


def prop(model, at=(0.0, 0.0, 0.0), box=(0.6, 1.0, 0.6), **more):
    return dict({"model": model, "at": list(at), "stand_in": "lib/x", "solid": 6, "yaw": 0.0,
                 "bounds": {"box": list(box), "at": [at[0], at[1] + box[1] / 2.0, at[2]]}}, **more)


def entity(model, cls="prop_physics", **keys):
    return dict({"classname": cls, "model": model, "origin": "0 0 0"}, **keys)


class Phys(unittest.TestCase):
    def test_the_table_reads_and_first_match_wins(self):
        self.assertGreater(len(phys.rows()), 20)
        self.assertEqual(phys.of_model(BOOM)[1]["explode"]["damage"], 150)
        self.assertNotIn("explode", phys.of_model(BARREL)[1])
        self.assertEqual(phys.of_model("models/props_junk/barrel_stack.mdl"), (True, None))
        self.assertEqual(phys.of_model("models/x/qqq.mdl"), (False, None))

    def test_a_static_barrel_is_a_body_and_a_non_solid_one_is_not(self):
        rs = [prop(BARREL), prop(BARREL, (5, 0, 0), solid=0), prop("models/x/qqq.mdl", (9, 0, 0))]
        left = phys.mark(rs, [])
        self.assertEqual([("phys" in r) for r in rs], [True, False, False])
        self.assertEqual((left["phys"], left["not solid"], left["unknown"]), (1, 1, 1))

    def test_entity_keys_win_over_the_table(self):
        rs = [prop(BARREL)]
        phys.mark(rs, [entity(BARREL, health="70", massscale="2", explodedamage="80", exploderadius="200")])
        p = rs[0]["phys"]
        self.assertEqual((p["health"], p["mass"], p["explode"]["damage"]), (70, 80, 80))
        self.assertAlmostEqual(p["explode"]["radius"], 3.81)

    def test_an_exploding_prop_can_be_destroyed(self):
        rs = [prop(BARREL)]
        phys.mark(rs, [entity(BARREL, explodedamage="50")])
        self.assertGreater(rs[0]["phys"]["health"], 0)

    def test_motion_disabled_stays_unless_it_explodes(self):
        rs = [prop(CRATE)]
        self.assertEqual(phys.mark(rs, [entity(CRATE, spawnflags="8")])["motion disabled"], 1)
        rs = [prop(BOOM)]
        phys.mark(rs, [entity(BOOM, spawnflags="8")])
        self.assertTrue(rs[0]["phys"]["frozen"])

    def test_an_unknown_physics_entity_is_a_guess_and_a_scripted_or_parented_one_static(self):
        m = "models/x/plank_thing.mdl"
        rs = [prop(m)]
        phys.mark(rs, [entity(m)])
        self.assertEqual((rs[0]["phys"]["kind"], rs[0]["phys"]["material"]), ("generic", "wood"))
        self.assertEqual(phys.mark([prop(CRATE)], [entity(CRATE, parentname="lift")])["attached"], 1)
        self.assertEqual(phys.mark([prop(CRATE)], [entity(CRATE, "prop_dynamic", targetname="a")])["scripted"], 1)

    def test_a_prop_under_a_spawn_or_a_static_prop_stays(self):
        self.assertEqual(phys.mark([prop(CRATE)], [], keep_clear=[(0.0, 1.0, 0.0)])["needed by a spawn or objective"], 1)
        rs = [prop(CRATE), prop(CRATE, (0, 1, 0)), prop("models/x/qqq.mdl", (0, 2, 0))]
        self.assertEqual(phys.mark(rs, [])["holds a static prop"], 2)
        self.assertFalse(any("phys" in r for r in rs))

    def test_a_large_one_is_scenery_and_the_limit_can_be_lifted(self):
        rs = [prop(CRATE, box=(4, 4, 4))]
        self.assertEqual(phys.mark(rs, [])["large"], 1)
        self.assertEqual(phys.mark(rs, [], limits=dict.fromkeys(phys.KINDS, 0))["phys"], 1)

    def test_an_editors_choice_wins_and_survives(self):
        mine = {"kind": "barrel", "mass": 9.0, "health": 1.0, "material": "metal"}
        rs = [prop(CRATE, phys_edit=False), prop("models/x/qqq.mdl", (5, 0, 0), phys_edit=mine)]
        for _ in range(2):
            phys.mark(rs, [], keep_clear=[(5.0, 1.0, 0.0)])
            self.assertEqual((rs[0].get("phys"), rs[1]["phys"]), (None, mine))

    def test_an_explosive_the_map_needs_in_place_is_frozen_not_static(self):
        rs = [prop(BOOM)]
        phys.mark(rs, [], keep_clear=[(0.0, 1.0, 0.0)])
        self.assertTrue(rs[0]["phys"]["frozen"])
        rs = [prop(CRATE), prop(BOOM, (0, 1, 0)), prop("models/x/qqq.mdl", (0, 2, 0))]
        self.assertEqual(phys.mark(rs, [])["holds a static prop"], 1)       # the crate: what stands on it no longer moves
        self.assertEqual(("phys" in rs[0], rs[1]["phys"]["frozen"]), (False, True))

    def test_a_static_model_the_map_rigged_to_explode_does(self):
        for m, box in (("models/weapons/w_c4.mdl", (0.3, 0.2, 0.3)), ("models/props_vehicles/car003a_physics.mdl", (2, 1.5, 4))):
            rs = [prop(m, box=box)]
            phys.mark(rs, [entity(m, explodedamage="100")])
            self.assertEqual((rs[0]["phys"]["explode"]["damage"], rs[0]["phys"]["health"]), (100, 25), m)
            self.assertEqual(phys.mark(rs, [entity(m)])["static"], 1)

    def test_an_edited_explosive_can_be_set_off(self):
        mine = {"kind": "barrel", "mass": 9.0, "health": 0, "material": "metal", "explode": {"damage": 1, "radius": 2, "force": 3}}
        rs = [prop(CRATE, phys_edit=mine)]
        phys.mark(rs, [])
        self.assertEqual((rs[0]["phys"]["health"], rs[0]["phys_edit"]["health"]), (25, 0))

    def test_a_prop_drawn_as_a_box_has_no_model_to_carry(self):
        rec = prop(CRATE)
        del rec["stand_in"]
        self.assertEqual(phys.candidate(rec, None), (None, "drawn as a box"))

    def test_clear_points_of_every_shape(self):
        doc = {"spawns": [{"origin": [1, 2, 3], "yaw": 0}], "ffa_spawns": [[4, 5, 6, 90]],
               "control_points": [{"position": [7, 8, 9]}], "pickups": {"ammo": [{"at": [1, 1, 1]}]}}
        self.assertEqual(phys.clear_points(doc, 2.0), [(2, 4, 6), (8, 10, 12), (14, 16, 18), (2, 2, 2)])

    def test_rows_keep_the_records_order(self):
        rs = [prop(CRATE, tilt=[10, 20], skin=1), prop("models/x/qqq.mdl", (4, 0, 0)), prop(BARREL, (8, 0, 0))]
        phys.mark(rs, [])
        got = phys.document_rows(rs, {0: [3, 1]})
        self.assertEqual([(r["prop"], r["drop"]) for r in got], [(0, [1, 3]), (2, [])])
        self.assertEqual((got[0]["angles"], got[0]["skin"]), ([10, 0.0, 20], 1))
        self.assertNotIn("angles", got[1])


class MarkPhys(unittest.TestCase):
    AXES = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]

    def test_a_row_shared_with_a_static_prop_stays(self):
        b = lambda x: [[[1.0, 1.0, 1.0], [x, 0.5, 0.0]] + self.AXES]     # noqa: E731
        rows = [[0.0, 0.5, 0.0, 1, 1, 1, 0], [5.0, 0.5, 0.0, 1, 1, 1, 0]]
        self.assertEqual(mark_phys.row_drops(rows, {0: b(0.0), 1: b(5.0), 2: b(5.0)}, {0, 1}), {0: [0], 1: []})

    def test_a_horde_document_gets_its_rows_once_and_needs_the_boxes(self):
        with tempfile.TemporaryDirectory() as d:
            world, game, log = (os.path.join(d, n) for n in ("m.json", "game.json", "boxes.log"))
            with open(world, "w") as f:
                json.dump({"props": [prop(BARREL)]}, f, sort_keys=True, separators=(",", ":"))
            with open(game, "w") as f:
                f.write(json.dumps({"solid_props": [[0.0, 0.5, 0.0, 0.6, 1.0, 0.6, 0.0]], "z": 1}, indent=1) + "\n")
            with open(log, "w") as f:
                f.write("PROPBOX " + json.dumps({"id": "m", "prop": 0, "boxes": [[[0.6, 1.0, 0.6], [0, 0.5, 0]] + self.AXES]}) +
                        "\nPROPBOXES failed=0\n")
            run = [sys.executable, "-P", os.path.join(ROOT, "tools", "mark_phys.py"), world, "--game", game]
            self.assertNotEqual(subprocess.run(run, capture_output=True).returncode, 0)
            texts = []
            for _ in range(2):
                subprocess.run(run + ["--boxes", log], check=True, capture_output=True)
                texts.append(tuple(pathlib.Path(p).read_text() for p in (world, game)))
            self.assertEqual(texts[0], texts[1])
            doc = json.loads(texts[0][1])
            self.assertEqual((list(doc), doc["phys_props"][0]["drop"]), (["solid_props", "phys_props", "z"], [0]))


if __name__ == "__main__":
    unittest.main()
