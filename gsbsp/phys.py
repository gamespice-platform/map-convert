"""Which placed props are physics bodies: `phys` on a world's prop records, `phys_props` in the game's map document.

A record gets `phys` {kind, mass, health, material, explode?, frozen?} when its model is a movable thing in
`phys_models.tsv` (a barrel, a crate, a pallet, a chair) or the map placed it as a free physics entity. The map's own
keys win over the table. A prop stays static when the map needs it where it is: under a spawn, an objective or a pickup,
holding up a prop that cannot move, riding a mover, scripted, or larger than MAX_SIDE for its kind. One that explodes is a
body all the same, `frozen` where the map needs it in place: a drawn explosive barrel always goes off.

An editor's choice is `phys_edit` on the record (a `phys` object, or false for "keep it static"): it wins over
everything here and is what an edits file sets, so a regen keeps it.
"""

import os
import re

from . import props as _props
from . import reader

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phys_models.tsv")
UNIT = 0.01905              # metres per unit of a game document
FROZEN = 8                  # prop_physics spawnflag: motion disabled
MATCH_M = 1.0               # a drawn prop stands this near its entity's origin (a shape-matched model is centred)
# Longest side in metres a body of each kind may have; larger is scenery or something to climb. 0 = no limit.
MAX_SIDE = {"barrel": 2.0, "crate": 2.0, "furniture": 2.6, "debris": 1.8, "generic": 3.0}
MASS = (0.2, 2000.0)        # kg, what a `massscale` may take a body to
BOOM_HEALTH = 25.0          # health of a body that explodes and names none: at 0 no shot would set it off
FORCE_PER_DAMAGE = 0.08     # push (m/s on a light body) for an ExplodeDamage the table has no force for
STAND_GROW = 0.45           # a player's half width with a little room: how far past a prop's edge someone still stands on it
STAND_BELOW, STAND_ABOVE = 0.25, 0.6   # feet this far under or over a prop's top are on it
REST_GAP = 0.12             # a prop whose base is this near another's top rests on it
KEYS = ("kind", "mass", "health", "material", "explode", "frozen")
KINDS = ("barrel", "crate", "furniture", "debris", "generic")
MATERIALS = ("metal", "wood", "plastic", "glass", "stone", "other")
# A free physics entity of a model the table does not know: material by name, kilograms per cubic metre of its box.
GUESS = ((re.compile(r"wood|plank|log|board"), "wood", 150.0), (re.compile(r"metal|steel|iron|pipe|engine|gear"), "metal", 300.0),
         (re.compile(r"plastic|foam"), "plastic", 60.0), (re.compile(r"glass"), "glass", 200.0),
         (re.compile(r"concrete|stone|rock|brick"), "stone", 900.0), (re.compile(r""), "other", 120.0))

_ROWS = None


def rows():
    """[(regex, whole path?, phys or None for static)] of the table, in order."""
    global _ROWS
    if _ROWS is None:
        _ROWS = []
        with open(TABLE, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.strip() or line.startswith("#"):
                    continue
                c = line.rstrip("\n").split("\t")
                whole = c[0].startswith("path:")
                pat = re.compile(c[0][5:] if whole else c[0])
                if c[1] == "static":
                    _ROWS.append((pat, whole, None))
                    continue
                if len(c) != 6 or c[1] not in KINDS or c[4] not in MATERIALS:
                    raise ValueError("phys_models.tsv line %d: %r" % (n, line))
                phys = {"kind": c[1], "mass": float(c[2]), "health": float(c[3]), "material": c[4]}
                if c[5] != "-":
                    phys["explode"] = dict(zip(("damage", "radius", "force"), map(float, c[5].split("/"))))
                _ROWS.append((pat, whole, phys))
    return _ROWS


def _copy(phys):
    return {k: dict(v) if isinstance(v, dict) else v for k, v in phys.items()}


def of_model(model):
    """(known, phys): the table's row for a model; (True, None) is "keep static", (False, None) no row."""
    path = _props.norm_model(model)
    path = path[7:] if path.startswith("models/") else path
    path = path[:-4] if path.endswith(".mdl") else path
    name = "_%s_" % path.rsplit("/", 1)[-1]
    for pat, whole, phys in rows():
        if pat.search(path if whole else name):
            return True, _copy(phys) if phys else None
    return False, None


def box_of(rec):
    """(size, centre, yaw degrees) in metres of the box a record fills, or None. The original's measured box when the
    record has one, else a cube of its drawn longest side standing on its origin."""
    b = rec.get("collide") or rec.get("bounds")
    if b and b.get("box"):
        return list(b["box"]), list(b["at"]), float(b.get("yaw", rec.get("yaw", 0.0)))
    if rec.get("size"):
        s = float(rec["size"]) * float(rec.get("scale") or 1.0)
        return [s, s, s], [rec["at"][0], rec["at"][1] + s / 2.0, rec["at"][2]], float(rec.get("yaw", 0.0))
    return None


def _upright(rec):
    """`box_of` as (half x, half z, bottom, top, centre): an axis-aligned box that holds the turned and tilted one."""
    from math import cos, radians, sin
    got = box_of(rec)
    if got is None:
        return None
    (sx, sy, sz), at, yaw = got
    if any(abs(t) % 180 > 20 for t in rec.get("tilt") or ()):
        sx = sy = sz = max(sx, sy, sz)
    c, s = abs(cos(radians(yaw))), abs(sin(radians(yaw)))
    return (c * sx + s * sz) / 2.0, (s * sx + c * sz) / 2.0, at[1] - sy / 2.0, at[1] + sy / 2.0, at


def entity_spots(entities, scale, y0):
    """[{model, at, keys, physics}] of the map's prop entities, in the manifest's frame."""
    out = []
    for e in entities or ():
        k = dict(e["pairs"]) if "pairs" in e else e     # a store or world .doc.json, or the reader's own dict
        c = str(e.get("classname", k.get("classname", ""))).lower()
        model = str(k.get("model", ""))
        if not c.startswith("prop_") or not model or model.startswith("*"):
            continue
        o = reader.entity_vec(k)
        out.append({"model": _props.norm_model(model), "at": [o[0] * scale, o[2] * scale - y0, -o[1] * scale],
                    "keys": {str(a).lower(): b for a, b in k.items()}, "class": c, "physics": c.startswith("prop_physics")})
    return out


def match_entities(records, spots):
    """{record index: spot}: each entity's nearest drawn record of its model, every record taken once."""
    by_model, out = {}, {}
    for i, p in enumerate(records):
        by_model.setdefault(_props.norm_model(p.get("model")), []).append(i)
    for s in spots:
        best, dist = None, MATCH_M
        for i in by_model.get(s["model"], ()):
            at = records[i]["at"]
            d = max(abs(at[0] - s["at"][0]), abs(at[2] - s["at"][2]))
            if i not in out and d < dist and abs(at[1] - s["at"][1]) < MATCH_M:
                best, dist = i, d
        if best is not None:
            out[best] = s
    return out


def _guess(model, rec):
    name = _props.norm_model(model).rsplit("/", 1)[-1]
    material, density = next((m, d) for pat, m, d in GUESS if pat.search(name))
    got = box_of(rec)
    volume = got[0][0] * got[0][1] * got[0][2] if got else 0.05
    return {"kind": "generic", "mass": round(min(max(volume * density, 1.0), 400.0), 1), "health": 0.0, "material": material}


def from_keys(phys, keys):
    """`phys` with the entity's own keys over the table's numbers."""
    num = lambda name: _props._num(keys.get(name), 0.0)     # noqa: E731
    if num("health") > 0:
        phys["health"] = num("health")
    mass = num("overridemass") or phys["mass"] * (num("massscale") or 1.0)
    phys["mass"] = round(min(max(mass, MASS[0]), MASS[1]), 2)
    damage, radius = num("explodedamage"), num("exploderadius") * UNIT
    if damage > 0:
        old = phys.get("explode") or {}
        phys["explode"] = {"damage": damage, "radius": round(radius, 2) or old.get("radius") or round(max(2.0, damage / 25.0), 2),
                           "force": old.get("force") or round(damage * FORCE_PER_DAMAGE, 2)}
        # what explodes when destroyed must be destructible
        phys["health"] = phys["health"] or BOOM_HEALTH
    elif radius > 0 and "explode" in phys:
        phys["explode"]["radius"] = round(radius, 2)
    return phys


def _stands_on(point, box, grow=STAND_GROW):
    hx, hz, low, high, at = box
    return abs(point[0] - at[0]) < hx + grow and abs(point[2] - at[2]) < hz + grow and \
        min(low, high - STAND_BELOW) - 1.8 < point[1] < high + STAND_ABOVE


def _near(points, cell=4.0):
    grid = {}
    for p in points:
        grid.setdefault((int(p[0] // cell), int(p[2] // cell)), []).append(p)

    def around(at, reach):
        n = int(reach // cell) + 1
        cx, cz = int(at[0] // cell), int(at[2] // cell)
        return [p for x in range(cx - n, cx + n + 1) for z in range(cz - n, cz + n + 1) for p in grid.get((x, z), ())]
    return around


def candidate(rec, spot, limits=MAX_SIDE):
    """(phys, reason): what one record would be on its own, or None and why it is static."""
    if not rec.get("stand_in"):
        return None, "drawn as a box"    # no model for a body to carry
    if "phys_edit" in rec:
        phys = _copy(rec["phys_edit"]) if rec["phys_edit"] else None
        if phys and phys.get("explode"):
            phys["health"] = phys.get("health") or BOOM_HEALTH
        return phys, None if phys else "editor"
    if rec.get("sky3d") or rec.get("ramp") or "follows" in rec or "own_box" in rec.get("stand_in", "") or "part_tilt" in rec:
        return None, "structure"
    keys = spot["keys"] if spot else {}
    if keys.get("parentname"):
        return None, "attached"
    known, phys = of_model(rec["model"])
    # the map made this one explode, whatever its model is: a car, a planted charge
    rigged = bool(spot and spot["physics"] and _props._num(keys.get("explodedamage"), 0.0) > 0)
    if phys is None:
        if not rigged and (known or not (spot and spot["physics"])):
            return None, "static" if known else "unknown"
        phys = _guess(rec["model"], rec)
    if spot:
        # a prop_dynamic the map names is driven by its own logic
        if not spot["physics"] and keys.get("targetname"):
            return None, "scripted"
        phys = from_keys(phys, keys)
    if not (spot and spot["physics"]) and not int(rec.get("solid", 0) or 0):
        return None, "not solid"     # the map lets players walk through it
    frozen = bool(spot and spot["physics"] and int(_props._num(keys.get("spawnflags"), 0)) & FROZEN)
    if frozen:
        if "explode" not in phys:
            return None, "motion disabled"
        phys["frozen"] = True
    got = box_of(rec)
    limit = limits.get(phys["kind"], 0)
    if got is None:
        return None, "unmeasured"
    if limit and max(got[0]) > limit and not rigged:
        return None, "large"
    return phys, None


def mark(records, entities, scale=UNIT, y0=0.0, keep_clear=(), limits=MAX_SIDE, measured=None):
    """Sets `phys` on the records that are bodies and takes it off the rest. `keep_clear`: points in metres (spawns,
    objectives, pickups) whose prop must stay. `measured`: {record index: {"box", "at", "yaw"}} for records that name no
    size. Returns {reason: count} with "phys" for the marked ones."""
    spots = match_entities(records, entity_spots(entities, scale, y0))
    seen = [dict(r, bounds=measured[i]) if measured and i in measured and box_of(r) is None else r for i, r in enumerate(records)]
    boxes = [_upright(r) for r in seen]
    around = _near(list(keep_clear))
    left, chosen = {}, {}
    for i, rec in enumerate(records):
        rec.pop("phys", None)
        phys, why = candidate(seen[i], spots.get(i), limits)
        if phys and "phys_edit" not in rec and any(_stands_on(p, boxes[i]) for p in around(rec["at"], 4.0)):
            if "explode" in phys:
                phys["frozen"] = True
            else:
                phys, why = None, "needed by a spawn or objective"
        if phys:
            chosen[i] = phys
        else:
            left[why] = left.get(why, 0) + 1
    # a body under a prop that cannot move would leave it hanging: one static or frozen prop holds everything below it
    tops = _near([(boxes[i][4][0], boxes[i][3], boxes[i][4][2], i) for i in chosen])
    todo = [i for i in range(len(records)) if (i not in chosen or chosen[i].get("frozen")) and boxes[i] is not None]
    while todo:
        i = todo.pop()
        hx, hz, low, _high, at = boxes[i]
        if records[i].get("sky3d"):
            continue
        for _x, top, _z, j in tops(at, min(max(hx, hz), 6.0) + 3.0):
            b = boxes[j]
            if j != i and j in chosen and "phys_edit" not in records[j] and not chosen[j].get("frozen") and abs(low - top) < REST_GAP and \
                    abs(at[0] - b[4][0]) < b[0] and abs(at[2] - b[4][2]) < b[1]:
                if "explode" in chosen[j]:
                    chosen[j]["frozen"] = True
                else:
                    del chosen[j]
                    left["holds a static prop"] = left.get("holds a static prop", 0) + 1
                todo.append(j)
    for i, phys in chosen.items():
        records[i]["phys"] = {k: phys[k] for k in KEYS if k in phys}
    left["phys"] = len(chosen)
    return left


CLEAR_LISTS = ("spawns", "ffa_spawns", "control_points", "pickups", "destinations", "objectives", "items", "caches",
               "posts", "zombie_spawns")


def _points(value):
    """Every place in one list of a document: bare points, records with a place, or either grouped by team."""
    if isinstance(value, dict):
        at = next((value[f] for f in ("at", "position", "origin") if f in value), None)
        return _points(at) if at is not None else [p for v in value.values() for p in _points(v)]
    if not isinstance(value, (list, tuple)):
        return []
    if len(value) >= 3 and all(isinstance(v, (int, float)) for v in value[:3]):
        return [tuple(float(v) for v in value[:3])]
    return [p for v in value for p in _points(v)]


def clear_points(doc, k=1.0):
    """Where a document needs its props to stay, metres: spawns, objectives, pickups, destinations. `k`: metres per unit
    of the document (a world manifest is in metres, UNIT for a legacy game document)."""
    return [tuple(v * k for v in p) for name in CLEAR_LISTS for p in _points(doc.get(name))]


def document_rows(records, drops=None):
    """The game document's `phys_props`, in the records' order (its index is the network id). `drops` is
    {record index: [entries of the document's static collision that are this prop]}."""
    out = []
    for i, r in enumerate(records):
        if "phys" not in r:
            continue
        row = {"model": r["model"], "at": r["at"], "yaw": r.get("yaw", 0.0)}
        if r.get("tilt"):
            row["angles"] = [r["tilt"][0], r.get("yaw", 0.0), r["tilt"][1]]
        for k in ("scale", "size", "skin", "stretch"):
            if k in r:
                row[k] = r[k]
        row.update(stand_in=r["stand_in"], phys=r["phys"], drop=sorted((drops or {}).get(i, ())), prop=i)
        out.append(row)
    return out
