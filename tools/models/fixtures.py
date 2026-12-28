"""Hand-modelled stand-ins for fixtures no free library carries (water cooler, towel rack, shower tray, poster board,
address sign, tiered fountain, plush doll, light fittings, hedges, cattails, leafless winter trees, long grass, board fences,
concrete drains, forest edges). Blender, headless:

    blender -b --factory-startup --python tools/models/fixtures.py -- <library models dir> [id ...]

Writes `<dir>/own/<id>/<id>.glb` and `model.json` (CC0, Gamespice); re-run `~/art-library/tools/index_models.py` after. Z up in
Blender, front toward -Y (glTF +Z), origin at the bottom centre. Sizes are the originals' real ones in metres.
"""
import json
import math
import os
import random
import sys

import bpy
import bmesh
import mathutils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

AUTHOR = "Gamespice (modelled for map)"
URL = "https://github.com/gamespice-platform/map"


def mat(name, rgb, rough=0.6, metal=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mk.paint(m, b, [c / 255.0 for c in rgb])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND"
    return m


def finish(obj, m, smooth=True):
    obj.data.materials.append(m)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def box(name, size, at, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        bpy.ops.object.modifier_add(type="BEVEL")
        o.modifiers["Bevel"].width = bevel
        o.modifiers["Bevel"].segments = 2
        bpy.ops.object.modifier_apply(modifier="Bevel")
    return finish(o, m, smooth=bool(bevel))


def cyl(name, r, h, at, m, r2=None, verts=32):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r if r2 is None else r2, depth=h, location=at)
    o = bpy.context.object
    o.name = name
    return finish(o, m)


def sphere(name, r, at, m, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=r, location=at)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, m)


def build_water_cooler():
    body = mat("cooler_body", (232, 236, 240), 0.35)
    dark = mat("cooler_dark", (60, 66, 74), 0.5)
    water = mat("cooler_water", (150, 200, 235), 0.1)
    box("cabinet", (0.30, 0.30, 0.92), (0, 0, 0.46), body, 0.015)
    box("tap_panel", (0.24, 0.02, 0.16), (0, -0.155, 0.80), dark, 0.005)
    box("drip_tray", (0.20, 0.06, 0.02), (0, -0.17, 0.70), dark, 0.004)
    for x in (-0.05, 0.05):
        cyl("tap", 0.012, 0.04, (x, -0.17, 0.78), mat("tap%s" % x, (200, 60, 50) if x < 0 else (60, 90, 200)))
        bpy.context.object.rotation_euler = (math.pi / 2, 0, 0)
    cyl("jug_neck", 0.06, 0.06, (0, 0, 0.95), body, r2=0.10)
    cyl("jug", 0.14, 0.26, (0, 0, 1.11), water)
    cyl("jug_top", 0.14, 0.02, (0, 0, 1.25), water, r2=0.05)
    return (0.30, 0.30, 1.26)


def build_towel_rack():
    steel = mat("steel", (200, 202, 205), 0.25, 0.9)
    towel_a = mat("towel_a", (235, 235, 230), 0.9)
    towel_b = mat("towel_b", (120, 170, 200), 0.9)
    box("plate", (0.60, 0.012, 0.62), (0, 0.044, 0.31), steel)
    for i, z in enumerate((0.20, 0.42)):
        c = cyl("bar%d" % i, 0.008, 0.58, (0, -0.002, z), steel)
        c.rotation_euler = (0, math.pi / 2, 0)
        for x in (-0.28, 0.28):
            a = cyl("arm", 0.007, 0.05, (x, 0.02, z), steel)
            a.rotation_euler = (math.pi / 2, 0, 0)
    box("towel_a", (0.40, 0.03, 0.30), (-0.05, -0.012, 0.31), towel_a, 0.01)
    box("towel_b", (0.34, 0.03, 0.26), (0.08, -0.03, 0.55), towel_b, 0.01)
    return (0.60, 0.09, 0.62)


def build_shower_tray():
    ceramic = mat("ceramic", (225, 228, 222), 0.3)
    metal = mat("drain", (150, 152, 155), 0.3, 0.9)
    box("tray", (0.56, 0.99, 0.08), (0, 0, 0.04), ceramic, 0.012)
    box("basin", (0.46, 0.89, 0.02), (0, 0, 0.075), mat("basin", (214, 218, 212), 0.3))
    cyl("drain", 0.045, 0.012, (0, 0.2, 0.082), metal)
    return (0.56, 0.99, 0.085)


def build_poster_board():
    frame = mat("frame", (60, 50, 44), 0.5)
    face = mat("face", (232, 220, 190), 0.8)
    red = mat("red", (190, 50, 40), 0.7)
    ink = mat("ink", (40, 40, 40), 0.9)
    box("frame", (0.76, 0.04, 1.22), (0, 0, 0.61), frame, 0.008)
    box("face", (0.68, 0.01, 1.14), (0, -0.022, 0.61), face)
    box("title", (0.56, 0.005, 0.18), (0, -0.029, 1.03), red)
    for i in range(7):
        w = 0.5 if i % 3 else 0.38
        box("line%d" % i, (w, 0.005, 0.03), (-0.03 * (i % 2), -0.029, 0.80 - i * 0.09), ink)
    box("photo", (0.5, 0.005, 0.22), (0, -0.029, 0.20), mat("photo", (110, 150, 110), 0.8))
    return (0.76, 0.045, 1.22)


def build_address_sign():
    plate = mat("plate", (236, 234, 224), 0.5)
    rim = mat("rim", (60, 62, 66), 0.5)
    ink = mat("ink", (30, 30, 34), 0.5)
    box("rim", (3.61, 0.14, 0.82), (0, 0, 0.41), rim, 0.02)
    box("plate", (3.49, 0.04, 0.70), (0, -0.07, 0.41), plate)
    x = -1.5
    for w in (0.3, 0.18, 0.3, 0.3, 0.18, 0.3, 0.3, 0.18, 0.3, 0.3):
        box("glyph", (w, 0.03, 0.46), (x + w / 2, -0.095, 0.41), ink)
        x += w + 0.1
    return (3.61, 0.14, 0.82)


def build_fountain():
    stone = mat("stone", (186, 184, 174), 0.8)
    water = mat("water", (110, 170, 205), 0.05)
    cyl("basin", 1.05, 0.45, (0, 0, 0.225), stone)
    cyl("water", 0.95, 0.02, (0, 0, 0.42), water)
    cyl("pedestal", 0.22, 0.60, (0, 0, 0.65), stone, r2=0.14)
    cyl("bowl", 0.55, 0.14, (0, 0, 0.98), stone, r2=0.30)
    cyl("bowl_water", 0.45, 0.02, (0, 0, 1.06), water)
    cyl("stem", 0.07, 0.20, (0, 0, 1.17), stone)
    cyl("top", 0.20, 0.08, (0, 0, 1.30), stone, r2=0.10)
    sphere("finial", 0.07, (0, 0, 1.38), stone)
    return (2.10, 2.10, 1.45)


def build_doll():
    skin = mat("skin", (240, 205, 175), 0.9)
    dress = mat("dress", (200, 70, 110), 0.9)
    hair = mat("hair", (110, 70, 40), 0.9)
    dark = mat("dark", (30, 30, 30), 0.5)
    sphere("legs", 0.07, (0, 0, 0.09), dress, (1.0, 0.8, 1.2))
    sphere("body", 0.11, (0, 0, 0.27), dress, (1.0, 0.75, 1.3))
    sphere("head", 0.12, (0, 0, 0.50), skin)
    sphere("hair", 0.125, (0, 0.02, 0.53), hair, (1.0, 1.0, 0.85))
    for x in (-1, 1):
        sphere("arm", 0.045, (x * 0.15, 0, 0.28), skin, (0.8, 0.8, 1.6))
        sphere("eye", 0.015, (x * 0.04, -0.11, 0.51), dark)
    return (0.30, 0.26, 0.64)


def build_drinking_fountain():
    steel = mat("steel", (205, 207, 210), 0.25, 0.9)
    dark = mat("dark", (50, 52, 56), 0.5)
    box("back", (0.30, 0.04, 0.34), (0, 0.13, 0.45), steel, 0.008)
    box("basin", (0.35, 0.22, 0.10), (0, 0.03, 0.40), steel, 0.03)
    box("well", (0.24, 0.14, 0.02), (0, 0.02, 0.455), dark)
    c = cyl("spout", 0.012, 0.10, (0, 0.06, 0.52), steel)
    c.rotation_euler = (math.pi / 2, 0, 0)
    cyl("button", 0.025, 0.02, (0.11, 0.08, 0.46), dark)
    box("pipe", (0.06, 0.06, 0.34), (0, 0.10, 0.17), steel)
    return (0.35, 0.30, 0.62)


def build_urinal():
    china = mat("china", (240, 240, 236), 0.25)
    steel = mat("steel", (200, 202, 205), 0.3, 0.8)
    box("back", (0.34, 0.04, 0.80), (0, 0.13, 0.50), china, 0.01)
    sphere("bowl", 0.5, (0, 0.04, 0.46), china, scale=(0.30, 0.30, 0.56))
    box("cistern", (0.22, 0.06, 0.06), (0, 0.09, 0.76), steel, 0.01)
    cyl("flush", 0.015, 0.06, (0, 0.10, 0.82), steel)
    return (0.34, 0.31, 0.90)


# Light fittings (2026-12-22): the picks drew a desk lamp for a ceiling dome, a caged bulkhead for tube wall lights, a
# searchlight for a flush floor light and rusty blocks for fluorescent trays. Arguments are glTF axes (x, y up, z front).
def gbox(name, size, at, m, bevel=0.0):
    return box(name, (size[0], size[2], size[1]), (at[0], -at[2], at[1]), m, bevel)


def glow(name, rgb, strength=1.0):
    m = mat(name, rgb, 0.4)
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mk.paint(m, b, [c / 255.0 for c in rgb], "Emission Color")
    b.inputs["Emission Strength"].default_value = strength
    return m


def loft(name, a, b, m, smooth=False):
    """A closed solid between two rings of the same length, points in glTF axes."""
    mesh = bpy.data.meshes.new(name)
    n = len(a)
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))] + [[i, i + n, (i + 1) % n + n, (i + 1) % n] for i in range(n)]
    mesh.from_pydata([(x, -z, y) for x, y, z in a + b], [], faces)
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return finish(o, m, smooth)


def rod(a, b, r, m):
    """A round bar between two glTF points."""
    va, vb = mathutils.Vector((a[0], -a[2], a[1])), mathutils.Vector((b[0], -b[2], b[1]))
    o = cyl("rod", r, (vb - va).length, (va + vb) / 2, m, verts=8)
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = mathutils.Vector((0, 0, 1)).rotation_difference(vb - va)
    return o


def build_fluorescent_tray():
    white = mat("tray_white", (222, 224, 220), 0.45)
    ring = lambda x: [(x, 0.012, -0.1235), (x, 0.048, -0.1235), (x, 0.119, -0.065), (x, 0.119, 0.065), (x, 0.048, 0.1235), (x, 0.012, 0.1235)]
    loft("tray", ring(-0.613), ring(0.613), white)
    gbox("diffuser", (1.17, 0.012, 0.19), (0, 0.006, 0), glow("tray_tube", (245, 248, 235), 1.5))
    return (1.226, 0.119, 0.247)


def box_uv():
    """Metre-scaled box UVs on every mesh: a primitive's own UVs squash on a thin disc."""
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        layer = o.data.uv_layers.active or o.data.uv_layers.new()
        for p in o.data.polygons:
            axis = max(range(3), key=lambda k: abs(p.normal[k]))
            u, v = [k for k in range(3) if k != axis]
            for i in p.loop_indices:
                co = o.matrix_world @ o.data.vertices[o.data.loops[i].vertex_index].co
                layer.data[i].uv = (co[u], co[v])


def floor_light(w, h):
    steel = mat("floor_rim", (150, 154, 156), 0.4, 0.6)
    cyl("rim", w / 2, h * 0.85, (0, 0, h * 0.425), steel, r2=w * 0.42)
    cyl("bezel", w * 0.33, h * 0.1, (0, 0, h * 0.9), mat("floor_bezel", (60, 62, 66), 0.5, 0.4))
    cyl("lens", w * 0.27, h * 0.1, (0, 0, h * 0.95), glow("floor_lens", (235, 232, 205)))
    bpy.context.view_layer.update()
    box_uv()
    return (w, h, w)


def build_floor_light():
    return floor_light(0.214, 0.042)


def build_floor_light_big():
    return floor_light(0.66, 0.111)


def build_dome_light():
    rim = mat("dome_rim", (176, 165, 128), 0.45, 0.4)
    cyl("rim", 0.1715, 0.042, (0, 0, 0.113), rim)
    cyl("lip", 0.160, 0.012, (0, 0, 0.086), rim)
    glass = glow("dome_glass", (222, 226, 214), 0.6)
    n, r = 24, 0.150
    rings = [[(r * f * math.cos(2 * math.pi * i / n), y, r * f * math.sin(2 * math.pi * i / n)) for i in range(n)]
             for f, y in ((0.45, 0.0), (0.82, 0.026), (1.0, 0.086))]
    loft("bowl_low", rings[0], rings[1], glass, True)
    loft("bowl_high", rings[1], rings[2], glass, True)
    return (0.343, 0.134, 0.343)


def wall_bar(body):
    d = 0.132
    plate = mat("bar_plate", [int(c * 0.8) for c in body], 0.5, 0.3)
    shell = mat("bar_body", body, 0.45, 0.3)
    gbox("plate", (0.524, 0.197, 0.008), (0, 0.0985, -d / 2 + 0.004), plate)
    ring = lambda y: [(-0.21, y, -d / 2 + 0.008), (0.21, y, -d / 2 + 0.008), (0.21, y, 0.0), (0.14, y, d / 2), (-0.14, y, d / 2), (-0.21, y, 0.0)]
    loft("body", ring(0.004), ring(0.190), shell)
    gbox("slot", (0.30, 0.007, 0.062), (0, 0.1935, -0.005), glow("bar_tube", (225, 245, 225), 1.5))
    gbox("face", (0.24, 0.07, 0.004), (0, 0.097, d / 2), glow("bar_face", (240, 244, 225)))
    for x in (-0.24, 0.24):
        for y in (0.025, 0.172):
            gbox("screw", (0.014, 0.014, 0.004), (x, y, -d / 2 + 0.01), mat("bar_screw", (70, 72, 75), 0.4, 0.6))
    return (0.524, 0.197, d)


def build_wall_bar_white():
    return wall_bar((214, 216, 214))


def build_wall_bar_steel():
    return wall_bar((128, 132, 126))


def build_tube_strip():
    gbox("housing", (0.728, 0.054, 0.052), (0, 0.027, -0.025), mat("strip_body", (146, 150, 156), 0.4, 0.5), 0.004)
    rod((-0.33, 0.027, 0.028), (0.33, 0.027, 0.028), 0.022, glow("strip_tube", (240, 248, 255), 2.0))
    cap = mat("strip_cap", (110, 114, 120), 0.4, 0.5)
    for x in (-0.345, 0.345):
        gbox("cap", (0.038, 0.054, 0.052), (x, 0.027, 0.025), cap, 0.004)
    return (0.728, 0.054, 0.102)


def build_uplighter():
    n = 14
    shell = mat("uplight_shell", (150, 152, 138), 0.45, 0.5)
    back = -0.107
    half = lambda w, d, y: [(w * math.cos(math.pi * i / n), y, back + d * math.sin(math.pi * i / n)) for i in range(n + 1)]
    low, high = half(0.075, 0.08, 0.0), half(0.205, 0.214, 0.22)
    inner = half(0.197, 0.205, 0.22)
    foot = half(0.068, 0.072, 0.012)
    for i in range(n):
        loft("wall%d" % i, [low[i], low[i + 1], high[i + 1], high[i]], [foot[i], foot[i + 1], inner[i + 1], inner[i]], shell)
    loft("floor", half(0.075, 0.08, 0.0), half(0.078, 0.084, 0.014), shell)
    gbox("plate", (0.15, 0.05, 0.008), (0, 0.03, back + 0.004), shell)
    cyl("socket", 0.02, 0.06, (0, -(back + 0.075), 0.044), mat("uplight_socket", (60, 50, 40), 0.6))
    sphere("bulb", 0.036, (0, -(back + 0.075), 0.11), glow("uplight_bulb", (255, 232, 180), 2.0))
    return (0.41, 0.22, 0.214)


def build_bracket_arm():
    iron = mat("bracket_iron", (74, 52, 40), 0.7, 0.6)
    front = 0.3705
    for y, size in ((0.300, 0.061), (0.050, 0.050)):
        ring = lambda z: [(0, y - size, z), (size, y, z), (0, y + size, z), (-size, y, z)]
        loft("plate", ring(front - 0.012), ring(front), iron)

    def path(points, r):
        for a, b in zip(points, points[1:]):
            rod((0, a[1], a[0]), (0, b[1], b[0]), r, iron)

    path([(front, 0.300), (-0.33, 0.300), (-0.362, 0.322), (-0.362, 0.362), (-0.342, 0.386), (-0.315, 0.378), (-0.31, 0.356)], 0.009)
    path([(front, 0.050), (0.22, 0.062), (0.11, 0.105), (0.02, 0.180), (-0.09, 0.250), (-0.18, 0.298)], 0.008)
    path([(0.02, 0.180), (0.07, 0.195), (0.085, 0.228), (0.062, 0.248), (0.04, 0.236)], 0.007)
    return (0.122, 0.395, 0.741)


def build_spot_can():
    body = mat("spot_body", (86, 90, 94), 0.45, 0.6)
    along = lambda name, r, a, b, m: rod((0, 0.190, a), (0, 0.190, b), r, m)
    for name, r, a, b in (("back", 0.130, -0.165, -0.075), ("drum", 0.165, -0.075, 0.095), ("hood", 0.1875, 0.095, 0.214)):
        o = cyl(name, r, b - a, (0, -(a + b) / 2, 0.190), body, verts=24)
        o.rotation_euler = (math.radians(90), 0, 0)
    o = cyl("lens", 0.165, 0.004, (0, -0.2155, 0.190), glow("spot_lens", (255, 244, 210), 2.0), verts=24)
    o.rotation_euler = (math.radians(90), 0, 0)
    along("stem", 0.018, -0.215, -0.165, body)
    return (0.375, 0.379, 0.435)


def _quads(name, verts, faces, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(material)
    mesh.update()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    material.use_backface_culling = False
    return o


def hedge(length, height, depth):
    """A clipped hedge: a dark core inside a skin of leaves in two greens. Under 1200 triangles (a map places dozens;
    a scanned shrub was 27k each)."""
    rnd = random.Random(int(length * 100 + height * 10))
    hx, hy, inset = length / 2, depth / 2, 0.14
    core = mat("hedge_core", (53, 77, 38), 0.95)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, (height - inset) / 2))
    o = bpy.context.object
    o.scale = (length - 2 * inset, depth - 2 * inset, height - inset)
    finish(o, core, smooth=False)
    mats = [mat("hedge_leaf", (77, 108, 53), 0.9), mat("hedge_leaf_light", (101, 133, 66), 0.9)]
    verts, faces = ([], []), ([], [])
    # (normal axis, sign, plane, two free spans)
    sides = [(0, -1, -hx, (-hy, hy), (0, height)), (0, 1, hx, (-hy, hy), (0, height)), (1, -1, -hy, (-hx, hx), (0, height)),
             (1, 1, hy, (-hx, hx), (0, height)), (2, 1, height, (-hx, hx), (-hy, hy))]
    areas = [(u[1] - u[0]) * (v[1] - v[0]) for _a, _s, _p, u, v in sides]
    count = min(int(sum(areas) * 14), 560)
    low = (-hx, -hy, 0.0)
    high = (hx, hy, height)
    for (axis, sign, plane, us, vs), area in zip(sides, areas):
        n = max(int(count * area / sum(areas)), 6)
        cols = max(int(round(math.sqrt(n * (us[1] - us[0]) / (vs[1] - vs[0])))), 1)
        rows = max(int(math.ceil(n / cols)), 1)
        for i in range(cols * rows):
            u = us[0] + (i % cols + rnd.uniform(0.1, 0.9)) * (us[1] - us[0]) / cols
            v = vs[0] + (i // cols + rnd.uniform(0.1, 0.9)) * (vs[1] - vs[0]) / rows
            centre = [u, v]
            centre.insert(axis, plane - sign * rnd.uniform(0.02, inset))
            r, turn = rnd.uniform(0.17, 0.26), rnd.uniform(0, math.tau)
            k = rnd.randrange(2)
            base = len(verts[k])
            for c in range(4):
                a = turn + c * math.pi / 2
                p = [math.cos(a) * r, math.sin(a) * r * (1.0 if c % 2 == 0 else 0.6)]
                p.insert(axis, sign * rnd.uniform(-0.07, 0.07))
                verts[k].append(tuple(min(max(centre[j] + p[j], low[j]), high[j]) for j in range(3)))
            faces[k].append([base, base + 1, base + 2, base + 3])
    for k in range(2):
        _quads("leaves%d" % k, verts[k], faces[k], mats[k])
    return (length, height, depth)


def build_hedge():
    return hedge(3.2, 1.6, 1.7)


def build_hedge_long():
    return hedge(6.0, 1.65, 1.65)


def build_hedge_tall():
    return hedge(6.0, 2.8, 1.7)


def build_hedge_block():
    return hedge(3.35, 2.85, 1.7)


def build_cattails():
    """A clump of cattails: bent blades and stems with brown seed heads, about 600 triangles."""
    rnd = random.Random(11)
    blade_mat, stem = mat("reed_leaf", (96, 128, 66), 0.9), mat("reed_stem", (120, 135, 79), 0.9)
    head = mat("reed_head", (108, 73, 42), 0.95)
    hx, hy, h = 0.8, 0.6, 2.0
    verts, faces = [], []

    def clamp(x, y, z):
        return (min(max(x, -hx), hx), min(max(y, -hy), hy), min(max(z, 0.0), h))

    for i in range(70):
        a, r = rnd.uniform(0, math.tau), math.sqrt(rnd.random())
        x, y = math.cos(a) * r * 0.45, math.sin(a) * r * 0.35
        lean, way, top = rnd.uniform(0.1, 0.55), rnd.uniform(0, math.tau), rnd.uniform(0.8, 1.75)
        side = (-math.sin(way) * 0.022, math.cos(way) * 0.022)
        base = len(verts)
        for step, width in enumerate((1.0, 0.85, 0.55, 0.05)):
            t = step / 3.0
            px, py, pz = x + math.cos(way) * lean * t * t, y + math.sin(way) * lean * t * t, top * (t - 0.18 * t * t) / 0.82
            verts.append(clamp(px - side[0] * width, py - side[1] * width, pz))
            verts.append(clamp(px + side[0] * width, py + side[1] * width, pz))
        faces.extend([base + 2 * s, base + 2 * s + 1, base + 2 * s + 3, base + 2 * s + 2] for s in range(3))
    _quads("blades", verts, faces, blade_mat)
    for i in range(11):
        a, r = i * math.tau * 0.382, math.sqrt((i + 0.5) / 11)
        x, y = math.cos(a) * r * 0.5, math.sin(a) * r * 0.35
        top = h if i == 0 else rnd.uniform(1.35, 1.9)
        for name, radius, z0, z1, m in (("stem", 0.009, 0.0, top, stem), ("head", 0.033, top - 0.36, top - 0.1, head)):
            bpy.ops.mesh.primitive_cylinder_add(vertices=5, radius=radius, depth=z1 - z0, location=(x, y, (z0 + z1) / 2))
            finish(bpy.context.object, m, smooth=False)
    return (2 * hx, h, 2 * hy)


def arrow_sign(w, h, point):
    """A framed yellow direction board; `point` -1 is an arrow to the reader's left, 1 to the right."""
    box("frame", (w, 0.05, h), (0, 0.006, h / 2), mat("sign_frame", (58, 48, 36), 0.7), h * 0.02)
    box("face", (w - h * 0.16, 0.01, h * 0.84), (0, -0.024, h / 2), mat("sign_face", (200, 160, 32), 0.75))
    length, tall, neck = min(w * 0.6, h * 2.4), h * 0.6, h * 0.14
    tip = point * length / 2
    head = tip - point * tall * 0.7
    outline = [(tip, 0.0), (head, tall / 2), (head, neck), (-tip, neck), (-tip, -neck), (head, -neck), (head, -tall / 2)]
    if point < 0:
        outline.reverse()
    _quads("arrow", [(x, -0.031, h / 2 + z) for x, z in outline], [list(range(len(outline)))],
           mat("sign_ink", (34, 28, 22), 0.8))
    bpy.context.view_layer.update()
    box_uv()
    return (w, h, 0.062)


def build_sign_arrow_left():
    return arrow_sign(1.81, 0.467, -1)


def build_sign_arrow_right():
    return arrow_sign(1.81, 0.467, 1)


def build_sign_arrow_left_small():
    return arrow_sign(0.91, 0.238, -1)


def build_sign_arrow_right_small():
    return arrow_sign(0.91, 0.238, 1)


def sandbags(w, h, d, path=None, ragged=0.0, seed=7):
    """Stacked burlap bags along `path` (plan points, glTF x and z; default a straight run), then fitted to the
    original's box w x h x d."""
    rnd = random.Random(seed)
    cloth = [mat("burlap", (147, 133, 105), 0.95), mat("burlap_dark", (133, 120, 93), 0.95)]
    path = path or [(-w / 2, 0.0), (w / 2, 0.0)]
    pts = [mathutils.Vector((x, -z)) for x, z in path]
    seg = [(a, b - a, (b - a).length) for a, b in zip(pts, pts[1:])]
    total = sum(n for _a, _v, n in seg)

    def at(s):
        for a, v, n in seg:
            if s <= n:
                break
            s -= n
        return a + v * min(s / n, 1.0), math.atan2(v.y, v.x)

    rows = max(int(round(h / 0.19)), 1)
    count = max(int(round(total / 0.48)), 1)
    long, high = total / count, h / rows
    deep = min(d, 0.55) if len(path) > 2 or d < 0.7 else d * 0.7
    below = set()  # half-bag positions laid in the row under this one
    for r in range(rows):
        half = r % 2 and count > 1
        laid = set()
        for i in range(count - 1 if half else count):
            k = 2 * i + (2 if half else 1)
            # a ragged wall loses bags from the top down: none may float
            under = [j for j in (k - 1, k + 1) if half or 2 <= j <= 2 * count - 2 or count == 1]
            if ragged and r > 0 and (any(j not in below for j in under if count > 1) or rnd.random() < ragged * r / rows):
                continue
            laid.add(k)
            p, turn = at((i + (1.0 if half else 0.5)) * long)
            bpy.ops.mesh.primitive_cube_add(size=1, location=(p.x, p.y, (r + 0.5) * high))
            o = bpy.context.object
            o.scale = (long * 1.04, deep * rnd.uniform(0.9, 1.0), high * 1.15)
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            bevel = o.modifiers.new("Bevel", "BEVEL")
            bevel.width, bevel.segments = min(high, long) * 0.42, 1
            bpy.ops.object.modifier_apply(modifier="Bevel")
            o.rotation_euler = (rnd.uniform(-0.04, 0.04), rnd.uniform(-0.04, 0.04), turn + rnd.uniform(-0.06, 0.06))
            finish(o, cloth[rnd.randrange(2)])
        below = laid
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    cos = [v.co for o in meshes for v in o.data.vertices]
    low = [min(c[k] for c in cos) for k in range(3)]
    size = [max(c[k] for c in cos) - low[k] for k in range(3)]
    for o in meshes:
        for v in o.data.vertices:
            for k, want in enumerate((w, d, h)):
                v.co[k] = (v.co[k] - low[k]) * want / size[k] - (want / 2 if k < 2 else 0.0)
    bpy.context.view_layer.update()
    box_uv()
    return (w, h, d)


def arc(points, centre_x, centre_z):
    """A path given in the original's map units (x out, y along), as glTF x and z about its box centre."""
    return [(-(-y * 0.01905 - centre_z), x * 0.01905 - centre_x) for x, y in points]


# The corner pieces are shallow C shapes, open toward the original's +x.
CORNER1 = [(28, -45), (8, -33), (-2, -12), (-2, 22), (7, 44), (28, 58)]
CORNER2 = [(14, -68), (-16, -66), (-38, -54), (-46, -34), (-46, 34), (-36, 56), (-12, 67), (14, 68)]

# id suffix: the original's box (width, height, depth in m) and how it is laid.
SANDBAGS = {
    "one": (0.479, 0.181, 0.331, {}),
    "line1": (2.772, 0.951, 0.555, {}),
    "line1tall": (2.745, 1.340, 0.537, {}),
    "line2": (3.385, 0.951, 0.539, {}),
    "line2tall": (3.360, 1.333, 0.526, {}),
    "corner1": (2.402, 0.956, 0.982, {"path": arc(CORNER1, 0.196, -0.1355)}),
    "corner1tall": (2.391, 1.301, 0.985, {"path": arc(CORNER1, 0.200, -0.146)}),
    "corner2": (3.019, 0.951, 1.535, {"path": arc(CORNER2, -0.364, -0.023)}),
    "corner2tall": (2.997, 1.290, 1.530, {"path": arc(CORNER2, -0.370, -0.022)}),
    "anzio": (3.688, 0.904, 1.073, {"ragged": 0.5}),
    "woods": (5.645, 1.014, 1.197, {}),
}


def bare_tree(seed, size, trunk_r, trunk_top, limbs, reach, lift):
    """A leafless winter tree: a trunk, `limbs` boughs from `trunk_top` down (lengths `reach` of the height, climbing `lift`
    of straight up), side branches and twigs, stretched to `size` (w, h, d) so it fills the original's box."""
    rnd = random.Random(seed)
    w, h, d = size
    verts, faces = [], []

    def tube(p0, p1, r0, r1, sides):
        axis = (p1 - p0).normalized()
        side = axis.orthogonal().normalized()
        other = axis.cross(side)
        base = len(verts)
        for p, r in ((p0, r0), (p1, r1)):
            for i in range(sides):
                a = math.tau * i / sides
                verts.append(p + side * (math.cos(a) * r) + other * (math.sin(a) * r))
        faces.extend([base + i, base + (i + 1) % sides, base + (i + 1) % sides + sides, base + i + sides] for i in range(sides))

    def limb(start, way, length, radius, level):
        p, points = start, [start]
        for _ in range(3):
            way = (way + mathutils.Vector((rnd.uniform(-0.22, 0.22), rnd.uniform(-0.22, 0.22), rnd.uniform(-0.05, 0.22)))).normalized()
            p = p + way * (length / 3)
            points.append(p)
        for i in range(3):
            tube(points[i], points[i + 1], radius * (1 - 0.27 * i), radius * (1 - 0.27 * (i + 1)), 5 if level == 0 else 3)
        if level == 2:
            return
        for k in range(5):
            t = 0.25 + 0.75 * (k + rnd.random() * 0.5) / 5
            i = min(int(t * 3), 2)
            out = mathutils.Matrix.Rotation(rnd.uniform(0.5, 1.0), 3, way.orthogonal()) @ way
            out = mathutils.Matrix.Rotation(k * 2.4 + rnd.random(), 3, way) @ out
            limb(points[i].lerp(points[i + 1], t * 3 - i), (out + mathutils.Vector((0, 0, lift * 0.5))).normalized(),
                 length * rnd.uniform(0.32, 0.52) * (1.15 - 0.5 * t), radius * 0.42, level + 1)

    crown = mathutils.Vector((0, 0, h * trunk_top))
    mid = mathutils.Vector((rnd.uniform(-0.3, 0.3) * trunk_r, rnd.uniform(-0.3, 0.3) * trunk_r, crown.z * 0.5))
    tube(mathutils.Vector((0, 0, 0)), mid, trunk_r, trunk_r * 0.8, 9)
    tube(mid, crown, trunk_r * 0.8, trunk_r * 0.6, 9)
    for i in range(limbs):
        t = i / limbs
        a = i * 2.4 + rnd.uniform(-0.3, 0.3)
        up = lift + (1 - lift) * t * 0.6
        out = mathutils.Vector((math.cos(a) * (1 - up), math.sin(a) * (1 - up), up)).normalized()
        limb(crown * (0.55 + 0.45 * t), out, h * reach * (1.0 - 0.4 * t), trunk_r * (0.5 - 0.25 * t), 0)
    limb(crown, mathutils.Vector((0, 0, 1)), h * (1 - trunk_top) * 0.9, trunk_r * 0.6, 0)
    lo = [min(v[i] for v in verts) for i in range(3)]
    hi = [max(v[i] for v in verts) for i in range(3)]
    # Blender X width, Y depth, Z height; the trunk's foot stays on the ground
    span, low = (w, d, h), (-w / 2, -d / 2, 0.0)
    fitted = [tuple(low[i] + (v[i] - lo[i]) * span[i] / (hi[i] - lo[i]) for i in range(3)) for v in verts]
    _quads("wood", fitted, faces, mat("bare_treeskin", (120, 110, 101), 0.95))  # not "bark": wood grain rings a trunk
    return size


def build_bare_tree_tall():
    return bare_tree(5, (5.84, 21.335, 5.326), 0.42, 0.62, 14, 0.3, 0.78)


def build_bare_tree_wide():
    return bare_tree(9, (24.645, 22.798, 22.043), 0.95, 0.32, 13, 0.52, 0.45)


def board_fence(length):
    """A trail fence: weathered upright boards of uneven height on two rails, posts behind."""
    rnd = random.Random(int(length * 100))
    h, d = 1.23, 0.25
    woods = [mat("fence_wood%d" % k, c, 0.95) for k, c in enumerate(((112, 100, 84), (97, 86, 72), (126, 114, 98)))]
    for z in (0.32, 0.88):
        box("rail", (length, 0.05, 0.10), (0, 0.0, z), woods[1])
    posts = max(int(round(length / 2.44)), 1)
    for i in range(posts + 1):
        box("post", (0.11, 0.11, 1.16), (-length / 2 + 0.055 + i * (length - 0.11) / posts, d / 2 - 0.055, 0.58), woods[1])
    count = int(round(length / 0.19))
    step = length / count
    for i in range(count):
        top = h if i == 0 else rnd.uniform(1.09, h)
        box("board", (step * rnd.uniform(0.80, 0.93), 0.028, top), (-length / 2 + step * (i + 0.5), -d / 2 + 0.05, top / 2),
            woods[rnd.randrange(3)])
    bpy.data.objects["board"].location.y = -d / 2 + 0.014
    return (length, h, d)


def concrete_pipe(length, across, wall=0.1):
    """An open length of concrete drain lying along X."""
    m = mat("pipe_concrete", (146, 142, 132), 0.95)
    dark = mat("pipe_inside", (96, 93, 86), 0.95)
    r, sides = across / 2, 28
    q = r * (1.0 - 2 * wall)
    ring = [(math.cos(i * math.tau / sides), math.sin(i * math.tau / sides)) for i in range(sides)]
    verts = [(x, c * k, r + s * k) for x, k in ((-length / 2, r), (length / 2, r), (length / 2, q), (-length / 2, q)) for c, s in ring]
    skin, bore = [], []
    for band in range(4):
        for i in range(sides):
            j, a, b = (i + 1) % sides, band * sides, (band + 1) % 4 * sides
            (bore if band == 2 else skin).append([a + i, b + i, b + j, a + j])
    for name, faces, material in (("pipe", skin, m), ("bore", bore, dark)):
        _quads(name, verts, faces, material)
    return (length, across, across)


def build_grass_tuft():
    """A wide patch of long grass, 104 triangles: maps place thousands."""
    rnd = random.Random(5)
    w, h, d = 3.66, 1.03, 3.34
    sets = [([], [], mat("grass_blade%d" % k, c, 0.95)) for k, c in enumerate(((94, 106, 52), (116, 124, 66)))]
    for i in range(52):
        a, r = i * math.tau * 0.382, math.sqrt((i + 0.5) / 52)
        x, y = math.cos(a) * r * (w / 2 - 0.25), math.sin(a) * r * (d / 2 - 0.25)
        way, lean, top, half = rnd.uniform(0, math.tau), rnd.uniform(0.05, 0.25), rnd.uniform(0.55, 1.0) * h, rnd.uniform(0.05, 0.09)
        turn = rnd.uniform(0, math.pi)
        sx, sy = math.cos(turn) * half, math.sin(turn) * half
        tx, ty = x + math.cos(way) * lean, y + math.sin(way) * lean
        verts, faces, _m = sets[i % 2]
        base = len(verts)
        verts += [(x - sx, y - sy, 0.0), (x + sx, y + sy, 0.0), (tx + sx * 0.15, ty + sy * 0.15, top), (tx - sx * 0.15, ty - sy * 0.15, top)]
        faces.append([base, base + 1, base + 2, base + 3])
    for verts, faces, m in sets:
        _quads("blades", verts, faces, m)
    return (w, h, d)


def forest_wall(length, depth, height, bend):
    """A strip of dense forest edge, trees in three rows rising to the back, along X. `bend` is how far its ends curve back
    (toward +Y). A dark core closes the gaps so no sky shows through below the crowns."""
    rnd = random.Random(int(length * 10 + bend * 100))
    half, thick = length / 2, max(depth - bend, 0.6)
    core = mat("forest_core", (34, 44, 24), 0.98)
    greens = [mat("forest_leaf%d" % k, c, 0.95) for k, c in enumerate(((58, 78, 36), (76, 98, 45), (97, 117, 58)))]
    trunk = mat("forest_trunk", (70, 60, 47), 0.95)
    leaf = [([], []) for _g in greens]
    bark = ([], [])
    low, high = (-half, -depth / 2, 0.0), (half, depth / 2, height)

    def put(p):
        return tuple(min(max(p[k], low[k]), high[k]) for k in range(3))

    def curve(x):
        return -depth / 2 + bend * (x / half) ** 2

    for row, share in enumerate((0.48, 0.80, 1.0)):
        back = thick * (0.15 + 0.35 * row)
        tall = height * share
        cuts = 12
        verts, faces = [], []
        for i in range(cuts + 1):
            x = -half + length * i / cuts
            y = curve(x) + back + thick * 0.12
            verts += [put((x, y, 0.0)), put((x, y, tall * rnd.uniform(0.70, 0.84)))]
            if i:
                faces.append([2 * i - 2, 2 * i, 2 * i + 1, 2 * i - 1])
        _quads("core%d" % row, verts, faces, core)
        trees = max(int(round(length / (3.2 + 0.5 * row))), 2)
        for t in range(trees):
            cx = -half + length * (t + 0.5 + rnd.uniform(-0.2, 0.2)) / trees
            top = tall if t == trees // 2 else tall * rnd.uniform(0.84, 1.0)
            wide = length / trees * 0.72
            foot = curve(cx) + back
            base = len(bark[0])
            bark[0].extend(put(p) for p in ((cx - 0.13, foot - 0.1, 0), (cx + 0.13, foot - 0.1, 0), (cx + 0.09, foot - 0.1, top * 0.6),
                                            (cx - 0.09, foot - 0.1, top * 0.6)))
            bark[1].append([base, base + 1, base + 2, base + 3])
            start = 0.12 * tall if row == 0 else height * (0.48, 0.80)[row - 1] * 0.55
            for i in range(int(44 * (top - start) / 6.0) + 12):
                # Crown: full through the middle, narrowing to the top; lighter leaves high and to the front.
                v = rnd.random()
                z = start + (top - start) * v
                reach = wide * math.sqrt(max(1.0 - v ** 2.4, 0.03))
                x = cx + rnd.uniform(-1, 1) * reach
                side = -1 if rnd.random() < 0.6 else 1
                y = curve(min(max(x, -half), half)) + back + side * rnd.uniform(0.05, 0.3) * thick
                size, turn = rnd.uniform(0.35, 0.75), rnd.uniform(0, math.tau)
                g = min(max(int(v * 2.2 + rnd.uniform(-0.6, 0.9)), 0), 2)
                verts, faces = leaf[g]
                base = len(verts)
                for c in range(5):
                    a = turn + c * math.tau / 5
                    k = size * rnd.uniform(0.6, 1.15)
                    verts.append(put((x + math.cos(a) * k, y + rnd.uniform(-0.25, 0.25), z + math.sin(a) * k * 0.8)))
                faces.append([base, base + 1, base + 2, base + 3, base + 4])
    for (verts, faces), m in zip(leaf, greens):
        _quads("crowns", verts, faces, m)
    _quads("trunks", bark[0], bark[1], trunk)
    return (length, height, depth)


def rod_z(a, b, r, m):
    """`rod` between two Blender points (Z up)."""
    return rod((a[0], a[2], -a[1]), (b[0], b[2], -b[1]), r, m)


def shipping_container(length, width=2.44, height=2.59):
    """Corrugated freight container, long axis Y, doors at the front."""
    steel = mat("container", (142, 62, 44), 0.65, 0.2)
    frame = mat("container_frame", (112, 48, 36), 0.6, 0.3)
    bar = mat("container_bar", (150, 150, 148), 0.4, 0.8)
    w, h, l, t = width, height, length, 0.10
    for x in (-1, 1):
        for y in (-1, 1):
            box("post", (t, t, h), (x * (w - t) / 2, y * (l - t) / 2, h / 2), frame)
        for z in (t / 2, h - t / 2):
            box("rail", (t, l, t), (x * (w - t) / 2, 0, z), frame)
    for y in (-1, 1):
        for z in (t / 2, h - t / 2):
            box("sill", (w, t, t), (0, y * (l - t) / 2, z), frame)
    box("floor", (w - t, l - t, 0.04), (0, 0, 0.12), frame)
    box("roof", (w - t, l - t, 0.03), (0, 0, h - 0.05), steel)

    def ribbed(name, at, along, up):
        """One corrugated sheet from `at` along a direction, folded as trapezoids."""
        n = max(2, int(along.length / 0.28))
        side = along.cross(up).normalized() * 0.035
        verts, faces = [], []
        for i in range(n):
            for f, out in ((0.0, 1), (0.35, 1), (0.5, -1), (0.85, -1)):
                p = at + along * ((i + f) / n) + side * out
                verts += [p, p + up]
        verts += [at + along + side, at + along + side + up]
        for i in range(len(verts) // 2 - 1):
            a = i * 2
            faces.append((a, a + 2, a + 3, a + 1))
        o = _quads(name, verts, faces, steel)
        steel.use_backface_culling = False
        return o

    V = mathutils.Vector
    up = V((0, 0, h - 2 * t))
    ribbed("left", V((-w / 2 + 0.05, -l / 2 + t, t)), V((0, l - 2 * t, 0)), up)
    ribbed("right", V((w / 2 - 0.05, -l / 2 + t, t)), V((0, l - 2 * t, 0)), up)
    ribbed("back", V((-w / 2 + t, l / 2 - 0.05, t)), V((w - 2 * t, 0, 0)), up)
    for x in (-1, 1):
        box("leaf", (w / 2 - t - 0.01, 0.05, h - 2 * t), (x * (w / 4 - t / 2), -l / 2 + 0.05, h / 2), steel, 0.01)
        for k in (0.18, 0.42):
            rod_z((x * w * k, -l / 2 - 0.0, 0.16), (x * w * k, -l / 2 - 0.0, h - 0.16), 0.018, bar)
        box("handle", (0.34, 0.03, 0.04), (x * w * 0.3, -l / 2 + 0.0, 1.05), bar)
    return (w, h, l)


def build_door_panel():
    """Flush interior door leaf with two raised panels and a knob each side."""
    wood = mat("door_wood", (126, 88, 58), 0.6)
    trim = mat("door_trim", (108, 74, 48), 0.6)
    knob = mat("knob", (176, 150, 92), 0.3, 0.9)
    box("leaf", (0.91, 0.036, 2.06), (0, 0, 1.03), wood, 0.004)
    for y in (-1, 1):
        for z, h in ((0.55, 0.72), (1.48, 0.86)):
            box("panel", (0.62, 0.008, h), (0, y * 0.021, z), trim, 0.003)
            box("inset", (0.52, 0.006, h - 0.1), (0, y * 0.025, z), wood, 0.002)
        sphere("knob", 0.028, (0.38, y * 0.055, 1.0), knob)
        rod_z((0.38, 0, 1.0), (0.38, y * 0.05, 1.0), 0.011, knob)
    return (0.91, 2.06, 0.16)


def build_door_metal():
    """Painted steel service door leaf with a push plate, handle and kick plate."""
    paint = mat("door_paint", (118, 126, 128), 0.5, 0.2)
    steel = mat("door_steel", (172, 174, 176), 0.35, 0.9)
    box("leaf", (0.91, 0.045, 2.06), (0, 0, 1.03), paint, 0.004)
    for y in (-1, 1):
        box("kick", (0.83, 0.004, 0.22), (0, y * 0.024, 0.14), steel)
        box("plate", (0.06, 0.006, 0.24), (0.38, y * 0.025, 1.02), steel)
        rod_z((0.38, y * 0.02, 1.05), (0.38, y * 0.07, 1.05), 0.01, steel)
        rod_z((0.39, y * 0.07, 1.05), (0.26, y * 0.07, 1.05), 0.01, steel)
    return (0.91, 2.06, 0.16)


def build_file_cabinet():
    body = mat("cabinet", (128, 134, 130), 0.5, 0.3)
    front = mat("cabinet_front", (140, 146, 142), 0.45, 0.3)
    steel = mat("cabinet_steel", (190, 190, 188), 0.3, 0.9)
    box("body", (0.46, 0.60, 1.32), (0, 0.01, 0.66), body, 0.006)
    for i in range(4):
        z = 0.20 + i * 0.315
        box("drawer", (0.42, 0.02, 0.29), (0, -0.30, z), front, 0.005)
        box("handle", (0.12, 0.02, 0.018), (0, -0.318, z + 0.04), steel, 0.004)
        box("label", (0.08, 0.006, 0.035), (0, -0.312, z + 0.095), steel)
    return (0.46, 1.32, 0.63)


def lockers(count):
    body = mat("locker", (92, 112, 122), 0.5, 0.3)
    door = mat("locker_door", (104, 126, 138), 0.45, 0.3)
    dark = mat("locker_dark", (40, 48, 54), 0.7)
    w = 0.38
    box("body", (w * count, 0.48, 1.98), (0, 0.01, 0.99), body, 0.004)
    for i in range(count):
        x = (i - (count - 1) / 2) * w
        box("door", (w - 0.03, 0.02, 1.86), (x, -0.24, 1.0), door, 0.004)
        for z in (1.62, 1.66, 1.70, 1.74, 0.24, 0.28, 0.32):
            box("vent", (0.18, 0.006, 0.014), (x, -0.25, z), dark)
        box("latch", (0.025, 0.02, 0.12), (x + 0.13, -0.255, 1.02), dark, 0.004)
    return (w * count, 1.98, 0.5)


def build_radiator():
    iron = mat("radiator", (206, 202, 190), 0.45, 0.1)
    for i in range(10):
        x = -0.425 + i * 0.0945
        for y in (-0.055, 0.055):
            box("column", (0.055, 0.05, 0.56), (x, y, 0.36), iron, 0.018)
        box("head", (0.07, 0.17, 0.07), (x, 0, 0.655), iron, 0.022)
        box("base", (0.07, 0.17, 0.07), (x, 0, 0.09), iron, 0.022)
    for x in (-0.425, 0.425):
        box("foot", (0.05, 0.15, 0.08), (x, 0, 0.04), iron, 0.01)
    for z in (0.09, 0.655):
        rod_z((-0.47, 0, z), (0.47, 0, z), 0.022, iron)
    return (0.96, 0.69, 0.18)


def _wheel(x, y, z, r, tyre, rim):
    bpy.ops.mesh.primitive_torus_add(major_segments=32, minor_segments=8, major_radius=r - 0.018, minor_radius=0.018,
                                     location=(x, y, z), rotation=(math.pi / 2, 0, 0))
    finish(bpy.context.object, tyre)
    rod_z((x, y - 0.04, z), (x, y + 0.04, z), 0.018, rim)
    for i in range(10):
        a = math.pi * 2 * i / 10
        rod_z((x, y, z), (x + math.cos(a) * (r - 0.02), y, z + math.sin(a) * (r - 0.02)), 0.0025, rim)


def build_bicycle():
    paint = mat("bike", (138, 34, 32), 0.35, 0.3)
    steel = mat("bike_steel", (178, 180, 182), 0.3, 0.9)
    black = mat("bike_black", (30, 30, 32), 0.8)
    back, front, r = (-0.46, 0, 0.32), (0.46, 0, 0.32), 0.32
    for hub in (back, front):
        _wheel(hub[0], 0, hub[2], r, black, steel)
    crank, seat, head = (-0.06, 0, 0.30), (-0.20, 0, 0.72), (0.30, 0, 0.74)
    for a, b in ((crank, seat), (seat, head), (crank, (0.32, 0, 0.66)), (back, crank), (back, seat)):
        rod_z(a, b, 0.014, paint)
    rod_z(front, head, 0.013, paint)
    rod_z(seat, (-0.23, 0, 0.82), 0.012, steel)
    rod_z(head, (0.27, 0, 0.88), 0.012, steel)
    rod_z((0.27, -0.2, 0.89), (0.27, 0.2, 0.89), 0.011, steel)
    for y in (-1, 1):
        rod_z((0.27, y * 0.2, 0.89), (0.16, y * 0.2, 0.88), 0.015, black)
        rod_z((-0.06, y * 0.04, 0.30), (-0.06 + y * 0.1, y * 0.06, 0.30 - y * 0.12), 0.008, steel)
        box("pedal", (0.09, 0.07, 0.02), (-0.06 + y * 0.1, y * 0.11, 0.30 - y * 0.12), black)
    box("saddle", (0.25, 0.13, 0.05), (-0.23, 0, 0.84), black, 0.02)
    c = cyl("chainring", 0.085, 0.006, (-0.06, -0.035, 0.30), steel)
    c.rotation_euler = (math.pi / 2, 0, 0)
    return (1.56, 0.9, 0.42)


def build_shopping_cart():
    wire = mat("cart_wire", (182, 184, 186), 0.3, 0.9)
    grip = mat("cart_grip", (176, 40, 36), 0.6)
    black = mat("cart_black", (34, 34, 36), 0.8)
    # basket corners: narrower and shallower at the front (-Y), as they nest
    lo = [(-0.20, -0.42, 0.50), (0.20, -0.42, 0.50), (0.25, 0.36, 0.42), (-0.25, 0.36, 0.42)]
    hi = [(-0.24, -0.48, 0.82), (0.24, -0.48, 0.82), (0.29, 0.40, 0.92), (-0.29, 0.40, 0.92)]
    V = mathutils.Vector
    lo, hi = [V(v) for v in lo], [V(v) for v in hi]
    for i in range(4):
        j = (i + 1) % 4
        rod_z(lo[i], hi[i], 0.007, wire)
        rod_z(hi[i], hi[j], 0.008, wire)
        for k in range(4):
            rod_z(lo[i].lerp(hi[i], k / 4), lo[j].lerp(hi[j], k / 4), 0.003, wire)
        n = 8 if i % 2 == 0 else 14
        for k in range(1, n):
            rod_z(lo[i].lerp(lo[j], k / n), hi[i].lerp(hi[j], k / n), 0.0025, wire)
    for k in range(1, 10):
        rod_z(lo[0].lerp(lo[1], k / 10), lo[3].lerp(lo[2], k / 10), 0.0025, wire)
    for x in (-1, 1):
        rod_z((x * 0.27, 0.40, 0.90), (x * 0.27, 0.50, 0.97), 0.011, wire)
        rod_z((x * 0.25, 0.36, 0.42), (x * 0.25, 0.38, 0.14), 0.012, wire)
        rod_z((x * 0.25, 0.38, 0.14), (x * 0.18, -0.42, 0.14), 0.012, wire)
        rod_z((x * 0.18, -0.42, 0.14), (x * 0.20, -0.30, 0.49), 0.010, wire)
        for y, w in ((0.38, 0.25), (-0.40, 0.18)):
            c = cyl("caster", 0.055, 0.028, (x * w, y, 0.055), black, verts=20)
            c.rotation_euler = (0, math.pi / 2, 0)
            box("fork", (0.04, 0.03, 0.07), (x * w, y, 0.115), wire)
    rod_z((-0.29, 0.50, 0.97), (0.29, 0.50, 0.97), 0.016, grip)
    return (0.6, 0.98, 1.02)


def build_fridge():
    white = mat("fridge", (222, 220, 210), 0.35)
    seal = mat("fridge_seal", (90, 92, 92), 0.8)
    steel = mat("fridge_steel", (190, 192, 194), 0.25, 0.9)
    box("body", (0.62, 0.56, 1.42), (0, 0.03, 0.74), white, 0.02)
    box("seal", (0.60, 0.02, 1.38), (0, -0.255, 0.74), seal)
    box("door", (0.62, 0.06, 0.94), (0, -0.295, 0.51), white, 0.02)
    box("freezer", (0.62, 0.06, 0.45), (0, -0.295, 1.225), white, 0.02)
    for z, h in ((0.76, 0.26), (1.12, 0.16)):
        box("handle", (0.025, 0.035, h), (0.25, -0.34, z), steel, 0.008)
    box("plinth", (0.56, 0.5, 0.04), (0, 0.02, 0.02), seal)
    return (0.62, 1.45, 0.66)


def _drinks_uv(o):
    """The part's place on drinks_sheet's sheet: faces toward the front read the front half, all others the side half."""
    layer = o.data.uv_layers.active or o.data.uv_layers.new()
    for p in o.data.polygons:
        axis = max(range(3), key=lambda k: abs(p.normal[k]))
        for i in p.loop_indices:
            x, y, z = o.matrix_world @ o.data.vertices[o.data.loops[i].vertex_index].co
            if axis == 1 and p.normal[1] < 0:
                uv = ((x + 0.46) / 0.92 * 0.5, z / 1.82)
            elif axis == 2:  # the lid and the undersides: a plain stretch of the side's paint
                uv = (0.62 + 0.2 * (x + 0.46), 0.70 + 0.2 * (y + 0.36))
            else:
                across = y + 0.36 if axis == 0 else (0.46 + x) * 0.8
                uv = (0.5 + min(max(across / 0.76, 0.004), 1.0) * 0.4131, z / 1.82)
            layer.data[i].uv = uv


def build_drinks_machine():
    """A painted front with a back-lit panel, cans, a pay plate and a delivery bay (drinks_sheet), and relief where the parts stand proud."""
    import drinks_sheet as ds
    path = os.path.join(bpy.app.tempdir, "fxdrinksmachine.jpg")
    ds.draw().save(path, quality=90)
    image = bpy.data.images.load(path)
    image.pack()

    def sheet(name, rough, metal=0.0, lit=0.0):
        m = mat(name, (255, 255, 255), rough, metal)
        bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        tex = m.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        m.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if lit:
            m.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = lit
        return m

    def at(px, y0, y1):
        """The box over a sheet rectangle, from depth y0 back to y1: its size and centre."""
        l, t, r, b = px
        x0, x1 = (l / ds.FRONT - 0.5) * 0.92, (r / ds.FRONT - 0.5) * 0.92
        z0, z1 = (1 - b / ds.SIZE) * 1.82, (1 - t / ds.SIZE) * 1.82
        return (x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)

    paint, panel = sheet("machine_paint", 0.42), sheet("machine_lit", 0.2, lit=0.7)
    parts = [box("body", (0.92, 0.74, 1.78), (0, 0.02, 0.93), paint, 0.018)]
    parts.append(box("plinth", (0.86, 0.68, 0.05), (0, 0.02, 0.025), paint))
    front = -0.35
    parts.append(box("window", *at(ds.LIT, front - 0.004, front + 0.01), panel))
    l, t, r, b = ds.LIT
    bl, bt, br, bb = ds.BAY
    for i, px in enumerate(((l - 9, t - 9, r + 9, t), (l - 9, b, r + 9, b + 9), (l - 9, t, l, b), (r, t, r + 9, b),
                            (bl - 4, bt - 4, br + 4, bt + 7), (bl - 4, bb - 7, br + 4, bb + 4), (bl - 4, bt + 7, bl + 7, bb - 7),
                            (br - 7, bt + 7, br + 4, bb - 7))):
        parts.append(box("bezel%d" % i, *at(px, front - 0.018, front + 0.01), paint, 0.003))
    parts.append(box("pay", *at(ds.PAY, front - 0.014, front + 0.01), paint, 0.004))
    for o in parts:
        _drinks_uv(o)
    return (0.92, 1.82, 0.76)


def build_storage_tank():
    """Upright riveted tank with bands, a ladder and a top hatch."""
    rust = mat("tank", (132, 92, 66), 0.75, 0.3)
    band = mat("tank_band", (100, 66, 48), 0.7, 0.4)
    cyl("shell", 1.0, 3.6, (0, 0, 1.95), rust, verts=40)
    cyl("dome", 1.0, 0.25, (0, 0, 3.875), rust, r2=0.35, verts=40)
    cyl("hatch", 0.3, 0.12, (0, 0, 4.05), band)
    for z in (0.2, 1.35, 2.5, 3.7):
        cyl("band", 1.025, 0.07, (0, 0, z), band, verts=40)
    cyl("foot", 1.06, 0.15, (0, 0, 0.075), band, verts=40)
    for x in (-0.2, 0.2):
        rod_z((x, -1.12, 0.05), (x, -1.12, 3.95), 0.02, band)
    for i in range(13):
        rod_z((-0.2, -1.12, 0.3 + i * 0.29), (0.2, -1.12, 0.3 + i * 0.29), 0.013, band)
    return (2.12, 4.11, 2.2)


def build_bottle():
    glass = mat("bottle", (62, 92, 52), 0.12)
    label = mat("bottle_label", (214, 204, 176), 0.8)
    cyl("body", 0.035, 0.18, (0, 0, 0.09), glass)
    cyl("shoulder", 0.035, 0.05, (0, 0, 0.205), glass, r2=0.014)
    cyl("neck", 0.014, 0.07, (0, 0, 0.265), glass, r2=0.013)
    cyl("lip", 0.016, 0.012, (0, 0, 0.294), glass)
    cyl("label", 0.0357, 0.08, (0, 0, 0.10), label)
    return (0.071, 0.30, 0.071)


def build_wall_aircon():
    case = mat("aircon", (228, 228, 222), 0.4)
    dark = mat("aircon_dark", (70, 74, 78), 0.7)
    box("case", (1.0, 0.24, 0.34), (0, 0, 0.17), case, 0.025)
    box("outlet", (0.86, 0.02, 0.06), (0, -0.118, 0.055), dark)
    for i in range(6):
        box("grille", (0.86, 0.008, 0.008), (0, -0.122, 0.15 + i * 0.026), dark)
    return (1.0, 0.34, 0.25)


def build_bookcase():
    """Low library shelving, 2.82 m long and stocked from both sides: a thin board down the middle, so either face reads right against a wall."""
    wood, edge = mat("case_wood", (120, 82, 50), 0.55), mat("case_edge_wood", (98, 64, 38), 0.55)
    w, d, h, t = 2.82, 0.305, 1.295, 0.03
    box("top", (w, d, t), (0, 0, h - t / 2), edge, 0.004)
    box("plinth", (w - 0.04, d - 0.04, 0.07), (0, 0, 0.035), edge)
    box("back", (w - 2 * t, 0.012, h - 0.1), (0, 0, 0.07 + (h - 0.1) / 2), wood)
    xs = [-w / 2 + t / 2 + i * (w - t) / 3 for i in range(4)]
    for x in xs:
        box("side", (t, d, h - 0.07 - t), (x, 0, 0.07 + (h - 0.07 - t) / 2), wood)
    shelves = [0.085, 0.485, 0.885]
    for z in shelves:
        box("shelf", (w - 2 * t, d - 0.01, 0.024), (0, 0, z), wood)
    covers = [mat("book_%d" % i, c, 0.8) for i, c in enumerate(((112, 44, 38), (46, 62, 92), (58, 80, 54), (168, 146, 104), (72, 52, 44), (150, 146, 138)))]
    paper = mat("book_paper", (222, 214, 192), 0.95)
    rnd = random.Random(5)
    for side in (-1, 1):
        for bay in range(3):
            for z in shelves:
                x, end = xs[bay] + t / 2 + 0.01, xs[bay + 1] - t / 2 - rnd.uniform(0.02, 0.3)
                while x < end - 0.06:
                    # a run of one set: the same cover and height
                    n, bw, bh, cover = rnd.randint(1, 4), rnd.uniform(0.03, 0.055), rnd.uniform(0.21, 0.33), rnd.choice(covers)
                    for _ in range(n):
                        if x + bw > end:
                            break
                        y = side * (0.073 + rnd.uniform(-0.006, 0.006))
                        box("book", (bw - 0.004, 0.115, bh), (x + bw / 2, y, z + 0.012 + bh / 2), cover)
                        box("leaves", (bw - 0.014, 0.105, 0.004), (x + bw / 2, y - side * 0.002, z + 0.012 + bh), paper)
                        x += bw
    return (w, h, d)


def build_meeting_table():
    """Boat-shaped conference table on two slab legs with a cable box down the middle."""
    top, leg = mat("table_wood", (112, 70, 42), 0.35), mat("table_leg_wood", (70, 46, 32), 0.5)
    dark = mat("table_inlay", (38, 38, 42), 0.5)
    length, width, h, t = 5.82, 2.46, 0.572, 0.055
    ring = []
    for i in range(64):
        a = math.tau * i / 64
        c, s = math.cos(a), math.sin(a)
        # a superellipse: long bowed sides and rounded ends
        ring.append((math.copysign(abs(c) ** 0.45, c) * length / 2, math.copysign(abs(s) ** 0.7, s) * width / 2))
    for name, k, z0, z1, m in (("top", 1.0, h - t, h, top), ("under", 0.96, h - t - 0.05, h - t, leg)):
        n = len(ring)
        verts = [(x * k, y * k, z) for z in (z0, z1) for x, y in ring]
        faces = [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)] + [list(range(n))[::-1], list(range(n, 2 * n))]
        _quads(name, verts, faces, m)
    for x in (-1.75, 1.75):
        box("leg", (0.16, 1.45, h - t - 0.05), (x, 0, (h - t - 0.05) / 2), leg, 0.01)
        box("foot", (0.34, 1.6, 0.05), (x, 0, 0.025), leg, 0.01)
    box("beam", (3.4, 0.08, 0.22), (0, 0, 0.32), leg)
    box("inlay", (2.6, 0.22, 0.006), (0, 0, h + 0.001), dark)
    return (length, h + 0.004, width)


def pipe_run(length):
    """One big flanged main and a small line beside it on shared brackets (0.95 high, 0.74 deep), along X."""
    main, small = mat("pipe_main", (112, 110, 104), 0.6, 0.3), mat("pipe_small", (134, 92, 66), 0.65, 0.3)
    iron = mat("pipe_bracket", (72, 72, 74), 0.6, 0.5)
    r, zc = 0.31, 0.37
    half = length / 2

    def along(r_, x0, x1, y, z, m):
        cyl("run", r_, x1 - x0, ((x0 + x1) / 2, y, z), m, verts=24).rotation_euler = (0, math.pi / 2, 0)

    along(r, -half, half, 0, zc, main)
    joints = max(1, round(length / 2.44))
    for i in range(joints + 1):
        x = -half + length * i / joints
        x = min(max(x, -half + 0.04), half - 0.04)
        along(0.37, x - 0.04, x + 0.04, 0, zc, main)
    along(0.075, -half, half, 0.12, 0.87, small)
    for i in range(joints):
        x = -half + length * (i + 0.5) / joints
        along(0.335, x - 0.03, x + 0.03, 0, zc, iron)
        box("post", (0.05, 0.05, 0.2), (x, 0.12, 0.74), iron)
        along(0.09, x - 0.03, x + 0.03, 0.12, 0.87, iron)
    return (length, 0.96, 0.74)


def chain_link(lo, hi, z0, z1, wire):
    """Diamond wire mesh in the plane x = 0, from y `lo` to `hi` and `z0` to `z1`."""
    step = 0.104
    verts, faces = [], []
    for way in (1, -1):
        c = -(z1 - z0)
        while c < hi - lo:
            # y - lo = c + (z - z0), clipped to the panel; mirrored for the other set of wires
            a, b = max(0.0, c), min(hi - lo, c + z1 - z0)
            if b - a > 0.02:
                p, q = (a, z0 + a - c), (b, z0 + b - c)
                (ya, za), (yb, zb) = ((lo + p[0], p[1]), (lo + q[0], q[1])) if way > 0 else ((hi - p[0], p[1]), (hi - q[0], q[1]))
                s = 0.0032
                for off in ((s, 0, 0), (0, s, s * -way)):
                    n = len(verts)
                    verts += [(-off[0], ya - off[1], za - off[2]), (off[0], ya + off[1], za + off[2]),
                              (off[0], yb + off[1], zb + off[2]), (-off[0], yb - off[1], zb - off[2])]
                    faces.append([n, n + 1, n + 2, n + 3])
            c += step
    _quads("mesh", verts, faces, wire)


def barb_fence(length):
    """Chain-link panel along Y between two posts, with barbed wire on arms to both sides (2.91 high, 0.5 over the arms)."""
    post, wire = mat("fence_post", (120, 124, 124), 0.5, 0.6), mat("fence_wire", (150, 154, 154), 0.5, 0.6)
    top, half = 2.45, length / 2
    for y in (-half + 0.03, half - 0.03):
        rod_z((0, y, 0), (0, y, top), 0.03, post)
        for x in (-1, 1):
            rod_z((0, y, top - 0.02), (x * 0.24, y, 2.9), 0.014, post)
    for z in (0.08, top - 0.03):
        rod_z((0, -half, z), (0, half, z), 0.018, post)
    for k in (0.35, 0.65, 0.95):
        for x in (-1, 1):
            a = (x * 0.24 * k, top + 0.45 * k)
            rod_z((a[0], -half, a[1]), (a[0], half, a[1]), 0.005, wire)
            for i in range(max(2, round(length / 0.155))):
                y = -half + 0.08 + i * 0.155
                if y < half - 0.02:
                    rod_z((a[0] - 0.018, y - 0.012, a[1] - 0.018), (a[0] + 0.018, y + 0.012, a[1] + 0.018), 0.003, wire)
    chain_link(-half + 0.05, half - 0.05, 0.08, top - 0.03, wire)
    return (0.51, 2.91, length)


def cage_panel(length, height, posts=True):
    """Indoor chain-link panel along Y in a pipe frame. Without posts it is a slice of a longer one, to stand in a row."""
    post, wire = mat("fence_post", (120, 124, 124), 0.5, 0.6), mat("fence_wire", (150, 154, 154), 0.5, 0.6)
    half, r = length / 2, 0.045
    for z in (r, height - r):
        cyl("rail", r, length, (0, 0, z), post, verts=12).rotation_euler = (math.pi / 2, 0, 0)
    if posts:
        for y in (-half + r, half - r):
            cyl("post", r, height, (0, y, height / 2), post, verts=12)
    inset = 0.08 if posts else 0.0
    chain_link(-half + inset, half - inset, 0.08, height - 0.08, wire)
    return (2 * r, height, length)


def tall_board_fence(boards):
    """A yard fence of upright boards 0.153 wide on three rails (2.6 high, 0.085 deep), along X; two boards make a slice of one."""
    rnd = random.Random(boards)
    woods = [mat("fence_wood%d" % k, c, 0.95) for k, c in enumerate(((124, 100, 74), (108, 86, 62), (136, 112, 84)))]
    length = boards * 0.153
    for z in (0.4, 1.3, 2.2):
        box("rail", (length, 0.05, 0.10), (0, 0.0175, z), woods[1])
    for i in range(boards):
        top = 2.6 if i == 0 else rnd.uniform(2.54, 2.6)
        box("board", (0.145, 0.035, top), (-length / 2 + 0.153 * (i + 0.5), -0.025, top / 2), woods[i % 3])
    return (length, 2.6, 0.085)


def build_light_mast():
    """A 14.6 m yard mast with a ring of floodlights at the top."""
    steel, dark, lens = mat("mast_steel", (132, 136, 136), 0.5, 0.6), mat("mast_lamp", (62, 64, 66), 0.5, 0.4), mat("mast_lens", (236, 232, 214), 0.2)
    box("foot", (0.55, 0.55, 0.06), (0, 0, 0.03), steel)
    cyl("mast", 0.16, 14.0, (0, 0, 7.0), steel, r2=0.09, verts=16)
    for x in (-1, 1):
        box("arm", (0.06, 1.3, 0.06), (x * 0.3, 0, 14.05), steel)
    for y in (-0.55, 0.0, 0.55):
        box("bar", (0.75, 0.06, 0.06), (0, y, 14.05), steel)
        for x in (-1, 1):
            box("lamp", (0.26, 0.42, 0.5), (x * 0.5, y * 1.08, 14.36), dark, 0.02)
            box("lens", (0.02, 0.36, 0.42), (x * 0.64, y * 1.08, 14.36), lens)
            box("hood", (0.12, 0.42, 0.03), (x * 0.6, y * 1.08, 14.62), dark)
    return (1.33, 14.64, 1.63)


def grave_cross(height, across, deep):
    """A stone cross on a stepped plinth; the arms run along X."""
    stone, dark = mat("cross_stone", (138, 136, 128), 0.95), mat("cross_plinth", (118, 116, 108), 0.95)
    w = across * 0.27
    box("step", (across * 0.98, deep, height * 0.08), (0, 0, height * 0.04), dark, 0.02)
    box("step", (across * 0.74, deep * 0.74, height * 0.09), (0, 0, height * 0.125), dark, 0.02)
    box("shaft", (w, w * 0.8, height * 0.83), (0, 0, height * 0.585), stone, 0.02)
    box("arms", (across, w * 0.8, w), (0, 0, height * 0.77), stone, 0.02)
    return (across, height, deep)


def build_roof_antenna():
    """A roof aerial: a mast on crossed feet with two yagis at right angles."""
    alu, dark = mat("aerial_alu", (158, 160, 160), 0.45, 0.7), mat("aerial_mast", (96, 98, 98), 0.6, 0.5)
    for d in ((0.55, 0, 0), (0, 0.55, 0)):
        rod_z((-d[0], -d[1], 0.03), (d[0], d[1], 0.03), 0.025, dark)
        for s in (-1, 1):
            rod_z((s * d[0], s * d[1], 0.03), (0, 0, 0.75), 0.012, dark)
    rod_z((0, 0, 0), (0, 0, 2.66), 0.025, dark)
    for z, along in ((2.5, 0), (1.95, 1)):
        def at(u, v):
            return (u, v, z) if along == 0 else (v, u, z)
        rod_z(at(-0.94, 0), at(0.94, 0), 0.014, alu)
        for i in range(9):
            u, half = -0.9 + i * 0.225, 0.46 - i * 0.03
            rod_z(at(u, -half), at(u, half), 0.007, alu)
    return (1.88, 2.66, 1.88)


def build_electrical_box():
    """A wall switch cabinet with a meter box over it and the conduits running up from both (3.94 high)."""
    grey, dark, pipe = mat("ebox_grey", (134, 138, 132), 0.55, 0.3), mat("ebox_trim", (74, 78, 76), 0.6, 0.3), mat("ebox_pipe", (150, 152, 150), 0.45, 0.6)
    warn = mat("ebox_sign", (222, 184, 44), 0.6)
    box("cabinet", (1.16, 0.19, 1.45), (0, 0.01, 0.725), grey, 0.01)
    for x in (-1, 1):
        box("door", (0.54, 0.02, 1.33), (x * 0.285, -0.09, 0.725), grey, 0.006)
        box("handle", (0.03, 0.02, 0.16), (x * 0.05, -0.095, 0.75), dark)
    box("sign", (0.16, 0.004, 0.14), (0.285, -0.102, 1.1), warn)
    box("meter", (0.5, 0.16, 0.62), (-0.24, 0.02, 1.95), grey, 0.01)
    box("glass", (0.24, 0.01, 0.2), (-0.24, -0.063, 2.05), dark)
    for x, z in ((-0.38, 2.25), (-0.24, 2.25), (-0.10, 2.25), (0.25, 1.44), (0.42, 1.44)):
        rod_z((x, 0.05, z), (x, 0.05, 3.94), 0.035, pipe)
    for z in (2.7, 3.5):
        box("strap", (0.95, 0.03, 0.04), (0.02, 0.085, z), dark)
    return (1.17, 3.94, 0.21)


BUILDERS = {
    "fxsignarrowl": build_sign_arrow_left, "fxsignarrowr": build_sign_arrow_right,
    "fxsignarrowlsm": build_sign_arrow_left_small, "fxsignarrowrsm": build_sign_arrow_right_small,
    "fxurinal": build_urinal,
    "fxdrinkfountain": build_drinking_fountain,
    "fxcooler": build_water_cooler, "fxtowelrack": build_towel_rack, "fxshowertray": build_shower_tray,
    "fxadpanel": build_poster_board, "fxplaque": build_address_sign, "fxfountain": build_fountain,
    "fxplushdoll": build_doll,
    "fxfluorotray": build_fluorescent_tray, "fxfloorlight": build_floor_light, "fxfloorlightbig": build_floor_light_big,
    "fxdomelight": build_dome_light, "fxwallbar": build_wall_bar_white, "fxwallbarsteel": build_wall_bar_steel,
    "fxtubestrip": build_tube_strip, "fxuplighter": build_uplighter, "fxbracketarm": build_bracket_arm, "fxspotcan": build_spot_can,
    "fxhedge": build_hedge, "fxhedgelong": build_hedge_long, "fxhedgetall": build_hedge_tall,
    "fxhedgeblock": build_hedge_block, "fxcattails": build_cattails,
    "fxbaretreetall": build_bare_tree_tall, "fxbaretreewide": build_bare_tree_wide,
}


BUILDERS.update({"fxsandbag%s" % k: (lambda v=v: sandbags(*v[:3], **v[3])) for k, v in SANDBAGS.items()})

BUILDERS.update({
    "fxgrasstuft": build_grass_tuft,
    "fxboardfence": lambda: board_fence(2.58), "fxboardfencemid": lambda: board_fence(4.88),
    "fxboardfencelong": lambda: board_fence(9.85),
    "fxconcretepipe": lambda: concrete_pipe(2.14, 1.65), "fxconcretepipethin": lambda: concrete_pipe(2.56, 1.30),
    "fxconcretepipewide": lambda: concrete_pipe(2.56, 2.50),
    "fxforestwallflat": lambda: forest_wall(19.51, 0.9, 15.85, 0.0),
    "fxforestwalllong": lambda: forest_wall(19.51, 3.33, 15.85, 2.43),
    "fxforestwallshort": lambda: forest_wall(9.75, 3.33, 15.85, 2.43),
    "fxforestwallbend": lambda: forest_wall(19.51, 10.65, 15.85, 9.76),
    "fxforestwallbendshort": lambda: forest_wall(9.75, 10.8, 17.3, 9.76),
})


BUILDERS.update({
    "fxcontainer": lambda: shipping_container(6.06), "fxcontainershort": lambda: shipping_container(4.4),
    "fxcontainerlong": lambda: shipping_container(7.4),
    "fxdoorpanel": build_door_panel, "fxdoormetal": build_door_metal, "fxfilecabinet": build_file_cabinet,
    "fxlocker": lambda: lockers(1), "fxlockerbank": lambda: lockers(4), "fxradiator": build_radiator,
    "fxbicycle": build_bicycle, "fxshoppingcart": build_shopping_cart, "fxfridge": build_fridge,
    "fxdrinksmachine": build_drinks_machine, "fxstoragetank": build_storage_tank, "fxbottle": build_bottle,
    "fxwallaircon": build_wall_aircon,
    "fxbookcase": build_bookcase, "fxmeetingtable": build_meeting_table,
    "fxpiperunshort": lambda: pipe_run(2.44), "fxpiperun": lambda: pipe_run(4.89), "fxpiperunlong": lambda: pipe_run(9.78),
    "fxbarbfence": lambda: barb_fence(0.62), "fxbarbfencewide": lambda: barb_fence(1.24),
    "fxcagepanel": lambda: cage_panel(2.46, 2.3), "fxcagepanelmid": lambda: cage_panel(1.25, 2.4),
    "fxcagepanelslim": lambda: cage_panel(0.637, 2.4), "fxcageslice": lambda: cage_panel(0.312, 2.4, False),
    "fxyardfence": lambda: tall_board_fence(16), "fxyardfenceslice": lambda: tall_board_fence(2),
    "fxlightmast": build_light_mast, "fxgravecross": lambda: grave_cross(3.05, 0.95, 0.76),
    "fxgravecrossslim": lambda: grave_cross(2.23, 0.71, 0.71), "fxroofantenna": build_roof_antenna,
    "fxelectricalbox": build_electrical_box,
})


def _tube(verts, faces, p0, p1, r0, r1, sides):
    axis = (p1 - p0).normalized()
    side = axis.orthogonal().normalized()
    other = axis.cross(side)
    base = len(verts)
    for p, r in ((p0, r0), (p1, r1)):
        for i in range(sides):
            a = math.tau * i / sides
            verts.append(p + side * (math.cos(a) * r) + other * (math.sin(a) * r))
    faces.extend([base + i, base + (i + 1) % sides, base + (i + 1) % sides + sides, base + i + sides] for i in range(sides))


def _fit_foot(groups, size, trunk):
    """The vertex groups stretched to `size` (w, h, d) around their own middle, the foot on the ground; `trunk` groups
    set no width."""
    w, h, d = size
    crown = [v for i, g in enumerate(groups) if i not in trunk for v in g]
    every = [v for g in groups for v in g]
    lo = [min(v[0] for v in crown), min(v[1] for v in crown), min(v[2] for v in every)]
    hi = [max(v[0] for v in crown), max(v[1] for v in crown), max(v[2] for v in every)]
    span, low = (w, d, h), (-w / 2, -d / 2, 0.0)
    return [[tuple(low[i] + (v[i] - lo[i]) * span[i] / (hi[i] - lo[i]) for i in range(3)) for v in g] for g in groups]


def conifers(seed, size, trees, whorls=13, bare=0.16):
    """Pines at `trees` ((x, y, height share, width share), ...): a trunk and whorls of drooping fronds, each a spine with
    toothed sides. About 1300 triangles a tree; a map places hundreds and a scanned pine was 30k and more."""
    rnd = random.Random(seed)
    w, h, d = size
    wood, wood_f, green, green_f = [], [], ([], [], []), ([], [], [])
    for tx, ty, tall, wide in trees:
        top, reach = h * tall, min(w, d) / 2 * wide
        foot = mathutils.Vector((tx, ty, 0))
        _tube(wood, wood_f, foot, foot + mathutils.Vector((0, 0, top * 0.93)), 0.018 * top + 0.03, 0.02, 6)
        for k in range(whorls):
            t = k / (whorls - 1)
            z = top * (bare + (0.97 - bare) * t)
            length = reach * (1.0 - t) ** 0.8 * rnd.uniform(0.88, 1.0) + 0.05 * reach
            n = 7 if t < 0.75 else 5
            for i in range(n):
                a = (i + 0.5 * (k % 2)) * math.tau / n + rnd.uniform(-0.15, 0.15)
                out = mathutils.Vector((math.cos(a), math.sin(a), 0))
                side = mathutils.Vector((-out.y, out.x, 0))
                ln, droop = length * rnd.uniform(0.82, 1.0), rnd.uniform(0.25, 0.45)
                g = rnd.randrange(3)
                vs, fs = green[g], green_f[g]

                def at(u):
                    return foot + out * (ln * u) + mathutils.Vector((0, 0, z + ln * (0.22 * u - droop * 1.6 * u * u)))

                half = ln * 0.30
                for q in range(4):
                    u0, u1 = q / 4, (q + 1) / 4
                    p0, p1 = at(u0), at(u1)
                    spread = half * (1.0 - 0.68 * u0) * rnd.uniform(0.85, 1.15)
                    for sign in (-1, 1):
                        tip = at(min(u0 + 0.36, 1.0)) + side * (sign * spread) - mathutils.Vector((0, 0, spread * 0.45))
                        b = len(vs)
                        vs.extend([p0, p1, tip])
                        fs.append([b, b + 1, b + 2] if sign < 0 else [b + 1, b, b + 2])
    groups = _fit_foot([wood] + list(green), size, {0})
    _quads("wood", groups[0], wood_f, mat("bare_treeskin", (104, 86, 70), 0.95))
    for i, c in enumerate(((58, 82, 52), (69, 96, 58), (81, 107, 65))):
        _quads("needles%d" % i, groups[i + 1], green_f[i], mat("pine_leaf%d" % i, c, 0.95))
    return size


def leaf_tree(seed, size, trunk_r, clumps, leaves, leaf, low=0.32):
    """A broadleaf tree: a trunk, a limb to each clump of the crown, and each clump a dark lump inside a shell of loose
    leaf sprays. `leaves` sprays in all, `leaf` their radius in metres."""
    rnd = random.Random(seed)
    w, h, d = size
    wood, wood_f = [], []
    core, core_f, green, green_f = [], [], ([], [], []), ([], [], [])
    fork = mathutils.Vector((0, 0, h * low))
    _tube(wood, wood_f, mathutils.Vector((0, 0, 0)), fork, trunk_r, trunk_r * 0.7, 9)
    lumps = []
    for i in range(clumps):
        t = (i + 0.5) / clumps
        a = i * 2.4 + rnd.uniform(-0.3, 0.3)
        ring = math.sin(math.acos(min(max(1.15 * t - 0.25, -1), 1)))
        r = rnd.uniform(0.17, 0.24) * (1.12 - 0.3 * t)
        c = mathutils.Vector((math.cos(a) * w * 0.32 * ring, math.sin(a) * d * 0.32 * ring, h * (low + 0.13 + (0.86 - low - 0.13) * t)))
        lumps.append((c, mathutils.Vector((w * r, d * r, h * (1 - low) * r * 1.05))))
    lumps.append((mathutils.Vector((0, 0, h * (0.5 + low / 2))), mathutils.Vector((w * 0.27, d * 0.27, h * (1 - low) * 0.3))))
    for c, r in lumps:
        _tube(wood, wood_f, fork * rnd.uniform(0.85, 1.0), c, trunk_r * 0.42, trunk_r * 0.12, 5)
        base = len(core)
        rings, seg = 4, 8
        for j in range(rings + 1):
            p = math.pi * j / rings
            for k in range(seg):
                a = math.tau * k / seg
                bump = rnd.uniform(0.66, 0.84)
                core.append(c + mathutils.Vector((math.sin(p) * math.cos(a) * r.x, math.sin(p) * math.sin(a) * r.y, math.cos(p) * r.z)) * bump)
        for j in range(rings):
            for k in range(seg):
                q = base + j * seg
                core_f.append([q + k, q + seg + k, q + seg + (k + 1) % seg, q + (k + 1) % seg])
    area = [r.x * r.y + r.y * r.z + r.x * r.z for _c, r in lumps]
    for (c, r), share in zip(lumps, area):
        for _ in range(max(int(leaves * share / sum(area)), 6)):
            n = mathutils.Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0.15, 1))).normalized()
            p = c + mathutils.Vector((n.x * r.x, n.y * r.y, n.z * r.z)) * rnd.uniform(0.78, 1.02)
            way = (n + mathutils.Vector((rnd.uniform(-0.7, 0.7), rnd.uniform(-0.7, 0.7), rnd.uniform(-0.3, 0.8)))).normalized()
            u = way.orthogonal().normalized()
            v = way.cross(u)
            turn, size_l = rnd.uniform(0, math.tau), leaf * rnd.uniform(0.7, 1.25)
            # lighter toward the sky, as a lit crown reads
            g = min(max(int(1.5 + n.z * 1.3 + rnd.uniform(-0.7, 0.7)), 0), 2)
            b = len(green[g])
            for k in range(5):
                a = turn + k * math.tau / 5
                rr = size_l * (1.0 if k % 2 == 0 else 0.55)
                green[g].append(p + u * (math.cos(a) * rr) + v * (math.sin(a) * rr))
            green_f[g].append([b, b + 1, b + 2, b + 3, b + 4])
    groups = _fit_foot([wood, core] + list(green), size, {0})
    _quads("wood", groups[0], wood_f, mat("bare_treeskin", (110, 96, 82), 0.95))
    _quads("core", groups[1], core_f, mat("hedge_core", (50, 70, 38), 0.95))
    for i, c in enumerate(((66, 92, 47), (81, 110, 55), (99, 129, 66))):
        _quads("leaves%d" % i, groups[i + 2], green_f[i], mat("tree_leaf%d" % i, c, 0.9))
    return size


def palm(seed, size, trunk_r, fronds=13):
    """A coconut palm: a ringed, slightly bent trunk and arched fronds with toothed sides."""
    rnd = random.Random(seed)
    w, h, d = size
    wood, wood_f, green, green_f = [], [], ([], []), ([], [])
    crown_z = h * 0.86
    prev = mathutils.Vector((0, 0, 0))
    for i in range(6):
        t = (i + 1) / 6
        p = mathutils.Vector((math.sin(t * math.pi) * w * 0.05, 0, crown_z * t))
        _tube(wood, wood_f, prev, p, trunk_r * (1.25 - 0.5 * t), trunk_r * (0.95 - 0.4 * t), 7)
        prev = p
    ln = min(w, d) * 0.6
    for i in range(fronds):
        a, rise = i * 2.4, 0.9 - 1.1 * i / fronds
        out = mathutils.Vector((math.cos(a), math.sin(a), 0))
        side = mathutils.Vector((-out.y, out.x, 0))
        vs, fs = green[i % 2], green_f[i % 2]

        def at(u):
            return prev + out * (ln * u * (1 - 0.15 * u)) + mathutils.Vector((0, 0, ln * (rise * u - 0.95 * u * u)))

        for q in range(9):
            u0, u1 = q / 9, (q + 0.8) / 9
            spread = ln * 0.27 * math.sin(math.pi * (0.16 + 0.8 * u0)) * rnd.uniform(0.9, 1.1)
            for sign in (-1, 1):
                b = len(vs)
                vs.extend([at(u0), at(u1), at(min(u0 + 0.22, 1.0)) + side * (sign * spread) - mathutils.Vector((0, 0, spread * 0.5))])
                fs.append([b, b + 1, b + 2] if sign < 0 else [b + 1, b, b + 2])
    groups = _fit_foot([wood] + list(green), size, {0})
    _quads("wood", groups[0], wood_f, mat("bare_treeskin", (134, 116, 93), 0.95))
    for i, c in enumerate(((84, 117, 52), (102, 134, 62))):
        _quads("fronds%d" % i, groups[i + 1], green_f[i], mat("palm_leaf%d" % i, c, 0.85))
    return size


def fern(seed, size, fronds):
    """A clump of arched fronds from one crown on the ground."""
    rnd = random.Random(seed)
    w, h, d = size
    vs, fs = ([], []), ([], [])
    for i in range(fronds):
        a, rise = i * 2.4 + rnd.uniform(-0.2, 0.2), rnd.uniform(1.1, 2.6)
        out = mathutils.Vector((math.cos(a), math.sin(a), 0))
        side = mathutils.Vector((-out.y, out.x, 0))
        ln, g = rnd.uniform(0.8, 1.0), i % 2

        def at(u):
            return out * (ln * u) + mathutils.Vector((0, 0, max(ln * (rise * u - rise * 0.85 * u * u), 0.0)))

        for q in range(7):
            u0, u1 = q / 7, (q + 0.85) / 7
            spread = ln * 0.24 * math.sin(math.pi * (0.18 + 0.78 * u0))
            for sign in (-1, 1):
                b = len(vs[g])
                vs[g].extend([at(u0), at(u1), at(min(u0 + 0.2, 1.0)) + side * (sign * spread)])
                fs[g].append([b, b + 1, b + 2] if sign < 0 else [b + 1, b, b + 2])
    groups = _fit_foot(list(vs), size, set())
    for i, c in enumerate(((72, 104, 48), (92, 124, 60))):
        _quads("fern%d" % i, groups[i], fs[i], mat("fern_leaf%d" % i, c, 0.9))
    return size


def shrub(seed, size, leaves, leaf):
    """A loose round bush to the ground."""
    rnd = random.Random(seed)
    w, h, d = size
    core, core_f, green, green_f = [], [], ([], []), ([], [])
    for k in range(6):
        a = math.tau * k / 6
        core.append((math.cos(a) * w * 0.3, math.sin(a) * d * 0.3, 0))
    core.append((0, 0, h * 0.75))
    core_f = [[k, (k + 1) % 6, 6] for k in range(6)]
    for _ in range(leaves):
        a, u = rnd.uniform(0, math.tau), rnd.random()
        r = math.sqrt(1 - u * u) * rnd.uniform(0.7, 1.0)
        p = mathutils.Vector((math.cos(a) * r * w / 2, math.sin(a) * r * d / 2, u * h * rnd.uniform(0.75, 1.0)))
        way = mathutils.Vector((math.cos(a) * r + rnd.uniform(-0.6, 0.6), math.sin(a) * r + rnd.uniform(-0.6, 0.6), u + rnd.uniform(0, 0.8))).normalized()
        x = way.orthogonal().normalized()
        y = way.cross(x)
        g, turn, s = rnd.randrange(2), rnd.uniform(0, math.tau), leaf * rnd.uniform(0.7, 1.3)
        b = len(green[g])
        for k in range(4):
            c = turn + k * math.pi / 2
            rr = s * (1.0 if k % 2 == 0 else 0.5)
            q = p + x * (math.cos(c) * rr) + y * (math.sin(c) * rr)
            green[g].append((q.x, q.y, max(q.z, 0.0)))
        green_f[g].append([b, b + 1, b + 2, b + 3])
    groups = _fit_foot([core] + list(green), size, set())
    _quads("core", groups[0], core_f, mat("hedge_core", (50, 70, 38), 0.95))
    for i, c in enumerate(((74, 102, 50), (95, 124, 62))):
        _quads("leaves%d" % i, groups[i + 1], green_f[i], mat("hedge_leaf%d" % i, c, 0.9))
    return size


GREENERY = {
    "fxpine": lambda: conifers(3, (4.6, 9.4, 4.5), [(0, 0, 1, 1)]),
    "fxpinetall": lambda: conifers(8, (8.0, 17.0, 8.0), [(0, 0, 1, 1)], whorls=17, bare=0.3),
    "fxpinecluster": lambda: conifers(5, (13.3, 11.8, 13.9), [(0, 0.4, 1, 0.42), (-4.0, -2.9, 0.84, 0.38), (3.9, -3.4, 0.9, 0.4), (-3.2, 4.0, 0.92, 0.4),
                                                            (3.6, 3.9, 0.76, 0.38)], whorls=9),
    "fxleaftree": lambda: leaf_tree(4, (8.0, 10.0, 7.4), 0.24, 8, 900, 0.46),
    "fxleaftreebig": lambda: leaf_tree(12, (13.6, 15.8, 12.4), 0.42, 11, 1300, 0.66),
    "fxleaftreewide": lambda: leaf_tree(21, (40.0, 28.0, 40.0), 1.1, 18, 2400, 1.35, low=0.28),
    "fxpalm": lambda: palm(6, (3.8, 7.5, 3.6), 0.15),
    "fxpalmtall": lambda: palm(9, (6.6, 12.5, 7.4), 0.2, fronds=17),
    "fxfern": lambda: fern(2, (0.95, 0.48, 0.9), 13),
    "fxfernlarge": lambda: fern(7, (4.6, 2.5, 3.8), 17),
    "fxshrub": lambda: shrub(3, (1.3, 1.0, 1.3), 260, 0.14),
    "fxbramble": lambda: shrub(8, (4.2, 2.0, 4.4), 620, 0.3),
}


def joined(fn):
    """The builder's parts as one mesh: a cart of 200 wires must not import as 200 nodes."""
    def build():
        dims = fn()
        parts = [o for o in bpy.data.objects if o.type == "MESH"]
        bpy.ops.object.select_all(action="DESELECT")
        for o in parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
        return dims
    return build


BUILDERS.update({k: joined(BUILDERS[k]) for k in (
    "fxcontainer", "fxcontainershort", "fxcontainerlong", "fxdoorpanel", "fxdoormetal", "fxfilecabinet", "fxlocker",
    "fxlockerbank", "fxradiator", "fxbicycle", "fxshoppingcart", "fxfridge", "fxdrinksmachine", "fxstoragetank",
    "fxbottle", "fxwallaircon", "fxbookcase", "fxmeetingtable", "fxpiperunshort", "fxpiperun", "fxpiperunlong", "fxbarbfence",
    "fxbarbfencewide", "fxcagepanel", "fxcagepanelmid", "fxcagepanelslim", "fxcageslice", "fxyardfence", "fxyardfenceslice",
    "fxlightmast", "fxgravecross", "fxgravecrossslim", "fxroofantenna", "fxelectricalbox")})
BUILDERS.update({k: joined(fn) for k, fn in GREENERY.items()})


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    root, only = args[0], args[1:]
    for ident, fn in BUILDERS.items():
        if only and ident not in only:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        dims = fn()
        bpy.ops.object.select_all(action="SELECT")
        folder = os.path.join(root, "own", ident)
        os.makedirs(folder, exist_ok=True)
        rel = "own/%s/%s.glb" % (ident, ident)
        bpy.ops.export_scene.gltf(filepath=os.path.join(root, rel), export_format="GLB", export_apply=True,
                                  export_yup=True, export_materials="EXPORT")
        with open(os.path.join(folder, "model.json"), "w") as f:
            json.dump({"id": ident, "source": "Modelled for Gamespice map", "url": URL, "author": AUTHOR, "licence": "CC0-1.0",
                       "tags": "fixture,%s" % ident[2:], "files": [rel]}, f)
        print("wrote", rel, dims)


main()
