#!/usr/bin/env python3
"""Fails when a map credit differs between maps.json (the source of truth) and what ships or is committed.

Compared per map in maps.json: zones/<id>.json author, worlds/<id>/<id>.json credit.author, and the author in every manifest
found: maps/<id>/<id>.json (the importer output) and <pack dir>/<id>/<id>.json for each directory given. A map re-credited in
maps.json but not re-imported would otherwise ship the old credit (cp-orange-x3, Nov 2026).

    tools/check_credits.py [PACKDIR ...]    # in a maps repository (a thin launcher passes its root); exit 1 on any mismatch; maps/ and PACKDIR are skipped where absent
"""
import json
import os
import sys



def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def norm(name):
    """The converter writes a credit's underscores as spaces in the world file; that is not a drift."""
    return name.replace("_", " ") if isinstance(name, str) else name


def check(root, packdirs=()):
    errors = []
    maps = (load(os.path.join(root, "maps.json")) or {}).get("maps", [])
    for entry in maps:
        mid, want = entry["id"], entry.get("author")
        found = [("zones/%s.json" % mid, (load(os.path.join(root, "zones", mid + ".json")) or {}).get("author")),
                 ("worlds/%s/%s.json credit" % (mid, mid),
                  ((load(os.path.join(root, "worlds", mid, mid + ".json")) or {}).get("credit") or {}).get("author"))]
        for base in [os.path.join(root, "maps")] + list(packdirs):
            man = load(os.path.join(base, mid, mid + ".json"))
            if man is not None:
                found.append((os.path.join(os.path.relpath(base, root) if base.startswith(root) else base, mid, mid + ".json"),
                              man.get("author")))
        for where, got in found:
            if norm(got) != norm(want):
                errors.append("%s: %s says %r, maps.json says %r (re-import with --zones-dir zones, then republish)" % (mid, where, got, want))
    return errors


def main(root, argv):
    errs = check(root, [os.path.abspath(a) for a in argv])
    for e in errs:
        print("check_credits: " + e, file=sys.stderr)
    print("check_credits: %s" % ("%d mismatch(es)" % len(errs) if errs else "credits agree"))
    return 1 if errs else 0
