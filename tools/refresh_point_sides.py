#!/usr/bin/env python3 -P
"""Write which side each control point belongs to, and its place in the line, again from the map's own entity document, without a regen.

    tools/refresh_point_sides.py [--check] <worlds/<id>/<id>.json>...

`gsbsp.controlpoints.orient_points` needs the point and spawn entities alone, and every world ships them in `<id>.doc.json`, so a change to
its rules needs no source .bsp. Positions stay as they are. Prints one line per changed point. --check writes nothing and exits 1 when any
world is out of date. Run `tools/settle_control_points.py` on the arena manifest afterwards: it takes the sides from the world.
"""
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gsbsp import controlpoints as cps, reader, units  # noqa: E402


def _entity_at(point, entities):
    """The number of the one point entity that stands over or under it, or None."""
    at = point["position"]
    found = []
    for i, e in enumerate(entities):
        if e["classname"] in cps.POINT_CLASSES and "origin" in e:
            x, _y, z = cps._at(reader.entity_vec(e), units.VISUAL, 0.0)
            if abs(x - at[0]) < 0.01 and abs(z - at[2]) < 0.01:
                found.append(i)
    return found[0] if len(found) == 1 else None


def refresh(world, doc):
    """[(id, name, {key: (old, new)})] of the points of `world` now changed. A world with a point no entity stands for is left alone."""
    entities = [dict(e.get("pairs") or [], classname=e["classname"]) for e in doc["entities"]]
    points = [dict(p) for p in world.get("control_points") or []]
    for p in points:
        if "entity" not in p:   # a world converted before points named their entity
            p["entity"] = _entity_at(p, entities)
    if not points or any(p["entity"] is None or p["entity"] >= len(entities)
                         or entities[p["entity"]]["classname"] not in cps.POINT_CLASSES for p in points):
        return []
    dod = any(entities[p["entity"]]["classname"] == "dod_control_point" for p in points)
    listed = next((e["cpr_cp_names"].split() for e in entities if e["classname"] == "team_control_point_round" and e.get("cpr_cp_names")), [])
    owners = cps.DOD_OWNERS if dod else cps.TEAMSPAWN_TEAMS
    fresh = []
    for p in points:
        e = entities[p["entity"]]
        name = e.get("targetname", "")
        fresh.append(dict(p, owner=owners.get(str(e.get("point_default_owner", "")).strip(), ""),
                          order=listed.index(name) if name in listed else p.get("index", p["id"])))
    cps.orient_points(fresh, cps.team_spawns(types.SimpleNamespace(entities=entities)), by_axis=not listed and dod)
    fresh.sort(key=lambda p: (p["order"], p.get("index", p["id"])))
    changed = []
    was = {p["id"]: p for p in world["control_points"]}
    for rank, p in enumerate(fresh):
        p["order"] = rank
        diff = {k: (was[p["id"]].get(k), p[k]) for k in ("owner", "order", "entity") if was[p["id"]].get(k) != p[k]}
        if diff:
            changed.append((p["id"], p.get("name", ""), diff))
    if changed:
        world["control_points"] = fresh
    return changed


def main(argv):
    from gsbsp import mesh
    check = "--check" in argv
    stale = 0
    for name in (a for a in argv if a != "--check"):
        path = Path(name)
        world = json.loads(path.read_text())
        changed = refresh(world, json.loads(path.with_suffix(".doc.json").read_text()))
        for point, label, diff in changed:
            print("%s: %s %s %s" % (path.stem, point, label or "-", " ".join("%s=%r(was %r)" % (k, new, old) for k, (old, new) in diff.items())))
        stale += bool(changed)
        if changed and not check:
            mesh.dump_manifest(world, str(path))
    print("%d world(s) %s" % (stale, "out of date" if check else "updated"))
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
