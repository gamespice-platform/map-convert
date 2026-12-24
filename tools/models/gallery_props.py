"""cp-gallery props, CC0, for `rules/models/categories.tsv`: the arrow block, the stacked-cubes art, the Saxton stand, the globe, the two ceiling lights, the rocket tube and the diagonal steel beams (the flat own boxes they replaced read as plain crates in the footage).

blender -b --factory-startup --python gallery_props.py -- outdir
Writes dm_windowpane, dm_galleryarrow, dm_gallerycubes, dm_gallerystand, dm_galleryglobe, dm_ceilinglightpanel, dm_ceilinglightpendant, dm_rockettube, dm_steelbeamtall and dm_steelbeamdiag (.glb) into outdir. Origin on the floor, centred, in the proportions of the originals so the contain fit is tight. Plain colour materials only, under 400 triangles each.
"""
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

outdir = sys.argv[sys.argv.index("--") + 1]


def mat(name, rgb, rough=0.8, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mk.paint(m, b, rgb)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def box(parts, cx, cy, cz, sx, sy, sz, m, ry=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, cz))
    o = bpy.context.object
    o.scale = (sx, sy, sz)
    o.rotation_euler = (0, ry, 0)
    o.data.materials.append(m)
    parts.append(o)


def cyl(parts, cx, cy, cz, r, h, m, verts=16, r2=None):
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=(cx, cy, cz))
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r2, depth=h, location=(cx, cy, cz))
    o = bpy.context.object
    o.data.materials.append(m)
    parts.append(o)


def sphere(parts, cx, cy, cz, r, m):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=r, location=(cx, cy, cz))
    o = bpy.context.object
    o.data.materials.append(m)
    parts.append(o)


def prism(parts, pts, z0, z1, m):
    """A plan-view polygon (x, y) extruded from z0 to z1."""
    n = len(pts)
    verts = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    faces = [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, j + n, i + n])
    me = bpy.data.meshes.new("prism")
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new("prism", me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(m)
    parts.append(o)


def finish(parts, name, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_apply=True, export_yup=True)


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return []


def ibeam(parts, x0, z0, x1, z1, depth, m):
    """An I-section beam between two points in the XZ plane (web plus two flanges), `depth` across the section."""
    dx, dz = x1 - x0, z1 - z0
    length = math.hypot(dx, dz)
    ry = math.atan2(dx, dz)
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    fl = depth * 0.12
    # the section runs across the beam's own X; Y is the thickness of the gallery's wall plane
    box(parts, cx, 0, cz, depth * 0.14, depth, length, m, ry)
    for s in (-1, 1):
        ox, oz = math.cos(ry) * s * depth * 0.5, -math.sin(ry) * s * depth * 0.5
        box(parts, cx + ox, 0, cz + oz, fl, depth, length, m, ry)


# Arrow block: a salmon plan-view arrow (shaft + head) 3.66 m long, 1.23 m wide, 1.42 m tall, long axis X.
parts = fresh()
salmon, dark = mat("arrow", (0.78, 0.35, 0.42), 0.6), mat("arrow_base", (0.3, 0.12, 0.15), 0.7)
L, W, H = 3.66, 1.23, 1.42
shaft_end, hw = L - 1.5, 0.3 * W
prism(parts, [(-L / 2, -hw), (-L / 2 + shaft_end, -hw), (-L / 2 + shaft_end, -W / 2), (L / 2, 0),
              (-L / 2 + shaft_end, W / 2), (-L / 2 + shaft_end, hw), (-L / 2, hw)], 0.1, H, salmon)
prism(parts, [(-L / 2, -hw - 0.04), (-L / 2 + shaft_end, -hw - 0.04), (-L / 2 + shaft_end, -W / 2 - 0.04), (L / 2 + 0.06, 0),
              (-L / 2 + shaft_end, W / 2 + 0.04), (-L / 2 + shaft_end, hw + 0.04), (-L / 2, hw + 0.04)], 0.0, 0.1, dark)
finish(parts, "GalleryArrow", f"{outdir}/dm_galleryarrow.glb")

# Stacked cubes art: a plinth carrying three offset cubes, 2.74 x 1.83 m, 1.6 m tall (the cubes sit on each other, none floats).
parts = fresh()
maroon, lt = mat("cube_a", (0.45, 0.1, 0.14), 0.5), mat("cube_b", (0.82, 0.8, 0.76), 0.6)
box(parts, 0, 0, 0.1, 2.74, 1.83, 0.2, lt)
box(parts, -0.7, -0.1, 0.2 + 0.55, 1.1, 1.1, 1.1, maroon)
box(parts, 0.6, 0.15, 0.2 + 0.45, 0.9, 0.9, 0.9, lt)
box(parts, -0.5, -0.05, 0.2 + 1.1 + 0.15, 0.6, 0.6, 0.3, maroon)
finish(parts, "GalleryCubes", f"{outdir}/dm_gallerycubes.glb")

# Saxton stand: a stepped round plinth, 2.49 m across, 1.28 m tall, with a pedestal top.
parts = fresh()
stone, trim = mat("stand", (0.6, 0.6, 0.58), 0.7), mat("stand_trim", (0.35, 0.35, 0.34), 0.6)
cyl(parts, 0, 0, 0.2, 1.245, 0.4, stone, 24)
cyl(parts, 0, 0, 0.5, 1.0, 0.2, trim, 24)
cyl(parts, 0, 0, 0.9, 0.75, 0.6, stone, 24)
cyl(parts, 0, 0, 1.24, 0.85, 0.08, trim, 24)
finish(parts, "GalleryStand", f"{outdir}/dm_gallerystand.glb")

# Globe: a blue sphere in a ring cradle on a round foot, 2.13 m tall.
parts = fresh()
blue, brass = mat("globe", (0.2, 0.4, 0.62), 0.4), mat("globe_stand", (0.55, 0.45, 0.2), 0.4, 0.8)
cyl(parts, 0, 0, 0.06, 0.6, 0.12, brass, 16)
cyl(parts, 0, 0, 0.2, 0.12, 0.4, brass, 8)
sphere(parts, 0, 0, 1.12, 1.0, blue)
bpy.ops.mesh.primitive_torus_add(major_radius=1.04, minor_radius=0.05, major_segments=16, minor_segments=4, location=(0, 0, 1.12), rotation=(math.radians(90), 0, 0))
o = bpy.context.object
o.data.materials.append(brass)
parts.append(o)
finish(parts, "GalleryGlobe", f"{outdir}/dm_galleryglobe.glb")

# Ceiling light panel: a white-framed 1.22 m square troffer, 0.15 m deep, the lit face down (z low).
parts = fresh()
frame, lens = mat("troffer_frame", (0.85, 0.85, 0.83), 0.5), mat("troffer_lens", (1.0, 1.0, 0.95), 0.3)
box(parts, 0, 0, 0.075, 1.22, 1.22, 0.15, frame)
box(parts, 0, 0, 0.01, 1.08, 1.08, 0.03, lens)
finish(parts, "CeilingLightPanel", f"{outdir}/dm_ceilinglightpanel.glb")

# Ceiling pendant: a stem and a wide cone shade 1.68 m across, 1.52 m tall, hung from the top.
parts = fresh()
shade, bulb = mat("pendant_shade", (0.88, 0.88, 0.84), 0.5), mat("pendant_bulb", (1.0, 0.97, 0.8), 0.3)
cyl(parts, 0, 0, 1.44, 0.2, 0.16, shade, 12)
cyl(parts, 0, 0, 1.1, 0.04, 0.6, shade, 8)
cyl(parts, 0, 0, 0.42, 0.84, 0.84, shade, 20, r2=0.12)
sphere(parts, 0, 0, 0.3, 0.2, bulb)
finish(parts, "CeilingLightPendant", f"{outdir}/dm_ceilinglightpendant.glb")

# Rocket tube: a ribbed grey cylinder 2.74 m across and 2.4 m tall (the original sinks most of it into the floor).
parts = fresh()
steel, band = mat("tube", (0.55, 0.55, 0.53), 0.5, 0.6), mat("tube_band", (0.3, 0.3, 0.3), 0.5, 0.6)
cyl(parts, 0, 0, 1.2, 1.37, 2.4, steel, 16)
for z in (0.15, 1.2, 2.25):
    cyl(parts, 0, 0, z, 1.42, 0.12, band, 16)
cyl(parts, 0, 0, 2.38, 1.1, 0.06, band, 16)
finish(parts, "RocketTube", f"{outdir}/dm_rockettube.glb")

# Tall diagonal steel beam: an I-beam leaning across 2.44 m over 9.64 m of height, 0.3 m deep.
parts = fresh()
steel = mat("beam", (0.42, 0.42, 0.4), 0.6, 0.7)
ibeam(parts, -1.2, 0.0, 1.2, 9.64, 0.3, steel)
finish(parts, "SteelBeamTall", f"{outdir}/dm_steelbeamtall.glb")

# Diagonal steel beam: a 45 degree I-beam across a 3.05 m square, 0.38 m deep.
parts = fresh()
steel = mat("beam", (0.42, 0.42, 0.4), 0.6, 0.7)
ibeam(parts, -1.4, 0.1, 1.4, 2.95, 0.38, steel)
finish(parts, "SteelBeamDiag", f"{outdir}/dm_steelbeamdiag.glb")

# Window pane: a flat wall window 1.0 m wide, 1.2 m tall, 0.1 m deep, a grey frame round four panes with a cross bar (the Kenney factory window it replaces drew as a purple wedge sticking out of the wall).
parts = fresh()
frame, glass = mat("win_frame", (0.55, 0.54, 0.5), 0.7), mat("win_glass", (0.55, 0.7, 0.78), 0.2)
box(parts, 0, 0, 0.6, 1.0, 0.04, 1.2, glass)
for x in (-0.46, 0.46):
    box(parts, x, 0, 0.6, 0.08, 0.1, 1.2, frame)
for z in (0.04, 1.16):
    box(parts, 0, 0, z, 1.0, 0.1, 0.08, frame)
box(parts, 0, 0, 0.6, 0.05, 0.08, 1.2, frame)
box(parts, 0, 0, 0.6, 1.0, 0.08, 0.05, frame)
finish(parts, "WindowPane", f"{outdir}/dm_windowpane.glb")
