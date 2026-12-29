"""How the game fits a stand-in into the original model's measured box, in Python (gs-map `prop_fit.gd`, the same
sums), so the converter can see what will be drawn and change what it writes:

- `fit`: the drawn sides for a box and a stand-in's native size;
- `worst_side`: the share of the original's worst covered side that is drawn (1 = filled, 0.2 = a stub);
- `tile`: a long fence, pipe or hedge whose stand-in is short is written as several records in a row, each with its
  share of the original's box. The game scales a stand-in evenly, so one 2 m fence in a 13 m box is drawn 2 m long or
  far too low.
- `mark_stretch`: how far a stand-in may be pulled out of shape to fill the box (`stretch`).
"""

import math
import re

from . import props as _props

THIN = 0.12         # prop_fit.gd THIN
TURN_MARGIN = 0.15  # prop_fit.gd TURN_MARGIN
LONG_AXIS = 3.0     # prop_fit.gd LONG_AXIS
UNDERFILLED = 0.6   # a worst side under this reads as the wrong size
MAX_TILES = 8
TILE_BELOW = 0.8    # a record that fills this much of its box is left whole
TILE_GAIN = 1.3     # the worst side must gain this much, or the extra instances buy nothing
TILE_MIN = 0.25     # metres a tile may be long
TILE_LONG = 1.8     # the box's long side over its other ground side; under this it is an elbow or a heap, not a run
TILE_FILLS = 0.3    # a row still under this is the wrong stand-in, not a short one

OWN = re.compile(r"^(?:lib/)?own_(?:box|cyl|set|tank|dogsign|shutter|letter[fmu])_(\d+)x(\d+)x(\d+)_")  # a block made to measure: its sides in cm

# How much further one axis may be scaled than another before the stand-in looks wrong (`stretch`, max/min of the axis
# scales). A crate or a fence takes it; a tree, a car, a person or anything round does not.
STRETCH, STRETCH_FLAT, STRETCH_LIVING = 1.35, 2.5, 1.15
STRETCH_ROD = 4.0   # a straight pipe or beam: longer along its run is the same pipe
_FLAT = re.compile(r"crate|box|fence|wall|rail|frame|window|door|shutter|panel|pipe|duct|beam|girder|shelf|shelves|cabinet|"
                   r"locker|table|desk|counter|bench|pallet|plank|board|curtain|awning|vent|grate|grill|ladder|gutter|cable|"
                   r"hedge|ivy|sandbag|barrier|barricade|trim|arch|poster|picture|carpet|rug|dumpster|container|stair|sign")
_LIVING = re.compile(r"tree|palm|pine|car(?![a-z])|cars|truck|van|bus|jeep|tank|heli|plane|boat|bike|body|corpse|statue|barrel|"
                     r"drum|tire|wheel|ball|clock|globe|gun|rifle|pistol|weapon|w_|bottle|can(?![a-z])|bird|crow|seagull|fish")

# What repeats along its length. Not beds, cars, trees, bridges or stairs: two short ones are not one long one.
TILEABLE = re.compile(r"(?<![a-z])(?:[a-z]*fence|hedge|pipe|pipes|pipeline|rail|rails|railing|handrail|guardrail|barrier|barricade|jersey|"
                      r"duct|ductwork|airduct|cable|cables|wire|wires|beam|ibeam|girder|gutter|ivy|vine|vines|trim|curb|kerb|"
                      r"wall|sandbag|sandbags|sand_?bag_?wall|shelf|shelves|shelving|scaffold|scaffolding|truss|"
                      r"counter|roofbeam)(?![a-qs-z])")
NOT_TILEABLE = re.compile(r"post|corner|gate|door|elbow|bend|curve|valve|joint|broken_piece|gib|lamp|light|sconce|clock|"
                          r"candelabra|fan|phone|switch|outlet|socket|cap(?![a-z])|console|sign|vent_?cover|junction")


def fit(box, native, rel=0.0, tilt=None):
    """(drawn sides in the box's frame, quarter turn 0 or 90) of a stand-in `native` (x, y, z) in a measured `box`.
    `rel` is the record's yaw less the box's (degrees), `tilt` its [pitch, roll]. None for a flat stand-in or box."""
    if min(native) <= 1e-4 or min(box) <= 1e-3:
        return None
    thick = sum(1 for v in box if v > THIN)
    best = None
    for turn in (0.0, 90.0):
        # the runtime faces every stand-in a quarter turn round before the record's yaw
        if tilt and (tilt[0] or tilt[1]):
            d = _turned(native, 90.0 + turn)
            lo, hi = _props.turned_box(_props.tilt_godot(tilt[0], tilt[1]), [-v / 2 for v in d], [v / 2 for v in d])
            d = _turned([hi[i] - lo[i] for i in range(3)], rel)
        else:
            d = _turned(native, rel + 90.0 + turn)
        d = _stood(box, d)
        r = [math.log(box[i] / d[i]) for i in range(3) if thick < 2 or box[i] > THIN]
        mean = sum(r) / len(r)
        spread = max(abs(v - mean) for v in r) + (TURN_MARGIN if turn else 0.0)
        if best is None or spread < best[0]:
            k = math.exp(min(r))
            best = (spread, [v * k for v in d], int(turn))
    return best[1], best[2]


def _long_axis(v):
    """The axis of `v` at least LONG_AXIS times both others, or None."""
    i = max(range(3), key=lambda j: v[j])
    return i if v[i] >= LONG_AXIS * max(v[(i + 1) % 3], v[(i + 2) % 3]) else None


def _stood(box, d):
    """Drawn sides `d` with a long stand-in stood up or laid down to the box's long axis (prop_fit.gd `fit`)."""
    a, c = _long_axis(box), _long_axis(d)
    if a is None or c is None or a == c or 1 not in (a, c):
        return d
    d = list(d)
    d[a], d[c] = d[c], d[a]
    return d


def _turned(d, deg):
    c, s = abs(math.cos(math.radians(deg))), abs(math.sin(math.radians(deg)))
    return [d[0] * c + d[2] * s, d[1], d[0] * s + d[2] * c]


def own_dims(ident):
    """The (x, y, z) metres in the id of a block made to measure (`lib/own_box_120x80x40_c0ffee`), or None."""
    m = OWN.match(ident or "")
    return tuple(int(v) / 100.0 for v in m.groups()) if m else None


def _stem(model):
    return model.lower().replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]


STRETCH_DOOR = 4.0
_DOOR = re.compile(r"door(?!knob|bell|mat|way|frame)|gate(?!way)|shutter")
_UPRIGHT = re.compile(r"truss|girder|beam|scaffold")   # also stacked when they stand upright
_ROD = re.compile(r"pipe|beam|strut|girder|conduit|rafter")


def stretch_of(model, box=None):
    """The `stretch` a stand-in for `model` may be drawn with."""
    stem = _stem(model)
    if box and _ROD.search(stem) and _long_axis(box) is not None:
        return STRETCH_ROD
    # living first: a "tree_box" is a tree, a "car_door" is allowed to stay a car's
    return STRETCH_LIVING if _LIVING.search(stem) else STRETCH_FLAT if _FLAT.search(stem) else STRETCH


def is_door(model):
    return bool(_DOOR.search(_stem(model)))


def door_stretch(box, drawn):
    """The `stretch` that fills `box` on every side: a shut door panel with a gap beside it is a hole in the wall.
    Its face is pulled at most STRETCH_DOOR out of its own proportions. A thin box shrinks the whole stand-in first, and
    growing the face back evenly from there bends nothing, so that part does not count."""
    k = [max(1.0, box[i] / drawn[i]) for i in range(3)]
    side = 0 if box[0] >= box[2] else 2
    most = min(k[side], k[1]) * STRETCH_DOOR
    return math.ceil(min(most, max(k)) * 100.0) / 100.0


def stretched(box, drawn, limit):
    """`drawn` with each side grown toward the box's, none scaled more than `limit` times the least scaled one."""
    k = [max(1.0, box[i] / drawn[i]) for i in range(3)]
    # a thin side is the stand-in's own thickness, which the fit leaves alone
    return [drawn[i] * min(k[i], limit) if box[i] > THIN else drawn[i] for i in range(3)]


def worst_side(box, drawn):
    """The least drawn/original ratio over the sides the fit goes by; None when the box has none over THIN."""
    q = [drawn[i] / box[i] for i in range(3) if box[i] > THIN]
    return min(q) if q else None


def source_box(rec):
    """The {box, at, yaw} the game fits `rec` into, or None (a block, a 3D-sky copy, no measured box)."""
    if "box" in rec or rec.get("sky3d") or not rec.get("stand_in"):
        return None
    b = rec.get("collide", rec.get("bounds"))
    if not isinstance(b, dict) or "at" not in b or len(b.get("box") or ()) < 3 or min(b["box"]) <= 1e-3:
        return None
    return b


def record_fit(rec, native):
    """(drawn sides, turn, worst side) of a manifest record, or None when the game does not fit it to a box."""
    b = source_box(rec)
    if b is None or native is None:
        return None
    got = fit(b["box"], native, rec.get("yaw", 0.0) - b.get("yaw", 0.0), rec.get("tilt"))
    return None if got is None else (got[0], got[1], worst_side(b["box"], got[0]))


def tileable(model):
    stem = _stem(model)
    return bool(TILEABLE.search(stem)) and not NOT_TILEABLE.search(stem)


def _split(rec, axis, n):
    """`rec` as `n` records along its box's `axis`, the boxes together the original's. Axis 1 stacks them."""
    key = "collide" if "collide" in rec else "bounds"
    b = rec[key]
    a = math.radians(b.get("yaw", 0.0))
    ux, uy, uz = (math.cos(a), 0.0, -math.sin(a)) if axis == 0 else (0.0, 1.0, 0.0) if axis == 1 else (math.sin(a), 0.0, math.cos(a))
    step = b["box"][axis] / n
    out = []
    for i in range(n):
        off = (i - (n - 1) / 2.0) * step
        t = dict(rec)
        box = list(b["box"])
        box[axis] = round(step, 4)
        t[key] = dict(b, box=box, at=[round(b["at"][k] + u * off, 4) for k, u in enumerate((ux, uy, uz))])
        t["at"] = [round(rec["at"][k] + u * off, 4) for k, u in enumerate((ux, uy, uz))]
        # `tile` names the axis of the model the row runs along, which for a tilted record is not the box's
        t["tile"] = [i, n, _model_axis(rec.get("tilt"), axis)]
        out.append(t)
    return out


def _model_axis(tilt, axis):
    """The model axis a square `tilt` lays along world `axis`."""
    if not tilt or not (tilt[0] or tilt[1]):
        return axis
    for k in range(3):
        lo, hi = _props.turned_box(_props.tilt_godot(tilt[0], tilt[1]), [0.0] * 3, [1.0 if j == k else 0.0 for j in range(3)])
        if hi[axis] - lo[axis] > 0.5:
            return k
    return axis


def tiles(rec, native):
    """The records to write for `rec`: itself, or a row of tiles when that fills the original's box clearly better."""
    if any(k in rec for k in ("loose", "follows", "tile", "reroot", "original")) or not _square(rec.get("tilt")) or not tileable(rec.get("model", "")):
        return [rec]
    got = record_fit(rec, native)
    if got is None or got[2] is None or got[2] >= TILE_BELOW:
        return [rec]
    b = source_box(rec)
    side = b["box"]
    if _UPRIGHT.search(_stem(rec["model"])) and side[1] >= TILE_LONG * max(side[0], side[2]):
        axis = 1
    else:
        axis = 0 if side[0] >= side[2] else 2
        if rec.get("tilt") or side[axis] < TILE_LONG * side[2 - axis]:
            return [rec]
    best, most = [rec], got[2]
    for n in range(2, MAX_TILES + 1):
        if b["box"][axis] / n < TILE_MIN:
            break
        row = _split(rec, axis, n)
        q = record_fit(row[0], native)
        # each further tile has to earn its instance
        if q and q[2] and q[2] >= got[2] * TILE_GAIN and q[2] > most * 1.05:
            best, most = row, q[2]
    if most < TILE_FILLS or len(best) < 2:
        return [rec]
    if rec.get("size"):
        # the whole prop's size on a tile would read as a stand-in twice as big as its share
        size = max(record_fit(best[0], native)[0]) / (float(rec.get("scale", 1.0)) or 1.0)
        for r in best:
            r["size"] = round(size, 4)
    return best


def _square(tilt):
    """True for no tilt or one in quarter turns, which leaves the stand-in's axes along the box's."""
    return all(abs(v - 90.0 * round(v / 90.0)) < 1.0 for v in tilt or ())


def mark_stretch(records, dims):
    """Writes `stretch` on each upright or square-tilted record whose stand-in leaves a side of its box short, for a game that can scale
    per axis (one that cannot ignores it). Returns how many."""
    n = 0
    for rec in records:
        sid = rec.get("stand_in") or ""
        if not _square(rec.get("tilt")) or "reroot" in rec or OWN.match(sid):
            continue
        got = record_fit(rec, dims(sid))
        if got and got[2] is not None and got[2] < 0.95:
            box = source_box(rec)["box"]
            rec["stretch"] = stretch_of(rec.get("model", ""), box)
            if "follows" in rec and is_door(rec.get("model", "")):
                rec["stretch"] = max(rec["stretch"], door_stretch(box, got[0]))
            n += 1
    return n


def tile(records, dims):
    """Replaces, in place, each long record `tiles` splits; the first tile keeps the record's index and the rest go at
    the end, so an index another table holds still names the same prop. `dims(stand_in)` is the native size or None.
    Returns (props split, records added)."""
    split, extra = 0, []
    for i, rec in enumerate(records):
        sid = rec.get("stand_in")
        row = tiles(rec, dims(sid)) if sid else [rec]
        if len(row) > 1:
            split += 1
            records[i] = row[0]
            extra += row[1:]
    records += extra
    return split, len(extra)
