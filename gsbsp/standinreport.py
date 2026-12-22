"""Which props of the shipped worlds are still drawn by a stand-in that is not an equal-quality free model.

`bsp.py standins <manifest | dir>...` reads each converted world's `licence.models` (what shipped),
ranks every model by how many instances the worlds use, and sorts each into a tier by the stand-in's id:
free (Poly Haven, Sketchfab CC0/CC-BY, Quaternius), kenney (a Kenney block, acceptable but an upgrade
candidate), generated (a plain model of the original's size), placeholder (a box or a `detail` skip), dropped
(left out after review, rules/models/dropped.tsv, or sky dressing our sky draws).
It also lists the sound rows that stay silent by rule, and where the shipped stand-in differs from
`rules/models/picks.tsv` (a world that wants regenerating). `--strict` exits 1 while a model of the
chosen tiers remains.

`--wants-pick` lists, per world, the props a keyword built-in draws (`free_models.tsv`, a flat-colour Kenney
block such as `tree`) although picks.tsv has a library pick for them (stale: regenerate) or categories.tsv would
pick a library model (unpicked: `bsp.py modelmap --only`). snowbridge-explode drew 185 pines as flat Kenney trees
that way because its pines were never ranked (fc-video-1214-maps). With `--known FILE` ({world: count}) it exits 1
when a world has more than its known count (0 when unlisted).
"""

import glob
import json
import os
import sys

from . import modeldims

TIERS = ("free", "kenney", "generated", "placeholder", "dropped")


def tier(stand_in):
    """The tier of a `licence.models` stand_in string."""
    if stand_in in ("dropped", "skybox"):
        return "dropped"
    if stand_in == "parts":
        return "generated"                      # our own blocks at the model's measured size
    if not stand_in.startswith("lib/"):
        return "placeholder" if stand_in in ("placeholder_box", "detail", "") else "kenney"
    ident = stand_in[4:]
    if ident.startswith("own_"):
        return "generated"
    if ident.startswith("kenney_"):
        return "kenney"
    return "free"


def picks(path=None):
    """model -> library id from picks.tsv."""
    out = {}
    with open(path or os.path.join(modeldims.RULES, "picks.tsv"), encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line and not line.startswith("#"):
                c = line.split("\t")
                out[c[0]] = c[1]
    return out


def silent_sound_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line and not line.startswith("#"):
                c = line.split("\t")
                if len(c) > 1 and not c[1]:
                    rows.append(c[0])
    return rows


def manifests(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += sorted(glob.glob(os.path.join(p, "**", "*.json"), recursive=True))
        else:
            out.append(p)
    return out


def build(files, pick_table):
    """Rank models over the manifests; returns the report dict."""
    models, worlds = {}, 0
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        lic = doc.get("licence") if isinstance(doc, dict) else None
        if not isinstance(lic, dict) or "models" not in lic:
            continue
        worlds += 1
        for m in lic["models"]:
            e = models.setdefault(m["model"], {"model": m["model"], "maps": 0, "instances": 0, "stand_in": m["stand_in"]})
            e["maps"] += 1
            e["instances"] += m.get("count", 1)
    rows = []
    for e in models.values():
        e["tier"] = tier(e["stand_in"])
        want = pick_table.get(e["model"])
        e["stale"] = bool(want) and "lib/" + want != e["stand_in"] and e["tier"] != "free"
        rows.append(e)
    rows.sort(key=lambda e: (-e["maps"], -e["instances"], e["model"]))
    totals = {t: sum(e["instances"] for e in rows if e["tier"] == t) for t in TIERS}
    return {"worlds": worlds, "models": rows, "instances": totals}


def wants_pick(files, pick_table, picker):
    """{world id: [(model, stand_in, "stale" | "unpicked", wanted library id)]}: props a keyword built-in (tier kenney,
    not lib/) draws although picks.tsv names a library model (stale) or `picker(model)` finds one (unpicked)."""
    out = {}
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        lic = doc.get("licence") if isinstance(doc, dict) else None
        if not isinstance(lic, dict) or "models" not in lic:
            continue
        rows = []
        for m in lic["models"]:
            s = m.get("stand_in") or ""
            if s.startswith("lib/") or tier(s) != "kenney" or s == "box":
                continue
            want = pick_table.get(m["model"])
            if want:
                rows.append((m["model"], s, "stale", want))
                continue
            want = picker(m["model"])
            if want:
                rows.append((m["model"], s, "unpicked", want))
        out[os.path.splitext(os.path.basename(f))[0]] = rows
    return out


def library_picker():
    """model -> the library id `bsp.py modelmap` would pick by categories.tsv, or None (no category, a generated
    model, or a category with no library fit). Raises OSError with no library manifest."""
    from . import modelmap
    lib = modelmap.manifest(modelmap.library_root())
    cats, dims = modelmap.categories(), modeldims.load()

    def pick(model):
        cat, size, _c, _b = modelmap.target(model, cats, dims)
        if cat is None or cat is modelmap.GENERIC or not cat["lib"]:
            return None
        hit = modelmap.pick(model, size, cat, lib)
        return hit[0]["id"] if hit else None
    return pick


def wants_pick_cmd(args, picker=None):
    if picker is None:
        try:
            picker = library_picker()
        except OSError as e:
            print("standins --wants-pick: no model library (%s); set GS_MODEL_LIBRARY" % e, file=sys.stderr)
            return 2
    known = {}
    if args.known:
        with open(args.known, encoding="utf-8") as f:
            known = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    per = wants_pick(manifests(args.paths), picks(), picker)
    over = 0
    for w in sorted(per):
        rows = per[w]
        if not rows and w not in known:
            continue
        cap = known.get(w, 0)
        bad = len(rows) > cap
        over += bad
        print("%-28s %3d props want a library pick (known %d)%s" % (w, len(rows), cap, "  FAIL" if bad else ""))
        for r in rows if bad else rows[:args.top]:
            print("    %-56s %-12s %-8s -> %s" % r)
    print("standins --wants-pick: %d worlds, %d props, %d worlds over their known count" % (
        len(per), sum(len(r) for r in per.values()), over))
    return 1 if over else 0


def text(rep, top, tiers):
    lines = []
    total = sum(rep["instances"].values()) or 1
    lines.append("%d worlds, %d models: " % (rep["worlds"], len(rep["models"])) + ", ".join(
        "%s %d (%.1f%%)" % (t, rep["instances"][t], 100.0 * rep["instances"][t] / total) for t in TIERS))
    rest = [e for e in rep["models"] if e["tier"] in tiers]
    for e in rest[:top]:
        lines.append("%3d maps %5d inst  %-11s %-60s %s%s" % (e["maps"], e["instances"], e["tier"], e["model"], e["stand_in"],
                                                              "  (picks.tsv has a newer pick: regen)" if e["stale"] else ""))
    if len(rest) > top:
        lines.append("... %d more" % (len(rest) - top))
    return lines


def cmd(args):
    if getattr(args, "wants_pick", False):
        return wants_pick_cmd(args)
    here = os.path.dirname(os.path.abspath(__file__))
    rep = build(manifests(args.paths), picks())
    tiers = tuple(args.tiers.split(","))
    bad = [t for t in tiers if t not in TIERS]
    if bad:
        print("standins: unknown tier %s (tiers: %s)" % (",".join(bad), ",".join(TIERS)), file=sys.stderr)
        return 2
    silent = silent_sound_rows(os.path.join(here, "free_sounds.tsv"))
    rep["silent_sound_rows"] = silent
    if args.json:
        json.dump(rep, sys.stdout, indent=1)
        print()
    else:
        print("\n".join(text(rep, args.top, tiers)))
        print("sounds silent by rule (free_sounds.tsv rows with no stand-in): %d: %s" % (len(silent), " ; ".join(silent)))
    left = [e for e in rep["models"] if e["tier"] in tiers]
    return 1 if args.strict and left else 0
