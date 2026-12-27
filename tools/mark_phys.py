#!/usr/bin/env python3
"""Says which props of a converted map are physics bodies (`phys` on the world manifest's props, gsbsp/phys.py), without
its BSP: the entities come from the `<id>.doc.json` a regen leaves beside the world. A regen marks them by itself; this
is for a map converted before it did, and after a change to phys_models.tsv.

    python3 -P tools/mark_phys.py worlds/<id>/<id>.json [--game maps/<id>/<id>.json] [--boxes boxes.log] [--dry]

`--game`: the game's document, whose spawns and objectives must keep the props they stand on. A document whose static
prop boxes are `solid_props` rows also gets its `phys_props` here, which needs `--boxes` (tools/prop_boxes.gd) to tell
which rows are whose. One with a hull table gets them from bake_prop_hulls.py, or here (from the map's own hulls)
when nothing was baked. Idempotent, and writes only what changed.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bake_prop_hulls  # noqa: E402
from gsbsp import phys  # noqa: E402

ROW_NEAR = 0.02     # metres a `solid_props` row may be off the box it was rounded from


def measured(boxes):
    """{prop: {"box", "at", "yaw"}} of {prop: [[size, origin, basis x, y, z], ...]}."""
    out = {}
    for i, mine in boxes.items():
        if mine:
            lo, hi = bake_prop_hulls.extent([p for b in mine for p in bake_prop_hulls.corners(b)])
            out[i] = {"box": [b - a for a, b in zip(lo, hi)], "at": [(a + b) / 2.0 for a, b in zip(lo, hi)], "yaw": 0.0}
    return out


def row_drops(rows, boxes, bodies):
    """{prop: [indices of `rows`]} of the bodies. A row belongs to the prop one of whose boxes has its centre and height;
    one that a static prop's box also fits stays with the static one."""
    near = {}
    for n, row in enumerate(rows):
        near.setdefault(tuple(int(round(v / 0.1)) for v in row[:3]), []).append(n)

    def of(i):
        got = []
        for size, at, *_axes in boxes.get(i, ()):
            c = [int(round(v / 0.1)) for v in at]
            for x in (-1, 0, 1):
                for y in (-1, 0, 1):
                    for z in (-1, 0, 1):
                        got += [n for n in near.get((c[0] + x, c[1] + y, c[2] + z), ())
                                if all(abs(rows[n][k] - at[k]) <= ROW_NEAR for k in range(3)) and abs(rows[n][4] - size[1]) <= ROW_NEAR]
        return set(got)
    kept = set().union(*[of(i) for i in boxes if i not in bodies]) if boxes else set()
    return {i: sorted(of(i) - kept) for i in bodies}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("world")
    ap.add_argument("--game")
    ap.add_argument("--boxes")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    id = os.path.splitext(os.path.basename(a.world))[0]
    text = open(a.world, encoding="utf-8").read()
    world = json.loads(text)
    doc_path = a.world[:-len(".json")] + ".doc.json"
    entities = json.load(open(doc_path, encoding="utf-8"))["entities"] if os.path.exists(doc_path) else []
    if not entities:
        print("%s: no entities beside the world, models only" % id, file=sys.stderr)
    game_text = open(a.game, encoding="utf-8").read() if a.game else None
    game = json.loads(game_text) if a.game else {}
    legacy = "hull_count" in (game.get("collision") or {})
    boxes = {int(i): b for i, b in bake_prop_hulls.read_boxes(a.boxes, id).items()} if a.boxes else {}
    clear = phys.clear_points(world) + phys.clear_points(game, phys.UNIT if legacy else 1.0)
    left = phys.mark(world.get("props", []), entities, float(world.get("scale", phys.UNIT)), float(world.get("y0", 0.0)), clear,
                     measured=measured(boxes))
    rows = 0
    if legacy and not game["collision"].get("stock_prop_hulls"):
        with open(a.game[:-len(".json")] + ".bin", "rb") as f:
            rows = bake_prop_hulls.set_phys_props(game, world, bake_prop_hulls.own_hulls(game, f.read()))
    elif a.game and not legacy:
        game.pop("phys_props", None)
        bodies = {i for i, r in enumerate(world.get("props", [])) if "phys" in r}
        if bodies and game.get("solid_props") and not boxes:
            ap.error("%s has solid_props rows: --boxes says which are a body's" % a.game)
        made = phys.document_rows(world.get("props", []), row_drops(game.get("solid_props", []), boxes, bodies))
        rows = len(made)
        if made:
            after, old = next((k for k in ("solid_props", "props") if k in game), None), game
            game = {}
            for k, v in old.items():     # beside the rows it drops, where a reader looks for it
                game[k] = v
                if k == after:
                    game["phys_props"] = made
            game.setdefault("phys_props", made)
    out = json.dumps(world, sort_keys=True, separators=(",", ":")) + ("\n" if text.endswith("\n") else "")
    if out != text and not a.dry:
        with open(a.world, "w", encoding="utf-8") as f:
            f.write(out)
    if a.game and not a.dry and (rows or '"phys_props"' in game_text):
        out = json.dumps(game, indent=1, ensure_ascii="\\u" in game_text or game_text.isascii()) + ("\n" if game_text.endswith("\n") else "")
        if out != game_text:
            with open(a.game, "w", encoding="utf-8") as f:
                f.write(out)
    print("%s: %d bodies of %d props, %d rows in the game document; static: %s" % (
        id, left.pop("phys"), len(world.get("props", [])), rows, ", ".join("%d %s" % (n, w) for w, n in sorted(left.items(), key=lambda t: -t[1])) or "none"))


if __name__ == "__main__":
    main()
