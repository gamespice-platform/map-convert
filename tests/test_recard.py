import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from gsbsp import rules  # noqa: E402
import recard  # noqa: E402


def card(material, colour=(0.6, 0.6, 0.58)):
    return {"material": material, "generic": "concrete", "glass": "foliage_card", "colour": list(colour), "free": "generated:foliage_card:9f9f9f",
            "tint": [1, 1, 1], "material_flags": ["alpha_test", "two_sided"], "area": 2.0}


class Recard(unittest.TestCase):
    def setUp(self):
        self.rs = rules.RuleSet.build()
        self.table = self.rs.free_table()

    def test_a_grey_decal_turns_solid_and_keeps_its_two_sides(self):
        s = card("decals/concrete_large_crack5_lg")
        self.assertTrue(recard.redraw(s, self.rs, self.table))
        self.assertNotIn("glass", s)
        self.assertEqual((["two_sided"], True), (s["material_flags"], s["two_sided"]))
        self.assertFalse(s["free"].startswith("generated:foliage_card"))

    def test_a_ceiling_frame_turns_into_a_grate(self):
        s = card("tile/vertigo_ceilingtileframe")
        self.assertEqual("grate", recard.redraw(s, self.rs, self.table)["generic"])
        self.assertEqual("grate", s["glass"])

    def test_plants_stay(self):
        for s in (card("models/ivy06a"), card("silkroad/donswhang/w_cd_ravi_gorge01_06"), card("custom/thing", (0.3, 0.4, 0.2))):
            self.assertIsNone(recard.redraw(s, self.rs, self.table))
            self.assertEqual("foliage_card", s["glass"])

    def test_only_a_name_with_grass_keeps_the_grass_pavers(self):
        s = {"material": "parking_lot/concrete_pillar_parking", "free": "pbr:pbr_grass_concrete_pavement"}
        self.assertTrue(recard.refused(s))
        self.assertFalse(recard.refused(dict(s, material="nature/grass_paver01")))


if __name__ == "__main__":
    unittest.main()
