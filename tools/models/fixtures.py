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
