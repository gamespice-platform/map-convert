"""relink_licence rewrites a stale non-http generated url and leaves the rest of the document alone.
Run: python3 -P tests/test_relink_licence.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import relink_licence                                     # noqa: E402
from gsbsp import licence                                 # noqa: E402


class Relink(unittest.TestCase):
    def test_stale_url_is_replaced_and_http_rows_kept(self):
        doc = {"a": 1, "licence": {"textures": [
            {"generic": "glass", "url": "drawn in code by x"},
            {"generic": "concrete", "url": "https://example.org/own"},
            {"generic": "unknown_id", "url": "drawn in code by y"}]}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.json")
            json.dump(doc, open(p, "w"), separators=(",", ":"))
            self.assertEqual(relink_licence.relink(p, licence.load()), 1)
            out = json.load(open(p))["licence"]["textures"]
            self.assertTrue(out[0]["url"].startswith("https://"))
            self.assertEqual(out[1]["url"], "https://example.org/own")
            self.assertEqual(out[2]["url"], "drawn in code by y")
            self.assertEqual(relink_licence.relink(p, licence.load()), 0)


if __name__ == "__main__":
    unittest.main()
