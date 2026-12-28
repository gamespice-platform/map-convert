"""gsbsp.mesh's tests. Run: python3 -P tests/test_mesh.py

Every map is written by tests/synth.py with `faces=True`, so the drawn faces are known exactly.
"""

import json
import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import synth                                          # noqa: E402
from gsbsp import classes, mesh, movers, paths, reader, units  # noqa: E402

MATS = ("concrete/concretefloor001", "metal/metalwall001")


def load(**kw):
    kw.setdefault("materials", MATS)
    kw.setdefault("faces", True)
    return reader.Bsp("synth.bsp", data=synth.build(**kw)).load()


def cross(a, b, c):
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


class Liquids(unittest.TestCase):
    def test_liquid_names(self):
        # Slime and lava are drawn with the liquid shader too; a lavatory and magma rock are not liquid.
        for name in ("de_nuke/nukwater_movingplane", "maps/lava01", "nature/toxicslime002a", "sludge_floor"):
            self.assertTrue(mesh._is_water(name, ""), name)
        for name in ("tile/lavatory_floor", "concrete/concrete01", "nature/magma_rock"):
            self.assertFalse(mesh._is_water(name, ""), name)
        self.assertTrue(mesh._is_water("dev/anything", "water"))

    def test_water_underside_is_dropped(self):
        # vbsp copies a water top as a coplanar face pointing down ($bottommaterial); the liquid
        # shader draws both sides, so the copy would be a second translucent sheet over the first.
        m = mesh.build(load(materials=("nature/water_canals01",)))
        self.assertEqual(m.skipped["face:water_beneath"], 1)
        nor = [v[1] for s in m.surfaces for v in s.verts]
        self.assertEqual(len(nor), 20)
        self.assertTrue(all(n[1] > -0.5 for n in nor))
        self.assertEqual(mesh.build(load()).skipped["face:water_beneath"], 0)   # a solid floor keeps its underside

    def test_a_beneath_sheet_under_a_water_top_is_dropped(self):
        # The second cube is the first one's bottom material: every face of it lies on a water face.
        boxes = ((0, 0, 0, 64, 64, 64), (0, 0, 0, 64, 64, 64))
        m = mesh.build(load(boxes=boxes, materials=("nature/water_canals01", "nature/water_dx70_beneath"),
                            box_material=(0, 1)))
        self.assertEqual(m.skipped["face:water_beneath"], 7)
        self.assertEqual({s.material.lower() for s in m.surfaces if s.verts}, {"nature/water_canals01"})

    def test_a_beneath_sheet_that_is_the_water_stays_and_is_water(self):
        # surf_fastspiral_retro paints the bottom material on the water itself, so dropping it by name left the pools empty.
        # A pin for it is a plaster, which drew nature-survival's sheets as opaque slabs.
        pin = types.SimpleNamespace(lookup=lambda name: ("blue_plaster_wall", None))
        for name in ("nature/water_dx70_beneath", "liquids/militiawaterbeneath"):
            m = mesh.build(load(materials=(name,)), pin)
            self.assertEqual(m.skipped["face:water_beneath"], 1)    # the face pointing down
            kept = [s for s in m.surfaces if s.verts]
            self.assertEqual(sum(len(s.verts) for s in kept), 20)
            self.assertTrue(all(s.water and s.generic == "water" for s in kept))

    def test_a_water_blend_displacement_is_terrain(self):
        # Source cannot make a displacement liquid; island/blend_sandwatersand is beach.
        self.assertTrue(mesh._is_water("island/blend_sandwatersand", ""))
        self.assertFalse(mesh._is_water("island/blend_sandwatersand", "", disp=True))


    FORK = "/home/gamedev/projects/mapsrc/maps/original/gm_fork/gm_fork.bsp"

    @unittest.skipUnless(os.path.exists(FORK), "gm_fork.bsp not on this box")
    def test_a_reed_displacement_is_bed_not_cards(self):
        # gm_fork's river bed is displacements of nature/canal_reeds; drawn as foliage cards they were bright green tiles.
        m = mesh.build(reader.Bsp(self.FORK).load())
        reeds = [s for s in m.surfaces if s.displacement and "canal_reeds" in s.material]
        self.assertTrue(reeds)
        for s in reeds:
            self.assertIsNone(s.glass)
            self.assertEqual(s.generic, mesh.DISPLACEMENT_CARD_GROUND)
            self.assertEqual(set(s.alpha), {None})       # not named a blend: a conversion has no second layer for it

    @unittest.skipUnless(os.path.exists(FORK), "gm_fork.bsp not on this box")
    def test_an_original_keeps_the_alpha_of_every_displacement(self):
        m = mesh.build(reader.Bsp(self.FORK).load(), terrain_alpha=True)
        reeds = [s for s in m.surfaces if s.displacement and "canal_reeds" in s.material]
        self.assertTrue(reeds)
        for s in reeds:
            self.assertEqual(len(s.alpha), len(s.verts))
            self.assertNotIn(None, s.alpha)
        self.assertFalse([s.material for s in m.surfaces if not s.displacement and any(a is not None for a in s.alpha)])


class Build(unittest.TestCase):
    def test_box_is_twelve_triangles_wound_as_stored(self):
        m = mesh.build(load())
        self.assertEqual(m.counts()["triangles"], 12)
        for s in m.surfaces:
            for t in range(0, len(s.index), 3):
                p = [s.verts[s.index[t + k]] for k in range(3)]
                c = cross(p[0][0], p[1][0], p[2][0])
                # clockwise seen from outside in Godot too: the cross points against the normal
                self.assertLess(sum(c[i] * p[0][1][i] for i in range(3)), 0.0)

    def test_axes_scale_and_floor(self):
        m = mesh.build(load(boxes=((0, 0, 0, 100, 200, 50),)), y0=0.5)
        pts = [v[0] for s in m.surfaces for v in s.verts]
        s = units.VISUAL
        self.assertAlmostEqual(max(p[0] for p in pts), 100 * s, places=5)
        self.assertAlmostEqual(max(p[1] for p in pts), 50 * s - 0.5, places=5)   # map z is up
        self.assertAlmostEqual(min(p[2] for p in pts), -200 * s, places=5)       # map y is -z

    def test_normals_are_the_planes(self):
        m = mesh.build(load())
        normals = {tuple(round(c, 3) for c in v[1]) for s in m.surfaces for v in s.verts}
        self.assertEqual(normals, {(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)})

    def test_uv_is_texture_space(self):
        # s = x / 64 and t = -y / 64 (synth's texinfo, 64-texel textures)
        m = mesh.build(load(boxes=((0, 0, 0, 128, 64, 64),)))
        for s in m.surfaces:
            for p, _n, uv in s.verts:
                self.assertAlmostEqual(uv[0], p[0] / units.VISUAL / 64.0, places=3)
                self.assertAlmostEqual(uv[1], p[2] / units.VISUAL / 64.0, places=3)

    def test_a_cutout_tile_is_square_whatever_the_source_texture_was(self):
        # A bars/fence/grate texture is generated as a square tile, so a 512x128 source must not
        # stretch it 4:1: both axes divide by sqrt(w*h) = 256. An opaque texture keeps its own size.
        for mat, kind, su, sv in (("METAL/METALRAIL003A", "bars", 256.0, 256.0), ("CONCRETE/WALL001", None, 512.0, 128.0)):
            ref = mesh.build(load(materials=(mat,), boxes=((0, 0, 0, 128, 64, 64),)))   # 64x64 source: uv * 64 = world
            b = load(materials=(mat,), boxes=((0, 0, 0, 128, 64, 64),))
            b.texdata = [tuple(d[:4]) + (512, 128) + tuple(d[6:]) for d in b.texdata]
            m = mesh.build(b)
            if kind:
                self.assertEqual({s.generic for s in m.surfaces}, {kind}, mat)
            for s, r in zip(m.surfaces, ref.surfaces):
                for (_p, _n, uv), (_q, _m, ruv) in zip(s.verts, r.verts):
                    self.assertAlmostEqual(uv[0] * su, ruv[0] * 64.0, places=3, msg=mat)
                    self.assertAlmostEqual(uv[1] * sv, ruv[1] * 64.0, places=3, msg=mat)

    def test_a_cutout_tile_is_square_in_the_world_whatever_the_axis_scales(self):
        # one axis scaled 4:1 by the mapper: the pattern keeps one density both ways
        b = load(materials=("METAL/METALRAIL003A",), boxes=((0, 0, 0, 128, 64, 64),))
        b.texinfo = [tuple(t[:4]) + tuple(v * 4 for v in t[4:8]) + tuple(t[8:]) for t in b.texinfo]
        ref = mesh.build(load(materials=("METAL/METALRAIL003A",), boxes=((0, 0, 0, 128, 64, 64),)))
        for s, r in zip(mesh.build(b).surfaces, ref.surfaces):
            for (_p, _n, uv), (_q, _m, ruv) in zip(s.verts, r.verts):
                self.assertAlmostEqual(uv[0], ruv[0] * 2.0, places=3)
                self.assertAlmostEqual(uv[1], ruv[1] * 2.0, places=3)

    def test_generic_ids_from_the_table(self):
        m = mesh.build(load())
        self.assertTrue(all(s.generic for s in m.surfaces), [(s.material, s.generic) for s in m.surfaces])
        self.assertEqual({s.texels[0] for s in m.surfaces}, {64})

    def test_brush_entity_is_offset_and_solid(self):
        bsp = load(entity_box=(-16, -16, -16, 16, 16, 16), entity_origin=(200, 0, 100))
        m = mesh.build(bsp)
        door = [s for s in m.surfaces if s.model == 1]
        self.assertTrue(door and door[0].classname == "func_door")
        xs = [v[0][0] for s in door for v in s.verts]
        self.assertAlmostEqual(min(xs), 184 * units.VISUAL, places=4)
        self.assertEqual(sorted(h["model"] for h in m.hulls), [0, 1])

    def test_illusionary_is_drawn_not_solid_and_hidden_is_neither(self):
        m = mesh.build(load(entity_box=(0, 0, 0, 8, 8, 8), entity_origin=(100, 0, 0), entity_class="func_illusionary"))
        self.assertEqual({s.model for s in m.surfaces}, {0})
        self.assertEqual(len(m.hulls), 1)   # the world's own box only
        m = mesh.build(load(entity_box=(0, 0, 0, 8, 8, 8), entity_origin=(100, 0, 0), entity_class="func_brush",
                            entity_keys={"rendermode": "10"}))
        self.assertNotIn(1, {s.model for s in m.surfaces})
        self.assertEqual(m.skipped["model:func_brush"], 1)

    def test_unnamed_static_brush_entities_join_the_world(self):
        # a game may draw only the world model: daybreak lost its func_lod walls and floors that way
        def models(cls, **keys):
            m = mesh.build(load(entity_box=(0, 0, 0, 8, 8, 8), entity_origin=(100, 0, 0), entity_class=cls,
                                entity_keys=keys))
            return {s.model for s in m.surfaces}, max(v[0][0] for s in m.surfaces for v in s.verts)
        for cls in ("func_lod", "func_brush", "func_wall", "func_physbox"):
            got, far = models(cls)
            self.assertEqual(got, {0}, cls)
            self.assertGreaterEqual(far + 1e-4, 108 * units.VISUAL, cls)   # still offset by the entity origin
        self.assertIn(1, models("func_brush", targetname="crates")[0])   # a named one can be moved or killed
        self.assertIn(1, models("func_lod", parentname="lift")[0])
        self.assertIn(1, models("func_door")[0])

    def test_trigger_is_neither(self):
        m = mesh.build(load(entity_box=(0, 0, 0, 8, 8, 8), entity_origin=(100, 0, 0), entity_class="trigger_hurt"))
        self.assertEqual({s.model for s in m.surfaces}, {0})
        self.assertEqual({h["model"] for h in m.hulls}, {0})

    def test_hull_planes_hold_its_points(self):
        m = mesh.build(load(boxes=((0, 0, 0, 64, 64, 64), (100, 0, 0, 164, 32, 16))), y0=0.25)
        self.assertEqual(len(m.hulls), 2)
        for h in m.hulls:
            self.assertEqual(len(h["points"]), 8)
            for p in h["points"]:
                for pl in h["planes"]:
                    self.assertLessEqual(pl[0] * p[0] + pl[1] * p[1] + pl[2] * p[2], pl[3] + 1e-4)
            c = [sum(p[k] for p in h["points"]) / 8 for k in range(3)]
            self.assertTrue(all(pl[0] * c[0] + pl[1] * c[1] + pl[2] * c[2] < pl[3] for pl in h["planes"]))

    def test_clip_hull_kind(self):
        m = mesh.build(load(materials=("TOOLS/TOOLSPLAYERCLIP",), contents=reader.CONTENTS_PLAYERCLIP))
        self.assertEqual([h["kind"] for h in m.hulls], ["clip"])

    def test_fence_hull_kind(self):
        for mat, contents, want in (("METAL/CHAINLINKFENCE001", reader.CONTENTS_SOLID, "fence"),
                                    ("CONCRETE/WALL001", reader.CONTENTS_SOLID | reader.CONTENTS_GRATE, "fence"),
                                    ("METAL/VENT01", reader.CONTENTS_SOLID, "fence"),
                                    ("WOOD/WOODFENCE01", reader.CONTENTS_SOLID, "solid"),
                                    ("CONCRETE/WALL001", reader.CONTENTS_SOLID, "solid")):
            m = mesh.build(load(materials=(mat,), contents=contents))
            self.assertEqual([h["kind"] for h in m.hulls], [want], mat)


class RoundTrip(unittest.TestCase):
    def test_write_read(self):
        m = mesh.build(load(entity_box=(-16, -16, -16, 16, 16, 16), entity_origin=(200, 0, 100)))
        with tempfile.TemporaryDirectory() as d:
            doc = mesh.write(m, os.path.join(d, "w"), credit={"author": "a"}, name="w")
            self.assertEqual(doc["format"], mesh.FORMAT)
            self.assertEqual(os.path.getsize(os.path.join(d, "w.bin")), doc["bin"]["stored_bytes"])
            _doc, back = mesh.read(os.path.join(d, "w"))
        self.assertEqual(back.counts(), m.counts())
        a = sorted(tuple(round(c, 4) for p in t for c in p) for t in m.triangles())
        b = sorted(tuple(round(c, 4) for p in t for c in p) for t in back.triangles())
        self.assertEqual(a, b)

    def test_stale_bin_is_refused(self):
        # the .bin is gitignored beside a committed .json: a stale one must not decode into garbage hulls
        m = mesh.build(load())
        with tempfile.TemporaryDirectory() as d:
            mesh.write(m, os.path.join(d, "w"), credit={"author": "a"}, name="w")
            with open(os.path.join(d, "w.bin"), "ab") as f:
                f.write(b"\0")
            with self.assertRaises(ValueError):
                mesh.read(os.path.join(d, "w"))

    def test_manifest_is_compact_and_loads(self):
        with tempfile.TemporaryDirectory() as d:
            doc = mesh.write(mesh.build(load()), os.path.join(d, "w"), credit={"author": "a"}, name="w")
            text = open(os.path.join(d, "w.json")).read()
        self.assertEqual(text.count("\n"), 1)
        self.assertNotIn('": ', text)
        self.assertEqual(json.loads(text), doc)

    def test_sky3d_is_a_room_or_absent(self):
        # a null passes a reader's `get("sky3d", {})` and breaks what it does next: Zombie Zone lost every map effect to one
        m = mesh.build(load())
        self.assertIsNone(m.sky)
        self.assertNotIn("sky3d", mesh.manifest(m))
        m.sky = {"room": [[0, 0, 0], [1, 1, 1]]}
        self.assertEqual(mesh.manifest(m)["sky3d"], m.sky)


class Fixture(unittest.TestCase):
    def test_the_godot_fixture_is_current(self):
        # examples/bsp_mesh/ is what the Godot suite reads; a format change must rewrite it
        import mesh_fixture
        with tempfile.TemporaryDirectory() as d:
            mesh_fixture.write(os.path.join(d, "fixture"))
            for ext in (".json", ".bin"):
                with open(os.path.join(d, "fixture" + ext), "rb") as a, open(mesh_fixture.OUT + ext, "rb") as b:
                    self.assertEqual(a.read(), b.read(), "run tests/mesh_fixture.py")


class Glass(unittest.TestCase):
    def setUp(self):
        import mesh_fixture
        self.b = mesh_fixture.glass_bsp()
        self.m = mesh.build(self.b)

    def test_glass_texture_is_glass_and_concrete_is_not(self):
        kinds = {s.material.split("/")[-1]: s.glass for s in self.m.surfaces}
        self.assertEqual(kinds["glasswindow001b"], "glass")
        self.assertIsNone(kinds["concretefloor001"])

    def test_translucent_texture_with_no_row_or_record_takes_the_look_its_name_asks_for(self):
        fence = [s for s in self.m.surfaces if s.material.endswith("fencexyz")]
        self.assertTrue(fence and all(s.glass == "fence" and s.props["why"] == "name" for s in fence))
        self.assertEqual(sum(self.m.translucent_unmapped.values()), 0)

    def test_breakable_pane_is_listed_with_its_health_and_glass_kind(self):
        rows = mesh.breakables(self.b, self.m)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["model"], rows[0]["health"], rows[0]["glass"], rows[0]["targetname"]),
                         (1, 20.0, "glass", "pane"))
        self.assertEqual([h["kind"] for h in self.m.hulls if h["model"] == 1], ["glass"])

    def test_glass_survives_write_and_read(self):
        with tempfile.TemporaryDirectory() as d:
            doc = mesh.write(self.m, os.path.join(d, "g"))
            back = mesh.read(os.path.join(d, "g"))[1]
        self.assertEqual(sum(1 for r in doc["surfaces"] if r.get("glass")), sum(1 for s in back.surfaces if s.glass))
        self.assertTrue(any(s.glass for s in back.surfaces))

    def test_the_godot_glass_fixture_is_current(self):
        import mesh_fixture
        with tempfile.TemporaryDirectory() as d:
            mesh_fixture.write_glass(os.path.join(d, "glass"))
            for ext in (".json", ".bin"):
                with open(os.path.join(d, "glass" + ext), "rb") as a, open(mesh_fixture.GLASS_OUT + ext, "rb") as b:
                    self.assertEqual(a.read(), b.read(), "run tests/mesh_fixture.py")


class Coverage(unittest.TestCase):
    def test_full_mesh_is_full(self):
        bsp = load(boxes=((0, 0, 0, 256, 256, 64), (0, 0, 64, 32, 256, 192)))
        m = mesh.build(bsp)
        c = mesh.coverage(bsp, m, per_m2=50.0, solid_samples=500)
        self.assertEqual(c["drawn"], 1.0)
        self.assertEqual(c["solid"], 1.0)
        self.assertTrue(all(v["kept"] == 1.0 for v in mesh.silhouette_diff(bsp, m).values()))

    def test_coverage_sees_a_missing_surface(self):
        bsp = load(boxes=((0, 0, 0, 256, 256, 64), (0, 0, 64, 32, 256, 192)))
        m = mesh.build(bsp)
        m.surfaces = m.surfaces[1:]
        self.assertLess(mesh.coverage(bsp, m, per_m2=50.0, solid_samples=0)["drawn"], 1.0)


class Movers(unittest.TestCase):
    def test_door_travels_its_size_less_lip(self):
        bsp = load(entity_box=(-8, -32, -64, 8, 32, 64), entity_origin=(100, 0, 64),
                   entity_keys={"movedir": "-90 0 0", "lip": "8", "speed": "200", "targetname": "gate"})
        bsp.entities.append({"classname": "func_button", "targetname": "b",
                             "OnPressed": "gate,Open,,0.5,-1\ngate\x1bLock\x1b\x1b0\x1b1"})
        r = [m for m in movers.movers(bsp) if m["classname"] == "func_door"][0]
        self.assertEqual(r["direction"], [0.0, 1.0, -0.0])                  # up, in Godot axes
        self.assertAlmostEqual(r["distance"], (128 - 2 - 8) * units.VISUAL, places=4)
        self.assertAlmostEqual(r["speed"], 200 * units.VISUAL, places=4)
        self.assertEqual([(o["input"], o["delay"]) for o in r["opened_by"]], [("Open", 0.5), ("Lock", 0.0)])

    def test_rotating_axis_flags(self):
        bsp = load(entity_box=(-8, -8, -8, 8, 8, 8), entity_class="func_rotating",
                   entity_keys={"spawnflags": "5", "maxspeed": "90"})
        r = movers.movers(bsp)[0]
        self.assertEqual((r["axis"], r["degrees_per_second"], r["start_on"]), ([1.0, 0.0, -0.0], 90.0, True))

    def test_trigger_is_a_volume_with_planes(self):
        bsp = load(entity_box=(0, 0, 0, 64, 64, 64), entity_class="trigger_hurt", entity_keys={"damage": "500"})
        v = [x for x in movers.volumes(bsp) if x["kind"] == "hurt"][0]
        self.assertEqual(v["damage"], 500.0)
        self.assertEqual(len(v["brushes"][0]), 6)


    def test_func_regenerate_is_a_regenerate_volume_with_its_team(self):
        bsp = load(entity_box=(0, 0, 0, 64, 64, 64), entity_class="func_regenerate",
                   entity_keys={"TeamNum": "3", "associatedmodel": "prop_resupply_blue_&i"})
        v = [x for x in movers.volumes(bsp) if x["kind"] == "regenerate"][0]
        self.assertEqual((v["team"], v["associatedmodel"], len(v["brushes"][0])), (3, "prop_resupply_blue_&i", 6))

    def test_trigger_push_has_direction_speed_and_flags(self):
        bsp = load(entity_box=(0, 0, 0, 64, 64, 64), entity_class="trigger_push",
                   entity_keys={"pushdir": "-90 0 0", "speed": "5000", "spawnflags": "65", "StartDisabled": "1"})
        v = [x for x in movers.volumes(bsp) if x["kind"] == "push"][0]
        self.assertEqual(v["direction"], [0.0, 1.0, -0.0])                  # pitch -90 is up
        self.assertAlmostEqual(v["speed"], 5000 * units.VISUAL, places=3)
        self.assertEqual((v["spawnflags"], v["disabled"], len(v["brushes"][0])), (65, True, 6))
        bsp = load(entity_box=(0, 0, 0, 64, 64, 64), entity_class="trigger_push", entity_keys={"pushdir": "0 90 0"})
        v = [x for x in movers.volumes(bsp) if x["kind"] == "push"][0]
        self.assertEqual(v["direction"], [0.0, 0.0, -1.0])                  # yaw 90 is map +y, Godot -z


class Entities(unittest.TestCase):
    REAL = os.path.join(paths.gs_map_dir(), "examples", "bsp_mesh", "zm_4way_tunnel.entities.json")

    def test_trigger_multiple_and_once_are_volumes_with_outputs(self):
        bsp = load(entity_box=(0, 0, 0, 64, 64, 64), entity_class="trigger_multiple",
                   entity_keys={"wait": "2.5", "OnStartTouch": "gate,Open,,1.5,-1"})
        v = [x for x in movers.volumes(bsp) if x["kind"] == "multiple"][0]
        self.assertEqual((v["wait"], v["outputs"][0]["delay"], v["outputs"][0]["input"]), (2.5, 1.5, "Open"))
        bsp = load(entity_box=(0, 0, 0, 64, 64, 64), entity_class="trigger_once")
        self.assertEqual([x["wait"] for x in movers.volumes(bsp) if x["kind"] == "once"], [-1.0])

    def test_door_travel_time_and_lip(self):
        bsp = load(entity_box=(-8, -32, -64, 8, 32, 64), entity_origin=(100, 0, 64),
                   entity_keys={"movedir": "-90 0 0", "lip": "8", "speed": "100"})
        r = movers.movers(bsp)[0]
        self.assertAlmostEqual(r["lip"], 8 * units.VISUAL, places=4)
        self.assertAlmostEqual(r["travel_time"], r["distance"] / r["speed"], places=3)

    def test_hinge_travel_time_is_degrees_over_speed(self):
        bsp = load(entity_box=(-8, -8, -64, 8, 8, 64), entity_class="func_door_rotating",
                   entity_keys={"distance": "90", "speed": "45"})
        r = movers.movers(bsp)[0]
        self.assertEqual((r["degrees"], r["travel_time"]), (90.0, 2.0))

    def test_links_resolve_and_flag_specials_and_strays(self):
        bsp = load(entity_box=(-8, -32, -64, 8, 32, 64), entity_keys={"targetname": "Gate"})
        bsp.entities.append({"classname": "func_button", "targetname": "b",
                             "OnPressed": "gate,Open,,0,-1\n!activator,Ignite,,0,1\nnothing,Open,,2,-1"})
        ls = {l["target"]: l for l in movers.links(bsp)}
        self.assertEqual(ls["gate"]["to"], [i for i, e in enumerate(bsp.entities) if e.get("targetname") == "Gate"])                     # case-insensitive
        self.assertTrue(ls["!activator"]["special"] and not ls["!activator"]["to"])
        self.assertTrue(not ls["nothing"]["to"] and not ls["nothing"]["special"])
        self.assertEqual(ls["nothing"]["delay"], 2.0)

    def test_unknown_and_logic_classes_survive_as_generic_entities(self):
        bsp = load()
        bsp.entities += [{"classname": "made_up_entity", "targetname": "x", "origin": "100 0 0", "foo": "bar",
                          "OnThing": "a,b,,0,-1"}, {"classname": "logic_relay", "targetname": "r"}]
        g = {e["classname"]: e for e in movers.generic(bsp)}
        self.assertEqual(g["made_up_entity"]["treatment"], "unknown")
        self.assertEqual(g["made_up_entity"]["keys"]["foo"], "bar")
        self.assertNotIn("OnThing", g["made_up_entity"]["keys"])
        self.assertEqual(g["logic_relay"]["treatment"], "data")

    def test_real_map_link_graph_and_travel(self):
        with open(self.REAL) as f:
            d = json.load(f)
        names = {m["entity"]: m for m in d["movers"]}
        self.assertTrue(d["links"] and d["movers"])
        for l in d["links"]:
            self.assertTrue(l["to"] or l["special"] or l["target"] == "phys_prp", l)    # the one stray in the map
            for t in l["to"]:
                n = self._name(d, t)
                self.assertTrue(n is None or l["target"].lower() == n.lower(), (l["target"], n))
        lift = names[145]                                  # lift02_plate: a toggle door moved by two buttons
        self.assertEqual(lift["targetname"], "lift02_plate")
        up = lift["maxs"][1] - lift["mins"][1]
        self.assertAlmostEqual(lift["distance"], up - 2 * units.VISUAL - lift["lip"], places=2)
        self.assertEqual({o["input"] for o in lift["opened_by"]}, {"Open", "Close"})
        self.assertGreater(lift["travel_time"], 1.0)

    @staticmethod
    def _name(d, i):
        for group in ("movers", "volumes", "entities"):
            for r in d[group]:
                if r["entity"] == i:
                    return r["targetname"]
        return None


class Classes(unittest.TestCase):
    def test_every_row_has_a_known_treatment(self):
        self.assertTrue(all(t in classes.TREATMENTS for t, _m in classes.ROWS.values()))

    def test_prefix_and_unknown(self):
        self.assertEqual(classes.treatment("weapon_new_thing")[0:3:2], ("point", "prefix"))
        self.assertIsNone(classes.treatment("made_up_entity")[0])
        bsp = load()
        bsp.entities.append({"classname": "made_up_entity"})
        self.assertEqual(classes.report(bsp)["unknown"], {"made_up_entity": 1})

    def test_pushable_and_beam_spotlight_are_decided(self):
        self.assertEqual(classes.treatment("func_pushable")[0], "world")
        self.assertEqual(classes.treatment("beam_spotlight")[0], "dropped")

    def test_the_document_is_current(self):
        # docs/entity-classes.md is written from the table: every row is in it
        with open(os.path.join(os.path.dirname(HERE), "docs", "entity-classes.md")) as f:
            text = f.read()
        missing = [c for c in classes.ROWS if "| `%s` |" % c not in text]
        self.assertEqual(missing, [], "regenerate docs/entity-classes.md (bsp.py classes --markdown)")


class RetainTests(unittest.TestCase):
    def test_a_cropped_lightmapped_surface_keeps_one_uv2_per_vertex(self):
        import struct
        s = mesh.Surface(0, 0, "worldspawn", "", "m")
        for q in range(2):
            o = 10.0 * q
            ids = [s.vertex((o + x, 0.0, z), (0, 1, 0), (x, z), (0.1 * q + x * 0.01, z * 0.01))
                   for x, z in ((0, 0), (1, 0), (1, 1), (0, 1))]
            s.index += [ids[0], ids[1], ids[2], ids[0], ids[2], ids[3]]
        s.retain(lambda c: c[0] < 5.0)
        self.assertEqual((len(s.verts), len(s.uv2), len(s.index)), (4, 4, 6))
        struct.pack("<%df" % (2 * len(s.verts)), *[c for uv in s.uv2 for c in uv])


    def test_a_cropped_blend_surface_keeps_one_alpha_per_vertex(self):
        s = mesh.Surface(0, 0, "worldspawn", "", "nature/blendgrassrock")
        for q in range(2):
            o = 10.0 * q
            ids = [s.vertex((o + x, 0.0, z), (0, 1, 0), (x, z), None, 0.25 * q + 0.5 * x)
                   for x, z in ((0, 0), (1, 0), (1, 1), (0, 1))]
            s.index += [ids[0], ids[1], ids[2], ids[0], ids[2], ids[3]]
        s.retain(lambda c: c[0] < 5.0)
        self.assertEqual((len(s.verts), len(s.alpha)), (4, 4))
        self.assertEqual(sorted(set(s.alpha)), [0.0, 0.5])

    def test_crop_keep_is_a_box_and_none_keeps_all(self):
        self.assertIsNone(mesh.crop_keep(None))
        keep = mesh.crop_keep([0, 0, 10, 10])
        self.assertTrue(keep((5, 100, 5)))
        self.assertFalse(keep((11, 0, 5)))
        with self.assertRaises(ValueError):
            mesh.crop_keep([10, 10, 0, 0])

    def test_triangulate_a_concave_face_covers_its_area(self):
        pts = [(0, 0, 0), (4, 0, 0), (4, 1, 0), (1, 1, 0), (1, 4, 0), (0, 4, 0)]
        tris = list(mesh.triangulate(pts, (0, 0, 1)))
        area = sum(abs(cross(pts[a], pts[b], pts[c])[2]) / 2 for a, b, c in tris)
        self.assertAlmostEqual(area, 7.0)


class SkyAndDisplacement(unittest.TestCase):
    TI = [1 / 4, 0, 0, 0, 0, 1 / 4, 0, 0]       # 4 units per texel on x and y

    def tri(self, pts, base):
        return [(p, b, 0.0) for p, b in zip(pts, base)]

    def test_flat_displacement_keeps_the_quad_texture(self):
        base = [(0, 0, 0), (8, 0, 0), (0, 8, 0)]
        self.assertIsNone(mesh._stretched(self.tri(base, base), self.TI, 64, 64))

    def test_steep_displacement_is_box_projected_at_the_texinfo_scale(self):
        base = [(0, 0, 0), (8, 0, 0), (0, 8, 0)]
        wall = [(0, 0, 0), (8, 0, 0), (0, 0, 40)]           # stood on its edge: five times the area
        box = mesh._stretched(self.tri(wall, base), self.TI, 64, 64)
        self.assertIsNotNone(box)
        self.assertAlmostEqual(box((8, 0, 0))[0] - box((0, 0, 0))[0], 8 * 0.25 / 64, places=6)
        self.assertAlmostEqual(box((0, 0, 40))[1] - box((0, 0, 0))[1], 40 * 0.25 / 64, places=6)

    def test_sky_shell_is_inside_the_room(self):
        box = ((100, 100, 100), (200, 200, 200))
        self.assertFalse(mesh.in_box((90, 150, 150), box))
        self.assertTrue(mesh.in_box((90, 150, 150), box, mesh.SKY_SHELL))
        self.assertFalse(mesh.in_box((50, 150, 150), box, mesh.SKY_SHELL))


if __name__ == "__main__":
    unittest.main()
