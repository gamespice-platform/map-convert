"""Ship the library models a world draws inside its own pack.

`licence.model_store` points at a shared folder (`../../model-library`) that exists on a developer's disk and in no
delivered pack, so a client drew those props as boxes or not at all. `bundle_world` copies a world folder and exactly the
model files its manifest names into `<out>/models/`, and points `model_store` there; `GSMapBspMesh` finds it beside the mesh.
`bsp.py bundle` runs it for many worlds; a world with no model rows is copied unchanged.
"""
import json
import os
import re
import shutil

from gsbsp import modelfix


def _manifest(folder):
    name = os.path.basename(os.path.normpath(folder))
    return os.path.join(folder, name + ".json"), name


def _rebuild(root, rel, dest):
    """Make the fixed copy `rel` (`_ns`, `_4f`, `_lv`, `_cr` of a library glb) in `dest` from its original in the store `root`;
    False when it is none. A regen writes these into the maps repository's own store, never into the shared library."""
    m = re.match(r"(.+)_(?:ns|4f|lv|cr)\.glb$", rel)
    if not m or not os.path.isfile(os.path.join(root, m.group(1) + ".glb")):
        return False
    os.makedirs(os.path.join(dest, os.path.dirname(rel)), exist_ok=True)
    return modelfix.fixed_glb(os.path.join(root, m.group(1) + ".glb"), dest, m.group(1) + ".glb") == rel


def bundle_world(folder, out, store=None):
    """Copy world `folder` to `out` with its models. Returns (copied, missing) lists of store_file paths."""
    path, name = _manifest(folder)
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    lic = doc.get("licence", {})
    root = store or os.path.normpath(os.path.join(folder, lic.get("model_store", "model-library")))
    files = sorted({r["store_file"] for r in lic.get("model_stand_ins", []) if r.get("store_file")})
    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(folder, out, ignore=shutil.ignore_patterns("models"))
    copied, missing = [], []
    for rel in files:
        src = os.path.join(root, rel)
        dst = os.path.join(out, "models", rel)
        made = not os.path.isfile(src) and _rebuild(root, rel, os.path.join(out, "models"))
        if not made and not os.path.isfile(src):
            missing.append(rel)
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel.lower().endswith(".gltf"):
            # A .gltf names its .bin and textures beside it; copy the model's folder, not the one file.
            shutil.copytree(os.path.dirname(src), os.path.dirname(dst), dirs_exist_ok=True, ignore=shutil.ignore_patterns(".*"))  # an aborted rsync's temp files
        else:
            if not made:
                shutil.copyfile(src, dst)
            # A Kenney glb names `Textures/<map>.png` beside it by uri; without the folder the model draws untextured (white).
            tex = os.path.join(os.path.dirname(src), "Textures")
            if os.path.isdir(tex):
                shutil.copytree(tex, os.path.join(os.path.dirname(dst), "Textures"), dirs_exist_ok=True)
        copied.append(rel)
    if files:
        lic["model_store"] = "models"
        with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1, sort_keys=True)
    return copied, missing


def cmd(args):
    bad = 0
    for folder in args.worlds:
        name = os.path.basename(os.path.normpath(folder))
        copied, missing = bundle_world(folder, os.path.join(args.out, name), args.store)
        size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(os.path.join(args.out, name, "models")) for f in fs)
        print("%s: %d models, %.1f MB%s" % (name, len(copied), size / 1e6, ", MISSING %d: %s" % (len(missing), ", ".join(missing[:3])) if missing else ""))
        bad += len(missing)
    return 1 if bad and args.strict else 0


def bundle_pbr(pack, store):
    """Copy the PBR sets every world of staged pack folder `pack` draws into the folder its `licence.pbr_store` names, so the pack
    draws the sets rather than its fallback textures where the shared store is not installed (a local roam of a pack set before
    publish). Returns (copied, missing) lists of `<set>/<tier>`. Never for a published pack: the store slices deliver the sets."""
    copied, missing = [], []
    root = os.path.abspath(pack)
    worlds = os.path.join(root, "worlds")
    for name in sorted(os.listdir(worlds)) if os.path.isdir(worlds) else []:
        folder = os.path.join(worlds, name)
        path = os.path.join(folder, name + ".json")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            lic = json.load(f).get("licence", {})
        dest = os.path.normpath(os.path.join(folder, lic.get("pbr_store", "../../pbr-library")))
        if os.path.commonpath([dest, root]) != root:
            continue
        for t in lic.get("textures", []):
            if t.get("kind") != "pbr":
                continue
            rel = os.path.join(os.path.basename(str(t["file"])), str(t.get("tier", "1k")))
            src = os.path.join(store, rel)
            if not os.path.isdir(src):
                missing.append(rel)
            elif rel not in copied:
                shutil.copytree(src, os.path.join(dest, rel), dirs_exist_ok=True)
                copied.append(rel)
    return copied, missing


def cmd_pbr(args):
    bad = 0
    for pack in args.packs:
        copied, missing = bundle_pbr(pack, args.store)
        print("%s: %d PBR sets%s" % (os.path.basename(os.path.normpath(pack)), len(copied), ", MISSING %d: %s" % (len(missing), ", ".join(missing[:3])) if missing else ""))
        bad += len(missing)
    return 1 if bad and args.strict else 0
