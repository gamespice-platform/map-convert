#!/usr/bin/env python3
"""List the textures a map draws far flatter than the original (`gsbsp/texpattern.py`), which the texture gate's average colour misses.

    python3 -P tools/pattern_check.py REPO [id ...] [--base DIR] [--min-share 0.01] [--strict]

Needs the art library ($GS_ART_LIBRARY) and the originals (--base, default $GS_BASEGAME); a texture packed inside a BSP is
counted as unread, not passed. Read-only. `--strict` exits 1 when anything is listed.
"""
import argparse
import glob
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gsbsp import mesh, pbrmap, reader, texgate, texpattern, vpk, vtf  # noqa: E402

SOURCE_METRES = 128 * 0.01905     # a 512 px texture at the usual 0.25 scale


def main(argv=None):
    from PIL import Image
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo")
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--base", default=os.environ.get("GS_BASEGAME") or os.path.expanduser("~/mapsrc/basegame"))
    ap.add_argument("--min-share", type=float, default=0.01)
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    if not vpk.find_dirs(a.base):      # with no originals every map would pass
        ap.error("no game archives under %s (set --base or GS_BASEGAME)" % a.base)
    archives = base = vpk.BaseGame(a.base)
    lib = pbrmap.load_library()
    seen, unread = {}, set()

    def original(material):
        key = (base.mounted, material)       # two games ship different pixels under one name
        if key not in seen:
            seen[key] = None
            try:
                _, data = base.material(material)
                hit = vtf.read(data, 512) if data else None
            except Exception:      # an unreadable texture is reported below
                hit = None
            if hit:
                seen[key] = texpattern.contrast(Image.open(io.BytesIO(vtf.png(*hit))), SOURCE_METRES * max(hit[0], 128) / 512)
        if seen[key] is None:
            unread.add(material)
        return seen[key]

    def drawn(free):
        if free not in seen:
            e = lib.get(texgate._set_id(free) or "")
            path = pbrmap._find(e, pbrmap.REQUIRED[0]) if e else None
            seen[free] = texpattern.contrast(Image.open(path), pbrmap.set_metres(e["id"])) if path else None
        return seen[free]

    maps = bad = 0
    for mid, path, _cov in texgate.worlds(a.repo, a.ids):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        base = archives.for_map({"materials/%s.vmt" % reader.clean_material(s.get("material") or "") for s in doc["surfaces"]})
        rows = texpattern.audit(doc, original, drawn, a.min_share)
        maps += 1
        bad += bool(rows)
        for mat, share, o, d, free in rows:
            print("  %-34s %5.1f%%  %-40s %.2f -> %.2f  %s" % (mid, 100 * share, mat, o, d, free))
    print("pattern check: %d maps, %d with a lost pattern, %d originals not in the base game" % (maps, bad, len(unread)))
    return 1 if a.strict and bad else 0


if __name__ == "__main__":
    sys.exit(main())
