"""The texture gate of a map repository's converted worlds: per map, which original textures are drawn missing, flat or wrong.

Each world manifest (`worlds/<id>/<id>.json`) records, per surface, the original texture, its average colour
(the sRGB of the map's own texdata reflectivity, so of its `$basetexture`) and the free set drawn instead.
A material is listed under each class it falls in, its area summed over the map:

| class | means |
|---|---|
| `untextured` | no free replacement recorded at all |
| `flat` | drawn as one generated flat colour (`generated:flat`); one whose original is itself that flat colour (`flat_is_right`: a plain black or white) is correct and not listed |
| `unmapped` | no rule tier named it (coverage `textures_unmapped`); the colour fallback picked something |
| `opaque` | see-through in the original, drawn opaque (coverage `surfaces_opaque`) |
| `devgrid` | drawn with a prototype grid (`GRID_SOURCES`) |
| `wrong` | the drawn set's average colour is over `WRONG` from the original's (a blend: its first layer, the one the colour describes) |

The gate is a ratchet: `known` (the repository's `tools/texture_gate_known.json`) lists each map's accepted entries,
and any entry not in it fails, so a regen can only shrink the lists. `untextured` and `devgrid` have a floor of zero: any entry fails. `--write-known` records the current state.
"""

import csv
import glob
import json
import os

from . import licence, pbrmap

CLASSES = ("untextured", "flat", "unmapped", "opaque", "devgrid", "wrong")
# Classes with a floor of zero: `known` never accepts an entry. A world drawn with a prototype grid reads as a black void
# with white lines in the game (cp-orange-x3, video 2026-12-13), and an untextured surface draws nothing.
ZERO_CLASSES = ("untextured", "devgrid")
# Sources that are prototype grids. GameSpice's own sets are drawn hazard stripes, pin-only but no grid.
GRID_SOURCES = ("kenney",)
WRONG = 0.2         # sRGB Euclidean distance: 0.2 is a sand read as a dark mud, a grey roof drawn terracotta
MIN_AREA = 2.0      # m2 under which a material is too small to see as wrong


# the library manifest's id, source and colour, committed so a machine without the library (CI, a shell without
# $GS_ART_LIBRARY) still checks `wrong` and `devgrid`; tools/texture_gate.py --snapshot rewrites it
SET_COLOURS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rules", "pbr", "set_colours.tsv")


def load_sets(root=None, snapshot=SET_COLOURS):
    """{library set id: (colour, source)}: the committed snapshot, with the library's own manifest over it."""
    out = {}
    path = os.path.join(root or pbrmap.library_root(), "manifest.tsv")
    for path, cols in ((snapshot, (0, 1, 2)), (path, (0, 1, 6))):
        if not path or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            for row in csv.reader(f, delimiter="\t"):
                if len(row) >= cols[2] + 3 and not row[0].startswith("#"):
                    try:
                        out[row[cols[0]]] = (tuple(float(v) for v in row[cols[2]:cols[2] + 3]), row[cols[1]].lower())
                    except ValueError:
                        continue
    return out


def write_snapshot(root=None, path=SET_COLOURS):
    """Rewrite the committed snapshot from the library manifest; the number of sets, 0 (nothing written) without one."""
    sets = load_sets(root, snapshot=None)
    if sets:
        with open(path, "w", encoding="utf-8") as f:
            f.write("# id<TAB>source<TAB>r<TAB>g<TAB>b of the art library's sets (tools/texture_gate.py --snapshot)\n")
            for sid, (colour, source) in sorted(sets.items()):
                f.write("%s\t%s\t%s\n" % (sid, source, "\t".join("%g" % v for v in colour)))
    return len(sets)


def uncoloured(doc, sets):
    """The library sets `doc` draws that `sets` has no colour for: `wrong` and `devgrid` cannot be judged for them."""
    ids = (_set_id(s.get(k)) for s in doc.get("surfaces", []) for k in ("free", "free2"))
    return sorted({i for i in ids if i and i not in sets})


def _set_id(free):
    return free[len("pbr:" + pbrmap.GENERIC):] if free and free.startswith("pbr:" + pbrmap.GENERIC) else None


def distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


TINT_SLACK = 0.02    # drawn_colour: how much further from the original a tint may take a set
TRUE_BLACK = 0.03    # sRGB: a texture averaging this has no pixel a player tells from black


def flat_is_right(material, colour, free, uniform=False):
    """True when the original is itself one flat colour and `free` draws that colour: `tools/toolsblack`, a texture
    plain black or white by name and measure, one measured as black, one bright solid colour (neon), or one whose
    pixels are all one colour (`uniform`)."""
    if material == licence.BLACK_TOOL or colour and max(colour[:3]) <= TRUE_BLACK:
        return free == licence.BLACK_FREE
    if uniform and colour and free == licence.flat_key(colour, True):
        return True
    own = pbrmap.plain(material, colour) or pbrmap.solid_colour(material, colour, "flat" if str(free).startswith("generated:flat:") else None)
    return bool(own) and free == licence.flat_key(own)


def drawn_colour(surface, average):
    """The colour gs-map draws a set of average `average` in: a map pin's tint on its `pbr_` set (or `a+b` blend) multiplies it, unless
    that takes the set further from the original's colour than untinted (past TINT_SLACK; `GSMapSurfaces.pin_tint`)."""
    generic, tint = str(surface.get("generic") or ""), surface.get("tint")
    ids = generic.split("+")
    pinned = surface.get("free") == "pbr:" + ids[0] and (len(ids) == 1 or len(ids) == 2 and surface.get("free2") == "pbr:" + ids[1])
    if tint and ids[0].startswith(pbrmap.GENERIC) and pinned:
        tinted = [a * t for a, t in zip(average[:3], tint)]
        colour = surface.get("colour")
        if not colour or distance(colour, tinted) <= distance(colour, average) + TINT_SLACK:
            return tinted
    return average


def classify(doc, coverage=None, sets=None, wrong=WRONG, min_area=MIN_AREA):
    """{class: {material: area m2}} of one world manifest `doc` and its coverage record."""
    sets = load_sets() if sets is None else sets
    lists = (coverage or {}).get("lists", {})
    unmapped = {m.lower() for m in lists.get("textures_unmapped", [])}
    opaque = {m.lower() for m in lists.get("surfaces_opaque", [])}
    out = {c: {} for c in CLASSES}
    area = {}
    for s in doc.get("surfaces", []):
        mat = str(s.get("material") or "").lower()
        a = float(s.get("area") or 0.0)
        area[mat] = area.get(mat, 0.0) + a
        free = s.get("free")
        hits = []
        if not free:
            hits.append("untextured")
        elif free.startswith("generated:flat") and not flat_is_right(mat, s.get("colour"), free, s.get("uniform", False)):
            hits.append("flat")
        picked = [sets.get(i) for i in (_set_id(free), _set_id(s.get("free2"))) if i]
        picked = [p for p in picked if p]
        if any(src in GRID_SOURCES for _c, src in picked):
            hits.append("devgrid")
        first = sets.get(_set_id(free))
        if first and s.get("colour") and distance(s["colour"], drawn_colour(s, first[0])) > wrong:
            hits.append("wrong")
        for c in hits:
            out[c][mat] = out[c].get(mat, 0.0) + a
    for mat in area:
        if mat in unmapped:
            out["unmapped"][mat] = area[mat]
        if mat in opaque:
            out["opaque"][mat] = area[mat]
    out["wrong"] = {m: a for m, a in out["wrong"].items() if a >= min_area}
    return {c: {m: round(a, 1) for m, a in sorted(v.items())} for c, v in out.items()}


def worlds(repo, ids=()):
    """[(id, manifest path, coverage path or None)] of a map repository's worlds: `worlds/<id>/<id>.json`, or
    `world/<game>_world_<id>/<id>.json` where each world is a pack of its own (Zombie Zone)."""
    out = []
    for path in sorted(glob.glob(os.path.join(repo, "worlds", "*", "*.json")) + glob.glob(os.path.join(repo, "world", "*_world_*", "*.json"))):
        mid = os.path.basename(os.path.dirname(path))
        if os.path.basename(os.path.dirname(os.path.dirname(path))) == "world":
            mid = mid.split("_world_", 1)[1]
        if os.path.basename(path) != mid + ".json" or (ids and mid not in ids):
            continue
        cov = path[:-len(".json")] + ".coverage.json"
        out.append((mid, path, cov if os.path.isfile(cov) else None))
    return out


def new_entries(report, known):
    """{class: [material]} of `report` that `known` (one map's accepted lists) does not hold."""
    out = {}
    for c in CLASSES:
        accepted = () if c in ZERO_CLASSES else known.get(c, [])
        extra = sorted(set(report.get(c, {})) - set(accepted))
        if extra:
            out[c] = extra
    return out


def run(repo, ids=(), known=None, sets=None, wrong=WRONG):
    """{id: {"classes": report, "new": new entries, "wrong_share": wrong area / drawn area}} of every world."""
    sets = load_sets() if sets is None else sets
    known = known or {}
    out = {}
    for mid, path, cov in worlds(repo, ids):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        coverage = None
        if cov:
            with open(cov, encoding="utf-8") as f:
                coverage = json.load(f)
        rep = classify(doc, coverage, sets, wrong)
        total = sum(float(s.get("area") or 0.0) for s in doc.get("surfaces", [])) or 1.0
        out[mid] = {"classes": rep, "new": new_entries(rep, known.get(mid, {})),
                    "uncoloured": uncoloured(doc, sets), "wrong_share": round(sum(rep["wrong"].values()) / total, 4)}
    return out


def known_of(result):
    """The `known` file recording `result` as accepted."""
    return {mid: {c: sorted(r["classes"][c]) for c in CLASSES if r["classes"][c] and c not in ZERO_CLASSES} for mid, r in sorted(result.items())}
