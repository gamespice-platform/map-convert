#!/usr/bin/env python3
"""Puts a world's solid props into a game manifest's hull table, so what is drawn solid is solid.

The manifest importers build a prop's collision from the .phy in the map's own pak, so a prop that uses a stock model
has none: on one train map all 45 cars were drawn and fell through, onto the ground that kills. The drawn stand-in's
boxes (tools/prop_boxes.gd, the ones gs-map itself collides with) go in as hulls instead, after the hulls already
there, because `hull_kinds` and `sky_faces` name hulls by their place in the table.

    prop_boxes.tscn ... > boxes.log
    python3 -P tools/bake_prop_hulls.py --world worlds/<id>/<id>.json --manifest maps/<id>/<id>.json --boxes boxes.log

A prop the map's own model already gave a hull (`prop_hulls` counts those too) keeps that one and gets no second. The
importer also makes hulls of the boxes it once drew for stock models, and the world draws those props with something
else: an own prop hull that reaches past everything drawn at it, or has nothing drawn at it, is taken out for good.

Left out, and counted: a prop hanging on a door that opens, one standing where a player spawns or round a
control point, a box across the opening of a door frame (a stand-in drawn as a closed door), a staircase
gsbsp.ramps has no ramp for (its treads as boxes are a wall), and the props --leave-out names for the map
({id: [prop index, ...]}: a stand-in larger than the model it stands for can close a way bots walked before). A staircase
it has a ramp for becomes that ramp. A left-out prop that is a body stays one: bots shove it out of the way.
Running it again replaces what it wrote (`stock_prop_hulls` counts them); 0 props left is an error unless --allow-none.
"""

import argparse
import collections
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from gsbsp import mesh, phys, propcollide, ramps  # noqa: E402

corners, extent, read_boxes, inside = propcollide.corners, propcollide.extent, propcollide.read_boxes, propcollide.inside
SCALE = 0.01905              # metres per manifest unit
DOORS = ("func_door", "func_door_rotating", "func_movelinear")
DOOR_GROW = 0.2              # how far past the shut panel its dressing reaches
CLIP_FILLS = 0.3             # of a body's box a clip inside it must fill to be the one drawn round it
OWN_SHARE = 0.5              # of a prop's extent, on each axis, its own model's hulls must span to stand for it
CHEST = 36.0  # units, as check_control_points
BODY_RADIUS, BODY_HEIGHT = 0.3, 1.6
FEET_FREE = 0.1              # a prop no higher than this under a spawn is floor, not an obstacle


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


def stale_own(own, records, boxes, triangles=None):
    """Indices of the hulls in `own` a player would hit where nothing is drawn: they reach more than propcollide.SPILL past
    every prop they touch, going by the boxes the game measured, or nothing at all is drawn at them (`triangles`)."""
    placed = propcollide.placed(records, boxes)
    hulls = [(lo, hi, "solid", True) for lo, hi in own]
    out = set(propcollide.oversized(records, hulls, placed))
    return out | set(propcollide.undrawn(records, hulls, triangles, placed)) if triangles is not None else out


def drop_own(manifest, blob, stale):
    """The .bin without the own prop hulls numbered in `stale`; updates manifest["collision"]."""
    if not stale:
        return blob
    col = manifest["collision"]
    first = col["hull_count"] - col.get("prop_hulls", 0)
    at, out, gone = col["hull_offset"], [], 0
    for i in range(col["hull_count"]):
        end = table_end(blob, at, 1)
        if i - first in stale:
            gone += end - at
        else:
            out.append(blob[at:end])
        at = end
    for key in ("displacement_vertex_offset", "displacement_index_offset"):
        if key in col:
            if col[key] < at:
                raise ValueError("%s is before the end of the hulls" % key)
            col[key] -= gone
    col["hull_count"] -= len(stale)
    col["prop_hulls"] -= len(stale)
    return blob[:col["hull_offset"]] + b"".join(out) + blob[at:]


def prop_hulls(world, manifest, boxes, own=(), spans=None, closing=()):
    """([8 points in metres], ...) for the solid props, and a Counter of the props left out by reason.
    `boxes` is {prop index: [box, ...]}, `own` what own_hulls() returns. `spans`, a dict, gets {prop index: (first, count)} of `out`.
    `closing`: the props known to close a way."""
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
                if spans is not None:
                    spans[i] = (len(out), 1)
                out.append(points)
            continue
        if int(rec.get("solid", 0) or 0) not in ramps.SOLID:
            continue
        if i not in boxes:
            raise ValueError("prop %d (%s) is solid and has no boxes: the log is not of this world" % (i, rec.get("stand_in")))
        mine = boxes[i]
        if any(propcollide.fills_opening(rec, b) for b in mine):     # its other boxes are the shut door's handle and hinges
            left["across a doorway"] += 1
        elif not mine:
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
            if spans is not None:
                spans[i] = (len(out), len(mine))
            out += [corners(b) for b in mine]
    return out, left


def phys_drops(world, own, own_first, boxes=None, spans=None, baked_first=0):
    """{prop index: [hull table indices]} of the props that are bodies: the hulls baked for it and the map's own that
    fill its place, so a game that simulates the prop leaves no invisible static copy behind. `own_first`,
    `baked_first`: where the own and the baked prop hulls start in the table."""
    out = {i: [] for i, r in enumerate(world.get("props", [])) if "phys" in r}
    fits = {}
    for i in out:
        if spans and i in spans:
            out[i] += [baked_first + spans[i][0] + n for n in range(spans[i][1])]
        mine = (boxes or {}).get(i)
        box = phys.box_of(world["props"][i])
        lo, hi = extent([p for b in mine for p in corners(b)]) if mine else (None, None)
        if lo is None and box:
            half = math.hypot(box[0][0], box[0][2]) / 2.0
            lo = [box[1][0] - half, box[1][1] - box[0][1] / 2.0, box[1][2] - half]
            hi = [box[1][0] + half, box[1][1] + box[0][1] / 2.0, box[1][2] + half]
        if lo is None:
            continue
        for n, o in enumerate(own):
            mid = [(o[0][k] + o[1][k]) / 2.0 for k in range(3)]
            if all(lo[k] - 0.1 <= mid[k] <= hi[k] + 0.1 and o[1][k] - o[0][k] <= hi[k] - lo[k] + 0.3 for k in range(3)):
                far = sum((mid[k] - (lo[k] + hi[k]) / 2.0) ** 2 for k in range(3))
                if n not in fits or far < fits[n][0]:
                    fits[n] = (far, i)
    for n, (_far, i) in fits.items():
        out[i].append(own_first + n)
    return out


def wrapped_clips(manifest, blob, boxes, bodies):
    """{prop index: [hull table indices]} of the mapper's player clips drawn round one body: inside its box and a good part
    of it. The body can move away, and the clip would stay as an invisible block. One a static prop stands in too stays."""
    clips = [(n, h) for n, h in enumerate(propcollide.table_hulls(manifest, blob)) if h[2] == "clip" and not h[3]]
    out = {}
    if not clips:
        return out
    size = {i: extent([p for b in mine for p in corners(b)]) for i, mine in boxes.items() if mine}
    for n, (lo, hi, _kind, _prop) in clips:
        near = [i for i, (a, b) in size.items() if all(a[k] - 0.1 <= lo[k] and hi[k] <= b[k] + 0.1 for k in range(3))
                and math.prod(hi[k] - lo[k] for k in range(3)) >= CLIP_FILLS * math.prod(b[k] - a[k] for k in range(3))]
        if len(near) == 1 and near[0] in bodies:
            out.setdefault(near[0], []).append(n)
    return out


def set_phys_props(manifest, world, own, spans=None, boxes=None, clips=None):
    """Writes the game document's `phys_props` (or takes it out); returns how many. Called after `bake`. `clips`: wrapped_clips()."""
    col = manifest["collision"]
    stock = col.get("stock_prop_hulls", 0)
    baked_first = col["hull_count"] - stock
    own_first = baked_first - (col.get("prop_hulls", 0) - stock)
    drops = phys_drops(world, own, own_first, boxes, spans, baked_first)
    for i, found in (clips or {}).items():
        drops[i] = drops[i] + found
    rows = phys.document_rows(world.get("props", []), drops)
    manifest.pop("phys_props", None)
    if rows:
        manifest["phys_props"] = rows
    return len(rows)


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
        drawn = propcollide.triangles(mesh.read(os.path.splitext(a.world)[0])[1])
        stale = stale_own(own_hulls(manifest, blob), world.get("props", []), boxes, drawn)
        blob = drop_own(manifest, blob, stale)
        own, spans = own_hulls(manifest, blob), {}
        closing = json.load(open(a.leave_out)).get(manifest["id"], []) if a.leave_out else []
        if any(i not in boxes for i in closing):
            raise ValueError("--leave-out names a prop that is not a solid one of this world")
        hulls, left = prop_hulls(world, manifest, boxes, own, spans, closing)
        left["free-for-all spawn inside a prop"] += clear_ffa(manifest, boxes)
        if not hulls and not stale and not a.allow_none:
            raise ValueError("no solid prop to add")
        blob = bake(manifest, blob, hulls)
        marked = {i for i, r in enumerate(world.get("props", [])) if "phys" in r}
        bodies = set_phys_props(manifest, world, own, spans, boxes, wrapped_clips(manifest, blob, boxes, marked))
    except ValueError as e:
        sys.exit("bake_prop_hulls: %s: %s" % (manifest["id"], e))
    with open(bin_path, "wb") as f:
        f.write(blob)
    with open(a.manifest, "w") as f:
        json.dump(manifest, f, indent=1, ensure_ascii="\\u" in text or text.isascii())
        f.write("\n" if text.endswith("\n") else "")
    print("%s: %d prop hulls, %d in all; %d bodies; %d stale own hulls gone; left out: %s" % (
        manifest["id"], len(hulls), manifest["collision"]["hull_count"], bodies, len(stale),
        ", ".join("%d %s" % (n, w) for w, n in left.items() if n) or "none"))


if __name__ == "__main__":
    main()
