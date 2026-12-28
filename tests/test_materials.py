"""Surface properties: a packed material record decides what a surface is, not its name."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gsbsp import materials, mesh, rules  # noqa: E402


def vtf_rgba(alphas, w=4, h=4):
    head = bytearray(80)
    head[0:4] = b"VTF\0"
    struct.pack_into("<IIIHHIH", head, 4, 7, 2, 80, w, h, 0, 1)
    struct.pack_into("<i", head, 52, 0)
    head[56] = 1
    struct.pack_into("<iBB", head, 57, -1, 0, 0)
    return bytes(head) + b"".join(bytes((200, 40, 40, a)) for a in alphas)


def pak(**mats):
    out = {}
    for name, (vmt, alphas) in mats.items():
        out["materials/%s.vmt" % name] = vmt.encode()
        if alphas is not None:
            out["materials/%s.vtf" % name] = vtf_rgba(alphas)
    return out


def vmt(*keys):
    return '"LightmappedGeneric"\n{\n"$basetexture" "%%s"\n%s\n}\n' % "\n".join('"%s" 1' % k for k in keys)


class Average(unittest.TestCase):
    """The colour a surface is matched and tinted to comes from its own pixels (vtf_rgba paints 200, 40, 40)."""

    class Stock:
        def material(self, name):
            return ({"$basetexture": name}, vtf_rgba([255] * 16)) if name.startswith("stock/") else (None, None)

        def get(self, path):
            return vtf_rgba([255] * 16) if path == "materials/stock/base.vtf" else None

    def average(self, name, packed=None):
        return materials.Resolver(packed or {}, stock=self.Stock()).average(name)

    def test_packed_then_stock_then_none(self):
        red = [round(c / 255, 3) for c in (200, 40, 40)]
        own = pak(**{"x/own": (vmt().replace("%s", "x/own"), [255] * 16)})
        self.assertEqual(self.average("x/own", own), red)
        self.assertEqual(self.average("stock/brick"), red)
        over = pak(**{"x/patch": (vmt().replace("%s", "stock/base"), None)})
        self.assertEqual(self.average("x/patch", over), red)
        self.assertIsNone(self.average("x/unknown"))

    def test_a_blend_names_both_its_textures(self):
        """The base is what alpha 0 shows, whatever order the material's name has."""
        text = '"WorldVertexTransition"\n{\n"$basetexture" "x/sand"\n"$basetexture2" "x/cliff"\n}\n'
        packed = pak(**{"x/blendcliffsand": (text, None), "x/cliff": (vmt().replace("%s", "x/cliff"), [255] * 16)})
        got = materials.Resolver(packed, stock=self.Stock()).layers("x/blendcliffsand")
        self.assertEqual(got["names"], ["x/sand", "x/cliff"])
        for a, b in zip(got["colour2"], (200, 40, 40)):
            self.assertAlmostEqual(a, b / 255, places=2)
        self.assertEqual(materials.Resolver(packed, stock=self.Stock()).layers("x/cliff"), {})

    def test_alpha_is_coverage_only_on_a_see_through_material(self):
        half = [255] * 8 + [0] * 8
        masked = pak(**{"x/shine": (vmt().replace("%s", "x/shine"), half)})
        head = masked["materials/x/shine.vtf"][:80]
        masked["materials/x/shine.vtf"] = head + bytes((200, 40, 40, 255)) * 8 + bytes((0, 0, 0, 0)) * 8
        self.assertAlmostEqual(self.average("x/shine", masked)[0], 100 / 255, places=2)
        masked["materials/x/shine.vmt"] = vmt("$alphatest").replace("%s", "x/shine").encode()
        self.assertAlmostEqual(self.average("x/shine", masked)[0], 200 / 255, places=2)

    def test_water_takes_its_fog_colour(self):
        water = '"Water"\n{\n"$fogcolor" "%s"\n}\n'
        p = pak(**{"w/canal": (water % "{51 102 0}", None), "w/bracket": (water % "[.07 .14 .12]", None),
                   "w/none": ('"Water"\n{\n}\n', None)})
        r = materials.Resolver(p, stock=self.Stock())
        self.assertEqual(r.water_colour("w/canal"), [0.2, 0.4, 0.0])
        self.assertEqual(r.water_colour("w/bracket"), [0.07, 0.14, 0.12])
        self.assertIsNone(r.water_colour("w/none"))

    def test_a_rule_row_names_the_colour_of_a_water_the_map_ships_loose(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "materials.tsv"), "w") as f:
                f.write("X/WATER*\t\t#363430\nX/GLASS*\tglass\n")
            rs = rules.RuleSet([rules.load_tier("game", d)])
        r = materials.Resolver({}, rs.materials_view(), stock=self.Stock())
        self.assertEqual(r.water_colour("x/water_fog"), [0.212, 0.204, 0.188])
        self.assertIsNone(r.water_colour("x/glass01"))
        self.assertIsNone(r.water_colour("y/water"))
        self.assertEqual(r.kind("x/glass01", None, {})[0], "glass")

    def test_a_rule_row_names_the_two_textures_of_a_blend_the_map_ships_loose(self):
        def view(text):
            with tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, "materials.tsv"), "w") as f:
                    f.write(text)
                return rules.RuleSet([rules.load_tier("game", d)]).materials_view()
        rows = view("X/BLENDSNOWROCK*\t\t\tx/rockwall01+x/snowfloor01\n")
        r = materials.Resolver({}, rows, stock=self.Stock())
        self.assertEqual(r.layers("x/blendsnowrock02")["names"], ["x/rockwall01", "x/snowfloor01"])
        self.assertEqual(r.layers("y/blendsnowrock02"), {})
        text = '"WorldVertexTransition"\n{\n"$basetexture" "x/sand"\n"$basetexture2" "x/cliff"\n}\n'
        packed = pak(**{"x/blendsnowrock02": (text, None)})     # the map's own record beats the row
        self.assertEqual(materials.Resolver(packed, rows, stock=self.Stock()).layers("x/blendsnowrock02")["names"], ["x/sand", "x/cliff"])
        with self.assertRaises(ValueError):
            materials.Resolver({}, view("X/BLEND*\t\t\tx/rock\n"), stock=self.Stock()).layers("x/blend")

    def test_water_without_a_fog_colour_takes_its_painted_texture(self):
        # surf_rebel_resistance_final3: dark teal water blocks drew near white in the default water look
        def flat(rgb):
            head = vtf_rgba([255] * 16)[:80]
            return head + bytes(rgb + (128,)) * 16
        p = pak(**{"w/%s" % n: (vmt().replace("%s", "w/" + n), None) for n in ("teal", "grey", "normal")})
        p.update({"materials/w/teal.vtf": flat((0, 29, 32)), "materials/w/grey.vtf": flat((124, 124, 120)),
                  "materials/w/normal.vtf": flat((128, 127, 254))})
        r = materials.Resolver(p, stock=self.Stock())
        for a, b in zip(r.water_colour("w/teal"), (0, 29, 32)):
            self.assertAlmostEqual(a, b / 255, places=2)
        self.assertIsNone(r.water_colour("w/grey"))
        self.assertIsNone(r.water_colour("w/normal"))

    def test_a_multiplied_material_keeps_the_compilers_colour(self):
        dim = pak(**{"x/dim": (vmt("$color").replace("%s", "x/dim"), [255] * 16)})
        self.assertIsNone(self.average("x/dim", dim))


class Kinds(unittest.TestCase):
    def resolve(self, name, keys, alphas, rows=None, flags=0):
        p = pak(**{name: (vmt(*keys).replace("%s", name), alphas)})
        r = materials.Resolver(p, rows)
        props = r.properties(name, flags)
        return r.kind(name, None, props), props

    def test_smooth_alpha_is_glass_tinted_by_the_texture(self):
        (kind, why), props = self.resolve("x/pane", ["$translucent"], [128] * 16)
        self.assertEqual((kind, why), ("glass", "translucent"))
        self.assertGreater(materials.tint(props)[0], materials.tint(props)[2])

    def test_look_tint_draws_the_original_colour(self):
        for kind, colour in (("glass", (0.08, 0.18, 0.2)), ("fence", (0.13, 0.13, 0.13))):
            drawn = [b * t for b, t in zip(materials.LOOK_COLOUR[kind], materials.look_tint(kind, colour))]
            for got, want in zip(drawn, colour):
                self.assertAlmostEqual(got, want, 2)
        bright = materials.look_tint("bars", (0.6, 0.3, 0.15))    # brighter than the look: the hue is kept
        self.assertEqual(max(bright), 1.0)
        self.assertGreater(bright[0], bright[2])
        self.assertIsNone(materials.look_tint("foliage_card", (0.2, 0.4, 0.1)))
        self.assertIsNone(materials.look_tint("glass", (0.0, 0.0, 0.0)))

    def test_cut_out_translucent_is_a_card(self):
        (kind, _), _p = self.resolve("x/coin", ["$translucent"], [0] * 8 + [255] * 8)
        self.assertEqual(kind, "foliage_card")

    def test_alpha_test_card_by_name(self):
        self.assertEqual(self.resolve("x/chainfence", ["$alphatest"], [0] * 8 + [255] * 8)[0][0], "fence")
        self.assertEqual(self.resolve("x/metalgrate", ["$alphatest"], [0] * 8 + [255] * 8)[0][0], "grate")
        self.assertEqual(self.resolve("x/ironbars", ["$alphatest"], [0] * 8 + [255] * 8)[0][0], "bars")

    def test_a_mostly_solid_card_stays_solid(self):
        self.assertEqual(self.resolve("x/panel", ["$alphatest"], [255] * 15 + [0])[0], (None, "solid"))

    def test_opaque_translucent_stays_solid(self):
        self.assertEqual(self.resolve("x/decal", ["$translucent"], [255] * 16)[0], (None, "solid"))

    def test_additive_is_a_glow(self):
        self.assertEqual(self.resolve("x/beam", ["$additive"], None)[0][0], "glow")

    def test_flag_without_a_record_is_reported_not_guessed(self):
        r = materials.Resolver({})
        props = r.properties("base/thing", materials.SURF_TRANS)
        self.assertEqual(r.kind("base/thing", None, props), (None, "unknown"))
        props = r.properties("base/bush01a", materials.SURF_TRANS)
        self.assertEqual(r.kind("base/bush01a", None, props), ("foliage_card", "name"))

    def test_patch_include(self):
        p = pak(**{"x/glassy": ('"patch"\n{\n"include" "materials/x/base.vmt"\n}\n', None)})
        p.update(pak(**{"x/base": (vmt("$translucent").replace("%s", "x/base"), [100] * 16)}))
        props = materials.Resolver(p).properties("x/glassy")
        self.assertTrue(props["translucent"])

    def test_nocull_alone_is_two_sided_not_see_through(self):
        (kind, why), props = self.resolve("x/rope", ["$nocull"], None)
        self.assertEqual((kind, why, props["two_sided"]), (None, "plain", True))


class StockRecord(unittest.TestCase):
    class Stock:
        def material(self, name):
            return {"$translucent": "1", "$mod2x": "1"} if name == "effects/flicker_128" else None, None

    def test_a_flag_only_surface_reads_the_stock_record(self):
        r = materials.Resolver({}, stock=self.Stock())
        p = r.properties("effects/flicker_128", materials.SURF_TRANS)
        self.assertEqual(r.kind("effects/flicker_128", "pbr_Metal037", p), ("glow", "additive"))
        self.assertEqual(r.properties("effects/flicker_128")["source"], "none")   # no flag: nothing changes
        self.assertEqual(r.properties("effects/other", materials.SURF_TRANS)["source"], "flags")


class UnflaggedSheet(unittest.TestCase):
    class Stock:
        def material(self, name):
            keys = {"effects/beam": {"$additive": "1"}, "nature/hills": {"$translucent": "1"},
                    "brick/wall": {}}.get(name.lower())
            return (keys, None) if keys is not None else (None, None)

    def test_a_stock_additive_sheet_without_the_flag_glows(self):
        r = materials.Resolver({}, stock=self.Stock())
        p = r.properties("EFFECTS/BEAM")
        self.assertTrue(p["additive"] and p["unflagged"])
        self.assertEqual(r.kind("EFFECTS/BEAM", None, p), ("glow", "additive"))
        self.assertFalse(r.properties("NATURE/HILLS")["translucent"])

    def test_a_flat_colour_row_does_not_wall_up_an_additive_sheet(self):
        r = materials.Resolver({}, stock=self.Stock())
        self.assertTrue(mesh._reads_properties(("flat", None), r, "EFFECTS/BEAM", 0))
        self.assertFalse(mesh._reads_properties(("flat", None), r, "BRICK/WALL", 0))
        self.assertFalse(mesh._reads_properties(("invisible", None), r, "EFFECTS/BEAM", 0))

    def test_see_through_materials_are_not_drawn_in_the_sky_room(self):
        r = materials.Resolver({}, stock=self.Stock())
        self.assertTrue(r.sky_card("nature/hills"))
        self.assertTrue(r.sky_card("effects/beam"))
        self.assertFalse(r.sky_card("brick/wall"))
        self.assertFalse(r.sky_card("unknown/name"))

    def test_a_cloud_shader_sheet_is_not_drawn_in_the_sky_room(self):
        class Clouds:
            def material(self, name):
                return {"$basetexture": "nature/cloud", "$cloudalphatexture": "shadertest/cloudalpha"}, None

        self.assertTrue(materials.Resolver({}, stock=Clouds()).sky_card("nature/cloud001d"))


class StockCutOut(unittest.TestCase):
    """A stock cut-out the map only names (metal/metaltruss011a, nuke_metalgrate_01) carries no see-through flag."""

    class Stock:
        def material(self, name):
            keys = {"$basetexture": name}
            if not name.endswith("solid"):
                keys["$alphatest"] = "1"
            return keys, vtf_rgba([0] * 8 + [255] * 8)

    def look(self, name):
        r = materials.Resolver({}, stock=self.Stock())
        return r.kind(name, "pbr_Metal028", r.properties(name))[0]

    def test_a_truss_or_grate_is_see_through(self):
        self.assertEqual(self.look("metal/metaltruss011a"), "grate")
        self.assertEqual(self.look("de_nuke/nuke_metalgrate_01"), "grate")

    def test_a_record_without_alpha_and_an_unnamed_cut_out_stay_as_drawn(self):
        self.assertIsNone(self.look("metal/grate_solid"))
        self.assertIsNone(self.look("decals/poster"))


class OpaqueFence(unittest.TestCase):
    def test_a_plank_fence_without_alpha_is_a_wall_not_a_fence(self):
        r = materials.Resolver({"materials/x/fence.vmt": b'"LightmappedGeneric"\n{\n"$basetexture" "x/fence"\n}'})
        self.assertTrue(r.is_opaque("x/fence"))
        self.assertIsNone(materials.see_through_material(["X/FENCE"], 0, 0x8, r.is_opaque))
        self.assertEqual(materials.see_through_material(["X/FENCE"], 0, 0x8), "fence")
        self.assertEqual(materials.see_through_material(["STOCK/CHAINFENCE"], 0, 0x8, r.is_opaque), "fence")


class Rows(unittest.TestCase):
    def test_a_row_overrides_and_opaque_forbids(self):
        class R:
            def __init__(self, k):
                self.k = k

            def get(self, n, g=None):
                return {"kind": self.k}
        (kind, why), _p = Kinds().resolve("x/pane", ["$translucent"], [128] * 16, R("opaque"))
        self.assertEqual((kind, why), (None, "row"))
        (kind, _), _p = Kinds().resolve("x/pane", ["$translucent"], [128] * 16, R("fence"))
        self.assertEqual(kind, "fence")

    def test_rule_tiers_answer_by_glob_and_highest_tier(self):
        lo, hi = rules.Tier("default"), rules.Tier("game")
        lo.materials["X/*"] = ["glass"]
        hi.materials["X/PANE"] = ["opaque"]
        rs = rules.RuleSet([lo, hi])
        self.assertEqual(rs.material("x/pane", None)["kind"], "opaque")
        self.assertEqual(rs.material("x/other", None)["kind"], "glass")
        self.assertIsNone(rs.material("y/other", None))
        lo.materials["bad"] = ["nonsense"]
        with self.assertRaises(ValueError):
            rs.material("bad", None)


class DefaultRows(unittest.TestCase):
    def test_shipped_defaults_name_the_cutouts_no_record_describes(self):
        rs = rules.RuleSet.build()
        for name, kind in (("halflife/{ladder2", "ladder"), ("de_piranesi/{pi_window", "grate"), ("x/{fence3", "fence"),
                           ("x/{fern", "foliage_card"), ("effects/fake_fog02", "glass"), ("nature/foam_slower", "glass"),
                           ("models/props_combine/stasisshield_sheet_dx7", "shield"), ("effects/exit1", "glow")):
            self.assertEqual((rs.material(name, "") or {}).get("kind"), kind, name)


class OpaqueRow(unittest.TestCase):
    """A materials.tsv `opaque` row is a decision: the surface loses its see-through flags, so coverage and the gate do not list it."""

    def props(self, kind):
        from types import SimpleNamespace as NS
        from gsbsp import mesh
        flags = {"translucent": True, "alpha_test": False, "additive": False, "two_sided": False}
        res = NS(properties=lambda n, f: dict(flags), kind=lambda n, g, p: kind)
        s = NS(glass=None, generic="pbr_x", tint=None, props=None, two_sided=False)
        mesh._surface_props(s, res, "signs/hazard_yellow001_decal", 0)
        return s

    def test_an_opaque_row_clears_the_flags(self):
        self.assertFalse(self.props((None, "row")).props["translucent"])

    def test_no_row_keeps_them(self):
        self.assertTrue(self.props((None, "opaque")).props["translucent"])

    def test_a_see_through_row_keeps_them(self):
        s = self.props(("glass", "row"))
        self.assertEqual((s.glass, s.props["translucent"]), ("glass", True))


if __name__ == "__main__":
    unittest.main()
