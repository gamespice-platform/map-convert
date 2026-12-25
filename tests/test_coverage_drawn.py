import unittest

from gsbsp import coverage


class DrawnModels(unittest.TestCase):
    def test_a_drawn_model_is_not_unmapped(self):
        used = {"models/a/Hose.mdl": None, "models/a/gone.mdl": None, "models/a/tree.mdl": "default"}
        records = [{"model": "models/a/hose.mdl", "stand_in": "lib/own_box_1x1x1_000000"},
                   {"model": "models/a/gone.mdl"}]
        got = coverage.drawn_models(used, records)
        self.assertEqual(got["models/a/Hose.mdl"], "picked")
        self.assertIsNone(got["models/a/gone.mdl"])
        self.assertEqual(got["models/a/tree.mdl"], "default")


if __name__ == "__main__":
    unittest.main()
