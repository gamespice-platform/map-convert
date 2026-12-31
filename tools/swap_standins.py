#!/usr/bin/env python3
"""Redraw the props whose stand-in is not a free work (CC0, MIT, public domain) with one that is.

    python3 -P tools/swap_standins.py [--check] [--stairs] [--model-store DIR] <world root or manifest.json> ...

A maps repository whose stores pack may hold only free works (tools/build_stores_slice.py) loses every CC BY model, and the
props that draw one come out as plain boxes. FC may ship those models with credit, so the shared picks stay as they are and this
runs on the written worlds instead: rules/models/free_standins.tsv names the free models for an original, the one
that fills the original's box best is drawn, and an original with no row takes the nearest free model of its category. Rewrites the manifest, credits.json
and CREDITS.md; a world with nothing to swap is not touched. A prop the name table drew as the wrong kind of thing (a closed door in an
open door frame, a tree for a street lamp) is redrawn too, from rules/models/kind_standins.tsv: a converted world does not have to be
converted again for a new row there. So is a library model that leaves its original's box half empty, from rules/models/refit_standins.tsv. A staircase whose
quarter turns changed in picks.tsv is turned to climb the right way; --stairs does only
that, for a maps repository that ships CC BY models with their credit. --check only lists the stand-ins that are not free (exit 1 when any is).
"""
import argparse
import collections
import glob
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gsbsp import kinds, licence, mesh, modeldims, modelmap, propfit, ramps, standins  # noqa: E402

RULES = os.path.join(modelmap.RULES, "free_standins.tsv")


def manifests(paths):
    """The world manifests under `paths` (a manifest itself, or a folder of <pack>/<id>.json)."""
    out = []
    for p in paths:
        found = [p] if p.endswith(".json") else sorted(glob.glob(os.path.join(p, "*", "*.json")))
        out += [f for f in found if not re.search(r"\.(doc|coverage|mappings)\.json$|credits\.json$", f)]
    return out


def not_free(doc):
    """The stand-ins of a manifest whose licence is not a free one."""
    return {r["stand_in"] for r in doc.get("licence", {}).get("model_stand_ins", []) if r.get("licence") not in kinds.FREE}


def choose(model, table, lib, cats, dims):
    """(library record, size, turns) of the free stand-in for `model`."""
    cat, size = modelmap.target(model, cats, dims)[:2]
    if size is None:
        raise ValueError("%s has no measured size" % model)
    key = model.replace("models/", "", 1)
    row = next((ms for rx, ms, _ in table if rx.search(key)), None)
    if row:
        m = max(row, key=lambda r: kinds.drawn_side(size, r, model))
        scale, turns = modelmap.match(size, m, model)[1:]
    else:
        got = cat and modelmap.pick(model, size, cat, [m for m in lib.values() if m["licence"] in kinds.FREE])
        if not got:
            raise ValueError("%s has no row in %s and no free model of its category" % (model, os.path.basename(RULES)))
        m, scale, turns = got[:3]
    return m, round(scale * max(m["dims"]), 4), turns


def old_turns(rec, picks):
    """The quarter turns the record's yaw already holds for the stand-in it had."""
    b = rec.get("collide", rec.get("bounds"))
    if isinstance(b, dict) and "yaw" in b:
        q = (rec.get("yaw", 0.0) - b["yaw"]) / 90.0
        if abs(q - round(q)) < 0.02:
            return int(round(q)) % 4
    return int((picks.get(rec["model"]) or {}).get("turns", 0))


def swap(doc, table, lib, cats, dims, picks, store=None):
    """Swaps in place; returns {original model: (old stand-in, new stand-in, props)}."""
    bad = not_free(doc)
    if not bad:
        return {}
    done, touched, chosen, rows = {}, [], {}, {}
    for rec in doc.get("props", []):
        if rec.get("stand_in") not in bad:
            continue
        model = rec["model"]
        if model not in chosen:
            chosen[model] = choose(model, table, lib, cats, dims)
        m, size, turns = chosen[model]
        new = "lib/" + m["id"]
        done[model] = (rec["stand_in"], new, done.get(model, (0, 0, 0))[2] + 1)
        rows[new] = m
        rec["yaw"] = round((rec.get("yaw", 0.0) + 90.0 * (turns - old_turns(rec, picks))) % 360.0, 2)
        rec["stand_in"], rec["size"] = new, size
        for k in ("misfit", "stretch"):
            rec.pop(k, None)
        touched.append(rec)
    propfit.mark_stretch(touched, standins.standin_dims)
    _credit(doc, touched, done, rows, bad, store)
    return done


def _credit(doc, touched, done, rows, old, store):
    """The licence block after a swap: `done` {original: (old, new, props)}, `rows` {new stand-in: library record}, `old` the ids swapped out."""
    block = doc["licence"]
    for r in block.get("models", []):
        if r["model"] in done:
            r["stand_in"] = done[r["model"]][1]
    count = collections.Counter(done[r["model"]][1] for r in touched)
    keep = {r["stand_in"]: r for r in block["model_stand_ins"]}
    left = {p.get("stand_in") for p in doc["props"]}
    for sid in old - left:
        keep.pop(sid, None)
    for sid, n in collections.Counter(done[r["model"]][0] for r in touched).items():
        if sid in keep and "count" in keep[sid]:
            keep[sid]["count"] = max(0, keep[sid]["count"] - n)
    for sid, n in count.items():
        if sid in keep:
            keep[sid]["count"] = keep[sid].get("count", 0) + n
            continue
        m = rows[sid]
        r = {k: m[k] for k in ("author", "licence", "source", "url", "file")}
        keep[sid] = dict(r, stand_in=sid, count=n, files=[])
        if store:
            keep[sid]["store_file"] = modelmap.ship(m, store)
    block["model_stand_ins"] = [keep[k] for k in sorted(keep)]


def unlisted(doc):
    """Name a `licence.models` listing for what it draws once its library row is gone and no prop uses it: a swap repoints
    placed props only, so a door mover's old model stayed listed under an id nothing ships. Returns the models renamed."""
    block = doc.get("licence", {})
    held = {r.get("stand_in") for r in block.get("model_stand_ins", [])} | {p.get("stand_in") for p in doc.get("props", [])}
    gone = []
    for r in block.get("models", []):
        sid = str(r.get("stand_in", ""))
        if sid.startswith("lib/") and sid not in held:
            r["stand_in"] = "placeholder_box"
            gone.append(r["model"])
    return gone


def wrong_kind(rec, table):
    """Whether the name table drew `rec` as a kind of thing kind_standins.tsv has a better model for."""
    sid = rec.get("stand_in") or ""
    if not sid or sid.startswith(("lib/", "own_")) or "box" in rec or rec.get("sky3d") or "tile" in rec and any(rec.get("tilt") or ()):
        return False
    key = rec["model"].replace("models/", "", 1)
    return any(r[0].search(key) for r in table)


def _seat(rec, measured):
    """Moves an upright record from the original's origin to the middle of its foot, which is where a library model stands, and
    gives one without a box its measured `bounds`. Returns the entity's own yaw."""
    b = rec.get("collide", rec.get("bounds"))
    boxed = isinstance(b, dict) and "at" in b and "box" in b
    yaw = b.get("yaw", rec.get("yaw", 0.0)) if boxed else rec.get("yaw", 0.0)
    if any(rec.get("tilt") or ()):
        return yaw
    if not boxed and measured:
        k, a, c = rec.get("scale", 1.0), math.radians(yaw), measured["centre"]
        x, z, at = c[0] * k, -c[2] * k, rec["at"]
        b = {"at": [round(at[0] + x * math.cos(a) - z * math.sin(a), 4), round(at[1] + c[1] * k, 4),
                    round(at[2] - x * math.sin(a) - z * math.cos(a), 4)], "box": [round(v * k, 3) for v in measured["size"]], "yaw": yaw}
        if "collide" not in rec:
            rec["bounds"] = b
        boxed = True
    if boxed:
        rec["at"] = [b["at"][0], round(b["at"][1] - b["box"][1] / 2.0, 4), b["at"][2]]
    return yaw


def right_kinds(doc, table, store=None):
    """Swaps in place what `wrong_kind` finds, and no record moves in the list (others name props by index);
    returns {original model: (old stand-in, new stand-in, props)}."""
    done, touched, chosen, rows = {}, [], {}, {}
    for rec in doc.get("props", []):
        if not wrong_kind(rec, table):
            continue
        model = rec["model"]
        if "tile" in rec or chosen.get(model, (None,))[0] is None:
            measured = None if "tile" in rec else standins._listed_measure(model)     # one of a row fills its share, which is its box
            b = rec.get("collide", rec.get("bounds"))
            if measured is None and isinstance(b, dict) and "box" in b and not any(rec.get("tilt") or ()):
                measured = {"size": [v / rec.get("scale", 1.0) for v in b["box"]], "centre": None}
            chosen[model] = kinds.choose(model, table, measured and measured["size"]), measured
        got, measured = chosen[model]
        if got is None:
            continue
        m, size, turns = got
        new = "lib/" + m["id"]
        yaw = _seat(rec, measured if measured and measured["centre"] else None)
        done[model] = (rec["stand_in"], new, done.get(model, (0, 0, 0))[2] + 1)
        rows[new] = m
        rec.update(stand_in=new, size=size, shape=True, yaw=round((yaw + 90.0 * turns) % 360.0, 2))
        for k in ("misfit", "stretch"):
            rec.pop(k, None)
        touched.append(rec)
    propfit.mark_stretch(touched, standins.standin_dims)
    if touched:
        _credit(doc, touched, done, rows, {v[0] for v in done.values()}, store)
    return done


def refit(doc, table, picks, store=None):
    """Swaps in place the library stand-ins `table` (refit_standins.tsv) has a better shaped model for; returns
    {original model: (old stand-in, new stand-in, props)}. A leaning prop is left alone when the new model needs another quarter
    turn than the old one: its yaw is not the axis to turn it about. One of a row (`tile`) draws the model that fills its share."""
    done, touched, rows = {}, [], {}
    for rec in doc.get("props", []):
        old = rec.get("stand_in") or ""
        if not old.startswith("lib/") or "box" in rec or rec.get("sky3d") or "tile" in rec and any(rec.get("tilt") or ()):
            continue
        model, b = rec["model"], rec.get("collide", rec.get("bounds"))
        measured = None if "tile" in rec else standins._listed_measure(model)     # one of a row fills its share, which is its box
        size = measured["size"] if measured else [v / rec.get("scale", 1.0) for v in b["box"]] if isinstance(b, dict) and "box" in b else None
        got = size and kinds.choose(model, table, size)
        if not got or "lib/" + got[0]["id"] == old:
            continue
        m, side, turns = got
        turn = (turns - old_turns(rec, picks)) % 4
        if turn and any(rec.get("tilt") or ()):
            continue
        new = "lib/" + m["id"]
        done[model] = (old, new, done.get(model, (0, 0, 0))[2] + 1)
        rows[new] = m
        rec.update(stand_in=new, size=side, yaw=round((rec.get("yaw", 0.0) + 90.0 * turn) % 360.0, 2))
        for k in ("misfit", "stretch"):
            rec.pop(k, None)
        touched.append(rec)
    propfit.mark_stretch(touched, standins.standin_dims)
    if touched:
        _credit(doc, touched, done, rows, {v[0] for v in done.values()}, store)
    return done


def turned(doc, picks):
    """Turns in place the staircases (`ramps.WALK_RAMPS`) whose pick got other quarter turns since the world was written, so each climbs
    the way the original does; returns {original model: (stand-in, stand-in, props)}. A leaning one is left alone."""
    done = {}
    for rec in doc.get("props", []):
        name, b = rec.get("stand_in"), rec.get("collide", rec.get("bounds"))
        pick = picks.get(rec["model"]) or {}
        if name not in ramps.WALK_RAMPS or pick.get("stand_in") != name or not isinstance(b, dict) or "yaw" not in b or any(rec.get("tilt") or ()):
            continue
        turn = (int(pick.get("turns", 0)) - old_turns(rec, picks)) % 4
        if turn:
            rec["yaw"] = round((rec.get("yaw", 0.0) + 90.0 * turn) % 360.0, 2)
            done[rec["model"]] = (name, name, done.get(rec["model"], (0, 0, 0))[2] + 1)
    return done


def write(doc, path):
    """The manifest and the two credit files beside it, as regen writes them."""
    mesh.dump_manifest(doc, path)
    folder = os.path.dirname(os.path.abspath(path))
    credit = doc.get("credit", {})
    with open(os.path.join(folder, "credits.json"), "w", encoding="utf-8") as f:
        json.dump({"map": {k: credit.get(k, "") for k in ("author", "page", "licence")}, "works": licence.credits_list(doc)}, f, indent=1)
        f.write("\n")
    with open(os.path.join(folder, "CREDITS.md"), "w", encoding="utf-8") as f:
        f.write(licence.credits_markdown(doc))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stairs", action="store_true", help="only turn the staircases")
    ap.add_argument("--model-store", help="where the new models are linked or copied (default: the one the manifest names)")
    ap.add_argument("paths", nargs="+")
    args = ap.parse_args(argv)
    paths, left, total, worlds = manifests(args.paths), 0, 0, 0
    if not paths:
        sys.exit("swap_standins: no manifest in %s" % " ".join(args.paths))
    setup = None
    for path in paths:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        bad = not_free(doc)
        if args.check:
            if not bad:
                continue
            left += len(bad)
            print("FAIL %s: %d stand-in(s) under a licence the stores pack leaves out: %s" % (path, len(bad), " ".join(sorted(bad)[:4])))
            continue
        if setup is None and not args.stairs:
            lib = {m["id"]: m for m in modelmap.manifest(modelmap.library_root())}
            right, better = kinds.rows(lib), kinds.rows(lib, kinds.REFITS)
            setup = (kinds.rows(lib, RULES), lib, modelmap.categories(), modeldims.load(), standins.picks())
        if args.stairs:
            done = turned(doc, standins.picks())
            if done:
                write(doc, path)
                total, worlds = total + sum(v[2] for v in done.values()), worlds + 1
            continue
        store = args.model_store or os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)), doc["licence"].get("model_store", "../model-library")))
        if not os.path.isdir(store):
            sys.exit("swap_standins: %s has no model store at %s" % (path, store))
        done = [*swap(doc, *setup, store=store).values(), *right_kinds(doc, right, store).values(),
                *refit(doc, better, setup[4], store).values(), *turned(doc, setup[4]).values()]
        gone = unlisted(doc)
        if not done and not gone:
            continue
        still = not_free(doc)
        problems = licence.check(doc)
        if still or problems:
            sys.exit("swap_standins: %s: %s" % (path, sorted(still) or problems[:3]))
        write(doc, path)
        n = sum(v[2] for v in done)
        total, worlds = total + n, worlds + 1
        print("%s: %d props, %d models, %d stale listings" % (os.path.basename(path), n, len(done), len(gone)))
    print("%d stand-in(s) not free" % left if args.check else "%d props in %d worlds swapped" % (total, worlds))
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
