#!/usr/bin/env python3
"""Bring an existing manifest's `lighting` up to the importer's rules for a map with no usable bake and for fog that hides the map.

    tools/relight_manifest.py <maps/<id>/<id>.json> [--bsp <source.bsp> | --store <mapsrc store>]

A regen never re-runs the arena importer, so a manifest written before those rules keeps a sun that burns pale floors out, or none
at all. This applies gsbsp.mood's `live` and `thin_fog` to the block that is there, so hand edits and `sky_faces` stay. Idempotent;
a map with a real bake and ordinary fog is not written.
"""
import argparse
import copy
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gsbsp import mood  # noqa: E402


def relight(lighting, width, baked):
    """A copy of `lighting` under the rules; `width` is the map's in map units, `baked` whether it has a usable lightmap."""
    out = mood.thin_fog(copy.deepcopy(lighting), width)
    return out if baked else mood.live(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest")
    ap.add_argument("--bsp", default="")
    ap.add_argument("--store", default=os.environ.get("GSBSP_STORE") or os.environ.get("GS_MAPSRC_STORE") or str(Path.home() / "mapsrc" / "store"))
    a = ap.parse_args(argv)
    path = Path(a.manifest)
    text = path.read_text()
    doc = json.loads(text)
    if not isinstance(doc.get("lighting"), dict):
        return 0
    import check_spawns as cs
    bsp_path = a.bsp or cs.source_of(path.stem, Path(a.store), None)
    if not bsp_path:
        print("%s: no source, lighting left as it is" % path.stem)
        return 0
    from gsbsp import lightmap
    from gsbsp.reader import Bsp
    bsp = Bsp(str(bsp_path)).load()
    lo, hi = bsp.model_bounds(0)
    new = relight(doc["lighting"], max(hi[0] - lo[0], hi[1] - lo[1]), lightmap.has_bake(bsp))
    if new != doc["lighting"]:
        doc["lighting"] = new
        path.write_text(json.dumps(doc, indent=1) + ("\n" if text.endswith("\n") else ""))
        print("%s: lighting updated" % path.stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
