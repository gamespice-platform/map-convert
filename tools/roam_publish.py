#!/usr/bin/env python3
"""Puts a map roam's sheet, clip and coverage map on the Nightly review item `map-roams`, original beside converted.

A roam (gs-game docs/map-roam.md) writes `<out>/<map>/{roam_fp_sheet.png,roam.mp4,coverage.png,report.json}`. The converted map's folder is
`<id>`, the original's `<id>_orig` (the same coordinates, the same walk). Each map is one entry of the review item; the original is the
`before` variant, the converted the `after`, so the owner sees what the judge saw at the same place.

    tools/roam_publish.py OUT_DIR [--key map-roams] [--maps a,b]

`gs_game_map_roam.sh --publish` calls it; run it by hand on any `screenshots/map_roam`. Needs `nightly` on PATH. Exit 1 when nothing was published.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

MEDIA = (("roam_fp_sheet.png", "filmstrip"), ("roam.mp4", "clip"), ("coverage.png", "image"))
MAX_BYTES = 12 * 1024 * 1024  # nightly's lib/review.mjs refuses a larger file
SMALLER = {".mp4": [["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-crf", c, "-an"] for c in ("27", "31", "35", "40")],
           ".png": [["-vf", "scale=iw*%s:-2" % s] for s in ("0.8", "0.6", "0.45", "0.3")]}


def fit(path, tmp, limit=0):
    """PATH, or a copy under TMP small enough for a review item (same type, so a republish still replaces the old one)."""
    limit = limit or MAX_BYTES
    if os.path.getsize(path) <= limit:
        return path
    out = os.path.join(tmp, os.path.basename(path))
    for args in SMALLER[os.path.splitext(path)[1]]:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path, *args, out], check=True, stdin=subprocess.DEVNULL, timeout=600)
        if os.path.getsize(out) <= limit:
            return out
    raise OSError("%s is over %d bytes at every step" % (path, limit))


def entries(out, only):
    """[(map id, variant, folder)] for each roam folder under OUT_DIR."""
    rows = []
    for name in sorted(os.listdir(out)):
        folder = os.path.join(out, name)
        if not os.path.isdir(folder):
            continue
        orig = name.endswith("_orig")
        mid = name[:-5] if orig else name
        if only and mid not in only:
            continue
        rows.append((mid, "before" if orig else "after", folder))
    return rows


def publish(out, key, only, run=subprocess.run):
    if run(["nightly", "review", "show", key], capture_output=True).returncode != 0:
        run(["nightly", "review", "new", "Map roams: original and converted", "--key", key], check=True)
    done = 0
    for mid, variant, folder in entries(out, only):
        rep = {}
        try:
            with open(os.path.join(folder, "report.json"), encoding="utf-8") as f:
                rep = json.load(f)
        except (OSError, ValueError):
            pass
        metrics = json.dumps({k: rep[k] for k in ("coverage_pct", "frames", "flag_counts") if k in rep})
        label = "original" if variant == "before" else "converted"
        for fname, slot in MEDIA:
            path = os.path.join(folder, fname)
            if os.path.isfile(path):
                with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
                    os.chmod(tmp, 0o755)  # the nightly CLI reads the file as another user
                    run(["nightly", "review", "media", key, mid, fit(path, tmp), "--slot", slot, "--variant", variant, "--label", label,
                         "--metrics", metrics, "--by", "map-conversion"], check=True)
                done += 1
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--key", default="map-roams")
    ap.add_argument("--maps", default="")
    a = ap.parse_args()
    n = publish(a.out, a.key, set(filter(None, a.maps.split(","))))
    print("roam_publish: %d media files on review item %s" % (n, a.key))
    sys.exit(0 if n else 1)


if __name__ == "__main__":
    main()
