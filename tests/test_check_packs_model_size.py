"""check_packs rule 8: an oversized bundled model fails the pack."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import check_packs  # noqa: E402


class ModelSize(unittest.TestCase):
    def test_oversized_model_fails_and_small_one_passes(self):
        with tempfile.TemporaryDirectory() as root:
            for asset, size in (("pine", check_packs.MODEL_LIMIT + 1), ("rock", 100)):
                d = os.path.join(root, "worlds", "m1", "models", "polyhaven", asset)
                os.makedirs(d)
                with open(os.path.join(d, asset + ".bin"), "wb") as f:
                    f.truncate(size)  # sparse: no disk use
            bad = check_packs.model_size_offences(root, "m1")
            self.assertEqual(len(bad), 1)
            self.assertIn("polyhaven/pine", bad[0])


if __name__ == "__main__":
    unittest.main()
