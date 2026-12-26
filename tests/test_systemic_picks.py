#!/usr/bin/env python3
"""Table defects that showed on many maps (2026-12-22): trees drawn as palms, open doorways drawn as closed doors,
light shafts drawn as opaque ground."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gsbsp import modelmap, ownset, rules, standins, texgate  # noqa: E402


def picks():
    with open(os.path.join(ROOT, "rules", "models", "picks.tsv"), encoding="utf-8") as f:
        return {r[0]: r for r in (ln.split("\t") for ln in f.read().splitlines()) if len(r) >= 12}


def category(stem):
    return next(c for c in modelmap.categories() if c["name"].search(stem))


class Systemic(unittest.TestCase):
    def test_no_broadleaf_or_pine_is_a_palm(self):
        bad = [m for m, r in picks().items()
               if re.search(r"tree|baum|pine", m.rsplit("/", 1)[-1]) and not re.search(r"palm|coco|christmas", m)
               and re.search(r"palm|coconut", r[1])]
        self.assertEqual(bad, [])

    def test_tree_category_keeps_palms_for_palms(self):
        oak, palm = category("big_tree_x")["lib"], category("du_palm_x")["lib"]

        def allows(lib, ident):
            return any(a.search(ident.replace("-", "_")) for a in lib)
        self.assertFalse(allows(oak, "sf_coconut_tree_d14194"))
        self.assertFalse(allows(oak, "kenney_nature-kit_tree_palm"))
        self.assertTrue(allows(oak, "ph_island_tree_01"))
        self.assertTrue(allows(palm, "kenney_pirate-kit_palm-straight"))

    def test_shuttered_windows_are_shut_and_closed_ones_keep_their_shutters(self):
        # cherbourg drew both as a blue glass grid: "_shuttered" is shut shutters, "_closed" glazing between open ones
        rows, sets = picks(), ownset.load()
        for name in ("large1_shuttered", "large2_shuttered", "small3_shuttered"):
            self.assertIn(rows["models/props_windows/inset_windowframe_%s.mdl" % name][1], sets, name)
        for name in ("large1_closed", "large2_closed", "small3_closed"):
            self.assertEqual(rows["models/props_windows/inset_windowframe_%s.mdl" % name][1], "dm_shutterwindow", name)

    def test_louvred_street_windows_are_shut_shutters(self):
        # the originals are closed louvred shutters; cherbourg drew all six as a blue glass pane
        rows, sets = picks(), ownset.load()
        for name in ("wndb", "wndb_interior", "wndc", "wndc_interior", "wndc2", "wndc2_interior"):
            self.assertIn(rows["models/props_windows/%s.mdl" % name][1], sets, name)

    def test_cupboards_and_clay_pots_are_no_flat_toy_cabinet(self):
        # the furniture kit has no textures at all: zs_lens drew a pot and a cupboard as flat-colour cabinets
        self.assert_picked({"furniturecupboard001a": "ph_painted_wooden_cabinet", "cupboard1": "ph_painted_wooden_cabinet",
                            "terracotta01": "ph_planter_pot_clay"})

    def assert_picked(self, want):
        rows = {}
        for m, r in picks().items():
            rows.setdefault(m.rsplit("/", 1)[-1][:-4], []).append((m, r[1]))
        for name, ident in want.items():
            self.assertTrue(rows.get(name), name)
            for m, got in rows[name]:
                self.assertEqual(got, ident, m)
                self.assertFalse(standins.has_parts(m), m)

    def test_daybreak_props_are_the_kind_they_replace(self):
        self.assert_picked({
            "vrba1a": "fxbaretreewide", "tree_cliff_01a": "fxbaretreewide", "chimney1": "fxchimneystone",
            "chimney2": "fxchimneybrick", "chimney3": "fxchimneythree", "chimney4": "fxchimneytwo",
            "chimney5": "fxchimneysquare", "entarch1": "fxwayarched",
            "corner_rubble1": "dm_rubblepile", "edge_rubble1": "dm_rubblepile", "wall_rubble1": "dm_rubblepile", "floor_rubble1": "dm_rubblepile",
            "destroyed_floor_section1": "dm_rubblepile", "walldestroyed08a": "dm_concretewall", "physics_debris_wood5": "dm_woodfence", "walldestroyed06b": "dm_concretewall", "fireplace1": "dm_fireplace",
            "kubelwagen": "ph_covered_car", "truck002a_cab": "sf_destroyed_car_03_backrooms_car_gameready_efc4df"})

    def test_dormers_and_supply_crate_are_not_toy_coloured(self):
        rows, sets = picks(), ownset.load()
        # daybreak: orange and green birdhouse dormers, a cyan plastic crate for a wooden one
        for name in ("1", "1b", "2", "3"):
            self.assertIn(rows["models/props_exteriors/dormer%s.mdl" % name][1], sets, name)
        self.assertIn("wood", rows["models/props_crates/supply_crate03.mdl"][1])

    def test_doorways_are_open_frames(self):
        rows, sets = picks(), ownset.load()
        # modelled surrounds; as part boxes they drew flat grey on daybreak
        self.assert_picked({"doorway16_stone": "fxwaystone", "doorway16_stone_arched": "fxwayarched",
                            "doorway16_wood": "fxwaywood", "flash_arch1": "fxarchlow"})
        for name in ("02a", "05a", "07a"):
            self.assertIn(rows["models/props_doors/doorframe_%s.mdl" % name][1], sets, name)

    def test_block_set_picks_are_not_replaced_by_flat_part_blocks(self):
        rows, sets = picks(), ownset.load()
        both = [m for m, r in rows.items() if r[1] in sets and standins.has_parts(m)]
        self.assertEqual(both, [])   # part blocks win over a pick and are untextured: grey doorframes (cp_gold_rush)

    def test_wide_sliding_door_is_left_to_the_shape_match(self):
        self.assertNotIn("models/props_gameplay/door_slide_large_door.mdl", picks())
        self.assertEqual(category("door_slide_large_door")["shape"], "none")

    def test_narrow_sliding_door_is_a_door_model(self):
        self.assertEqual(picks()["models/props_gameplay/door_slide_door.mdl"][1], "dm_slidedoor")
        self.assertTrue(category("door_slide_door")["lib"][0].search("dm_slidedoor"))

    def test_landing_craft_are_open_boats(self):
        for name in ("open", "closed"):
            self.assertEqual(picks()["models/props_vehicles/lcvp_%s.mdl" % name][1], "dm_lcvp_" + name)
            self.assertTrue(category("lcvp_" + name)["lib"][0].search("dm_lcvp_" + name))

    def test_light_shafts_glow(self):
        r = rules.RuleSet([rules.load_tier("converter", os.path.join(ROOT, "rules"))])
        for name in ("models/effects/vol_light001", "dormantlemon/vol_light001"):
            self.assertEqual((r.material(name, None) or {}).get("kind"), "glow", name)

    def test_common_stock_textures_keep_their_colour(self):
        """Each set is within the texture gate's limit of the colour the maps measured for the original."""
        lib = os.environ.get("GS_ART_LIBRARY", "/home/gamedev/art-library/materials")
        if not os.path.isfile(os.path.join(lib, "manifest.tsv")):
            self.skipTest("no PBR library")
        sets = texgate.load_sets(lib)
        with open(os.path.join(ROOT, "rules", "pbr", "textures.tsv")) as fh:
            cells = [line.rstrip("\n").split("\t") for line in fh if "\t" in line and not line.startswith("#")]
        rows = {c[0]: c[1] for c in cells}
        tints = {c[0]: [float(v) for v in c[2].split(",")] for c in cells if len(c) > 2 and c[2]}
        # concretefloor002b is HL2's grey copy. TF2 ships a warm pale one of the same name, (0.72, 0.64, 0.57): the shared
        # pin is wrong for a TF2 map, which needs its own row in rules/<map>/textures.tsv.
        for name, colour in (("concrete/floor_carpet001", (0.21, 0.21, 0.22)), ("concrete/floor_carpet002", (0.45, 0.2, 0.18)),
                             ("concrete/concretefloor002b", (0.42, 0.41, 0.4)), ("concrete/concretewall002b", (0.69, 0.7, 0.69)),
                             ("concrete/concretewall008b", (0.79, 0.78, 0.76)), ("concrete/concretewall013a", (0.55, 0.55, 0.55)),
                             ("metal/citadel_tilefloor016a", (0.12, 0.11, 0.08)), ("metal/ibeam001", (0.4, 0.37, 0.37)),
                             ("metal/ibeam002", (0.39, 0.36, 0.36)), ("de_train/train_metalceiling_02", (0.14, 0.13, 0.12)),
                             ("concrete/computerwall003", (0.59, 0.24, 0.1)), ("concrete/computerwall003b", (0.57, 0.24, 0.11)),
                             ("concrete/concretewall006", (0.94, 0.77, 0.43)), ("brick/brickwall004a", (0.48, 0.34, 0.31)),
                             ("stone/stonefloor006a", (0.39, 0.36, 0.35)), ("tile/tilewall009b", (0.65, 0.63, 0.56)),
                             ("wood/milroof005", (0.26, 0.18, 0.13)), ("tile/tile_ceiling_001a", (0.78, 0.79, 0.78)),
                             ("wood/wall001", (0.91, 0.9, 0.83)), ("rubble/ava_edge1", (0.41, 0.39, 0.32)),
                             ("rubble/ava_edge3", (0.31, 0.27, 0.23)), ("rubble/ava_edge4", (0.29, 0.25, 0.21)),
                             ("rubble/debrisedge001", (0.51, 0.51, 0.48)), ("rubble/k_rubble1", (0.36, 0.34, 0.31)),
                             ("rubble/donner_rubble1", (0.47, 0.46, 0.39)), ("nature/rockwall007", (0.62, 0.47, 0.34)),
                             ("nature/rockwall021e", (0.22, 0.21, 0.16)), ("test/color_blue", (0, 0, 1))):
            drawn = [a * t for a, t in zip(sets[rows[name][len("pbr_"):]][0], tints.get(name, (1, 1, 1)))]
            self.assertLessEqual(texgate.distance(colour, drawn), texgate.WRONG, name)


if __name__ == "__main__":
    unittest.main()
