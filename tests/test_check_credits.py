#!/usr/bin/env python3
"""Tests of tools/check_credits.py.   python3 tests/test_check_credits.py   (stdlib only; runs in CI)"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, HERE)
import check_credits  # noqa: E402


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f)


class CreditsTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.r = self.t.name
        put(self.r + "/maps.json", {"maps": [{"id": "m1", "author": "New"}]})
        put(self.r + "/zones/m1.json", {"author": "New"})
        put(self.r + "/worlds/m1/m1.json", {"credit": {"author": "New"}})
        put(self.r + "/maps/m1/m1.json", {"author": "New"})

    def tearDown(self):
        self.t.cleanup()

    def test_agree(self):
        self.assertEqual(check_credits.check(self.r), [])

    def test_stale_import(self):
        put(self.r + "/maps/m1/m1.json", {"author": "unknown (old)"})
        errs = check_credits.check(self.r)
        self.assertEqual(len(errs), 1)
        self.assertIn("maps/m1/m1.json", errs[0])

    def test_stale_staged_pack(self):
        put(self.r + "/out/m1/m1.json", {"author": "Old"})
        self.assertEqual(len(check_credits.check(self.r, [self.r + "/out"])), 1)

    def test_stale_zone_and_world(self):
        put(self.r + "/zones/m1.json", {"author": "Old"})
        put(self.r + "/worlds/m1/m1.json", {"credit": {"author": "Old"}})
        self.assertEqual(len(check_credits.check(self.r)), 2)

    def test_no_maps_dir_ok(self):
        os.remove(self.r + "/maps/m1/m1.json")
        self.assertEqual(check_credits.check(self.r), [])


if __name__ == "__main__":
    unittest.main()
