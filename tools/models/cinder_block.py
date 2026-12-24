"""A hollow concrete block (two cores, bevelled edges, rough grey), CC0, for `rules/models/categories.tsv`.

blender -b --factory-startup --python cinder_block.py -- out.glb [upright]
39 x 19 x 19 cm lying with its cores up, or `upright`: 20 x 19 x 43 cm standing on its end with the two cores clean through, so the room behind shows. Origin on the floor, centred. One plain material, under 300 triangles.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

out, *variant = sys.argv[sys.argv.index("--") + 1:]
upright = variant == ["upright"]
bpy.ops.wm.read_factory_settings(use_empty=True)
m = bpy.data.materials.new("concrete")
m.use_nodes = True
b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
mk.paint(m, b, (0.52, 0.51, 0.49))
b.inputs["Roughness"].default_value = 0.95

L, W, H = (0.20, 0.19, 0.43) if upright else (0.39, 0.19, 0.19)


def cube(cx, cy, cz, sx, sy, sz):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, cz))
    o = bpy.context.object
    o.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    return o


blk = cube(0, 0, H / 2, L, W, H)
bev = blk.modifiers.new("bev", "BEVEL")
bev.width = 0.004
bev.segments = 1
bpy.ops.object.modifier_apply(modifier="bev")
wall, web = 0.03, 0.03
if upright:     # (centre, size) of each core
    core_h = (H - 2 * wall - web) / 2
    cores = [((0, 0, H / 2 + sz * (web / 2 + core_h / 2)), (L - 2 * wall, W + 0.04, core_h)) for sz in (-1, 1)]
else:
    core_l = (L - 2 * wall - web) / 2
    cores = [((sx * (web / 2 + core_l / 2), 0, H / 2 + 0.02), (core_l, W - 2 * wall, H)) for sx in (-1, 1)]
for at, size in cores:
    c = cube(*at, *size)
    mod = blk.modifiers.new("cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = c
    mod.solver = "EXACT"
    bpy.context.view_layer.objects.active = blk
    bpy.ops.object.modifier_apply(modifier="cut")
    bpy.data.objects.remove(c)
blk.data.materials.append(m)
blk.name = "CinderBlock"
bpy.context.view_layer.objects.active = blk
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.quads_convert_to_tris()
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True, export_yup=True)
