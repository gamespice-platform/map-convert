#!/usr/bin/env python3
"""Rebuilds `<map>_orig` reference packs after a converter change, one at a time, and swaps a new pack in only when it is no worse.

    python3 -P tools/orig_rebuild.py --scan             the packs whose terrain has a second texture they do not draw
    python3 -P tools/orig_rebuild.py --second-layer     rebuild those, smallest first (run it again to go on: a done pack is not in the scan)
    python3 -P tools/orig_rebuild.py --maps a,b         rebuild these, whatever the scan says
    python3 -P tools/orig_rebuild.py --unroamed         the packs with a second layer whose roam sheet is older than the pack (roam_batch.py --maps ... --force)

A new pack is refused (and kept beside its log for a look) when a texture is missing that the old one had. Originals hold game assets: they stay under
`<mapsrc>/orig`, never in git, a published pack or the CDN. Runs as the owner of `<mapsrc>`; each regen takes a `heavy` slot.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

CONVERT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CONVERT)
from gsbsp import origmodels, original, reader, vpk    # noqa: E402

SECOND = original.SECOND


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def plain(name):
    return re.sub("[^a-z0-9]", "", name.lower())


class Originals:
    def __init__(self, a):
        self.a, self.root = a, os.path.join(a.mapsrc, "orig")
        self.loose, self.sized = {}, {}    # content folders by plain map name, and (map file, folders) by its size
        gb = os.path.join(a.mapsrc, "incoming", "gb")
        for mod in sorted(os.listdir(gb)) if os.path.isdir(gb) else []:
            found = load(os.path.join(gb, mod, "found.json"), {})
            for b in found.get("bsps", []) if found.get("content_roots") else []:
                path = b if isinstance(b, str) else b.get("path", "")
                self.loose[plain(os.path.splitext(os.path.basename(path))[0])] = found["content_roots"]
                if os.path.isfile(path):
                    self.sized.setdefault(os.path.getsize(path), []).append((path, found["content_roots"]))

    def ids(self):
        return [d[:-5] for d in sorted(os.listdir(self.root)) if d.endswith("_orig") and os.path.isfile(self.doc(d[:-5]))]

    def doc(self, mid, root=None):
        return os.path.join(root or self.root, mid + "_orig", mid + "_orig.json")

    def content(self, mid):
        """The folders with the map's loose content: its unpacked addon, and what its download held beside the map."""
        dirs = [os.path.join(self.a.mapsrc, "maps", "original", n) for n in dict.fromkeys((mid, mid.replace("-", "_")))]
        dirs = [d for d in dirs if any(os.path.isdir(os.path.join(d, k)) for k in ("materials", "models"))]
        loose = self.loose.get(plain(mid)) or self.downloaded(mid)
        return dirs + [d for d in loose if os.path.isdir(d)]

    def downloaded(self, mid):
        """The content folders of the download holding the pack's exact map file, for a map id that is not the file's name."""
        source = load(self.doc(mid), {}).get("source", {})
        for path, roots in self.sized.get(source.get("bytes"), []):
            with open(path, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == source.get("sha256"):
                    return roots
        return []

    def undrawn(self, mid, game):
        """The displacement materials of a pack that name a second texture its surfaces do not carry."""
        doc = load(self.doc(mid))
        names = {s["material"] for s in doc["surfaces"] if s.get("displacement") and "orig" in s and "orig2" not in s}
        names -= {m[:-len(SECOND)] for m in doc.get("original_textures", {}).get("missing", []) if m.endswith(SECOND)}
        if not names:
            return []
        bsp = reader.Bsp(os.path.join(self.a.mapsrc, "store", doc["source"]["sha256"], "source.bsp")).load()
        pak = bsp.read_pak([], only=(".vmt",))
        game = game.for_map(origmodels.stock_names(bsp, set(bsp.pak_names())))    # the games the build itself reads from
        src = origmodels.Sources(pak, self.content(mid), game)
        patched = original.patched_names(pak)
        return sorted(m for m in names if original.second_path(src, m, patched))

    def scan(self):
        game = vpk.BaseGame()
        out = {}
        for mid in self.ids():
            try:
                bad = self.undrawn(mid, game)
            except Exception as e:    # one unreadable map must not hide the others
                print("orig_rebuild: %s not scanned: %s: %s" % (mid, type(e).__name__, e), file=sys.stderr, flush=True)
                continue
            if bad:
                out[mid] = bad
        return out

    def unroamed(self):
        """The packs with a second terrain layer whose roam sheet was not drawn from the pack as it is now."""
        out = []
        for mid in self.ids():
            if not load(self.doc(mid)).get("original_textures", {}).get("second_layers"):
                continue
            sheet = os.path.join(self.a.mapsrc, "roam", "screenshots", "map_roam", mid + "_orig", "roam_fp_sheet.png")
            if not os.path.isfile(sheet) or os.path.getmtime(sheet) < os.path.getmtime(self.doc(mid)):
                out.append(mid)
        return out

    def worse(self, old, new):
        """Why the new pack must not replace the old one, or ""."""
        o, n = (d.get("original_textures", {}) for d in (old, new))
        had = {s["material"] for s in old.get("surfaces", []) if "orig" in s}    # an old pack can lack one without listing it
        gone = set(n.get("missing", [])) & had
        if gone:
            return "%d textures the old pack had are missing: %s" % (len(gone), ", ".join(sorted(gone)[:5]))
        return "" if n.get("textures", 0) else "it has no original texture"

    def rebuild(self, mid):
        """"" once the pack is rebuilt and in place, else why not."""
        old = load(self.doc(mid))
        if not old:
            return "no such pack"
        digest = old["source"]["sha256"]    # the exact file the pack was made from
        work = os.path.join(self.a.work, mid + "_orig")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        log = os.path.join(self.a.work, mid + ".log")
        cmd = ["heavy", "--", "timeout", "1500", sys.executable, "-P", os.path.join(CONVERT, "bsp.py"), "regen", digest, "--name", mid + "_orig",
               "--out", os.path.join(work, mid + "_orig"), "--pbr-store", os.path.join(self.a.stores, "pbr-library"),
               "--model-store", os.path.join(self.a.stores, "model-library"), "--orig-textures", "--orig-models",
               "--orig-max-side", str(old.get("original_textures", {}).get("max_side", 0))]
        for d in self.content(mid):
            cmd += ["--orig-content", d]
        with open(log, "w", encoding="utf-8") as f:
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        new = load(self.doc(mid, self.a.work))
        if rc or not new:
            return "regen failed (exit %d), see %s" % (rc, log)
        why = self.worse(old, new)
        if why:
            return "kept the old pack: " + why
        live = os.path.join(self.root, mid + "_orig")
        os.rename(live, live + ".old")
        os.rename(work, live)
        shutil.rmtree(live + ".old")
        os.remove(log)
        return ""


def main():
    mapsrc = os.environ.get("MAPSRC", "/home/gamedev/projects/mapsrc")
    godot = os.environ.get("GS_GODOT_ROOT", "/home/gamedev/godot")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--scan", action="store_true")
    what.add_argument("--second-layer", action="store_true")
    what.add_argument("--maps")
    what.add_argument("--unroamed", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many packs (0 = all)")
    ap.add_argument("--mapsrc", default=mapsrc)
    ap.add_argument("--work", help="where new packs are built, on the same disk (<mapsrc>/roam/orig-rebuild)")
    ap.add_argument("--stores", default=os.path.join(godot, "fc-dm-maps", ".stores"))
    a = ap.parse_args()
    a.work = a.work or os.path.join(a.mapsrc, "roam", "orig-rebuild")
    for k, v in (("GSBSP_STORE", os.path.join(a.mapsrc, "store")), ("GS_BASEGAME", os.path.join(a.mapsrc, "basegame")),
                 ("GS_MAP_DIR", os.path.join(godot, "gs-map")), ("MODEL_STORE", "/home/gamedev/art-library/models")):
        os.environ.setdefault(k, v)
    o = Originals(a)
    if a.unroamed:
        print("\n".join(o.unroamed()))
        return 0
    ids = [m for m in a.maps.split(",") if m] if a.maps else o.scan()
    if a.scan:
        for mid, names in ids.items():
            print("%s\t%s" % (mid, ", ".join(names)))
        print("orig_rebuild: %d of %d packs do not draw a second terrain layer" % (len(ids), len(o.ids())))
        return 0
    todo = list(ids) if a.maps else sorted(ids, key=lambda m: os.path.getsize(o.doc(m)))
    todo = todo[:a.limit] if a.limit else todo
    bad = 0
    for i, mid in enumerate(todo, 1):
        why = o.rebuild(mid)
        bad += bool(why)
        rec = (load(o.doc(mid)) or {}).get("original_textures", {})
        print("%d/%d %s: %s" % (i, len(todo), mid, why or "rebuilt, %d surfaces with a second layer, %d missing" % (rec.get("second_layers", 0), len(rec.get("missing", [])))), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
