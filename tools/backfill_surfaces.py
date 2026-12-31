#!/usr/bin/env python3
"""Writes `surface` words into published gs-bsp-mesh manifests from their own faces, without a reconvert. The .bin is untouched.

    tools/backfill_surfaces.py <map repo or manifest>... [--dry-run]
"""
import argparse
import gzip
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import footing  # noqa: E402
from gsbsp.mesh import dump_manifest  # noqa: E402


def manifests(path):
    if os.path.isfile(path):
        yield path
        return
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in ("textures", "sources", "dist", "mirror", ".git", ".stores")]
        for f in files:
            if f.endswith(".json") and not f.endswith((".doc.json", ".coverage.json", ".mappings.json", ".nav.json", "credits.json")):
                yield os.path.join(root, f)


def backfill(path, dry_run=False):
    """{hulls, tagged, surfaces, named} for one manifest, or None when it is not a mesh with its .bin."""
    with open(path) as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or doc.get("format") != "gs-bsp-mesh" or "hulls" not in doc:
        return None
    binary = os.path.join(os.path.dirname(path), doc.get("bin", {}).get("file", ""))
    if not os.path.isfile(binary):
        return None
    with open(binary, "rb") as f:
        blob = f.read()
    if doc["bin"].get("compression") == "gzip":
        blob = gzip.decompress(blob)
    faces, named = [], 0
    for rec in doc["surfaces"]:
        word = "" if rec.get("sky3d") or rec.get("decal") or rec.get("water") else \
            footing.word_for(rec.get("material"), rec.get("generic"))
        named += 1 if word else 0
        if word and rec.get("collide"):
            rec["surface"] = word
        if rec.get("sky3d") or rec.get("decal") or rec.get("water"):
            continue
        n = rec["vertex_count"]
        flat = struct.unpack_from("<%df" % (3 * n), blob, rec["position_offset"])
        index = struct.unpack_from("<%dI" % rec["index_count"], blob, rec["index_offset"])
        faces.append((word, [flat[3 * i:3 * i + 3] for i in range(n)], index))
    grid = footing.face_samples(faces)
    tagged = 0
    for rec in doc["hulls"]:
        pts = [struct.unpack_from("<3f", blob, rec["point_offset"] + 12 * i) for i in range(rec["point_count"])]
        planes = [struct.unpack_from("<4f", blob, rec["plane_offset"] + 16 * i) for i in range(rec["plane_count"])]
        word = footing.hull_word(grid, pts, planes, rec["kind"])
        if word:
            rec["surface"] = word
            tagged += 1
    if not dry_run:
        dump_manifest(doc, path)
    return {"hulls": len(doc["hulls"]), "tagged": tagged, "surfaces": len(doc["surfaces"]), "named": named}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    total = {"maps": 0, "hulls": 0, "tagged": 0, "surfaces": 0, "named": 0}
    for top in args.paths:
        for path in sorted(manifests(top)):
            got = backfill(path, args.dry_run)
            if got is None:
                continue
            total["maps"] += 1
            for k, v in got.items():
                total[k] += v
    print(json.dumps(total))
    return 0 if total["maps"] else 1


if __name__ == "__main__":
    sys.exit(main())
