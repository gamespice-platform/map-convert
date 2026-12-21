#!/usr/bin/env python3
"""Tests of tools/map_progress.py: roam reports are found in worktrees, where roams are made.   python3 -P tests/test_map_progress.py"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, HERE)
import map_progress as mp  # noqa: E402


def report(base, checkout, folder, mtime):
    d = os.path.join(base, checkout, "screenshots", "map_roam", folder)
    os.makedirs(d)
    path = os.path.join(d, "report.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"coverage_pct": 90, "frames": 10, "flag_counts": {"void": 2}}, f)
    os.utime(path, (mtime, mtime))


class RoamReports(unittest.TestCase):
    def test_worktrees_and_extra_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, src, other = (os.path.join(tmp, n) for n in ("godot", "src", "other"))
            os.makedirs(os.path.join(root, "x-maps"))
            with open(os.path.join(root, "x-maps", "maps.json"), "w", encoding="utf-8") as f:
                json.dump({"maps": [{"id": "m1"}, {"id": "m2"}, {"id": "m3"}]}, f)
            report(root, "game-a", "m1", 100)
            report(os.path.join(tmp, "wt"), "game-a-roam", "m1", 200)
            report(os.path.join(tmp, "claude", "wt"), "fc-roam", "m2_orig", 100)
            report(other, "fc-roam", "m3", 100)
            m1, m2, m3 = mp.collect(root, src)
            self.assertEqual((m1["roam_converted"], m1["roam_original"]), (True, False))
            self.assertEqual((m2["roam_converted"], m2["roam_original"]), (False, True))
            self.assertFalse(m3["roam_converted"])
            self.assertTrue(mp.collect(root, src, other)[2]["roam_converted"])
            self.assertEqual(mp.roam_reports(mp.roam_roots(root))[("m1", "converted")]["repo"], "game-a-roam")


if __name__ == "__main__":
    unittest.main()
