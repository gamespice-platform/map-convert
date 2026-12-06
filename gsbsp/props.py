"""Matching a map's placed models to a game's own props.

A converter never uses the source's models (they are the author's art). It keeps the position
and yaw of the ones the game has a stand-in for. The mapping is a dict the adapter's spec
holds, {"models/props/couch.mdl": "sofa"}, and the matching rules lived in each adapter:

* case-insensitive (a mapper writes `Models/Props_c17/Chair.mdl`; the lump lowercases);
* `\\` and `//` are `/` (static props come out of the game lump with forward slashes, entities
  as typed);
* a static prop (the `sprp` lump, compiled out of the entity lump) matches the same table as
  a `prop_dynamic` or `prop_physics`, because to the game they are the same furniture;
* `scale` rides along, because a v11 static prop can be scaled and the stand-in should follow.
"""

import math

from . import entities as _ent
from . import reader


def norm_model(name):
    """A model path as matched: lowercase, forward slashes, no doubled slash, no leading slash or "./"."""
    n = str(name or "").strip().lower().replace("\\", "/")
    while "//" in n:
        n = n.replace("//", "/")
    # some maps spell a stock model "./models/...": the same model, or it misses its size and pick rows
    while n.startswith("./"):
        n = n[2:]
    return n.lstrip("/")


class PropTable:
    """{model path: id} compared by `norm_model`. `id` may be anything (a string, a dict)."""

    def __init__(self, mapping):
        self.map = {norm_model(k): v for k, v in (mapping or {}).items()}
        # prop-hunt-maps' PROP_MAP and its siblings key by file stem ("chair_office"), because
        # authors spell one model under several folders; a key with no "/" matches that way.
        self.stems = {k.rsplit(".", 1)[0] if k.endswith(".mdl") else k: v for k, v in self.map.items() if "/" not in k}

    def __len__(self):
        return len(self.map)

    def get(self, model, default=None):
        n = norm_model(model)
        if n in self.map:
            return self.map[n]
        stem = n.rsplit("/", 1)[-1]
        return self.stems.get(stem.rsplit(".", 1)[0], default)

    def unmatched(self, models):
        """Sorted, counted model paths not in the table: what an author still has to map."""
        out = {}
        for m in models:
            n = norm_model(m)
            if n and self.get(n) is None:
                out[n] = out.get(n, 0) + 1
        return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))


def entity_solid(classname, keys):
    """The `solid` value a placed entity collides with. prop_dynamic: its own key (0 when unset). prop_physics: its key,
    else VPhysics (6), but 0 for a debris one (spawnflag 4). A model that is a brush (`*7`) has none here."""
    if classname.startswith("prop_dynamic"):
        return int(_num(keys.get("solid"), 0))
    if classname.startswith("prop_physics"):
        if int(_num(keys.get("spawnflags"), 0)) & 4:
            return 0
        return int(_num(keys.get("solid"), 6))
    return 0


def placed_props(doc, table, include_static=True, classes=None):
    """Every placed prop the table has a stand-in for: [{id, model, origin, yaw, angles, scale,
    source, solid, skin}], `solid` being the source's own (a static prop's lump field, `entity_solid` for entities), `source` being "entity" or "static". `origin` and `angles` are map units and degrees.

    `classes` replaces the default entity classes (the prop and physics-box classes).
    """
    if not isinstance(table, PropTable):
        table = PropTable(table)
    classes = frozenset(classes) if classes else (_ent.PROP_CLASSES | _ent.PHYSICS_PROP_CLASSES)
    out = []
    for rec in doc["entities"]:
        k = rec["keys"]
        if rec["classname"] not in classes or str(k.get("model", "")).startswith("*"):
            continue
        cid = table.get(k.get("model"))
        if cid is None:
            continue
        ang = reader.entity_vec(k, "angles")
        out.append({"id": cid, "model": norm_model(k.get("model")), "origin": reader.entity_vec(k),
                    "yaw": ang[1], "angles": ang, "scale": _num(k.get("modelscale"), 1.0), "source": "entity",
                    "solid": entity_solid(rec["classname"], k), "skin": int(_num(k.get("skin"), 0))})
    if include_static:
        for sp in doc.get("static_props", []):
            cid = table.get(sp.get("model"))
            if cid is None:
                continue
            ang = list(sp.get("angles", [0, 0, 0]))
            out.append({"id": cid, "model": norm_model(sp["model"]), "origin": list(sp["origin"]),
                        "yaw": ang[1], "angles": ang, "scale": sp.get("scale", 1.0), "source": "static", "solid": int(sp.get("solid", 0)),
                        "skin": int(sp.get("skin", 0) or 0)})
    return out


def model_census(doc):
    """[(model path, count)] over every placed model in the map, most used first: the list an
    author maps from. Entities and static props together."""
    counts = {}
    for rec in doc["entities"]:
        m = rec["keys"].get("model", "")
        if m and not m.startswith("*") and (rec["classname"] in _ent.PROP_CLASSES or rec["classname"] in _ent.PHYSICS_PROP_CLASSES):
            counts[norm_model(m)] = counts.get(norm_model(m), 0) + 1
    for sp in doc.get("static_props", []):
        counts[norm_model(sp["model"])] = counts.get(norm_model(sp["model"]), 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def source_tilt(pitch, roll):
    """Source's AngleMatrix for (pitch, yaw 0, roll): a 3x3 in Source axes."""
    sp, cp = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    sr, cr = math.sin(math.radians(roll)), math.cos(math.radians(roll))
    return [[cp, sr * sp, cr * sp],
            [0.0, cr, -sr],
            [-sp, sr * cp, cr * cp]]


def mul3(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def apply3(m, p):
    return [sum(m[i][k] * p[k] for k in range(3)) for i in range(3)]


# Source (x, y, z) -> Godot (x, z, -y), and back.
TO_GODOT = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]]
FROM_GODOT = [[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]]


def tilt_godot(pitch, roll):
    """A placement's pitch and roll as a 3x3 in Godot axes (applied before the yaw)."""
    return mul3(mul3(TO_GODOT, source_tilt(pitch, roll)), FROM_GODOT)


def turned_box(m, lo, hi):
    """(lo, hi) of the 8 corners of box (lo, hi) turned by 3x3 `m`: how the runtime measures a turned node's mesh."""
    pts = [apply3(m, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]
