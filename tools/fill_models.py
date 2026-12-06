#!/usr/bin/env python3
"""Per-world model counts, the plan from the picker, and the before/after table behind tools/fill_models.sh.

    fill_models.py count REPO [ids...] [--out FILE]          three counts per world, as JSON
    fill_models.py plan  REPO OLD_PICKS NEW_PICKS [--before FILE] [--out FILE]
                                                             which worlds a new picks.tsv would change
    fill_models.py table BEFORE [AFTER] [--plan FILE] [--threshold N]
                                                             the table; exit 3 when a world is over the threshold

The three counts of a world's props (worlds/<id>/<id>.json):
  resolved  a stand_in whose model file is in the store the world names (licence.model_store, relative to the world's
            folder; the file is its model_stand_ins row's store_file), or a gs-map prop (<id>.glb in GS_MAP_PROPS);
  boxed     no stand_in at all: the converter's fit pass drew a neutral block (the model is in boxed_models);
  missing   a stand_in whose model is not in that store: what the Nightly Map Manager draws as "(missing)".
"""
import argparse
import collections
import json
import os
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
    return [n for n in names if os.path.isfile(os.path.join(base, n, n + ".json"))]


def props_dir():
    env = os.environ.get("GS_MAP_PROPS")
    if env:
        return env
    cand = os.path.expanduser("~/godot/gs-map/addons/gs_map/props")
    return cand if os.path.isdir(cand) else ""


def count_world(root, mid, pdir):
    wdir = os.path.join(root, "worlds", mid)
    doc = _load(os.path.join(wdir, mid + ".json"))
    if not isinstance(doc, dict):
        return None
    lic = doc.get("licence") if isinstance(doc.get("licence"), dict) else {}
    rows = {r.get("stand_in"): r for r in lic.get("model_stand_ins") or [] if isinstance(r, dict)}
    store = lic.get("model_store")
    sdir = os.path.normpath(os.path.join(wdir, store)) if store else ""
    c = {"props": 0, "resolved": 0, "boxed": 0, "missing": 0}
    boxed, missing = collections.Counter(), collections.Counter()
    cache = {}
    for p in doc.get("props") or []:
        c["props"] += 1
        s = p.get("stand_in")
        if not s:
            c["boxed"] += 1
            boxed[p.get("model") or "(none)"] += 1
            continue
        if s not in cache:
            if str(s).startswith("lib/"):
                r = rows.get(s) or {}
                rel = r.get("store_file") or r.get("file")
                cache[s] = bool(rel and sdir and os.path.isfile(os.path.join(sdir, rel)))
            else:
                # a gs-map prop; with no props folder to look in, the stand-in counts as resolved
                cache[s] = (not pdir) or any(os.path.isfile(os.path.join(pdir, s + e)) for e in (".glb", ".gltf"))
        if cache[s]:
            c["resolved"] += 1
        else:
            c["missing"] += 1
            missing[s] += 1
    c["boxed_models"] = dict(boxed.most_common())
    c["missing_ids"] = dict(missing.most_common())
    return c


def cmd_count(a):
    root = os.path.abspath(a.repo)
    pdir = props_dir()
    out = {}
    for mid in a.ids or world_ids(root):
        c = count_world(root, mid, pdir)
        if c is not None:
            out[mid] = c
    text = json.dumps(out, indent=1, sort_keys=True)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0


def _rows(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f.read().splitlines():
                if ln and not ln.startswith("#"):
                    c = ln.split("\t")
                    out[c[0]] = c
    except OSError:
        pass
    return out


def cmd_plan(a):
    """Models whose picks.tsv row differs between OLD and NEW, and per world the boxed props a changed pick can fill."""
    old, new = _rows(a.old), _rows(a.new)
    changed = sorted(m for m in new if new[m] != old.get(m))
    before = _load(a.before) if a.before else None
    root = os.path.abspath(a.repo)
    cs = set(changed)
    plan = {}
    for mid in (before.keys() if before else world_ids(root)):
        doc = _load(os.path.join(root, "worlds", mid, mid + ".json")) or {}
        used = collections.Counter(p.get("model") for p in doc.get("props") or [] if p.get("model") in cs)
        if not used:
            continue
        fill = sum(n for m, n in used.items() if before and m in (before.get(mid, {}).get("boxed_models") or {}))
        plan[mid] = {"changed_props": sum(used.values()), "fill_boxed": fill}
    out = {"changed_models": changed, "worlds": plan}
    text = json.dumps(out, indent=1, sort_keys=True)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0


def cmd_table(a):
    before = _load(a.before) or {}
    after = _load(a.after) if a.after else None
    plan = (_load(a.plan) or {}).get("worlds", {}) if a.plan else {}
    hdr = "%-26s %6s | %6s %6s %6s |" % ("map", "props", "res", "boxed", "miss")
    if after is not None:
        hdr += " %6s %6s %6s | %s" % ("res", "boxed", "miss", "change")
    elif plan:
        hdr += " %s" % "plan (props the new picks change / boxed they fill)"
    print(hdr)
    tot_b, tot_a = collections.Counter(), collections.Counter()
    over = []
    for mid in sorted(before, key=lambda m: -(before[m]["boxed"] + before[m]["missing"])):
        b = before[mid]
        line = "%-26s %6d | %6d %6d %6d |" % (mid[:26], b["props"], b["resolved"], b["boxed"], b["missing"])
        for k in ("props", "resolved", "boxed", "missing"):
            tot_b[k] += b[k]
        cur = b
        if after is not None:
            x = after.get(mid) or b
            cur = x
            d = (x["boxed"] + x["missing"]) - (b["boxed"] + b["missing"])
            line += " %6d %6d %6d | %s" % (x["resolved"], x["boxed"], x["missing"], ("%+d unresolved" % d) if d else "-")
        elif mid in plan:
            line += " %d / %d" % (plan[mid]["changed_props"], plan[mid]["fill_boxed"])
        for k in ("props", "resolved", "boxed", "missing"):
            tot_a[k] += cur[k]
        if cur["boxed"] + cur["missing"] > a.threshold:
            over.append(mid)
        if a.all or cur["boxed"] + cur["missing"] or b["boxed"] + b["missing"]:
            print(line)
    print("-" * len(hdr))
    line = "%-26s %6d | %6d %6d %6d |" % ("TOTAL (%d maps)" % len(before), tot_b["props"], tot_b["resolved"], tot_b["boxed"], tot_b["missing"])
    if after is not None:
        line += " %6d %6d %6d |" % (tot_a["resolved"], tot_a["boxed"], tot_a["missing"])
    print(line)
    print("over the threshold of %d unresolved props: %d map(s)%s" % (a.threshold, len(over), (": " + ", ".join(over)) if over else ""))
    return 3 if over else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("repo")
    c.add_argument("ids", nargs="*")
    c.add_argument("--out")
    p = sub.add_parser("plan")
    p.add_argument("repo")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--before")
    p.add_argument("--out")
    t = sub.add_parser("table")
    t.add_argument("before")
    t.add_argument("after", nargs="?")
    t.add_argument("--plan")
    t.add_argument("--threshold", type=int, default=10)
    t.add_argument("--all", action="store_true", help="also the maps with nothing unresolved")
    a = ap.parse_args(argv)
    return {"count": cmd_count, "plan": cmd_plan, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
