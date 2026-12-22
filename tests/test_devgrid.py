"""Developer measurement textures (dev/) convert to the grid look: no shared list and no default draws one as
brick, concrete or any other photo set."""

import os
import struct
import sys
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import licence, materials, rules, textures  # noqa: E402

RULES = os.path.join(os.path.dirname(HERE), "rules", "pbr")


def rows(name):
    with open(os.path.join(RULES, name), encoding="utf-8") as f:
        return [c for c in (line.rstrip("\n").split("\t") for line in f) if len(c) > 1 and not c[0].startswith("#")]


class DevGrid(unittest.TestCase):
    def test_no_shared_row_maps_a_dev_texture_to_a_non_grid_set(self):
        bad = ["%s: %s -> %s" % (f, c[0], c[1]) for f in ("textures.tsv", "pins.tsv") for c in rows(f)
               if licence.dev_grid(c[0]) and c[1] != licence.DEV_GRID]
        self.assertEqual(bad, [])

    def test_default_is_the_grid_in_the_originals_colour(self):
        table = licence.load()
        for name in ("dev/dev_measuregeneric01", "DEV/DEV_MeasureWall01a", "dev/reflectivity_10", "dev/graygrid",
                     "customdev/dev_measuregeneric01red", "dev/dev_blendmeasure2"):
            r = licence.replacement("pbr_Concrete030", (0.875, 0.5, 0.0), table, name)
            self.assertEqual((r["generic"], r["kind"], r["colour"]), ("devgrid", "generated", [0.875, 0.5, 0.0]), name)

    def test_dev_sand_is_speckle_in_the_originals_colour_not_a_grid(self):
        shared = {c[0]: c[1] for c in rows("textures.tsv")}
        for n in range(10, 100, 10):
            name = "dev/valuesand%d" % n
            self.assertFalse(licence.dev_grid(name), name)
            self.assertEqual(shared.get(name), licence.DEV_SAND, name)
        r = licence.replacement(licence.DEV_SAND, (0.558, 0.441, 0.323), licence.load(), "dev/valuesand20")
        self.assertEqual((r["kind"], r["file"]), ("generated", "textures/gen_devsand_8f7050.png"))    # eighths drew it olive
        self.assertNotEqual(textures.generate("devsand", r["colour"]), textures.generate("devgrid", r["colour"]))

    def test_the_dev_ladder_is_rungs_not_a_leaf_card(self):
        res = materials.Resolver(rows=rules.RuleSet().materials_view())
        props = {"additive": False, "alpha_test": True, "translucent": False, "source": "vmt"}
        self.assertEqual(res.kind("dev/dev_measureladder01", "devgrid", props), ("ladder", "row"))

    def test_a_pin_and_the_other_dev_textures_keep_their_look(self):
        table = licence.load()
        for name in ("dev/dev_water2", "dev/dev_hazzardstripe01a", "dev/dev_tvmonitor1a",
                     "dev/dev_measurerails01", "models/x/dev_measuregeneric01", "brick/brickwall002"):
            self.assertFalse(licence.dev_grid(name), name)
        r = licence.replacement("flat", (0.5, 0.5, 0.5), table, "dev/dev_measuregeneric01", "flat")
        self.assertEqual(r["generic"], "flat")

    def test_colour_the_compiler_lost_comes_from_the_name(self):
        r = licence.replacement("devgrid", None, licence.load(), "tfcustoms/color_orange", "devgrid")
        self.assertEqual(r["colour"], [0.875, 0.5, 0.0])

    def test_the_image_is_a_readable_grid(self):
        png = textures.generate("devgrid", (0.0, 0.0, 0.0))
        start = png.index(b"IDAT") + 4
        raw = zlib.decompress(png[start:start + struct.unpack(">I", png[start - 8:start - 4])[0]])
        line, square = raw[1], raw[(1 + 256 * 3) * 20 + 1 + 20 * 3]
        self.assertGreater(square, 40)          # not the near-black void
        self.assertGreater(line, square + 60)   # lines that show


if __name__ == "__main__":
    unittest.main()
