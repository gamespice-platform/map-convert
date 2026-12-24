"""Source textures: a vtf as RGBA pixels and a PNG, and the `$basetexture` of a vmt.

Reads the largest mip no bigger than `max_side` of the first frame, in the formats maps pack
(DXT1, DXT3, DXT5, BGRA8888, BGRX8888, RGBA8888, ARGB8888, BGR888, RGB888, BGR565, BGRA4444, BGRA5551, I8,
IA88). A format it does not know raises `TextureError`; the caller keeps the material's average colour
instead. Standard library only, except `read_bytes`, which uses numpy when it is there (full-size textures
take seconds each without it).
"""

import re
import struct
import zlib


class TextureError(ValueError):
    pass


# format id: (name, bytes per pixel, or block bytes for DXT)
FORMATS = {0: ("RGBA8888", 4), 2: ("RGB888", 3), 3: ("BGR888", 3), 12: ("BGRA8888", 4), 13: ("DXT1", 8),
           14: ("DXT3", 16), 15: ("DXT5", 16), 5: ("I8", 1), 6: ("IA88", 2), 1: ("ABGR8888", 4),
           9: ("RGB888", 3), 10: ("BGR888", 3), 11: ("ARGB8888", 4), 16: ("BGRX8888", 4), 17: ("BGR565", 2),
           19: ("BGRA4444", 2), 20: ("DXT1", 8), 21: ("BGRA5551", 2)}


def _size(fmt, w, h):
    name, b = FORMATS[fmt]
    if name.startswith("DXT"):
        return ((w + 3) // 4) * ((h + 3) // 4) * b
    return w * h * b


def _565(c):
    return ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)


def _colour_block(d, o, opaque_only):
    c0, c1, bits = struct.unpack_from("<HHI", d, o)
    a, b = _565(c0), _565(c1)
    if c0 > c1 or not opaque_only:
        pal = [a + (255,), b + (255,),
               tuple((2 * x + y) // 3 for x, y in zip(a, b)) + (255,),
               tuple((x + 2 * y) // 3 for x, y in zip(a, b)) + (255,)]
    else:
        pal = [a + (255,), b + (255,), tuple((x + y) // 2 for x, y in zip(a, b)) + (255,), (0, 0, 0, 0)]
    return [pal[bits >> (2 * i) & 3] for i in range(16)]


def _alpha_block(d, o):
    a0, a1 = d[o], d[o + 1]
    bits = int.from_bytes(d[o + 2:o + 8], "little")
    if a0 > a1:
        pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    else:
        pal = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
    return [pal[bits >> (3 * i) & 7] for i in range(16)]


def decode(fmt, w, h, d):
    """[(r, g, b, a)] row by row."""
    name = FORMATS[fmt][0]
    px = [None] * (w * h)
    if name.startswith("DXT"):
        bw, step = (w + 3) // 4, FORMATS[fmt][1]
        for by in range((h + 3) // 4):
            for bx in range(bw):
                o = (by * bw + bx) * step
                if name == "DXT1":
                    cols = _colour_block(d, o, True)
                elif name == "DXT3":
                    cols = _colour_block(d, o + 8, False)
                    al = int.from_bytes(d[o:o + 8], "little")
                    cols = [c[:3] + ((al >> (4 * i) & 15) * 17,) for i, c in enumerate(cols)]
                else:
                    cols = _colour_block(d, o + 8, False)
                    al = _alpha_block(d, o)
                    cols = [c[:3] + (al[i],) for i, c in enumerate(cols)]
                for i, c in enumerate(cols):
                    x, y = bx * 4 + i % 4, by * 4 + i // 4
                    if x < w and y < h:
                        px[y * w + x] = c
        return px
    n = FORMATS[fmt][1]
    for i in range(w * h):
        p = d[i * n:(i + 1) * n]
        px[i] = {"RGBA8888": lambda: tuple(p), "RGB888": lambda: tuple(p) + (255,), "BGR888": lambda: (p[2], p[1], p[0], 255),
                 "BGRA8888": lambda: (p[2], p[1], p[0], p[3]), "ABGR8888": lambda: (p[3], p[2], p[1], p[0]),
                 "I8": lambda: (p[0], p[0], p[0], 255), "IA88": lambda: (p[0], p[0], p[0], p[1]),
                 "ARGB8888": lambda: (p[1], p[2], p[3], p[0]), "BGRX8888": lambda: (p[2], p[1], p[0], 255),
                 "BGR565": lambda: _565(p[0] | p[1] << 8) + (255,),
                 "BGRA4444": lambda: ((p[1] & 15) * 17, (p[0] >> 4) * 17, (p[0] & 15) * 17, (p[1] >> 4) * 17),
                 "BGRA5551": lambda: _5551(p[0] | p[1] << 8)}[name]()
    return px


def _5551(v):
    return ((v >> 10 & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v & 31) * 255 // 31, 255 if v >> 15 else 0)


def _decode_np(np, fmt, w, h, d):
    """`decode` as RGBA bytes with numpy: DXT and the byte-per-channel formats; None for the rest."""
    name, n = FORMATS[fmt]
    if not name.startswith("DXT"):
        order = {"RGBA8888": (0, 1, 2, 3), "RGB888": (0, 1, 2, None), "BGR888": (2, 1, 0, None), "BGRA8888": (2, 1, 0, 3),
                 "ABGR8888": (3, 2, 1, 0), "ARGB8888": (1, 2, 3, 0), "BGRX8888": (2, 1, 0, None), "I8": (0, 0, 0, None),
                 "IA88": (0, 0, 0, 1)}.get(name)
        if order is None:
            return None
        src = np.frombuffer(d, np.uint8, w * h * n).reshape(-1, n)
        out = np.full((w * h, 4), 255, np.uint8)
        for i, c in enumerate(order):
            if c is not None:
                out[:, i] = src[:, c]
        return out.tobytes()
    bw, bh = (w + 3) // 4, (h + 3) // 4
    blocks = np.frombuffer(d, np.uint8, bw * bh * n).reshape(-1, n)
    col = blocks[:, n - 8:]
    ends = col[:, :4].copy().view("<u2").astype(np.int32)
    rgb = np.stack([(ends >> 11 & 31) * 255 // 31, (ends >> 5 & 63) * 255 // 63, (ends & 31) * 255 // 31], -1)
    a, b = rgb[:, 0], rgb[:, 1]
    pal = np.full((len(blocks), 4, 4), 255, np.int32)
    pal[:, 0, :3], pal[:, 1, :3], pal[:, 2, :3], pal[:, 3, :3] = a, b, (2 * a + b) // 3, (a + 2 * b) // 3
    if name == "DXT1":
        three = ends[:, 0] <= ends[:, 1]
        pal[three, 2, :3] = (a[three] + b[three]) // 2
        pal[three, 3] = 0
    shift = np.arange(16)
    bits = col[:, 4:8].copy().view("<u4").astype(np.int64)
    px = np.take_along_axis(pal, (bits >> (2 * shift) & 3)[:, :, None], 1).astype(np.uint8)
    if name == "DXT3":
        px[:, :, 3] = (blocks[:, :8].copy().view("<u8") >> (4 * shift).astype(np.uint64) & np.uint64(15)).astype(np.uint8) * 17
    elif name == "DXT5":
        a0, a1 = blocks[:, 0].astype(np.int32), blocks[:, 1].astype(np.int32)
        ap = np.zeros((len(blocks), 8), np.int32)
        ap[:, 0], ap[:, 1] = a0, a1
        eight = a0 > a1
        for i in range(1, 7):
            ap[:, i + 1] = ((7 - i) * a0 + i * a1) // 7
        for i in range(1, 5):
            ap[~eight, i + 1] = (((5 - i) * a0 + i * a1) // 5)[~eight]
        ap[~eight, 6], ap[~eight, 7] = 0, 255
        ab = np.zeros((len(blocks), 8), np.uint8)
        ab[:, :6] = blocks[:, 2:8]
        idx = (ab.view("<u8") >> (3 * shift).astype(np.uint64) & np.uint64(7)).astype(np.int64)
        px[:, :, 3] = np.take_along_axis(ap, idx, 1)
    img = px.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return img[:h, :w].tobytes()


def read_bytes(data, max_side=512):
    """`read` with the pixels as RGBA bytes: (width, height, bytes)."""
    w, h, fmt, raw = _mip(data, max_side)
    try:
        import numpy as np
    except ImportError:
        np = None
    out = _decode_np(np, fmt, w, h, raw) if np is not None and len(raw) == _size(fmt, w, h) else None
    if out is None:
        out = bytes(v for c in decode(fmt, w, h, raw) for v in c)
    return w, h, out


def png_bytes(w, h, rgba, alpha=True):
    """A PNG of RGBA bytes; `alpha=False` drops the alpha channel (an opaque material keeps a shine mask there)."""
    if not alpha:
        rgb = bytearray(w * h * 3)
        for c in range(3):
            rgb[c::3] = rgba[c::4]
        rgba = bytes(rgb)
    n = 4 if alpha else 3
    raw = b"".join(b"\0" + rgba[y * w * n:(y + 1) * w * n] for y in range(h))
    return _png(w, h, 6 if alpha else 2, raw, 4)


def read(data, max_side=512):
    """(width, height, [(r, g, b, a)]) of the largest mip that fits `max_side` (0 or None: the full-size mip)."""
    w, h, fmt, raw = _mip(data, max_side)
    return w, h, decode(fmt, w, h, raw)


def _mip(data, max_side):
    """(width, height, format id, bytes) of the mip `read` picks."""
    if len(data) < 64 or data[:4] != b"VTF\0":
        raise TextureError("not a vtf")
    major, minor, hsize, w, h, flags, frames = struct.unpack_from("<IIIHHIH", data, 4)
    fmt = struct.unpack_from("<i", data, 52)[0]
    mips = data[56]
    low_fmt, lw, lh = struct.unpack_from("<iBB", data, 57)
    if fmt not in FORMATS:
        raise TextureError("vtf format %d" % fmt)
    faces = 6 if flags & 0x4000 else 1
    off = hsize
    if lw and lh and low_fmt in FORMATS:
        off += _size(low_fmt, lw, lh)
    elif lw and lh:
        raise TextureError("thumbnail format %d" % low_fmt)
    # mips are stored smallest first; each holds every frame (and face) of that size
    sizes = []
    for m in range(mips):
        mw, mh = max(1, w >> m), max(1, h >> m)
        sizes.append((mw, mh, _size(fmt, mw, mh) * frames * faces))
    pos = {}
    for m in range(mips - 1, -1, -1):
        pos[m] = off
        off += sizes[m][2]
    pick = 0 if not max_side else next((m for m in range(mips) if max(sizes[m][0], sizes[m][1]) <= max_side), mips - 1)
    mw, mh, _ = sizes[pick]
    return mw, mh, fmt, data[pos[pick]:pos[pick] + _size(fmt, mw, mh)]


def average(px):
    """Mean (r, g, b) over opaque-ish pixels, 0 to 1."""
    n = [c for c in px if c[3] > 32] or px
    return tuple(round(sum(c[k] for c in n) / len(n) / 255, 3) for k in range(3))


UNIFORM_STEP, UNIFORM_SHARE = 8, 0.01    # 8 bit levels off the mean, and the share of pixels allowed past it


def uniform(px):
    """True when a texture is one colour: nearly every pixel is within a few levels of the mean, so it has no
    surface a photo set could stand in for. A low-contrast wall (concrete, plaster) is not."""
    if not px:
        return False
    mean = [sum(c[k] for c in px) / len(px) for k in range(3)]
    far = sum(1 for c in px if any(abs(c[k] - mean[k]) > UNIFORM_STEP for k in range(3)))
    return far <= UNIFORM_SHARE * len(px)


def png(w, h, px):
    raw = b"".join(b"\0" + bytes(v for c in px[y * w:(y + 1) * w] for v in c) for y in range(h))
    return _png(w, h, 6, raw, 6)


def _png(w, h, colour_type, raw, level):
    def chunk(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, colour_type, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, level)) + chunk(b"IEND", b""))


def vmt_keys(text):
    """Lower-case key to value of the first block of a vmt, quotes removed: enough for `$basetexture`,
    `$translucent`, `$alphatest`, `$color`, `$model`."""
    out = {}
    for line in text.splitlines():
        line = re.sub(r"//.*$", "", line) if line.count('"') % 2 == 0 and not re.search(r'"[^"]*//[^"]*"', line) else line
        m = re.match(r'\s*"?(\$?[A-Za-z0-9_]+)"?\s+"([^"]*)"\s*$', line) or re.match(r'\s*"?(\$?[A-Za-z0-9_]+)"?\s+([^"\s]+)\s*$', line)
        if m:
            out.setdefault(m.group(1).lower(), m.group(2).strip())
    return out


def base_texture(vmt_text):
    """The vtf path inside `materials/` a vmt draws, or None."""
    t = vmt_keys(vmt_text).get("$basetexture")
    return t.replace("\\", "/").lower().strip("/") if t else None
