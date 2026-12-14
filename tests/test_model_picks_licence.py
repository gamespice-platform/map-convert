"""Every row of rules/models/picks.tsv names a free or own model with its source, author, URL and an allowed licence, and
never a Valve model. Run: python3 -P tests/test_model_picks_licence.py"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gsbsp import licence  # noqa: E402


class PicksLicence(unittest.TestCase):
    def rows(self):
        with open(os.path.join(ROOT, "rules", "models", "picks.tsv")) as f:
            return [l.rstrip("\n").split("\t") for l in f if l.strip() and not l.startswith("#")]

    def test_every_pick_is_credited_and_allowed(self):
        for r in self.rows():
            self.assertGreaterEqual(len(r), 12, r[:2])
            model, lib = r[0], r[1]
            self.assertTrue(r[7] and r[8].startswith("http") and r[9], "no source/url/author: " + model)
            self.assertIn(r[10], licence.ALLOWED, "licence not allowed: " + model)
            self.assertFalse(r[11].lower().endswith((".mdl", ".vtf", ".vmt", ".vvd")), "Valve file: " + model)
            self.assertNotEqual(lib, "")

    # Library models that render wrong in the engine; a pick naming one fails (the model draws as a generated block until a clean one is picked).
    DENIED = {
        "sf_metal_cabinet_low_poly_105372": "its shared metallic-roughness map is fully metallic and smooth with a mosaic normal map: "
                                            "the resupply locker drew as coloured noise on cp-orange-x3 (video 2026-12-14)",
        "sf_modern_bench_1_caa451": "spec-gloss glb with a mosaic normal map: the bench drew as coloured checker noise on cp-orange-x3 (roam 2026-12-14)",
    }

    def test_no_pick_names_a_model_known_to_render_wrong(self):
        for r in self.rows():
            self.assertNotIn(r[1], self.DENIED, "%s -> %s: %s" % (r[0], r[1], self.DENIED.get(r[1])))


if __name__ == "__main__":
    unittest.main()
