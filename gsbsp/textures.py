"""Generated stand-in textures: a deterministic tileable noise image in the original's average
colour, for a surface no free photographic set fits (carpet, glass, water, snow, an unmapped name).
Pure standard library; the PNG is written with `zlib`. Same inputs, same bytes."""

import os
import random
import struct
import zlib


def _png(w, h, rgb_rows):
    raw = b"".join(b"\x00" + bytes(row) for row in rgb_rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


EVEN_GRAIN = 0.02    # a texture that is one colour: just enough tooth to read as a surface


def generate(generic, colour, size=128, grain=0.12):
    """PNG bytes: `colour` (r, g, b in 0..1) with tileable value noise of `grain` amplitude.
    The noise lattice wraps, so the image tiles without a seam."""
    colour = [min(1.0, max(0.0, float(c))) for c in (colour or (0.5, 0.5, 0.5))[:3]]
    if generic == "devgrid":
        return dev_grid(colour)
    blotch, speck = 2.0, 0.5
    if generic == "devsand":    # fine speckle with faint blotches, fading as the original gets paler
        grain, blotch, speck = 0.04 + 0.16 * (1.0 - sum(colour) / 3), 0.5, 1.4
    rng = random.Random("%s:%s" % (generic, ",".join("%.3f" % c for c in colour)))
    cells = 8
    lattice = [[rng.random() for _ in range(cells)] for _ in range(cells)]
    fine = [[rng.random() for _ in range(size)] for _ in range(size)]
    rows = []
    for y in range(size):
        fy = y * cells / size
        y0, ty = int(fy), fy - int(fy)
        row = []
        for x in range(size):
            fx = x * cells / size
            x0, tx = int(fx), fx - int(fx)
            a = lattice[y0 % cells][x0 % cells]
            b = lattice[y0 % cells][(x0 + 1) % cells]
            c = lattice[(y0 + 1) % cells][x0 % cells]
            d = lattice[(y0 + 1) % cells][(x0 + 1) % cells]
            v = (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty
            n = (v - 0.5) * blotch * grain + (fine[y][x] - 0.5) * grain * speck
            row += [min(255, max(0, round((ch + n) * 255))) for ch in colour]
        rows.append(row)
    return _png(size, size, rows)


def dev_grid(colour, size=256):
    """PNG bytes of the developer grid: `colour` with a lighter line round each half (the squares a player measures
    by) and a faint one every eighth. A near-black colour is lifted so the surface stays readable."""
    base = [max(0.2, c) for c in colour]
    major = [c + (1.0 - c) * 0.45 for c in base]
    minor = [c + (1.0 - c) * 0.12 for c in base]
    half, eighth = size // 2, size // 8

    def pixel(x, y):
        if x % half < 3 or y % half < 3:
            return major
        return minor if x % eighth == 0 or y % eighth == 0 else base
    return _png(size, size, [[round(c * 255) for x in range(size) for c in pixel(x, y)] for y in range(size)])


def write(path, generic, colour, size=128, grain=None):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(generate(generic, colour, size, 0.12 if grain is None else grain))
