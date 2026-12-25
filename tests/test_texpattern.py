"""Lost patterns (`gsbsp/texpattern.py`): a flat set for a patterned original is listed, and the citadel plates keep theirs."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from PIL import Image  # noqa: E402

import citadel_textures as citadel  # noqa: E402
from gsbsp import pbrmap, texpattern  # noqa: E402


def rows(name):
    with open(os.path.join(ROOT, "rules", "pbr", name), encoding="utf-8") as f:
        return {c[0]: c[1:] for c in (ln.rstrip("\n").split("\t") for ln in f if ln.strip() and not ln.startswith("#"))}


class Contrast(unittest.TestCase):
    def test_flat_is_zero_and_wide_bars_show(self):
        flat = Image.new("RGB", (256, 256), (90, 90, 90))
        bars = Image.new("RGB", (256, 256), (60, 60, 60))
        for x in range(0, 256, 64):
            bars.paste((140, 140, 140), (x, 0, x + 32, 256))
        self.assertAlmostEqual(texpattern.contrast(flat, 2.0), 0.0)
        self.assertGreater(texpattern.contrast(bars, 2.0), 0.3)

    def test_pixel_noise_does_not_count(self):
        noise = Image.new("L", (256, 256))
        noise.putdata([(x + y) % 2 * 120 + 60 for y in range(256) for x in range(256)])
        self.assertLess(texpattern.contrast(noise, 1.0), 0.05)

    def test_lost(self):
        self.assertTrue(texpattern.lost(0.13, 0.012))
        self.assertFalse(texpattern.lost(0.13, 0.12))
        self.assertFalse(texpattern.lost(0.05, 0.0))     # a plain original has no pattern to lose


class Audit(unittest.TestCase):
    def test_lists_large_flat_materials_only(self):
        doc = {"surfaces": [{"material": "A", "area": 60, "free": "pbr:flat"}, {"material": "b", "area": 39.5, "free": "pbr:good"},
                            {"material": "c", "area": 0.5, "free": "pbr:flat"}, {"material": "d", "area": 20, "free": "gen:x"}]}
        got = texpattern.audit(doc, lambda m: 0.2, {"pbr:flat": 0.01, "pbr:good": 0.2}.get)
        self.assertEqual([r[0] for r in got], ["a"])

    def test_unread_original_is_not_listed(self):
        doc = {"surfaces": [{"material": "a", "area": 1, "free": "pbr:flat"}]}
        self.assertEqual(texpattern.audit(doc, lambda m: None, lambda f: 0.0), [])


class CitadelSets(unittest.TestCase):
    def test_rules_name_them_everywhere(self):
        pins, textures, free, metres, colours = map(rows, ("pins.tsv", "textures.tsv", "free_textures.tsv", "set_metres.tsv", "set_colours.tsv"))
        for mat, sid in (("metal/citadel_metalwall078a", "gs_shard_plates_dark"), ("metal/citadel_tilewall005a", "gs_shard_plates_pale"),
                         ("metal/citadel_metalwall090a", "gs_shard_strips")):
            self.assertEqual(pins[mat][0], sid)
            self.assertEqual(textures[mat][0], "pbr_" + sid)
        for sid in citadel.SETS:
            self.assertIn("pbr_" + sid, free)
            self.assertIn(sid, metres)
            self.assertIn(sid, colours)

    def test_drawn_plates_keep_the_originals_contrast(self):
        for sid, original in (("gs_shard_plates_dark", 0.132), ("gs_shard_plates_pale", 0.111), ("gs_shard_strips", 0.22)):
            im = citadel.draw(*citadel.SETS[sid])["Color"]
            self.assertFalse(texpattern.lost(original, texpattern.contrast(im, pbrmap.set_metres(sid))), sid)


if __name__ == "__main__":
    unittest.main()
