#!/usr/bin/env python3
"""Give an arena manifest's untagged spawns the side their source spawn class has.

    tools/tag_spawn_sides.py <maps/<id>/<id>.json> [--bsp <source.bsp> | --store <mapsrc store>]

A regen never re-runs the arena importer, so a manifest written before the importer tagged sides keeps one shared pool: the game splits it by position and check_spawns fails it `untagged`; `tools/sync_world_spawns.py` then copies that over the world's sides. This edits only the `team` of each spawn, and only when the manifest is an arena with no tag at all and the source gives both sides spawns. Each spawn takes the side of the nearest enabled team spawn of the source (over the ground first, as check_spawns matches them); one further than REACH from every team spawn stays in the shared pool.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

REACH = 384.0   # map units; the importer's padded spawns sit at most 256 (362 on the diagonal) beside the map's own


def tag(doc, source):
    """source is check_spawns.source_spawns' [(origin, side or None, disabled)]. Returns how many spawns were tagged."""
    spawns = doc.get("spawns") or []
    if doc.get("kind") != "arena" or any(s.get("team") for s in spawns):
        return 0
    live = [(at, side) for at, side, off in source if side and not off]
    if {side for _, side in live} < {"red", "blue"}:
        return 0
    n = 0
    for s in spawns:
        p = s["origin"]
        at, side = min(live, key=lambda e: (math.hypot(e[0][0] - p[0], e[0][2] - p[2]), abs(e[0][1] - p[1])))
        if math.hypot(at[0] - p[0], at[2] - p[2]) <= REACH:
            s["team"] = side
            n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest")
    ap.add_argument("--bsp", default="")
    ap.add_argument("--store", default=os.environ.get("GSBSP_STORE") or os.environ.get("GS_MAPSRC_STORE") or str(Path.home() / "mapsrc" / "store"))
    a = ap.parse_args(argv)
    path = Path(a.manifest)
    text = path.read_text()
    doc = json.loads(text)
    if doc.get("kind") != "arena" or any(s.get("team") for s in doc.get("spawns") or []):
        return 0
    import check_spawns as cs  # here: it pulls in the BSP reader, which only a manifest that needs tags should need
    bsp_path = a.bsp or cs.source_of(path.stem, Path(a.store), None)
    if not bsp_path:
        print("%s: no source, spawns left untagged" % path.stem)
        return 0
    from bsp_read import Bsp
    n = tag(doc, cs.source_spawns(Bsp(str(bsp_path)).load()))
    if n:
        path.write_text(json.dumps(doc, indent=1) + ("\n" if text.endswith("\n") else ""))
    print("%s: %d of %d spawns tagged from the source" % (path.stem, n, len(doc.get("spawns") or [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
