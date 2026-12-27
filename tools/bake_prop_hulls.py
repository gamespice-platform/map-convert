#!/usr/bin/env python3
"""Puts a world's solid props into a game manifest's hull table, so what is drawn solid is solid.

The manifest importers build a prop's collision from the .phy in the map's own pak, so a prop that uses a stock model
has none: on one train map all 45 cars were drawn and fell through, onto the ground that kills. The drawn stand-in's
boxes (tools/prop_boxes.gd, the ones gs-map itself collides with) go in as hulls instead, after the hulls already
there, because `hull_kinds` and `sky_faces` name hulls by their place in the table.

    prop_boxes.tscn ... > boxes.log
    python3 -P tools/bake_prop_hulls.py --world worlds/<id>/<id>.json --manifest maps/<id>/<id>.json --boxes boxes.log

A prop the map's own model already gave a hull (`prop_hulls` counts those too) keeps that one and gets no second.

Left out, and counted: a prop hanging on a door that opens, one standing where a player spawns or round a
control point, and a staircase
gsbsp.ramps has no ramp for (its treads as boxes are a wall), and the props --leave-out names for the map
({id: [prop index, ...]}: a stand-in larger than the model it stands for can close a way bots walked before). A staircase it has one for becomes that ramp.
Running it again replaces what it wrote (`stock_prop_hulls` counts them); 0 props left is an error unless --allow-none.
"""

import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from gsbsp import ramps  # noqa: E402

SCALE = 0.01905              # metres per manifest unit
DOORS = ("func_door", "func_door_rotating", "func_movelinear")
DOOR_GROW = 0.2              # how far past the shut panel its dressing reaches
OWN_SHARE = 0.5              # of a prop's extent, on each axis, its own model's hulls must span to stand for it
CHEST = 36.0  # units, as check_control_points
BODY_RADIUS, BODY_HEIGHT = 0.3, 1.6
FEET_FREE = 0.1              # a prop no higher than this under a spawn is floor, not an obstacle


def corners(box):
    """The 8 corners (metres) of a [size, origin, basis x, y, z] box."""
    size, at, *axes = box
    return [tuple(at[i] + sum(s[k] * size[k] / 2.0 * axes[k][i] for k in range(3)) for i in range(3))
            for s in ((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1))]


def inside(box, point, grow=(0.0, 0.0, 0.0)):
    size, at, *axes = box
    d = [point[i] - at[i] for i in range(3)]
    return all(abs(sum(d[i] * axes[k][i] for i in range(3))) < size[k] / 2.0 + grow[k] for k in range(3))


def door_panels(world):
    return [([v - DOOR_GROW for v in m["mins"]], [v + DOOR_GROW for v in m["maxs"]])
            for m in world.get("movers", []) if m.get("classname", "").lower() in DOORS and m.get("mins") and m.get("maxs")]


def spawn_points(manifest):
    """Where the author stands a player, metres. Not `ffa_spawns`: those were picked on a floor with no props, so there
    the prop is right and the spawn is dropped (see clear_ffa)."""
    return [[c * SCALE for c in s["origin"]] for s in manifest.get("spawns", []) if "origin" in s]


def blocks(box, feet):
    """Whether a player standing at `feet` would be inside the box. The body is an upright box, so how far it reaches
    along each side of the prop depends on how the prop is turned and tilted."""
    body = (BODY_RADIUS, (BODY_HEIGHT - FEET_FREE) / 2.0, BODY_RADIUS)
    grow = [sum(abs(axis[i]) * body[i] for i in range(3)) for axis in box[2:5]]
    return inside(box, (feet[0], feet[1] + FEET_FREE + body[1], feet[2]), grow)


def control_points(manifest):
    """Chest height over every control point, metres. An objective that is itself a prop (a tank to capture) keeps its
    marker inside it, so the marker must stay a place bots can stand on (tools/check_control_points.py `in_solid`)."""
    return [(p["position"][0] * SCALE, (p["position"][1] + CHEST) * SCALE, p["position"][2] * SCALE)
            for p in manifest.get("control_points") or [] if "position" in p]


def clear_ffa(manifest, boxes):
    """Takes out the baked free-for-all spawns that stand inside a prop; returns how many."""
    old = manifest.get("ffa_spawns")
    if not old:
        return 0
    kept = [s for s in old if not any(blocks(b, [c * SCALE for c in s["origin"]]) for bs in boxes.values() for b in bs)]
    manifest["ffa_spawns"] = kept
    return len(old) - len(kept)


def extent(points):
    return [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]


def has_own(points, own):
    """Whether the map's own prop hulls `own` [(lo, hi)] already fill the place of a prop with these `points`: the ones
    centred in it span at least OWN_SHARE of it on every axis. A crate standing in a truck does not make up a truck."""
    lo, hi = extent(points)
    mine = [o for o in own if all(lo[k] - 0.1 <= (o[0][k] + o[1][k]) / 2.0 <= hi[k] + 0.1 for k in range(3))]
    return bool(mine) and all(min(hi[k], max(o[1][k] for o in mine)) - max(lo[k], min(o[0][k] for o in mine))
                              >= OWN_SHARE * (hi[k] - lo[k]) for k in range(3))


def own_hulls(manifest, blob):
    """[(lo, hi)] in metres of the prop hulls the importer made from the map's own models."""
    col = manifest["collision"]
    last = col["hull_count"] - col.get("stock_prop_hulls", 0)
    first = last - (col.get("prop_hulls", 0) - col.get("stock_prop_hulls", 0))
    offset, out = col["hull_offset"], []
    for i in range(last):
        n = struct.unpack_from("<I", blob, offset)[0]
        if i >= first:
            c = [v * SCALE for v in struct.unpack_from("<%df" % (3 * n), blob, offset + 4)]
            out.append(extent([c[j:j + 3] for j in range(0, 3 * n, 3)]))
        offset += 4 + 12 * n
    return out


def prop_hulls(world, manifest, boxes, own=(), closing=()):
    """([8 points in metres], ...) for the solid props, and a Counter of the props left out by reason.
    `boxes` is {prop index: [box, ...]}, `own` what own_hulls() returns, `closing` the props
    known to close a way."""
    panels, feet, points_held = door_panels(world), spawn_points(manifest), control_points(manifest)
    out, left = [], collections.Counter()
    for i, rec in enumerate(world.get("props", [])):
        if i in closing:
            left["closing a way"] += 1
            continue
        ramp = ramps.WALK_RAMPS.get(rec.get("stand_in", ""))
        if rec.get("ramp") or (ramp and int(rec.get("solid", 0) or 0) in ramps.SOLID):
            points = ramps.godot_points(rec, ramp)
            if has_own(points, own):
                left["with the map's own hull"] += 1
            else:
                out.append(points)
            continue
        if int(rec.get("solid", 0) or 0) not in ramps.SOLID:
            continue
        if i not in boxes:
            raise ValueError("prop %d (%s) is solid and has no boxes: the log is not of this world" % (i, rec.get("stand_in")))
        mine = boxes[i]
        if not mine:
            left["no box"] += 1
        elif has_own([p for b in mine for p in corners(b)], own):
            left["with the map's own hull"] += 1
        elif "stairs" in rec.get("stand_in", ""):
            left["staircase with no ramp"] += 1
        elif any(all(lo[k] <= b[1][k] <= hi[k] for k in range(3)) for b in mine for lo, hi in panels):
            left["on a door"] += 1
        elif any(blocks(b, p) for b in mine for p in feet):
            left["over a spawn"] += 1
        elif any(inside(b, p) for b in mine for p in points_held):
            left["over a control point"] += 1
        else:
            out += [corners(b) for b in mine]
    return out, left


def table_end(blob, offset, count):
    for _ in range(count):
        offset += 4 + 12 * struct.unpack_from("<I", blob, offset)[0]
    return offset


def bake(manifest, blob, hulls):
    """The .bin with `hulls` (metres) after its own hulls; updates manifest["collision"]."""
    col = manifest["collision"]
    baked = col.get("stock_prop_hulls", 0)
    own = col.get("prop_hulls", 0) - baked
    start = col["hull_offset"]
    keep = col["hull_count"] - baked
    cut, end = table_end(blob, start, keep), table_end(blob, start, col["hull_count"])
    rows = b"".join(struct.pack("<I", len(h)) + b"".join(struct.pack("<3f", *[c / SCALE for c in p]) for p in h) for h in hulls)
    moved = len(rows) - (end - cut)
    for key in ("displacement_vertex_offset", "displacement_index_offset"):
        if key in col:
            if col[key] < end:
                raise ValueError("%s is before the end of the hulls" % key)
            col[key] += moved
    col["hull_count"] = keep + len(hulls)
    col["prop_hulls"], col["stock_prop_hulls"] = own + len(hulls), len(hulls)
    return blob[:cut] + rows + blob[end:]


def read_boxes(path, id):
    out, done = {}, False
    with open(path, encoding="utf-8", errors="replace") as log:
        for line in log:
            at = line.find("PROPBOX {")
            if at >= 0:
                row = json.loads(line[at + 8:])
                if row["id"] == id:
                    out[row["prop"]] = row["boxes"]
            done = done or "PROPBOXES failed=0" in line or "PROPBOXES id=%s failed=0" % id in line
    if not done:
        raise ValueError("%s: the prop_boxes run did not finish clean" % path)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--world", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--boxes", required=True)
    ap.add_argument("--leave-out", help="json {id: [prop index, ...]} of props that would close a way")
    ap.add_argument("--allow-none", action="store_true")
    a = ap.parse_args()
    text = open(a.manifest).read()
    manifest, world = json.loads(text), json.load(open(a.world))
    bin_path = a.manifest[:-len(".json")] + ".bin"
    try:
        boxes = read_boxes(a.boxes, manifest["id"])
        blob = open(bin_path, "rb").read()
        closing = json.load(open(a.leave_out)).get(manifest["id"], []) if a.leave_out else []
        if any(i not in boxes for i in closing):
            raise ValueError("--leave-out names a prop that is not a solid one of this world")
        hulls, left = prop_hulls(world, manifest, boxes, own_hulls(manifest, blob), closing)
        left["free-for-all spawn inside a prop"] += clear_ffa(manifest, boxes)
        if not hulls and not a.allow_none:
            raise ValueError("no solid prop to add")
        blob = bake(manifest, blob, hulls)
    except ValueError as e:
        sys.exit("bake_prop_hulls: %s: %s" % (manifest["id"], e))
    with open(bin_path, "wb") as f:
        f.write(blob)
    with open(a.manifest, "w") as f:
        json.dump(manifest, f, indent=1, ensure_ascii="\\u" in text or text.isascii())
        f.write("\n" if text.endswith("\n") else "")
    print("%s: %d prop hulls, %d in all; left out: %s" % (manifest["id"], len(hulls), manifest["collision"]["hull_count"],
                                                          ", ".join("%d %s" % (n, w) for w, n in left.items() if n) or "none"))


if __name__ == "__main__":
    main()
