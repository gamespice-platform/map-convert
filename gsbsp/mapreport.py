"""The report of every mapping a conversion used: `<map>.mappings.json`.

One entry per original name and what stands in for it, with the rule that chose it and the
replacement's source and licence. Original names with no mapping are listed too (`unmapped`).
Only names are written, never a source game's asset. Built from the manifest and, when given,
the coverage report and the `RuleSet`, so `bsp.py mappings` also reports maps converted earlier.
"""

import json
import os
import sys

from . import classes, mappings_db

FORMAT = "gs-bsp-mappings"
CREDIT = ("source", "url", "author", "licence")
UNMAPPED_MODELS = ("placeholder_box", "measured_box", "box")


def _entry(kind, original, replacement="", rule="", unmapped=False, count=1, credit=None, **extra):
    e = {"kind": kind, "original": original, "replacement": replacement, "rule": rule, "unmapped": bool(unmapped), "count": count}
    e.update({c: (credit or {}).get(c, "") or "" for c in CREDIT})
    e.update(extra)
    return e


def _sound_name(name):
    """A sound's path as the mapping tables write it: lower case, forward slashes."""
    return str(name).lower().replace("\\", "/")


def entries(doc, coverage=None, rs=None):
    lists = (coverage or {}).get("lists", {})
    used = rs.used if rs else {}
    lic = doc.get("licence", {})
    out = []

    def tier(kind, name, fallback):
        table = used.get(kind, {})
        for n in (name, name.lower(), name.upper()):
            if table.get(n):
                return table[n]
        return fallback

    missed = {n.lower() for n in lists.get("textures_unmapped", ())}
    free = {}
    for t in lic.get("textures", []):
        key = t.get("key") or "%s:%s" % (t.get("kind"), t.get("generic"))
        free[key] = t
        for name in t.get("sources", []):
            how = t.get("how", "")
            out.append(_entry("texture", name, t.get("generic", ""), tier("textures", name, "auto:" + how if how else "recorded"),
                              how == "flat" or name.lower() in missed, credit=t,
                              file=t.get("fallback_file") or t.get("file", "")))
    seen = {e["original"].lower() for e in out}
    for name in lists.get("textures_unmapped", ()):
        if name.lower() not in seen:
            out.append(_entry("texture", name, rule="none", unmapped=True))
    for s in doc.get("skin_materials", []):
        t = free.get(s.get("free"), {})
        out.append(_entry("material", s["material"], t.get("generic") or s.get("free", ""),
                          tier("materials", s["material"], "skin"), credit=t, file=t.get("fallback_file") or t.get("file", "")))

    stands = {r["stand_in"]: r for r in lic.get("model_stand_ins", [])}
    names = set()
    for m in lic.get("models", []):
        bare = m["model"].replace("models/", "", 1)
        names.add(bare)
        stand = m.get("stand_in", "")
        row = stands.get(stand, {})
        missing = stand in UNMAPPED_MODELS
        rule = tier("models", bare, "library" if stand.startswith("lib/") else "recorded")
        out.append(_entry("model", m["model"], stand, "none" if stand == "placeholder_box" else rule, missing,
                          m.get("count", 1), row, file=row.get("store_file") or row.get("file", "")))
    for name in lists.get("models_unmapped", ()):
        if name.replace("models/", "", 1) not in names:
            out.append(_entry("model", "models/" + name.replace("models/", "", 1), rule="none", unmapped=True))

    credits = {r["stand_in"]: r for r in lic.get("sounds", [])}
    sounds = {}
    for s in (doc.get("sounds") or {}).get("ambient", []):
        name = _sound_name(s.get("message") or "")
        if name:
            sounds.setdefault(name, [s.get("stand_in", ""), 0])[1] += 1
    if rs:
        view = rs.sounds_view()
        for name, by in list(used.get("sounds", {}).items()):
            name = _sound_name(name)
            if by and name not in sounds:
                sounds[name] = [(view.get(name) or {}).get("stand_in", ""), 1]
    for name in map(_sound_name, lists.get("sounds_unmapped", ())):
        if name not in sounds:
            sounds[name] = ["", 1]
    for name, (stand, n) in sorted(sounds.items()):
        rule = tier("sounds", name, "recorded" if stand else "none")
        # an empty stand-in from a rule row is silence on purpose, not a gap
        out.append(_entry("sound", name, stand, rule, not stand and rule in ("none", "recorded"), n, credits.get(stand)))

    sky = ((doc.get("environment") or {}).get("sky") or {}).get("name")
    if sky:
        out.append(_entry("sky", sky, "engine sky from the map's light", "environment"))

    report = doc.get("entity_report") or {}
    for treatment, found in sorted((report.get("by_treatment") or {}).items()):
        for name, n in sorted(found.items()):
            gap = name in report.get("unknown", {}) or name in lists.get("classes_unmapped", ())
            component = rs.component(name) if rs else classes.component(name)
            out.append(_entry("entity", name, "" if treatment == "dropped" else component, tier("classes", name, "none" if gap else "default"),
                              gap, n, treatment=treatment))
    return out


def build(doc, coverage=None, rs=None, game="", map_name="", sha256=""):
    found = entries(doc, coverage, rs)
    return {"format": FORMAT, "version": 1, "map": map_name or doc.get("name", ""), "game": game,
            "sha256": sha256 or (doc.get("source") or {}).get("sha256", ""),
            "counts": {"entries": len(found), "unmapped": sum(1 for e in found if e["unmapped"])}, "entries": found}


def write(path, report):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, sort_keys=True)
        f.write("\n")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def of_manifest(path, game=""):
    """The report of an already converted map, from its manifest and the coverage beside it; None for a file that is no manifest."""
    doc = _load(path)
    if not isinstance(doc, dict) or "licence" not in doc or "surfaces" not in doc:
        return None
    cov = path[:-len(".json")] + ".coverage.json"
    return build(doc, _load(cov) if os.path.isfile(cov) else None, game=game or mappings_db.game_of(path),
                 map_name=os.path.basename(os.path.dirname(os.path.abspath(path))))


def cmd(args):
    rc = 0
    for path in args.manifests:
        try:
            rep = of_manifest(path, args.game or "")
        except (ValueError, OSError, KeyError) as e:
            print("mappings: %s: %s" % (path, e), file=sys.stderr)
            rc = 1
            continue
        if rep is None:
            print("mappings: %s is not a converted map's manifest" % path, file=sys.stderr)
            rc = 1
            continue
        out = path[:-len(".json")] + ".mappings.json"
        if args.out_dir:
            os.makedirs(args.out_dir, exist_ok=True)
            out = os.path.join(args.out_dir, "%s.%s.mappings.json" % (rep["game"] or "map", rep["map"]))
        write(out, rep)
        print("%s: %d mappings, %d unmapped -> %s" % (path, rep["counts"]["entries"], rep["counts"]["unmapped"], out))
    return rc


def add_parser(sub):
    mp = sub.add_parser("mappings", help="write <map>.mappings.json for already converted maps (gsbsp/mapreport.py)")
    mp.add_argument("manifests", nargs="+", help="map manifest json files")
    mp.add_argument("--out-dir", help="write the reports here instead of beside each manifest")
    mp.add_argument("--game", help="default: the maps repo's name, from the manifest's path")
