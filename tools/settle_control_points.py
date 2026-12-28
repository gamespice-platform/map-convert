#!/usr/bin/env python3 -P
"""Lift control points out of solid in an arena manifest, back to where the source put them.

    tools/settle_control_points.py <maps/<id>/<id>.json> <worlds/<id>/<id>.json>

The arena importer moves a point with no brush floor under it onto the nearest floor. A point the mapper stood on a prop
(dod_sturm's flag on the plaza fountain) then ends inside that prop's collision. Such a point takes the position `regen` wrote
to the world (the source entity's own, metres) when that one is open and has a floor; every other point is left alone.

The world also says who owns each point and where it stands in the line (`match_sides`): an arena manifest written before
the orientation rules were settled can have the two ends the other way round from the world's own barriers and spawns.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SCALE = 0.01905
CHEST = 36.0      # check_control_points' standing height
MAX_DROP = 128.0  # ... and how far below a point its floor may be


def settle(doc, world, open_at):
    """Moved point ids. `open_at(position)` says a point there is out of solid with a floor under it."""
    source = {p.get("id"): p["position"] for p in world.get("control_points") or []}
    moved = []
    for p in doc.get("control_points") or []:
        if open_at(p["position"]) or p.get("id") not in source:
            continue
        to = [round(v / SCALE, 3) for v in source[p["id"]]]
        if not open_at(to):
            continue
        p["position"] = to
        p["origin"] = list(to)
        moved.append(p["id"])
    return moved


def match_sides(doc, world):
    """Ids of the points whose `owner` or `order` now follows the world's. Both files must hold the same points, else nothing changes."""
    points = doc.get("control_points") or []
    source = {p.get("id"): p for p in world.get("control_points") or []}
    if not points or {p.get("id") for p in points} != set(source) or len(points) != len(source):
        return []
    # One defender owning the whole line says nothing about which end the attackers start from, so the world's order is no better than the
    # manifest's; when both name the same defender the manifest stays.
    sides = [{p.get("owner") for p in line if p.get("owner")} for line in (points, source.values())]
    if len(sides[1]) == 1 and sides[0] == sides[1]:
        return []
    changed = []
    for p in points:
        to = {k: source[p["id"]][k] for k in ("owner", "order") if k in source[p["id"]]}
        if any(p.get(k) != v for k, v in to.items()):
            p.update(to)
            changed.append(p["id"])
    if changed:
        points.sort(key=lambda p: (p.get("order", 0), p.get("index", 0)))
    return changed


def main(maps_json, world_json):
    path = Path(maps_json)
    doc = json.loads(path.read_text())
    if not doc.get("control_points"):
        return 0
    import check_playable as cp  # noqa: PLC0415  (needs the converted map's .bin)
    import check_spawns as cs  # noqa: PLC0415
    m = cp.Map(path.stem, doc, path.with_suffix(".bin").read_bytes())

    def open_at(at):
        floor = cs.floor_under(m, [at[0], at[1] + 8, at[2]])
        return not m.in_solid([at[0], at[1] + CHEST, at[2]]) and floor is not None and at[1] - floor <= MAX_DROP

    world = json.loads(Path(world_json).read_text())
    moved = settle(doc, world, open_at)
    sides = match_sides(doc, world)
    if moved or sides:
        path.write_text(json.dumps(doc, indent=1))
    print(f"{path}: control points moved out of solid: {moved}, owner or order from the world: {sides}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
