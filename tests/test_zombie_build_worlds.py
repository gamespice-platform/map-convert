"""build_worlds.py (the cropped zombie-zone maps) applies the game's texture rules, as `bsp.py regen` does."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "adapters", "zombie-zone-maps")]
os.environ.setdefault("GSBSP_PATH", ROOT)

sys.path.append(os.path.join(os.path.dirname(ROOT), "zombie-zone-maps", "tools"))
try:
    import build_worlds as B  # noqa: E402
except ImportError:
    B = None


@unittest.skipIf(B is None, "zombie-zone-maps is not checked out beside this repository")
class TextureRules(unittest.TestCase):
    def test_game_rows_apply(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "textures.tsv"), "w") as f:
                f.write("CONCRETE/CONCRETEWALL026F\tpbr_testset\t0.5,0.4,0.3\n")
            rs = B.texture_rules("zs_nowhere", d)
            self.assertEqual(rs.texture("concrete/concretewall026f")[::2], ("pbr_testset", "game"))

    def test_no_rules_folder(self):
        self.assertIsNotNone(B.texture_rules("zs_nowhere", os.path.join(HERE, "no-such-folder")).free_table())


if __name__ == "__main__":
    unittest.main()
