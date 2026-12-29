"""The model library mapper: size matching, picking by name words, shipping a pick.
Run: python3 -P tests/test_modelmap.py
"""

import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import modelmap, ownshapes  # noqa: E402


def rec(ident, dims, source="Poly Haven"):
    return {"id": ident, "source": source, "url": "https://x/" + ident, "author": "A", "licence": "CC0-1.0",
            "dims": dims, "file": ident + "/" + ident + ".glb", "own": False}


class TriBudget(unittest.TestCase):
    def write(self, d, counts):
        import json
        acc = [{"count": c} for c in counts]
        prims = [{"indices": i, "attributes": {"POSITION": i}} for i in range(len(counts))]
        p = os.path.join(d, "m.gltf")
        with open(p, "w") as f:
            json.dump({"accessors": acc, "meshes": [{"primitives": prims}]}, f)
        return p

    def test_counts_and_warns_over_budget(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            p = self.write(d, [3000, 6000])
            self.assertEqual(modelmap.gltf_triangles(p), 3000)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(modelmap.warn_heavy("m.gltf", p, budget=500), 3000)
                self.assertEqual(modelmap.warn_heavy("m.gltf", p, budget=0), 0)
            self.assertEqual(err.getvalue().count("over the 500 budget"), 1)
            self.assertEqual(modelmap.gltf_triangles(os.path.join(d, "none.gltf")), 0)


class ModelMap(unittest.TestCase):
    def test_distance_exact_and_turned(self):
        d, s, t = modelmap.distance((0.6, 1.0, 0.4), (0.4, 1.0, 0.6))
        self.assertEqual(t, 0)
        self.assertAlmostEqual(s, 1.0, places=3)
        d1, s1, t1 = modelmap.distance((0.4, 1.0, 0.6), (0.4, 1.0, 0.6))
        self.assertEqual(t1, 1)
        self.assertLess(d, 0.01)

    def test_a_model_with_a_known_front_keeps_its_facing(self):
        vend = rec("sf_red_japanese_vending_machine_a8a687", (0.8, 1.9, 1.2))
        for size in ((0.8, 1.9, 1.2), (1.2, 1.9, 0.8)):
            self.assertEqual(modelmap.match(size, vend)[2], 3)
        # three quarter turns pair the original's x with the model's depth z, as one does
        self.assertEqual(modelmap.match((1.2, 1.9, 0.8), vend)[:2], modelmap.distance((1.2, 1.9, 0.8), vend["dims"], front=1)[:2])
        self.assertAlmostEqual(modelmap.match((1.2, 1.9, 0.8), vend)[1], 1.0, places=3)

    def test_an_original_fronted_on_z_turns_the_model_to_it(self):
        vend = rec("sf_red_japanese_vending_machine_a8a687", (0.8, 1.9, 1.2))
        got = modelmap.match((0.914, 1.6, 0.774), vend, "models/props/cs_office/vending_machine.mdl")
        self.assertEqual(got[2], 1)

    def test_distance_prefers_closer_scale(self):
        near = modelmap.distance((1, 1, 1), (1.1, 1.1, 1.1))[0]
        far = modelmap.distance((1, 1, 1), (4, 4, 4))[0]
        self.assertLess(near, far)

    def test_pick_by_name_word(self):
        cat = {"lib": [modelmap.re.compile(r"(?<![a-z0-9])(?:chair)(?![a-z0-9])")]}
        lib = [rec("ph_chair_01", (0.5, 0.9, 0.5)), rec("ph_table_01", (0.5, 0.9, 0.5))]
        got = modelmap.pick("models/props/chair.mdl", (0.5, 0.9, 0.5), cat, lib)
        self.assertEqual(got[0]["id"], "ph_chair_01")
        self.assertIsNone(modelmap.pick("x", (0.5, 0.9, 0.5), {"lib": [modelmap.re.compile("sofa")]}, lib))

    def test_thin_target_ignores_thickness(self):
        d, _s, turns = modelmap.distance((0.91, 2.06, 0.04), (0.9, 2.0, 0.12))
        self.assertEqual(turns, 1)
        self.assertLess(d, 0.2)

    def test_category_ignores_extension_and_folder(self):
        cats = modelmap.categories()
        self.assertIsNotNone(modelmap.category_of("props/x/kk_barrel.mdl", cats))
        self.assertIsNone(modelmap.category_of("props/de_inferno/zzzz.mdl", cats))

    def test_weapon_props_get_a_gun_not_a_box(self):
        cats = modelmap.categories()
        want = {"w_pist_deagle": "dm_weaponpistol", "w_snip_awp": "dm_weaponsniper", "w_smg_mp5": "dm_weaponsmg",
                "w_rif_aug": "dm_weaponrifle", "w_shot_m3super90": "dm_weaponshotgun", "w_rocket_launcher": "dm_weaponlauncher",
                "w_mach_m249para": "dm_weaponlmg", "w_knife_ct": "dm_weaponknife", "w_c4_planted": "dm_weaponc4", "w_zzz_unknown": "dm_weaponrifle"}
        for stem, ident in want.items():
            cat = modelmap.category_of("weapons/" + stem + ".mdl", cats)
            self.assertIsNotNone(cat, stem)
            self.assertTrue(cat["fixed"], stem)
            self.assertTrue(cat["lib"][0].search(ident), stem)
        self.assertFalse(modelmap.category_of("props/chair.mdl", cats)["fixed"])

    def test_fixed_pick_sizes_a_weapon_by_its_category(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "manifest.tsv"), "w", encoding="utf-8") as f:
                f.write("dm_weaponpistol\tGamespice map Blender model\thttps://x\tTMC\tCC0-1.0\tpistol\t0.22\t0.155\t0.03\tdotmap/dm_weaponpistol/dm_weaponpistol.glb\n")
            modelmap._FIXED.clear()
            try:
                got = modelmap.fixed_pick("models/weapons/w_pist_deagle.mdl", root)
                self.assertEqual(got["stand_in"], "lib/dm_weaponpistol")
                self.assertEqual(got["row"]["licence"], "CC0-1.0")
                self.assertAlmostEqual(got["size"], 0.22, delta=0.03)
                self.assertIsNone(modelmap.fixed_pick("models/props/chair.mdl", root))
            finally:
                modelmap._FIXED.clear()

    def test_own_flag_accepts_gamespice_and_legacy_tmc_sources(self):
        for src, own in (("Gamespice generated model", True), ("TMC generated model", True), ("Poly Haven", False)):
            with tempfile.TemporaryDirectory() as root:
                with open(os.path.join(root, "manifest.tsv"), "w", encoding="utf-8") as f:
                    f.write("m1\t%s\thttps://x\ta\tCC0-1.0\tt\t1\t1\t1\tm1/m1.glb\n" % src)
                self.assertEqual(modelmap.manifest(root)[0]["own"], own, src)

    def test_a_model_nothing_names_is_never_picked_by_size(self):
        dims = {"models/siren9.mdl": ((0.0, 0.0, 0.0), (0.3, 0.6, 0.3))}
        cat, size, _centre, _base = modelmap.target("models/siren9.mdl", [], dims)
        self.assertIs(cat, modelmap.GENERIC)
        self.assertIsNone(cat["lib"])
        self.assertEqual(size, [0.3, 0.6, 0.3])

    @unittest.skipUnless(importlib.util.find_spec("trimesh"), "needs the trimesh package (pip install trimesh), which writes the generated stand-in models")
    def test_own_model_and_ship(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as store:
            r = modelmap.own_model(root, "box", (0.5, 0.2, 0.3), "e8e8e0")
            self.assertTrue(os.path.isfile(os.path.join(root, r["file"])))
            self.assertEqual(r["licence"], "CC0-1.0")
            self.assertEqual(modelmap.ship(r, store, root), r["file"])
            self.assertTrue(os.path.isfile(os.path.join(store, r["file"])))

    def test_own_box_regenerates_from_its_id_without_trimesh(self):
        import json, struct
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as store:
            row = {"file": "own/own_box_42x14x43_303030/own_box_42x14x43_303030.glb"}
            self.assertEqual(modelmap.ship(row, store, root), row["file"])
            g = open(os.path.join(store, row["file"]), "rb").read()
            n = struct.unpack("<I", g[12:16])[0]
            doc = json.loads(g[20:20 + n])
            self.assertEqual(struct.unpack("<I", g[8:12])[0], len(g))
            self.assertEqual(doc["accessors"][1]["max"], [0.21, 0.14, 0.215])
            self.assertEqual(doc["accessors"][1]["min"], [-0.21, 0.0, -0.215])
            # 6733b3d wrote no bufferViews: every own model failed to parse and was drawn as its flat grey box
            views = doc.get("bufferViews", [])
            for a in doc["accessors"] + doc.get("images", []):
                self.assertLess(a["bufferView"], len(views))
            self.assertEqual(sum(v["byteLength"] + (-v["byteLength"] % 4) for v in views), doc["buffers"][0]["byteLength"])
            self.assertTrue(os.path.isfile(os.path.join(root, "own", "own_box_42x14x43_303030", "model.json")))

    def test_own_box_faces_the_original_at_no_turn(self):
        # #15430: an own box is picked at 0 turns, which pairs the original's x with the glb's depth (the runtime turns
        # a stand-in's +Z onto the original's +X). It was written with its width along x: every box a quarter off.
        with tempfile.TemporaryDirectory() as root:
            r = modelmap.own_model(root, "box", (2.0, 1.0, 0.5), "303030")
            self.assertEqual(r["dims"], (0.5, 1.0, 2.0))
            self.assertEqual(r["id"], "own_box_50x100x200_303030")
            self.assertEqual(modelmap.distance((2.0, 1.0, 0.5), r["dims"])[2], 0)
            g = open(os.path.join(root, r["file"]), "rb").read()
            import json, struct
            doc = json.loads(g[20:20 + struct.unpack("<I", g[12:16])[0]])
            self.assertEqual(doc["accessors"][1]["max"], [0.25, 1.0, 1.0])

    def test_refit_turns_a_pick_made_before_its_model_was_measured(self):
        # A van picked against its category's size (long in z) kept turn 0 after model_dims measured it long in x.
        cats = [{"name": modelmap.re.compile("van"), "lib": [modelmap.re.compile("van")], "dims": (1.8, 1.7, 4.4),
                 "shape": "box", "colour": "7a6a58", "fixed": False}]
        lib = [rec("dm_panelvan", (4.4, 1.7, 1.8), source="Gamespice generated model")]
        dims = {"models/van.mdl": ((-2.2, 0.0, -0.9), (2.2, 1.7, 0.9)), "models/van_box.mdl": ((-2.0, 0.0, -0.5), (2.0, 1.0, 0.5))}
        credit = ["S", "U", "A", "CC0-1.0"]
        rows = [["models/van.mdl", "dm_panelvan", "4.4000", "0", "0.0000", "0.0000", "0.0000"] + credit + ["f.glb"],
                ["models/van_box.mdl", "own_box_400x100x100_7a6a58", "4.0000", "0", "0.0000", "0.0000", "0.0000"] + credit + ["x"],
                ["models/stairs.mdl", "kenney_stairs", "5.0000", "1", "0.0000", "0.0000", "0.0000"] + credit + ["k.glb"],
                ["models/van.mdl", "dm_panelvan", "6.0000", "2", "0.0000", "0.0000", "0.0000"] + credit + ["f.glb"]]
        with tempfile.TemporaryDirectory() as root:
            out, changed = modelmap.refit(rows, cats, dims, lib, root)
            self.assertEqual(changed, 2)
            self.assertEqual(out[3], rows[3])     # turned two quarters by hand: kept
            self.assertEqual(out[0][1:4], ["dm_panelvan", "4.4000", "1"])
            self.assertEqual(out[1][1], "own_box_100x100x400_7a6a58")
            self.assertEqual(out[1][11], "own/own_box_100x100x400_7a6a58/own_box_100x100x400_7a6a58.glb")
            self.assertEqual(out[2], rows[2])     # no category names it: left as set


    def test_portable_stairs_are_a_staircase_not_a_table(self):
        # cp_orange_x3 (owner 2026-11-10): the trainyard's portable stairs are the climb to the wall top. The free
        # name table's `table` matched "portable" and drew a bench; the library pick is a staircase as tall as that wall.
        from gsbsp import standins
        free = standins.models()
        self.assertIsNone(free.get("props_trainyard/portable_stairs001.mdl"))
        self.assertEqual(free.get("props_c17/furnituretable001a.mdl")["stand_in"], "table")
        pick = standins.picks()["models/props_trainyard/portable_stairs001.mdl"]
        # Eleven treads, not the prototype kit's four: a 1.2 m step reads as a block, not a climb.
        self.assertEqual(pick["stand_in"], "lib/kenney_furniture-kit_stairs")
        self.assertGreaterEqual(pick["size"], 4.5)
        self.assertEqual(pick["row"]["licence"], "CC0-1.0")


class ShapeFit(unittest.TestCase):
    """Size and shape drive a pick: modelmap keeps only what the convert's fit pass will draw, not box."""

    def test_fits_shape_keeps_alike_and_refuses_a_slab_for_a_rail(self):
        from gsbsp import standins
        self.assertTrue(standins.fits_shape([0.06, 0.82, 1.23], [0.05, 0.9, 1.2], 1.23))
        # a 6 cm railing drawn as a 1 m deep fence: the convert would box it
        self.assertFalse(standins.fits_shape([0.06, 0.82, 1.23], [1.0, 0.9, 1.2], 1.23))
        self.assertTrue(standins.wrong_shape([0.06, 0.82, 1.23], [1.0, 0.9, 1.2]))
        # no measure, nothing to check
        self.assertTrue(standins.fits_shape([], [1, 1, 1], 1.0))

    def test_fit_drawn_rescales_outside_the_band(self):
        from gsbsp import standins
        out, rescaled = standins.fit_drawn([1, 1, 1], [1, 1, 1], 1.1)
        self.assertFalse(rescaled)
        self.assertAlmostEqual(max(out), 1.1)
        out, rescaled = standins.fit_drawn([1, 1, 1], [1, 1, 1], 3.0)
        self.assertTrue(rescaled)
        self.assertAlmostEqual(max(out), 1.0)

    def test_thin_railing_picks_the_thin_model(self):
        cat = {"lib": [modelmap.re.compile("fence")]}
        deep = rec("kit_fence_deep", (1.2, 0.9, 1.0))
        thin = rec("kit_fence_thin", (1.2, 0.9, 0.06))
        self.assertFalse(modelmap.fits((0.06, 0.82, 1.23), deep["dims"], 1.0))
        self.assertTrue(modelmap.fits((0.06, 0.82, 1.23), thin["dims"], 1.0))
        got = modelmap.pick("models/props/railing03.mdl", (0.06, 0.82, 1.23), cat, [deep, thin])
        self.assertEqual(got[0]["id"], "kit_fence_thin")
        # with only the deep one there is no pick (an own box at the measured size), never a boxed library model
        self.assertIsNone(modelmap.pick("models/props/railing03.mdl", (0.06, 0.82, 1.23), cat, [deep]))

    def test_misfits_lists_boxed_and_own_rows_but_not_sky(self):
        from unittest import mock
        from gsbsp import standins
        tail = ["0", "0", "0", "s", "u", "a", "CC0-1.0", "f.glb"]
        rows = [["models/a/rail.mdl", "kit_fence_deep", "1.23", "0"] + tail,
                ["models/a/rail_ok.mdl", "kit_fence_thin", "1.23", "0"] + tail,
                ["models/a/crate.mdl", "own_box_100x100x100_aabbcc", "1.0", "0"] + tail,
                ["models/props_skybox/rail.mdl", "own_box_100x100x100_aabbcc", "1.0", "0"] + tail,
                ["models/a/unmeasured.mdl", "own_box_100x100x100_aabbcc", "1.0", "0"] + tail,
                ["models/a/short.mdl", "own_box_100x100x100_aabbcc"]]
        rail = ((0, 0, 0), (0.06, 0.82, 1.23))
        dims = {"models/a/rail.mdl": rail, "models/a/rail_ok.mdl": rail, "models/a/crate.mdl": ((0, 0, 0), (1, 1, 1)),
                "models/props_skybox/rail.mdl": rail, "models/a/short.mdl": rail}
        lib = {"lib/kit_fence_deep": (1.2, 0.9, 1.0), "lib/kit_fence_thin": (1.2, 0.9, 0.06)}
        with mock.patch.object(standins, "standin_dims", lambda s: lib.get(s)):
            self.assertEqual(modelmap.misfits(rows, dims), ["models/a/rail.mdl", "models/a/crate.mdl"])

    def test_a_short_candidate_loses_to_one_that_fills(self):
        cat = {"lib": [modelmap.re.compile("fence")]}
        size = (4.0, 1.0, 0.3)
        short, full = rec("ph_fence_a", (0.3, 1.0, 1.2)), rec("ph_fence_b", (0.3, 1.0, 3.6))
        self.assertEqual(modelmap.pick("x/fence.mdl", size, cat, [short, full])[0]["id"], "ph_fence_b")
        self.assertLess(modelmap.fill(size, short["dims"], 0), 0.6)
        self.assertGreater(modelmap.fill(size, full["dims"], 0), 0.85)

    def test_a_kit_is_picked_only_when_its_row_names_it(self):
        kit = [rec("kenney_castle-kit_gate", (0.5, 1.0, 1.0), "Kenney")]
        for word, want in (("gate", None), ("kenney_castle_kit_gate", "kenney_castle-kit_gate")):
            got = modelmap.pick("x/gate.mdl", (1.0, 1.0, 0.5), {"lib": [modelmap.re.compile(word)]}, kit)
            self.assertEqual(got and got[0]["id"], want)

    def test_underfilled_repicks_only_for_a_clear_gain(self):
        cats = [{"name": modelmap.re.compile("fence"), "lib": [modelmap.re.compile("fence")]}]
        dims = {"x/fence.mdl": ((-2.0, 0.0, -0.15), (2.0, 1.0, 0.15))}
        short, full = rec("ph_fence_a", (0.3, 1.0, 1.2)), rec("ph_fence_b", (0.3, 1.0, 3.6))

        def row(ident, turns="0"):
            return ["x/fence.mdl", ident, "1.0", turns, "0", "0", "0", "s", "u", "a", "CC0-1.0", "f"]
        out, changes = modelmap.underfilled([row("ph_fence_a")], cats, dims, [short, full], "/none")
        self.assertEqual((out[0][1], len(changes)), ("ph_fence_b", 1))
        for keep in (row("ph_fence_b"), row("ph_fence_a", "2"), row("own_box_10x10x10_c0ffee")):
            self.assertEqual(modelmap.underfilled([keep], cats, dims, [short, full], "/none"), ([keep], []))
        # a toy kit at 1.7 times the fill does not displace a scanned model
        toy = rec("kenney_nature-kit_fence", (0.3, 1.0, 2.0), "Kenney")
        self.assertEqual(modelmap.underfilled([row("ph_fence_a")], cats, dims, [short, toy], "/none")[1], [])

    def test_models_named_like_another_thing(self):
        cats = modelmap.categories()
        for model in ("props/weaponstripper.mdl", "props_combine/combine_emitter01.mdl", "props/wall_console1.mdl", "props/hedgehog01.mdl"):
            cat = modelmap.category_of(model, cats)
            self.assertTrue(cat is None or cat["lib"] is None, model)
        cat = modelmap.category_of("props/de_inferno/de_inferno_boulder_03.mdl", cats)
        self.assertTrue(any(rx.search("ph_boulder_01") for rx in cat["lib"]))

    def test_light_cones_are_dropped(self):
        dropped = [modelmap.re.compile(ln.split("\t")[0]) for ln in open(modelmap.standins.DROPPED_PATH, encoding="utf-8")
                   if ln.strip() and not ln.startswith("#")]
        self.assertTrue(any(rx.search("models/effects/light_cone_farm_32.mdl") for rx in dropped))

    def test_a_texture_the_store_links_to_its_source_is_left_alone(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            src, dst = os.path.join(t, "lib"), os.path.join(t, "store")
            os.makedirs(src)
            os.makedirs(dst)
            for name in ("colormap.png", "other.png"):
                with open(os.path.join(src, name), "w") as f:
                    f.write(name)
            os.symlink(os.path.join(src, "colormap.png"), os.path.join(dst, "colormap.png"))
            modelmap.copy_beside(src, dst)
            self.assertTrue(os.path.islink(os.path.join(dst, "colormap.png")))
            with open(os.path.join(dst, "other.png")) as f:
                self.assertEqual(f.read(), "other.png")

    def test_an_unreadable_own_glb_is_written_again(self):
        with tempfile.TemporaryDirectory() as t:
            path = modelmap.ensure_own(t, "own_box_42x14x43_303030")
            with open(path, "rb") as f:
                good = f.read()
            self.assertFalse(modelmap._stale(path, None))
            for bad in (good.replace(b'"bufferViews"', b'"bufferViewz"'), good[:-4], b"glTF"):
                with open(path, "wb") as f:
                    f.write(bad)
                self.assertTrue(modelmap._stale(path, None))
                modelmap.ensure_own(t, "own_box_42x14x43_303030")
                self.assertFalse(modelmap._stale(path, None))

    def test_an_own_glb_written_flat_is_textured_once_a_store_is_there(self):
        with tempfile.TemporaryDirectory() as t:
            store = os.path.join(t, "pbr-library")
            path = modelmap.ensure_own(t, "own_box_42x14x43_303030")
            os.makedirs(store)
            self.assertFalse(modelmap._stale(path, store))      # a store without the sets cannot texture it
            for sid in modelmap.OWN_SETS:
                os.makedirs(os.path.join(store, sid, "1k"))
                with open(os.path.join(store, sid, "1k", "albedo.webp"), "wb") as f:
                    f.write(b"RIFFwebp")
            self.assertTrue(modelmap._stale(path, store))
            modelmap.ensure_own(t, "own_box_42x14x43_303030", store)
            with open(path, "rb") as f:
                self.assertIn(b"baseColorTexture", f.read())
            self.assertFalse(modelmap._stale(path, store))
            self.assertFalse(modelmap._stale(path, None))

    def test_a_store_gltf_of_another_version_is_outdated(self):
        with tempfile.TemporaryDirectory() as t:
            src, dst = os.path.join(t, "lib", "m.gltf"), os.path.join(t, "store", "m.gltf")
            for path, size in ((src, 8), (dst, 8)):
                os.makedirs(os.path.dirname(path))
                with open(path, "w") as f:
                    f.write('{"buffers": [{"uri": "m.bin"}]}')
                with open(os.path.join(os.path.dirname(path), "m.bin"), "wb") as f:
                    f.write(b"0" * size)
            self.assertFalse(modelmap._outdated(src, dst))
            with open(os.path.join(os.path.dirname(dst), "m.bin"), "ab") as f:
                f.write(b"0")
            self.assertTrue(modelmap._outdated(src, dst))

    def test_a_shutter_has_no_hole(self):
        """Every ray straight through a shutter meets it: the library's was two shutters with 30% open between them."""
        w, h, d = 3.66, 2.44, 0.15
        tris = [[mesh[0][i] for i in mesh[3][k:k + 3]] for mesh, _rgb in ownshapes.parts("shutter", w, h, d, [138, 140, 142])
                for k in range(0, len(mesh[3]), 3)]

        def hit(x, y):
            for a, b, c in tris:
                s = [(q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0]) for p, q in ((a, b), (b, c), (c, a))]
                area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                if abs(area) > 1e-9 and (min(s) >= -1e-9 or max(s) <= 1e-9):
                    return True
            return False
        open_at = [(i, j) for i in range(60) for j in range(60) if not hit(((i + 0.5) / 60 - 0.5) * w, (j + 0.5) / 60 * h)]
        self.assertEqual(open_at, [])

    def test_shaped_own_stand_ins_fill_their_size_and_face_out(self):
        for kind, w, h, d in (("tank", 3.99, 4.51, 3.91), ("dogsign", 0.1, 0.8, 0.8), ("letterf", 0.45, 0.8, 0.1),
                              ("letterm", 0.45, 0.8, 0.1), ("letteru", 0.45, 0.8, 0.1),
                              ("shutter", 3.66, 2.44, 0.15), ("shutter", 0.17, 1.54, 2.34), ("shutter", 3.66, 2.23, 0.05)):
            parts = ownshapes.parts(kind, w, h, d, [138, 122, 96])
            self.assertGreater(len(parts), 1, kind)
            points = [p for mesh, _rgb in parts for p in mesh[0]]
            for axis, want in enumerate(((-w / 2, w / 2), (0.0, h), (-d / 2, d / 2))):
                got = (min(p[axis] for p in points), max(p[axis] for p in points))
                for g, v in zip(got, want):
                    self.assertAlmostEqual(g, v, delta=0.002, msg="%s axis %d %r" % (kind, axis, got))
            for (pos, nor, _uv, idx), _rgb in parts:
                for i in range(0, len(idx), 3):
                    a, b, c = (pos[k] for k in idx[i:i + 3])
                    e1, e2 = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
                    cross = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
                    self.assertGreaterEqual(sum(cross[k] * nor[idx[i]][k] for k in range(3)), 0.0, kind)
        with tempfile.TemporaryDirectory() as root:
            made = modelmap.own_model(root, "letter", (0.1, 0.8, 0.45), "8a7a60", model="models/props_rooftop/sign_letter_m001.mdl")
            self.assertEqual(made["id"], "own_letterm_45x80x10_8a7a60")
        # A letter is read from the model's front (glb +z): wider than deep, and the F's arms reach to the reader's right.
        face = ownshapes.parts("letterf", 0.45, 0.8, 0.1, [138, 122, 96])[0][0]
        front = [p for p in face[0] if p[2] > 0.049]
        self.assertGreater(max(p[0] for p in front if p[1] > 0.7), 0.2)
        self.assertLess(max(p[0] for p in front if p[1] < 0.2), 0.0)


if __name__ == "__main__":
    unittest.main()
