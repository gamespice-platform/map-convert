"""Original textures for an `_orig` conversion: INTERNAL ONLY, never published, never committed.

A normal conversion replaces every texture with a free one (`licence.annotate`). An `_orig` pack
also carries the map's own textures, so the original look and its original UVs (the .bin already
holds the source texture coordinate over the source texture size) can be seen together. Each
surface's material is looked up first in the map's own pakfile (`.vmt` + `.vtf`), then in the
map's loose content folders (a workshop addon's own `materials/`, `--orig-content`), then in the
installed base games (`vpk.BaseGame`, cached by `vpk.TextureCache`). The PNGs are written to
`<out dir>/textures/orig/` and named by `surface["orig"]`; `doc["original_textures"]` records that
the pack is internal and lists what was found and what was not. A material that draws no picture of
its own (the Water shader, mirror glass) gets a small tile of its own fog or tint colour and is
listed under `flat`, not counted as a texture. A displacement whose material blends two textures also gets
its `$basetexture2`, as `surface["orig2"]`: drawn where the vertex alpha (`alpha_offset`) is 1. Surfaces without a texture keep
only their free replacement, so the runtime falls back to it.
"""

import os
import re

from . import original, origmodels, reader, vpk, vtf

DIR = "textures/orig"
MARK = "_orig"
FLAT_SIDE = 8


def is_orig_name(name):
    return name.lower().endswith(MARK)


def safe(material):
    return re.sub(r"[^a-z0-9_.-]+", "_", reader.clean_material(material).lower())[:80] or "unnamed"


def _vmt(files, path):
    """A material's vmt bytes in `files`, also under `materials/maps/<folder>/`: vbsp's patched copies, and an
    author's own folder there, which `reader.clean_material` strips from the surface's name."""
    raw = files.get("materials/%s.vmt" % path)
    if raw is None:
        names = files.names() if hasattr(files, "names") else files if isinstance(files, dict) else ()
        key = min((k for k in names if k.startswith("materials/maps/") and k.endswith("/%s.vmt" % path)), key=lambda k: (len(k), k), default=None)
        raw = files.get(key) if key else None
    return raw


def flat_colour(text):
    """(r, g, b) of a material without a `$basetexture`: its fog colour (what deep water looks like), else its
    refraction or reflection tint. None when it has a picture or names no colour. `{}` counts to 255, `[]` to 1."""
    text = re.sub(r"//[^\n]*", "", text)
    if vtf.base_texture(text):
        return None
    for key in ("fogcolor", "refracttint", "reflecttint"):
        m = re.search(r'(?<!\?)\$%s"?\s+"?\s*([\[{])([^\]}"\n]*)' % key, text, re.I)
        try:
            rgb = [float(v) for v in m.group(2).split()] if m else []
        except ValueError:
            continue
        if len(rgb) == 3:
            return tuple(max(0, min(255, round(v * (255 if m.group(1) == "[" else 1)))) for v in rgb)
    return None


def flat_material(sources, material):
    """The colour of `flat_colour` from the first of `sources` that has the material, or None."""
    path = reader.clean_material(material).lower().replace("\\", "/")
    raw = next((v for v in (_vmt(s, path) for s in sources) if v is not None), None)
    return flat_colour(raw.decode("latin-1")) if raw is not None else None


def pak_material(pak, material, max_side=0, also=()):
    """PNG-ready (w, h, px) of a material the map's own pakfile packs, or None. `pak` is {lowercase name: bytes}.
    A vmt may draw a vtf the map does not carry (a custom material or a `_wvt_patch` over stock textures):
    `also` (content folders, base game) is where that vtf is looked up."""
    path = reader.clean_material(material).lower().replace("\\", "/")
    raw = _vmt(pak, path)
    tex = None
    if raw is not None:
        base = vtf.base_texture(raw.decode("latin-1"))
        tex = pak.get("materials/%s.vtf" % base) if base else None
        for other in also if base and tex is None else ():
            tex = other.get("materials/%s.vtf" % base)
            if tex is not None:
                break
    else:
        tex = pak.get("materials/%s.vtf" % path)
    if tex is None:
        return None
    try:
        return vtf.read(tex, max_side)
    except Exception:
        return None


def _second_layers(doc, src, outdir, max_side, written):
    """Set `surface["orig2"]` on the terrain that has a first layer and a `$basetexture2`. Returns the materials whose
    second texture is nowhere or does not decode."""
    patched, files, missing = original.patched_names(src.names()), {}, set()
    for s in doc["surfaces"]:
        s.pop("orig2", None)
        path = original.second_path(src, s.get("material") or "", patched) if "alpha_offset" in s and "orig" in s else None
        if not path:
            continue
        if path not in files:
            files[path] = None
            try:
                png = vtf.png_bytes(*vtf.read_bytes(src[path], max_side), alpha=False)
            except Exception:    # as pak_material: absent or damaged, listed either way
                png = None
            if png is not None:
                rel = "%s/%s__2.png" % (DIR, safe(path[len("materials/"):-4]))
                os.makedirs(os.path.join(outdir, DIR), exist_ok=True)
                with open(os.path.join(outdir, rel), "wb") as f:
                    f.write(png)
                files[path], written[rel] = rel, src.where(path)
        if files[path]:
            s["orig2"] = files[path]
        else:
            missing.add(s["material"] + original.SECOND)
    return missing


def ship(doc, bsp, outdir, cache=None, max_side=0, content=()):
    """Write the original textures of every surface of `doc` under `outdir`; sets `surface["orig"]`. Returns the record.
    `max_side` caps each texture's larger side (the largest mip that fits); 0 ships the full-size mip."""
    pak = bsp.read_pak([], only=(".vmt", ".vtf"))
    loose = origmodels.Sources(pak, content) if content else None
    cache = cache if cache is not None else vpk.TextureCache(max_side=max_side)
    game = [cache.game] if hasattr(cache.game, "get") else []
    also = ([loose] if loose else []) + game
    root = os.path.join(outdir, DIR)
    found, missing, written, flat = {}, set(), {}, []
    for s in doc["surfaces"]:
        m = s.get("material") or ""
        if m not in found and m not in missing:
            name = safe(m)
            png = None
            hit = pak_material(pak, m, max_side, also)
            src = "pak"
            if not hit and loose:
                hit, src = pak_material(loose, m, max_side, game), "content"
            if hit:
                png = vtf.png(*hit)
            elif cache.game:
                png = cache.png(m)
                src = "base"
            if png is None:
                rgb = flat_material([pak] + also, m)
                if rgb:
                    png, src = vtf.png(FLAT_SIDE, FLAT_SIDE, [rgb + (255,)] * FLAT_SIDE ** 2), "flat"
                    flat.append(m)
            if png is None:
                missing.add(m)
            else:
                rel = "%s/%s.png" % (DIR, name)
                if rel not in written:
                    os.makedirs(root, exist_ok=True)
                    with open(os.path.join(outdir, rel), "wb") as f:
                        f.write(png)
                    written[rel] = src
                found[m] = rel
        if m in found:
            s["orig"] = found[m]
    missing |= _second_layers(doc, origmodels.Sources(pak, content, game[0] if game else None), outdir, max_side, written)
    rec = {"internal_only": True, "max_side": max_side, "textures": sum(1 for v in written.values() if v != "flat"), "from_pak": sum(1 for v in written.values() if v == "pak"),
           "from_content": sum(1 for v in written.values() if v == "content"),
           "from_base": sum(1 for v in written.values() if v == "base"), "flat": sorted(flat),
           "second_layers": sum(1 for s in doc["surfaces"] if "orig2" in s), "missing": sorted(missing),
           "note": "The map's own textures (Valve and the map author's): for the internal original pack only; never publish or commit this directory."}
    doc["original_textures"] = rec
    return rec
