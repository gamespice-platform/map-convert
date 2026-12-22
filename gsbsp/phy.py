"""The collision of a big packed model no stand-in fits: a surf ramp, a cliff, a storefront.

A packed model too big for the shape table and for the neutral block (`standins._box_ok`) used to get no record at
all, so a map whose ramps are models (surf_concordia: four 100 m ramps) lost the thing it is played on. Its box would
be worse than nothing: a wall where the slope was. The `.phy` packed beside it holds what the original collides with,
convex pieces like a map's own brushes, so each piece becomes a hull and flat faces in a mapped free texture. The
model's own mesh and textures are never read here.

A solid prop with no `.phy` never collided, whatever its `solid` says, so it gets no hull. A long flat one (a boost
pad on a ramp) is still drawn, as a thin block of its measured size turned with the prop.

File layout: a 16-byte header (size, id, solid count, checksum), then per solid an int byte count and that many
bytes. A `VPHY` solid is 28 bytes of its own header and a compact surface: ledge tree offset at +32, tree nodes of 28
bytes (right child offset, ledge offset, ...; the left child follows its parent), and at each leaf a ledge: 16 bytes
(points offset, _, _, triangle count) then 16-byte triangles whose edges carry the point index in their low 16 bits.
Points are 16 bytes, metres, y down.
"""

import math
import struct

from . import props as _props
from . import ramps, reader, units

INCH = 0.0254            # the file's metres to map units
SLAB_MIN_LONG = 4.0      # metres: under this the stand-ins and neutral blocks already cover a flat model
SLAB_MAX_THIN = 1.0
SLAB_RATIO = 0.4         # thinnest side over the middle one: more is a body, whose box would look like nothing it was
FLAT = 1e-4              # triangle double-area (square metres) under which a face has no direction
MATERIAL = "props/packed_model"


class PhyError(ValueError):
    pass


def pieces(data):
    """[(points, triangles)]: each convex piece, points in the model's own map units (z up), triangles as point indices."""
    out = []
    try:
        head, _id, count, _sum = struct.unpack_from("<4i", data, 0)
        at = head
        for _ in range(count):
            size = struct.unpack_from("<i", data, at)[0]
            if size <= 0 or at + 4 + size > len(data):
                raise PhyError("a solid runs past the end of the file")
            if data[at + 4:at + 8] == b"VPHY" and struct.unpack_from("<h", data, at + 10)[0] == 0:
                out += _surface(data[:at + 4 + size], at + 4 + 28)
            at += 4 + size
    except struct.error as e:
        raise PhyError("truncated: %s" % e)
    return out


def _surface(d, base):
    out, todo, seen = [], [base + struct.unpack_from("<i", d, base + 32)[0]], set()
    while todo:
        node = todo.pop()
        if node in seen or node < base:
            raise PhyError("a broken ledge tree")
        seen.add(node)
        right, ledge = struct.unpack_from("<2i", d, node)
        if right:
            todo += [node + right, node + 28]
        else:
            out.append(_ledge(d, node + ledge))
    return out


def _ledge(d, at):
    first = at + struct.unpack_from("<i", d, at)[0]
    count = struct.unpack_from("<h", d, at + 12)[0]
    index, pts, tris = {}, [], []
    for t in range(count):
        tri = []
        for e in struct.unpack_from("<3I", d, at + 16 + 16 * t + 4):
            i = e & 0xFFFF
            if i not in index:
                x, y, z = struct.unpack_from("<3f", d, first + 16 * i)
                if not all(math.isfinite(v) for v in (x, y, z)):
                    raise PhyError("a point that is not a number")
                index[i] = len(pts)
                pts.append((x / INCH, z / INCH, -y / INCH))
            tri.append(index[i])
        tris.append(tuple(tri))
    return pts, tris


def _slab(rec):
    """The one block of a long flat model as a piece in map units (from its measured metres), or None."""
    lo, mid, longest = sorted(rec["size"])
    if longest <= SLAB_MIN_LONG or lo > SLAB_MAX_THIN or lo > SLAB_RATIO * mid:
        return None
    (x0, y0, z0), (x1, y1, z1) = rec["min"], rec["max"]
    pts = [(x / units.VISUAL, -z / units.VISUAL, y / units.VISUAL) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    quads = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
    return pts, [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]


def _placer(origin, angles, k, scale, y0):
    """Model map units to Godot metres where the prop stands."""
    a = math.radians(angles[1])
    ca, sa = math.cos(a), math.sin(a)
    tilt = _props.source_tilt(angles[0], angles[2])

    def place(p):
        x, y, z = _props.apply3(tilt, [c * k for c in p])
        x, y = x * ca - y * sa, x * sa + y * ca
        return ((x + origin[0]) * scale, (z + origin[2]) * scale - y0, -(y + origin[1]) * scale)
    return place


def faces(pts, tris):
    """[(normal, (a, b, c))] of a convex piece, normals out of it; faces with no area are left out."""
    mid = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
    out = []
    for a, b, c in tris:
        u = [pts[b][i] - pts[a][i] for i in range(3)]
        v = [pts[c][i] - pts[a][i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        ln = math.sqrt(sum(x * x for x in n))
        if ln < FLAT:
            continue
        n = [x / ln for x in n]
        if sum(n[i] * (pts[a][i] - mid[i]) for i in range(3)) < 0:
            n = [-x for x in n]
        out.append((n, (a, b, c)))
    return out


def planes(pts, fs):
    """The piece's distinct planes (nx, ny, nz, d), n.p <= d inside."""
    out = []
    for n, (a, _b, _c) in fs:
        if any(sum(n[i] * q[i] for i in range(3)) > 0.99999 for q in out):
            continue
        out.append((n[0], n[1], n[2], max(sum(n[i] * p[i] for i in range(3)) for p in pts)))
    return out


def _draw(s, pts, fs):
    """Adds a piece's faces to surface `s`, front side out, the texture laid flat along each face at one repeat a 2 m."""
    for n, tri in fs:
        a, b, c = (pts[i] for i in tri)
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        cross = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        if sum(cross[i] * n[i] for i in range(3)) > 0:
            tri = (tri[0], tri[2], tri[1])      # the runtime's front face is the one wound clockwise
        axis = max(range(3), key=lambda i: abs(n[i]))
        i, j = ((2, 1), (0, 2), (0, 1))[axis]
        s.index.extend(s.vertex(tuple(pts[q]), tuple(n), (pts[q][i] / 2.0, -pts[q][j] / 2.0)) for q in tri)


def _spots(bsp):
    """(model, origin, angles, scale) of each solid prop that stands still."""
    for p in bsp.static_props():
        if int(p.get("solid", 0)) in ramps.SOLID:
            yield p["model"], p["origin"], p["angles"], _props._num(p.get("scale"), 1.0)
    for e in bsp.entities:
        cls = e.get("classname", "")
        if cls.startswith("prop_dynamic") and not e.get("parentname") and _props.entity_solid(cls, e) in ramps.SOLID \
                and str(e.get("model", "")).endswith(".mdl"):
            yield e["model"], reader.entity_vec(e), reader.entity_vec(e, "angles"), _props._num(e.get("modelscale"), 1.0)


def add_lost_models(bsp, props, m, packed, surface, scale, y0, skip=lambda model: False, keep=None):
    """Gives each solid packed model with no record in `props` its `.phy` pieces as hulls and drawn faces in mesh `m`,
    or a thin drawn block when it is long, flat and never collided. `surface(material, average colour)` makes the drawn
    surface, `skip(model)` is what was left out on purpose, `keep(at)` the crop. Returns {model: [placed, hulls]}."""
    have = {_props.norm_model(p.get("model", "")) for p in props}
    pak, cut, drawn, done = None, {}, {}, {}
    for model, origin, angles, k in _spots(bsp):
        name = _props.norm_model(model)
        rec = packed.get(name)
        if rec is None or name in have or skip(name):
            continue
        if name not in cut:
            if pak is None:
                pak = bsp.read_pak([], only=(".phy",))
            raw = pak.get(name[:-4] + ".phy")
            try:
                got = pieces(raw) if raw else []
            except PhyError as e:
                m.notes.append("%s collision not read: %s" % (name, e))
                got = []
            slab = None if raw else _slab(rec)
            cut[name] = (got, True) if got else ([slab] if slab else [], False)
        got, collides = cut[name]
        place = _placer(origin, angles, k, scale, y0)
        if not got or (keep is not None and not keep(place((0.0, 0.0, 0.0)))):
            continue
        skin = next((x for x in rec.get("materials") or () if x.get("vmt")), {})
        material = skin.get("vmt") or MATERIAL
        if material not in drawn:
            drawn[material] = surface(material, skin.get("average"))
        n = done.setdefault(name, [0, 0])
        n[0] += 1
        for pts, tris in got:
            pts = [place(p) for p in pts]
            fs = faces(pts, tris)
            ps = planes(pts, fs)
            if len(ps) < 4:
                continue
            _draw(drawn[material], pts, fs)
            if collides:
                n[1] += 1
                m.hulls.append({"brush": -1, "model": 0, "entity": None, "classname": "prop_static", "kind": "solid",
                                "contents": 1, "points": pts, "planes": ps})
    m.surfaces += [s for s in drawn.values() if s.index]
    return done
