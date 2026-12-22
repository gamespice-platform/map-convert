#!/usr/bin/env python3
"""One variant of a multi-variant library glTF as its own library model (a Poly Haven plant set is a row of bushes,
which drawn whole is no stand-in for one shrub).

  python3 -P tools/library_variant.py --library /home/gamedev/art-library/models ph_shrub_02 shrub_02_b

Adds `<id>_<last part of the node name>`: the same files, a scene holding only that node, centred on the origin, and a
manifest row with the source's licence and author and the variant's own size. Rows already there are kept."""
import argparse
import json
import os
import shutil
import struct


def turn(q, v):
    """Vector `v` turned by the glTF quaternion (x, y, z, w)."""
    u, w = q[:3], q[3]
    cross = lambda a, b: (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    t = [2 * c for c in cross(u, v)]
    return [v[i] + w * t[i] + cross(u, t)[i] for i in range(3)]


def variant(doc, node, data):
    """(glTF document holding only `node` at x = z = 0, its size x y z as drawn); `data` is the .bin buffer."""
    keep = next(n for n in doc["nodes"] if n.get("name") == node)
    if any(k in keep for k in ("children", "scale", "matrix")):
        raise SystemExit("%s is not a plain mesh node" % node)
    t = keep.get("translation", [0, 0, 0])
    out = dict(doc, nodes=[dict(keep, translation=[0, t[1], 0])], scenes=[{"nodes": [0]}], scene=0)
    pts = []
    for prim in doc["meshes"][keep["mesh"]]["primitives"]:
        acc = doc["accessors"][prim["attributes"]["POSITION"]]
        view = doc["bufferViews"][acc["bufferView"]]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        step = view.get("byteStride", 12)
        pts += [turn(keep.get("rotation", [0, 0, 0, 1]), struct.unpack_from("<3f", data, start + i * step))
                for i in range(acc["count"])]
    return out, [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]


def build(library, source, node):
    manifest = os.path.join(library, "manifest.tsv")
    with open(manifest, encoding="utf-8") as f:
        lines = f.read().splitlines()
    row = next(l.split("\t") for l in lines if l.split("\t")[0] == source)
    files = row[9].split(",")
    gltf = next(p for p in files if p.endswith(".gltf"))
    new_id = "%s_%s" % (source, node.rsplit("_", 1)[-1])
    src, dst = os.path.dirname(gltf), os.path.join(os.path.dirname(os.path.dirname(gltf)), new_id)
    with open(os.path.join(library, gltf), encoding="utf-8") as f:
        doc = json.load(f)
    with open(os.path.join(library, src, doc["buffers"][0]["uri"]), "rb") as f:
        doc, size = variant(doc, node, f.read())
    shutil.copytree(os.path.join(library, src), os.path.join(library, dst), dirs_exist_ok=True)
    with open(os.path.join(library, dst, os.path.basename(gltf)), "w", encoding="utf-8") as f:
        json.dump(doc, f)
    row[0], row[6:10] = new_id, ["%.4f" % v for v in size] + [",".join(dst + p[len(src):] for p in files)]
    lines = [l for l in lines if l.split("\t")[0] != new_id] + ["\t".join(row)]
    with open(manifest, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return new_id, size


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--library", required=True)
    ap.add_argument("source")
    ap.add_argument("node")
    a = ap.parse_args()
    print("%s size %.4f %.4f %.4f" % ((lambda n, s: (n, *s))(*build(a.library, a.source, a.node))))


if __name__ == "__main__":
    main()
