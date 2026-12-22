"""A map as its author built it: full geometry with its own textures and models. LOCAL REFERENCE ONLY.

`bsp.py original <map.bsp> --out <prefix>` writes a `mesh` manifest (`<prefix>.json` + `.bin`) whose
surfaces name the map's real texture (`surface["orig"]`, under `textures/orig/`) and whose props are the
map's real models (`models/orig/`, `origmodels`). Nothing is replaced: no free texture, no stand-in. Every
material and model is looked up in the map's pakfile, then in loose content folders (`--content`), then in
the installed base games (`--basegame`), and what cannot be found is listed with the reason in
`doc["original"]`, so a viewer shows it as missing and a coverage check can count it.

The files are Valve's and the map author's. They are for comparing a conversion with its source on an
internal machine: `build` refuses an output folder inside a git checkout, and nothing here is published.
"""

import collections
import hashlib
import json
import os
import re
import struct
import sys

from . import mesh, movers, origmodels, reader, texturemap, units, vpk, vtf

FORMAT = 1
DIR = "textures/orig"
MAX_SIDE = 1024
INCLUDES = 8                       # how many patch materials deep a vmt may point
_TOOLS = ("tools/",)               # never drawn in game; a viewer hides them
_ON = ("", "0")


class Content(origmodels.Sources):
    """`origmodels.Sources` that names the archive a file came from and reads a damaged entry as absent."""

    def get(self, path, default=None):
        try:
            return super().get(path, default)
        except vpk.VpkError as e:
            self.damaged = getattr(self, "damaged", {})
            self.damaged[path] = str(e)
            self._memo[path] = None
            return default


def game_of(archive):
    """The game folder of an archive path: `.../232330/cstrike/cstrike_pak_dir.vpk` -> `cstrike`. GMod mounts
    the other games as `sourceengine/content_<game>_dir.vpk`."""
    m = re.match(r"content_([a-z0-9]+)_dir\.vpk$", os.path.basename(archive).lower())
    return m.group(1) if m else os.path.basename(os.path.dirname(archive)).lower()


SHARED = ("hl2", "sourceengine", "platform", "hl2_complete")


def order_game(game, names):
    """Puts the archives of the game the map was made for first, as the engine mounts them (its own files hide
    HL2's of the same name). The game is the one that holds most of `names` (vmt and mdl paths) among those HL2
    does not have. Returns its folder name, or "" when the map needs nothing but HL2."""
    if not game or not getattr(game, "sets", None):
        return ""
    by = collections.defaultdict(list)
    for s in game.sets:
        by[game_of(s.dir_vpk)].append(s)
    base = [s for g in SHARED for s in by.get(g, [])]
    own = [n for n in names if not any(n in s for s in base)]
    score = {g: sum(1 for n in own if any(n in s for s in sets)) for g, sets in by.items() if g not in SHARED}
    best = max(sorted(score), key=lambda g: score[g], default="")
    if not best or not score[best]:
        return ""
    game.sets = by[best] + [s for s in game.sets if s not in by[best]]
    return best


def patched_names(pak):
    """{clean material: pak path without materials/ and .vmt} of the copies the compiler put under maps/<map>/."""
    out = {}
    for k in pak:
        if k.startswith("materials/maps/") and k.endswith(".vmt"):
            raw = k[len("materials/"):-4]
            out.setdefault(reader.clean_material(raw), raw)
    return out


def keys_of(src, name, patched=None):
    """(vmt keys, "") of a material with its `include` chain followed (a patch's own keys win), or (None, why)."""
    path, keys = reader.file_key(reader.clean_material(name)), {}
    path = path[:-4] if path.endswith(".vmt") else path      # the engine ignores an extension in a material name
    for depth in range(INCLUDES):
        raw = src.get("materials/%s.vmt" % path)
        if raw is None and depth == 0 and patched and path in patched:
            raw = src.get("materials/%s.vmt" % patched[path])
        if raw is None:
            why = "no material file %s.vmt" % path
            return (keys, why) if keys else (None, why)
        got = vtf.vmt_keys(raw.decode("latin-1"))
        inc = got.pop("include", None)
        for k, v in got.items():
            keys.setdefault(k, v)
        if not inc:
            return keys, ""
        path = reader.file_key(inc).lower().lstrip("/")
        path = path[len("materials/"):] if path.startswith("materials/") else path
        path = path[:-4] if path.endswith(".vmt") else path
    return keys, "include chain longer than %d" % INCLUDES


def _flag(keys, k):
    return keys.get(k, "0").strip() not in _ON


class Textures:
    """Finds, decodes and writes each material's base texture once. `cache` is a folder of decoded PNGs shared by
    every map (keyed by the texture's own bytes), so a stock texture is decoded once for all of them."""

    def __init__(self, src, outdir, max_side=MAX_SIDE, cache=None):
        self.src, self.outdir, self.max_side, self.cache = src, outdir, max_side, cache
        self.patched = patched_names(src.pak)
        self.done, self.missing, self.no_texture, self.files, self.where = {}, {}, {}, {}, collections.Counter()

    def _png(self, data, alpha):
        key = "%s-%d-%s.png" % (hashlib.sha256(data).hexdigest()[:32], self.max_side, "rgba" if alpha else "rgb")
        f = os.path.join(self.cache, key[:2], key) if self.cache else None
        if f and os.path.isfile(f):
            with open(f, "rb") as h:
                return h.read()
        out = vtf.png_bytes(*vtf.read_bytes(data, self.max_side), alpha=alpha)
        if f:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            tmp = "%s.%d.tmp" % (f, os.getpid())
            with open(tmp, "wb") as h:
                h.write(out)
            os.replace(tmp, f)
        return out

    def get(self, name):
        """{file, translucent, alpha_test} of a material, or None; the reason is then in `missing` (a file that
        should exist does not) or `no_texture` (the material has no file: water, a colour, a monitor)."""
        if name in self.done:
            return self.done[name]
        self.done[name] = None
        keys, why = keys_of(self.src, name, self.patched)
        base = keys.get("$basetexture", "").strip() if keys else ""
        if not base:
            if why:
                self.missing[name] = why
            else:
                self.no_texture[name] = "the material has no base texture"
            return None
        path = reader.file_key(base).lower().strip("/")
        path = "materials/%s.vtf" % (path[:-4] if path.endswith(".vtf") else path)
        if os.path.basename(path).startswith("_rt_"):   # a monitor or mirror: the engine draws it, no file exists
            self.no_texture[name] = "the engine draws it at run time (%s)" % os.path.basename(path)[:-4]
            return None
        data = self.src.get(path)
        if data is None:
            self.missing[name] = "no texture file %s" % path[len("materials/"):]
            return None
        cut, clear = _flag(keys, "$alphatest"), _flag(keys, "$translucent") or _flag(keys, "$additive")
        try:
            png = self._png(data, cut or clear)
        except (vtf.TextureError, struct.error, ValueError, IndexError) as e:
            self.missing[name] = "%s will not decode: %s" % (path[len("materials/"):], e)
            return None
        key = (path, cut or clear)
        if key not in self.files:
            stem = re.sub(r"[^a-z0-9_-]+", "_", path[len("materials/"):-4])[-60:]
            rel = "%s/%s-%s.png" % (DIR, stem, hashlib.sha1(("%s|%d" % key).encode()).hexdigest()[:8])
            os.makedirs(os.path.join(self.outdir, DIR), exist_ok=True)
            with open(os.path.join(self.outdir, rel), "wb") as h:
                h.write(png)
            self.files[key] = rel
            self.where[self.src.where(path)] += 1
        self.done[name] = {"file": self.files[key], "alpha_test": cut, "translucent": clear and not cut}
        return self.done[name]


def _inside_repo(path):
    return vpk._inside_repo(path)


def _missing_props(bsp, drawn, scale, y0):
    """A record with no file for every placement whose model did not convert, so a viewer can mark the spot."""
    out = []
    for model, o, ang, sc, *_rest in origmodels.spots(bsp):
        name = origmodels._props.norm_model(model)
        if name not in drawn:
            out.append({"model": name, "at": [round(o[0] * scale, 4), round(o[2] * scale - y0, 4), round(-o[1] * scale, 4)],
                        "yaw": round(float(ang[1]), 2), "scale": round(float(origmodels._props._num(sc, 1.0)), 3)})
    return out


def build(bsp, out, content=(), game=None, max_side=MAX_SIDE, cache=None, scale=units.VISUAL, name=""):
    """Writes the original of a loaded `reader.Bsp` at prefix `out`; returns the manifest."""
    outdir = os.path.dirname(os.path.abspath(out))
    if _inside_repo(outdir):
        raise ValueError("%s is inside a git checkout: an original holds Valve's and the author's files" % outdir)
    pak = bsp.read_pak([])
    src = Content(pak, content, game)
    # an empty table: the replacement rules (hidden cards, squared cut-out tiles) must not touch an original
    m = mesh.build(bsp, tmap=texturemap.TextureMap([]), scale=scale, chunk=0, visibility=False, lighting=False, overlays=True)
    names = {"materials/%s.vmt" % reader.clean_material(s.material) for s in m.surfaces}
    names |= {origmodels._props.norm_model(s[0]) for s in origmodels.spots(bsp)}
    mounted = order_game(game, sorted(n for n in names if n not in pak))
    records, rows, info = origmodels.place(bsp, src, outdir, scale, 0.0)
    records += _missing_props(bsp, {r["model"] for r in records}, scale, 0.0)
    doc = mesh.write(m, out, credit={"no_share_check": True}, name=name,
                     extra={"props": origmodels.settle(records), "spawns": movers.spawns(bsp, scale, 0.0)})
    doc["licence"] = {"model_store": ".", "model_stand_ins": rows}
    tex = Textures(src, outdir, max_side, cache)
    tris = collections.Counter()
    for s in doc["surfaces"]:
        mat = s.get("material") or ""
        if mat.startswith(_TOOLS):
            continue
        hit = tex.get(mat)
        tris["total"] += s["index_count"] // 3
        for k in ("orig", "alpha_test"):
            s.pop(k, None)
        s["translucent"] = False
        if hit:
            tris["textured"] += s["index_count"] // 3
            s["orig"], s["translucent"] = hit["file"], hit["translucent"]
            if hit["alpha_test"]:
                s["alpha_test"] = True
        elif mat in tex.no_texture:
            tris["no_texture"] += s["index_count"] // 3
            s["translucent"] = bool(s.get("water"))
    wanted = {k for k in tex.done}
    doc["original"] = {
        "format": FORMAT, "internal_only": True, "note": origmodels.SOURCE_NOTE, "max_side": max_side, "game": mounted,
        "materials": len(wanted), "textured": sum(1 for k in wanted if tex.done[k]), "textures": len(tex.files),
        "textures_from": {str(k): v for k, v in sorted(tex.where.items(), key=str)}, "triangles": dict(tris),
        "missing_textures": dict(sorted(tex.missing.items())), "no_texture": dict(sorted(tex.no_texture.items())),
        "models": info["models"], "models_converted": info["converted"], "placements": len(records),
        "placements_drawn": info["placements"],
        "models_from": {k: info["from_" + k] for k in ("pak", "content", "base") if info["from_" + k]},
        "missing_models": info["missing"], "missing_model_textures": info.get("untextured", {}),
        "damaged": getattr(src, "damaged", {})}
    mesh.dump_manifest(doc, out + ".json")
    return doc


def add_parser(sub):
    p = sub.add_parser("original", help="a map with its own textures and models, for local reference only (gsbsp/original.py)")
    p.add_argument("bsp")
    p.add_argument("--out", required=True, help="prefix: writes <prefix>.json, <prefix>.bin, textures/orig/ and models/orig/ beside them; give each map its own folder, outside git")
    p.add_argument("--member")
    p.add_argument("--content", action="append", default=[], metavar="DIR", help="a loose content folder (an unpacked addon with materials/ and models/); repeatable")
    p.add_argument("--basegame", metavar="DIR", default=os.environ.get("GS_BASEGAME") or None, help="the installed games' archives (default $GS_BASEGAME, else %s)" % vpk.DEFAULT_ROOT)
    p.add_argument("--max-side", type=int, default=MAX_SIDE, help="largest texture side in pixels, 0 = full size (default %d)" % MAX_SIDE)
    p.add_argument("--cache", metavar="DIR", help="decoded textures shared by every map, outside git")


def cmd(args, src):
    try:
        bsp = reader.Bsp(src.member or src.origin, data=src.read()).load()
        if args.cache and _inside_repo(args.cache):
            raise ValueError("%s is inside a git checkout" % args.cache)
        doc = build(bsp, args.out, args.content, vpk.BaseGame(args.basegame), args.max_side, args.cache, name=src.name)
    except (ValueError, OSError) as e:
        print("%s: %s" % (src.label(), e), file=sys.stderr)
        return 1
    o = doc["original"]
    print("%s: %d of %d materials textured (%d draw none, %d missing), %d of %d models, %d of %d placements, game %s -> %s.json" % (
        src.name, o["textured"], o["materials"], len(o["no_texture"]), len(o["missing_textures"]), o["models_converted"], o["models"],
        o["placements_drawn"], o["placements"], o["game"] or "hl2", args.out))
    return 0
