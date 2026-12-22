"""Sliding door leaf stand-in, CC0, for `rules/models/picks.tsv`: TF2's spawn-room sliding door panel
(props_gameplay/door_slide_door), a ribbed steel leaf with a barred window, a kick plate and a push plate.

blender -b --factory-startup --python doors.py -- outdir
Writes dm_slidedoor.glb into outdir. Blender Z is up, X the width, Y the thickness; origin on the floor, centred. The
size is the original's measured box (rules/models/model_dims.tsv): 1.68 wide, 2.27 high. Both faces are detailed,
since a leaf is seen from either side. Plain colour materials.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

outdir = sys.argv[sys.argv.index("--") + 1]
W, H, T = 1.68, 2.27, 0.05

p = mk.fresh()
steel = mk.mat("sd_steel", (0.2, 0.23, 0.25), 0.55, 0.5)
frame = mk.mat("sd_frame", (0.1, 0.11, 0.12), 0.6, 0.6)
plate = mk.mat("sd_plate", (0.34, 0.36, 0.36), 0.45, 0.7)
pane = mk.mat("sd_pane", (0.03, 0.05, 0.07), 0.15, 0.1)

mk.box(p, (0, 0, H / 2), (W - 0.02, T, H - 0.02), steel)
for x in (-W / 2 + 0.05, W / 2 - 0.05):            # stiles
    mk.box(p, (x, 0, H / 2), (0.1, T + 0.024, H), frame)
for z, h in ((0.05, 0.1), (H - 0.05, 0.1), (1.12, 0.1)):   # bottom, top and lock rails
    mk.box(p, (0, 0, z), (W - 0.2, T + 0.02, h), frame)
for side in (-1, 1):
    y = side * (T / 2 + 0.006)
    for z in (0.62, 0.8, 0.98):                     # pressed ribs below the lock rail
        mk.box(p, (0, y, z), (W - 0.36, 0.012, 0.07), plate)
    mk.box(p, (0, y, 0.29), (W - 0.24, 0.012, 0.32), plate)   # kick plate
    mk.box(p, (0, y, 1.68), (0.86, 0.014, 0.5), frame)        # window surround, glass and bars
    mk.box(p, (0, side * (T / 2 + 0.015), 1.68), (0.74, 0.006, 0.38), pane)
    for x in (-0.18, 0.0, 0.18):
        mk.box(p, (x, side * (T / 2 + 0.021), 1.68), (0.025, 0.008, 0.38), plate)
    mk.box(p, (W / 2 - 0.24, side * (T / 2 + 0.01), 1.12), (0.12, 0.02, 0.26), plate)   # push plate
    for x in (-W / 2 + 0.05, W / 2 - 0.05):         # rivets on the stiles
        for i in range(7):
            mk.cyl(p, (x, side * (T / 2 + 0.014), 0.2 + i * 0.31), 0.016, 0.01, plate, verts=8, rot=(1.5707963, 0, 0))
mk.finish(p, "dm_slidedoor", f"{outdir}/dm_slidedoor.glb")
