#!/usr/bin/env python3 -P
"""Check that a world manifest's surface table fits its .bin and its licence rows are current.

    tools/check_world_mesh.py <world prefix> [...]      (prefix = worlds/<id>/<id>, without .json/.bin)

Per surface: every array lies inside the decompressed bin and every index is below vertex_count. The loader checks only
the bin's hash and size, so a table that drifted from its bin (an old one kept over a regen) drew garbage triangles:
arches, holes and missing floors. Every pbr licence row must carry `metres` (the set's world repeat): a row without it
is a licence from before gs-map-convert 6dd9870, so the runtime draws the set at the fixed 2 m and a coarse set such as
Terrazzo010 reads huge (cp-lost). Prints one line per bad prefix and exits 1 when any is bad.
"""
import array
import gzip
import json
import sys

# (offset key, 4-byte floats per vertex)
ARRAYS = (("position_offset", 3), ("normal_offset", 3), ("uv_offset", 2), ("uv2_offset", 2), ("alpha_offset", 1))


def problems(prefix, limit=5):
    with open(prefix + ".json") as f:
        doc = json.load(f)
    with open(prefix + ".bin", "rb") as f:
        blob = f.read()
    if doc.get("bin", {}).get("compression") == "gzip":
        blob = gzip.decompress(blob)
    out = []
    for i, rec in enumerate(doc.get("surfaces", [])):
        n = rec["vertex_count"]
        for key, width in ARRAYS:
            if key in rec and rec[key] + 4 * width * n > len(blob):
                out.append("surface %d (%s): %s past the bin" % (i, rec.get("material"), key))
        start, count = rec["index_offset"], rec["index_count"]
        if start + 4 * count > len(blob):
            out.append("surface %d (%s): index_offset past the bin" % (i, rec.get("material")))
        elif count:
            idx = array.array("I")
            idx.frombytes(blob[start:start + 4 * count])
            if sys.byteorder == "big":
                idx.byteswap()
            if max(idx) >= n:
                out.append("surface %d (%s): index %d >= vertex_count %d" % (i, rec.get("material"), max(idx), n))
        if len(out) >= limit:
            break
    for row in (doc.get("licence") or {}).get("textures") or []:
        if row.get("kind") == "pbr" and not row.get("metres"):
            out.append("licence %s: pbr row without metres (stale licence)" % row.get("generic"))
            break
    return out


def main(argv):
    if not argv:
        sys.exit(__doc__)
    bad = 0
    for prefix in argv:
        found = problems(prefix)
        if found:
            bad += 1
            print("%s: %s" % (prefix, "; ".join(found)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
