#!/usr/bin/env python3
"""Fails when a converted world's library props cannot be found: the model store its licence names is missing, or a
stand-in's store_file is not in it. A worktree regenerated without `.stores` wrote `../../model-library` into 15 fc-dm-maps
worlds, a directory that does not exist there, and every lib/ prop of those maps drew as a missing box (Dec 2026).

    tools/check_model_store.py <maps repo> [ids...] [--require-store]

Checked per world (`worlds/<id>/<id>.json`, or flat `worlds/<id>.json`), always:
  - a world with lib/ stand-ins names `licence.model_store`;
  - every lib/ stand-in a prop uses has a `licence.model_stand_ins` row with a store_file (or file);
  - all worlds of the repository name the same model store (a regen in a checkout without `.stores` writes a different one).
When the store directory is there (a working checkout), also:
  - the named directory exists for every world, and each row's store_file is in it;
  - when the store ships with the repository's pack (inside its Godot project, not a hidden folder), the `.import` markers beside a used
    model name that project's own files: a tree fetched from a published pack keeps `res://<mount>/<old version>/` paths, which the
    publisher passes through and every such model draws as a box (mg-wipeout-maps 1.0.6, Dec 2026).
With no store at all (a CI clone: the stores are not in git) the file checks are skipped unless `--require-store`.
Props drawn as a neutral block (a `box` record, no stand_in) are counted, never failed: that is the converter's choice.
Exit 1 on any failure.
"""
import collections
import json
import os
import re
import sys


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def world_ids(root):
    base = os.path.join(root, "worlds")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    ids = [n for n in names if os.path.isfile(os.path.join(base, n, n + ".json"))]
    # The flat layout (mg-wipeout-maps): `<id>.json` only, not its `.doc.json` / `.coverage.json` or the credits.
    ids += [n[:-5] for n in names if n.endswith(".json") and n.count(".") == 1 and n != "credits.json" and n[:-5] not in ids]
    return sorted(ids)


def world_path(root, mid):
    nested = os.path.join(root, "worlds", mid, mid + ".json")
    return nested if os.path.isfile(nested) else os.path.join(root, "worlds", mid + ".json")


def bad_import_paths(root, folder):
    """Errors for every `.import` under [folder] that names a file which is not this project's."""
    errors = []
    for base, _dirs, files in os.walk(folder):
        for name in sorted(files):
            if not name.endswith(".import"):
                continue
            marker = os.path.join(base, name)
            own = "res://" + os.path.relpath(marker[:-len(".import")], root).replace(os.sep, "/")
            with open(marker, encoding="utf-8", errors="replace") as f:
                for key, value in re.findall(r'^(path(?:\.\w+)?|source_file)="([^"]*)"', f.read(), re.M):
                    if value != own if key == "source_file" else not value.startswith("res://.godot/"):
                        errors.append("%s: %s=%s is not this pack's (draws as a box once published)"
                                      % (os.path.relpath(marker, root), key, value))
                        break
    return errors


def check(root, ids=None, require_store=False):
    """(errors, notes, stats): stats has worlds, props, lib, boxes and store ('present', 'absent')."""
    errors, notes = [], []
    stats = collections.Counter()
    named = collections.defaultdict(list)
    pending = []        # (id, store dir, rows) whose files are checked once we know whether any store is present
    for mid in ids or world_ids(root):
        path = world_path(root, mid)
        doc = _load(path)
        if not isinstance(doc, dict):
            errors.append("%s: %s is missing or not JSON" % (mid, os.path.relpath(path, root)))
            continue
        stats["worlds"] += 1
        lic = doc.get("licence") if isinstance(doc.get("licence"), dict) else {}
        rows = {r.get("stand_in"): r for r in lic.get("model_stand_ins") or [] if isinstance(r, dict)}
        used = collections.Counter()
        for p in doc.get("props") or []:
            stats["props"] += 1
            s = p.get("stand_in")
            if not s:
                stats["boxes"] += 1
            elif str(s).startswith("lib/"):
                used[s] += 1
        stats["lib"] += sum(used.values())
        for s, n in sorted(used.items()):
            r = rows.get(s)
            if not r or not (r.get("store_file") or r.get("file")):
                errors.append("%s: %d prop(s) use %s, which has no model_stand_ins row with a store_file" % (mid, n, s))
        store = lic.get("model_store")
        if not used:
            continue
        if not store:
            errors.append("%s: %d lib/ prop(s) but licence.model_store is not set" % (mid, sum(used.values())))
            continue
        named[store].append(mid)
        pending.append((mid, os.path.normpath(os.path.join(os.path.dirname(path), store)), store,
                        [(s, rows[s], used[s]) for s in sorted(used) if s in rows]))
    if len(named) > 1:
        most = max(named, key=lambda k: len(named[k]))
        for store, mids in sorted(named.items()):
            if store != most:
                errors.append("%d world(s) name model_store %r where %d name %r (regenerated without the repository's store?): %s"
                              % (len(mids), store, len(named[most]), most, ", ".join(mids[:8]) + (" ..." if len(mids) > 8 else "")))
    present = any(os.path.isdir(d) for _m, d, _s, _r in pending)
    stats["store"] = "present" if present else "absent"
    if pending and not present and not require_store:
        notes.append("no model store found (%s): file checks skipped" % ", ".join(sorted(named)))
        return errors, notes, stats
    imports = set()
    project = os.path.isfile(os.path.join(root, "project.godot"))
    for mid, d, store, rows in pending:
        if not os.path.isdir(d):
            errors.append("%s: licence.model_store %r is not a directory (%s)" % (mid, store, d))
            continue
        for s, r, n in rows:
            rel = r.get("store_file") or r.get("file")
            if not os.path.isfile(os.path.join(d, rel)):
                errors.append("%s: %s (%d prop(s)) store_file %s is not in %s" % (mid, s, n, rel, store))
            # Also without the source: a fetched pack keeps only the marker, and that says why.
            inside = os.path.relpath(os.path.join(d, rel), root).split(os.sep)
            if project and inside[0] != ".." and not any(part.startswith(".") for part in inside):
                imports.add(os.path.dirname(os.path.join(d, rel)))
    for folder in sorted(imports):
        errors += bad_import_paths(root, folder)
    return errors, notes, stats


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    errors, notes, st = check(os.path.abspath(args[0]), args[1:] or None, "--require-store" in argv)
    for e in errors:
        print("check_model_store: " + e, file=sys.stderr)
    for n in notes:
        print("check_model_store: " + n)
    print("check_model_store: %d world(s), %d props (%d library, %d drawn as a block), store %s: %s"
          % (st["worlds"], st["props"], st["lib"], st["boxes"], st["store"], "%d failure(s)" % len(errors) if errors else "ok"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
