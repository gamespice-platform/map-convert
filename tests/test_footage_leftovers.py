"""Converter left-overs (fc-footage-fix-converter): windows and wall holes are categorised, and plain fixtures
(fences, pipes, lights) never get an unrelated library prop. Run: python3 -P tests/test_footage_leftovers.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from gsbsp import modelmap  # noqa: E402


def picks():
    out = {}
    with open(os.path.join(ROOT, "rules", "models", "picks.tsv")) as f:
        for line in f:
            if line.startswith("#"):
                continue
            c = line.rstrip("\n").split("\t")
            out[c[0]] = c
    return out


class Leftovers(unittest.TestCase):
    def test_windows_and_holes_have_a_category(self):
        cats = modelmap.categories()
        for key in ("models/props/cs_italy/it_wnda.mdl", "models/props/cs_militia/bathroomwallhole01_wood_broken.mdl",
                    "models/props/cs_militia/bathroomwallhole01_wood_broken_04.mdl", "models/props_2fort/window002.mdl",
                    "models/props_lights/flood_light_right001.mdl", "models/props/cs_assault/water_tower.mdl"):
            self.assertIsNotNone(modelmap.category_of(key, cats), key)

    def test_plain_fixtures_are_generated_not_props(self):
        p = picks()
        for key in ("models/props_lights/flood_light_right001.mdl",
                    "models/props_hydro/3pipe_turn_in.mdl", "models/blackclops/basketball.mdl",
                    "models/props/cs_italy/it_wnda.mdl"):
            self.assertIn(key, p, key)
            self.assertTrue(p[key][1].startswith("own_"), (key, p[key][1]))
        # a window with a window model of our own takes it, never a grey block or a stranger
        self.assertRegex(p["models/props_2fort/window002.mdl"][1], r"^dm_\w*window")

    def test_security_fences_are_see_through_lattices(self):
        # An opaque box for a chain-link fence blocks every sightline (cp-orange-superfort-tbr: 24 grey 10 m walls).
        p = picks()
        n = 0
        for key, row in p.items():
            if "/security_fence" in key and not any(w in key for w in ("_light", "_pole", "_section", "_skybox")):
                self.assertFalse(row[1].startswith("own_"), (key, row[1]))
                self.assertTrue(row[1].startswith(("dm_securityfence", "sf_", "ph_")), (key, row[1]))
                n += 1
        self.assertGreaterEqual(n, 18)
        # the 512 panel keeps the original's 9.95 m length (scale ~1), not a squashed or inflated stand-in
        self.assertAlmostEqual(float(p["models/props_gameplay/security_fence512.mdl"][2]), 9.95, delta=0.3)

    def test_gallery_props_are_modelled_not_boxes(self):
        # cp-gallery-b1 showed flat own boxes for the arrow, cubes, stand, globe, lights, rocket tube and beams
        p = picks()
        for name in ("arrow_art", "cubes_art", "saxton_stand", "globe", "light1_ceiling", "light4_ceiling",
                     "rocket_tube", "steel_beam", "steel_beam_med", "steel_beam_sml"):
            row = p["models/cp_gallery/%s.mdl" % name]
            self.assertTrue(row[1].startswith("dm_"), (name, row[1]))

    def test_wall_windows_are_not_the_factory_wedge(self):
        # harrington showed the Kenney factory window (a purple/yellow wedge) floating off the walls
        p = picks()
        for name in ("wndb", "wndb_interior", "wndc", "wndc_interior", "wndx1", "wndx1_interior", "wndx1open", "wndx2"):
            pick = p["models/props_windows/%s.mdl" % name][1]
            # the glass pane, or the original's own closed shutters
            self.assertTrue(pick == "dm_windowpane" or pick.startswith("own_set_") and pick.endswith("shutters"), (name, pick))

    def test_scale_is_the_measured_one(self):
        p = picks()
        dims = {}
        with open(os.path.join(ROOT, "rules", "models", "model_dims.tsv")) as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) >= 7 and not line.startswith("#"):
                    dims[c[0]] = max(float(c[4]) - float(c[1]), float(c[5]) - float(c[2]), float(c[6]) - float(c[3]))
        n = 0
        for key, row in p.items():
            if row[1].startswith("own_") and key in dims and "flood_light" in key:
                self.assertAlmostEqual(float(row[2]), dims[key], delta=0.05 + 0.02 * dims[key], msg=key)
                n += 1
        self.assertGreater(n, 0)

    def test_no_absurd_pairs(self):
        bad = [("pipe", "lamp"), ("pipe", "toilet"), ("fence", "toilet"), ("cone", "broccoli"), ("basketball", "duck"),
               ("flood_light", "stool"), ("flood_light", "chair"), ("window", "door"), ("tube", "toilet"),
               ("hatchback", "duck"), ("wood_", "sofa"), ("train_engine", "gate"), ("wrench", "rifle"),
               ("sign", "cone"), ("barrel", "crate"), ("door", "window")]
        for key, row in picks().items():
            stem = key.lower().rsplit("/", 1)[-1].replace("indoor", "")     # an indoor window is a window, not a door
            for name, lib in bad:
                self.assertFalse(name in stem and lib in row[1].lower(), (key, row[1]))

    def test_no_model_left_without_a_pick(self):
        """Every ranked FC model is either picked, generated (own_) or deliberately dropped."""
        import re
        drops = [l.split("\t")[0] for l in open(os.path.join(ROOT, "rules/models/dropped.tsv")) if l.strip() and not l.startswith("#")]
        for pat in ("christmas_lights_01.mdl", "volume_light_01.mdl", "police_car01_glass.mdl", "taxi_city_glass.mdl"):
            self.assertTrue(any(re.search(d, "x/" + pat) for d in drops), pat)

    def test_vehicles_get_cars(self):
        p = picks()
        for key, row in p.items():
            if key.lower().rsplit("/", 1)[-1] in ("moskovitch.mdl", "niva.mdl", "uaz.mdl"):
                self.assertEqual(row[1], "dm_carhatch", key)

    def test_footage_stock_models_have_a_measured_size(self):
        """Stock models the footage maps place (crates, door frames, windows) have a header size, so the prop fit
        measures them instead of leaving a 1 m stand-in (`unmeasured`)."""
        from gsbsp import modeldims
        dims = modeldims.load()
        for key, lo_h, hi_h in (("models/props_c17/oildrum001_explosive.mdl", 0.7, 1.1), ("models/props_foliage/cattails.mdl", 1.5, 2.6),
                                ("models/props_2fort/groundlight001.mdl", 0.01, 0.2)):
            self.assertIn(key, dims, key)
            lo, hi, _src = dims[key]
            self.assertTrue(lo_h <= hi[1] - lo[1] <= hi_h, "%s height %.2f" % (key, hi[1] - lo[1]))


if __name__ == "__main__":
    unittest.main()
