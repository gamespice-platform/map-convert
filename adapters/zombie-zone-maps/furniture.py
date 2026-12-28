"""Box furniture the world pack already draws textured: the importer leaves it out.

`import_bsp` writes a game primitive into a document's "props" for every source prop in the spec's
prop_models, and the world pack draws that source entity again as a textured stand-in.
A box piece goes only when all of these hold: it is furniture; the world has its textured twin
(same source model mapped to this id, same x/z); the box intersects a textured "lib/" prop;
and solid_props collision stays where it stood. Without a built world or solid_props (a map's
first import) everything is kept: import it again once both exist.
"""
import json
import math
import os

# Containers, barrels, vehicles, fences and shop fixtures are cover or loot spots: never touched.
FURNITURE = ("furniture_", "urban_detail-bench", "graveyard_bench")
CONTAINERS = ("furniture_cardboard_box",)
NEAR = 0.3  # import_bsp's drop_props radius, per axis
DEEP = 0.02  # an overlap under this is two things touching


def corners(x, z, w, d, yaw):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return [(x + c * a + s * b, z - s * a + c * b) for a, b in ((w / 2, d / 2), (w / 2, -d / 2), (-w / 2, -d / 2), (-w / 2, d / 2))]


def overlap(a, b):
    """True when two yawed boxes (x, y_centre, z, w, h, d, yaw) share volume."""
    if min(a[1] + a[4] / 2, b[1] + b[4] / 2) - max(a[1] - a[4] / 2, b[1] - b[4] / 2) <= DEEP:
        return False
    pa = corners(a[0], a[2], a[3], a[5], a[6])
    pb = corners(b[0], b[2], b[3], b[5], b[6])
    for poly in (pa, pb):
        for i in range(2):
            nx, nz = poly[i + 1][1] - poly[i][1], poly[i][0] - poly[i + 1][0]
            n = math.hypot(nx, nz) or 1.0
            ea = [(x * nx + z * nz) / n for x, z in pa]
            eb = [(x * nx + z * nz) / n for x, z in pb]
            if min(max(ea), max(eb)) - max(min(ea), min(eb)) <= DEEP:
                return False
    return True


def judge(doc, world, models, sizes):
    """(dropped, kept-with-reason) for one map's furniture pieces."""
    textured, twins = [], []
    for p in world.get("props", []):
        lib = str(p.get("stand_in", "")).startswith("lib/")
        b = p.get("bounds")
        box = (b["at"][0], b["at"][1], b["at"][2], b["box"][0], b["box"][1], b["box"][2], b.get("yaw", 0.0)) if b else None
        if lib and box:
            textured.append(box)
        cid = models.get(str(p.get("model", "")).lower().replace("//", "/"))
        if cid:
            twins.append((cid, p["at"], lib, box))
    solids = [(s[0], s[1], s[2], s[3], s[4], s[5], s[6] if len(s) > 6 else 0.0) for s in doc.get("solid_props", [])]
    rests = [e["at"] for key in ("items", "caches", "posts") for e in doc.get(key, []) if isinstance(e, dict) and "at" in e]
    gone, kept = [], []
    for piece in doc.get("props", []):
        cid, at = piece["id"], piece["at"]
        if not cid.startswith(FURNITURE) or cid.startswith(CONTAINERS):
            continue
        w, h, d = sizes[cid]
        box = (at[0], at[1] + h / 2, at[2], w, h, d, piece.get("yaw", 0.0))
        mine = [t for t in twins if t[0] == cid and abs(t[1][0] - at[0]) < NEAR and abs(t[1][2] - at[2]) < NEAR]
        why = ""
        if not mine:
            why = "no source twin in the world"
        elif not any(t[2] for t in mine):
            why = "twin not a textured common prop"
        elif not any(overlap(box, t) for t in textured):
            why = "intersects no textured prop (mostly dropped from an upper floor)"
        elif not any(overlap(box, s) for s in solids) and not any(t[3] and any(overlap(t[3], s) for s in solids) for t in mine if overlap(box, t[3] or box)):
            why = "only collision here"
        elif any(abs(r[0] - at[0]) < w / 2 and abs(r[2] - at[2]) < d / 2 and -0.1 < r[1] - at[1] < h + 0.5 for r in rests):
            why = "an item, cache or post rests on it"
        if why:
            kept.append((piece, why))
        else:
            gone.append(piece)
    # drop_props knows only x and z: a piece that shares its spot with a kept one stays.
    ids = {id(p) for p in gone}
    stay = [p for p in doc.get("props", []) if id(p) not in ids]
    while True:
        shared = [g for g in gone if any(abs(g["at"][0] - k["at"][0]) < NEAR and abs(g["at"][2] - k["at"][2]) < NEAR for k in stay)]
        if not shared:
            return gone, kept
        for g in shared:
            gone.remove(g)
            stay.append(g)
            kept.append((g, "shares its spot with a kept prop"))


def drop_covered(doc, repo_root, prop_models, sizes):
    """Removes the covered pieces from `doc["props"]` and returns them."""
    path = os.path.join(repo_root, "world", str(doc.get("world", "")), doc["id"] + ".json")
    if not doc.get("world") or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        world = json.load(f)
    gone, _kept = judge(doc, world, {k.lower(): v for k, v in prop_models.items()}, sizes)
    ids = {id(p) for p in gone}
    doc["props"] = [p for p in doc["props"] if id(p) not in ids]
    return gone
