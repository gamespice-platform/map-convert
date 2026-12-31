#!/usr/bin/env python3 -P
"""Point a world document's licence rows at the current free_textures.tsv url.

    tools/relink_licence.py <worlds dir or world.json> ...

A world made before a table row's url was fixed (the generated rows once named a source file instead of an http(s) link, which
the site refuses) keeps the old url until it is regenerated (a regen rebuilds licence.textures since 2026-12-05). This rewrites only
the url of each row whose generic id the table knows and whose url differs, in the document's own compact form. Prints the count.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from gsbsp import licence  # noqa: E402


def relink(path, table):
    text = open(path, encoding="utf-8").read()
    doc = json.loads(text)
    n = 0
    for t in doc.get("licence", {}).get("textures", []):
        row = table.get(t.get("generic"))
        if row and t.get("url") != row["url"] and not str(t.get("url", "")).startswith(("http://", "https://")):
            t["url"] = row["url"]
            n += 1
    if n:
        end = "\n" if text.endswith("\n") else ""
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + end)
    return n


def main(args):
    table = licence.load()
    files = []
    for a in args:
        if os.path.isdir(a):
            files += [os.path.join(a, f) for f in sorted(os.listdir(a)) if f.endswith(".json") and not f.endswith((".doc.json", ".coverage.json", ".mappings.json"))]
        else:
            files.append(a)
    total = sum(relink(f, table) for f in files)
    print("relink_licence: %d urls rewritten in %d documents" % (total, len(files)))


if __name__ == "__main__":
    main(sys.argv[1:])
