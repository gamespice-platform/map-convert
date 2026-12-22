#!/usr/bin/env python3
"""The texture gate of a map repository: one line per world, what is drawn missing, flat or wrong against the original.

    python3 -P tools/texture_gate.py REPO [id ...] [--known FILE] [--write-known] [--json OUT] [--wrong 0.2] [--worst 3]

REPO is a map repository (a path, or a name under --godot, default ~/godot). The classes and the ratchet are
`gsbsp/texgate.py`. Exits 1 when any map has an entry its known file (default `REPO/tools/texture_gate_known.json`)
does not accept; `--write-known` writes the current state there instead and exits 0. Read-only otherwise.

Set colours come from the committed `rules/pbr/set_colours.tsv`, overlaid by `$GS_ART_LIBRARY/manifest.tsv`, so
`wrong` and `devgrid` are checked with or without the library. A drawn set neither one colours, or no colours at
all, exits 2: run `--snapshot` with the library and commit the file.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from gsbsp import texgate  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", nargs="?")
    ap.add_argument("--snapshot", action="store_true", help="rewrite rules/pbr/set_colours.tsv from the library")
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--godot", default=os.path.expanduser("~/godot"))
    ap.add_argument("--known")
    ap.add_argument("--write-known", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--wrong", type=float, default=texgate.WRONG)
    ap.add_argument("--worst", type=int, default=3)
    a = ap.parse_args(argv)
    if a.snapshot:
        n = texgate.write_snapshot()
        print("texture gate: %d set colours written" % n)
        return 0 if n else 2
    if not a.repo:
        ap.error("REPO is required")
    repo = a.repo if os.path.isdir(a.repo) else os.path.join(a.godot, a.repo)
    known_path = a.known or os.path.join(repo, "tools", "texture_gate_known.json")
    known = {}
    if os.path.isfile(known_path) and not a.write_known:
        with open(known_path, encoding="utf-8") as f:
            known = json.load(f)
    sets = texgate.load_sets()
    if not sets:
        print("texture gate: no set colours (rules/pbr/set_colours.tsv and the library manifest are both missing)", file=sys.stderr)
        return 2
    result = texgate.run(repo, a.ids, known, sets, a.wrong)
    missing = sorted({i for r in result.values() for i in r["uncoloured"]})
    if missing:
        print("texture gate: no colour for %d drawn sets (%s): run tools/texture_gate.py --snapshot with GS_ART_LIBRARY"
              % (len(missing), ", ".join(missing[:8])), file=sys.stderr)
        return 2
    failed = []
    for mid, r in result.items():
        c = r["classes"]
        worst = sorted(c["wrong"].items(), key=lambda kv: -kv[1])[:a.worst]
        line = "  %-32s wrong %3d (%4.1f%%)  flat %2d  unmapped %2d  opaque %2d  devgrid %2d  untextured %2d" % (
            mid, len(c["wrong"]), 100.0 * r["wrong_share"], len(c["flat"]), len(c["unmapped"]), len(c["opaque"]),
            len(c["devgrid"]), len(c["untextured"]))
        if worst:
            line += "  worst: " + ", ".join("%s %.0fm2" % kv for kv in worst)
        print(line)
        if r["new"]:
            failed.append(mid)
            for cls, mats in r["new"].items():
                print("    NEW %s: %s" % (cls, ", ".join(mats)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"summary": {"total": len(result), "failed": len(failed)}, "failures": [{"name": m} for m in failed],
                       "maps": result}, f, indent=1, sort_keys=True)
    if a.write_known:
        os.makedirs(os.path.dirname(known_path), exist_ok=True)
        with open(known_path, "w", encoding="utf-8") as f:
            json.dump(texgate.known_of(result), f, indent=1, sort_keys=True)
            f.write("\n")
        print("texture gate: %d maps written to %s" % (len(result), known_path))
        return 0
    print("texture gate: %d maps, %d with new entries (known: %s)" % (len(result), len(failed), known_path if known else "none"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
