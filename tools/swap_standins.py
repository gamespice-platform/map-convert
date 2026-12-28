#!/usr/bin/env python3
"""Redraw the props whose stand-in is not a free work (CC0, MIT, public domain) with one that is.

    python3 -P tools/swap_standins.py [--check] [--model-store DIR] <world root or manifest.json> ...

A maps repository whose stores pack may hold only free works (tools/build_stores_slice.py) loses every CC BY model, and the
props that draw one come out as plain boxes. FC may ship those models with credit, so the shared picks stay as they are and this
runs on the written worlds instead: rules/models/free_standins.tsv names the free models for an original, the one
that fills the original's box best is drawn, and an original with no row takes the nearest free model of its category. Rewrites the manifest, credits.json
and CREDITS.md; a world with nothing to swap is not touched. --check only lists what is left (exit 1 when anything is).
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gsbsp import licence, mesh, modeldims, modelmap, propfit, standins  # noqa: E402

FREE = {"CC0-1.0", "MIT", "public-domain"}
RULES = os.path.join(modelmap.RULES, "free_standins.tsv")


def manifests(paths):
    """The world manifests under `paths` (a manifest itself, or a folder of <pack>/<id>.json)."""
    out = []
    for p in paths:
        found = [p] if p.endswith(".json") else sorted(glob.glob(os.path.join(p, "*", "*.json")))
        out += [f for f in found if not re.search(r"\.(doc|coverage)\.json$|credits\.json$", f)]
    return out


def not_free(doc):
    """The stand-ins of a manifest whose licence is not a free one."""
    return {r["stand_in"] for r in doc.get("licence", {}).get("model_stand_ins", []) if r.get("licence") not in FREE}


def rules(lib, path=RULES):
    """[(regex, [library record])]. An id the library lacks, or that is denied or not free, raises."""
    out, deny = [], modelmap.denied()
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            rx, ids = line.split("\t")
            row = []
            for i in ids.split(","):
                m = lib.get(i)
                if m is None or i in deny or m["licence"] not in FREE:
                    raise ValueError("%s: %s is %s" % (rx, i, "not in the library" if m is None else "denied" if i in deny else m["licence"]))
                row.append(m)
            out.append((re.compile(rx, re.I), row))
    return out


def drawn_side(size, m, model):
    """How much of the original's box its worst side fills once the game has fitted library record `m` into it (1 = all)."""
    got = propfit.fit(list(size), m["dims"], 90.0 * modelmap.match(size, m, model)[2], None)
    return propfit.worst_side(size, got[0]) if got else 0.0


def choose(model, table, lib, cats, dims):
    """(library record, size, turns) of the free stand-in for `model`."""
    cat, size = modelmap.target(model, cats, dims)[:2]
    if size is None:
        raise ValueError("%s has no measured size" % model)
    key = model.replace("models/", "", 1)
    row = next((ms for rx, ms in table if rx.search(key)), None)
    if row:
        m = max(row, key=lambda r: drawn_side(size, r, model))
        scale, turns = modelmap.match(size, m, model)[1:]
    else:
        got = cat and modelmap.pick(model, size, cat, [m for m in lib.values() if m["licence"] in FREE])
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
    block = doc["licence"]
    for r in block.get("models", []):
        if r["model"] in done:
            r["stand_in"] = done[r["model"]][1]
    count = collections.Counter(done[r["model"]][1] for r in touched)
    keep = {r["stand_in"]: r for r in block["model_stand_ins"]}
    left = {p.get("stand_in") for p in doc["props"]}
    for sid in bad - left:
        del keep[sid]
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
        if not bad:
            continue
        if args.check:
            left += len(bad)
            print("FAIL %s: %d stand-in(s) under a licence the stores pack leaves out: %s" % (path, len(bad), " ".join(sorted(bad)[:4])))
            continue
        if setup is None:
            lib = {m["id"]: m for m in modelmap.manifest(modelmap.library_root())}
            setup = (rules(lib), lib, modelmap.categories(), modeldims.load(), standins.picks())
        store = args.model_store or os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)), doc["licence"].get("model_store", "../model-library")))
        if not os.path.isdir(store):
            sys.exit("swap_standins: %s has no model store at %s" % (path, store))
        done = swap(doc, *setup, store=store)
        still = not_free(doc)
        problems = licence.check(doc)
        if still or problems:
            sys.exit("swap_standins: %s: %s" % (path, sorted(still) or problems[:3]))
        write(doc, path)
        n = sum(v[2] for v in done.values())
        total, worlds = total + n, worlds + 1
        print("%s: %d props, %d models" % (os.path.basename(path), n, len(done)))
    print("%d stand-in(s) not free" % left if args.check else "%d props in %d worlds swapped" % (total, worlds))
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
