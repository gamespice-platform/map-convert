#!/usr/bin/env python3
"""Trim a stand-in's box out of a spawn doorway it seals: `clear_spawn_exits.py <world.json>`.

A prop's measured box is its render hull, a little bigger than what the original collides with, so a machine beside a spawn
door can leave no lane for the player (cp-train's generator, 0.2 m). Only a doorway with no free lane is touched, and only by
boxes that reach at most MAX_TRIM into it: those get a `collide` box ending at the corridor. tools/check_spawn_exits.gd is the
check with the collision the game builds; the figures here are its.
"""

import json
import math
import sys

NEAR = 16.0
BODY_W, BODY_H = 0.6, 1.4
STEP_UP = 0.35
REACH = 1.2
CLEAR = REACH + BODY_W / 2 + 0.03  # how far from the door's middle the walking body gets
MAX_TRIM = 0.5
SOLID = (2, 3, 6)


def aabb(rec):
    """(lo, hi) of a solid stand-in's box when it stands square to the axes, else None."""
    b = rec.get("collide", rec.get("bounds"))
    if not rec.get("stand_in") or "follows" in rec or int(rec.get("solid", 0)) not in SOLID or not isinstance(b, dict):
        return None
    yaw = float(b.get("yaw", 0.0)) % 180.0
    if min(yaw, 180.0 - yaw, abs(yaw - 90.0)) > 0.5:
        return None
    sx, sy, sz = b["box"]
    if abs(yaw - 90.0) <= 0.5:
        sx, sz = sz, sx
    at = b["at"]
    return ([at[0] - sx / 2, at[1] - sy / 2, at[2] - sz / 2], [at[0] + sx / 2, at[1] + sy / 2, at[2] + sz / 2])


def lane_free(lo, hi, wide, boxes):
    """Whether a body fits past every box somewhere across the doorway."""
    thin = 2 - wide
    mid = (lo[thin] + hi[thin]) / 2
    y0 = lo[1] + STEP_UP
    y = y0
    while y <= max(hi[1] - BODY_H, y0) + 0.001:
        at = lo[wide] + BODY_W / 2 + 0.02
        first = True
        while first or at <= hi[wide] - BODY_W / 2 - 0.02:
            first = False
            if not any(b[0][wide] < at + BODY_W / 2 and b[1][wide] > at - BODY_W / 2 and b[0][1] < y + BODY_H and b[1][1] > y
                       and b[0][thin] < mid + CLEAR - 0.03 and b[1][thin] > mid - CLEAR + 0.03 for b in boxes):
                return True
            at += 0.15
        y += 0.1
    return False


def clear(doc):
    """Edit `doc`'s props in place; the number of boxes trimmed."""
    spawns = [s.get("position", s.get("at", s.get("origin"))) for s in doc.get("spawns", [])]
    trimmed = 0
    for m in doc.get("movers", []):
        if not str(m.get("classname", "")).startswith("func_door") or not m.get("solid", True) or "mins" not in m:
            continue
        lo, hi = m["mins"], m["maxs"]
        if hi[1] - lo[1] < BODY_H or max(hi[0] - lo[0], hi[2] - lo[2]) < BODY_W + 0.2:
            continue
        centre = [(lo[i] + hi[i]) / 2 for i in range(3)]
        if not any(s and math.dist(s, centre) < NEAR for s in spawns):
            continue
        thin = 0 if hi[0] - lo[0] < hi[2] - lo[2] else 2
        wide = 2 - thin
        solid = [(rec, box) for rec in doc.get("props", []) for box in [aabb(rec)] if box]
        if lane_free(lo, hi, wide, [b for _, b in solid]):
            continue
        cuts = {}
        for rec, (blo, bhi) in solid:
            if not (blo[wide] < hi[wide] and bhi[wide] > lo[wide] and blo[1] < lo[1] + STEP_UP + BODY_H and bhi[1] > lo[1] + STEP_UP):
                continue
            side = 1 if blo[thin] >= centre[thin] else -1 if bhi[thin] <= centre[thin] else 0
            near = blo[thin] if side > 0 else bhi[thin]
            cut = CLEAR - side * (near - centre[thin])
            if side and 0.0 < cut <= MAX_TRIM and cut < (bhi[thin] - blo[thin]) / 2:
                nlo, nhi = list(blo), list(bhi)
                (nlo if side > 0 else nhi)[thin] += side * cut
                cuts[id(rec)] = (rec, (nlo, nhi))
        # leave the doorway alone unless trimming actually opens it
        after = [cuts[id(r)][1] if id(r) in cuts else b for r, b in solid]
        if not cuts or not lane_free(lo, hi, wide, after):
            continue
        for rec, (nlo, nhi) in cuts.values():
            b = rec.get("collide", rec.get("bounds"))
            yaw = float(b.get("yaw", 0.0))
            size = [round(nhi[i] - nlo[i], 4) for i in range(3)]
            if abs(yaw % 180.0 - 90.0) <= 0.5:
                size[0], size[2] = size[2], size[0]
            rec["collide"] = {"at": [round((nlo[i] + nhi[i]) / 2, 4) for i in range(3)], "box": size, "yaw": yaw}
            trimmed += 1
    return trimmed


def main(argv):
    path = argv[1]
    with open(path, encoding="utf-8") as f:
        text = f.read()
    doc = json.loads(text)
    n = clear(doc)
    if n:
        indent = 1 if text.startswith("{\n") else None
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=indent, separators=None if indent else (",", ":"), sort_keys=False)
        print("%s: %d prop box(es) trimmed out of a spawn doorway" % (path, n))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
