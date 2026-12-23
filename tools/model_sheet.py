#!/usr/bin/env python3
"""One picture of one or more models, a row each: front, right, back, left, three-quarter, top.

  python3 -P tools/model_sheet.py MODEL.glb [OTHER.glb ...] --out /tmp/s.png [--size 256]
      [--modes tex,clay,wire,normals] [--audit] [--tris-budget N]

Takes .glb, .gltf, .obj and .fbx. Prints one line per model (triangles, size, materials, textures, bones,
animations). A row per model puts a stand-in next to what it replaces; each row is framed on its own, so
compare sizes by the printed numbers. Rest pose only. Needs Blender and ImageMagick (`magick`).

--modes draws a row per mode: tex (the model's own materials), clay, wire, normals (the surface normal as colour).
To compare against a reference, pass the original as the first model.

--audit adds to each model's line: unapplied_scale and negative_scale (objects), non_manifold (edges, after
welding the vertices a file splits at seams), flipped (edges whose two faces wind opposite ways, plus closed
shells that are inside out), ground_gap (lowest point above 0; negative is sunk). --tris-budget N (implies
--audit) adds budget=ok|over.

On the dev VM (x-tmc-dev) Blender never runs here: the models and the files they name are copied to a staging
dir and rendered on a GPU box through gs-bootstrap `tools/gpu.sh blender` ($GPU_SH overrides its path).
"""
import argparse
import getpass
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import urllib.parse

VIEWS = (("front", 0, 0), ("right", 90, 0), ("back", 180, 0), ("left", 270, 0), ("3/4", 35, 30), ("top", 0, 90))
MARK = "MODEL "
MODES = ("tex", "clay", "wire", "normals")
DEV_HOSTS = ("x-tmc-dev",)
GPU_SH = "/home/gamedev/godot/gs-bootstrap/tools/gpu.sh"
# what a model may pull in; anything else it names is not copied to the box
DEP_EXT = {".bin", ".mtl", ".png", ".jpg", ".jpeg", ".tga", ".bmp", ".webp", ".dds", ".ktx2", ".tif", ".tiff"}
DEPTH = ("a", "b")   # a model sits this deep in its own folder, so "../Textures/x.png" stays inside it


def parse(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=256, help="pixels per view")
    ap.add_argument("--modes", default="tex", help="comma list of %s" % ", ".join(MODES))
    ap.add_argument("--audit", action="store_true", help="print mesh faults per model")
    ap.add_argument("--tris-budget", type=int, default=0, help="with --audit: most triangles a model may have")
    a = ap.parse_args(argv)
    a.modes = a.modes.split(",")
    if any(m not in MODES for m in a.modes):
        ap.error("--modes takes %s" % ", ".join(MODES))
    return a


def audit(meshes, objects, tris, floor, budget):
    """The faults a model is rejected for, as `name=value` words."""
    import bmesh
    checked = [o for o in objects if o.type in ("MESH", "ARMATURE", "EMPTY")]
    unapplied = sum(any(abs(abs(s) - 1) > 1e-4 for s in o.scale) for o in checked)
    negative = sum(o.matrix_world.determinant() < 0 for o in meshes)
    open_edges = flipped = 0
    for o in meshes:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        # glTF splits a vertex at every UV or normal seam; unwelded, each seam would read as a hole
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        open_edges += sum(not e.is_manifold for e in bm.edges)
        flipped += sum(e.is_manifold and not e.is_contiguous for e in bm.edges)
        seen = set()
        for first in bm.faces:
            if first in seen:
                continue
            seen.add(first)
            shell, todo = [], [first]
            while todo:
                f = todo.pop()
                shell.append(f)
                for e in f.edges:
                    for g in e.link_faces:
                        if g not in seen:
                            seen.add(g)
                            todo.append(g)
            if all(e.is_manifold and e.is_contiguous for f in shell for e in f.edges):
                volume = 0.0
                for f in shell:
                    v = [l.vert.co for l in f.loops]
                    volume += sum(v[0].dot(v[k].cross(v[k + 1])) for k in range(1, len(v) - 1))
                flipped += volume < 0
        bm.free()
    words = "unapplied_scale=%d negative_scale=%d non_manifold=%d flipped=%d ground_gap=%.3f" % (
        unapplied, negative, open_edges, flipped, floor)
    if budget:
        words += " budget=%s" % ("over" if tris > budget else "ok")
    return words


def override(mode):
    """One material for every surface, or None to keep the model's own."""
    import bpy
    if mode == "tex":
        return None
    mat = bpy.data.materials.new(mode)
    mat.use_nodes = True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    out = nodes["Material Output"]
    if mode == "clay":
        shade = nodes["Principled BSDF"]
        shade.inputs["Base Color"].default_value = (0.55, 0.5, 0.45, 1)
        shade.inputs["Roughness"].default_value = 0.8
        return mat
    glow = nodes.new("ShaderNodeEmission")
    colour = nodes.new("ShaderNodeVectorMath" if mode == "normals" else "ShaderNodeMapRange")
    if mode == "normals":
        colour.operation = "MULTIPLY_ADD"
        colour.inputs[1].default_value = colour.inputs[2].default_value = (0.5, 0.5, 0.5)
        link(nodes.new("ShaderNodeNewGeometry").outputs["Normal"], colour.inputs[0])
        link(colour.outputs["Vector"], glow.inputs["Color"])
    else:
        wire = nodes.new("ShaderNodeWireframe")
        wire.use_pixel_size = True
        wire.inputs["Size"].default_value = 1.0
        link(wire.outputs["Fac"], colour.inputs["Value"])
        colour.inputs["To Min"].default_value, colour.inputs["To Max"].default_value = 0.7, 0.0
        link(colour.outputs["Result"], glow.inputs["Color"])
    link(glow.outputs["Emission"], out.inputs["Surface"])
    return mat


def render(path, outdir, row, size, modes=("tex",), budget=-1):
    """Inside Blender: import one model into an empty scene, render every view, print its line."""
    import bpy
    from mathutils import Vector

    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(path)[1].lower()
    load = {".glb": bpy.ops.import_scene.gltf, ".gltf": bpy.ops.import_scene.gltf,
            ".obj": bpy.ops.wm.obj_import, ".fbx": bpy.ops.import_scene.fbx}.get(ext)
    if load is None:
        raise SystemExit("unsupported model type: %s" % path)
    load(filepath=os.path.abspath(path))
    scene = bpy.context.scene
    # bone display shapes are meshes the importer adds; they are not part of the model
    shapes = {b.custom_shape for o in scene.objects if o.type == "ARMATURE" for b in o.pose.bones if b.custom_shape}
    meshes = [o for o in scene.objects if o.type == "MESH" and o not in shapes]
    for o in shapes:
        o.hide_render = True
    for o in scene.objects:
        if o.type == "ARMATURE":
            o.data.pose_position = "REST"
    bpy.context.view_layer.update()
    if not meshes:
        raise SystemExit("no mesh in %s" % path)
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector(min(p[i] for p in pts) for i in range(3))
    hi = Vector(max(p[i] for p in pts) for i in range(3))
    mid, radius = (lo + hi) / 2, max((hi - lo).length / 2, 1e-4)
    tris = sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons)
    mats = {m.name for o in meshes for m in o.data.materials if m}
    images = sorted({"%dx%d" % tuple(i.size) for i in bpy.data.images if i.size[0]})
    bones = sum(len(o.data.bones) for o in scene.objects if o.type == "ARMATURE")
    # glTF is Y-up and Blender Z-up, so print width, height, depth as the game sees them
    info = "%s tris=%d size_whd=%.3f,%.3f,%.3f materials=%d textures=%s bones=%d anims=%d" % (
        os.path.basename(path), tris, hi.x - lo.x, hi.z - lo.z, hi.y - lo.y, len(mats),
        "/".join(images) or "none", bones, len(bpy.data.actions))
    if budget >= 0:
        info += " " + audit(meshes, [o for o in scene.objects], tris, lo.z, budget)
    print(MARK + info, flush=True)

    cam_data = bpy.data.cameras.new("c")
    cam_data.type, cam_data.ortho_scale = "ORTHO", radius * 2.05
    cam_data.clip_start, cam_data.clip_end = radius * 0.01, radius * 10
    cam = bpy.data.objects.new("c", cam_data)
    sun_data = bpy.data.lights.new("s", "SUN")
    sun_data.energy = 2.5
    sun = bpy.data.objects.new("s", sun_data)
    scene.collection.objects.link(cam)
    scene.collection.objects.link(sun)
    scene.camera = cam
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    back = world.node_tree.nodes["Background"]
    back.inputs["Color"].default_value = (0.25, 0.27, 0.3, 1)
    back.inputs["Strength"].default_value = 1.6
    scene.world = world
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.view_settings.view_transform = "Standard"
    for mode in modes:
        bpy.context.view_layer.material_override = override(mode)
        for n, (_, yaw, pitch) in enumerate(VIEWS):
            y, p = math.radians(yaw), math.radians(pitch)
            way = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
            cam.location = mid + way * radius * 4
            cam.rotation_euler = (-way).to_track_quat("-Z", "Y").to_euler()
            # the light comes from over the viewer's shoulder, so no view is a silhouette
            sun.rotation_euler = (math.radians(50 - pitch / 3), 0, y + math.radians(30))
            scene.render.filepath = os.path.join(outdir, "v%d_%s_%d.png" % (row, mode, n))
            bpy.ops.render.render(write_still=True)


def references(model):
    """Relative paths of the files a model names: glTF/GLB uris, OBJ materials and maps, FBX textures beside it."""
    ext, base = os.path.splitext(model)[1].lower(), os.path.dirname(model)
    names = []
    if ext in (".gltf", ".glb"):
        with open(model, "rb") as f:
            data = f.read()
        if ext == ".glb":
            if data[:4] != b"glTF" or len(data) < 20:
                return []
            data = data[20:20 + struct.unpack_from("<I", data, 12)[0]]
        doc = json.loads(data)
        names = [urllib.parse.unquote(e["uri"]) for k in ("buffers", "images") for e in doc.get(k, [])
                 if e.get("uri") and not e["uri"].startswith("data:")]
    elif ext == ".obj":
        with open(model, errors="replace") as f:
            libs = [l.split(None, 1)[1].strip() for l in f if l.startswith("mtllib ") and len(l.split()) > 1]
        for lib in libs:
            names.append(lib)
            path = os.path.join(base, lib)
            if os.path.isfile(path):
                with open(path, errors="replace") as f:
                    names += [os.path.join(os.path.dirname(lib), l.split()[-1]) for l in f
                              if l.strip().lower().startswith(("map_", "bump ", "norm ")) and len(l.split()) > 1]
    elif ext == ".fbx":
        for sub in ("", "textures", "Textures"):
            d = os.path.join(base, sub)
            if os.path.isdir(d):
                names += [os.path.join(sub, n) for n in os.listdir(d)]
    out = []
    for n in names:
        n = os.path.normpath(n.replace("\\", "/"))
        climbs = n.split(os.sep).count("..")
        if (not os.path.isabs(n) and climbs <= len(DEPTH) and os.path.splitext(n)[1].lower() in DEP_EXT
                and os.path.isfile(os.path.join(base, n)) and n not in out):
            out.append(n)
    return out


def stage_models(models, stage):
    """Copy each model and what it names under stage/models/<row>/; the staged model paths."""
    staged = []
    for r, model in enumerate(models):
        model = os.path.abspath(model)
        home = os.path.join(stage, "models", str(r), *DEPTH)
        for rel in [os.path.basename(model)] + references(model):
            to = os.path.normpath(os.path.join(home, rel))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            shutil.copyfile(os.path.join(os.path.dirname(model), rel), to)
        staged.append(os.path.join(home, os.path.basename(model)))
    return staged


def gpu_command(stage, size, models, modes=("tex",), budget=-1):
    """gpu.sh as gamedev (who holds the box key): stage over, render, pull the pictures back."""
    cmd = [os.environ.get("GPU_SH", GPU_SH), "blender", "--stage", stage, "--pull", os.path.join(stage, "out"), "--",
           "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.join(stage, "model_sheet.py"),
           "--", "--inside", os.path.join(stage, "out"), str(size), ",".join(modes), str(budget), *models]
    if getpass.getuser() == "gamedev":
        return cmd
    box = ["GPU_BOX=" + os.environ["GPU_BOX"]] if os.environ.get("GPU_BOX") else []
    return ["sudo", "-n", "-u", "gamedev", "-H", "env", *box, *cmd]


def local_command(outdir, size, models, modes=("tex",), budget=-1):
    return ["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.abspath(__file__),
            "--", "--inside", outdir, str(size), ",".join(modes), str(budget), *models]


def run_blender(cmd, cwd=None):
    """The MODEL lines of one Blender run."""
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=2400, cwd=cwd)
    if run.returncode:
        sys.exit("blender failed (exit %d):\n%s" % (run.returncode,
                 "\n".join((run.stdout + run.stderr).splitlines()[-12:])))
    return [l[len(MARK):] for l in run.stdout.splitlines() if l.startswith(MARK)]


def render_all(models, tmp, size, modes=("tex",), budget=-1):
    """Every view of every model into tmp, on a GPU box when this is the dev VM; the info lines."""
    if socket.gethostname().split(".")[0] not in DEV_HOSTS:
        return run_blender(local_command(tmp, size, [os.path.abspath(m) for m in models], modes, budget))
    # /tmp and not $TMPDIR: gamedev has to read it, and the same path is made on the box
    with tempfile.TemporaryDirectory(prefix="model-sheet-", dir="/tmp") as stage:
        os.chmod(stage, 0o755)
        out = os.path.join(stage, "out")
        os.mkdir(out)
        os.chmod(out, 0o777)   # gamedev's rsync writes the pictures back into it
        shutil.copyfile(os.path.abspath(__file__), os.path.join(stage, "model_sheet.py"))
        lines = run_blender(gpu_command(stage, size, stage_models(models, stage), modes, budget), cwd="/")
        for name in os.listdir(out):
            shutil.copyfile(os.path.join(out, name), os.path.join(tmp, name))
    return lines


def magick(*args):
    subprocess.run(["magick", *args], check=True, timeout=120)


def main(argv=None):
    a = parse(argv)
    missing = [m for m in a.models if not os.path.isfile(m)]
    if missing:
        sys.exit("no such file: %s" % ", ".join(missing))
    with tempfile.TemporaryDirectory() as tmp:
        rows, size = [], "%dx%d" % (a.size, a.size)
        budget = a.tris_budget if a.audit or a.tris_budget else -1
        lines = render_all(a.models, tmp, a.size, a.modes, budget)
        if len(lines) != len(a.models):
            sys.exit("blender printed %d of %d models" % (len(lines), len(a.models)))
        for r, info in enumerate(lines):
            print(info)
            strips = []
            for mode in a.modes:
                cells = []
                for n, (view, _, _) in enumerate(VIEWS):
                    cell = os.path.join(tmp, "c%d_%s_%d.png" % (r, mode, n))
                    magick(os.path.join(tmp, "v%d_%s_%d.png" % (r, mode, n)), "-gravity", "northwest", "-pointsize",
                           "14", "-fill", "white", "-annotate", "+4+2", view if mode == "tex" else view + " " + mode, cell)
                    cells.append(cell)
                strips.append(os.path.join(tmp, "s%d_%s.png" % (r, mode)))
                magick(*cells, "+append", strips[-1])
            row = os.path.join(tmp, "r%d.png" % r)
            magick(*strips, "-append", "-background", "black", "-fill", "white", "-pointsize", "14",
                   "-size", "%dx" % (a.size * len(VIEWS)), "caption:" + info.replace("%", "%%"), "+swap", "-append", row)
            rows.append(row)
        magick(*rows, "-append", os.path.abspath(a.out))
    print("sheet %s" % os.path.abspath(a.out))
    return 0


if __name__ == "__main__":
    if "--inside" in sys.argv:
        out, size, modes, budget, *models = sys.argv[sys.argv.index("--inside") + 1:]
        for row, model in enumerate(models):
            render(model, out, row, int(size), modes.split(","), int(budget))
    else:
        sys.exit(main())
