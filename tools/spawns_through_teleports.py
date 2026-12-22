#!/usr/bin/env python3 -P
"""Move team spawns out of a sealed holding room, through the room's own teleports.

    tools/spawns_through_teleports.py <maps/<id>/<id>.json> <worlds/<id>/<id>.json> [--bsp FILE]

Some maps (wn71) spawn a team in a box over trigger_teleports that the map's scripts enable per side. The arena manifest
turns those into respawn pits, so the player falls into one, respawns in the box and never leaves. A spawn over such a pit
(check_spawns.over_pit) with a teleport that has a named destination at the same spot moves to a destination: enabled
teleports first, then disabled ones (a script's other landing choice), spread over distinct destinations, set down on the
floor under them, and only to one that is open and not over a pit itself. Every other spawn is left alone. A teleport the map's own
logic kills (strand's `tele_base`, gone at the siren) is setup-phase only: its pits are dropped first and its spawns stay where the
mapper put them. The manifest is rewritten; sync_world_spawns.py
then copies it into the world.
"""
import argparse
import itertools
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
cs = None  # check_spawns, loaded only for a world with teleports: it needs the shared BSP reader

SCALE = 0.01905
REACH = 1024.0  # map units, horizontal: the teleports of one holding room
BELOW = 96.0    # a teleport's top may lie this far under the spawn's feet, or CHEST over them


def _load():
    global cs
    import check_spawns as cs  # noqa: PLC0415


def volumes(world):
    """The world's teleports with a destination, boxed in map units from their axial planes."""
    dests, out = world.get("destinations") or {}, []
    for v in world.get("volumes") or []:
        d = dests.get(v.get("target", ""))
        if v.get("kind") != "teleport" or not d:
            continue
        for planes in v.get("brushes") or []:
            lo, hi = [None] * 3, [None] * 3
            for p in planes:
                for a in range(3):
                    if abs(p[a]) > 0.999:
                        (hi if p[a] > 0 else lo)[a] = p[3] / p[a] / SCALE
            if None not in lo and None not in hi:
                out.append({"min": lo, "max": hi, "disabled": bool(v.get("disabled")), "target": v["target"],
                            "at": [c / SCALE for c in d["at"]], "yaw": d.get("yaw", 0.0)})
    return out


def apart(v, p):
    return math.hypot(*(max(v["min"][a] - p[a], 0.0, p[a] - v["max"][a]) for a in (0, 2)))


def killed(logic):
    """Lower-case targetnames that any output in `logic` (the world's .doc.json) sends Kill to."""
    out, stack = set(), [logic]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if str(o.get("input", "")).lower() == "kill" and o.get("target"):
                out.add(str(o["target"]).lower())
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    return out


def bounds(planes):
    """(min, max) in map units of a convex brush from its planes (nx, ny, nz, d in metres), turned ones too; None if empty."""
    def cross(a, b):
        return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

    pts = []
    for a, b, c in itertools.combinations(planes, 3):
        bc, ca, ab = cross(b, c), cross(c, a), cross(a, b)
        det = sum(a[i] * bc[i] for i in range(3))
        if abs(det) < 1e-6:
            continue
        q = [(a[3] * bc[i] + b[3] * ca[i] + c[3] * ab[i]) / det for i in range(3)]
        if all(sum(p[i] * q[i] for i in range(3)) <= p[3] + 1e-4 for p in planes):
            pts.append([v / SCALE for v in q])
    return ([min(q[i] for q in pts) for i in range(3)], [max(q[i] for q in pts) for i in range(3)]) if pts else None


def drop_dead(doc, world, dead):
    """Drop the manifest's RESPAWN zones (and their `respawn_volumes`, source axes x, y, up) centred on a teleport named in
    `dead`; returns how many zones."""
    tele = [box for v in world.get("volumes") or []
            if v.get("kind") == "teleport" and str(v.get("targetname") or "").lower() in dead
            for box in map(bounds, v.get("brushes") or []) if box]

    def on(lo, hi):
        c = [(lo[a] + hi[a]) / 2 for a in range(3)]
        return any(all(low[a] <= c[a] <= high[a] for a in (0, 2))
                   and lo[1] <= high[1] + 1 and hi[1] >= low[1] - 1 for low, high in tele)

    zones = doc.get("zones") or []
    keep = [z for z in zones if not (z.get("kind") == "RESPAWN" and "min" in z and not z.get("destination") and on(z["min"], z["max"]))]
    if len(keep) == len(zones):
        return 0
    doc["zones"] = keep
    if doc.get("respawn_volumes"):
        doc["respawn_volumes"] = [r for r in doc["respawn_volumes"]
                                  if not on((r["min"][0], r["min"][2], -r["max"][1]), (r["max"][0], r["max"][2], -r["min"][1]))]
    return len(zones) - len(keep)


def move(m, world, doors=(), limit=20000):
    """Rewrite m.doc["spawns"] in place; returns how many moved."""
    _load()
    tele, flood = volumes(world), cs.Flood(m, limit, doors)
    used, moved = {}, 0
    for s in m.doc.get("spawns") or []:
        p = s["origin"]
        if cs.over_pit(m, p) is None:
            continue
        under = [v for v in tele if -BELOW <= v["max"][cs.UP] - p[cs.UP] <= cs.CHEST]
        if not any(apart(v, p) <= cs.STEP for v in under):
            continue
        near = sorted((v for v in under if apart(v, p) <= REACH),
                      key=lambda v: (v["disabled"], used.get(v["target"], 0), apart(v, p), v["target"]))
        for v in near:
            q = list(v["at"])
            floor = cs.floor_under(m, q)  # a destination hangs in the air (the player drops in); a spawn stands on the floor
            if floor is not None and q[cs.UP] - floor > 1.0:
                q[cs.UP] = floor + 1.0
            chest = [q[0], q[cs.UP] + cs.CHEST, q[2]]
            if m.in_solid(chest) or cs.over_pit(m, q) is not None or not flood.open_from(chest):
                continue
            turns = [(v["yaw"] + t) % 360 for t in (0, 90, 270, 180)]
            s["origin"] = [round(c, 2) for c in q]
            s["yaw"] = next((y for y in turns if not cs.facing_wall(m, q, y, cs.STEP)), v["yaw"])
            used[v["target"]] = used.get(v["target"], 0) + 1
            moved += 1
            break
    return moved


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest", type=Path)
    ap.add_argument("world", type=Path)
    ap.add_argument("--bsp", default="", help="the source map, for its doors")
    a = ap.parse_args(argv)
    world = json.loads(a.world.read_text())
    if not any(v.get("kind") == "teleport" for v in world.get("volumes") or []):
        return 0
    _load()
    doc = json.loads(a.manifest.read_text())
    logic = a.world.with_suffix(".doc.json")
    dropped = drop_dead(doc, world, killed(json.loads(logic.read_text())) if logic.is_file() else set())
    m = cs.cp.Map(a.manifest.stem, doc, a.manifest.with_suffix(".bin").read_bytes())
    doors = ()
    if a.bsp:
        from bsp_read import Bsp
        doors = cs.door_boxes(Bsp(a.bsp).load())
    n = move(m, world, doors)
    if n or dropped:
        a.manifest.write_text(json.dumps(doc, indent=1))
    if n:
        print("%s: %d spawns moved through their teleports" % (a.manifest.stem, n))
    if dropped:
        print("%s: %d pits of script-killed teleports dropped" % (a.manifest.stem, dropped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
