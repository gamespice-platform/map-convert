"""Give flat-colour GLB materials a grime texture and box-projected UVs, in place.

    python3 -P tools/models/texture_flat.py <model store or .glb> [...]

A library prop built from plain Principled colours renders as a flat block (map roam flags
flat-colour-prop) and its default scaled-primitive UVs stretch any texture (stretched-uv).
For every material of a glb with no baseColorTexture this embeds a small tileable noise PNG
(the factor stays as the tint) and rewrites TEXCOORD_0 of each primitive using that material by
projecting positions along the dominant normal axis at TILE_M metres per repeat. Idempotent:
a glb whose materials are all textured is left untouched.
"""
import json, struct, sys, zlib
from pathlib import Path

TILE_M = 0.5
SIZE = 64


def _png(size, seed):
    """A grayscale grime image (mean ~0.75, panel seams every half tile) as PNG bytes; wrapped value noise from a small lcg."""
    s = (seed * 2654435761 + 12345) & 0xFFFFFFFF
    cells = 8
    grid = []
    for _ in range(cells * cells):
        s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
        grid.append((s >> 16) / 65535.0)

    def g(a, b):
        return grid[(b % cells) * cells + (a % cells)]
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            gx, gy = x * cells / size, y * cells / size
            x0, y0 = int(gx), int(gy)
            fx, fy = gx - x0, gy - y0
            top = g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx
            bot = g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx
            n = top * (1 - fy) + bot * fy
            s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
            grain = ((s >> 16) / 65535.0 - 0.5) * 0.12
            v = 0.55 + 0.45 * n + grain
            if x % 32 < 2 or y % 32 < 2:  # panel seams: read as built, not as one flat colour
                v *= 0.6
            row.append(max(0, min(255, int(v * 255))))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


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


def texture_glb(path, png=None):
    """Texture one glb in place (with `png`, else the seamed grime). Returns the materials textured (0 = untouched)."""
    j, binb = _read(path)
    mats = j.get("materials", [])
    todo = {i for i, m in enumerate(mats) if "baseColorTexture" not in m.get("pbrMetallicRoughness", {})}
    if not todo:
        return 0
    start = len(binb)
    png = png or _png(SIZE, len(mats))
    binb += png
    j.setdefault("bufferViews", []).append({"buffer": 0, "byteOffset": start, "byteLength": len(png)})
    j.setdefault("images", []).append({"bufferView": len(j["bufferViews"]) - 1, "mimeType": "image/png"})
    j.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
    j.setdefault("textures", []).append({"sampler": len(j["samplers"]) - 1, "source": len(j["images"]) - 1})
    tex = len(j["textures"]) - 1
    for i in todo:
        mats[i].setdefault("pbrMetallicRoughness", {})["baseColorTexture"] = {"index": tex}
    done = set()
    for mesh in j.get("meshes", []):
        for p in mesh["primitives"]:
            at = p["attributes"]
            if p.get("material") not in todo or "NORMAL" not in at:
                continue
            if "TEXCOORD_0" not in at:  # exported without UVs: the texture would be one texel, a flat colour again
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
    return len(todo)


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
