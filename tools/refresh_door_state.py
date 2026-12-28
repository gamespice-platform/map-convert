#!/usr/bin/env python3 -P
"""Write each door's and button's start state and flags again from the map's own entity document, without a regen.

    tools/refresh_door_state.py [--check] <worlds/<id>/<id>.json>...

`gsbsp.movers.door_state` reads the entity's keys alone, and every world ships them in `<id>.doc.json`, so a change to its
rules needs no source .bsp and touches no geometry. Prints one line per changed mover. --check writes nothing and exits 1
when any world is out of date.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gsbsp import movers  # noqa: E402

CLASSES = ("func_door", "func_door_rotating", "func_button", "func_rot_button", "momentary_rot_button")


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
