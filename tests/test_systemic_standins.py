#!/usr/bin/env python3
"""Stand-ins that were wrong on many maps (2026-12-22): hedges were teal blocks (or 27k-triangle shrubs), cattails a potted
plant, rock piles a chainlink fence, and own blocks drew rust or tiles. Run: python3 -P tests/test_systemic_standins.py"""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gsbsp import modelmap  # noqa: E402

WANT = {"props_foliage/hedge_medium": r"fxhedge", "props_foliage/hedge_256_128high": r"fxhedge",
        "props_foliage/hedge_128": r"fxhedge", "props_foliage/cattails": r"fxcattails$",
        "props_swamp/cattails_ref01": r"fxcattails$", "props_debris/barricade_tall02a": r"(own_|dm_rubbleheap$)",
        "props_debris/barricade_tall04a": r"(own_|dm_rubbleheap$)"}


def to_linear(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def to_srgb(v):
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


class SystemicStandins(unittest.TestCase):
    def test_picks(self):
        with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
            rows = {r[0]: r for r in (ln.split("\t") for ln in f.read().splitlines()) if len(r) >= 12}
        for name, ident in WANT.items():
            self.assertRegex(rows["models/%s.mdl" % name][1], "^" + ident)

    def test_every_picked_foliage_has_a_builder(self):
        with open(os.path.join(ROOT, "tools", "models", "fixtures.py"), encoding="utf-8") as f:
            built = set(re.findall(r'"(fx\w+)": build_', f.read()))
        with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
            used = set(re.findall(r"\t(fxhedge\w*|fxcattails)\t", f.read()))
        self.assertTrue(used)
        self.assertEqual(used - built, set())

    def test_own_blocks_are_textured_in_their_own_colour(self):
        # #24358: a featureless set and an sRGB factor drew lockers, crates and tank traps as plain pale slabs
        for rgb in ((0x3c, 0x46, 0x56), (0x6a, 0x6a, 0x68), (0x5a, 0x4a, 0x40), (0x8a, 0x6a, 0x48),
                    (0xb8, 0x99, 0x6a), (0xa0, 0xa4, 0xa4), (0x30, 0x30, 0x30)):
            blob = modelmap.box_glb(1, 1, 1, rgb)
            flat = json.loads(blob[20:20 + struct.unpack("<I", blob[12:16])[0]])["materials"][0]
            sid, factor = modelmap.own_set(rgb)
            mean, contrast = modelmap.OWN_SETS[sid]
            self.assertGreaterEqual(contrast, modelmap.OWN_MIN_CONTRAST, sid)
            for i in range(3):
                drawn = to_srgb(factor[i] * to_linear(mean[i])) * 255
                self.assertLess(abs(drawn - rgb[i]), 6, "%s %s channel %d drawn %d" % (sid, rgb, i, drawn))
                self.assertAlmostEqual(to_srgb(flat["pbrMetallicRoughness"]["baseColorFactor"][i]) * 255, rgb[i], delta=1)

    @unittest.skipUnless(os.environ.get("GS_PBR_STORE") and shutil.which("magick"), "needs GS_PBR_STORE and magick")
    def test_own_set_table_matches_the_store(self):
        for sid, (mean, contrast) in modelmap.OWN_SETS.items():
            path = os.path.join(os.environ["GS_PBR_STORE"], sid, "1k", "albedo.webp")
            got = [float(v) for v in subprocess.check_output(["magick", path, "-format",
                   "%[fx:mean.r] %[fx:mean.g] %[fx:mean.b] %[fx:standard_deviation/mean]", "info:"]).split()]
            for a, b in zip(got, list(mean) + [contrast]):
                self.assertAlmostEqual(a, b, delta=0.02, msg=sid)


if __name__ == "__main__":
    unittest.main()
