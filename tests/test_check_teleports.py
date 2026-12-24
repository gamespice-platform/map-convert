"""A teleport nothing catches fails the check; one dropped, killed or spawned into does not.
Run: python3 -P tests/test_check_teleports.py"""
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), ROOT]

try:
    import check_teleports as ct  # noqa: E402
except ModuleNotFoundError as e:  # bsp_read lives in the private game-airdrift checkout, absent in CI
    raise unittest.SkipTest("no game-airdrift checkout (set AIRDRIFT_TOOLS): %s" % e)
bi = ct.bi

BOX = ([0.0, 0.0, 0.0], [256.0, 256.0, 32.0])


def zone(lo=BOX[0], hi=BOX[1], **more):
    a, b = bi.to_godot(lo), bi.to_godot(hi)
    return dict({"kind": "RESPAWN", "min": [min(a[k], b[k]) for k in range(3)],
                 "max": [max(a[k], b[k]) for k in range(3)]}, **more)


def bsp(entities=(), floor=None):
    """Entities over an optional world floor slab: (bottom, top) in Source heights, endless in plan."""
    b = types.SimpleNamespace(entities=list(entities), brushes=[], brushsides=[], planes=[])
    if floor:
        b.planes = [(0, 0, 1, floor[1]), (0, 0, -1, -floor[0])]
        b.brushsides = [(0,), (1,)]
        b.brushes = [(0, 2, bi.MASK_PLAYERSOLID)]
    b.model_brushes = lambda _m: range(len(b.brushes))
    return b


def spawn(x, y, z):
    return {"origin_src": [x, y, z], "yaw_src": 90.0}


class Uncaught(unittest.TestCase):
    def kind(self, zones, spawns=(), floor=None):
        hole = ct.uncaught({"boxes": [BOX]}, zones, bi.Zoner(bsp(floor=floor)), spawns)
        return hole and hole[0]

    def test_a_brush_with_no_zone_is_a_hole(self):
        self.assertEqual(self.kind([]), "uncovered")
        self.assertEqual(self.kind([zone([900, 0, 0], [990, 90, 9], destination=[0, 0, 0])]), "uncovered")

    def test_a_pit_without_a_destination_catches_nobody(self):
        self.assertEqual(self.kind([zone()]), "no_destination")
        self.assertIsNone(self.kind([zone(destination=[0, 0, 0])]))
        self.assertIsNone(self.kind([zone(kind="FINISH")]))

    def test_a_spawn_in_or_falling_into_the_teleport_excuses_it(self):
        self.assertIsNone(self.kind([zone()], [spawn(128, 128, 16)]))
        self.assertIsNone(self.kind([zone()], [spawn(128, 128, 300)]))
        self.assertEqual(self.kind([zone()], [spawn(900, 128, 16)]), "no_destination")

    def test_a_spawn_on_a_floor_over_it_does_not(self):
        self.assertEqual(self.kind([zone()], [spawn(128, 128, 300)], floor=(200, 299)), "no_destination")


class CheckMap(unittest.TestCase):
    """check_map with the importer's verdict given: what it dropped, sealed and made a pit."""

    def kinds(self, entity=None, audit=None, **ruled):
        e = dict({"classname": "trigger_teleport", "target": "room", "targetname": "fall"}, **(entity or {}))
        source = bsp([e, {"classname": "logic_relay", "OnTrigger": "gone,Kill,,0,-1"}])
        t = {"i": 0, "e": e, "name": "fall -> room", "gated": False, "target": "room", "boxes": [BOX],
             "src": (0.0, 0.0, 512.0), "moved": (0.0, 0.0, 512.0), "sends": [ct._landing((0.0, 0.0, 512.0))]}
        z = types.SimpleNamespace(claimed=set(), pit_zones={}, sealed={})
        vars(z).update(ruled)
        m = types.SimpleNamespace(zones=self.zones, doc={"teleport_audit": audit or {}},
                                  in_solid=lambda _p: False, has_floor=lambda _p: True)
        with mock.patch.object(ct, "triggers", return_value=[t]), \
                mock.patch.object(ct.bi, "classify_zones", return_value=(z, [])), \
                mock.patch.object(ct.bi, "contents_at", return_value=0, create=True):
            return {p[0] for p in ct.check_map(source, m, {})} & {"uncovered", "audit_broken", "wrong_destination"}

    zones = []

    def test_a_live_teleport_nobody_took_is_a_hole(self):
        self.assertEqual(self.kinds(), {"uncovered"})

    def test_one_made_a_pit_is_claimed_and_still_a_hole_when_the_pit_is_gone(self):
        self.assertEqual(self.kinds(claimed={0}, pit_zones={0: []}), {"uncovered"})

    def test_one_a_rule_dropped_or_the_logic_kills_is_not(self):
        self.assertEqual(self.kinds(claimed={0}), set())
        self.assertEqual(self.kinds({"targetname": "Gone"}), set())

    def test_a_broken_audit_fails(self):
        self.assertEqual(self.kinds(claimed={0}, audit={"broken": [{"entity": 0, "target": "x", "problem": "p"}]}),
                         {"audit_broken"})

    def test_a_sealed_teleport_must_send_to_the_spawn(self):
        sealed = {0: ((640.0, 0.0, 0.0), 0.0)}
        self.zones = [zone(destination=ct._landing((640.0, 0.0, 0.0)))]
        self.assertEqual(self.kinds(sealed=sealed), set())
        self.zones = [zone(destination=ct._landing((0.0, 0.0, 512.0)))]
        self.assertEqual(self.kinds(sealed=sealed), {"wrong_destination"})


class Inputs(unittest.TestCase):
    def test_a_run_with_no_maps_fails(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ct.main(["--maps-dir", d], Path(d)), 1)
        self.assertIn("nothing was checked", out.getvalue())

    def test_the_source_is_found_under_another_prefix_when_only_one_has_it(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d)
            for h in ("aa", "bb"):
                (store / h).mkdir()
                (store / h / "source.bsp").touch()
            (store / "index.json").write_text(json.dumps({"x/one": "aa", "x/two": "aa", "y/two": "bb", "arena/three": "bb", "x/three": "aa"}))
            self.assertEqual(ct.source_of("one", store, None), store / "aa" / "source.bsp")
            self.assertIsNone(ct.source_of("two", store, None))
            self.assertEqual(ct.source_of("three", store, None), store / "bb" / "source.bsp")


class Sealed(unittest.TestCase):
    ENTITIES = [{"classname": "trigger_teleport", "target": "Room"},
                {"classname": "info_teleport_destination", "targetname": "room", "origin": "0 0 0"}]

    def test_a_combat_map_keeps_the_volume_and_sends_to_the_nearest_spawn(self):
        z = bi.Zoner(bsp(self.ENTITIES))
        self.assertEqual(bi.sealed_teleports(z, {"targets": ["room"]}, [spawn(900, 0, 0), spawn(100, 0, 0)]), 1)
        self.assertEqual(z.sealed, {0: ((100, 0, 0), 90.0)})
        self.assertEqual(z.claimed, set())

    def test_a_course_still_drops_it(self):
        z = bi.Zoner(bsp(self.ENTITIES))
        bi.sealed_teleports(z, {"targets": ["room"]})
        self.assertEqual((z.sealed, z.claimed), ({}, {0}))


if __name__ == "__main__":
    unittest.main()
