"""A curtain of hanging ivy (stems and pointed leaves, gaps between them), CC0, for `rules/models/picks.tsv`.

blender -b --factory-startup --python ivy_curtain.py -- out.glb
4.96 m long, 2.17 m high, about 0.4 m deep, origin on the floor, centred. Two plain double-sided materials, under 1500 triangles.
"""
import math
import os
import random
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
rnd = random.Random(7)     # the same curtain on every run
L, H, D = 4.96, 2.17, 0.4


def material(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = False
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mk.paint(m, b, colour)
    b.inputs["Roughness"].default_value = 0.9
    return m


mats = [material("leaf_dark", (0.235, 0.341, 0.172)), material("leaf_light", (0.341, 0.449, 0.221))]
verts, faces, which = [], [], []


def quad(points, mat):
    faces.append([len(verts) + i for i in range(4)])
    verts.extend(points)
    which.append(mat)


def leaf(x, y, z):
    w, h = rnd.uniform(0.16, 0.24), rnd.uniform(0.17, 0.26)
    tilt, turn = rnd.uniform(-0.8, 0.8), rnd.uniform(-0.7, 0.7)
    along = (math.sin(tilt) * h, 0.3 * h, -math.cos(tilt) * h)
    side = (math.cos(turn) * math.cos(tilt) * w / 2, math.sin(turn) * w / 2, math.sin(tilt) * w / 2)
    mid = [c + a * 0.4 for c, a in zip((x, y, z), along)]
    pts = [(x, y, z), [c + s for c, s in zip(mid, side)], [c + a for c, a in zip((x, y, z), along)], [c - s for c, s in zip(mid, side)]]
    quad([(min(max(p[0], -L / 2), L / 2), p[1], min(max(p[2], 0.0), H)) for p in pts], rnd.randrange(2))


strands = 22
for i in range(strands):
    x = -L / 2 + (i + 0.5) * L / strands
    y = rnd.uniform(-D / 4, D / 4)
    z, drop = H, H * (1.0 if i % 9 == 4 else rnd.uniform(0.35, 0.95))
    while z > H - drop + 0.12:
        nx, nz = x + rnd.uniform(-0.04, 0.04), z - 0.15
        quad([(x - 0.006, y, z), (x + 0.006, y, z), (nx + 0.006, y, nz), (nx - 0.006, y, nz)], 0)
        x, z = nx, nz
        for off in (-0.07, 0.07):
            leaf(x + off, y + rnd.uniform(-D / 4, D / 4), z + rnd.uniform(0.02, 0.12))
    for _ in range(3):     # thick along the top, where it grows from
        leaf(x + rnd.uniform(-0.1, 0.1), rnd.uniform(-D / 2, D / 2), H - rnd.uniform(0.0, 0.1))

mesh = bpy.data.meshes.new("Ivy")
mesh.from_pydata(verts, [], faces)
for m in mats:
    mesh.materials.append(m)
for poly, mat in zip(mesh.polygons, which):
    poly.material_index = mat
mesh.update()
o = bpy.data.objects.new("Ivy", mesh)
bpy.context.collection.objects.link(o)
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True)
