"""What a map says it is made of underfoot: a footstep surface word per drawn surface, and per hull from the faces on it."""
import math
import re

SURFACES = ("concrete", "wood", "metal", "grate", "dirt", "gravel", "sand", "grass", "mud", "snow", "carpet", "tile", "water")

# First hit wins, so the narrower word comes first (sandstone is stone, a metal grate is not plain metal).
_RULES = tuple((word, re.compile(rx)) for word, rx in (
    ("grate", r"grate|grating|chain_?link|catwalk|duct|(^|[/_])vent|metalvent|fence_?metal"),
    ("concrete", r"sandstone|sand_?brick|cobble|sidewalk|pavement|asphalt"),
    ("carpet", r"carpet|(^|[/_])rug|mattress|upholstery"),
    ("wood", r"wood|plank|crate|timber|parquet|plywood"),
    ("metal", r"metal|steel|(^|[/_])iron|corrugat"),
    ("snow", r"snow|(^|[/_])ice($|[/_0-9])"),
    ("tile", r"tile|ceramic|porcelain|marble|linoleum"),
    ("gravel", r"gravel|pebble|rubble"),
    ("mud", r"(^|[/_])mud|blend_?mud|slime|swamp"),
    ("concrete", r"concrete|cement|stone|rock|brick|road|plaster|stucco|cliff|paver"),
    ("sand", r"sand"),
    ("grass", r"grass|lawn|turf|foliage|moss"),
    ("dirt", r"dirt|soil|earth"),
))


def _scan(name):
    for word, rx in _RULES:
        if rx.search(name):
            return word
    return ""


def word_for(material="", generic="", surfaceprop=None):
    """The material record's own `$surfaceprop`, else the texture's name, else the generic id; "" when none says."""
    for name in (surfaceprop, material, generic):
        if name:
            got = _scan(str(name).lower().replace("\\", "/"))
            if got:
                return got
    return ""


_CELL = 2.0
_EPS = 0.05
_SPACING = 0.4
_MAX_STEPS = 48
# A player clip over stairs is walked on but never drawn: it takes what lies inside its box.
_CLIP_REACH = 0.15


def _cell(v):
    return int(math.floor(v / _CELL))


def face_samples(faces):
    """`faces` is [(word, positions, indices)]; a {cell: [(x, y, z, area, word)]} grid of points on the upward triangles."""
    grid = {}
    for word, pos, index in faces:
        for i in range(0, len(index) - 2, 3):
            a, b, c = pos[index[i]], pos[index[i + 1]], pos[index[i + 2]]
            u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            length = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
            # |y|, not y: winding differs between writers, and a ceiling lies on no walkable hull's top
            if length < 1e-6 or abs(n[1]) < 0.6 * length:
                continue
            # a lattice of points about _SPACING apart: one drawn face often lies over several small brushes
            edge = max(math.dist(a, b), math.dist(b, c), math.dist(c, a))
            steps = max(1, min(_MAX_STEPS, int(math.ceil(edge / _SPACING))))
            share = length / 2.0 / (steps * steps)
            for row in range(steps):
                for col in range(2 * (steps - row) - 1):
                    third = (1.0 if col % 2 == 0 else 2.0) / 3.0
                    s, t = (row + third) / steps, (col // 2 + third) / steps
                    x, y, z = (a[k] + u[k] * s + v[k] * t for k in range(3))
                    grid.setdefault((_cell(x), _cell(z)), []).append((x, y, z, share, word))
    return grid


def hull_word(grid, points, planes, kind):
    """The word covering most of the hull's top, "" when no classified face lies on it. `planes` are (n, d) with n.p <= d."""
    if kind == "sky" or not points:
        return ""
    lo = [min(p[k] for p in points) for k in range(3)]
    hi = [max(p[k] for p in points) for k in range(3)]
    up = [q for q in planes if q[1] > 0.5]
    share = {}
    for cx in range(_cell(lo[0] - _EPS), _cell(hi[0] + _EPS) + 1):
        for cz in range(_cell(lo[2] - _EPS), _cell(hi[2] + _EPS) + 1):
            for x, y, z, area, word in grid.get((cx, cz), ()):
                pad = _CLIP_REACH if kind == "clip" else _EPS
                if not (lo[0] - pad <= x <= hi[0] + pad and lo[1] - pad <= y <= hi[1] + pad and lo[2] - pad <= z <= hi[2] + pad):
                    continue
                if kind != "clip":
                    if any(q[0] * x + q[1] * y + q[2] * z - q[3] > _EPS for q in planes):
                        continue
                    if not any(abs(q[0] * x + q[1] * y + q[2] * z - q[3]) <= _EPS for q in up):
                        continue
                share[word] = share.get(word, 0.0) + area
    share.pop("", None)
    return max(sorted(share), key=share.get) if share else ""
