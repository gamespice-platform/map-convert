"""The packed-model reader: a studio model written from scratch (one triangle, one material), a
DXT1 texture, the glb, shape matching and the pak extraction. Run: python3 -P tests/test_models.py"""

import json
import os
import struct
import sys
import tempfile
import unittest
import unittest.mock
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import mdl, models, vtf  # noqa: E402

# A triangle 100 x 50 source units standing on its base, facing +x (normal +x).
POINTS = [(0, 0, 0), (0, 100, 0), (0, 0, 50)]


def make_mdl(skins=False):
    d = bytearray(1024)
    d[0:4] = b"IDST"
    struct.pack_into("<i", d, 4, 48)
    d[12:12 + 9] = b"crate.mdl"
    # texture 1 at 400, cdmaterials 1 at 480, skin table at 500, one bodypart at 520
    struct.pack_into("<ii", d, 204, 1, 400)
    struct.pack_into("<ii", d, 212, 1, 480)
    struct.pack_into("<iii", d, 220, 1, 1, 500)
    struct.pack_into("<ii", d, 232, 1, 520)
    struct.pack_into("<i", d, 400, 600 - 400)       # name offset relative to the texture record
    d[600:600 + 4] = b"wood"
    struct.pack_into("<i", d, 480, 660)
    cd = b"models\\props\\"
    d[660:660 + len(cd)] = cd
    struct.pack_into("<h", d, 500, 0)
    struct.pack_into("<iiii", d, 520, 0, 1, 0, 536 - 520)   # bodypart: nmodels 1, modelindex
    struct.pack_into("<ii", d, 536 + 72, 1, 700 - 536)      # model: nummeshes, meshindex
    struct.pack_into("<i", d, 536 + 84, 0)                  # vertexindex
    struct.pack_into("<i", d, 700, 0)                       # mesh material 0
    struct.pack_into("<i", d, 700 + 12, 0)                  # vertexoffset
    if skins:
        # a second texture "rust" at 464 and three families of one slot at 500: wood, rust, wood again
        struct.pack_into("<ii", d, 204, 2, 400)
        struct.pack_into("<i", d, 464, 900 - 464)
        d[900:900 + 4] = b"rust"
        struct.pack_into("<iii", d, 220, 1, 3, 500)
        struct.pack_into("<hhh", d, 500, 0, 1, 0)
    return bytes(d)


def make_vvd():
    d = bytearray(64 + 48 * 3)
    d[0:4] = b"IDSV"
    struct.pack_into("<i", d, 16, 3)
    struct.pack_into("<iii", d, 48, 0, 0, 64)
    for i, p in enumerate(POINTS):
        struct.pack_into("<3f3f2f", d, 64 + 48 * i + 16, *p, 1, 0, 0, 0.5, 0.5)
    return bytes(d)


def make_vtx():
    d = bytearray(36)
    struct.pack_into("<iihhiiiiii", d, 0, 7, 24, 3, 3, 3, 0, 1, 0, 1, 36)
    body = struct.pack("<ii", 1, 8)                                     # bodypart -> model
    model = struct.pack("<ii", 1, 8)                                    # model -> lod
    lod = struct.pack("<iif", 1, 12, 0.0)                               # lod -> mesh
    mesh = struct.pack("<iiB", 1, 9, 0)                                 # mesh -> strip group
    group_at = len(d) + len(body) + len(model) + len(lod) + len(mesh)
    verts = b"".join(struct.pack("<3BBh3B", 0, 0, 0, 1, i, 0, 0, 0) for i in range(3))
    indices = struct.pack("<3H", 0, 1, 2)
    group = struct.pack("<6iB", 3, 25, 3, 25 + len(verts), 1, 25 + len(verts) + len(indices), 0)
    strip = struct.pack("<iiiihBii", 3, 0, 3, 0, 1, 1, 0, 0)
    return bytes(d) + body + model + lod + mesh + group + verts + indices + strip


def make_vtf(w=4, h=4):
    # DXT1: one block of pure red (565 0xF800) twice, no mips, no thumbnail
    head = bytearray(80)
    head[0:4] = b"VTF\0"
    struct.pack_into("<IIIHHIH", head, 4, 7, 2, 80, w, h, 0, 1)
    struct.pack_into("<i", head, 52, 13)
    head[56] = 1
    struct.pack_into("<iBB", head, 57, -1, 0, 0)
    return bytes(head) + struct.pack("<HHI", 0xF800, 0xF800, 0)


class Models(unittest.TestCase):
    def test_studio_model(self):
        m = mdl.parse(make_mdl(), make_vvd(), make_vtx())
        self.assertEqual(m.triangles(), 1)
        self.assertEqual(m.materials, ["wood"])
        self.assertEqual(m.cdmaterials, ["models/props"])
        lo, hi = m.bounds()
        self.assertAlmostEqual(hi[0] - lo[0], 0.0)
        self.assertAlmostEqual(hi[2] - lo[2], 100 * 0.01905, places=4)   # source y is Godot -z
        self.assertAlmostEqual(hi[1] - lo[1], 50 * 0.01905, places=4)
        self.assertEqual(m.material_paths({"materials/models/props/wood.vmt"}), ["models/props/wood"])

    def test_skin_materials_lists_the_packed_models_skins(self):
        pak = {"models/p/box.mdl": make_mdl(), "models/p/box.vvd": make_vvd(), "models/p/box.dx90.vtx": make_vtx(),
               "materials/models/props/wood.vmt": b""}
        self.assertEqual(models.skin_materials(pak, ["models/p/box.mdl", "models/p/absent.mdl"]), ["models/props/wood"])
        self.assertEqual(models.skin_materials({}, ["models/p/box.mdl"]), [])

    def test_rejects(self):
        with self.assertRaises(mdl.ModelError):
            mdl.parse(b"x" * 300, b"", b"")
        with self.assertRaises(mdl.ModelError):
            mdl.parse(make_mdl(), make_vvd(), b"\0" * 40)

    def test_glb_is_a_glb(self):
        glb = mdl.to_glb(mdl.parse(make_mdl(), make_vvd(), make_vtx()), {0: vtf.png(1, 1, [(1, 2, 3, 255)])})
        magic, ver, total = struct.unpack_from("<4sII", glb)
        self.assertEqual((magic, ver, total), (b"glTF", 2, len(glb)))
        n = struct.unpack_from("<I", glb, 12)[0]
        doc = json.loads(glb[20:20 + n])
        self.assertEqual(len(doc["meshes"][0]["primitives"]), 1)
        self.assertEqual(doc["images"][0]["mimeType"], "image/png")

    def test_vtf_dxt1(self):
        w, h, px = vtf.read(make_vtf())
        self.assertEqual((w, h, len(px)), (4, 4, 16))
        self.assertEqual(px[0], (255, 0, 0, 255))
        self.assertEqual(vtf.average(px), (1.0, 0.0, 0.0))
        data = vtf.png(w, h, px)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        with self.assertRaises(vtf.TextureError):
            vtf.read(b"nope" * 20)

    def test_vmt(self):
        t = '"LightmappedGeneric"\n{\n\t"$basetexture" "Models\\Props\\Wood" // note\n\t"$translucent" 1\n}\n'
        self.assertEqual(vtf.base_texture(t), "models/props/wood")
        self.assertIsNone(vtf.base_texture('"patch"\n{\n "include" "materials/a.vmt"\n}'))

    def test_convert_and_index(self):
        pak = {"models/props/crate.mdl": make_mdl(), "models/props/crate.vvd": make_vvd(),
               "models/props/crate.dx90.vtx": make_vtx(),
               "materials/models/props/wood.vmt": b'"VertexLitGeneric"\n{\n"$basetexture" "models/props/wood"\n}\n',
               "materials/models/props/wood.vtf": make_vtf()}
        glb, rec = models.convert(pak, "models/props/crate.mdl")
        self.assertTrue(glb.startswith(b"glTF"))
        self.assertEqual(rec["materials"][0]["average"], [1.0, 0.0, 0.0])
        self.assertEqual(rec["triangles"], 1)
        _, bare = models.convert(pak, "models/props/crate.mdl", glb=False)
        self.assertEqual(bare["size"], rec["size"])
        del pak["models/props/crate.vvd"]
        with self.assertRaises(mdl.ModelError):
            models.convert(pak, "models/props/crate.mdl")

    def test_skin_families_get_their_own_textures(self):
        wood = b'"VertexLitGeneric"\n{\n"$basetexture" "models/props/wood"\n}\n'
        rust = b'"VertexLitGeneric"\n{\n"$basetexture" "models/props/rust"\n}\n'
        pak = {"models/props/crate.mdl": make_mdl(skins=True), "models/props/crate.vvd": make_vvd(),
               "models/props/crate.dx90.vtx": make_vtx(),
               "materials/models/props/wood.vmt": wood, "materials/models/props/wood.vtf": make_vtf(),
               "materials/models/props/rust.vmt": rust, "materials/models/props/rust.vtf": make_vtf()}
        glbs = []
        glb, rec = models.convert(pak, "models/props/crate.mdl", skin_glbs=glbs)
        self.assertEqual([f["materials"][0]["name"] for f in rec["skins"]], ["rust", "wood"])
        self.assertEqual([f["same"] for f in rec["skins"]], [False, True])
        self.assertTrue(glbs[0].startswith(b"glTF"))
        self.assertIsNone(glbs[1])
        self.assertEqual(models.skin_materials(pak, ["models/p/crate.mdl", "models/props/crate.mdl"]),
                         ["models/props/rust", "models/props/wood"])

    def test_index_file(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(len(models.load_index(t)), 0)
            os.makedirs(os.path.join(t, "models"))
            with open(os.path.join(t, "models", "models.json"), "w") as f:
                json.dump({"models": {"models/a.mdl": {"packed": True, "size": [1, 1, 1]}, "models/b.mdl": {"packed": False}}}, f)
            idx = models.load_index(t)
            self.assertEqual(len(idx), 1)
            self.assertIsNotNone(idx.get("Models\\A.MDL"))
            self.assertIsNone(idx.get("models/b.mdl"))

    def test_shape_match(self):
        cat = {"can": (0.08, 0.12, 0.08), "crate": (0.5, 0.5, 0.5), "plate": (0.27, 0.03, 0.27)}
        self.assertEqual(models.match_size((0.5, 0.52, 0.48), cat), "crate")
        self.assertEqual(models.match_size((0.28, 0.02, 0.26), cat), "plate")
        self.assertEqual(models.match_size((0.12, 0.5, 0.08), cat, limit=0.3), None)   # nothing close
        self.assertEqual(models.match_size((0.25, 0.25, 0.25), cat, scale=2.0), "crate")
        self.assertEqual(models.match_size((1, 1, 1), {"b": (1, 1, 1), "a": (1, 1, 1)}), "a")   # ties: the lower id
        self.assertFalse(models.compatible((0.91, 0.15, 0.91), cat["can"]))   # a flat disc is not a can
        self.assertTrue(models.compatible((0.49, 0.51, 0.61), cat["crate"]))


class FakeBsp:
    """Just what `models.measure` and `standins.shape_matches` ask of a bsp: entities, static props, a pakfile."""

    def __init__(self, pak, placed):
        self.pak, self.reads = pak, 0
        self.entities = [{"classname": "prop_physics", "model": m, "origin": "0 0 0"} for m in placed]

    def static_props(self):
        return []

    def read_pak(self, notes=None, only=None):
        self.reads += 1
        return self.pak


class Reach(unittest.TestCase):
    """A model the map packs reaches the shipped manifest as a stand-in of its measured shape."""

    PAK = {"models/props/thing.mdl": None, "models/props/thing.vvd": None, "models/props/thing.dx90.vtx": None}

    def setUp(self):
        global POINTS
        self._points, POINTS = POINTS, [(0, 0, 0), (40, 0, 10), (0, 40, 40)]   # a 0.76 m block, not a flat triangle

    def tearDown(self):
        global POINTS
        POINTS = self._points

    def bsp(self, placed=("models/props/thing.mdl",)):
        pak = dict(self.PAK, **{"models/props/thing.mdl": make_mdl(), "models/props/thing.vvd": make_vvd(),
                                "models/props/thing.dx90.vtx": make_vtx()})
        return FakeBsp(pak, placed)

    def test_measure_reads_the_stored_index_and_skips_the_pakfile(self):
        bsp = self.bsp()
        with tempfile.TemporaryDirectory() as raw:
            idx = models.extract(bsp, os.path.join(raw, "models"))
            self.assertEqual(bsp.reads, 1)
            stored = models.measure(bsp, raw=raw)
            self.assertEqual(bsp.reads, 1)                      # not opened again
            self.assertEqual(stored.get("models/props/thing.mdl")["size"], idx["models/props/thing.mdl"]["size"])
            # a model the stored index never saw: measured from the pakfile after all
            bsp2 = self.bsp(("models/props/thing.mdl", "models/props/other.mdl"))
            models.measure(bsp2, raw=raw)
            self.assertEqual(bsp2.reads, 1)
        bsp3 = self.bsp()
        models.measure(bsp3, raw=os.path.join(raw, "missing"))   # no raw import: the pakfile
        self.assertEqual(bsp3.reads, 1)

    def test_packed_model_gets_a_shaped_stand_in(self):
        from gsbsp import standins
        bsp = self.bsp()
        packed = models.measure(bsp)
        shaped = standins.shape_matches(bsp, packed=packed)
        self.assertIn("models/props/thing.mdl", shaped)
        hit = shaped["models/props/thing.mdl"]
        self.assertTrue(hit["stand_in"])
        self.assertAlmostEqual(hit["size"], max(packed.get("models/props/thing.mdl")["size"]), places=2)
        reads = bsp.reads
        out = standins.placements(bsp, shaped=shaped, packed=packed)
        self.assertEqual(bsp.reads, reads)                      # placements reuse the one measure
        self.assertTrue(any(r.get("shape") or r.get("box") for r in out), out)

    def test_a_map_rule_beats_the_shared_picks(self):
        from gsbsp import rules, standins
        name = "models/props/thing.mdl"
        shared = {name: {"stand_in": "lib/pot_plant", "size": 1.0, "turns": 0, "centre": [0, 0, 0], "base": 0.0, "row": {}}}
        old = os.environ.get("GS_MODEL_LIBRARY")
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "manifest.tsv"), "w") as f:
                f.write("big_rock\tPoly Haven\thttps://x/r\tA\tCC0-1.0\trock\t2\t2\t1\tbig_rock/big_rock.glb\n")
            os.environ["GS_MODEL_LIBRARY"] = d
            try:
                def shaped(stand_in=None):
                    bsp = self.bsp()
                    tier = os.path.join(d, stand_in.replace("/", "_") if stand_in else "none")
                    os.makedirs(tier)
                    if stand_in:
                        with open(os.path.join(tier, "models.tsv"), "w") as f:
                            f.write("^props/thing\\.mdl$\t%s\tPoly Haven\thttps://x/r\tA\tCC0-1.0\n" % stand_in)
                    rs = rules.RuleSet.build(map_rules=tier)
                    packed = models.measure(bsp)
                    return packed, standins.shape_matches(bsp, packed=packed, table=rs.models_view(), library=shared)
                self.assertEqual(shaped()[1][name]["stand_in"], "lib/pot_plant")    # no rule: the shared pick
                packed, hit = shaped("lib/big_rock")
                self.assertEqual(hit[name]["stand_in"], "lib/big_rock")
                self.assertEqual(hit[name]["row"]["file"], "big_rock/big_rock.glb")  # what the pack step ships
                self.assertGreater(hit[name]["size"], 0.0)
                self.assertEqual(hit[name]["centre"], packed.get(name)["centre"])
                turned = shaped("big_rock+2")[1][name]                               # the author turns a model round
                self.assertEqual((turned["stand_in"], turned["turns"]), ("lib/big_rock", (hit[name]["turns"] + 2) % 4))
                self.assertNotIn(name, shaped("crate")[1])                           # drawn by the name table's path
                with self.assertRaises(ValueError):
                    shaped("lib/no_such_model")
            finally:
                os.environ.pop("GS_MODEL_LIBRARY")
                if old is not None:
                    os.environ["GS_MODEL_LIBRARY"] = old

    def test_a_lib_row_ships_for_any_model(self):
        # A model no shared pick knows, one of the sky's and one of the small detail left out: each lib/ row reached the pack
        # step without the library's file and stopped the regen (KeyError 'file').
        from gsbsp import licence, rules, standins
        names = ["models/props/thing.mdl", "models/props/hill_skybox.mdl", "models/props/ceiling_fan.mdl"]
        self.assertTrue(standins.is_skybox(names[1]) and standins.is_detail(names[2]))
        old = os.environ.get("GS_MODEL_LIBRARY")
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "big_rock"))
            open(os.path.join(d, "big_rock", "big_rock.glb"), "wb").write(b"glTF")
            with open(os.path.join(d, "manifest.tsv"), "w") as f:
                f.write("big_rock\tPoly Haven\thttps://x/r\tA\tCC0-1.0\trock\t2\t2\t1\tbig_rock/big_rock.glb\n")
            os.environ["GS_MODEL_LIBRARY"] = d
            try:
                for name in names:
                    for want in ("lib/big_rock", "crate"):
                        tier = tempfile.mkdtemp(dir=d)
                        with open(os.path.join(tier, "models.tsv"), "w") as f:
                            f.write("^%s$\t%s\tPoly Haven\thttps://x/r\tA\tCC0-1.0\n" % (name[len("models/"):].replace(".", "\\."), want))
                        view = rules.RuleSet.build(map_rules=tier).models_view()
                        bsp = self.bsp((name,))
                        shaped = standins.shape_matches(bsp, table=view, library={})
                        placed = standins.placements(bsp, table=view, shaped=shaped)
                        self.assertEqual([p.get("stand_in") for p in placed], [want], name)
                        store = os.path.join(tier, "store")
                        block = licence.annotate({"surfaces": []}, None, models=[name], free_models=view, shaped=shaped, model_store=store)
                        self.assertEqual([m["stand_in"] for m in block["models"]], [want], name)
                        if want.startswith("lib/"):
                            self.assertTrue(os.path.isfile(os.path.join(store, "big_rock/big_rock.glb")), name)
            finally:
                os.environ.pop("GS_MODEL_LIBRARY")
                if old is not None:
                    os.environ["GS_MODEL_LIBRARY"] = old

    def test_a_sky_model_the_name_table_draws_takes_its_pick(self):
        # zs_verystill's skyline trees and containers drew the name table's shapes although picks.tsv names models for them.
        from gsbsp import standins
        drawn, left_out = "models/props_foliage/tree_card_skybox_brightness.mdl", "models/props/hill_skybox.mdl"
        self.assertIsNotNone(standins.models().get(drawn[len("models/"):]))
        self.assertIsNone(standins.models().get(left_out[len("models/"):]))
        pick = {"stand_in": "lib/pine", "size": 1.0, "turns": 0, "centre": [0.0, 0.0, 0.0], "base": 0.0, "row": None}
        shaped = standins.shape_matches(self.bsp((drawn, left_out)), library={drawn: pick, left_out: pick})
        self.assertEqual(shaped, {drawn: pick})

    def test_a_row_naming_a_library_model_without_lib(self):
        # cp-overflow-v4: six rows named library models without `lib/` and drew the name table's tree, bush and rock.
        from gsbsp import standins
        dims = {"lib/big_rock": (2, 2, 1), "lib/crate": (1, 1, 1), "crate": (1, 1, 1)}
        with unittest.mock.patch.object(standins, "_STANDIN_DIMS", dims):
            got = [standins._library_row({"stand_in": i})["stand_in"] for i in ("big_rock", "crate", "lib/big_rock", "nowhere", "")]
        self.assertEqual(got, ["lib/big_rock", "crate", "lib/big_rock", "nowhere", ""])

    def test_a_row_may_start_at_the_models_folder(self):
        # cp-overflow-v4 and cp-science2: nine rows copied the full path from a report and matched nothing.
        from gsbsp import rules
        for pat in ("^models/props/thing\\.mdl$", "^props/thing\\.mdl$"):
            with tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, "models.tsv"), "w") as f:
                    f.write(pat + "\tcrate\tPoly Haven\thttps://x/r\tA\tCC0-1.0\n")
                row = rules.RuleSet.build(map_rules=d).models_view().over("props/thing.mdl")
                self.assertEqual((row or {}).get("stand_in"), "crate", pat)


if __name__ == "__main__":
    unittest.main()
