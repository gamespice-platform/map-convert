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


if __name__ == "__main__":
    unittest.main()
