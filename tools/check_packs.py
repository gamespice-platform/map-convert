#!/usr/bin/env python3
"""Publish gate: a staged pack may carry no texture that was decoded from a source map's pakfile.

    check_packs.py PACKS_DIR [id...]     PACKS_DIR holds one staged pack per map (tools/stage_packs.sh OUT)

A pack's art must be mapped to free, open or own assets: the fallback tree `worlds/<id>/textures/fb_*` (CC0 PBR library),
`gen_*` (generated), the lightmap (our own bake) and the library models. The importer also decodes every texture the
source map's pakfile carries into `textures/<source_name>.png` at the pack root (and sky faces `sky_*.png`); that is third
party or Valve art with no mapping, so it must never be published. The rules, all deterministic:

  1. no `textures/` directory at the pack root, and no .vtf/.vmt/.mdl/.vtx/.vvd/.bsp/.vpk/.wav/.mp3/.ogg anywhere;
  2. no file anywhere whose normalised name equals an entry of the world's coverage lists `textures_unmapped`,
     `textures_flat` or `textures.nearest_photo` (`CS_ITALY/ORANGE` -> `cs_italy_orange`), unless it is an fb_/gen_ file;
  3. the pack is not hollow: <id>.json, <id>.bin, provides.json, licence.json and worlds/<id>/<id>.json all exist;
  4. no `.import` marker: a marker redirects every `load()` of its source to `res://.godot/imported/<hash>.ctex`, which a
     published pack does not carry (the importing project's cache), so the texture loads as null and the surface draws as a
     flat colour (crackhouse 1.0.4 on prod, 2026-11-08). A pack ships raw .webp/.png, which `Image.load_from_file` reads;
  5. every material resolves: each `pbr:` / `generated` key the world's surfaces draw has a row in the manifest's
     `licence.textures` whose pack file (`fallback_file` for a PBR set, `file` for a generated one) is in the pack, because
     a shared PBR store is not mounted for a delivered pack and that file is all the surface has; a key with no such file
     draws as a flat colour;
  6. the world's mesh is the one its manifest names: worlds/<id>/<bin.file> exists and its sha256 is the manifest's
     `bin.sha256`. A world whose bin is missing or stale fails the game's integrity check and the map draws its legacy
     meshes on the grid stand-in everywhere (fc-dm-maps main, 2026-12-14: manifests regenerated, bins never staged);
  7. a library glb that draws from a palette atlas (`Textures/colormap.png`, `variation-*.png`) keeps its UVs inside 0..1: anything outside
     tiles the whole palette over the surface as rainbow blocks (cp-orange-x3's console, 2026-12-22);
  8. no bundled library model (its worlds/<id>/models/<source>/<asset> folder) is over 128 MB: a 950 MB scanned pine made
     omaha-v2 a 1 GB download (2026-12-25). Pick a lighter model in rules/models/picks.tsv or the map's rules.

A missing or empty PACKS_DIR is skipped with a message (exit 0): there is nothing to check until stage_packs.sh has run.
Exit 1 with one line per offence. Standard library only.
"""
import hashlib
import json
import os
import re
import struct
import sys

BANNED_EXT = {".vtf", ".vmt", ".mdl", ".vtx", ".vvd", ".bsp", ".vpk", ".wav", ".mp3", ".ogg"}
IMAGE_EXT = (".png", ".webp", ".jpg", ".jpeg", ".tga", ".bmp", ".dds", ".exr", ".hdr")
PALETTE = re.compile(r"Textures/(colormap|variation-)")  # other Textures/ images (retro-urban-kit) tile by design
MODEL_LIMIT = 128 * 1000 * 1000
OWN_PREFIX = ("fb_", "gen_")  # the free fallback tree and the generated surfaces
REQUIRED = ("{id}.json", "{id}.bin", "provides.json", "licence.json", "worlds/{id}/{id}.json")


def norm(name):
    """Source material name or file stem, lower case, every run of non-alphanumerics one underscore."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def unmapped_names(coverage):
    lists = coverage.get("lists", {})
    names = list(lists.get("textures_unmapped", [])) + list(lists.get("textures_flat", []))
    names += list(coverage.get("textures", {}).get("nearest_photo", []))
    return {norm(n) for n in names if norm(n)}


def stem(fname):
    s = fname
    for _ in range(3):
        base, ext = os.path.splitext(s)
        if ext.lower() in IMAGE_EXT or ext.lower() == ".import":
            s = base
        else:
            break
    return s


def material_offences(root, pid):
    """Rule 5: the surfaces of worlds/<id>/<id>.json whose texture file the pack does not carry (a flat colour in game)."""
    path = os.path.join(root, "worlds", pid, pid + ".json")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        world = json.load(f)
    base = os.path.dirname(path)
    rows = {}
    for t in world.get("licence", {}).get("textures", []):
        rows[str(t.get("key", ""))] = t
    bad = []
    seen = set()
    for rec in world.get("surfaces", []):
        for field in ("free", "free2"):
            key = str(rec.get(field, "") or "")
            if key in seen or not (key.startswith("pbr:") or key in rows):
                continue  # a plain kind name ("concrete") is drawn from the game's own surfaces folder
            seen.add(key)
            row = rows.get(key)
            if row is None:
                bad.append("%s: surface texture %s has no row in licence.textures (draws flat)" % (pid, key))
                continue
            rel = row.get("fallback_file") if row.get("kind") == "pbr" else row.get("file")
            if not rel or not os.path.isfile(os.path.join(base, rel)):
                bad.append("%s: surface texture %s: file %s is not in the pack (draws flat)" % (pid, key, rel))
    return bad


def world_bin_offences(root, pid):
    """Rule 6: worlds/<id>/<id>.json names a bin (file, sha256) that the pack does not carry byte for byte."""
    path = os.path.join(root, "worlds", pid, pid + ".json")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        want = json.load(f).get("bin") or {}
    if not want.get("sha256"):
        return []
    rel = os.path.join("worlds", pid, want.get("file") or pid + ".bin")
    binp = os.path.join(root, rel)
    if not os.path.isfile(binp):
        return ["%s: %s is missing; the world would not read and draws the grid stand-in" % (pid, rel)]
    h = hashlib.sha256()
    with open(binp, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != want["sha256"]:
        return ["%s: %s does not match its manifest (sha256 %s, manifest %s); the world would not read and draws the grid stand-in" % (pid, rel, h.hexdigest()[:12], want["sha256"][:12])]
    return []


def palette_uv_offences(path, label):
    """Rule 7: primitives of the glb at `path` whose palette-atlas material has UVs outside 0..1."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"glTF":
        return []
    size = struct.unpack_from("<I", data, 12)[0]
    j = json.loads(data[20:20 + size])
    binary = data[28 + size:]
    images, textures = j.get("images", []), j.get("textures", [])
    bad = []
    for mesh in j.get("meshes", []):
        for p in mesh["primitives"]:
            if "material" not in p or "TEXCOORD_0" not in p["attributes"]:
                continue
            ref = j["materials"][p["material"]].get("pbrMetallicRoughness", {}).get("baseColorTexture")
            source = textures[ref["index"]].get("source") if ref else None
            if source is None or not PALETTE.match(images[source].get("uri", "")):
                continue
            acc = j["accessors"][p["attributes"]["TEXCOORD_0"]]
            if acc["componentType"] != 5126 or "bufferView" not in acc:
                continue
            view = j["bufferViews"][acc["bufferView"]]
            start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
            stride = view.get("byteStride") or 8
            uvs = [c for i in range(acc["count"]) for c in struct.unpack_from("<2f", binary, start + i * stride)]
            if uvs and (min(uvs) < -0.01 or max(uvs) > 1.01):
                bad.append("%s: palette UVs run %.2f..%.2f, outside the atlas (draws as rainbow blocks)" % (label, min(uvs), max(uvs)))
    return bad


def model_size_offences(root, pid):
    """Rule 8: bundled model folders over MODEL_LIMIT bytes."""
    models = os.path.join(root, "worlds", pid, "models")
    bad = []
    for source in sorted(os.listdir(models)) if os.path.isdir(models) else []:
        base = os.path.join(models, source)
        for asset in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            path = os.path.join(base, asset)
            size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(path) for f in fs) if os.path.isdir(path) else os.path.getsize(path)
            if size > MODEL_LIMIT:
                bad.append("%s: worlds/%s/models/%s/%s is %d MB (limit %d); pick a lighter model" % (pid, pid, source, asset, size // 1000000, MODEL_LIMIT // 1000000))
    return bad


def check_pack(root, pid):
    """Offences (list of strings) for the staged pack at root."""
    bad = []
    for req in REQUIRED:
        rel = req.format(id=pid)
        if not os.path.isfile(os.path.join(root, rel)):
            bad.append("%s: hollow pack, %s is missing" % (pid, rel))
    if os.path.isdir(os.path.join(root, "textures")):
        n = sum(len(fs) for _, _, fs in os.walk(os.path.join(root, "textures")))
        bad.append("%s: legacy textures/ tree at the pack root (%d files decoded from the source map's pakfile)" % (pid, n))
    unmapped = set()
    cov = os.path.join(root, "worlds", pid, pid + ".coverage.json")
    if os.path.isfile(cov):
        with open(cov, encoding="utf-8") as f:
            unmapped = unmapped_names(json.load(f))
    bad += material_offences(root, pid)
    bad += world_bin_offences(root, pid)
    bad += model_size_offences(root, pid)
    for d, _, files in os.walk(root):
        for fn in files:
            rel = os.path.relpath(os.path.join(d, fn), root)
            if fn.endswith(".import"):
                bad.append("%s: %s is an import marker; its .ctex is not in the pack, so the texture would load as null" % (pid, rel))
            if fn.lower().endswith(".glb"):
                bad += palette_uv_offences(os.path.join(d, fn), "%s: %s" % (pid, rel))
            if os.path.splitext(fn)[1].lower() in BANNED_EXT:
                bad.append("%s: %s is a source-engine or sound file" % (pid, rel))
                continue
            if fn.startswith(OWN_PREFIX) or not fn.lower().replace(".import", "").endswith(IMAGE_EXT):
                continue
            if "/models/" in "/" + rel.replace(os.sep, "/"):
                continue  # library model textures are named by the library, not by a source map
            if norm(stem(fn)) in unmapped:
                bad.append("%s: %s matches an unmapped source texture of the coverage report" % (pid, rel))
    return bad


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    out = argv[0]
    if not os.path.isdir(out):
        print("check_packs: SKIPPED, %s does not exist; build the packs first with tools/stage_packs.sh %s" % (out, out), file=sys.stderr)
        return 0
    ids = argv[1:] or sorted(n for n in os.listdir(out) if os.path.isdir(os.path.join(out, n)))
    if not ids:
        print("check_packs: SKIPPED, %s holds no staged pack; build them with tools/stage_packs.sh %s" % (out, out), file=sys.stderr)
        return 0
    bad = []
    for pid in ids:
        bad += check_pack(os.path.join(out, pid), pid)
    for b in bad:
        print("check_packs: " + b, file=sys.stderr)
    print("check_packs: %d pack(s), %s" % (len(ids), "%d offence(s)" % len(bad) if bad else "clean"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
