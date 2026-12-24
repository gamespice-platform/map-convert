"""Fixed copies of library models that draw wrong as they are (`modelmap.ship`). Each is a new store file beside the
original, never an edit of it: a regen on another box only brings new store files back.

- `_a.gltf`: a Poly Haven glTF names a `.jpg` albedo for its cut-out materials, which has no alpha, so every leaf card
  draws as a solid sheet (a fern reads as an aloe with black centres). The asset's separate alpha map is composed into
  the albedo and the material made MASK.
- `_ns.glb`: a rock or a log textured with `tools/models/texture_flat.py`'s noise carries its panel seams, a tile grid
  over every face. It gets seamless noise at a coarser scale.
- `_4f.glb`: `dm_truss` is braced on two sides only, so end on it is two posts. A second copy of its mesh turned about
  its length braces the other two, and the steel of a glb without `srgb` extras (typed as linear) is darkened.
- `_lv.glb`: `dm_ivy_curtain` is two plain colours, so it draws as two flat patches. Its leaves get seamless mottling
  (box-projected by `texture_flat`), with the colour factor raised by what the noise takes away.
- `_cr.glb`: the broken-masonry kits' colours were typed as sRGB but a glTF factor is linear, so rubble drew as pale as
  ice under faint noise, and its rebar bright orange. They get a real concrete set and their colours in linear light.
"""

import importlib.util
import io
import json
import math
import os
import re
import struct
import sys
import urllib.request
import zlib

CUTOUT_URL = "https://dl.polyhaven.org/file/ph-assets/Models/png/1k/%s/%s_alpha_1k.png"
NOT_LEAVES = re.compile(r"glass|flame|window", re.I)   # blended on purpose
NATURAL = re.compile(r"rock(?!et)|cliff|boulder|rubble|stump|driftwood|(?<![a-z])logs?(?![a-z])")
TRUSS_SHADE = 0.45
LEAF_CARDS = ("dm_ivy_curtain",)
MASONRY = ("dm_concretewall", "dm_rubblepile", "dm_rubbleheap")
MASONRY_SET = "concrete_debris"   # broken concrete with bits of brick in it
MASONRY_SHADE = 2.2                # brings the kits' lightest colour (0.62 sRGB) to three quarters of the set
NOISE_LIGHT = 0.48  # the seamless noise's mean (0.72 sRGB) in linear light
NOISE_SIZE = 256
NOISE_UV = 0.25     # texture_flat repeats every 0.5 m; a rock face repeats every 2 m


def _atomic(path, data):
    tmp = "%s.%d" % (path, os.getpid())
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _read(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"glTF":
        return json.loads(data), None
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + n]), bytearray(data[28 + n:])


def _glb(doc, binary):
    binary += b"\0" * (-len(binary) % 4)
    doc["buffers"][0]["byteLength"] = len(binary)
    head = json.dumps(doc, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28 + len(head) + len(binary), len(head), b"JSON") + head
            + struct.pack("<I4s", len(binary), b"BIN\0") + bytes(binary))


def fetch_alpha(asset, stem):
    """The bytes of Poly Haven's alpha map `<stem>` of `asset`, or None (`GS_MODEL_FETCH=0` never asks)."""
    if os.environ.get("GS_MODEL_FETCH") == "0":
        return None
    try:
        req = urllib.request.Request(CUTOUT_URL % (asset, stem), headers={"User-Agent": "gs-map-convert/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except (OSError, ValueError):
        return None


def _cutout(src, store_dir, rel_gltf, uri):
    """The albedo `uri` of the glTF at `src` with its alpha map composed in, as a uri written under `store_dir`; None
    when there is no alpha map to be had."""
    if not uri.endswith("_diff_1k.jpg"):
        return None
    stem = uri.rsplit("/", 1)[-1][:-len("_diff_1k.jpg")]
    out = uri[:-len("_diff_1k.jpg")] + "_diffa_1k.png"
    dst = os.path.join(store_dir, out)
    if os.path.isfile(dst):
        return out
    albedo = os.path.join(os.path.dirname(src), uri)
    alpha = uri[:-len("_diff_1k.jpg")] + "_alpha_1k.png"
    data = None
    for folder in (os.path.dirname(src), store_dir):
        if os.path.isfile(os.path.join(folder, alpha)):
            with open(os.path.join(folder, alpha), "rb") as f:
                data = f.read()
            break
    if data is None:
        name = os.path.splitext(os.path.basename(rel_gltf))[0]
        name = name[:-3] if name.endswith("_1k") else name
        for asset in dict.fromkeys((name, os.path.basename(os.path.dirname(rel_gltf)), stem)):
            data = fetch_alpha(asset, stem)
            if data:
                break
    if not data:
        return None
    try:
        from PIL import Image
        mask = Image.open(io.BytesIO(data))
        if mask.mode in ("I", "I;16"):
            mask = mask.point(lambda v: v / 256)
        mask = mask.convert("L")
        img = Image.open(albedo).convert("RGB")
        if mask.size != img.size:
            mask = mask.resize(img.size)
        img.putalpha(mask)
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
    except (ImportError, OSError, ValueError):
        return None
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    _atomic(dst, buf.getvalue())
    return out


def cutout_leaves(src, store, rel):
    """The store file for the library glTF `rel` with working cut-outs: `rel`, or its `_a` copy."""
    try:
        doc, binary = _read(src)
        if binary is not None:
            return rel
        store_dir = os.path.dirname(os.path.join(store, rel))
        fixed = 0
        images = doc.get("images", [])
        done = {}
        for m in doc.get("materials", []):
            if m.get("alphaMode") not in ("MASK", "BLEND") or NOT_LEAVES.search(m.get("name", "")):
                continue
            tex = m.get("pbrMetallicRoughness", {}).get("baseColorTexture")
            if tex is None:
                continue
            i = doc["textures"][tex["index"]]["source"]
            uri = images[i].get("uri", "")
            if i not in done:
                done[i] = _cutout(src, store_dir, rel, uri)
                if done[i] is None:
                    if uri.endswith("_diff_1k.jpg"):
                        print("warning: %s: no alpha map for %s, its cut-outs draw solid" % (rel, uri), file=sys.stderr)
                else:
                    images[i] = dict(images[i], uri=done[i], mimeType="image/png")
            if done[i]:
                m.update(alphaMode="MASK", alphaCutoff=0.5, doubleSided=True)
                fixed += 1
        if not fixed:
            return rel
        out = "%s_a.gltf" % os.path.splitext(rel)[0]
        _atomic(os.path.join(store, out), json.dumps(doc, separators=(",", ":")).encode())
        return out
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return rel


def _seamed(png):
    """True for a `texture_flat` grime image: 64 px grey with dark panel seams every 32 px."""
    if png[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">IIBB", png[16:26]) != (64, 64, 8, 0):
        return False
    at, raw = 8, b""
    while at < len(png):
        n = struct.unpack_from(">I", png, at)[0]
        if png[at + 4:at + 8] == b"IDAT":
            raw += png[at + 8:at + 8 + n]
        at += 12 + n
    raw = zlib.decompress(raw)
    if len(raw) != 64 * 65 or any(raw[y * 65] for y in range(64)):
        return False
    seam, open_ = [], []
    for y in range(64):
        for x in range(64):
            (seam if x % 32 < 2 or y % 32 < 2 else open_).append(raw[y * 65 + 1 + x])
    return sum(seam) / len(seam) < 0.75 * sum(open_) / len(open_)


def seamless_noise(size=NOISE_SIZE):
    """A tileable grey grime PNG (mean about 0.72): four octaves of wrapped value noise, no lines in it."""
    state = [12345]

    def rand():
        state[0] = (state[0] * 1664525 + 1013904223) & 0xFFFFFFFF
        return (state[0] >> 16) / 65535.0

    total = [0.0] * (size * size)
    for cells, weight in ((4, 0.4), (8, 0.3), (16, 0.2), (64, 0.1)):
        grid = [rand() for _ in range(cells * cells)]
        steps = []
        for x in range(size):
            g = x * cells / size
            f = g - int(g)
            steps.append((int(g) % cells, (int(g) + 1) % cells, f * f * (3 - 2 * f)))
        for y, (y0, y1, fy) in enumerate(steps):
            for x, (x0, x1, fx) in enumerate(steps):
                top = grid[y0 * cells + x0] * (1 - fx) + grid[y0 * cells + x1] * fx
                bot = grid[y1 * cells + x0] * (1 - fx) + grid[y1 * cells + x1] * fx
                total[y * size + x] += weight * (top * (1 - fy) + bot * fy)
    raw = b"".join(b"\0" + bytes(max(0, min(255, int((0.72 + (total[y * size + x] - 0.5) * 0.7) * 255)))
                                 for x in range(size)) for y in range(size))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _deseam(doc, binary):
    """Swaps the seam images of `doc` for seamless noise and coarsens the UVs under them; False when it has none."""
    views = doc.get("bufferViews", [])
    seams = []
    for i, img in enumerate(doc.get("images", [])):
        if "bufferView" not in img:
            continue
        v = views[img["bufferView"]]
        at = v.get("byteOffset", 0)
        if _seamed(bytes(binary[at:at + v["byteLength"]])):
            seams.append(i)
    if not seams:
        return False
    png = seamless_noise()
    binary += b"\0" * (-len(binary) % 4)
    views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(png)})
    binary += png
    for i in seams:
        doc["images"][i]["bufferView"] = len(views) - 1
    mats = set()
    for k, m in enumerate(doc.get("materials", [])):
        tex = m.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if tex is not None and doc["textures"][tex["index"]]["source"] in seams:
            mats.add(k)
    done = set()
    for mesh in doc.get("meshes", []):
        for p in mesh["primitives"]:
            a = p["attributes"].get("TEXCOORD_0")
            if p.get("material") not in mats or a is None or a in done:
                continue
            done.add(a)
            acc = doc["accessors"][a]
            v = views[acc["bufferView"]]
            at = v.get("byteOffset", 0) + acc.get("byteOffset", 0)
            step = v.get("byteStride") or 8
            for n in range(acc["count"]):
                u, w = struct.unpack_from("<2f", binary, at + n * step)
                struct.pack_into("<2f", binary, at + n * step, u * NOISE_UV, w * NOISE_UV)
            for key in ("min", "max"):
                if key in acc:
                    acc[key] = [x * NOISE_UV for x in acc[key]]
    return True


def _typed(m):
    """The sRGB colour a kit script typed for the material `m`; None for a glb older than `modelkit.paint`, whose factor
    is that colour unconverted."""
    return m.get("extras", {}).get("srgb")


def _four_faces(doc):
    """Braces the truss's other two sides: its mesh again, turned a quarter about its length (x)."""
    nodes = doc["nodes"]
    if len(nodes) != 1 or "mesh" not in nodes[0] or set(nodes[0]) - {"mesh", "name"}:
        return False
    acc = doc["accessors"][doc["meshes"][nodes[0]["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
    mid = (acc["max"][1] + acc["min"][1]) / 2
    h = math.sin(math.pi / 4)
    # (x, y, z) -> (x, -z, y), then moved back into the same square section
    nodes.append({"name": nodes[0].get("name", "truss") + "_side", "mesh": nodes[0]["mesh"],
                  "rotation": [h, 0.0, 0.0, h], "translation": [0.0, round(mid, 4), round(-mid, 4)]})
    doc["scenes"][doc.get("scene", 0)]["nodes"].append(len(nodes) - 1)
    for m in doc.get("materials", []):
        pbr = m.setdefault("pbrMetallicRoughness", {})
        c = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
        if _typed(m) is None:
            pbr["baseColorFactor"] = [v * TRUSS_SHADE for v in c[:3]] + [c[3]]
    return True


def _texture_flat():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "models", "texture_flat.py")
    spec = importlib.util.spec_from_file_location("texture_flat", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _mottle(src, dst):
    """Writes `src` to `dst` with every plain material mottled; False when it has none."""
    tmp = "%s.%d" % (dst, os.getpid())
    try:
        with open(src, "rb") as f, open(tmp, "wb") as g:
            g.write(f.read())
        tf = _texture_flat()
        if not tf.texture_glb(tmp, seamless_noise()):
            return False
        doc, binary = _read(tmp)
        for m in doc["materials"]:
            pbr = m["pbrMetallicRoughness"]
            c = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
            pbr["baseColorFactor"] = [min(1.0, v / NOISE_LIGHT) for v in c[:3]] + [c[3]]
        _atomic(dst, _glb(doc, binary))
        return True
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)


def _linear(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _masonry(doc, binary, folder):
    """Textures the concrete of a broken-masonry kit with the PBR set in `folder` and puts its colours in linear light;
    False when the set or the kit's UVs are missing."""
    if not os.path.isfile(os.path.join(folder, "albedo.webp")):
        return False
    prims = [p for mesh in doc["meshes"] for p in mesh["primitives"]]
    if any("TEXCOORD_0" not in p["attributes"] for p in prims):
        return False
    slots = {}
    doc.setdefault("samplers", []).append({"wrapS": 10497, "wrapT": 10497, "magFilter": 9729, "minFilter": 9987})
    for slot in ("albedo", "normal"):
        path = os.path.join(folder, slot + ".webp")
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        binary += b"\0" * (-len(binary) % 4)
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)})
        binary += data
        doc.setdefault("images", []).append({"bufferView": len(doc["bufferViews"]) - 1, "mimeType": "image/webp"})
        doc.setdefault("textures", []).append({"sampler": len(doc["samplers"]) - 1,
                                               "extensions": {"EXT_texture_webp": {"source": len(doc["images"]) - 1}}})
        slots[slot] = {"index": len(doc["textures"]) - 1}
    for key in ("extensionsUsed", "extensionsRequired"):
        doc[key] = sorted(set(doc.get(key, [])) | {"EXT_texture_webp"})
    for m in doc["materials"]:
        pbr = m["pbrMetallicRoughness"]
        c = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
        lin = [_linear(v) for v in _typed(m) or c[:3]]
        if not m.get("name", "").endswith("rebar"):
            lin = [min(1.0, v * MASONRY_SHADE) for v in lin]
            pbr["baseColorTexture"] = slots["albedo"]
            pbr["roughnessFactor"] = 1.0
            if "normal" in slots:
                m["normalTexture"] = slots["normal"]
        pbr["baseColorFactor"] = lin + [c[3]]
    return True


def _set_folder(src, store, rel):
    """The masonry set's folder: in `$GS_PBR_STORE`, else in the `pbr-library` beside the store or beside `src`'s."""
    root = src[:-len(rel)] if src.endswith(rel) else store
    cands = [os.environ.get("GS_PBR_STORE")] + [os.path.join(os.path.dirname(os.path.normpath(r)), "pbr-library")
                                                 for r in (store, root)]
    dirs = [os.path.join(c, MASONRY_SET, "1k") for c in cands if c]
    return next((d for d in dirs if os.path.isdir(d)), "")


def fixed_glb(src, store, rel):
    """The store file for the library glb `rel`: `rel`, or a fixed copy (`_4f` truss, `_ns` natural without seams,
    `_lv` mottled leaves, `_cr` real concrete)."""
    stem = os.path.splitext(os.path.basename(rel))[0]
    truss, leaves = stem == "dm_truss", stem in LEAF_CARDS
    folder = _set_folder(src, store, rel) if stem in MASONRY else ""
    if not truss and not leaves and not folder and not NATURAL.search(stem.lower()):
        return rel
    out = "%s_%s.glb" % (os.path.splitext(rel)[0], "4f" if truss else "lv" if leaves else "cr" if folder else "ns")
    dst = os.path.join(store, out)
    if os.path.isfile(dst):
        return out
    try:
        if leaves:
            return out if _mottle(src, dst) else rel
        doc, binary = _read(src)
        if binary is None:
            return rel
        if folder:
            _deseam(doc, binary)
            done = _masonry(doc, binary, folder)
        else:
            done = _four_faces(doc) if truss else _deseam(doc, binary)
        if not done:
            return rel
        _atomic(dst, _glb(doc, binary))
        return out
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error, zlib.error):
        return rel
