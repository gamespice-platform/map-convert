"""A big packed model no stand-in fits keeps the collision packed beside it (gsbsp.phy).
Run: python3 -P tests/test_phy.py
"""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import phy, units  # noqa: E402

RAMP = "models/custom/ramp.mdl"
# A wedge 400 x 200 x 100 units: the slope rises along +x.
WEDGE = [(0, 0, 0), (400, 0, 0), (400, 0, 100), (0, 200, 0), (400, 200, 0), (400, 200, 100)]
TRIS = [(0, 1, 2), (3, 5, 4), (0, 3, 4), (0, 4, 1), (1, 4, 5), (1, 5, 2), (0, 2, 5), (0, 5, 3)]


def ledge(tris, points_at):
    out = struct.pack("<3ih2x", points_at, 0, 0, len(tris))
    for t in tris:
        out += struct.pack("<4I", 0, *[i | 0x10000 for i in t])
    return out


def make_phy(pieces):
    """A one-solid .phy: a chain of tree nodes, one leaf per (points, triangles)."""
    n = len(pieces)
    nodes = 2 * n - 1
    head, tree = 48, b""
    blobs, at, offs = b"", head + 28 * nodes, []
    for pts, tris in pieces:
        size = 16 + 16 * len(tris)
        offs.append(at + len(blobs))
        blobs += ledge(tris, size) + b"".join(struct.pack("<4f", x * phy.INCH, -z * phy.INCH, y * phy.INCH, 0) for x, y, z in pts)
    # node 0 splits into leaf 1 and the rest at 2, and so on
    for i in range(nodes):
        here = head + 28 * i
        if i == nodes - 1 or i % 2:
            tree += struct.pack("<2i20x", 0, offs[i // 2] - here)
        else:
            tree += struct.pack("<2i20x", 56, 0)
    surface = struct.pack("<32xi12x", head) + tree + blobs
    solid = b"VPHY" + struct.pack("<hh20x", 0x100, 0) + surface
    return struct.pack("<4i", 16, 0, 1, 0) + struct.pack("<i", len(solid)) + solid


class Bsp:
    entities = []

    def __init__(self, files, solid=6, yaw=0.0, model=RAMP):
        self.files, self.solid, self.yaw, self.model = files, solid, yaw, model

    def static_props(self):
        return [{"model": self.model, "origin": (1000.0, 0.0, 64.0), "angles": (0.0, self.yaw, 0.0), "solid": self.solid}]

    def read_pak(self, _names, only=()):
        return {k: v for k, v in self.files.items() if k.endswith(tuple(only))}


class Surface:
    def __init__(self, material, colour):
        self.colour, self.material, self.points, self.normals, self.index = colour, material, [], [], []

    def vertex(self, p, n, _uv):
        self.points.append(p)
        self.normals.append(n)
        return len(self.points) - 1


class Mesh:
    def __init__(self):
        self.hulls, self.surfaces, self.notes = [], [], []


def measured(w, h, d):
    v = units.VISUAL
    return {"size": (w * v, h * v, d * v), "min": (0, 0, -d * v), "max": (w * v, h * v, 0), "materials": [{"vmt": None}, {"vmt": "custom/steel", "average": [0.1, 0.1, 0.2]}]}


def run(bsp, props=(), rec=None, **kw):
    m = Mesh()
    got = phy.add_lost_models(bsp, list(props), m, {bsp.model: rec or measured(400, 100, 200)}, Surface, units.VISUAL, 0.0, **kw)
    return m, got


def inside(hull, p):
    return all(sum(q[i] * p[i] for i in range(3)) <= q[3] + 1e-6 for q in hull["planes"])


class Phy(unittest.TestCase):
    def test_reads_every_piece(self):
        far = [(x + 1000, y, z) for x, y, z in WEDGE]
        got = phy.pieces(make_phy([(WEDGE, TRIS), (far, TRIS), (WEDGE, TRIS)]))
        self.assertEqual(3, len(got))
        self.assertEqual([8, 8, 8], [len(t) for _p, t in got])
        self.assertEqual(sorted(WEDGE), sorted(tuple(round(c) for c in p) for p in got[0][0]))

    def test_a_ramp_is_a_slope_where_it_stands(self):
        m, got = run(Bsp({"models/custom/ramp.phy": make_phy([(WEDGE, TRIS)])}))
        self.assertEqual({RAMP: [1, 1]}, got)
        hull = m.hulls[0]
        self.assertEqual(5, len(hull["planes"]))
        v = units.VISUAL
        at = lambda x, y, z: ((1000 + x) * v, (64 + z) * v, -y * v)
        self.assertTrue(inside(hull, at(300, 100, 50)))
        self.assertFalse(inside(hull, at(100, 100, 50)))      # over the slope: a box would hold this
        self.assertFalse(inside(hull, at(300, -10, 50)))

    def test_it_turns_with_the_prop(self):
        m, _ = run(Bsp({"models/custom/ramp.phy": make_phy([(WEDGE, TRIS)])}, yaw=90.0))
        v = units.VISUAL
        self.assertTrue(inside(m.hulls[0], ((1000 - 100) * v, (64 + 50) * v, -300 * v)))

    def test_drawn_front_out_in_the_models_material(self):
        m, _ = run(Bsp({"models/custom/ramp.phy": make_phy([(WEDGE, TRIS)])}))
        s, = m.surfaces
        self.assertEqual(("custom/steel", [0.1, 0.1, 0.2]), (s.material, s.colour))
        self.assertEqual(24, len(s.index))
        for t in range(0, 24, 3):
            a, b, c = (s.points[i] for i in s.index[t:t + 3])
            u, w = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
            cross = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            self.assertLess(sum(x * y for x, y in zip(cross, s.normals[s.index[t]])), 0)

    def test_a_flat_model_without_collision_is_only_drawn(self):
        m, got = run(Bsp({}), rec=measured(800, 4, 300))
        self.assertEqual({RAMP: [1, 0]}, got)
        self.assertEqual([], m.hulls)
        self.assertEqual(36, len(m.surfaces[0].index))

    def test_a_body_without_collision_stays_out(self):
        m, got = run(Bsp({}), rec=measured(800, 400, 300))
        self.assertEqual(({}, [], []), (got, m.hulls, m.surfaces))

    def test_left_alone(self):
        files = {"models/custom/ramp.phy": make_phy([(WEDGE, TRIS)])}
        self.assertEqual({}, run(Bsp(files), props=[{"model": RAMP}])[1])
        self.assertEqual({}, run(Bsp(files, solid=0))[1])
        self.assertEqual({}, run(Bsp(files), skip=lambda _m: True)[1])
        self.assertEqual({}, run(Bsp(files), keep=lambda _at: False)[1])

    def test_a_broken_file_is_a_note_not_a_crash(self):
        data = make_phy([(WEDGE, TRIS)])
        for cut in (10, 40, len(data) - 30):
            with self.assertRaises(phy.PhyError):
                phy.pieces(data[:cut])
        m, got = run(Bsp({"models/custom/ramp.phy": data[:-30]}))
        self.assertEqual({}, got)
        self.assertIn("collision not read", m.notes[0])


if __name__ == "__main__":
    unittest.main()
