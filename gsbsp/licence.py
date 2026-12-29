"""The licence pass: no source-game texture or model leaves the importer.

Every texture a map draws is replaced by a free one: a photographic set from the addon's
`surfaces/` (ambientCG, CC0) through the generic id of `source_textures.tsv`, or an image
`textures.py` generates in the original's average colour. `annotate` records that for every
surface (`free` key) and in the manifest's `licence` block with URL, author and licence;
`check` fails on anything left without a free replacement. Models are never read: each is
listed with the stand-in a game's `PropTable` gives it, or `placeholder_box`. Sounds are
listed by `environment.sounds` and carry an empty `stand_in` until a free file is mapped.
"""

import collections
import os
import re
import sys

from . import modelmap
from . import nearest as _nearest
from . import pbrmap
from . import props as _props
from . import standins
from . import textures

HERE = os.path.dirname(os.path.abspath(__file__))
FREE_PATH = os.path.join(HERE, "free_textures.tsv")
ALLOWED = frozenset(("CC0-1.0", "MIT", "Public Domain", "CC-BY-4.0"))


def load(path=FREE_PATH):
    """{generic id: {kind, source, url, author, licence}} from the table; raises on a bad row."""
    table = {}
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        c = line.split("\t")
        if len(c) != 6:
            raise ValueError("%s:%d: want 6 columns, got %d" % (path, n, len(c)))
        table[c[0]] = dict(zip(("kind", "source", "url", "author", "licence"), c[1:]))
    return table


def _key(r):
    return "%s:%s" % (r["kind"], r["generic"]) if r["kind"] != "generated" else "generated:%s:%s" % (
        r["generic"], "".join("%02x" % round(c * 255) for c in r["colour"]))


# Drawn see-through metalwork: its image is all the colour it has, and eight steps turned rusty brown (0.28, 0.19, 0.13)
# into olive (surf_aim_akcolt's truss, 2026-12-22). The dev grid is the same: eighths drew dev/valuesand20's sand
# (0.56, 0.44, 0.32) olive (surf_eternity_v1); devsand is that texture's own speckled sand.
FINE_COLOUR = ("grate", "bars", "fence", "ladder", "devgrid", "devsand")


def _snap(colour, generic=None, fine=False):
    """Colour on a coarse grid, so a map's many near-equal averages share one generated image. `fine` for a
    texture that is itself one colour, whose own colour is the whole of its look."""
    steps = 32 if fine or generic in FINE_COLOUR else 8
    return [round(min(1.0, max(0.0, c)) * steps) / steps for c in (colour or (0.5, 0.5, 0.5))[:3]]


def flat_key(colour, fine=False):
    """The `free` key of a surface drawn as the generated flat image of `colour`."""
    return "generated:flat:" + "".join("%02x" % round(c * 255) for c in _snap(colour, fine=fine))


BLACK_TOOL = "tools/toolsblack"
BLACK_FREE = "generated:flat:000000"
NOT_SOLID = ("invisible", "water")    # a row that says the texture is not a painted surface at all


def name_colour(material):
    """A colour for a texture the compiler measured as black that its name still tells: `black` is
    black (a dark veil), a `white` light panel is a pale surface. None for any other name."""
    base = str(material or "").lower().replace("\\", "/").rsplit("/", 1)[-1]
    if base.startswith("black") or base.endswith("_black") or base == "toolsblack":
        return (0.04, 0.04, 0.04)
    if base.startswith("white"):
        return (0.9, 0.9, 0.9)
    return None


DEV_GRID = "devgrid"    # our own drawn measurement grid in the original's colour (gsbsp/textures.py)
_DEV = re.compile(r"(^|/)dev/|(^|/)dev_measure[^/]*$")
# dev/ textures that are no flat measurement surface: a liquid, glass, a sign, a screen or lamp, a see-through railing, plain sand
# (valuesand: speckle with no grid in the original).
# Each keeps what the rules give it.
_DEV_OTHER = re.compile(r"water|slime|glass|hazz?ard|monitor|tvoverlay|interiorlight|rails|valuesand")
_DEV_SAND = re.compile(r"(^|/)dev/valuesand\d+$")
DEV_SAND = "devsand"     # generated speckled sand in the original's colour
# a dev-style flat colour the compiler measured as black, told by its name (tfcustoms/color_orange)
_DEV_HUES = {"orange": (0.875, 0.5, 0.0), "grey": (0.5, 0.5, 0.5), "gray": (0.5, 0.5, 0.5), "red": (0.625, 0.25, 0.25), "blu": (0.25, 0.375, 0.625)}


def dev_sand(material):
    """True for dev/valuesand*, plain speckled sand in the original."""
    return bool(_DEV_SAND.search(str(material or "").lower().replace("\\", "/")))


def dev_grid(material):
    """True for a developer measurement texture, which is drawn as the grid look unless a person pinned another."""
    m = str(material or "").lower().replace("\\", "/")
    return not m.startswith("models/") and bool(_DEV.search(m)) and not _DEV_OTHER.search(m.rsplit("/", 1)[-1])


def _grid_colour(material, colour):
    if colour and max(colour[:3]) > 0.0:
        return colour
    base = str(material or "").lower().rsplit("/", 1)[-1]
    return next((c for name, c in _DEV_HUES.items() if name in base), (0.5, 0.5, 0.5))


def _photo_row(kind, table):
    """A table row of a photo set of this kind (for its URL, author and licence), or None."""
    for row in table.values():
        if row["kind"] == kind:
            return row
    return None


def _library_row(generic):
    """The free row of a library set (`pbr_<id>`) from the library itself, so a rules row that names a set no
    `free_textures.tsv` lists still draws it (it fell to the nearest colour, silently). None without that set."""
    if not str(generic or "").startswith(pbrmap.GENERIC):
        return None
    e = (pbrmap.library() or {}).get(generic[len(pbrmap.GENERIC):])
    return {"kind": "pbr", "source": e["source"], "url": e["url"], "author": e["author"], "licence": e["licence"]} if e else None


def replacement(generic, colour, table, material=None, pin=None, uniform=False):
    """The free replacement record of a surface of this generic id and average colour. A texture
    no row names gets the nearest photo set by name or colour (`how`), else a flat generated image. `pin` is the id a
    person chose for it, which a plain black or white texture's own flat colour does not beat. `uniform` is a
    texture measured as one colour: unpinned, it draws that colour and no photo set."""
    generic = str(generic or "").split("+")[0] or None    # a blend's `first+second` on a plain surface: its base texture
    measured, colour = colour, colour or name_colour(material)
    uniform = bool(uniform and measured and not pin and generic not in NOT_SOLID + ("grate", "bars", "fence", "ladder")
                   and not str(generic).startswith("glass"))
    if pin == DEV_GRID or not pin and dev_grid(material) and generic not in NOT_SOLID + ("grate", "bars") and not str(generic).startswith("glass"):
        colour, generic, pin = _grid_colour(material, measured), DEV_GRID, DEV_GRID
    elif str(material or "").lower() == BLACK_TOOL:    # the original draws it black: never a photo, never the grey of an unmeasured colour
        colour, generic = (0.0, 0.0, 0.0), "flat"
    elif not pin and generic not in NOT_SOLID and pbrmap.plain(material, measured):
        colour, generic = pbrmap.plain(material, measured), "flat"
    solid = measured[:3] if uniform else not pin and generic not in NOT_SOLID and pbrmap.solid_colour(material, measured, generic)
    if solid:
        colour, generic = solid, "flat"
    row = table.get(generic) or _library_row(generic)
    if pin == generic and row is None and str(pin or "").startswith(pbrmap.GENERIC) and pbrmap.library():
        print("warning: %s is pinned to %s, which the art library does not hold; it draws the nearest set" % (material, pin), file=sys.stderr)
    how = "table" if row else None
    gid = generic
    if row is None:
        kind, how = _nearest.nearest(material, colour)
        row = _photo_row(kind, table) if kind else None
        if row:
            gid = "nearest_" + kind
        else:
            row, gid, how = table["flat"], "flat", "flat"
    if not gid.startswith(pbrmap.GENERIC) and (row["kind"] != "generated" or gid == "flat") and not solid:
        e = pbrmap.choose(material, colour, row["kind"] if row["kind"] != "generated" else None)
        if e:
            gid, how = pbrmap.GENERIC + e["id"], "library"
            row = {"kind": "pbr", "source": e["source"], "url": e["url"], "author": e["author"], "licence": e["licence"]}
    r = {"generic": gid, "colour": _snap(colour, gid, uniform), "how": how}
    r.update(row)
    if r["kind"] == "generated":
        even = uniform and r["generic"] == "flat"    # one colour in the original: no blotches to draw over it
        if even:
            r["grain"] = textures.EVEN_GRAIN
        r["file"] = "textures/gen_%s_%s%s.png" % (r["generic"], "".join("%02x" % round(c * 255) for c in r["colour"]),
                                                  "_even" if even else "")
    elif r["kind"] == "pbr":
        r["file"] = "pbr/%s" % r["generic"][len(pbrmap.GENERIC):]
        r["metres"] = pbrmap.set_metres(r["generic"][len(pbrmap.GENERIC):])
    else:
        r["file"] = "surfaces/%s" % r["kind"]
    return r


def _blend_records(s, table=None, pin=None):
    """The library sets a blend displacement mixes, as replacement records, or [] without a library.
    `pin` is a map's, game's or pins.tsv row for the texture: `a+b` names both layers, a lone `a` the first
    (the base texture the surface's colour describes) and the second stays the one the name implies."""
    out = []
    for e in pbrmap.choose_layers(s.get("material"), s.get("colour"), s.get("layers"), s.get("colour2")) if pbrmap.ENABLED else []:
        r = {"generic": pbrmap.GENERIC + e["id"], "colour": _snap(s.get("colour") or [0.5, 0.5, 0.5]), "how": "blend", "kind": "pbr",
             "source": e["source"], "url": e["url"], "author": e["author"], "licence": e["licence"], "file": "pbr/" + e["id"],
             "metres": pbrmap.set_metres(e["id"])}
        out.append(r)
    if pin:
        ids = [g for g in str(pin).split("+") if g][:2]
        out = [replacement(g, s.get("colour"), table or load(), s.get("material"), g) for g in ids] + out[len(ids):]
    return out


def annotate(doc, outdir=None, table=None, prop_table=None, models=(), free_models=None, free_sounds=None, shaped=None, pbr_store=None, model_store=None, skins=(), pinned=None):
    """Add `free` to every surface of the manifest `doc` and a `licence` block; write the generated
    images under `outdir` when given. `models` is the placed model paths (static props and
    prop entities); `prop_table` a `PropTable` of the game's stand-ins; `pinned(material)` the generic id a
    person chose for a texture, or None (`rules.RuleSet.pinned`). Returns the block."""
    table = table or load()
    used = collections.OrderedDict()
    for s in doc["surfaces"]:
        recs = _blend_records(s, table, pinned(s.get("material")) if pinned else None) if s.get("alpha_offset") and (pinned and pinned(s.get("material")) or not dev_grid(s.get("material"))) else []
        if not recs:
            # a surface the converter made see-through from its material record draws the look, not its texture's photo
            g = s.get("glass") if s.get("glass") in table else s.get("generic")
            kept = s.get("glass") or s.get("decal") or s.get("water") or (pinned(s.get("material")) if pinned else None)
            recs = [replacement(g, s.get("colour"), table, s.get("material"), kept, s.get("uniform", False))]
        s["free"] = _key(recs[0])
        if len(recs) > 1:
            s["free2"] = _key(recs[1])
        for r in recs:
            key = _key(r)
            u = used.setdefault(key, dict(r, sources=collections.Counter(), surfaces=0, area=0.0))
            u["sources"][s["material"]] += 1
            u["surfaces"] += 1
            u["area"] += s.get("area", 0.0)
            if r["kind"] == "generated" and outdir:
                p = os.path.join(outdir, r["file"])
                if not os.path.exists(p):
                    textures.write(p, r["generic"], r["colour"], grain=r.get("grain"))
    have = {s["material"] for s in doc["surfaces"]}
    skin_rows = []
    for m in sorted(set(skins) - have):
        # a placed model's own skin: a converter that bakes the model into the mesh draws it, but no surface here has it
        r = replacement(None, None, table, m)
        key = _key(r)
        u = used.setdefault(key, dict(r, sources=collections.Counter(), surfaces=0, area=0.0))
        u["sources"][m] += 1
        if r["kind"] == "generated" and outdir and not os.path.exists(os.path.join(outdir, r["file"])):
            textures.write(os.path.join(outdir, r["file"]), r["generic"], r["colour"], grain=r.get("grain"))
        skin_rows.append({"material": m, "free": key})
    if skin_rows:
        doc["skin_materials"] = skin_rows
    total = sum(u["area"] for u in used.values() if u["kind"] == "pbr") or 1.0
    store = pbr_store or (os.path.join(outdir, "pbr") if outdir else None)
    free = []
    for key, u in used.items():
        u["sources"] = sorted(u["sources"])
        u["area"] = round(u["area"], 1)
        if u["kind"] == "pbr":
            u["tier"] = pbrmap.tier_for(u["area"] / total)
            if store:
                pbrmap.ship_shared(u["generic"], store, u["tier"])
        free.append(dict(u, key=key))
    counts = collections.Counter(_props.norm_model(m) for m in models if m)
    tbl = prop_table or _props.PropTable({})
    free_models = free_models or standins.models()
    mods, used_models = [], {}
    for m, n in sorted(counts.items()):
        mine = tbl.get(m)
        name = m.replace("models/", "", 1)
        row = None if mine or standins.is_detail(m) and not standins.ruled(free_models, name) else free_models.get(name)
        hit = (shaped or {}).get(m)
        if hit and hit.get("parts"):
            mine = row = None                   # drawn as its own measured blocks: no name-table model to record or credit
        elif hit and hit["stand_in"].startswith("lib/"):
            mine = None
        elif mine or row:
            hit = None
        if hit and hit["row"]:
            row = dict(hit["row"], stand_in=hit["stand_in"])
        mods.append({"model": m, "count": n, "stand_in": mine or (row["stand_in"] if row else "skybox" if standins.is_skybox(m) else "dropped" if standins.dropped(m) else "detail" if standins.is_detail(m) and not (hit and hit.get("box")) else "parts" if hit and hit.get("parts") else "measured_box" if hit and hit.get("box") else "placeholder_box")})
        if row:
            used_models.setdefault(row["stand_in"], dict(row, files=[], count=0))
            used_models[row["stand_in"]]["count"] += n
    for p in doc.get("props", []):          # the generated blocks of combined models: one row and one glb per size
        ident = str(p.get("stand_in", ""))
        if not ident.startswith("lib/own_box_") or not modelmap.OWN_ID.match(ident[4:]):
            continue
        row = used_models.setdefault(ident, {"stand_in": ident, "file": "own/%s/%s.glb" % (ident[4:], ident[4:]), "source": modelmap.OWN_SOURCE,
                                             "url": modelmap.OWN_URL, "author": modelmap.OWN_AUTHOR, "licence": "CC0-1.0", "files": [], "count": 0, "parts": True})
        if row.get("parts"):
            row["count"] += 1
    for p in doc.get("props", []):          # a door leaf wears a library model its own model's row does not name
        if p.get("leaf") and str(p.get("stand_in", "")).startswith("lib/"):
            row = used_models.setdefault(p["stand_in"], dict(standins.library_credit(p["stand_in"]), files=[], count=0, leaf=True))
            if row.get("leaf"):
                row["count"] += 1
    free_sounds = free_sounds or standins.sounds()
    used_sounds = {}
    for s in doc.get("sounds", {}).get("ambient", []):
        row = free_sounds.get(s.get("message"))
        s["stand_in"] = row["stand_in"] if row else ""
        if row and row["stand_in"]:
            used_sounds.setdefault(row["stand_in"], dict(row, count=0))["count"] += 1
    skipped = sum(m["count"] for m in mods if m["stand_in"] == "skybox")
    block = {"textures": free, "models": mods, "skipped_skybox_models": skipped, "model_stand_ins": sorted(used_models.values(), key=lambda r: r["stand_in"]),
             "sounds": sorted(used_sounds.values(), key=lambda r: r["stand_in"]),
             "note": "No source texture, model or sound is shipped; each source name is only the name a replacement stands for."}
    libs = [r for r in block["model_stand_ins"] if r["stand_in"].startswith("lib/")]
    if libs and model_store:
        for r in libs:
            r["store_file"] = modelmap.ship(r, model_store)
        block["model_store"] = os.path.relpath(model_store, outdir).replace(os.sep, "/") if outdir else model_store
    if store and any(t["kind"] == "pbr" for t in free):
        block["pbr_store"] = os.path.relpath(store, outdir).replace(os.sep, "/") if outdir else store
        if outdir:
            small_albedos(block, outdir, store)
    doc["licence"] = block
    return block


# 512 px over the 2 m one repeat covers is 256 px per metre, texquality.TARGET: about 25 KB of webp per set.
SMALL_PX = 512


def small_albedos(block, outdir, store, px=SMALL_PX):
    """Write a `px`-square albedo of each PBR set into the pack (`textures/fb_<id>.webp`, tens of KB each) and name it
    `fallback_file`, so a client without the store slices draws the set's own colours and pattern, not a guess.
    Returns the bytes written."""
    from PIL import Image
    from .textureimport import ask_for_mipmaps
    total = 0
    for t in block.get("textures", []):
        if t.get("kind") != "pbr":
            continue
        sid = t["file"].split("/")[-1]
        rel = "textures/fb_%s.webp" % sid
        out = os.path.join(outdir, rel)
        src = None
        for tier in (t.get("tier", "1k"), "1k", "2k"):
            for ext in ("webp", "jpg", "png"):
                cand = os.path.join(store, sid, tier, "albedo." + ext)
                if os.path.exists(cand):
                    src = src or cand
        if os.path.exists(out):
            with Image.open(out) as im:
                if im.size == (px, px):    # else written at an earlier SMALL_PX: redone when the set is there
                    src = None
        elif src is None:
            continue
        if src is not None:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with Image.open(src) as im:
                im.convert("RGB").resize((px, px), Image.LANCZOS).save(out, "WEBP", quality=80, method=6)
        ask_for_mipmaps(out)
        t["fallback_file"] = rel
        total += os.path.getsize(out)
    return total


# The two names the converter itself gives a map's textures: the small albedos and the generated images.
_OWN_TEXTURE = re.compile(r"(?:fb_.+\.webp|gen_.+\.png)\Z")


def prune_textures(outdir):
    """Delete the converter's own images in `<outdir>/textures` that no manifest beside it names any more, each with
    its `.import` sidecar: a set a rule replaced stayed tracked and shipped in the pack. Only `fb_*.webp` and
    `gen_*.png` directly in that folder; any other file, and `textures/orig`, is left. Returns the names deleted."""
    folder = os.path.join(outdir, "textures")
    if not os.path.isdir(folder) or os.path.islink(folder):
        return []
    named, manifests = set(), 0
    for f in sorted(os.listdir(outdir)):
        if f.endswith(".json"):
            with open(os.path.join(outdir, f), encoding="utf-8") as h:
                text = h.read()
            manifests += '"surfaces"' in text
            named.update(re.findall(r"textures/((?:fb|gen)_[^\"/\\]+)", text))
    if not manifests:    # nothing says what the folder is for: keep it all
        return []
    gone = [f for f in sorted(os.listdir(folder)) if _OWN_TEXTURE.match(f) and f not in named]
    for f in gone:
        os.remove(os.path.join(folder, f))
        if os.path.exists(os.path.join(folder, f + ".import")):
            os.remove(os.path.join(folder, f + ".import"))
    return gone


def cmd_small(args):
    """`bsp.py smallalbedo <manifest.json>...`: add the small albedos to packs already converted, without a regen."""
    import json
    for m in args.manifests:
        with open(m) as f:
            doc = json.load(f)
        block = doc.get("licence", {})
        outdir = os.path.dirname(os.path.abspath(m))
        store = args.pbr_store or os.path.normpath(os.path.join(outdir, block.get("pbr_store", "pbr")))
        n = small_albedos(block, outdir, store, args.px)
        with open(m, "w") as f:
            json.dump(doc, f, indent=1, sort_keys=True)
            f.write("\n")
        print("%s: %d small albedos, %d bytes" % (m, sum(1 for t in block.get("textures", []) if t.get("fallback_file")), n))
    return 0


def check(doc):
    """Problems that keep a map from shipping: a surface with no free replacement, or one whose
    licence is not in ALLOWED. [] when clean."""
    block = doc.get("licence")
    if not block:
        return ["no licence block: run the licence pass"]
    keys = {t["key"]: t for t in block["textures"]}
    bad = []
    for t in block["textures"]:
        if t.get("licence") not in ALLOWED:
            bad.append("%s: licence %r is not free" % (t["key"], t.get("licence")))
        if not t.get("url") or not t.get("author"):
            bad.append("%s: no URL or author recorded" % t["key"])
        elif not t["url"].startswith(("http://", "https://")):
            bad.append("%s: url %r is not an http(s) link (the site refuses it on publish)" % (t["key"], t["url"]))
    for kind in ("model_stand_ins", "sounds"):
        for t in block.get(kind, []):
            if t.get("internal_only") and doc.get("original_models", {}).get("internal_only"):
                continue        # an `_orig` pack's own models (gsbsp.origmodels): that pack is never published
            if t.get("licence") not in ALLOWED or not t.get("url") or not t.get("author"):
                bad.append("%s %s: licence, URL or author is missing or not free" % (kind, t.get("stand_in")))
    for i, s in enumerate(doc["surfaces"]):
        if s.get("free") not in keys:
            bad.append("surface %d (%s) has no free replacement" % (i, s.get("material")))
    return bad


def credits_markdown(doc):
    """CREDITS.md text for the replacements a map uses, one line per distinct source."""
    lead = ("Every texture of this map is a free replacement; the original map's textures and models are not used."
            if not doc.get("original_models", {}).get("internal_only") else
            "INTERNAL ONLY: this pack draws the map's own models (Valve's and the map author's) and is never published.")
    seen, lines = set(), ["# Texture credits", "", lead, ""]
    for t in doc["licence"]["textures"]:
        k = (t["kind"], t["url"]) if t["kind"] != "generated" else ("generated", t["generic"])
        if k in seen:
            continue
        seen.add(k)
        lines.append("- %s (%s): %s, %s, %s, %s" % (t["kind"], t["generic"], t["source"], t["author"], t["licence"], t["url"]))
    for title, kind in (("Model stand-ins", "model_stand_ins"), ("Sound stand-ins", "sounds")):
        rows = doc["licence"].get(kind) or []
        if rows:
            lines += ["", "# " + title, ""]
            lines += ["- %s: %s, %s, %s, %s" % (t["stand_in"], t["source"], t["author"], t["licence"], t["url"]) for t in rows]
    return "\n".join(lines) + "\n"


# Licences that require the author to be named where the work is shown.
ATTRIBUTION = frozenset(("CC-BY-4.0",))


def credits_list(doc):
    """The machine-readable credits of a map: one dict per distinct work it shows (kind, name, author, licence, url,
    source, `attribution` true when the licence requires naming the author, `uses` how many times it is drawn).
    The same rows `credits_markdown` prints; `GSMapCredits` reads them from the manifest's licence block."""
    out, seen = [], {}
    block = doc.get("licence", {})

    def add(kind, name, row, uses):
        k = (kind, row.get("url") or name)
        if k in seen:
            seen[k]["uses"] += uses
            return
        seen[k] = {"kind": kind, "name": name, "author": row.get("author", ""), "licence": row.get("licence", ""),
                   "url": row.get("url", ""), "source": row.get("source", ""),
                   "attribution": row.get("licence") in ATTRIBUTION, "uses": uses}
        out.append(seen[k])

    for t in block.get("textures", []):
        if t["kind"] != "generated":
            add("texture", t["generic"], t, int(t.get("surfaces", 1)))
    for t in block.get("model_stand_ins", []):
        add("model", t["stand_in"], t, int(t.get("count", 1)))
    for t in block.get("sounds", []):
        add("sound", t["stand_in"], t, int(t.get("count", 1)))
    return out
