"""A texture that is one colour keeps its own colour instead of a photo set, and the texture gate takes it."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from gsbsp import licence, texgate, vtf  # noqa: E402

PURPLE = [0.52, 0.26, 0.8]


class UniformTexture(unittest.TestCase):
    def test_measure(self):
        self.assertTrue(vtf.uniform([(133, 66, 205, 255)] * 200 + [(130, 70, 200, 255)] * 50))
        self.assertFalse(vtf.uniform([(120, 120, 120, 255), (140, 140, 140, 255)] * 100))    # a low-contrast wall
        self.assertFalse(vtf.uniform([]))

    def test_draws_its_own_colour(self):
        r = licence.replacement("wood", PURPLE, licence.load(), "simpsons/purple", uniform=True)
        self.assertEqual(r["generic"], "flat")
        self.assertEqual(r["kind"], "generated")
        key = licence.flat_key(PURPLE, True)
        self.assertEqual(r["file"], "textures/gen_flat_%s_even.png" % key.rsplit(":", 1)[1])
        self.assertEqual(r["grain"], licence.textures.EVEN_GRAIN)
        self.assertTrue(texgate.flat_is_right("simpsons/purple", PURPLE, key, True))
        self.assertFalse(texgate.flat_is_right("simpsons/purple", PURPLE, key, False))

    def test_pin_and_glass_win(self):
        table = licence.load()
        self.assertNotEqual(licence.replacement("glass", PURPLE, table, "x/glass", uniform=True)["generic"], "flat")
        pinned = licence.replacement("wood", PURPLE, table, "simpsons/purple", "wood", uniform=True)
        self.assertEqual(pinned, licence.replacement("wood", PURPLE, table, "simpsons/purple", "wood"))    # a pin is as before


if __name__ == "__main__":
    unittest.main()
