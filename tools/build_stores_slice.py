#!/usr/bin/env python3
"""Cut the raw art stores down to what a maps repository's worlds draw, as a folder ready to publish as a `kind: store`
pack with `"into": ".stores"`, so gs-bootstrap fetches the art with the maps and a fresh checkout is not low-detail.
    tools/build_stores_slice.py <maps repo> <stores root> <out dir>
Layout is the raw one (`pbr-library/<set>/<tier>/`, `model-library/<store_file>`), files are hard links where possible.
`licence.json` comes from the worlds' own rows. Only ACCEPTED licences go in: art under any other licence (CC-BY) and
the EXCLUDED works are left out, and listed in `<out dir>.left-out.json` with the worlds that draw them.
"""
import collections
import glob
import json
import os
import posixpath
import shutil
import struct
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gsbsp import storepack as sp  # noqa: E402

ACCEPTED = {"CC0-1.0", "MIT", "public-domain"}
# Free by their label, but copies of somebody else's design (common-props excluded.tsv).
EXCLUDED = {"sketchfab/17cd007c38824321b184c763b1eec4e2", "sketchfab/b4e5a4c5fa5d4d45acd6715d3325254f"}


def refs(path):
    """The files a .gltf or .glb refers to, as written."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] == b"glTF":
        data = data[20:20 + struct.unpack_from("<I", data, 12)[0]]
    doc = json.loads(data)
    uris = [x.get("uri", "data:") for x in doc.get("buffers", []) + doc.get("images", [])]
    return [unquote(u) for u in uris if not u.startswith("data:")]


def model_files(root, store_file):
    """A model, its tier siblings and every file they refer to, relative to the stores root."""
    first = "model-library/" + store_file
    stem, ext = posixpath.splitext(first)
    out = [first] + [os.path.relpath(p, root) for p in sorted(glob.glob(glob.escape(os.path.join(root, stem)) + ".*" + ext))]
    for rel in list(out):
        for u in refs(os.path.join(root, rel)):
            out.append(posixpath.normpath(posixpath.join(posixpath.dirname(rel), u)))
    return list(dict.fromkeys(out))


def main(maps, root, dest):
    if os.path.exists(dest):
        sys.exit("build_stores_slice: %s exists" % dest)
    rows, worlds, licences = {}, collections.defaultdict(set), collections.defaultdict(set)
    for path in sorted(glob.glob(os.path.join(maps, "world*", "*", "*.json"))):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        if not isinstance(doc, dict) or not isinstance(doc.get("licence"), dict):
            continue
        for item, row in sp.rows_of([doc]).items():
            rows.setdefault(item, row)
            licences[item].add(row.get("licence", ""))
            worlds[item].add(os.path.basename(os.path.dirname(path)))
    if not rows:
        sys.exit("build_stores_slice: no world under %s draws stored art" % maps)
    left, missing, credits, total = {}, [], {}, 0
    for item in sorted(rows):
        row = rows[item]
        name = "pbr-library/%s/%s" % item[1:] if item[0] == "p" else "model-library/" + item[1]
        why = ""
        if not licences[item] <= ACCEPTED:
            why = "licence " + ", ".join(sorted(licences[item]))
        elif item[0] == "m" and posixpath.dirname(item[1]) in EXCLUDED:
            why = "copies a protected design"
        elif not row.get("author", "").strip() or not row.get("url"):
            why = "no author or URL"
        if why:
            left[name] = {"why": why, "worlds": sorted(worlds[item])}
            continue
        if item[0] == "p":
            folder = os.path.join(root, name)
            files = [name + "/" + n for n in sorted(os.listdir(folder)) if n.lower().endswith(sp.TEXTURE_EXT)] if os.path.isdir(folder) else []
            if not files:
                missing.append(name)
        elif os.path.isfile(os.path.join(root, name)):
            files = model_files(root, item[1])
        else:
            missing.append(name)
            continue
        for rel in files:
            src = os.path.realpath(os.path.join(root, rel))
            if rel.startswith("../") or not os.path.isfile(src):
                missing.append("%s (for %s)" % (rel, name))
                continue
            if rel in credits:
                continue
            credits[rel] = (row["licence"], row["author"].strip(), row["url"])
            to = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            try:
                os.link(src, to)
            except OSError:
                shutil.copyfile(src, to)
            total += os.path.getsize(to)
    if missing:
        sys.exit("build_stores_slice: %d files missing from %s, e.g. %s" % (len(missing), root, missing[:5]))
    groups = collections.defaultdict(list)
    for rel, key in credits.items():
        groups[key].append(rel)
    entries = [{"paths": sorted(p), "licence": k[0], "author": k[1], "url": k[2]} for k, p in sorted(groups.items())]
    entries.append(dict(sp.TOOL_ENTRY, paths=["licence.json"]))
    with open(os.path.join(dest, "licence.json"), "w", encoding="utf-8") as f:
        json.dump({"licences": entries}, f, indent=1)
        f.write("\n")
    with open(dest.rstrip("/") + ".left-out.json", "w", encoding="utf-8") as f:
        json.dump(left, f, indent=1)
        f.write("\n")
    print("build_stores_slice: %d items, %d files, %.0f MB; left out %d items drawn by %d worlds" % (
        len(rows) - len(left), len(credits), total / 1e6, len(left), len({w for x in left.values() for w in x["worlds"]})))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*[os.path.abspath(a) for a in sys.argv[1:]])
