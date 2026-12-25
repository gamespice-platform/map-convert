#!/usr/bin/env python3
"""Per-map conversion progress, computed from disk so nobody updates it by hand (the routine in plans/routine/conversion.md).

For every map of every `*-maps` repository (its maps.json) it records: the converted world is there, the credit has an author and a
source page, the original is kept locally (`mapsrc/maps/original/<id>`, a `mapsrc/orig/<id>_orig` pack), and the newest roam report
(`screenshots/map_roam/<id>/report.json` of any game checkout or worktree, variant `original` or `converted` from the folder name `<id>_orig`).
Roams are made in worktrees, which live beside the root (`wt/`, `claude/wt/`), not in the checkouts under it; `--roam-roots` (or
$MAP_ROAM_ROOTS, `:`-separated) names other parents of checkouts.

    tools/map_progress.py [--root $GS_GODOT_ROOT] [--mapsrc $MAPSRC] [--json] [--post] [--item map-conversion-routine]

`--post` writes one `nightly note` on the umbrella item with the totals and what changed since the last run (state in
`<mapsrc>/progress.json`), so a cron or a regen script keeps Nightly current. Never one item per map.
"""
import argparse
import glob
import json
import os
import subprocess
import sys


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def roam_roots(root, extra=""):
    """Parents of checkouts to search: the root, the worktree folders beside it, and `extra` (`:`-separated)."""
    home = os.path.dirname(os.path.abspath(root))
    dirs = [root, os.path.join(home, "wt"), os.path.join(home, "claude", "wt")] + [d for d in extra.split(":") if d]
    return list(dict.fromkeys(os.path.realpath(d) for d in dirs))


def roam_reports(roots, checkouts="*", only="*"):
    """{(map id, variant): {coverage, flags, frames, at}} from every checkout's screenshots/map_roam, newest wins; `only` one map id."""
    found = {}
    paths = [p for root in roots for p in glob.glob(os.path.join(root, checkouts, "screenshots", "map_roam", only, "report.json"))]
    for path in paths:
        name = os.path.basename(os.path.dirname(path))
        variant = "original" if name.endswith("_orig") else "converted"
        mid = name[:-5] if variant == "original" else name
        rep = load(path) or {}
        row = {"coverage_pct": rep.get("coverage_pct"), "reached_pct": rep.get("reached_pct"), "walkable": rep.get("walkable_samples"),
               "cut_off": max((c["samples"] for c in rep.get("cut_off") or []), default=0), "flags": sum((rep.get("flag_counts") or {}).values()),
               "frames": rep.get("frames"), "mtime": os.path.getmtime(path), "repo": path.split(os.sep)[-5]}
        if (mid, variant) not in found or found[(mid, variant)]["mtime"] < row["mtime"]:
            found[(mid, variant)] = row
    return found


def collect(root, mapsrc, extra=""):
    roams = roam_reports(roam_roots(root, extra))
    rows = []
    for mj in sorted(glob.glob(os.path.join(root, "*-maps", "maps.json"))):
        repo = os.path.basename(os.path.dirname(mj))
        for m in (load(mj) or {}).get("maps", []):
            mid = m.get("id", "")
            if not mid:
                continue
            base = os.path.dirname(mj)
            original = os.path.isdir(os.path.join(mapsrc, "maps", "original", mid)) or os.path.isdir(os.path.join(mapsrc, "orig", mid + "_orig"))
            rows.append({
                "repo": repo, "map": mid,
                "converted": os.path.isdir(os.path.join(base, "worlds", mid)) or os.path.isdir(os.path.join(base, "maps", mid)),
                "credit": bool(m.get("author") and m.get("source")),
                "original": original,
                "roam_converted": (mid, "converted") in roams,
                "roam_original": (mid, "original") in roams,
            })
    return rows


FIELDS = ("converted", "credit", "original", "roam_converted", "roam_original")


def totals(rows):
    return {"maps": len(rows), **{f: sum(1 for r in rows if r[f]) for f in FIELDS}}


def summary(rows, prev):
    t = totals(rows)
    lines = ["map progress (tools/map_progress.py, %d maps in %d repos)" % (t["maps"], len({r["repo"] for r in rows}))]
    for f in FIELDS:
        lines.append("  %-15s %4d of %d" % (f, t[f], t["maps"]))
    if prev:
        gained = [(r["map"], f) for r in rows for f in FIELDS if r[f] and not prev.get(r["repo"] + "/" + r["map"], {}).get(f, False)]
        lines.append("since the last run: %d new facts" % len(gained) + ("".join("\n  " + m + " " + f for m, f in gained[:15])))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("GS_GODOT_ROOT", "/home/gamedev/godot"))
    ap.add_argument("--mapsrc", default=os.environ.get("MAPSRC", "/home/gamedev/projects/mapsrc"))
    ap.add_argument("--roam-roots", default=os.environ.get("MAP_ROAM_ROOTS", ""))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--post", action="store_true")
    ap.add_argument("--item", default="map-conversion-routine")
    a = ap.parse_args()
    rows = collect(a.root, a.mapsrc, ":".join(filter(None, (a.roam_roots, a.mapsrc))))  # roam_batch.py archives under mapsrc/roam
    state_path = os.path.join(a.mapsrc, "progress.json")
    prev = load(state_path)
    text = summary(rows, prev)
    if a.json:
        json.dump(rows, sys.stdout, indent=1)
    else:
        print(text)
    if a.post:
        subprocess.run(["nightly", "note", a.item, "--by", "map-conversion", text], check=True)
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({r["repo"] + "/" + r["map"]: {k: r[k] for k in FIELDS} for r in rows}, f)


if __name__ == "__main__":
    main()
