"""Pick a free library model for every ranked prop model, at the original's real size.

`bsp.py modelmap` reads `rules/models/ranking.tsv`, `model_dims.tsv` and `categories.tsv`, and the library
manifest (`$GS_MODEL_LIBRARY`, default `~/art-library/models`), and writes `rules/models/picks.tsv`:
one row per model, the library id, the metres its longest side is drawn at, the quarter turns, the
original's centre and base, and the credit. Where no library model has a shape within reach, a plain
model of the original's exact dimensions is generated into the library's `own/` folder (a box or a
cylinder in the category's colour, CC0 by the importer's author) and picked instead.
"""

import hashlib
import json
import math
import os
import re
import struct
import sys
import zlib

from . import modeldims, modelfix, ownset, ownshapes, propfit, standins

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = modeldims.RULES
CATEGORIES = "categories.tsv"
PICKS = "picks.tsv"
ALT_STEP = 0.08         # a later alternative in a category's library regex costs this much distance
SLAB = 0.1              # a target side under this many metres is not matched on
LOOSE = 1.4             # the second pass: a library model of the right kind that is only roughly the shape
REACH = 0.85            # largest shape distance (log units) a library model may have from the original
BIAS = {"Poly Haven": -0.12, "Quaternius": -0.06, "Sketchfab": -0.1}
OWN_SOURCE = "Gamespice generated model"
OWN_SOURCES = ("Gamespice generated", "TMC")  # prefixes; TMC is the legacy label, still read
OWN_AUTHOR = "Gamespice (generated for map)"
OWN_URL = "https://github.com/gamespice-platform/map"


def library_root():
    return os.environ.get("GS_MODEL_LIBRARY", os.environ.get("GS_MODEL_LIBRARY")) or os.path.expanduser("~/art-library/models")


def manifest(root=None):
    root = root or library_root()
    out = []
    with open(os.path.join(root, "manifest.tsv"), encoding="utf-8") as f:
        for line in f.read().splitlines():
            if not line or line.startswith("#"):
                continue
            c = line.split("\t")
            if len(c) < 10 or "/" in c[0]:
                continue
            files = c[9].split(",")
            out.append({"id": c[0], "source": c[1], "url": c[2], "author": c[3], "licence": c[4], "tags": c[5],
                        "dims": (float(c[6]), float(c[7]), float(c[8])), "file": files[0],
                        "own": c[1].startswith(OWN_SOURCES)})
    return out


def denied(path=None):
    """{library id: reason} from rules/models/denied.tsv: library models that render wrong in the engine. No pick (modelmap, the
    wants-pick report) names one; the prop draws as the next-best fit or a generated block instead."""
    out = {}
    with open(path or os.path.join(RULES, "denied.tsv"), encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line and not line.startswith("#"):
                c = line.split("\t")
                out[c[0]] = c[1] if len(c) > 1 else ""
    return out


def categories(path=None):
    rows = []
    with open(path or os.path.join(RULES, CATEGORIES), encoding="utf-8") as f:
        for line in f.read().splitlines():
            if not line or line.startswith("#"):
                continue
            c = line.split("\t")
            rows.append({"name": re.compile(c[0]), "lib": None if c[1] == "NONE" else [re.compile(r"(?<![a-z0-9])(?:%s)(?![a-z0-9])" % a) for a in c[1].replace("-", "_").split("|")],
                         "dims": tuple(float(v) for v in c[2:5]), "shape": c[5], "colour": c[6], "fixed": len(c) > 7 and c[7] == "fixed"})
    return rows


# a model no category names (`cyph_prop_13`): an own block (then `ownsets`) of its measured size. Size alone never picks a
# library object: 278 models got one that way and nearly all were the wrong thing (a siren was a cat statue)
GENERIC = {"name": None, "lib": None, "dims": (0.5, 0.5, 0.5), "shape": "box", "colour": "909088"}


FILL_STEP = 0.5   # pick score per e-fold a candidate's worst side is under propfit.UNDERFILLED
FILL_GAIN = 1.25  # how many times better a new pick must fill for `--underfilled` to change a row
TOY_GAIN = 2.0    # the same when the new pick is a flat kit model and the old one is not

SKIP_KITS = re.compile(r"kenney_(hexagon|tower_defense|marble|platformer|brick|coaster|minigolf|mini_skate|toy_car|cube_pets|blocky|mini_characters|mini_dungeon|mini_forest|mini_arena|prototype|blaster|holiday|road_pack|city_kit_roads|modular|space_kit|space_station|retro_fantasy|castle|fantasy|train|racing|watercraft)")


def _snake(ident):
    """An id as lower snake case, so a camelCase name matches by whole words."""
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", ident).lower().replace("-", "_")


def distance(target, lib, turn_margin=0.15, front=None):
    """(distance, scale, turns): how far library dims (w, h, d) are from the target size (x, y, z), after the best
    uniform scale. Source x is the glb's z, so the unturned pairing is x with d."""
    best = None
    pairs = ((0, (lib[2], lib[0])), (1, (lib[0], lib[2]))) if front is None else ((front, (lib[front % 2 * -2 + 2], lib[front % 2 * 2])),)
    for turns, (a, b) in pairs:
        t = [max(v, 0.005) for v in (target[0], target[1], target[2])]
        l = [max(v, 0.005) for v in (a, lib[1], b)]
        r = [math.log(t[i] / l[i]) for i in range(3)]
        # a door, a pane or a light strip is thin by a few centimetres: the library's thickness decides nothing
        use = [i for i in range(3) if t[i] > SLAB] if sum(1 for v in t if v > SLAB) >= 2 else range(3)
        mean = sum(r[i] for i in use) / len(use)
        s = math.exp(mean)
        d = max(abs(r[i] - mean) for i in use) + 0.3 * abs(math.log(s))
        cand = (d + (0.0 if turns == 0 else turn_margin), s, turns)
        if best is None or cand < best:
            best = cand
    return best


def fits(size, dims, s):
    """True when library `dims` drawn at uniform scale `s` keep the original's shape by the convert's fit pass
    (`standins.fits_shape`). `distance` ignores a side under SLAB, so without this a 6 cm railing matched a 1 m
    deep kit fence and the convert drew a block in its place (2250 props on 90 maps, 2026-12-06)."""
    return standins.fits_shape(list(size), list(dims), s * max(dims))


def misfits(rows, dims):
    """The models of picks.tsv `rows` whose pick the convert's fit pass would box or fit inside the box (`fits`),
    plus every own box or cylinder pick, which a library model added since may now replace. Sky and detail models
    stay out: the pick pass skips them, so picking them again would drop their row."""
    out = []
    for r in rows:
        d = dims.get(r[0])
        if d is None or len(r) < 12 or r[3] not in ("0", "1"):
            continue
        if standins.is_skybox(r[0]) or standins.is_detail(r[0]):
            continue
        if OWN_ID.match(r[1]):
            out.append(r[0])
            continue
        size = [d[1][i] - d[0][i] for i in range(3)]
        lib = standins.standin_dims("lib/" + r[1])
        if lib and not standins.fits_shape(size, list(lib), float(r[2])):
            out.append(r[0])
    return out


OWN_GEN = "gs-map-convert modelmap 5"     # 5: textured sets by colour, factor in linear; a glb without it is rewritten
OWN_TILE = 1.0          # metres one repeat of an own model's texture covers
# Own models are textured with a clean set picked by colour, and the colour is kept as the factor over the set's mean, so
# a category's colour still reads and the surface is not one flat fill (#21783, #24358). Never a set with a pattern or
# rust of its own (speckled rust blocks, hex tiles), and never a near-featureless one (Plaster002: plain pale slabs).
# set: (sRGB mean 0..1, contrast = standard deviation over mean of its albedo)
OWN_SETS = {"Wood096": ((0.704, 0.619, 0.520), 0.065),         # warm browns and tans
            "Metal001": ((0.602, 0.615, 0.627), 0.079),        # dark and mid colours
            "Plaster007": ((0.749, 0.745, 0.715), 0.071)}      # light colours
OWN_MIN_CONTRAST = 0.035
OWN_WARM = 0.3          # (red - blue) / red at or above which an orange-to-brown colour is drawn as wood
OWN_LIGHT = 158         # brightest channel above which a colour needs the light set (a factor cannot brighten)
OWN_SET_CREDIT = "https://ambientcg.com/view?id="


def _linear(v):
    """An sRGB channel (0..1) as linear light, which is what a glTF colour factor is in."""
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def own_set(rgb):
    """The PBR set an own model of colour `rgb` (0..255) is textured with, and the linear base colour factor that keeps
    its mean at that colour (capped at 1). A factor worked out in sRGB washes every colour out to pale beige (#24358)."""
    r, g, b = rgb
    warm = r > g >= b and r - b >= OWN_WARM * r
    sid = "Wood096" if warm else "Plaster007" if max(rgb) > OWN_LIGHT else "Metal001"
    return sid, [min(_linear(rgb[i] / 255) / _linear(OWN_SETS[sid][0][i]), 1.0) for i in range(3)]


def pbr_store(store=None):
    """The PBR store (`<set>/1k/albedo.webp`) own models are textured from: `$GS_PBR_STORE`, else the model store's sibling
    `pbr-library` (`.stores/model-library` beside `.stores/pbr-library`), else None (flat colour)."""
    cands = [os.environ.get("GS_PBR_STORE")] + ([os.path.join(os.path.dirname(os.path.normpath(store)), "pbr-library")] if store else [])
    return next((c for c in cands if c and os.path.isdir(c)), None)


def _box_mesh(w, h, d):
    """(positions, normals, uvs, indices) of a box, base on y=0, centred on x and z, four corners per face so each face
    has its own normal and UVs in metres over OWN_TILE."""
    pos, nor, uv, idx = [], [], [], []
    hx, hz = w / 2, d / 2
    # (normal, origin, u axis, v axis): u and v span the face, u x v along the normal (counter-clockwise outside)
    faces = (((1, 0, 0), (hx, 0, hz), (0, 0, -d), (0, h, 0)), ((-1, 0, 0), (-hx, 0, -hz), (0, 0, d), (0, h, 0)),
             ((0, 0, 1), (-hx, 0, hz), (w, 0, 0), (0, h, 0)), ((0, 0, -1), (hx, 0, -hz), (-w, 0, 0), (0, h, 0)),
             ((0, 1, 0), (-hx, h, hz), (w, 0, 0), (0, 0, -d)), ((0, -1, 0), (-hx, 0, -hz), (w, 0, 0), (0, 0, d)))
    for n, o, u, v in faces:
        lu, lv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
        base = len(pos)
        for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
            pos.append(tuple(o[i] + a * u[i] + b * v[i] for i in range(3)))
            nor.append(n)
            uv.append((a * lu / OWN_TILE, (1 - b) * lv / OWN_TILE))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nor, uv, idx


def _cyl_mesh(w, h, d, sections=24):
    """A cylinder (axis y, base on y=0) of width w and depth d (an ellipse when they differ), with side and cap UVs in
    metres over OWN_TILE."""
    pos, nor, uv, idx = [], [], [], []
    rx, rz = w / 2, d / 2
    around = 0.0
    ring = []
    for i in range(sections + 1):
        t = 2 * math.pi * i / sections
        p = (rx * math.cos(t), rz * math.sin(t))
        if ring:
            around += math.hypot(p[0] - ring[-1][0], p[1] - ring[-1][1])
        ring.append(p)
        n = (math.cos(t) / max(rx, 1e-4), 0.0, math.sin(t) / max(rz, 1e-4))
        ln = math.sqrt(n[0] ** 2 + n[2] ** 2)
        for y in (0.0, h):
            pos.append((p[0], y, p[1]))
            nor.append((n[0] / ln, 0.0, n[2] / ln))
            uv.append((around / OWN_TILE, (h - y) / OWN_TILE))
    for i in range(sections):
        a = 2 * i
        idx += [a, a + 1, a + 3, a, a + 3, a + 2]
    for y, ny in ((h, 1.0), (0.0, -1.0)):
        c = len(pos)
        pos.append((0.0, y, 0.0))
        nor.append((0.0, ny, 0.0))
        uv.append((0.0, 0.0))
        for p in ring[:-1]:
            pos.append((p[0], y, p[1]))
            nor.append((0.0, ny, 0.0))
            uv.append((p[0] / OWN_TILE, p[1] / OWN_TILE))
        for i in range(sections):
            j, k = c + 1 + i, c + 1 + (i + 1) % sections
            idx += [c, k, j] if ny > 0 else [c, j, k]
    return pos, nor, uv, idx


def mesh_glb(mesh, rgb, textures=None, name="box"):
    """A one-mesh glb written with the standard library alone, so a generated stand-in is the same on any machine. The
    accessors are indices, positions, normals, UVs, per part; `mesh` may be a list of
    (mesh, rgb) parts (`ownshapes`), one primitive and material each. `textures` is a PBR store; with it the material
    embeds the set `own_set` picks (albedo, normal, roughness: EXT_texture_webp), without it the colour is flat."""
    import struct
    parts = mesh if isinstance(mesh, list) else [(mesh, rgb)]
    chunks, views, accessors, primitives, materials, images, texlist, cache = [], [], [], [], [], [], [], {}

    def view(data, target=None):
        off = sum(len(c) for c in chunks)
        chunks.append(data + b"\0" * (-len(data) % 4))
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        views.append(v)
        return len(views) - 1

    def tex(folder, slot):
        path = os.path.join(folder, slot + ".webp")
        if not os.path.isfile(path):
            return None
        if path not in cache:       # parts of one set share its images
            with open(path, "rb") as f:
                images.append({"bufferView": view(f.read()), "mimeType": "image/webp"})
            texlist.append({"sampler": 0, "extensions": {"EXT_texture_webp": {"source": len(images) - 1}}})
            cache[path] = len(texlist) - 1
        return {"index": cache[path]}

    for (pos, nor, uv, idx), colour in parts:
        vi = view(struct.pack("<%dI" % len(idx), *idx), 34963)
        vp = view(b"".join(struct.pack("<3f", *p) for p in pos), 34962)
        vn = view(b"".join(struct.pack("<3f", *n) for n in nor), 34962)
        vt = view(b"".join(struct.pack("<2f", *t) for t in uv), 34962)
        lo = [min(p[i] for p in pos) for i in range(3)]
        hi = [max(p[i] for p in pos) for i in range(3)]
        a = len(accessors)
        accessors += [{"componentType": 5125, "type": "SCALAR", "bufferView": vi, "count": len(idx), "max": [max(idx)], "min": [0]},
                      {"componentType": 5126, "type": "VEC3", "bufferView": vp, "count": len(pos), "max": hi, "min": lo},
                      {"componentType": 5126, "type": "VEC3", "bufferView": vn, "count": len(nor)},
                      {"componentType": 5126, "type": "VEC2", "bufferView": vt, "count": len(uv)}]
        primitives.append({"attributes": {"POSITION": a + 1, "NORMAL": a + 2, "TEXCOORD_0": a + 3}, "indices": a, "mode": 4,
                           "material": len(materials)})
        mat = {"pbrMetallicRoughness": {"baseColorFactor": [_linear(v / 255) for v in colour] + [1.0], "roughnessFactor": 0.8, "metallicFactor": 0.0}}
        sid, factor = own_set(colour)
        folder = os.path.join(textures, sid, "1k") if textures else None
        if folder and os.path.isfile(os.path.join(folder, "albedo.webp")):
            mat["pbrMetallicRoughness"].update({"baseColorFactor": factor + [1.0], "baseColorTexture": tex(folder, "albedo"), "roughnessFactor": 1.0})
            rough, normal = tex(folder, "roughness"), tex(folder, "normal")
            if rough:
                mat["pbrMetallicRoughness"]["metallicRoughnessTexture"] = rough
            if normal:
                mat["normalTexture"] = normal
            mat["name"] = sid
        materials.append(mat)
    doc = {"scene": 0, "scenes": [{"nodes": [0]}], "asset": {"version": "2.0", "generator": OWN_GEN}, "accessors": accessors,
           "meshes": [{"name": name, "primitives": primitives}], "nodes": [{"name": name, "mesh": 0}]}
    if images:
        doc.update({"extensionsUsed": ["EXT_texture_webp"], "extensionsRequired": ["EXT_texture_webp"], "images": images,
                    "textures": texlist, "samplers": [{"wrapS": 10497, "wrapT": 10497, "magFilter": 9729, "minFilter": 9987}]})
    doc["materials"] = materials
    blob = b"".join(chunks)
    doc["buffers"] = [{"byteLength": len(blob)}]
    doc["bufferViews"] = views
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js
            + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def box_glb(w, h, d, rgb, textures=None):
    """A box glb (base on y=0, centred on x and z): `mesh_glb` of `_box_mesh`."""
    return mesh_glb(_box_mesh(w, h, d), rgb, textures)


def _set_mesh(w, h, d, blocks):
    """The boxes of a block set (`ownset`: thousandths of the box) as one mesh, base on y=0, centred on x and z."""
    pos, nor, uv, idx = [], [], [], []
    for x0, y0, z0, x1, y1, z1 in blocks:
        p, n, t, i = _box_mesh(max((x1 - x0) * w, 0.01), max((y1 - y0) * h, 0.01), max((z1 - z0) * d, 0.01))
        off = ((x0 + x1 - 1) / 2 * w, y0 * h, (z0 + z1 - 1) / 2 * d)
        idx += [len(pos) + k for k in i]
        pos += [tuple(q[k] + off[k] for k in range(3)) for q in p]
        nor += n
        uv += t
    return pos, nor, uv, idx


def _hog_mesh(w, h, d):
    """A czech hedgehog: three steel I-beams at right angles, standing on three ends, stretched to fill the box."""
    u = ((math.sqrt(2 / 3), math.sqrt(1 / 3), 0.0), (-math.sqrt(1 / 6), math.sqrt(1 / 3), math.sqrt(1 / 2)),
         (-math.sqrt(1 / 6), math.sqrt(1 / 3), -math.sqrt(1 / 2)))
    pos, nor, uv, idx = [], [], [], []
    for k in range(3):
        axes = (u[k], u[(k + 1) % 3], u[(k + 2) % 3])
        # flange, flange, web: (across, deep, centre across) as parts of the beam's length
        for across, deep, at in ((0.02, 0.14, -0.06), (0.02, 0.14, 0.06), (0.10, 0.025, 0.0)):
            p, n, t, i = _box_mesh(1.0, across, deep)
            turn = lambda q: tuple(sum(q[a] * axes[a][c] for a in range(3)) for c in range(3))
            idx += [len(pos) + j for j in i]
            pos += [turn((q[0], q[1] - across / 2 + at, q[2])) for q in p]
            nor += [turn(q) for q in n]
            uv += t
    lo = [min(q[c] for q in pos) for c in range(3)]
    scale = [size / (max(q[c] for q in pos) - lo[c]) for c, size in enumerate((w, h, d))]
    mid = [lo[0] + w / scale[0] / 2, lo[1], lo[2] + d / scale[2] / 2]
    pos = [tuple((q[c] - mid[c]) * scale[c] for c in range(3)) for q in pos]
    nor = [tuple(q[c] / scale[c] for c in range(3)) for q in nor]
    nor = [tuple(v / math.sqrt(sum(x * x for x in q)) for v in q) for q in nor]
    return pos, nor, uv, idx


def _write_own(folder, ident, kind, w, h, d, colour, textures=None):
    """Writes the generated glb and its model.json into the library's own/ folder."""
    if kind == "set" and ident not in ownset.load():
        raise ValueError("%s: no blocks in %s" % (ident, ownset.TABLE))
    os.makedirs(folder, exist_ok=True)
    rgb = [int(colour[i:i + 2], 16) for i in (0, 2, 4)]
    path = os.path.join(folder, ident + ".glb")
    mesh = (_set_mesh(w, h, d, ownset.load()[ident][1]) if kind == "set" else _cyl_mesh(w, h, d) if kind == "cyl"
            else _hog_mesh(w, h, d) if kind == "hog"
            else ownshapes.parts(kind, w, h, d, rgb) if kind in ownshapes.KINDS else _box_mesh(w, h, d))
    tmp = "%s.%d" % (path, os.getpid())
    with open(tmp, "wb") as f:
        f.write(mesh_glb(mesh, rgb, textures, kind))
    os.replace(tmp, path)       # another regen may be reading it
    rec = {"id": ident, "source": OWN_SOURCE, "url": OWN_URL, "author": OWN_AUTHOR, "licence": "CC0-1.0",
           "tags": "own,%s" % kind, "dims": [w, h, d], "files": ["own/%s/%s.glb" % (ident, ident)]}
    if textures:
        sid = own_set(rgb)[0]
        rec["texture"] = {"set": sid, "url": OWN_SET_CREDIT + sid, "author": "ambientCG", "licence": "CC0-1.0"}
    with open(os.path.join(folder, "model.json"), "w") as f:
        json.dump(rec, f)


def _stale(path, textures):
    """True when the glb at `path` is missing or cannot be read (cut short, or no bufferViews: a generator of
    2026-12-14 left some), or is older than OWN_GEN or untextured while a PBR store is there to texture it."""
    if not os.path.isfile(path):
        return True
    with open(path, "rb") as f:
        head = f.read(20)
        if len(head) < 20 or head[:4] != b"glTF" or struct.unpack_from("<I", head, 8)[0] != os.path.getsize(path):
            return True
        js = f.read(struct.unpack_from("<I", head, 12)[0])
    if b'"bufferViews"' not in js:
        return True
    if not textures:
        return False
    # one written where no PBR store was at hand is of this generation, and flat
    flat = b'"baseColorTexture"' not in js and all(os.path.isfile(os.path.join(textures, s, "1k", "albedo.webp")) for s in OWN_SETS)
    return flat or OWN_GEN.encode() not in js


def set_id(model, size, colour):
    """The id of `model`'s block set at the original's `size` (x, y, z): its sides and colour as an own box's id gives
    them, then the model's name, as two models of one size have different blocks."""
    x, h, z = (max(round(v, 2), 0.02) for v in size)
    tag = "%s%06x" % (re.sub(r"[^a-z0-9]", "", model.lower().rsplit("/", 1)[-1][:-4])[:20], zlib.crc32(model.lower().encode()) & 0xffffff)
    return "own_set_%dx%dx%d_%s_%s" % (z * 100, h * 100, x * 100, colour, tag)


def own_model(root, kind, size, colour, textures=None, model=None):
    """Writes the generated model for the original's size (x, y, z) and returns its manifest record. It is picked at
    no quarter turn, which `distance` pairs as x with the glb's depth: the runtime turns a stand-in's +Z onto the
    original's +X. So the box's depth is the original's x and its width the original's z; written the other way
    round, every generated box stood a quarter turn off (606 of 838 picks.tsv rows, #15430)."""
    x, h, z = (max(round(v, 2), 0.02) for v in size)
    w, d = z, x
    if kind == "letter":        # which letter is in the model's name (`sign_letter_f001b`)
        kind = "letter" + re.search(r"letter_([a-z])", model.lower()).group(1)
    kind = "box" if kind == "set" else kind     # a set whose original was measured again has no blocks at its new size
    ident = "own_%s_%dx%dx%d_%s" % (kind, w * 100, h * 100, d * 100, colour)
    measured = model and ownset.current(set_id(model, size, colour))
    if measured:
        kind, ident = "set", measured     # the original's own blocks, where `ownsets` measured some
    folder = os.path.join(root, "own", ident)
    if _stale(os.path.join(folder, ident + ".glb"), textures):
        _write_own(folder, ident, kind, w, h, d, colour, textures)
    return {"id": ident, "source": OWN_SOURCE, "url": OWN_URL, "author": OWN_AUTHOR, "licence": "CC0-1.0",
            "dims": (w, h, d), "file": "own/%s/%s.glb" % (ident, ident), "own": True}


OWN_ID = re.compile(r"^own_(box|cyl|set|hog|tank|dogsign|shutter|letter[fmu])_(\d+)x(\d+)x(\d+)_([0-9a-f]{6})(?:_[a-z0-9]+)?$")


def ensure_own(root, ident, textures=None):
    """Regenerates a generated stand-in (`own_box_42x14x43_303030`) the library lacks, from its id alone: the
    picks name it, and the library is not tracked, so a fresh machine rebuilds it rather than copying it."""
    m = OWN_ID.match(ident)
    path = os.path.join(root, "own", ident, ident + ".glb")
    if m and _stale(path, textures):
        w, h, d = (int(m.group(i)) / 100 for i in (2, 3, 4))
        _write_own(os.path.join(root, "own", ident), ident, m.group(1), w, h, d, m.group(5), textures)
    return path


def _jitter(model):
    return int(hashlib.md5(model.encode()).hexdigest()[:6], 16) / 0xFFFFFF


def fill(size, dims, turns):
    """The share of the original's worst side the game draws with library `dims` (propfit), 0 to 1."""
    got = propfit.fit(size, dims, 90.0 * turns)
    worst = propfit.worst_side(size, got[0]) if got else None
    return 0.0 if got is None else 1.0 if worst is None else worst


def _short(size, dims, turns):
    """What a candidate pays for the side it leaves short: the game fits it inside the original's box, so `distance`'s
    even split of the error over all sides is not what is drawn."""
    return FILL_STEP * max(0.0, math.log(propfit.UNDERFILLED / max(fill(size, dims, turns), 0.01)))


def underfilled(rows, cats, dims, lib, root):
    """`rows` of picks.tsv with every pick drawn under UNDERFILLED of its original picked again, a new pick kept only
    when it fills FILL_GAIN times as much. Rows turned 2 or 3 quarters are a person's and stay, and so does an own
    block, which fits by make. Returns (rows, changes as (model, old id, old fill, new id, new fill))."""
    out, changes = [], []
    for r in rows:
        out.append(r)
        if len(r) < 12 or r[3] not in ("0", "1") or OWN_ID.match(r[1]) or r[0] not in dims:
            continue
        have = next((m for m in lib if m["id"] == r[1]), None)
        cat, size, centre, base = target(r[0], cats, dims)
        if have is None or cat is None or cat["lib"] is None or min(size) <= 1e-3:
            continue
        old = fill(size, have["dims"], int(r[3]))
        if old >= propfit.UNDERFILLED:
            continue
        hit = pick(r[0], size, cat, lib)
        if hit is None or hit[0]["id"] == r[1]:
            continue
        m, s, turns, _d = hit
        new = fill(size, m["dims"], turns)
        # a flat toy-kit model loses the look of a scanned or modelled one, so it must win by far more, and a tree never does
        toy = m["source"].startswith("Kenney") and not have["source"].startswith("Kenney")
        if new < old * (TOY_GAIN if toy else FILL_GAIN) or toy and "tree" in _snake(m["id"]):
            continue
        out[-1] = [r[0], m["id"], "%.4f" % (s * max(m["dims"])), str(turns), "%.4f" % centre[0], "%.4f" % centre[2], "%.4f" % base,
                   m["source"], m["url"], m["author"], m["licence"], m["file"]] + r[12:]
        changes.append((r[0], r[1], round(old, 2), m["id"], round(new, 2)))
    return out, changes


# Library models whose face is their +x, not the +z the game turns onto the original's +x: three quarter turns bring it
# round. Unturned, a vending machine showed the room a plain red side.
FRONT_TURNS = {"sf_red_japanese_vending_machine_a8a687": 3, "fxdrinksmachine": 0, "fxfilecabinet": 0, "fxfridge": 0, "fxlocker": 0, "fxlockerbank": 0}


# Originals whose own face is their +z, not their +x: the fronted library model is brought to that side instead (the
# CS:S office machine is wider along x than deep, and every map stands it with -z on the wall).
ORIGINAL_FRONT_TURNS = {"models/props/cs_office/vending_machine.mdl": 1}


def match(size, m, original=None):
    """`distance` for the library record `m`, held at its facing when it has a known front."""
    return distance(size, m["dims"], front=ORIGINAL_FRONT_TURNS.get(original, FRONT_TURNS[m["id"]]) if m["id"] in FRONT_TURNS else None)


def pick(model, size, cat, lib):
    """(record, scale, turns, distance) of the best library model for `model`, or None."""
    if "reach" in cat:
        return _pick(model, size, cat, lib, cat["reach"])
    return _pick(model, size, cat, lib, REACH) or _pick(model, size, cat, lib, LOOSE)


def _pick(model, size, cat, lib, reach):
    best = None
    scored = []
    deny = denied()
    for m in lib:
        if m["own"] or m["id"] in deny:
            continue
        name = _snake(m["id"])
        rank = next((i for i, rx in enumerate(cat["lib"]) if rx.search(name)), None)
        # a row that names the kit asked for that very model: the skip is for a loose word finding a toy one
        if rank is not None and SKIP_KITS.search(name) and "kenney_" not in cat["lib"][rank].pattern:
            continue
        if rank is not None:
            d, s, t = match(size, m, model)
            if not fits(size, m["dims"], s):
                continue
            scored.append((d + _short(size, m["dims"], t) + BIAS.get(m["source"], 0.0) + ALT_STEP * rank, s, t, m))
    scored.sort(key=lambda r: r[0])
    if scored and scored[0][0] <= reach:
        near = [r for r in scored if r[0] <= scored[0][0] + 0.06][:6]
        d, s, t, m = near[int(_jitter(model) * len(near)) % len(near)]
        return m, s, t, d
    return best


def category_of(key, cats):
    """The first category whose name words match the model's file name (extension off). Not the folder: a substring
    of `props/de_inferno` is a fern."""
    stem = key.lower().rsplit("/", 1)[-1].rsplit(".", 1)[0]
    cat = next((c for c in cats if c["name"].search(stem)), None)
    return cat


def target(model, cats, dims):
    """(category, size (x, y, z), centre, base) a pick for `model` is measured against: its measured box, else (a fixed
    category, an unmeasured model or a sliver) the category's size. The category is None when nothing names it."""
    key = model[len("models/"):] if model.startswith("models/") else model
    cat = category_of(key, cats)
    d = None if cat and cat.get("fixed") else dims.get(model)
    if cat is None and d:
        cat = GENERIC
    if cat is None:
        return None, None, None, None
    if d:
        lo, hi = d[0], d[1]
        size = [hi[i] - lo[i] for i in range(3)]
        # a measured size can be a thin sliver (a decal, a card): the category's size is the safer target
        if not (min(size) <= 0.0 and max(size) <= 0.0):
            return cat, size, [(lo[i] + hi[i]) / 2 for i in range(3)], lo[1]
    return cat, list(cat["dims"]), [0.0, 0.0, 0.0], 0.0


def refit(rows, cats, dims, lib, root):
    """Keeps each row's model and redoes its size, quarter turns, centre and base against the current measurements: a
    row picked before its model was measured kept the category's facing, and an own box from before the facing fix
    stood a quarter turn off. A row whose model no category names is left as it is, and so is one turned 2 or 3
    quarters, which the picker never writes (cp_orange_x3's portable stairs, turned by hand to meet their wall).
    Returns (rows, changed)."""
    by_id = {m["id"]: m for m in lib}
    out, changed = [], 0
    for r in rows:
        if r[3] not in ("0", "1"):
            out.append(r)
            continue
        cat, size, centre, base = target(r[0], cats, dims)
        own = OWN_ID.match(r[1])
        m = own_model(root, own.group(1), size, own.group(5), model=r[0]) if cat and own else by_id.get(r[1]) if cat else None
        if m is None:
            out.append(r)
            continue
        s, turns = (1.0, 0) if own else match(size, m, r[0])[1:]
        new = [r[0], m["id"], "%.4f" % (s * max(m["dims"])), str(turns), "%.4f" % centre[0], "%.4f" % centre[2], "%.4f" % base] + r[7:11] + [m["file"]]
        changed += new != r[:12]
        out.append(new + r[12:])
    return out, changed


_FIXED = {}


def fixed_pick(model, root=None):
    """A picks.tsv-shaped entry for a model the ranking never saw but a fixed category names (a weapon prop of a map not
    ranked yet), or None; the library and the rows are read once."""
    if "cats" not in _FIXED:
        try:
            _FIXED["lib"], _FIXED["cats"] = manifest(root), [c for c in categories() if c["fixed"] and c["lib"]]
        except OSError:
            _FIXED["lib"], _FIXED["cats"] = [], []
    key = model[len("models/"):] if model.startswith("models/") else model
    stem = key.lower().rsplit("/", 1)[-1].rsplit(".", 1)[0]
    cat = next((c for c in _FIXED["cats"] if c["name"].search(stem)), None)
    hit = pick(model, list(cat["dims"]), cat, _FIXED["lib"]) if cat else None
    if not hit:
        return None
    m, s, turns, _d = hit
    return {"stand_in": "lib/" + m["id"], "size": round(s * max(m["dims"]), 4), "turns": turns, "centre": [0.0, 0.0, 0.0], "base": 0.0,
            "row": {"stand_in": "lib/" + m["id"], "source": m["source"], "url": m["url"], "author": m["author"], "licence": m["licence"], "file": m["file"]}}


def unranked_rows(path, ranked):
    """The rows of the picks.tsv at `path` for models not in `ranked`: set by hand (cp_orange_x3's portable stairs,
    placed to meet their wall), and kept by a rerun, which only rewrites what the ranking measures. Without this a
    rerun dropped them and the stairs went back to having no collision (owner 2026-11-12)."""
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f.read().splitlines():
                c = line.split("\t")
                if line and not line.startswith("#") and len(c) >= 12 and c[0] not in ranked:
                    out.append(c[:12])
    except OSError:
        pass
    return out


def cmd(args):
    root = library_root()
    lib = manifest(root)
    cats = categories()
    dims = modeldims.load()
    rank = []
    with open(os.path.join(RULES, modeldims.RANKING), encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line and not line.startswith("#"):
                c = line.split("\t")
                rank.append((c[1], int(c[2])))
    if getattr(args, "refit", False):
        return cmd_refit(args, root, lib, cats, dims, {m for m, _n in rank})
    if getattr(args, "underfilled", False):
        return cmd_underfilled(args, root, lib, cats, dims, {m for m, _n in rank})
    if getattr(args, "only", None) or getattr(args, "misfits", False):
        # pick these models only and keep every other picks.tsv row as it is: a map's leftovers are mapped without
        # moving any other map's pick. A listed model the ranking lacks counts once. --misfits adds every row whose
        # pick the convert would box (`misfits`).
        wanted = set(modeldims._listed(args.only)) if getattr(args, "only", None) else set()
        if getattr(args, "misfits", False):
            with open(os.path.join(RULES, PICKS), encoding="utf-8") as f:
                rows = [ln.split("\t") for ln in f.read().splitlines() if ln and not ln.startswith("#")]
            found = misfits(rows, dims)
            print("%d picks the convert would box or fit in: picking them again" % len(found))
            wanted |= set(found)
        have = dict(rank)
        rank = [(m, have.get(m, 1)) for m in sorted(wanted)]
    no_omit = bool(getattr(args, "no_omit", False))
    report = []
    rows, stat = [], {"library": 0, "own": 0, "skipped": 0, "parts": 0, "none": 0}
    instances = {k: 0 for k in stat}
    for model, n in rank:
        key = model[len("models/"):] if model.startswith("models/") else model
        if not no_omit and (standins.is_skybox(model) or standins.is_detail(model)):
            stat["skipped"] += 1
            instances["skipped"] += n
            continue
        if standins.has_parts(model):
            # measured piece by piece (model_parts.tsv), which standins places before any pick
            stat["parts"] += 1
            instances["parts"] += n
            continue
        cat, size, centre, base = target(model, cats, dims)
        if cat is None:
            stat["none"] += 1
            instances["none"] += n
            report.append(("none", n, model, ""))
            continue
        hit = pick(model, size, cat, lib) if cat["lib"] is not None else None
        if hit:
            m, s, turns, _dist = hit
            kind = "library"
        else:
            kind = "own"
            sub = "generic" if cat is GENERIC else "plain" if cat["lib"] is None else "nofit"
            instances[sub] = instances.get(sub, 0) + n
            report.append((sub, n, model, "x".join("%.2f" % v for v in size)))
            m = own_model(root, cat["shape"] if cat["shape"] in ("cyl", "tank", "dogsign", "letter", "shutter") else "box", size, cat["colour"], model=model)
            s, turns = 1.0, 0
            if cat["shape"] == "none":
                stat["none"] += 1
                instances["none"] += n
                continue
        stat[kind] += 1
        instances[kind] += n
        w, h, dd = m["dims"]
        rows.append([model, m["id"], "%.4f" % (s * max(w, h, dd)), str(turns), "%.4f" % centre[0], "%.4f" % centre[2], "%.4f" % base,
                     m["source"], m["url"], m["author"], m["licence"], m["file"]])
    out = os.path.join(args.out or RULES, PICKS)
    kept = unranked_rows(os.path.join(RULES, PICKS), {m for m, _n in rank})
    rows += kept
    with open(out, "w", encoding="utf-8") as f:
        f.write("# model<TAB>library id<TAB>size (m, longest side)<TAB>quarter turns<TAB>centre x<TAB>centre z<TAB>base y (original, m)<TAB>source<TAB>url<TAB>author<TAB>licence<TAB>file. bsp.py modelmap\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    if getattr(args, "report", None):
        with open(args.report, "w", encoding="utf-8") as f:
            for r in sorted(report, key=lambda r: -r[1]):
                f.write("%s\t%d\t%s\t%s\n" % r)
    total = sum(n for _m, n in rank)
    if kept:
        print("kept %d rows for models the ranking does not list (set by hand)" % len(kept))
    print("picked %d models: %d library, %d generated; %d skipped (skybox, left out on purpose), %d measured parts, %d with no category" % (
        len(rows), stat["library"], stat["own"], stat["skipped"], stat["parts"], stat["none"]))
    print("by instance of %d: library %.1f%%, generated %.1f%% (plain fixtures %.1f%%, no library fit %.1f%%, no category %.1f%%), skipped %.1f%%, unmapped %.1f%%" % (
        total, *(100.0 * instances.get(k, 0) / total for k in ("library", "own", "plain", "nofit", "generic", "skipped", "none"))))
    print("measured parts: %.1f%% of instances" % (100.0 * instances["parts"] / total))
    return 0


def cmd_refit(args, root, lib, cats, dims, ranked):
    """`modelmap --refit`: every ranked picks.tsv row keeps its model and is refitted (`refit`); rows set by hand stay."""
    src = os.path.join(RULES, PICKS)
    with open(src, encoding="utf-8") as f:
        lines = f.read().splitlines()
    head = [ln for ln in lines if ln.startswith("#")]
    rows = [ln.split("\t") for ln in lines if ln and not ln.startswith("#")]
    mine = [r for r in rows if r[0] in ranked and len(r) >= 12]
    done, changed = refit(mine, cats, dims, lib, root)
    fixed = iter(done)
    out = [next(fixed) if r[0] in ranked and len(r) >= 12 else r for r in rows]
    with open(os.path.join(args.out or RULES, PICKS), "w", encoding="utf-8") as f:
        f.write("".join(ln + "\n" for ln in head) + "".join("\t".join(r) + "\n" for r in out))
    print("refitted %d of %d ranked rows (%d rows set by hand kept)" % (changed, len(mine), len(rows) - len(mine)))
    return 0


def cmd_underfilled(args, root, lib, cats, dims, ranked):
    """`modelmap --underfilled`: ranked rows whose stand-in is drawn far short of the original get a better one (`underfilled`)."""
    with open(os.path.join(RULES, PICKS), encoding="utf-8") as f:
        lines = f.read().splitlines()
    at = [i for i, ln in enumerate(lines) if ln and not ln.startswith("#") and ln.split("\t")[0] in ranked]
    done, changes = underfilled([lines[i].split("\t") for i in at], cats, dims, lib, root)
    for i, r in zip(at, done):
        lines[i] = "\t".join(r)
    with open(os.path.join(args.out or RULES, PICKS), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for c in changes:
        print("%s\t%s %.2f -> %s %.2f" % c)
    print("%d of %d ranked rows picked again" % (len(changes), len(at)))
    return 0


def missing_uris(path):
    """External image or buffer files a .glb names that are not beside it."""
    import struct
    with open(path, "rb") as f:
        head = f.read(20)
        if len(head) < 20 or head[:4] != b"glTF":
            return []
        doc = json.loads(f.read(struct.unpack("<I", head[12:16])[0]))
    uris = [x["uri"] for k in ("images", "buffers") for x in doc.get(k, []) if x.get("uri") and not x["uri"].startswith("data:")]
    return [u for u in uris if not os.path.exists(os.path.join(os.path.dirname(path), u))]


def gltf_triangles(path):
    """Triangles a .gltf lists (index counts of its triangle primitives; unindexed ones by vertex count), 0 if unreadable."""
    try:
        with open(path) as f:
            doc = json.load(f)
        acc = doc.get("accessors", [])
        n = 0
        for mesh in doc.get("meshes", []):
            for p in mesh.get("primitives", []):
                if p.get("mode", 4) != 4:
                    continue
                a = p.get("indices", p.get("attributes", {}).get("POSITION"))
                n += acc[a]["count"] // 3 if a is not None else 0
        return n
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return 0


def tri_budget():
    """Triangles above which a shipped model draws a warning: GSBSP_MODEL_TRI_BUDGET, default 300000, 0 = no check."""
    try:
        return int(os.environ.get("GSBSP_MODEL_TRI_BUDGET", "300000"))
    except ValueError:
        return 300000


def warn_heavy(rel, path, budget=None):
    """Warns (never fails) when a library .gltf is over the triangle budget: the web build parses it whole (a 1.07M-triangle
    tree peaked at 472 MB of wasm heap). Decimate it in the library (art-library/tools/decimate_gltf)."""
    budget = tri_budget() if budget is None else budget
    n = gltf_triangles(path) if budget > 0 and path.endswith(".gltf") else 0
    if budget > 0 and n > budget:
        print("warning: %s has %d triangles, over the %d budget (GSBSP_MODEL_TRI_BUDGET, 0 = off); decimate it in the library" % (rel, n, budget), file=sys.stderr)
    return n


_ACC = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}


def _gltf_doc(path):
    """(document, its .glb binary chunk or None) of a .glb or .gltf; raises on a file that is neither."""
    import struct
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"glTF":
        return json.loads(data), None
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + n]), data[28 + n:]


def one_sided(path):
    """True for a flat facade with no back: some material is single sided, one horizontal direction has faces covering
    half the model's extent or more and the opposite one none. The game turns a stand-in by its size, not its front,
    so such a model (the Kenney retro kit's doors and windows face only -z) is culled from the room it should be seen in."""
    import struct
    try:
        doc, binary = _gltf_doc(path)
        if all(m.get("doubleSided") for m in doc.get("materials", [])) and doc.get("materials"):
            return False
        buffers = []
        for b in doc.get("buffers", []):
            if "uri" not in b:
                buffers.append(binary)
            else:
                with open(os.path.join(os.path.dirname(path), b["uri"]), "rb") as f:
                    buffers.append(f.read())

        def read(i):
            a = doc["accessors"][i]
            v = doc["bufferViews"][a["bufferView"]]
            fmt = "<" + _ACC[a["componentType"]] * (3 if a["type"] == "VEC3" else 1)
            step = v.get("byteStride") or struct.calcsize(fmt)
            at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
            return [struct.unpack_from(fmt, buffers[v["buffer"]], at + k * step) for k in range(a["count"])]

        area = {(ax, sg): 0.0 for ax in (0, 2) for sg in (1, -1)}
        lo, hi = [math.inf] * 3, [-math.inf] * 3
        nodes = doc.get("nodes", [])
        stack = [(i, []) for i in doc["scenes"][doc.get("scene", 0)]["nodes"]]
        while stack:
            i, above = stack.pop()
            chain = [nodes[i]] + above          # this node's transform first, then each parent's
            stack += [(c, chain) for c in nodes[i].get("children", [])]
            if "mesh" not in nodes[i]:
                continue
            for prim in doc["meshes"][nodes[i]["mesh"]]["primitives"]:
                if prim.get("mode", 4) != 4:
                    continue
                pts = [_placed(p, chain) for p in read(prim["attributes"]["POSITION"])]
                for p in pts:
                    lo = [min(lo[k], p[k]) for k in range(3)]
                    hi = [max(hi[k], p[k]) for k in range(3)]
                idx = [t[0] for t in read(prim["indices"])] if "indices" in prim else list(range(len(pts)))
                flip = 1.0
                for n in chain:
                    m = n.get("matrix")
                    det = (m[0] * (m[5] * m[10] - m[6] * m[9]) - m[4] * (m[1] * m[10] - m[2] * m[9])
                           + m[8] * (m[1] * m[6] - m[2] * m[5])) if m else math.prod(n.get("scale", (1, 1, 1)))
                    flip = -flip if det < 0 else flip
                for t in range(0, len(idx) - 2, 3):
                    a, b, c = pts[idx[t]], pts[idx[t + 1]], pts[idx[t + 2]]
                    u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
                    cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                    length = math.sqrt(sum(x * x for x in cr))
                    for ax, sg in area:
                        if length > 0 and cr[ax] * sg * flip > 0.5 * length:
                            area[(ax, sg)] += length / 2
        for ax, sg in area:
            face = (hi[1] - lo[1]) * (hi[2 - ax] - lo[2 - ax])
            if face > 0 and area[(ax, sg)] >= 0.5 * face and area[(ax, -sg)] < 0.01 * area[(ax, sg)]:
                return True
        return False
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error):
        return False


def _placed(p, chain):
    """Point `p` under the node transforms `chain`, the mesh's own node first."""
    for n in chain:
        m = n.get("matrix")
        if m:
            p = tuple(m[k] * p[0] + m[4 + k] * p[1] + m[8 + k] * p[2] + m[12 + k] for k in range(3))
            continue
        s, (x, y, z, w), t = n.get("scale", (1, 1, 1)), n.get("rotation", (0, 0, 0, 1)), n.get("translation", (0, 0, 0))
        v = [p[k] * s[k] for k in range(3)]
        c = (y * v[2] - z * v[1] + w * v[0], z * v[0] - x * v[2] + w * v[1], x * v[1] - y * v[0] + w * v[2])
        p = (v[0] + 2 * (y * c[2] - z * c[1]) + t[0], v[1] + 2 * (z * c[0] - x * c[2]) + t[1],
             v[2] + 2 * (x * c[1] - y * c[0]) + t[2])
    return p


def two_sided(src, dst):
    """Writes a copy of the .glb or .gltf `src` at `dst` with every material double sided. A new file, never an edit of
    the store's copy: a regen on another box only brings new store files back."""
    import struct
    doc, binary = _gltf_doc(src)
    for m in doc.get("materials") or doc.setdefault("materials", [{}]):
        m["doubleSided"] = True
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            prim.setdefault("material", 0)
    head = json.dumps(doc, separators=(",", ":")).encode()
    if binary is not None:
        head += b" " * (-len(head) % 4)
        rest = struct.pack("<I4s", len(binary), b"BIN\0") + binary if binary else b""
        head = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(head) + len(rest), len(head), b"JSON") + head + rest
    tmp = "%s.%d" % (dst, os.getpid())
    with open(tmp, "wb") as f:
        f.write(head)
    os.replace(tmp, dst)


def copy_beside(src, dst):
    """`copytree` of a model's folder into the store, leaving a file the store already links to its source: the PH mirror's
    `Textures/colormap.png` is such a link, and copying a file onto itself raised and stopped the regen."""
    import shutil

    def copy(a, b):
        if not (os.path.exists(b) and os.path.samefile(a, b)):
            shutil.copy2(a, b)
    shutil.copytree(src, dst, dirs_exist_ok=True, copy_function=copy)


def _outdated(src, dst):
    """True when the store lacks the glTF `src` or holds another version of it or of a buffer it names. Its `_a` copy
    is written from the library's JSON, so beside an older .bin its indices reach past the vertices (island_tree_01)."""
    try:
        with open(src, encoding="utf-8") as f:
            names = [b.get("uri", "") for b in json.load(f).get("buffers", [])]
    except (OSError, ValueError):
        names = []
    here, there = os.path.dirname(src), os.path.dirname(dst)
    pairs = [(src, dst)] + [(os.path.join(here, n), os.path.join(there, n)) for n in names if n and not n.startswith("data:")]
    return any(not os.path.isfile(b) or os.path.isfile(a) and os.path.getsize(a) != os.path.getsize(b) for a, b in pairs)


def ship(row, store, root=None):
    """Copies a picked library model into the shared model store, keeping its library-relative path (a pack's
    models share its texture folder), and returns the store path a map draws. A glTF goes with everything beside it."""
    import shutil
    root = root or library_root()
    rel = row["file"]
    src = os.path.join(root, rel)
    own = rel.startswith("own/")
    if own:
        ensure_own(root, os.path.basename(rel)[:-len(".glb")], pbr_store(store))
    dst = os.path.join(store, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if rel.endswith(".gltf"):
        warn_heavy(rel, src)
        if _outdated(src, dst):
            copy_beside(os.path.dirname(src), os.path.dirname(dst))
            both = os.path.splitext(dst)[0]
            for copy in (both + "_2s.gltf", both + "_a_2s.gltf"):      # made from the replaced files
                if os.path.isfile(copy):
                    os.remove(copy)
        fixed = modelfix.cutout_leaves(src, store, rel)
        return _backed(os.path.join(store, fixed), store, fixed)
    if not os.path.isfile(dst) or own and os.path.getsize(dst) != os.path.getsize(src):
        shutil.copyfile(src, dst)     # an own model rewritten (textured) replaces the store's older copy
    for uri in missing_uris(src):
        print("warning: %s refers to %s, which the library lacks (it loads untextured)" % (rel, uri), file=sys.stderr)
    tex = os.path.join(os.path.dirname(src), "Textures")
    if os.path.isdir(tex):
        copy_beside(tex, os.path.join(os.path.dirname(dst), "Textures"))
    if own:
        return rel
    fixed = modelfix.fixed_glb(src, store, rel)
    return _backed(src if fixed == rel else os.path.join(store, fixed), store, fixed)


def _backed(src, store, rel):
    """The store file a map names for the library model `rel`: `rel`, or for a one-sided facade (`one_sided`) a double
    sided copy beside it."""
    if not one_sided(src):
        return rel
    name, ext = os.path.splitext(rel)
    both = name + "_2s" + ext
    if not os.path.isfile(os.path.join(store, both)):
        two_sided(src, os.path.join(store, both))
    return both
