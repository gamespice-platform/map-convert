#!/usr/bin/env python3
"""One picture of a map's textures: original | drawn replacement | candidates.

  python3 -P tools/texture_sheet.py REPO MAP_ID --out /tmp/s.png [--bsp F] [--class wrong] [--material GLOB]
      [--top 10] [--try SET_ID_OR_IMAGE,...] [--base DIR]

Rows are the materials with the most surface area (after the filters). `--try` adds a column per library
set id (`$GS_ART_LIBRARY`) or image file (an edited copy made with any image tool), and prints the
`rules/<map>/textures.tsv` row that pins a set. Originals are INTERNAL ONLY, so `--out` inside a git
checkout is refused. Needs ImageMagick (`magick`).
"""
import argparse
import fnmatch
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import origtex, pbrmap, reader, rules, texgate, vpk, vtf  # noqa: E402

CELL = 192


def magick(*args):
    subprocess.run(["magick", *args], check=True, timeout=120)


def material_rows(doc, coverage, sets, cls, globs, top):
    """[(material, area, surface)] with the largest area first."""
    by = {}
    for s in doc.get("surfaces", []):
        m = str(s.get("material") or "").lower()
        a, first = by.get(m, (0.0, s))
        by[m] = (a + float(s.get("area") or 0.0), first)
    if cls:
        keep = texgate.classify(doc, coverage, sets)[cls]
        by = {m: v for m, v in by.items() if m in keep}
    if globs:
        by = {m: v for m, v in by.items() if any(fnmatch.fnmatch(m, g.lower()) for g in globs)}
    return sorted(((m, a, s) for m, (a, s) in by.items()), key=lambda r: -r[1])[:top]


def drawn_file(doc, world, surface):
    """The image the runtime draws for a surface, or None when it is a flat colour."""
    for t in doc.get("licence", {}).get("textures", []):
        if t.get("key") == surface.get("free"):
            rel = t.get("fallback_file") or t.get("file") or ""
            path = os.path.join(world, rel)
            return path if os.path.isfile(path) else None
    return None


def pin_tinted(surface, sets, image, out):
    """`image` as gs-map draws it: a map pin's `rules/<map>/textures.tsv` tint multiplies its set (`texgate.drawn_colour`)."""
    first = sets.get(texgate._set_id(surface.get("free")))
    if not image or not first or texgate.drawn_colour(surface, first[0]) == first[0]:
        return image
    r, g, b = (float(c) for c in surface["tint"][:3])
    magick(image + "[0]", "-alpha", "off", "-color-matrix", "%g 0 0 0 %g 0 0 0 %g" % (r, g, b), out)
    return out


def original(material, pak, base, out):
    hit = origtex.pak_material(pak, material, CELL * 2) if pak else None
    if hit is None and base:
        _, data = base.material(material)
        try:
            hit = vtf.read(data, CELL * 2) if data else None
        except Exception:
            hit = None
    if hit is None:
        return None
    with open(out, "wb") as f:
        f.write(vtf.png(*hit))
    return out


def candidate(name, library):
    if os.path.isfile(name):
        return name
    entry = library.get(name[4:] if name.startswith("pbr_") else name)
    if entry is None:
        sys.exit("no library set or image file: %s (library %s)" % (name, pbrmap.library_root()))
    return pbrmap._find(entry, pbrmap.REQUIRED[0])


def cell(path, swatch, out):
    """A square tile: the image, or the average colour with `none` over it."""
    size = "%dx%d" % (CELL, CELL)
    if path:
        magick(path + "[0]", "-alpha", "off", "-resize", size + "!", out)
    else:
        colour = "rgb(%d,%d,%d)" % tuple(int(255 * c) for c in (swatch or (0, 0, 0))[:3])
        magick("-size", size, "xc:" + colour, "-gravity", "center", "-pointsize", "20", "-fill", "white",
               "-undercolor", "black", "-annotate", "0", "no image", out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="maps repository (holds worlds/<id>/)")
    ap.add_argument("id")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bsp", help="source map (default: a matching file under <repo>/sources)")
    ap.add_argument("--class", dest="cls", choices=texgate.CLASSES)
    ap.add_argument("--material", action="append", help="glob on the source material name; repeatable")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--try", dest="tries", default="", help="comma list of set ids or image files")
    ap.add_argument("--base", default=os.environ.get("GS_BASEGAME", vpk.DEFAULT_ROOT), help="installed base textures")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    if vpk._inside_repo(out):
        sys.exit("--out holds original textures and must be outside every git checkout")
    world = os.path.join(a.repo, "worlds", a.id)
    with open(os.path.join(world, a.id + ".json"), encoding="utf-8") as f:
        doc = json.load(f)
    cov_path = os.path.join(world, a.id + ".coverage.json")
    coverage = None
    if os.path.isfile(cov_path):
        with open(cov_path, encoding="utf-8") as f:
            coverage = json.load(f)

    src = a.bsp
    if not src:
        names = (a.id + ".bsp", a.id.replace("-", "_") + ".bsp")
        folder = os.path.join(a.repo, "sources")
        found = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else []) if f.lower().endswith(names))
        src = os.path.join(folder, found[0]) if found else None
    pak = reader.Bsp(src).read_pak([], only=(".vmt", ".vtf")) if src else {}
    base = vpk.BaseGame(a.base) if os.path.isdir(a.base) else None
    if base:                 # the original the converter read, not another game's texture of the same name
        base = base.for_map({"materials/%s.vmt" % reader.clean_material(s.get("material") or "") for s in doc["surfaces"]})
    if not src and not base:
        print("warning: no source map and no base textures; originals will be blank", file=sys.stderr)

    sets = texgate.load_sets()
    picked = material_rows(doc, coverage, sets, a.cls, a.material, a.top)
    if not picked:
        sys.exit("no material matches")
    tries = [t for t in a.tries.split(",") if t]
    library = pbrmap.load_library() if any(not os.path.isfile(t) for t in tries) else {}
    cands = [candidate(t, library) for t in tries]

    heads = ["original", "drawn"] + [os.path.basename(t) for t in tries]
    missing = 0
    with tempfile.TemporaryDirectory() as tmp:
        lines = []
        for n, (m, area, s) in enumerate(picked):
            orig = original(m, pak, base, os.path.join(tmp, "o%d.png" % n))
            missing += orig is None
            drawn = pin_tinted(s, sets, drawn_file(doc, world, s), os.path.join(tmp, "t%d.png" % n))
            cells = [cell(orig, s.get("colour"), os.path.join(tmp, "a%d.png" % n)),
                     cell(drawn, s.get("colour"), os.path.join(tmp, "b%d.png" % n))]
            cells += [cell(c, None, os.path.join(tmp, "c%d_%d.png" % (n, k))) for k, c in enumerate(cands)]
            label = "%s  |  drawn %s  |  %.0f m2" % (m, s.get("free") or "flat colour", area)
            line = os.path.join(tmp, "r%d.png" % n)
            magick(*cells, "+append", "-background", "black", "-fill", "white", "-pointsize", "14",
                   "label:" + label.replace("%", "%%"), "+swap", "-append", line)
            lines.append(line)
            print("%d %s area=%.0f drawn=%s original=%s" % (n + 1, m, area, s.get("free") or "none",
                                                          "yes" if orig else "NO"))
        head = []
        for k, text in enumerate(heads):
            path = os.path.join(tmp, "h%d.png" % k)
            magick("-size", "%dx24" % CELL, "-background", "gray25", "-fill", "white", "-gravity", "center",
                   "label:" + text.replace("%", "%%"), path)
            head.append(path)
        header = os.path.join(tmp, "head.png")
        magick(*head, "+append", header)
        magick("-background", "black", header, *lines, "-append", out)
    print("sheet %s (%d materials, %d without original)" % (out, len(picked), missing))
    pins = [t[4:] if t.startswith("pbr_") else t for t in tries if not os.path.isfile(t)]
    with open(os.path.join(rules.RULES_DIR, "pbr", "free_textures.tsv"), encoding="utf-8") as f:
        pinnable = {line.split("\t", 1)[0] for line in f}
    for sid in [p for p in pins if "pbr_" + p not in pinnable]:
        print("not pinnable: %s has no row in rules/pbr/free_textures.tsv" % sid)
    pins = [p for p in pins if "pbr_" + p in pinnable]
    if pins:
        repo = a.repo.rstrip("/")
        print("pin: add one row per material to %s/rules/%s/textures.tsv, then %s/tools/regen_worlds.sh %s"
              % (repo, a.id, repo, a.id))
        for sid in pins:
            print("  %s\tpbr_%s\t" % (picked[0][0], sid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
