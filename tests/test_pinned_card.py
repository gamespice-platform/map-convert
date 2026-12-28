import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gsbsp import mesh  # noqa: E402


def surface(material, why="alpha_test"):
    return types.SimpleNamespace(material=material, glass="foliage_card", generic="pbr_Fabric036", tint=[1.0, 0.5, 0.5], two_sided=False, water=False, decal=None,
                                 props={"translucent": True, "alpha_test": False, "two_sided": False, "why": why})


class PinnedOverCard(unittest.TestCase):
    def run_on(self, s, pin="pbr_Fabric036"):
        return mesh.pinned_over_card([s], lambda _m: pin, lambda _m: (pin, None, "map"))

    def test_pinned_banner_draws_its_set_solid(self):
        s = surface("mrmof/banner01")
        self.assertEqual({"mrmof/banner01"}, self.run_on(s))
        self.assertEqual((None, "pbr_Fabric036", None, False), (s.glass, s.generic, s.tint, s.props["translucent"]))

    def test_pinned_face_only_the_flag_calls_see_through_is_solid(self):
        s = surface("signs/hazard_yellow001_decal", why="unknown")
        s.glass = None
        self.assertEqual({s.material}, self.run_on(s))
        self.assertFalse(s.props["translucent"])

    def test_unpinned_and_named_foliage_stay_cards(self):
        for s, pin in ((surface("mrmof/banner01"), None), (surface("decals/ivy01"), "pbr_Grass001"),
                       (surface("mrmof/banner01", why="row"), "pbr_Fabric036"), (surface("mrmof/banner01"), "foliage_card")):
            self.assertEqual(set(), self.run_on(s, pin))
            self.assertEqual("foliage_card", s.glass)

    def test_an_unpinned_guess_is_leaves_only_when_it_is_green(self):
        for colour, glass in (([0.6, 0.6, 0.58], None), ([0.3, 0.4, 0.2], "foliage_card"), (None, "foliage_card")):
            s = surface("decals/concrete_large_crack5_lg")
            s.colour = colour
            self.run_on(s, None)
            self.assertEqual((glass, "pbr_Fabric036"), (s.glass, s.generic))

    def test_a_leaf_row_a_person_wrote_wins_over_the_colour(self):
        s = surface("silkroad/donswhang/w_cd_ravi_gorge01_06")
        s.colour = [0.5, 0.38, 0.38]
        self.assertEqual(set(), mesh.pinned_over_card([s], lambda _m: None, lambda _m: ("foliage_card", None, "default")))
        self.assertEqual("foliage_card", s.glass)


if __name__ == "__main__":
    unittest.main()
