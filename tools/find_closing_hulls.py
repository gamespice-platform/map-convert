#!/usr/bin/env python3
"""Names the props whose baked hulls (tools/bake_prop_hulls.py) stand on the bot routes a map lost.

game-fatal-contact tools/route_breaks.tscn walks the routes on the map without the hulls (`-- <id>`), then says where
each is cut on the map with them (`-- --against=res://<file>`: BREAK lines). This lists, per map, the props a player on
those stretches would touch, by how many cuts each stands on, and the smallest greedy set that touches them all.

    python3 -P tools/find_closing_hulls.py --worlds worlds --boxes boxes.log --breaks breaks.log [--leave-out leave.json]

Look at the model before leaving a prop out: when it has an opening the stand-in box fills, the box is what is wrong.
"""

import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bake_prop_hulls as bph  # noqa: E402

REACH = 0.6      # metres from the walked line: a body's radius plus the nav mesh cell
FEET, HEAD = 0.1, 1.6


def on(box, p):
    """Whether a body walking through p (metres, on the floor) comes within REACH of the box."""
    half = (REACH, (HEAD - FEET) / 2.0, REACH)
    grow = [sum(abs(axis[i]) * half[i] for i in range(3)) for axis in box[2:5]]
    return bph.inside(box, (p[0], p[1] + FEET + half[1], p[2]), grow)


def closers(boxes, breaks, skip=()):
    """[set of the props on it] for each stretch in `breaks`."""
    return [{i for i, bs in boxes.items() if i not in skip and any(on(b, p) for b in bs for p in line)} for line in breaks]


def greedy(sets):
    """(props that together touch every stretch any prop touches, how many stretches none does)."""
    left, out = [s for s in sets if s], []
    while left:
        best = max(sorted(set().union(*left)), key=lambda i: sum(i in s for s in left))
        out.append(best)
        left = [s for s in left if best not in s]
    return out, sum(not s for s in sets)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--worlds", required=True, help="folder with <id>/<id>.json")
    ap.add_argument("--boxes", required=True, nargs="+")
    ap.add_argument("--breaks", required=True)
    ap.add_argument("--leave-out", help="the list the baker used: those props have no hull")
    ap.add_argument("--top", type=int, default=12)
    a = ap.parse_args()
    leave = json.load(open(a.leave_out)) if a.leave_out else {}
    for line in open(a.breaks, encoding="utf-8", errors="replace"):
        if not line.startswith("BREAK {"):
            continue
        row = json.loads(line[6:])
        id, boxes = row["id"], None
        for path in a.boxes:
            try:
                boxes = bph.read_boxes(path, id) or boxes
            except ValueError:
                pass
        if boxes is None:
            sys.exit("find_closing_hulls: no boxes for %s" % id)
        props = json.load(open(os.path.join(a.worlds, id, id + ".json")))["props"]
        sets = closers(boxes, row["breaks"], set(leave.get(id, [])))
        need, bare = greedy(sets)
        print("%s: %d of %d routes lost, %d cuts, %d on no prop; smallest set %s" % (
            id, row["lost"], row["routes"], len(sets), bare, json.dumps(need)))
        for i, n in collections.Counter(i for s in sets for i in s).most_common(a.top):
            rec = props[i]
            print("  %4d cuts  prop %d  %s for %s, %d boxes, at %s" % (
                n, i, rec.get("stand_in"), os.path.basename(rec.get("model", "?")), len(boxes[i]),
                [round(v, 1) for v in rec["at"]]))


if __name__ == "__main__":
    main()
