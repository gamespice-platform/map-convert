"""Landing craft stand-ins, CC0, for `rules/models/picks.tsv`: DoD's LCVP (props_vehicles/lcvp_open and lcvp_closed)
as a low-sided open boat. Players spawn standing inside: a flat deck at the height of the maps' clip floor, sides
under eye height above it (0.9 m, under a jump), and on the open one the bow ramp down.

blender -b --factory-startup --python landingcraft.py -- outdir
Writes dm_lcvp_open.glb and dm_lcvp_closed.glb into outdir. Blender Z is up, X the width, +Y the bow (the original's
-x); the origin and extents are the original's (rules/models/model_dims.tsv), so the runtime's box fit leaves it 1:1.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelkit as mk  # noqa: E402

outdir = sys.argv[sys.argv.index("--") + 1]
W = 1.298                        # half beam
T = 0.14                         # side plate


def build(name, stern, hinge, bottom, deck, top, tip=None):
    """`stern`..`hinge` is the hull along +Y (bow); `tip` the lowered ramp's end, None for a raised ramp."""
    p = mk.fresh()
    hull = mk.mat("lc_hull", (0.17, 0.19, 0.17), 0.7, 0.35)
    trim = mk.mat("lc_trim", (0.08, 0.09, 0.085), 0.6, 0.5)
    floor = mk.mat("lc_deck", (0.2, 0.19, 0.16), 0.9, 0.2)
    length, mid = hinge - stern, (hinge + stern) / 2
    mk.box(p, (0, mid, (bottom + deck - 0.04) / 2), (2 * W - 0.1, length - 0.04, deck - 0.04 - bottom), hull)
    mk.box(p, (0, mid, deck - 0.02), (2 * W - 2 * T, length, 0.04), floor)
    for s in (-1, 1):
        x = s * (W - T / 2)
        mk.box(p, (x, mid, (bottom + 0.1 + top - 0.08) / 2), (T - 0.02, length, top - 0.08 - bottom - 0.1), hull)
        mk.box(p, (x, mid, top - 0.04), (T, length, 0.08), trim)                  # gunwale
        mk.box(p, (x, mid, deck + 0.06), (T + 0.0, length - 0.02, 0.08), trim)    # rubbing strake
        for i in range(7):                                                         # inner ribs
            mk.box(p, (s * (W - T - 0.02), stern + 1.2 + i * (length - 1.5) / 6, (deck + top - 0.08) / 2),
                   (0.05, 0.08, top - 0.08 - deck), trim)
    for i in range(int((length - 1.2) / 0.55)):                                    # tread strips
        mk.box(p, (0, stern + 1.3 + i * 0.55, deck + 0.004), (2 * W - 2 * T - 0.3, 0.07, 0.012), trim)
    # stern: low engine cover and transom; spawns start a metre forward of it
    mk.box(p, (0, stern + 0.07, (bottom + top) / 2 + 0.05), (2 * W - 2 * T, 0.14, top - bottom - 0.1), hull)
    mk.box(p, (0, stern + 0.5, deck + 0.22), (2 * W - 2 * T - 0.2, 0.75, 0.44), hull)
    mk.box(p, (0, stern + 0.5, deck + 0.46), (2 * W - 2 * T - 0.5, 0.55, 0.05), trim)
    mk.cyl(p, (0.45, stern + 0.55, deck + 0.6), 0.2, 0.03, trim, verts=12, rot=(1.2, 0, 0))    # helm wheel
    if tip is None:                                                                # raised ramp
        mk.box(p, (0, hinge - 0.06, (bottom + 0.1 + top) / 2), (2 * W - 2 * T, 0.12, top - bottom - 0.1), hull)
        for z in (deck + 0.2, deck + 0.55):
            mk.box(p, (0, hinge - 0.01, z), (2 * W - 2 * T - 0.1, 0.02, 0.08), trim)
    else:                                                                          # lowered ramp, deck to the keel line
        run, drop = tip - hinge, deck - bottom - 0.08
        a, n = math.atan2(drop, run), math.hypot(run, drop)
        th = 0.08
        cy = (hinge + tip) / 2 - th / 2 * math.sin(a)
        cz = deck - drop / 2 - th / 2 * math.cos(a)
        mk.box(p, (0, cy, cz), (2 * W - 2 * T, n, th), floor, rot=(-a, 0, 0))
        for i in range(1, 5):
            f = i / 5.0
            mk.box(p, (0, hinge + run * f, deck - drop * f + 0.012), (2 * W - 2 * T - 0.25, 0.07, 0.016), trim, rot=(-a, 0, 0))
        mk.box(p, (0, tip - 0.03, bottom + 0.03), (2 * W - 2 * T, 0.06, 0.06), trim)   # lip: the far extent
    mk.finish(p, name, f"{outdir}/{name}.glb")


build("dm_lcvp_open", stern=-3.915, hinge=3.9, bottom=-0.448, deck=0.68, top=1.579, tip=5.197)
build("dm_lcvp_closed", stern=-4.074, hinge=4.077, bottom=-0.729, deck=0.45, top=1.328)
