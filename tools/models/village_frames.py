"""Hand-modelled doors, arches, shuttered windows, chimneys, posts, broken walls, log pile, wire railing and parasol table for the European village maps: the free libraries
have only open door frames and boarded windows, so solid doors read as holes and every shutter had one colour. Blender, headless:

    blender -b --factory-startup --python tools/models/village_frames.py -- <library models dir> [id ...]

Writes `<dir>/own/<id>/<id>.glb` and `model.json` (CC0, Gamespice); re-run `~/art-library/tools/index_models.py` after. Z up in
Blender, front toward -Y (glTF +Z), origin at the bottom centre. Every size is the original's measured box in metres.
"""
import json
import math
import os
import random
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

URL = "https://github.com/gamespice-platform/map"
# name: (sRGB, roughness, metal). `wood_*` gets grain from texture_flat.py, `*glass*` stays plain.
PAINT = {
    "stone_pale": ((186, 172, 140), 0.95, 0), "stone_pale2": ((168, 154, 124), 0.95, 0),
    "stone_grey": ((136, 136, 134), 0.95, 0), "stone_grey2": ((118, 119, 119), 0.95, 0),
    "stone_dark": ((112, 106, 96), 0.95, 0), "stone_dark2": ((98, 93, 85), 0.95, 0),
    "wood_dark": ((62, 52, 48), 0.8, 0), "wood_dark2": ((48, 40, 37), 0.8, 0),
    "wood_brown": ((92, 66, 48), 0.8, 0), "wood_brown2": ((74, 52, 38), 0.8, 0),
    "wood_orange": ((128, 78, 46), 0.75, 0), "wood_orange2": ((104, 62, 36), 0.75, 0),
    "wood_green": ((58, 84, 66), 0.8, 0), "wood_green2": ((46, 68, 53), 0.8, 0),
    "wood_blue": ((74, 84, 96), 0.8, 0), "wood_blue2": ((60, 68, 80), 0.8, 0),
    "wood_white": ((206, 204, 196), 0.75, 0), "wood_white2": ((178, 176, 168), 0.75, 0),
    "wood_plank": ((86, 72, 56), 0.85, 0), "wood_plank2": ((70, 58, 45), 0.85, 0),
    "metal_teal": ((58, 78, 80), 0.6, 0.3), "metal_teal2": ((46, 62, 64), 0.6, 0.3),
    "iron": ((44, 44, 46), 0.6, 0.6), "glass_dark": ((40, 46, 52), 0.25, 0), "cloth_cream": ((208, 188, 142), 0.95, 0),
    "brick": ((92, 66, 58), 0.95, 0), "brick2": ((74, 56, 51), 0.95, 0), "brick3": ((84, 76, 70), 0.95, 0),
    "mortar": ((62, 56, 52), 0.95, 0), "clay_pot": ((112, 74, 60), 0.9, 0), "soot": ((20, 19, 18), 1.0, 0),
    "plaster_grey": ((126, 130, 131), 0.95, 0), "plaster_grey2": ((110, 114, 115), 0.95, 0),
    "wood_bark": ((104, 98, 94), 0.95, 0), "wood_bark2": ((80, 72, 66), 0.95, 0),
    "wood_cut": ((168, 124, 80), 0.9, 0), "wood_cut2": ((142, 98, 60), 0.9, 0),
}


def paint(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    rgb, rough, metal = PAINT[name]
    return mk.mat(name, [(c / 255.0 / 12.92) if c <= 10 else ((c / 255.0 + 0.055) / 1.055) ** 2.4 for c in rgb], rough, metal)


def prism(parts, outline, y0, y1, m):
    """A closed outline of (x, z) points, seen from the front, extruded from y0 (front) to y1."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))
    pts = outline if area > 0 else outline[::-1]
    n = len(pts)
    vs = [(x, y0, z) for x, z in pts] + [(x, y1, z) for x, z in pts]
    fs = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    me = bpy.data.meshes.new("prism")
    me.from_pydata(vs, [], fs)
    me.materials.append(paint(m))
    o = bpy.data.objects.new("prism", me)
    bpy.context.collection.objects.link(o)
    parts.append(o)


def block(parts, x0, x1, y0, y1, z0, z1, m):
    mk.box(parts, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), paint(m))


def curve(half, spring, rise, n=16):
    """The arch line from right to left; a flat lintel when `rise` is 0."""
    if rise <= 0:
        return [(half, spring), (-half, spring)]
    return [(half * math.cos(math.pi * i / n), spring + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]


def surround(parts, w, h, y0, y1, side, rise, tone, key=False, blocks=True, sill=0.0, top=None):
    """Jambs and an arch or lintel filling w x h; returns the opening's (half width, spring height)."""
    top = side if top is None else top
    half, spring = w / 2 - side, h - top - rise
    tones = (tone, tone + "2")
    courses = max(1, round((spring - sill) / 0.3)) if blocks else 1
    step = (spring - sill) / courses
    for s in (-1, 1):
        for i in range(courses):
            a, b = sorted((s * half, s * w / 2))
            block(parts, a, b, y0, y1, sill + i * step, sill + (i + 1) * step, tones[i % 2])
    n = 9 if rise > 0 else 5
    if rise > 0:
        ring = lambda r, u, t: (r * math.cos(t), spring + u * math.sin(t))  # noqa: E731
        for i in range(n):
            ts = [math.pi * (i + k / 3) / n for k in range(4)]
            prism(parts, [ring(half, rise, t) for t in ts] + [ring(w / 2, rise + top, t) for t in ts[::-1]], y0, y1, tones[(i if blocks else 0) % 2])
    elif blocks:
        for i in range(n):
            block(parts, -w / 2 + i * w / n, -w / 2 + (i + 1) * w / n, y0, y1, spring, h, tones[i % 2])
    else:
        block(parts, -w / 2, w / 2, y0, y1, spring, h, tone)
    if key:
        z = spring + rise
        prism(parts, [(-0.07, z - 0.03), (0.07, z - 0.03), (0.11, h), (-0.11, h)], y0 - 0.012, y1 - 0.002, tones[1])
    if sill:
        block(parts, -w / 2, w / 2, y0, y1, 0, sill, tones[1])
    return half, spring


def pane(parts, half, z0, spring, rise, y0, y1, m):
    prism(parts, [(-half, z0), (half, z0)] + curve(half, spring, rise), y0, y1, m)


def panels(parts, x0, x1, z0, z1, rows, cols, y, m, out=0.012):
    """Raised fields on a leaf whose face is at y."""
    gx, gz = 0.09, 0.09
    cw, total = (x1 - x0 - gx * (cols + 1)) / cols, sum(rows)
    z, room = z0 + gz, z1 - z0 - gz * (len(rows) + 1)
    for r in rows:
        rh = room * r / total
        for c in range(cols):
            a = x0 + gx + c * (cw + gx)
            block(parts, a, a + cw, y - out, y + 0.004, z, z + rh, m)
        z += rh + gz


def louvres(parts, x0, x1, z0, z1, y0, y1, tone, frame=0.05):
    """One shutter leaf: stiles, rails and slats, seen the same from both sides."""
    dark = tone + "2"
    block(parts, x0, x0 + frame, y0, y1, z0, z1, tone)
    block(parts, x1 - frame, x1, y0, y1, z0, z1, tone)
    mid = (z0 + z1) / 2
    for z in (z0, mid - frame / 2, z1 - frame):
        block(parts, x0 + frame, x1 - frame, y0, y1, z, z + frame, tone)
    t = (y1 - y0) * 0.3
    block(parts, x0 + frame, x1 - frame, (y0 + y1) / 2 - t / 4, (y0 + y1) / 2 + t / 4, z0 + frame, z1 - frame, dark)
    for lo, hi in ((z0 + frame, mid - frame / 2), (mid + frame / 2, z1 - frame)):
        n = max(3, round((hi - lo) / 0.06))
        for i in range(n):
            z = lo + (i + 0.5) * (hi - lo) / n
            mk.box(parts, ((x0 + x1) / 2, (y0 + y1) / 2, z), (x1 - x0 - 2 * frame, (y1 - y0) * 0.8, 0.012), paint(tone), (0.6, 0, 0))


def casement(parts, half, z0, spring, rise, y, tone, bars=3):
    """A two-leaf window: dark glass, a frame, a centre post and glazing bars, its face at y."""
    pane(parts, half, z0, spring, rise, y + 0.012, y + 0.022, "glass_dark")
    top = spring + rise
    for x0, x1 in ((-half, -half + 0.05), (half - 0.05, half)):
        block(parts, x0, x1, y, y + 0.03, z0, spring, tone)
    block(parts, -0.035, 0.035, y - 0.005, y + 0.028, z0 + 0.002, top - 0.01, tone)
    block(parts, -half + 0.05, half - 0.05, y, y + 0.03, z0, z0 + 0.06, tone)
    line = curve(half, spring, rise)
    if rise > 0:
        inner = curve(half - 0.05, spring, rise - 0.05)
        prism(parts, line + inner[::-1], y, y + 0.03, tone)
    else:
        block(parts, -half + 0.05, half - 0.05, y, y + 0.03, spring - 0.05, spring, tone)
    for i in range(1, bars + 1):
        z = z0 + (spring - z0) * i / (bars + (1 if rise <= 0 else 0))
        block(parts, -half, half, y + 0.004, y + 0.026, z - 0.014, z + 0.014, tone)


def door(w, h, d, side, rise, stone, wood, rows=(1, 1.6), cols=2, key=False, blocks=True, glazed=False, top=None, handle=True):
    parts = mk.fresh()
    y0, y1 = -d / 2 + (0.012 if key else 0), d / 2
    half, spring = surround(parts, w, h, y0, y1, side, rise, stone, key, blocks, top=top)
    face = -d / 2 + d * 0.45
    pane(parts, half, 0, spring, rise, face, d / 2, wood)
    if glazed:
        low = 0.62
        panels(parts, -half, half, 0, low, (1,), 1, face, wood + "2")
        block(parts, -half + 0.12, half - 0.12, face - 0.006, face + 0.01, low, spring - 0.03, "glass_dark")
        for i in range(1, 3):
            x = -half + 0.12 + (2 * half - 0.24) * i / 3
            block(parts, x - 0.012, x + 0.012, face - 0.014, face, low, spring - 0.03, wood)
        for i in range(1, 4):
            z = low + (spring - 0.03 - low) * i / 4
            block(parts, -half + 0.12, half - 0.12, face - 0.014, face, z - 0.012, z + 0.012, wood)
    else:
        panels(parts, -half, half, 0, spring, rows, cols, face, wood + "2")
    if handle:
        block(parts, half - 0.075, half - 0.05, face - 0.03, face, 0.92, 1.12, "iron")
    return parts


def archway(w, h, d, side, rise, stone, blocks=True, top=None, foot=0.0):
    parts = mk.fresh()
    lip = 0.01 if foot else 0
    surround(parts, w - 2 * lip, h, -d / 2 + lip, d / 2 - lip, side, rise, stone, False, blocks, top=top)
    if foot:
        for s in (-1, 1):
            a, b = sorted((s * (w / 2 - side - 0.02), s * w / 2))
            block(parts, a, b, -d / 2, d / 2, 0, foot, stone + "2")
    return parts


def stepped_arch():
    """entarch1: rusticated stone around a double door under a fanlight, drawn from both sides."""
    parts = mk.fresh()
    w, h, d = 1.791, 3.238, 0.381
    surround(parts, w - 0.012, h - 0.12, -d / 2 + 0.006, d / 2 - 0.006, 0.354, 0.52, "stone_grey", False, True, top=0.354)
    block(parts, -0.17, 0.17, -d / 2, d / 2, h - 0.5, h, "stone_grey2")
    half, spring = w / 2 - 0.36, h - 0.12 - 0.36 - 0.52
    for s in (-1, 1):
        a, b = sorted((s * (half - 0.03), s * w / 2))
        block(parts, a, b, -d / 2, d / 2, spring - 0.12, spring, "stone_grey2")
    pane(parts, half, spring - 0.06, spring, 0.52, -0.02, 0.02, "glass_dark")
    block(parts, -half + 0.001, half - 0.001, -0.045, 0.045, spring - 0.1, spring, "wood_orange2")
    for a, b in ((-half, -0.006), (0.006, half)):
        block(parts, a, b, -0.03, 0.03, 0, spring - 0.1, "wood_orange")
        panels(parts, a, b, 0, spring - 0.1, (1, 1.8), 1, -0.03, "wood_orange2")
        panels(parts, a, b, 0, spring - 0.1, (1, 1.8), 1, 0.038, "wood_orange2")
    return parts


def church_doorway():
    """anzio_church_doorway: a deep stone frame with a crest, one leaf shut and one gone. The frame stands at the back of the box."""
    parts = mk.fresh()
    w, h, d = 2.827, 2.587, 1.014
    y1, y0 = d / 2, d / 2 - 0.56
    for s in (-1, 1):
        a, b = sorted((s * 0.98, s * 1.36))
        for i in range(5):
            block(parts, a, b, y0, y1, i * 0.36, (i + 1) * 0.36, "stone_grey" if i % 2 else "stone_grey2")
    block(parts, -1.36, 1.36, y0, y1, 1.8, 2.12, "stone_grey")
    block(parts, -w / 2, w / 2, y0 - 0.03, y1, 2.12, 2.24, "stone_grey2")
    prism(parts, [(-0.42, 2.24), (0.42, 2.24)] + curve(0.42, 2.24, h - 2.24), y0 + 0.08, y1 - 0.08, "stone_grey")
    y = y0 + 0.3
    block(parts, 0.0, 0.98, y, y + 0.06, 0, 1.8, "wood_orange")
    panels(parts, 0.0, 0.98, 0, 1.8, (1, 1.4), 2, y, "wood_orange2")
    block(parts, -0.98, -0.92, y0 - 0.45, y, 0, 1.8, "wood_orange2")
    return parts


def plank_door():
    """dod_door2: a ledged plank door with a pull on both sides."""
    parts = mk.fresh()
    w, h, d = 0.991, 2.057, 0.247
    n = 6
    for i in range(n):
        block(parts, -w / 2 + i * w / n + 0.004, -w / 2 + (i + 1) * w / n - 0.004, -0.022, 0.022, 0, h, "wood_plank" if i % 2 else "wood_plank2")
    block(parts, -w / 2 + 0.01, w / 2 - 0.01, -0.014, 0.014, 0.01, h - 0.01, "wood_plank2")
    for z in (0.25, 1.02, 1.8):
        block(parts, -w / 2 + 0.02, w / 2 - 0.02, -0.04, 0.04, z - 0.06, z + 0.06, "wood_plank2")
    x = -w / 2 + 0.08
    for s in (-1, 1):
        a, b = sorted((s * 0.04, s * d / 2))
        for z in (0.93, 1.13):
            block(parts, x - 0.012, x + 0.012, a, b, z - 0.012, z + 0.012, "iron")
        a, b = sorted((s * (d / 2 - 0.022), s * d / 2))
        block(parts, x - 0.012, x + 0.012, a, b, 0.918, 1.142, "iron")
    return parts


def shuttered(w, h, d, side, rise, stone, wood, blocks=True, sill=0.07, key=False, top=None):
    """A window whose two shutters are shut."""
    parts = mk.fresh()
    y0 = -d / 2 + (0.012 if key else 0)
    half, spring = surround(parts, w, h, y0, d / 2, side, rise, stone, key, blocks, sill, top)
    y = -d / 2 + d * 0.3
    if rise > 0:
        pane(parts, half, spring - 0.02, spring, rise, y, d / 2, wood)
    for a, b in ((-half, -0.004), (0.004, half)):
        louvres(parts, a, b, sill, spring, y, d / 2, wood)
    return parts


def open_shutters(w, h, d, frame_w, side, rise, stone, wood, sash="wood_white", sill=0.07, key=False, blocks=True, bars=3):
    """A casement between shutters folded back flat on the wall; `wood` None leaves them off."""
    parts = mk.fresh()
    y0 = -d / 2 + (0.02 if wood else 0.012)
    half, spring = surround(parts, frame_w, h, y0, d / 2, side, rise, stone, key, blocks, sill)
    casement(parts, half, sill, spring, rise, d / 2 - 0.035, sash, bars)
    if wood:
        leaf = min(half, (w - 2 * half) / 2)
        for s in (-1, 1):
            a, b = sorted((s * (w / 2 - leaf), s * w / 2))
            louvres(parts, a, b, sill, spring, -d / 2, -d / 2 + 0.03, wood)
    return parts


def ajar(w, h, d, wood="wood_green"):
    """wndx1open, wndx2open: a dark lattice in a stone frame, both shutters standing out from it."""
    parts = mk.fresh()
    y0 = d / 2 - 0.05
    half, spring = surround(parts, w - 0.03, h, y0, d / 2, 0.06, 0, "stone_pale", False, False, 0.05)
    casement(parts, half, 0.05, spring, 0, d / 2 - 0.035, "wood_blue", 4)
    for s in (-1, 1):
        a, b = sorted((s * (w / 2 - 0.03), s * w / 2))
        block(parts, a, b, -d / 2, y0, 0.05, spring, wood)
        for i in range(1, 9):
            z = 0.05 + (spring - 0.05) * i / 9
            block(parts, a - 0.004 if s > 0 else a + 0.002, b - 0.002 if s > 0 else b + 0.004, -d / 2 + 0.03, y0 - 0.02, z - 0.008, z + 0.008, wood + "2")
    return parts


def church_window():
    """ava_church_small_window: a deep dark stone frame, a low arch and iron bars."""
    parts = mk.fresh()
    w, h, d = 1.052, 1.172, 0.198
    half, spring = surround(parts, w, h, -d / 2, d / 2, 0.17, 0.16, "stone_dark", False, True, 0.14)
    pane(parts, half, 0.14, spring, 0.16, d / 2 - 0.03, d / 2 - 0.01, "glass_dark")
    for i in range(1, 4):
        x = -half + 2 * half * i / 4
        block(parts, x - 0.012, x + 0.012, 0.0, 0.024, 0.14, spring + 0.08, "iron")
    for z in (0.42, 0.72):
        block(parts, -half, half, 0.0, 0.024, z - 0.012, z + 0.012, "iron")
    return parts


def wire_rail(w, bays):
    """railing04*: iron posts with crossed wires and a thin top wire."""
    parts = mk.fresh()
    h, d = 0.780, 0.118
    pitch = (w - d) / bays
    xs = [-w / 2 + d / 2 + i * pitch for i in range(bays + 1)]
    for x in xs:
        block(parts, x - 0.03, x + 0.03, -0.03, 0.03, 0, h - 0.02, "iron")
        block(parts, x - d / 2, x + d / 2, -d / 2, d / 2, 0, 0.025, "iron")
        block(parts, x - 0.04, x + 0.04, -0.04, 0.04, h - 0.03, h, "iron")
    for a, b in zip(xs, xs[1:]):
        mk.beam(parts, (a, 0, 0.1), (b, 0, h - 0.08), 0.014, paint("iron"))
        mk.beam(parts, (a, 0, h - 0.08), (b, 0, 0.1), 0.014, paint("iron"))
    return parts


def parasol_table():
    """patio_table2: a round iron table under a cream parasol (hexagonal, 1.62 x 1.88 m)."""
    parts = mk.fresh()
    w, dd, h = 1.883, 1.618, 2.219
    mk.cyl(parts, (0, 0, 0.72), 0.45, 0.03, paint("iron"), 20)
    mk.cyl(parts, (0, 0, h / 2), 0.022, h, paint("iron"), 8)
    mk.cyl(parts, (0, 0, 0.03), 0.26, 0.06, paint("iron"), 16)
    for i in range(4):
        t = math.pi / 4 + i * math.pi / 2
        mk.beam(parts, (0.05 * math.cos(t), 0.05 * math.sin(t), 0.5), (0.36 * math.cos(t), 0.36 * math.sin(t), 0.02), 0.022, paint("iron"))
    rim = [(w / 2 * math.cos(math.pi * i / 3), dd / 2 / math.sin(math.pi / 3) * math.sin(math.pi * i / 3)) for i in range(6)]
    vs, fs = [(0, 0, h - 0.04), (0, 0, h - 0.07)], []
    for k, z in ((1, h - 0.44), (1, h - 0.56), (0.985, h - 0.45), (0.985, h - 0.558)):
        vs += [(x * k, y * k, z) for x, y in rim]
    for i in range(6):
        j = (i + 1) % 6
        fs += [(0, 2 + i, 2 + j), (1, 14 + j, 14 + i), (2 + i, 8 + i, 8 + j, 2 + j), (14 + j, 20 + j, 20 + i, 14 + i), (8 + i, 20 + i, 20 + j, 8 + j)]
    me = bpy.data.meshes.new("canopy")
    me.from_pydata(vs, [], fs)
    me.materials.append(paint("cloth_cream"))
    o = bpy.data.objects.new("canopy", me)
    bpy.context.collection.objects.link(o)
    parts.append(o)
    return parts


def brickwork(parts, w, d, z0, z1, seed):
    """A mortar core with a lapped brick skin in three tones."""
    rnd = random.Random(seed)
    block(parts, -w / 2 + 0.012, w / 2 - 0.012, -d / 2 + 0.012, d / 2 - 0.012, z0, z1, "mortar")
    n = max(1, round((z1 - z0) / 0.1))
    step = (z1 - z0) / n
    for c in range(n):
        a, b = z0 + c * step + 0.006, z0 + (c + 1) * step - 0.006
        for length, other, along_x in ((w, d, True), (d, w, False)):
            # the corner belongs to the long side on even courses and to the short side on odd ones
            half = length / 2 - (0 if along_x == (c % 2 == 0) else 0.1)
            k = max(1, round(2 * half / 0.24))
            for i in range(k):
                u, v = -half + 2 * half * i / k + 0.005, -half + 2 * half * (i + 1) / k - 0.005
                for s in (-1, 1):
                    e, f = sorted((s * other / 2, s * (other / 2 - 0.1)))
                    tone = rnd.choice(("brick", "brick", "brick2", "brick3"))
                    if along_x:
                        block(parts, u, v, e, f, a, b, tone)
                    else:
                        block(parts, e, f, u, v, a, b, tone)


def chimney(w, h, d, body, pots, bricks, lip=0.05):
    """A stack `body` high with a stepped cap, then clay pots of (x, radius) up to `h`."""
    parts = mk.fresh()
    cap = body - 0.32
    if bricks:
        brickwork(parts, w - 2 * lip, d - 2 * lip, 0, cap, 7)
        for k, (z0, z1) in enumerate(((cap, cap + 0.08), (cap + 0.08, cap + 0.22), (cap + 0.22, body))):
            g = (0.5, 0, 0.6)[k] * lip
            brickwork(parts, w - 2 * g, d - 2 * g, z0, z1, 8 + k)
    else:
        block(parts, -w / 2 + lip, w / 2 - lip, -d / 2 + lip, d / 2 - lip, 0, cap, "plaster_grey")
        block(parts, -w / 2, w / 2, -d / 2, d / 2, cap, cap + 0.05, "plaster_grey2")
        block(parts, -w / 2 + lip * 0.6, w / 2 - lip * 0.6, -d / 2 + lip * 0.6, d / 2 - lip * 0.6, cap + 0.05, body - 0.05, "plaster_grey")
        block(parts, -w / 2, w / 2, -d / 2, d / 2, body - 0.05, body, "plaster_grey2")
    for x, r in pots:
        mk.cyl(parts, (x, 0, body + 0.04), r * 1.25, 0.08, paint("clay_pot"), 12)
        mk.cyl(parts, (x, 0, (body + h) / 2), r, h - body, paint("clay_pot"), 12)
        mk.cyl(parts, (x, 0, h - 0.03), r * 1.1, 0.05, paint("clay_pot"), 12)
        mk.cyl(parts, (x, 0, h - 0.004), r * 0.8, 0.012, paint("soot"), 12)
    return parts


def pyramid(parts, w, d, z0, z1, m, top=0.02):
    """A shallow four-sided cap."""
    prism_pts = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    vs = [(x, y, z0) for x, y in prism_pts] + [(x * top, y * top, z1) for x, y in prism_pts]
    me = bpy.data.meshes.new("pyramid")
    me.from_pydata(vs, [], [(3, 2, 1, 0), (4, 5, 6, 7)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)])
    me.materials.append(paint(m))
    o = bpy.data.objects.new("pyramid", me)
    bpy.context.collection.objects.link(o)
    parts.append(o)


def wall_post():
    """donner_wall_post: a square grey rendered gate post with a pitched cap."""
    parts = mk.fresh()
    block(parts, -0.265, 0.265, -0.265, 0.265, 0, 2.3, "plaster_grey")
    block(parts, -0.31, 0.31, -0.31, 0.31, 2.3, 2.36, "plaster_grey2")
    pyramid(parts, 0.62, 0.62, 2.36, 2.43, "plaster_grey2")
    return parts


def cloister_pillar():
    """monastery_pillar_short: a round pale column on a square foot with a flared capital."""
    parts = mk.fresh()
    h = 2.449
    block(parts, -0.288, 0.288, -0.288, 0.288, 0, 0.1, "stone_dark")
    for r, z, t in ((0.27, 0.13, 0.06), (0.235, 0.185, 0.05), (0.205, 0.23, 0.04)):
        mk.cyl(parts, (0, 0, z), r, t, paint("stone_dark"), 20)
    mk.cyl(parts, (0, 0, (0.25 + h - 0.34) / 2), 0.165, h - 0.59, paint("stone_pale"), 20)
    mk.cyl(parts, (0, 0, h - 0.35), 0.19, 0.05, paint("stone_dark"), 20)
    pyramid(parts, 0.34, 0.34, h - 0.33, h - 0.08, "stone_dark", top=1.6)
    block(parts, -0.288, 0.288, -0.288, 0.288, h - 0.08, h, "stone_dark")
    return parts


def rock(parts, at, size, seed, m):
    """An irregular broken lump."""
    rnd = random.Random(seed)
    o = mk.box(parts, (at[0], at[1], at[2]), size, paint(m))
    for v in o.data.vertices:
        v.co = [c * rnd.uniform(0.65, 1.0) for c in v.co]
    o.rotation_euler = (0, 0, rnd.uniform(0, 3.1))
    return o


def broken_wall(slabs, lumps):
    """barricade_short0*: broken concrete wall slabs standing in their rubble; a slab is ((x, z) outline, front, back)."""
    parts = mk.fresh()
    for i, (outline, y0, y1) in enumerate(slabs):
        prism(parts, outline, y0, y1, ("stone_grey", "stone_dark")[i % 2])
    for i, (x, y, s) in enumerate(lumps):
        rock(parts, (x, y, s * 0.35), (s * 1.2, s, s * 0.8), 20 + i, ("stone_dark2", "stone_grey2")[i % 2])
    return parts


def log_pile():
    """logpile: stacked firewood, sawn ends front and back, the sides stepping in toward the top."""
    parts = mk.fresh()
    rnd = random.Random(5)
    w, h, d, r = 2.615, 1.535, 1.014, 0.085
    rows = 10
    pitch = (h - 2 * r) / (rows - 1)
    for j in range(rows):
        half = w / 2 - r - 0.035 * j - (r if j % 2 else 0)
        n = int(2 * half / (2 * r)) + 1
        # darkness between the logs, so nobody sees through the stack
        block(parts, -half, half, -d / 2 + 0.12, d / 2 - 0.12, max(0.0, r + (j - 0.5) * pitch), min(h - r, r + (j + 0.5) * pitch), "soot")
        for i in range(n):
            x = -half + 2 * half * i / (n - 1)
            rad = r * rnd.uniform(0.88, 1.08) if 0 < i < n - 1 and 0 < j < rows - 1 else r
            a, b = -d / 2 + rnd.uniform(0.006, 0.08), d / 2 - rnd.uniform(0.006, 0.08)
            z = r + j * pitch
            mk.cyl(parts, (x, (a + b) / 2, z), rad, b - a, paint(rnd.choice(("wood_bark", "wood_bark2"))), 8, (math.pi / 2, 0, 0))
            mk.cyl(parts, (x, (a + b) / 2, z), rad * 0.88, b - a + 0.01, paint(rnd.choice(("wood_cut", "wood_cut2"))), 8, (math.pi / 2, 0, 0))
    return parts


# id: (what builds it, tags)
MODELS = {
    "fxdoorglazed": (lambda: door(1.375, 2.264, 0.113, 0.2, 0.08, "stone_grey", "wood_brown", glazed=True, key=True), "door"),
    "fxdoorironarch": (lambda: door(1.275, 2.635, 0.21, 0.2, 0.16, "stone_pale", "metal_teal", rows=(1, 1.7), cols=1), "door"),
    "fxdoorarch": (lambda: door(1.425, 2.631, 0.124, 0.24, 0.12, "stone_pale", "wood_brown", rows=(1.4, 1), cols=1, key=True), "door"),
    "fxdoorwood": (lambda: door(1.052, 2.114, 0.1, 0.075, 0, "wood_dark", "wood_dark", rows=(1,), cols=1, blocks=False), "door"),
    "fxdoorstone": (lambda: door(1.182, 2.169, 0.11, 0.14, 0, "stone_grey", "wood_dark", rows=(1,), cols=1, blocks=False), "door"),
    "fxdoorplank": (plank_door, "door"),
    "fxdoorsteps": (stepped_arch, "door,arch"),
    "fxdoorchurch": (church_doorway, "door,arch"),
    "fxwaystone": (lambda: archway(1.353, 2.134, 0.42, 0.17, 0, "stone_grey"), "doorway"),
    "fxwayarched": (lambda: archway(1.336, 2.15, 0.382, 0.15, 0.13, "stone_pale", top=0.17), "doorway,arch"),
    "fxwaywood": (lambda: archway(1.257, 2.134, 0.417, 0.1, 0, "wood_dark", blocks=False), "doorway"),
    "fxarchtall": (lambda: archway(2.438, 2.883, 0.419, 0.2, 1.02, "stone_dark"), "arch"),
    "fxarchlow": (lambda: archway(2.959, 2.329, 0.415, 0.23, 0.42, "stone_pale"), "arch"),
    "fxarchround": (lambda: archway(4.115, 2.248, 0.762, 0.28, 1.84, "stone_pale", foot=0.12), "arch"),
    "fxwinarch": (lambda: open_shutters(1.351, 1.478, 0.093, 1.06, 0.17, 0.12, "stone_pale", "wood_brown", key=True), "window,shutter"),
    "fxwinarchbare": (lambda: open_shutters(1.062, 1.478, 0.081, 1.062, 0.17, 0.12, "stone_pale", None, key=True), "window"),
    "fxwinlow": (lambda: open_shutters(1.102, 1.081, 0.11, 0.86, 0.12, 0.12, "stone_pale", "wood_brown", sash="wood_dark", bars=2), "window,shutter"),
    "fxwinbluelouvre": (lambda: shuttered(0.962, 1.392, 0.044, 0.15, 0.07, "stone_pale", "wood_blue", key=True), "window,shutter"),
    "fxwinsash": (lambda: open_shutters(1.219, 1.356, 0.117, 0.76, 0.07, 0, "stone_dark", "wood_dark", blocks=False), "window,shutter"),
    "fxwindarklouvre": (lambda: shuttered(0.761, 1.356, 0.193, 0.06, 0, "stone_dark", "wood_dark", blocks=False), "window,shutter"),
    "fxwingreentall": (lambda: shuttered(1.282, 1.922, 0.172, 0.17, 0.1, "stone_grey", "wood_green"), "window,shutter"),
    "fxwingreenopen": (lambda: open_shutters(1.906, 1.922, 0.152, 1.282, 0.17, 0.1, "stone_grey", "wood_green", sash="wood_green"), "window,shutter"),
    "fxwinwhite": (lambda: shuttered(1.181, 1.829, 0.172, 0.13, 0, "stone_grey", "wood_white"), "window,shutter"),
    "fxwingreensmall": (lambda: shuttered(0.686, 0.914, 0.095, 0.06, 0, "stone_pale", "wood_green", blocks=False, sill=0.05), "window,shutter"),
    "fxwingreen": (lambda: shuttered(0.686, 1.296, 0.095, 0.06, 0, "stone_pale", "wood_green", blocks=False, sill=0.05), "window,shutter"),
    "fxwinajarsmall": (lambda: ajar(0.698, 0.914, 0.219), "window,shutter"),
    "fxwinajar": (lambda: ajar(0.724, 1.296, 0.167), "window,shutter"),
    "fxwinchurch": (church_window, "window"),
    "fxrailwire": (lambda: wire_rail(2.451, 1), "railing,fence"),
    "fxrailwiresmall": (lambda: wire_rail(2.546, 1), "railing,fence"),
    "fxrailwirelong": (lambda: wire_rail(7.311, 3), "railing,fence"),
    "fxtableparasol": (parasol_table, "table,parasol"),
    "fxchimneystone": (lambda: chimney(1.314, 2.6, 0.565, 1.92, ((0, 0.12),), False), "chimney"),
    "fxchimneybrick": (lambda: chimney(1.477, 2.206, 1.129, 1.77, ((-0.36, 0.13), (0, 0.13), (0.36, 0.13)), True), "chimney"),
    "fxchimneythree": (lambda: chimney(1.622, 2.557, 0.473, 1.94, ((-0.56, 0.06), (0, 0.09), (0.56, 0.06)), False, 0.02), "chimney"),
    "fxchimneytwo": (lambda: chimney(1.434, 3.095, 0.576, 2.2, ((-0.38, 0.11), (0.38, 0.11)), False, 0.025), "chimney"),
    "fxchimneysquare": (lambda: chimney(0.846, 2.436, 0.839, 2.03, ((0, 0.13),), True), "chimney"),
    "fxpostrender": (wall_post, "post"),
    "fxpillarcloister": (cloister_pillar, "pillar,column"),
    "fxwallbroken": (lambda: broken_wall(
        [([(-0.93, 0), (0.93, 0), (0.92, 0.32), (0.72, 0.42), (0.6, 0.66), (0.34, 0.8), (0.3, 0.98), (-0.05, 0.99), (-0.22, 1.078), (-0.6, 1.0),
           (-0.9, 1.05), (-0.93, 0.7)], -0.16, 0.2)],
        ((-0.6, -0.4, 0.4), (-0.25, -0.5, 0.2), (0.35, -0.42, 0.24), (0.6, 0.45, 0.3), (0.1, 0.42, 0.25))), "rubble,barricade"),
    "fxwallbrokenlong": (lambda: broken_wall(
        [([(-1.16, 0), (0.75, 0), (0.5, 0.55), (0.1, 0.72), (-0.45, 0.85), (-0.8, 1.0), (-1.12, 1.194)], 0.12, 0.38),
         ([(-0.62, 0), (0.95, 0), (1.0, 0.5), (0.86, 0.78), (0.35, 0.93), (-0.1, 1.0), (-0.46, 0.9), (-0.66, 0.45)], -0.14, 0.1)],
        ((-0.35, -0.3, 0.32), (0.05, -0.4, 0.26), (0.85, -0.25, 0.4), (1.02, 0.05, 0.28), (-0.7, -0.45, 0.18))), "rubble,barricade"),
    "fxlogpile": (log_pile, "logs,firewood"),
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    unknown = set(argv[1:]) - set(MODELS)
    if unknown:
        sys.exit("village_frames: no model %s" % ", ".join(sorted(unknown)))
    for name in argv[1:] or MODELS:
        build, tags = MODELS[name]
        parts = build()
        dest = os.path.join(argv[0], "own", name)
        os.makedirs(dest, exist_ok=True)
        mk.finish(parts, name, os.path.join(dest, name + ".glb"))
        o = bpy.context.object
        size = o.dimensions
        with open(os.path.join(dest, "model.json"), "w", encoding="utf-8") as f:
            json.dump({"id": name, "source": "Modelled for Gamespice map", "url": URL, "author": "Gamespice (modelled for map)",
                       "licence": "CC0-1.0", "tags": "fixture," + tags, "files": ["own/%s/%s.glb" % (name, name)]}, f)
        print("MODEL %s %.3f %.3f %.3f tris %d" % (name, size.x, size.z, size.y, len(o.data.polygons)))


main()
