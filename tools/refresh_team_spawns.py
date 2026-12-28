#!/usr/bin/env python3 -P
"""Add the team spawns an arena manifest is missing, from the map's own entity document, without a regen.

    tools/refresh_team_spawns.py [--check] <maps/<id>/<id>.json>:<worlds/<id>/<id>.json>...

Attack/defend maps switch spawns on as points fall, and older imports dropped the ones that are off when a round starts
(`gsbsp.controlpoints.spawn_sides`). The world lists every spawn and `<id>.doc.json` its entity, so no source .bsp is needed. Missing ones
are appended with `later` set: a spawn already listed keeps its number and its place. Prints one line per changed map. --check writes
nothing and exits 1 when any map is out of date.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gsbsp import controlpoints as cps, reader, units  # noqa: E402

SAME_SPOT = 0.5   # metres: spawns snapped or nudged since the import still are the same spawn


def missing(manifest, world, doc):
    """The entries `manifest["spawns"]` lacks. A map without a list of its own, or without sides, gets none."""
    have = manifest.get("spawns") or []
    if not any(s.get("team") for s in have):
        return []
    entities = [dict(e.get("pairs") or [], classname=e["classname"]) for e in doc["entities"]]
    listed = [s for s in world.get("spawns") or [] if s.get("classname") == "info_player_teamspawn"]
    out = []
    for i, (side, later) in sorted(cps.spawn_sides(entities).items()):
        if not later or "origin" not in entities[i]:
            continue
        at = cps._at(reader.entity_vec(entities[i]), units.VISUAL, 0.0)
        record = min(listed, key=lambda s: math.dist(s["at"], at), default=None)
        if record is None or math.dist(record["at"], at) > 0.01:
            continue   # the world left it out: inside a brush, or outside the map
        origin = [round(c / units.VISUAL, 3) for c in at]
        if any(s.get("team") == side and math.dist(s["origin"], origin) * units.VISUAL < SAME_SPOT for s in have + out):
            continue
        out.append({"origin": origin, "yaw": record["yaw"], "team": side, "later": True})
    return out


def main(argv):
    check = "--check" in argv
    stale = 0
    for pair in (a for a in argv if a != "--check"):
        path, world = (Path(p) for p in pair.split(":"))
        text = path.read_text()
        manifest = json.loads(text)
        new = missing(manifest, json.loads(world.read_text()), json.loads(world.with_suffix(".doc.json").read_text()))
        if not new:
            continue
        stale += 1
        print("%s: %d red and %d blue spawns of later stages" % (path.stem, *(sum(s["team"] == t for s in new) for t in ("red", "blue"))))
        if not check:
            manifest["spawns"] = manifest["spawns"] + new
            indent = 1 if text.startswith("{\n \"") else 2 if text.startswith("{\n  \"") else "\t" if text.startswith("{\n\t") else None
            path.write_text(json.dumps(manifest, indent=indent, ensure_ascii=False) + ("\n" if text.endswith("\n") else ""))
    print("%d map(s) %s" % (stale, "out of date" if check else "updated"))
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
