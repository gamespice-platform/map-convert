#!/usr/bin/env python3
"""One picture of one or more models, a row each: front, right, back, left, three-quarter, top.

  python3 -P tools/model_sheet.py MODEL.glb [OTHER.glb ...] --out /tmp/s.png [--size 256]

Takes .glb, .gltf, .obj and .fbx. Prints one line per model (triangles, size, materials, textures, bones,
animations). A row per model puts a stand-in next to what it replaces; each row is framed on its own, so
compare sizes by the printed numbers. Rest pose only. Needs Blender and ImageMagick (`magick`).
"""
import argparse
import math
import os
import subprocess
import sys
import tempfile

VIEWS = (("front", 0, 0), ("right", 90, 0), ("back", 180, 0), ("left", 270, 0), ("3/4", 35, 30), ("top", 0, 90))
MARK = "MODEL "


def parse(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=256, help="pixels per view")
    return ap.parse_args(argv)


def render(path, outdir, row, size):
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
    print("%s%s tris=%d size_whd=%.3f,%.3f,%.3f materials=%d textures=%s bones=%d anims=%d" % (
        MARK, os.path.basename(path), tris, hi.x - lo.x, hi.z - lo.z, hi.y - lo.y, len(mats),
        "/".join(images) or "none", bones, len(bpy.data.actions)), flush=True)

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
    for n, (_, yaw, pitch) in enumerate(VIEWS):
        y, p = math.radians(yaw), math.radians(pitch)
        way = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
        cam.location = mid + way * radius * 4
        cam.rotation_euler = (-way).to_track_quat("-Z", "Y").to_euler()
        # the light comes from over the viewer's shoulder, so no view is a silhouette
        sun.rotation_euler = (math.radians(50 - pitch / 3), 0, y + math.radians(30))
        scene.render.filepath = os.path.join(outdir, "v%d_%d.png" % (row, n))
        bpy.ops.render.render(write_still=True)


def magick(*args):
    subprocess.run(["magick", *args], check=True, timeout=120)


def main(argv=None):
    a = parse(argv)
    missing = [m for m in a.models if not os.path.isfile(m)]
    if missing:
        sys.exit("no such file: %s" % ", ".join(missing))
    with tempfile.TemporaryDirectory() as tmp:
        rows, size = [], "%dx%d" % (a.size, a.size)
        for r, model in enumerate(a.models):
            run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                                  os.path.abspath(__file__), "--", "--inside", tmp, str(r), str(a.size), os.path.abspath(model)],
                                 capture_output=True, text=True, timeout=600)
            if run.returncode:
                sys.exit("blender failed on %s:\n%s" % (model, "\n".join((run.stdout + run.stderr).splitlines()[-12:])))
            info = next(l[len(MARK):] for l in run.stdout.splitlines() if l.startswith(MARK))
            print(info)
            cells = []
            for n, (view, _, _) in enumerate(VIEWS):
                cell = os.path.join(tmp, "c%d_%d.png" % (r, n))
                magick(os.path.join(tmp, "v%d_%d.png" % (r, n)), "-gravity", "northwest", "-pointsize", "14",
                       "-fill", "white", "-annotate", "+4+2", view, cell)
                cells.append(cell)
            row = os.path.join(tmp, "r%d.png" % r)
            magick(*cells, "+append", "-background", "black", "-fill", "white", "-pointsize", "14",
                   "-size", "%dx" % (a.size * len(VIEWS)), "caption:" + info.replace("%", "%%"), "+swap", "-append", row)
            rows.append(row)
        magick(*rows, "-append", os.path.abspath(a.out))
    print("sheet %s" % os.path.abspath(a.out))
    return 0


if __name__ == "__main__":
    if "--inside" in sys.argv:
        out, row, size, model = sys.argv[sys.argv.index("--inside") + 1:]
        render(model, out, int(row), int(size))
    else:
        sys.exit(main())
