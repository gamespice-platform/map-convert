"""The refill queue: check output is parsed, a shared defect is systemic and scores no map, and 20 claimers never get one map twice.

    python3 -P tests/test_map_queue.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "map_queue.py"
sys.path.insert(0, str(TOOL.parent))
import map_queue as mq  # noqa: E402

SPAWNS = """ok   dm_a: 40 spawns, 40 tagged
FAIL surf_a: 48 spawns, 0 tagged; untagged 1
       untagged source has both sides
known surf_b: 3 spawns; few 2; high 1
"""


class Queue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name, "home", "godot")
        self.env = dict(os.environ, MAP_QUEUE_DIR=self.tmp.name, GS_GODOT_ROOT=str(self.root), MAP_ROAM_ROOTS="")
        self.env.pop("MAP_QUEUE_GAME", None)
        rows = [{"map": "m%02d" % i, "repo": "fc-dm-maps", "score": 100 - i, "problems": []} for i in range(30)]
        systemic = [{"key": k, "maps": 9, "count": 9, "examples": ["m00"]} for k in ("a:x", "b:y")]
        Path(self.tmp.name, "queue.json").write_text(json.dumps({"at": time.time(), "maps": rows, "systemic": systemic}))

    def tearDown(self):
        self.tmp.cleanup()

    def roam(self, mid, coverage, checkout="game-fatal-contact", **more):
        d = self.root / checkout / "screenshots" / "map_roam" / mid
        d.mkdir(parents=True, exist_ok=True)
        (d / "report.json").write_text(json.dumps({"map": mid, "coverage_pct": coverage, **more}))

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-P", str(TOOL), *args], env=self.env, capture_output=True, text=True)

    def test_hollow_roam_is_not_done(self):
        far = {"walkable_samples": 45, "cut_off": [{"samples": 2032, "at": [0, 0, 0]}]}
        self.roam("m01", 100.0, reached_pct=mq.MIN_REACHED - 1, **far)
        r = self.run_tool("roam-ok", "m01")
        self.assertEqual(r.returncode, 1)
        self.assertIn("cut_off", r.stdout + r.stderr)
        self.roam("m01", 100.0, reached_pct=mq.MIN_REACHED, **far)
        self.assertEqual(self.run_tool("roam-ok", "m01").returncode, 0)
        # Roofs and hill tops: many small islands, none as big as the streets.
        self.roam("m01", 97.0, reached_pct=mq.MIN_REACHED - 1, walkable_samples=1443, cut_off=[{"samples": 1002, "at": [0, 0, 0]}])
        self.assertEqual(self.run_tool("roam-ok", "m01").returncode, 0)
        self.assertFalse(mq.hollow("surf_a", {"reached_pct": 8.0, "walkable": 167, "cut_off": 571}))

    def test_parse(self):
        self.assertEqual(mq.parse_check(SPAWNS), {"surf_a": {"untagged": (1, False)}, "surf_b": {"few": (2, True), "high": (1, True)}})
        table = "map      props  unmap  causes\ndm_a        3     12  picks=2\n\nmost frequent flagged models:\n"
        self.assertEqual(mq.parse_props(table), {"dm_a": {"props": 3, "unmap": 12}})

    def test_shared_defect_is_systemic(self):
        maps = {"s%d" % i: "fc-surf-dm-maps" for i in range(9)}
        checks = {("fc-surf-dm-maps", "check_spawns"): {m: {"untagged": (1, False)} for m in maps}}
        checks[("fc-surf-dm-maps", "check_spawns")]["s0"]["in_pit"] = (2, False)
        rsi = [{"subject": "fc-surf-dm-maps/maps__s1__worlds__s1__models__dotmap__own_thing", "code": "NO_TEXTURES"}]
        rows, systemic = mq.rank(maps, checks, {}, {}, rsi, {}, {}, 8)
        self.assertEqual([r["map"] for r in rows[:2]], ["s0", "s1"])
        self.assertEqual(sum(1 for r in rows if r["score"]), 2)
        self.assertEqual([(s["key"], s["maps"]) for s in systemic], [("check_spawns:untagged", 9)])

    def test_failing_check_outranks_held_and_io_scores_nothing(self):
        maps = {m: "fc-dm-maps" for m in ("bad", "held", "io")}
        checks = {("fc-dm-maps", "check_spawns"): {"bad": {"few": (1, False)}}}
        known = {"texture_gate": {"held": {"wrong": ["t%d" % i for i in range(40)]}}, "io": {"io": ["class_unsupported:x"]}}
        rows, _ = mq.rank(maps, checks, {}, known, [], {}, {}, 8)
        self.assertEqual([r["map"] for r in rows], ["bad", "held", "io"])
        self.assertEqual(rows[2]["score"], 0)
        self.assertTrue(rows[2]["problems"])

    def test_twenty_claimers(self):
        procs = [subprocess.Popen([sys.executable, "-P", str(TOOL), "next", "a%d" % i], env=self.env, stdout=subprocess.PIPE, text=True) for i in range(20)]
        got = [p.communicate()[0].split()[0] for p in procs]
        self.assertEqual(sorted(got), ["m%02d" % i for i in range(20)])

    def test_low_coverage_is_not_done(self):
        self.run_tool("claim", "m00", "a")
        for coverage, word in ((None, "no roam report"), (32.9, "32.9%")):
            if coverage:
                self.roam("m00", coverage)
            r = self.run_tool("done", "m00", "a", "--commit", "abc")
            self.assertEqual((r.returncode, word in r.stderr), (1, True), r.stderr)
            self.assertEqual(self.run_tool("roam-ok", "m00").returncode, 1)
        self.roam("m00_orig", 99.0)
        self.assertEqual(self.run_tool("done", "m00", "a", "--commit", "abc").returncode, 1)
        self.roam("m00", mq.MIN_COVERAGE)
        self.assertEqual(self.run_tool("roam-ok", "m00").returncode, 0)
        self.assertEqual(self.run_tool("done", "m00", "a", "--commit", "abc").returncode, 0)
        self.roam("m01", 12.0)
        self.run_tool("claim", "m01", "a")
        self.assertEqual(self.run_tool("done", "m01", "a", "--blocked", "sealed rooms").returncode, 0)

    def test_low_coverage_ranks_and_shows(self):
        rows, _ = mq.rank({"thin": "fc-dm-maps", "seen": "fc-dm-maps"}, {}, {}, {}, [], {"thin": {"flags": 0, "coverage": 32.9}, "seen": {"flags": 0, "coverage": 95.0}}, {}, 8)
        self.assertEqual([(r["map"], r["score"]) for r in rows], [("thin", 87), ("seen", 0)])
        done = {m: {"state": "done", "agent": "a", "at": 0} for m in ("thin", "seen")}
        text = mq.status_text({"at": 0, "maps": rows, "systemic": []}, done, 0, 4, 5)
        self.assertIn("roamed under 80%: thin 33%\n", text)

    def test_claim_lifecycle(self):
        self.roam("m00", 95.0)
        self.assertIn("m00", self.run_tool("next", "a").stdout)
        self.assertIn("m00", self.run_tool("next", "a").stdout)
        self.assertNotEqual(self.run_tool("claim", "m00", "b").returncode, 0)
        self.assertNotEqual(self.run_tool("done", "m00", "b", "--commit", "x").returncode, 0)
        self.assertNotEqual(self.run_tool("done", "m00", "a").returncode, 0)
        self.assertEqual(self.run_tool("done", "m00", "a", "--commit", "abc").returncode, 0)
        self.assertIn("m01", self.run_tool("next", "b").stdout)
        # an unrenewed claim goes stale and is offered again
        self.assertIn("m01", self.run_tool("--ttl", "0", "next", "c").stdout)
        self.assertEqual(self.run_tool("release", "m01", "c").returncode, 0)
        self.assertIn("m01", self.run_tool("next", "d").stdout)

    def test_one_systemic_holder(self):
        self.assertIn("a:x", self.run_tool("next", "a", "--systemic").stdout)
        self.assertNotEqual(self.run_tool("next", "b", "--systemic").returncode, 0)
        self.assertEqual(self.run_tool("done", "a:x", "a", "--commit", "abc").returncode, 0)
        self.assertIn("b:y", self.run_tool("next", "b", "--systemic").stdout)

    def test_other_games(self):
        self.assertEqual(mq.parse_plain("pgc_a: spawn outside\npgc_a: cropped\ncheck_worlds: 2 converted maps\n", {"pgc_a"}), {"pgc_a": {"fail": (2, False)}})
        self.assertEqual(len({g["state"] for g in mq.GAMES.values()}), len(mq.GAMES))
        self.assertEqual(len({g["review"] for g in mq.GAMES.values()}), len(mq.GAMES))
        self.assertIn("m00", self.run_tool("--game", "playlot", "next", "a").stdout)
        self.assertNotEqual(self.run_tool("--game", "nope", "next", "a").returncode, 0)


if __name__ == "__main__":
    unittest.main()
