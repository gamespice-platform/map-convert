#!/usr/bin/env python3
"""Redraw the cut-out surfaces a converted world shows as leaves though they are no plant, without converting it again.

    python3 -P tools/recard.py [--check] [--rules DIR] [--store pbr-library] <world root or manifest.json> ...

Applies today's materials.tsv rows, names and measured colours (gsbsp.materials, gsbsp.mesh.pinned_over_card) to every surface whose look is
`foliage_card`, and picks again for a surface a set `pbrmap.pickable` now refuses (a concrete pillar as grass pavers). --rules is the maps
repository's tools/convert; --store is where the world's texture sets are, and a set it does not hold is an error, as nothing would ship it.
Rewrites the manifest, its texture credits and the small images beside it; meshes and collision are not touched. --check only lists.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gsbsp import licence, materials, pbrmap, rules, textures  # noqa: E402
from swap_standins import manifests, write  # noqa: E402

CARD = "foliage_card"


def look(s, rs):
    """The see-through look the surface of a foliage card has by today's rules (None: solid)."""
    name, up = s["material"], s["material"].upper()
    row = rs.material(name, s.get("generic"))
    if row and row["kind"]:
        return None if row["kind"] == "opaque" else row["kind"]
    named = materials._card_by_name(up)
    if named:
        return named
    pin = str(rs.pinned(name) or "")
    if pin.startswith(pbrmap.GENERIC):
        return None
    if (rs.texture(name) or ("",))[0] == CARD:      # a person's row
        return CARD
    if materials.FRAME.search(up):
        return "grate"
    return CARD if pin or not s.get("colour") or materials.leafy(s["colour"]) else None


def refused(s):
    """Whether the surface draws a photo set colour alone may not pick for its name."""
    sid = str(s.get("free", "")).replace("pbr:" + pbrmap.GENERIC, "", 1)
    return not s.get("glass") and not s.get("alpha_offset") and any(sid.startswith(k) and not re.search(rx, s["material"].lower())
                                                                     for k, rx in pbrmap.ONLY_FOR.items())


def redraw(s, rs, table):
    """Redraws one surface in place; returns its new licence record, or None when it stays as it is."""
    name, pin = s["material"], rs.pinned(s["material"])
    if s.get("glass") == CARD:
        kind = look(s, rs)
        if kind == CARD:
            return None
        s.pop("glass")
        if kind:
            s["glass"] = kind
        else:
            hit = rs.texture(name)
            s["generic"] = pin if str(pin or "").startswith(pbrmap.GENERIC) else s.get("generic")
            s.pop("tint", None)
            if hit and hit[1]:
                s["tint"] = list(hit[1])
            flags = [f for f in s.get("material_flags", []) if f not in ("translucent", "alpha_test")]
            s.pop("material_flags", None)
            if flags:
                s["material_flags"] = flags
            if "two_sided" in flags:
                s["two_sided"] = True
    elif pin or not refused(s):
        return None
    g = s["glass"] if s.get("glass") in table else s.get("generic")
    rec = licence.replacement(g, s.get("colour"), table, name, s.get("glass") or s.get("decal") or s.get("water") or pin, s.get("uniform", False))
    if licence._key(rec) == s["free"]:
        return None
    s["free"] = licence._key(rec)
    return rec


def recredit(doc, touched, new, store, outdir):
    """Counts the texture rows of the keys in `touched` again, with a row for each of the records `new` {key: record}."""
    block = doc["licence"]
    rows = {t["key"]: t for t in block["textures"]}
    use = {k: [0, 0.0, set()] for k in touched}
    for s in doc["surfaces"]:
        for k in (s.get("free"), s.get("free2")):
            if k in use:
                use[k][0] += 1
                use[k][1] += s.get("area", 0.0)
                use[k][2].add(s["material"])
    for r in doc.get("skin_materials", []):
        if r["free"] in use:
            use[r["free"]][2].add(r["material"])
    total = sum(t["area"] for t in block["textures"] if t["kind"] == "pbr") or 1.0
    for k, (n, area, names) in use.items():
        if not names:
            rows.pop(k, None)
            continue
        t = rows.setdefault(k, dict(new.get(k, {}), key=k))
        t.update(surfaces=n, area=round(area, 1), sources=sorted(names))
        if t["kind"] != "pbr":
            path = os.path.join(outdir, t["file"])
            if not os.path.exists(path):
                textures.write(path, t["generic"], t["colour"], grain=t.get("grain"))
            continue
        sid = t["file"].split("/")[-1]
        held = [x for x in ("2k", "1k") if os.path.isfile(os.path.join(store, sid, x, "albedo.webp"))]
        if not held:
            raise SystemExit("recard: %s does not hold %s" % (store, sid))
        want = pbrmap.tier_for(area / total)
        t["tier"] = want if want in held else held[0]
    block["textures"] = list(rows.values())
    licence.small_albedos(block, outdir, store)


def recard(doc, rs, table):
    """Redraws the surfaces of a manifest in place; returns ({material: [surfaces, old key, new key, area]}, new records, touched keys)."""
    done, new, touched = {}, {}, set()
    for s in doc["surfaces"]:
        old = s.get("free")
        rec = redraw(s, rs, table)
        if rec:
            new.setdefault(s["free"], rec)
            touched |= {old, s["free"]}
            d = done.setdefault(s["material"], [0, old, s["free"], 0.0])
            d[0], d[3] = d[0] + 1, d[3] + s.get("area", 0.0)
    return done, new, touched


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--rules")
    ap.add_argument("--store")
    ap.add_argument("paths", nargs="+")
    a = ap.parse_args(argv)
    pbrmap.ENABLED = True       # as regen does
    if not pbrmap.library():
        raise SystemExit("recard: no art library (GS_ART_LIBRARY): nothing to pick a set from")
    changed = 0
    for path in manifests(a.paths):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        if "licence" not in doc:
            continue
        name = os.path.basename(path)[:-5]
        mine = os.path.join(a.rules, "maps", name + ".json") if a.rules else ""
        rs = rules.RuleSet.build(game=a.rules, map_rules=mine if os.path.isfile(mine) else None)
        done, new, touched = recard(doc, rs, rs.free_table())
        for m, (n, old, key, area) in sorted(done.items(), key=lambda kv: -kv[1][3]):
            print("%s\t%s\t%.0f m2 in %d\t%s -> %s" % (name, m, area, n, old, key))
        if not done:
            continue
        changed += 1
        if a.check:
            continue
        outdir = os.path.dirname(os.path.abspath(path))
        recredit(doc, touched, new, a.store or os.path.normpath(os.path.join(outdir, doc["licence"].get("pbr_store", "pbr"))), outdir)
        bad = licence.check(doc)
        if bad:
            raise SystemExit("%s: %s" % (name, "; ".join(bad[:5])))
        write(doc, path)
        licence.prune_textures(outdir)
    print("%d world(s) %s" % (changed, "to redraw" if a.check else "redrawn"))
    return 1 if a.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
