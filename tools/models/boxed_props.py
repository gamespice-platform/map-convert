"""Stand-ins, CC0, for the converted props that no library model fits by shape (2026-12-06, 2250 props on 90 maps drawn as
plain blocks): flat pipe runs, an iron bar gate, a tall gas cylinder, a wall conduit with a switch box, a flat litter strip,
a toilet with a high cistern, a quarter-circle railway track and a louvred air intake.

blender -b --factory-startup --python boxed_props.py -- outdir
Writes into outdir, origin on the floor, centred, plain colour materials:
  dm_piperunflat (2.0 x 0.2 x 0.5 m: three parallel pipes on two brackets), dm_piperunflatlong (the same run, 8 m),
  dm_irongate (2.0 x 4.0 x 0.12 m: framed bars, a spiked top rail), dm_gascylindertall (0.32 m across, 1.9 m high),
  dm_conduitswitch (0.13 x 2.0 x 0.07 m: a rising conduit and a switch box), dm_litterflat (4.0 x 0.18 x 1.4 m: low bags,
  boards and scraps), dm_toilethightank (0.45 x 1.8 x 0.45 m: bowl, flush pipe, high cistern), dm_railtrackarc (2.4 x 0.13
  x 2.4 m: a 90 degree arc of two rails on sleepers) and dm_airintake (1.84 x 1.84 x 1.05 m: a housing with louvres).
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402,F401
import modelkit as mk  # noqa: E402

outdir = sys.argv[sys.argv.index("--") + 1]


def out(name):
    return f"{outdir}/{name}.glb"


def piperun(name, length):
    # Three parallel pipes along X side by side across Y, held by brackets every 2 m at most.
    p = mk.fresh()
    iron = mk.mat("piperun_iron", (0.36, 0.36, 0.35), 0.6, 0.6)
    band = mk.mat("piperun_band", (0.22, 0.22, 0.22), 0.7, 0.5)
    for y, r in ((-0.16, 0.08), (0.0, 0.07), (0.16, 0.08)):
        mk.cyl(p, (0, y, 0.1), r, length, iron, verts=12, rot=(0, math.pi / 2, 0))
    n = max(2, int(length / 2.0) + 1)
    for i in range(n):
        x = -length / 2 + 0.15 + i * (length - 0.3) / (n - 1)
        mk.box(p, (x, 0, 0.1), (0.06, 0.5, 0.2), band)
    mk.finish(p, name, out(name))


piperun("dm_piperunflat", 2.0)
piperun("dm_piperunflatlong", 8.0)

# Iron gate: a frame of flat bars, vertical round bars, a mid rail and spikes on top.
p = mk.fresh()
iron = mk.mat("gate_iron", (0.17, 0.17, 0.18), 0.6, 0.7)
W, H, T = 2.0, 4.0, 0.12
for x in (-W / 2 + 0.05, W / 2 - 0.05):
    mk.box(p, (x, 0, H / 2 - 0.1), (0.1, T, H - 0.2), iron)
for z in (0.1, 1.6, H - 0.3):
    mk.box(p, (0, 0, z), (W, T * 0.8, 0.08), iron)
for i in range(1, 12):
    x = -W / 2 + i * W / 12
    mk.cyl(p, (x, 0, (H - 0.2) / 2), 0.02, H - 0.2, iron, verts=6)
    mk.cyl(p, (x, 0, H - 0.1), 0.04, 0.2, iron, verts=4)
mk.finish(p, "dm_irongate", out("dm_irongate"))

# Tall gas cylinder: body, rounded shoulder, valve and a foot ring.
p = mk.fresh()
paint = mk.mat("gascyl_paint", (0.75, 0.25, 0.19), 0.5, 0.2)
brass = mk.mat("gascyl_valve", (0.6, 0.5, 0.25), 0.4, 0.8)
mk.cyl(p, (0, 0, 0.04), 0.15, 0.08, paint, verts=16)
mk.cyl(p, (0, 0, 0.86), 0.16, 1.56, paint, verts=16)
bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.16, location=(0, 0, 1.64))
o = bpy.context.object
o.scale = (1, 1, 0.6)
o.data.materials.append(paint)
p.append(o)
mk.cyl(p, (0, 0, 1.8), 0.035, 0.1, brass, verts=8)
mk.box(p, (0, 0, 1.87), (0.12, 0.03, 0.04), brass)
mk.finish(p, "dm_gascylindertall", out("dm_gascylindertall"))

# Wall conduit: a pipe rising from the floor into a switch box with a lever.
p = mk.fresh()
grey = mk.mat("conduit_grey", (0.42, 0.43, 0.42), 0.6, 0.4)
dark = mk.mat("conduit_lever", (0.1, 0.1, 0.1), 0.6)
mk.cyl(p, (0, 0, 0.6), 0.02, 1.2, grey, verts=8)
mk.box(p, (0, 0, 1.45), (0.13, 0.07, 0.5), grey)
mk.box(p, (0.03, -0.045, 1.5), (0.02, 0.03, 0.14), dark)
mk.cyl(p, (0, 0, 1.85), 0.02, 0.3, grey, verts=8)
mk.finish(p, "dm_conduitswitch", out("dm_conduitswitch"))

# Flat litter: crushed cartons, bags, boards and scraps spread low over a 4 x 1.4 m strip. The bags are few, crumpled and of
# three greys: nine alike flattened black balls read as black discs on the floor (zs_verystill, zs_lens, 2026-12-28).
p = mk.fresh()
rnd = random.Random(7)
bags = [mk.mat("litter_bag", (0.2, 0.2, 0.21), 0.7), mk.mat("litter_bag_grey", (0.38, 0.38, 0.37), 0.8),
        mk.mat("litter_bag_pale", (0.55, 0.54, 0.5), 0.85)]
board = mk.mat("litter_board", (0.45, 0.35, 0.22), 0.9)
paper = mk.mat("litter_paper", (0.6, 0.57, 0.5), 0.9)
for i in range(6):
    x, y = -1.6 + i * 0.62 + rnd.uniform(-0.15, 0.15), rnd.uniform(-0.45, 0.45)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.15, location=(x, y, 0.07))
    o = bpy.context.object
    for v in o.data.vertices:
        v.co *= rnd.uniform(0.72, 1.15)
    o.scale = (rnd.uniform(0.8, 1.5), rnd.uniform(0.6, 1.0), rnd.uniform(0.45, 0.65))
    o.rotation_euler = (0, 0, rnd.uniform(0, 3.0))
    o.data.materials.append(bags[i % 3])
    p.append(o)
for i in range(5):
    mk.box(p, (rnd.uniform(-1.6, 1.6), rnd.uniform(-0.5, 0.5), 0.02 + i * 0.005), (rnd.uniform(0.6, 1.0), 0.12, 0.03), board,
           rot=(0, 0, rnd.uniform(-1.0, 1.0)))
for i in range(8):
    mk.box(p, (rnd.uniform(-1.9, 1.9), rnd.uniform(-0.65, 0.65), 0.006 + i * 0.002), (0.2, 0.15, 0.01), paper,
           rot=(0, 0, rnd.uniform(0, 3.0)))
mk.finish(p, "dm_litterflat", out("dm_litterflat"))

# Toilet with a high cistern: pan, seat, flush pipe up the wall and the tank near the top.
p = mk.fresh()
china = mk.mat("toilet_china", (0.92, 0.92, 0.9), 0.2)
metal = mk.mat("toilet_pipe", (0.55, 0.55, 0.55), 0.4, 0.8)
mk.cyl(p, (0, -0.02, 0.2), 0.13, 0.4, china, verts=14)
mk.cyl(p, (0, -0.04, 0.41), 0.19, 0.04, china, verts=14)
mk.cyl(p, (0, 0.18, 0.95), 0.02, 1.1, metal, verts=8)
mk.box(p, (0, 0.15, 1.62), (0.45, 0.15, 0.3), china)
mk.cyl(p, (0.18, 0.08, 1.4), 0.006, 0.25, metal, verts=6)
mk.finish(p, "dm_toilethightank", out("dm_toilethightank"))

# Quarter-circle track: two rails and sleepers on a 90 degree arc, centred in a 2.4 x 2.4 m square.
p = mk.fresh()
rail = mk.mat("track_rail", (0.38, 0.36, 0.34), 0.5, 0.8)
wood = mk.mat("track_sleeper", (0.3, 0.22, 0.15), 0.9)
R0, GAUGE, SEG = 1.75, 0.75, 12
cx, cy = -1.2, -1.2
for k in range(SEG + 1):
    a = (math.pi / 2) * k / SEG
    mk.box(p, (cx + R0 * math.cos(a), cy + R0 * math.sin(a), 0.03), (1.25, 0.2, 0.06), wood, rot=(0, 0, a))
for r in (R0 - GAUGE / 2, R0 + GAUGE / 2):
    for k in range(SEG):
        a0, a1 = (math.pi / 2) * k / SEG, (math.pi / 2) * (k + 1) / SEG
        mk.beam(p, (cx + r * math.cos(a0), cy + r * math.sin(a0), 0.1), (cx + r * math.cos(a1), cy + r * math.sin(a1), 0.1),
                0.07, rail)
mk.finish(p, "dm_railtrackarc", out("dm_railtrackarc"))

# Air intake: a sheet housing on a plinth with horizontal louvres on the front and a top hood.
p = mk.fresh()
sheet = mk.mat("intake_sheet", (0.5, 0.51, 0.5), 0.5, 0.6)
dark = mk.mat("intake_dark", (0.12, 0.12, 0.12), 0.8)
W, D, H = 1.84, 1.05, 1.84
mk.box(p, (0, 0, 0.05), (W, D, 0.1), dark)
mk.box(p, (0, 0.05, H / 2), (W - 0.04, D - 0.1, H - 0.2), sheet)
mk.box(p, (0, -D / 2 + 0.06, H / 2), (W - 0.3, 0.02, H - 0.5), dark)
for i in range(9):
    mk.box(p, (0, -D / 2 + 0.04, 0.35 + i * 0.13), (W - 0.32, 0.08, 0.025), sheet, rot=(0.6, 0, 0))
mk.box(p, (0, 0, H - 0.05), (W, D, 0.1), sheet)
mk.finish(p, "dm_airintake", out("dm_airintake"))
