#!/usr/bin/env python3 -P
"""Turn a world's spawns that face a nearby wall toward the most open direction.

    tools/face_world_spawns.py <worlds/<id>/<id>.json> [--manifest maps/<id>/<id>.json] [--near 4.0] [--check]

`bsp.py regen` copies each spawn's yaw from the BSP entity; a map whose spawns carry no angle (every yaw 0 in Source, -90
here) drops players with their nose in a wall. This reads the world's own solid hulls (no source BSP needed), and for each
spawn whose straight-ahead clearance at eye height is under --near metres (solid props count too, as their measured body or, with
no measure, an upright column of their largest extent, and so does colliding terrain) tries 16 yaws and keeps the one with the longest
clearance (only when it is better, and at least 1.5 times so). Rewrites the json in place; --check only reports, exit 1 if any
spawn would turn. With --manifest the turned yaws are written to the manifest's `spawns` too (matched by position: origin * 0.01905 = the world's metres; a manifest spawn with no world twin keeps its yaw), since the game reads the manifest. A manifest spawn whose own yaw is blocked within WALL metres (a prop the hull bake made solid) takes the world's when that is clear; --near 0 does only this. Axes and units as the manifest: Godot, metres, yaw degrees about +y, 0 looks down -z.
"""
import argparse
import gzip
import json
import math
import struct
import sys
from pathlib import Path

EYE, MAXD = 1.22, 20.0
CELL, TRI_CELL = 8.0, 2.0     # metres a side of the lookup grids for hulls and for terrain triangles
UNIT = 0.01905  # metres per genre unit
WALL = 32 * UNIT  # check_spawns.py's facing_wall reach


class Solids:
    """What a player collides with in a world: its solid, glass and sky hulls, its solid props and its colliding terrain."""

    def __init__(self, doc, blob):
        self.hulls = []
        for h in doc.get("hulls", []):
            if h.get("kind") not in ("solid", "glass", "sky") or h.get("entity") is not None:
                continue
            pts = struct.unpack_from("<%df" % (3 * h["point_count"]), blob, h["point_offset"])
            xs, ys, zs = pts[0::3], pts[1::3], pts[2::3]
            pl = struct.unpack_from("<%df" % (4 * h["plane_count"]), blob, h["plane_offset"])
            self.hulls.append(((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)),
                               [pl[i:i + 4] for i in range(0, len(pl), 4)]))
        for pr in doc.get("props", []):
            if pr.get("solid"):
                box = self._prop(pr)
                if box:
                    self.hulls.append(box)
        self.cell = {}
        for i, (lo, hi, _) in enumerate(self.hulls):
            for cx in range(int(lo[0] // CELL), int(hi[0] // CELL) + 1):
                for cz in range(int(lo[2] // CELL), int(hi[2] // CELL) + 1):
                    self.cell.setdefault((cx, cz), []).append(i)
        self.tris, self.tri_cell = [], {}
        for s in doc.get("surfaces", []):
            if s.get("collide") and s.get("displacement") and not s.get("sky3d") and s.get("entity") is None:
                self._terrain(s, blob)

    @staticmethod
    def _prop(pr):
        """A solid prop as (lo, hi, planes): its measured body, else a column from its base as wide and tall as its largest extent."""
        body = pr.get("collide") or pr.get("bounds")
        if body:
            (sx, sy, sz), (x, y, z), a = body["box"], body["at"], math.radians(body.get("yaw", 0.0))
            y -= sy / 2
        elif isinstance(pr.get("size"), (int, float)) and pr["size"] > 0:
            (sx, sy, sz), (x, y, z), a = (pr["size"],) * 3, pr["at"], 0.0
        else:
            return None
        ca, sa = math.cos(a), math.sin(a)
        rx, rz = (abs(ca) * sx + abs(sa) * sz) / 2, (abs(sa) * sx + abs(ca) * sz) / 2
        planes = []
        for ax, az, half in ((ca, -sa, sx / 2), (sa, ca, sz / 2)):
            d = ax * x + az * z
            planes += [(ax, 0.0, az, d + half), (-ax, 0.0, -az, half - d)]
        return (x - rx, y, z - rz), (x + rx, y + sy, z + rz), planes

    def _terrain(self, s, blob):
        """A colliding displacement carries no hull: the game collides with its triangles."""
        pos = struct.unpack_from("<%df" % (3 * s["vertex_count"]), blob, s["position_offset"])
        idx = struct.unpack_from("<%dI" % s["index_count"], blob, s["index_offset"])
        for t in range(0, len(idx) - 2, 3):
            a, b, c = (pos[3 * i:3 * i + 3] for i in idx[t:t + 3])
            for cx in range(int(min(a[0], b[0], c[0]) // TRI_CELL), int(max(a[0], b[0], c[0]) // TRI_CELL) + 1):
                for cz in range(int(min(a[2], b[2], c[2]) // TRI_CELL), int(max(a[2], b[2], c[2]) // TRI_CELL) + 1):
                    self.tri_cell.setdefault((cx, cz), []).append(len(self.tris))
            self.tris.append((a, (b[0] - a[0], b[1] - a[1], b[2] - a[2]), (c[0] - a[0], c[1] - a[1], c[2] - a[2])))

    def cast(self, a, b):
        """How far along a..b (0 to 1) the first solid is met, 0 when `a` is inside one, None when nothing is. Exact, so a
        floor or wall thinner than any sampling step still counts."""
        d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        best = None
        for i in _along(a, b, CELL, self.cell):
            lo, hi, planes = self.hulls[i]
            t0, t1 = 0.0, 1.0 if best is None else best
            for k in range(3):
                if abs(d[k]) < 1e-12:
                    if not lo[k] <= a[k] <= hi[k]:
                        t1 = -1.0
                        break
                    continue
                u, v = (lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k]
                t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
            if t0 > t1:
                continue
            for q in planes:
                n = q[0] * d[0] + q[1] * d[1] + q[2] * d[2]
                gap = q[3] - (q[0] * a[0] + q[1] * a[1] + q[2] * a[2])
                if abs(n) < 1e-12:
                    if gap < 0:
                        t1 = -1.0
                        break
                elif n > 0:
                    t1 = min(t1, gap / n)
                else:
                    t0 = max(t0, gap / n)
                if t0 > t1:
                    break
            if t0 <= t1 and (best is None or t0 < best):
                best = t0
        if self.tris:
            for i in _along(a, b, TRI_CELL, self.tri_cell):
                t = _hit_triangle(a, d, self.tris[i])
                if t is not None and (best is None or t < best):
                    best = t
        return best

    def solid(self, p):
        for i in self.cell.get((int(p[0] // CELL), int(p[2] // CELL)), ()):
            lo, hi, pl = self.hulls[i]
            if all(lo[a] <= p[a] <= hi[a] for a in range(3)) and all(
                    q[0] * p[0] + q[1] * p[1] + q[2] * p[2] - q[3] <= 0 for q in pl):
                return True
        return False

    def clearance(self, at, yaw):
        r = math.radians(yaw)
        eye = (at[0], at[1] + EYE, at[2])
        t = self.cast(eye, (eye[0] - math.sin(r) * MAXD, eye[1], eye[2] - math.cos(r) * MAXD))
        return MAXD if t is None else t * MAXD


def _along(a, b, size, grid):
    """The ids of `grid` (cells of `size` metres over x and z) in the cells the segment a..b crosses, each once."""
    x0, x1 = (a[0], b[0]) if a[0] <= b[0] else (b[0], a[0])
    c0, c1 = int(x0 // size), int(x1 // size)
    if c0 == c1 and int(a[2] // size) == int(b[2] // size):
        return grid.get((c0, int(a[2] // size)), ())
    seen = {}
    for cx in range(c0, c1 + 1):
        z0, z1 = a[2], b[2]
        if c0 != c1:
            u, v = (max(x0, cx * size) - a[0]) / (b[0] - a[0]), (min(x1, (cx + 1) * size) - a[0]) / (b[0] - a[0])
            z0, z1 = a[2] + (b[2] - a[2]) * u, a[2] + (b[2] - a[2]) * v
        for cz in range(int((min(z0, z1) - 1e-6) // size), int((max(z0, z1) + 1e-6) // size) + 1):
            for i in grid.get((cx, cz), ()):
                seen[i] = True
    return seen


def _hit_triangle(o, d, tri):
    a, e, f = tri
    px, py, pz = d[1] * f[2] - d[2] * f[1], d[2] * f[0] - d[0] * f[2], d[0] * f[1] - d[1] * f[0]
    det = e[0] * px + e[1] * py + e[2] * pz
    if abs(det) < 1e-12:
        return None
    sx, sy, sz = o[0] - a[0], o[1] - a[1], o[2] - a[2]
    u = (sx * px + sy * py + sz * pz) / det
    if u < -1e-6 or u > 1 + 1e-6:
        return None
    qx, qy, qz = sy * e[2] - sz * e[1], sz * e[0] - sx * e[2], sx * e[1] - sy * e[0]
    v = (d[0] * qx + d[1] * qy + d[2] * qz) / det
    if v < -1e-6 or u + v > 1 + 1e-6:
        return None
    t = (f[0] * qx + f[1] * qy + f[2] * qz) / det
    return t if 0.0 <= t <= 1.0 else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("world")
    ap.add_argument("--near", type=float, default=4.0)
    ap.add_argument("--manifest")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    path = Path(a.world)
    doc = json.loads(path.read_text())
    solids = Solids(doc, gzip.decompress((path.parent / doc["bin"]["file"]).read_bytes()))
    turned = took = 0
    man = json.loads(Path(a.manifest).read_text()) if a.manifest else None
    ms = {}
    for m in (man.get("spawns", []) if man else []):
        ms.setdefault(tuple(round(v * UNIT, 2) for v in m["origin"]), []).append(m)
    for s in doc.get("spawns", []):
        twins = ms.get(tuple(round(v, 2) for v in s["at"]), ())
        cur = solids.clearance(s["at"], s["yaw"])
        if cur < a.near:
            best = max(((solids.clearance(s["at"], y), y) for y in (k * 22.5 - 180.0 for k in range(16))))
            if best[0] > cur and best[0] >= cur * 1.5:   # an eye inside a hull sees nothing anywhere: keep the map's own yaw
                cur, s["yaw"] = best
                for m in twins:
                    m["yaw"] = best[1]
                turned += 1
        for m in twins:    # the importer may have turned it on its own, before the props were solid
            if m.get("yaw", 0.0) != s["yaw"] and cur > WALL and solids.clearance(s["at"], m.get("yaw", 0.0)) <= WALL:
                m["yaw"] = s["yaw"]
                took += 1
    print("%s: %d of %d spawns turned toward open space, %d in the manifest alone" % (path.stem, turned, len(doc.get("spawns", [])), took))
    if (turned or took) and not a.check:
        if turned:
            path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))
        if man:
            Path(a.manifest).write_text(json.dumps(man, indent=1))  # the importer's layout: the game finds `"kind": "arena"` as text
    return 1 if ((turned or took) and a.check) else 0


if __name__ == "__main__":
    sys.exit(main())
