"""Shaped generated stand-ins (original art, CC0): a tank, a warning sign, building letters and a roller shutter, for the
originals a bare own box or cylinder drew as a flat block. `parts(kind, w, h, d, rgb)` returns [(mesh, rgb)] filling
exactly w x h x d, base on y=0, centred on x and z. A mesh is (positions, normals, uvs, indices)."""
import math

KINDS = ("tank", "dogsign", "letterf", "letterm", "letteru", "shutter")


def _mesh():
    return [], [], [], []


def _face(mesh, points, normal):
    """A flat convex polygon facing `normal`, wound counter-clockwise from outside, UVs in metres."""
    pos, nor, uv, idx = mesh
    a, b, c = points[0], points[1], points[2]
    e1, e2 = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    cross = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
    if sum(cross[i] * normal[i] for i in range(3)) < 0:
        points = points[::-1]
    length = math.sqrt(sum(v * v for v in normal))
    normal = tuple(v / length for v in normal)
    axis = max(range(3), key=lambda i: abs(normal[i]))
    ui, vi = [i for i in (0, 2, 1) if i != axis]
    base = len(pos)
    for p in points:
        pos.append(tuple(p))
        nor.append(normal)
        uv.append((p[ui], -p[vi]))
    for i in range(1, len(points) - 1):
        idx += [base, base + i, base + i + 1]


def _prism(mesh, poly, x0, x1):
    """The convex polygon `poly` of (z, y) points extruded along x from x0 to x1."""
    cz, cy = sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    for x, n in ((x0, -1.0), (x1, 1.0)):
        _face(mesh, [(x, y, z) for z, y in poly], (n, 0.0, 0.0))
    for i, (z, y) in enumerate(poly):
        z2, y2 = poly[(i + 1) % len(poly)]
        n = (0.0, -(z2 - z), y2 - y)
        if n[1] * (y - cy) + n[2] * (z - cz) < 0:
            n = (0.0, -n[1], -n[2])
        _face(mesh, [(x0, y, z), (x1, y, z), (x1, y2, z2), (x0, y2, z2)], n)


def _box(mesh, lo, hi):
    _prism(mesh, [(lo[2], lo[1]), (hi[2], lo[1]), (hi[2], hi[1]), (lo[2], hi[1])], lo[0], hi[0])


def _ellipse(rx, rz, sections):
    return [(rx * math.cos(2 * math.pi * i / sections), rz * math.sin(2 * math.pi * i / sections)) for i in range(sections)]


def _drum(mesh, rx, rz, y0, y1, top=1.0, sections=24):
    """A closed upright drum from y0 to y1, its top radius `top` times its bottom one (a roof when under 1)."""
    low = [(x, y0, z) for x, z in _ellipse(rx, rz, sections)]
    high = [(x * top, y1, z * top) for x, z in _ellipse(rx, rz, sections)]
    for i in range(sections):
        j = (i + 1) % sections
        t = 2 * math.pi * (i + 0.5) / sections
        _face(mesh, [low[i], low[j], high[j], high[i]],
              (math.cos(t) / rx, (1 - top) * min(rx, rz) / max(y1 - y0, 1e-4) / min(rx, rz), math.sin(t) / rz))
    _face(mesh, high, (0.0, 1.0, 0.0))
    _face(mesh, low, (0.0, -1.0, 0.0))


def _shade(rgb, k):
    return [max(0, min(255, round(c * k))) for c in rgb]


def _tank(w, h, d, rgb):
    """An upright storage tank: plinth, banded shell, shallow cone roof with a hatch, a ladder up the +z side."""
    shell, trim, steel = _mesh(), _mesh(), _mesh()
    rx, rz = w / 2, d / 2
    _drum(trim, rx, rz, 0.0, h * 0.05)
    _drum(shell, rx * 0.9, rz * 0.9, h * 0.05, h * 0.84)
    for y in (0.08, 0.33, 0.58, 0.81):
        _drum(trim, rx * 0.93, rz * 0.93, h * y, h * (y + 0.025))
    _drum(shell, rx * 0.9, rz * 0.9, h * 0.84, h * 0.95, 0.25)
    _drum(trim, rx * 0.16, rz * 0.16, h * 0.95, h)
    for s in (-1, 1):
        _box(steel, (s * w * 0.06 - w * 0.008, h * 0.05, rz * 0.9), (s * w * 0.06 + w * 0.008, h * 0.9, rz))
    rungs = max(int(h * 0.8 / 0.3), 3)
    for i in range(rungs):
        y = h * (0.09 + 0.78 * i / rungs)
        _box(steel, (-w * 0.06, y, rz * 0.95), (w * 0.06, y + h * 0.008, rz * 0.98))
    return [(shell, rgb), (trim, _shade(rgb, 0.7)), (steel, _shade(rgb, 0.45))]


def _flat(mesh, polys, w, h, d, x0, x1):
    """(u, v) polygons of a face w x h (u 0..1 left to right as seen from +x, or from -x for the back) extruded x0..x1."""
    for poly in polys:
        side = -1 if x0 + x1 > 0 else 1
        _prism(mesh, [(side * (u - 0.5) * d, v * h) for u, v in poly], x0, x1)


def _rect(u0, v0, u1, v1):
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def _dogsign(w, h, d, rgb):
    """A warning board: a pale plate with a red border and a sitting dog, drawn on both faces."""
    plate, border, dog = _mesh(), _mesh(), _mesh()
    t = w / 2
    _box(plate, (-t * 0.5, 0.0, -d / 2), (t * 0.5, h, d / 2))
    frame = [_rect(0.0, 0.0, 1.0, 0.09), _rect(0.0, 0.91, 1.0, 1.0), _rect(0.0, 0.09, 0.09, 0.91), _rect(0.91, 0.09, 1.0, 0.91)]
    shape = [[(0.24, 0.2), (0.56, 0.2), (0.62, 0.55), (0.48, 0.6), (0.3, 0.42)],      # haunch and back
             _rect(0.56, 0.2, 0.66, 0.56), _rect(0.5, 0.2, 0.72, 0.25),              # front leg and paw
             [(0.48, 0.55), (0.63, 0.5), (0.68, 0.68), (0.53, 0.72)],                # neck
             _rect(0.53, 0.63, 0.72, 0.78), _rect(0.72, 0.63, 0.82, 0.71),           # head and muzzle
             [(0.55, 0.78), (0.63, 0.78), (0.56, 0.87)],                             # ear
             [(0.14, 0.36), (0.2, 0.34), (0.3, 0.24), (0.25, 0.2)],                  # tail
             _rect(0.2, 0.13, 0.8, 0.16)]                                            # ground line
    for side in (-1, 1):
        x0, x1 = sorted((side * t * 0.5, side * t))
        _flat(border, frame, w, h, d, x0, x1)
        x0, x1 = sorted((side * t * 0.5, side * t * 0.7))
        _flat(dog, shape, w, h, d, x0, x1)
    return [(plate, [224, 214, 180]), (border, [170, 40, 32]), (dog, [34, 30, 28])]


LETTERS = {"f": [_rect(0.12, 0.0, 0.36, 1.0), _rect(0.36, 0.8, 0.92, 1.0), _rect(0.36, 0.42, 0.78, 0.6)],
           "m": [_rect(0.02, 0.0, 0.22, 1.0), _rect(0.78, 0.0, 0.98, 1.0),
                 [(0.22, 1.0), (0.22, 0.7), (0.4, 0.34), (0.5, 0.56)], [(0.78, 1.0), (0.5, 0.56), (0.6, 0.34), (0.78, 0.7)],
                 [(0.4, 0.34), (0.6, 0.34), (0.5, 0.56)]],
           "u": [_rect(0.08, 0.22, 0.3, 1.0), _rect(0.7, 0.22, 0.92, 1.0), _rect(0.24, 0.0, 0.76, 0.2),
                 [(0.08, 0.22), (0.24, 0.0), (0.3, 0.2), (0.3, 0.22)], [(0.92, 0.22), (0.7, 0.22), (0.7, 0.2), (0.76, 0.0)]]}


def _letter(w, h, d, rgb, letter):
    """A building letter: a raised face on a darker, slightly deeper return, reading from +z (a Source model's
    front, so the letters of a sign stand side by side along its wall)."""
    face, back = _mesh(), _mesh()
    for poly in LETTERS[letter]:
        pts = [((u - 0.5) * w, v * h) for u, v in poly]
        _prism(back, pts, -d / 2, d * 0.3)
        _prism(face, pts, d * 0.3, d / 2)
    lo = min(p[2] for p in back[0])     # (width, depth) still sit on (z, x) here
    hi = max(p[2] for p in back[0])
    for mesh in (face, back):     # turn onto +z and stretch the strokes, which stop short of the cell, to the width
        pos, nor, _uv, idx = mesh
        pos[:] = [((z - (lo + hi) / 2) * w / (hi - lo), y, x) for x, y, z in pos]
        nor[:] = [(z, y, x) for x, y, z in nor]
        idx[1::3], idx[2::3] = idx[2::3], idx[1::3]     # swapping two axes mirrors: rewind
    return [(face, rgb), (back, _shade(rgb, 0.55))]


SLAT = 0.1          # metres: the height of one shutter slat
SLAT_GROOVE = 0.02  # metres: how deep the groove between two slats is, on each face


def _shutter(w, h, d, rgb):
    """A closed roller shutter: level slats across the whole width, a guide up each side and a bar along the floor, the
    same on both faces. A shutter deeper than wide stands along z."""
    slats, steel = _mesh(), _mesh()
    wide, deep = max(w, d), min(w, d)
    guide, bar = min(0.07, wide * 0.08), min(0.12, h * 0.1)
    out = deep * 0.42
    groove = out - min(SLAT_GROOVE, deep * 0.2)
    n = max(round((h - bar) / SLAT), 1)
    step = (h - bar) / n
    for i in range(n):
        y = bar + i * step
        a, b = y + step * 0.2, y + step * 0.8
        _prism(slats, [(-groove, y), (groove, y), (out, a), (out, b), (groove, y + step), (-groove, y + step), (-out, b), (-out, a)],
               -wide / 2 + guide, wide / 2 - guide)
    for s in (-1, 1):
        x0, x1 = sorted((s * wide / 2, s * (wide / 2 - guide)))
        _box(steel, (x0, 0.0, -deep / 2), (x1, h, deep / 2))
    _box(steel, (-wide / 2 + guide, 0.0, -deep * 0.46), (wide / 2 - guide, bar, deep * 0.46))
    if d > w:       # a quarter turn, which mirrors nothing
        for pos, nor, _uv, _idx in (slats, steel):
            pos[:] = [(z, y, -x) for x, y, z in pos]
            nor[:] = [(z, y, -x) for x, y, z in nor]
    return [(slats, rgb), (steel, _shade(rgb, 0.6))]


def parts(kind, w, h, d, rgb):
    if kind.startswith("letter"):
        return _letter(w, h, d, rgb, kind[-1])
    return {"tank": _tank, "dogsign": _dogsign, "shutter": _shutter}[kind](w, h, d, rgb)
