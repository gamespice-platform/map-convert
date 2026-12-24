"""Give flat-colour GLB materials a grime texture and box-projected UVs, in place.

    python3 -P tools/models/texture_flat.py <model store or .glb> [...]

A library prop built from plain Principled colours renders as a flat block (map roam flags
flat-colour-prop) and its default scaled-primitive UVs stretch any texture (stretched-uv).
For every material of a glb with no baseColorTexture this embeds a small tileable noise PNG
(the factor stays as the tint, raised by the light the noise takes away) and rewrites TEXCOORD_0 of each primitive using that material by
projecting positions along the dominant normal axis at TILE_M metres per repeat. Idempotent:
a glb whose materials are all textured is left untouched.

The 25 cm seam grid suits plate and masonry, not wood or cardboard (a crate read as stone blocks): materials named for wood
get a plank grain and soft ones (card, cloth, glass, foliage) a seamless grime, also where an earlier run left the grid.
A brick face modelled as one box (`fp_brick`) gets running-bond courses; bricks modelled one by one (`brick`, `brick2`) do not.
"""
import json, re, struct, sys, zlib
from pathlib import Path

TILE_M = 0.5
SIZE = 64
WOOD = re.compile(r"wood|plank|batten|timber|trunk|bark")
BRICK = re.compile(r"_brick(work|s)?$")
SOFT = re.compile(r"card|plaster|box_(tape|print)|cloth|fabric|canvas|rubber|leaf|leaves|foliage|plant|skin|glass|pane|glow")


def _kind(name):
    name = (name or "").lower()
    return "wood" if WOOD.search(name) else "soft" if SOFT.search(name) else "brick" if BRICK.search(name) else "panel"


def _png(size, seed, kind="panel"):
    """A grayscale image (mean ~0.75) as PNG bytes, wrapped value noise from a small lcg: "panel" grime with seams every half
    tile, "soft" the same grime without them, "wood" grain streaks along u, "brick" 25 x 6 cm bricks in running bond, each its own shade."""
    s = (seed * 2654435761 + 12345) & 0xFFFFFFFF
    cx, cy = (2, 24) if kind == "wood" else (8, 8)
    grid = []
    for _ in range(cx * cy):
        s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
        grid.append((s >> 16) / 65535.0)

    def g(a, b):
        return grid[(b % cy) * cx + (a % cx)]
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            gx, gy = x * cx / size, y * cy / size
            x0, y0 = int(gx), int(gy)
            fx, fy = gx - x0, gy - y0
            top = g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx
            bot = g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx
            n = top * (1 - fy) + bot * fy
            s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
            grain = ((s >> 16) / 65535.0 - 0.5) * 0.12
            v = 0.55 + 0.45 * n + grain
            if kind == "panel" and (x % 32 < 2 or y % 32 < 2):  # panel seams: read as built, not as one flat colour
                v *= 0.6
            elif kind == "brick":
                course = y // 8
                along = (x + 16 * (course % 2)) % size
                shade = 0.8 + 0.2 * g(course, along // 32 * 4 + course % 2)
                v = min(1.0, 0.62 + 0.38 * v) * (0.62 if y % 8 < 1 or along % 32 < 1 else shade)
            row.append(max(0, min(255, int(v * 255))))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _light(png):
    """The mean of a `_png` image in linear light: what it multiplies a colour factor by."""
    n = struct.unpack(">I", png[33:37])[0]
    raw, w = zlib.decompress(png[41:41 + n]), struct.unpack(">I", png[16:20])[0] + 1
    px = [v / 255.0 for i, v in enumerate(raw) if i % w]
    return sum(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in px) / len(px)


def _raise(pbr, light):
    """Divides the colour factor by `light`, less where a channel would pass 1 (all three alike, so the hue stays)."""
    c = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
    k = min(1.0 / light, 1.0 / max(max(c[:3]), 1e-6))
    pbr["baseColorFactor"] = [v * k for v in c[:3]] + [c[3]]


def _read(path):
    d = Path(path).read_bytes()
    jl = struct.unpack("<I", d[12:16])[0]
    j = json.loads(d[20:20 + jl])
    off = 20 + jl
    bl = struct.unpack("<I", d[off:off + 4])[0]
    return j, bytearray(d[off + 8:off + 8 + bl])


def _write(path, j, binb):
    while len(binb) % 4:
        binb.append(0)
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<I", len(js)) + b"JSON" + js
                           + struct.pack("<I", len(binb)) + b"BIN\x00" + bytes(binb))


def _acc(j, idx, n):
    a = j["accessors"][idx]
    bv = j["bufferViews"][a["bufferView"]]
    return a, bv.get("byteOffset", 0) + a.get("byteOffset", 0), bv.get("byteStride") or n * 4


def _add_uv(j, binb, at):
    """Gives the primitive attributes `at` an empty TEXCOORD_0 to be projected into."""
    n = j["accessors"][at["POSITION"]]["count"]
    binb += b"\0" * (-len(binb) % 4)
    j["bufferViews"].append({"buffer": 0, "byteOffset": len(binb), "byteLength": n * 8})
    binb += bytes(n * 8)
    j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126, "count": n, "type": "VEC2"})
    at["TEXCOORD_0"] = len(j["accessors"]) - 1


def _add_texture(j, binb, png):
    """Embeds `png` as a repeating texture and returns its index."""
    binb += b"\0" * (-len(binb) % 4)
    start = len(binb)
    binb += png
    j.setdefault("bufferViews", []).append({"buffer": 0, "byteOffset": start, "byteLength": len(png)})
    j.setdefault("images", []).append({"bufferView": len(j["bufferViews"]) - 1, "mimeType": "image/png"})
    j.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
    j.setdefault("textures", []).append({"sampler": len(j["samplers"]) - 1, "source": len(j["images"]) - 1})
    return len(j["textures"]) - 1


def _has_grid(j, binb, material, seed):
    """True when the material's texture is the seamed grime an earlier run embedded."""
    ref = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
    if ref is None:
        return False
    source = j["textures"][ref["index"]].get("source")
    if source is None:  # WebP names its image in EXT_texture_webp; the grime is always PNG
        return False
    image = j["images"][source]
    if "bufferView" not in image:
        return False
    view = j["bufferViews"][image["bufferView"]]
    start = view.get("byteOffset", 0)
    return bytes(binb[start:start + view["byteLength"]]) == _png(SIZE, seed)


def texture_glb(path, png=None):
    """Texture one glb in place (with `png`, whose light the caller makes up for, else by material name). Returns the materials textured (0 = untouched)."""
    j, binb = _read(path)
    mats = j.get("materials", [])
    todo = {i for i, m in enumerate(mats) if "baseColorTexture" not in m.get("pbrMetallicRoughness", {})}
    regrid = set() if png else {i for i, m in enumerate(mats) if i not in todo and _kind(m.get("name")) != "panel"
                                and _has_grid(j, binb, m, len(mats))}
    if not todo and not regrid:
        return 0
    made = {}
    for i in sorted(todo | regrid):
        kind = "given" if png else _kind(mats[i].get("name"))
        if kind not in made:
            image = png or _png(SIZE, len(mats), kind)
            made[kind] = _add_texture(j, binb, image), None if png else _light(image)
        pbr = mats[i].setdefault("pbrMetallicRoughness", {})
        pbr["baseColorTexture"] = {"index": made[kind][0]}
        if i in todo and not png:
            _raise(pbr, made[kind][1])
    # UVs a textured primitive also reads (one Kenney glb shares them between palette and glass) must not move.
    keep = {p["attributes"].get("TEXCOORD_0") for m in j.get("meshes", []) for p in m["primitives"] if p.get("material") not in todo}
    done = set()
    for mesh in j.get("meshes", []):
        for p in mesh["primitives"]:
            at = p["attributes"]
            if p.get("material") not in todo or "NORMAL" not in at:
                continue
            if "TEXCOORD_0" not in at or at["TEXCOORD_0"] in keep:  # no UVs (one texel, a flat colour again) or shared ones
                _add_uv(j, binb, at)
            if at["TEXCOORD_0"] in done:
                continue
            done.add(at["TEXCOORD_0"])
            pa, pb, ps = _acc(j, at["POSITION"], 3)
            _, nb, ns = _acc(j, at["NORMAL"], 3)
            _, tb, ts = _acc(j, at["TEXCOORD_0"], 2)
            for v in range(pa["count"]):
                x, y, z = struct.unpack_from("<3f", binb, pb + v * ps)
                nx, ny, nz = (abs(c) for c in struct.unpack_from("<3f", binb, nb + v * ns))
                if ny >= nx and ny >= nz:
                    u, w = x, z
                elif nx >= nz:
                    u, w = z, y
                else:
                    u, w = x, y
                struct.pack_into("<2f", binb, tb + v * ts, u / TILE_M, w / TILE_M)
    j["buffers"][0]["byteLength"] = len(binb)
    _write(path, j, binb)
    return len(todo | regrid)


def main(args):
    n = files = 0
    for a in args:
        p = Path(a)
        for g in ([p] if p.is_file() else sorted(p.rglob("*.glb"))):
            k = texture_glb(g)
            files += bool(k)
            n += k
    print(f"texture_flat: {n} materials textured in {files} glbs")


if __name__ == "__main__":
    main(sys.argv[1:])
