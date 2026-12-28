"""gsbsp.climate: the guess, the declared key, and the rule tier's override."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
from gsbsp import climate, environment, rules  # noqa: E402

def rain(kind):
    return {"classname": "func_precipitation", "keys": {"preciptype": kind}}


class Climate(unittest.TestCase):
    def test_guess(self):
        d = climate.detect
        self.assertEqual(d({}, "cp_keep"), "temperate")
        self.assertEqual(d({"environment": {"climate": "Arid"}, "entities": [rain("3")]}), "arid")
        self.assertEqual(d({"entities": [rain("3")]}), "snowy")
        self.assertEqual(d({"entities": [rain("0")]}), "rainy")
        self.assertEqual(d({"entities": [rain("2")]}), "temperate")
        self.assertEqual(d({"lighting": {"sky_name": "space_9"}}, "dm_snow"), "indoor")
        self.assertEqual(d({"lighting": {"sky_name": "sky_desert01"}}), "arid")
        self.assertEqual(d({}, "de_dust2"), "arid")
        self.assertEqual(d({}, "dm_office"), "temperate")  # "ice" only at a word start
        self.assertEqual(d({"surfaces": [{"material": "nature/snowfloor001a", "index_count": 30},
                                         {"material": "brick/a", "index_count": 70}]}), "snowy")
        self.assertEqual(d({"surfaces": [{"material": "stone/sandstonewall", "index_count": 10}]}), "temperate")
        self.assertEqual(d({"environment": {"fog": {"colour": [0.8, 0.6, 0.4]}}}), "temperate")

        cactus = {"props": [{"model": "models/props_foliage/cactus01.mdl"}]}
        self.assertEqual(d(cactus, "ctf_bank_job"), "temperate")  # a pot plant alone decides nothing
        self.assertEqual(d({**cactus, "lighting": {"fog": {"colour": [0.8, 0.6, 0.4]}}}, "cp_x"), "arid")

    def test_override(self):
        env = environment.apply_overrides({"sun": None}, {"climate": "tropical"})
        self.assertEqual(climate.detect({"environment": env}, "dm_snow"), "tropical")
        env = environment.apply_overrides({"sun": {}}, {"climate": "coastal", "ambient_chroma": 0.5})
        self.assertEqual((env["climate"], env["sun"]), ("coastal", {"ambient_chroma": 0.5}))
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "environment.json"), "w") as f:
                json.dump({"climate": "monsoon"}, f)
            with self.assertRaises(ValueError):
                rules._from_dir(rules.Tier("t"), d)


if __name__ == "__main__":
    unittest.main()
