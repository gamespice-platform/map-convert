#!/usr/bin/env python3
"""Lists converted worlds whose lightmap predates the current exposure rules (`gsbsp/lightmap.py`) and so need a regen.

    python3 tools/check_exposure.py <maps repo or worlds dir> ... [--tolerance 0.15] [--store ~/mapsrc/store]

Reads each world's manifest and atlas pages; needs no BSP. With --store it also reads the BSP of each world that has no
lightmap, and lists the ones that have no lighting lump: those draw fullbright. The estimate is over the texels the world draws, so a map with much
undrawn lightmap can differ a little from the converter's own figure. A dim bake stored without its exposure draws too dark (half
brightness at scale 2), a burnt bake stored uncapped draws sunlit walls flat white. The .bin files are not in git (a maps repo's tools/fetch_worlds.sh brings them); a world without one is
listed as not checked. Exits 1 when any world is stale or not checked.
"""
import argparse
import gzip
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gsbsp import lightmap, reader  # noqa: E402


def stale(path, tolerance=0.15):
    """Why the world manifest at `path` needs a regen for its exposure, or None."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    lm = doc.get("lightmap") if isinstance(doc, dict) else None
    if not lm or not lm.get("pages") or "bin" not in doc:
        return None
    with gzip.open(os.path.join(os.path.dirname(path), doc["bin"]["file"])) as f:
        peaks = lightmap.page_peaks(doc, f.read())
    if not len(peaks):
        return None
    stored = float(lm.get("scale", 1.0))
    if lightmap.is_empty(peaks):
        return "empty bake, current rule drops the lightmap"
    want = lightmap.exposure_for(peaks)
    if abs(want - stored) > tolerance * stored:
        return "scale %g, current rule gives %g" % (stored, want)
    burnt = float((peaks > lightmap.BURNT_PEAK).mean())
    if burnt >= lightmap.BURNT_FRACTION:
        return "%.1f%% of texels above %g, uncapped" % (100 * burnt, lightmap.BURNT_PEAK)
    return None


def unlit(path, store):
    """Why the world at `path`, stored with no lightmap, needs a regen: its BSP in `store` has no lighting lump. None if it has one."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or (doc.get("lightmap") or {}).get("pages") or "bin" not in doc:
        return None
    bsp = reader.Bsp(os.path.join(store, doc["source"]["sha256"], "source.bsp")).load()
    return "no lighting lump, current rule draws it fullbright" if lightmap.fullbright(bsp) else None


def manifests(root):
    """Every `<id>/<id>.json` under `root`, or under its `worlds/`."""
    if os.path.isdir(os.path.join(root, "worlds")):
        root = os.path.join(root, "worlds")
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name, name + ".json")
        if os.path.isfile(path):
            yield path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--tolerance", type=float, default=0.15)
    ap.add_argument("--store", help="raw BSP store: also check the worlds that have no lightmap")
    args = ap.parse_args(argv)
    seen = found = unread = 0
    for root in args.roots:
        for path in manifests(root):
            seen += 1
            try:
                why = stale(path, args.tolerance) or (unlit(path, os.path.expanduser(args.store)) if args.store else None)
            except (OSError, ValueError, KeyError) as e:
                unread += 1
                print("%s: not checked: %s" % (path, e))
                continue
            if why:
                found += 1
                print("%s: %s" % (path, why))
    print("%d worlds, %d stale, %d not checked" % (seen, found, unread))
    return 1 if found or unread else 0


if __name__ == "__main__":
    sys.exit(main())
