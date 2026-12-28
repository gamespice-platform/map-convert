#!/usr/bin/env python3 -P
"""Write each door's and button's start state, flags and travel again from the map's own entity document, without a regen.

    tools/refresh_door_state.py [--check] <worlds/<id>/<id>.json>...

`gsbsp.movers.door_state` and `slide` read the entity's keys and its box, and every world ships both in `<id>.doc.json`, so a change to its
rules needs no source .bsp and touches no geometry. Prints one line per changed mover. --check writes nothing and exits 1
when any world is out of date.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gsbsp import movers  # noqa: E402

CLASSES = ("func_door", "func_door_rotating", "func_button", "func_rot_button", "momentary_rot_button")


def _travel(m, keys, world):
    """The slide of a func_door or func_button when it differs by more than the rounding of its box: {key: (old, new)}."""
    if keys["classname"] not in ("func_door", "func_button") or not m.get("mins"):
        return {}
    scale = float(world["units"]["metres_per_unit"])
    x, y, z = ((m["maxs"][k] - m["mins"][k]) / scale for k in range(3))
    now = movers.slide(keys, (x, z, y), scale)
    if abs(now["distance"] - m["distance"]) < 0.005:
        return {}
    now["travel_time"] = round(now["distance"] / m["speed"], 4) if m.get("speed") else 0.0
    return {k: (m.get(k), v) for k, v in now.items() if m.get(k) != v}


def refresh(world, doc):
    """[(entity, classname, targetname, {key: (old, new)})] of the movers of `world` now changed."""
    entities = {e["index"]: e for e in doc["entities"]}
    changed = []
    for m in world.get("movers") or []:
        if m.get("classname") not in CLASSES or m.get("entity") not in entities:
            continue
        e = entities[m["entity"]]
        keys = {**{k: v for k, v in e["pairs"]}, "classname": e["classname"]}
        if keys["classname"] != m["classname"]:
            raise ValueError("entity %s is a %s in the document and a %s in the world" % (m["entity"], keys["classname"], m["classname"]))
        now = movers.door_state(keys)
        diff = {k: (m.get(k), v) for k, v in now.items() if bool(m.get(k, k == "solid")) != v}
        diff.update(_travel(m, keys, world))
        if diff:
            m.update({k: v for k, (_old, v) in diff.items()})
            changed.append((m["entity"], m["classname"], m.get("targetname", ""), diff))
    return changed


def main(argv):
    from gsbsp import mesh
    check = "--check" in argv
    stale = 0
    for name in (a for a in argv if a != "--check"):
        path = Path(name)
        world = json.loads(path.read_text())
        changed = refresh(world, json.loads(path.with_suffix(".doc.json").read_text()))
        for entity, cls, target, diff in changed:
            print("%s: %d %s %s %s" % (path.stem, entity, cls, target or "-", " ".join("%s=%s" % (k, v) for k, (_o, v) in diff.items())))
        stale += bool(changed)
        if changed and not check:
            mesh.dump_manifest(world, str(path))
    print("%d world(s) %s" % (stale, "out of date" if check else "updated"))
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
