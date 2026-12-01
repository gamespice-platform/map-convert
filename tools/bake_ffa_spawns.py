#!/usr/bin/env python3 -P
"""Bake free-for-all spawn sites onto a map, so the game finds them in the manifest instead of searching the floor at load.

    tools/bake_ffa_spawns.py <maps/<id>/<id>.json> <worlds/<id>/<id>.json> [--target 80] [--check]

The game's runtime top-up (GSSpawnWalkableFloor in gs-spawn) floods outward from the map's own spawns
over floor a player can step between, keeps a spot only where a standing player fits, the ground is level and there is open space
to look onto, and picks them furthest-first until no spot is more than --min-gap from a site. This does the same over the world's
own solid hulls and solid props (the collision the game loads, no source BSP needed) and writes the result, in the order picked, as
`ffa_spawns` in both documents: the manifest (`origin` in genre units, `yaw` degrees, like `spawns`) and the world (`at` in metres).
They stay out of `spawns`, so a team mode never sees them. The game serves them first and searches at load
only for what a server asks beyond them, and for hurt volumes it filters them against.

--target is the number of sites a map should reach with its own spawns counted (the game's 5 per player for 16 players = 80; 0
removes the key). A map whose own spawns mostly sit on no hull (an outdoor level whose ground is a terrain mesh, like gg-woods,
gg-canyon, gg-punishment: the world carries only clip, sky and glass hulls) has no floor to flood, so nothing is baked and
the game's runtime top-up, which reads the loaded ground, is the right answer for it. Axes and units as the manifest: Godot, yaw 0 looks down -z. --check reports and exits 1 when the files would change.
"""
import argparse
import gzip
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from face_world_spawns import Solids  # noqa: E402

SCALE = 0.01905
CELL, STEP_H, HEAD, CLEAR, OPEN_MIN, OPEN_RANGE, MIN_GAP, MAX_CELLS = 1.0, 1.0, 1.9, 1.0, 4.0, 20.0, 2.0, 250000
MIN_SEATED = 8    # own spawns that must sit on the world's hulls (and a quarter of them) before a bake is trusted
PROBE = 0.1       # metres between samples down a column or along a short ray
LOOK = 0.25       # metres between samples along the open-space look


class Floor:
    """The runtime's walkable-floor search over a `Solids` model, in metres."""

    def __init__(self, solids, lo, hi, cell=CELL, max_cells=MAX_CELLS):
        self.s = solids
        self.step = max(cell, 0.25, math.sqrt(max(hi[0] - lo[0], 1.0) * max(hi[2] - lo[2], 1.0) / max_cells))
        self.o = (lo[0], lo[2])
        self.nx = max(int(math.ceil((hi[0] - lo[0]) / self.step)), 1)
        self.nz = max(int(math.ceil((hi[2] - lo[2]) / self.step)), 1)
        self.y = {}
        self.top = hi[1]
        self.unseated = 0     # seeds that found no floor under them
        self.seated = 0       # seeds that did

    def blocked(self, a, b, every=PROBE):
        d = math.dist(a, b)
        n = max(int(d / every), 1)
        return any(self.s.solid((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, a[2] + (b[2] - a[2]) * k / n)) for k in range(n + 1))

    def drop(self, x, z, from_y, reach):
        """Height of the first solid met going down from `from_y` for `reach` metres, or None (also None when it starts inside solid)."""
        if self.s.solid((x, from_y, z)):
            return None
        n = int(reach / PROBE)
        for k in range(1, n + 1):
            if self.s.solid((x, from_y - k * PROBE, z)):
                return from_y - (k - 0.5) * PROBE
        return None

    def floor_at(self, x, z, from_y):
        """The floor height under (x, z) within a step of `from_y`, level enough and with head room; else None."""
        y = self.drop(x, z, from_y + STEP_H, 2 * STEP_H)
        if y is None:
            return None
        for dx, dz in ((0.25, 0.0), (0.0, 0.25)):
            a = self.drop(x + dx, z + dz, y + 0.5, 1.0)
            if a is None or abs(a - y) / 0.25 > 1.0:     # steeper than the 0.7 normal the walk allows
                return None
        if self.blocked((x, y + 0.1, z), (x, y + HEAD, z)):
            return None
        return y

    def cell_of(self, x, z):
        ix, iz = int((x - self.o[0]) / self.step), int((z - self.o[1]) / self.step)
        return iz * self.nx + ix if 0 <= ix < self.nx and 0 <= iz < self.nz else -1

    def centre(self, ci):
        return (self.o[0] + (ci % self.nx + 0.5) * self.step, self.y[ci], self.o[1] + (ci // self.nx + 0.5) * self.step)

    def flood(self, seeds):
        queue = []
        for sx, sy, sz in seeds:
            ci = self.cell_of(sx, sz)
            if ci < 0 or ci in self.y:
                continue
            fy = self.floor_at(sx, sz, sy)
            if fy is None:
                # a spawn on floor the hulls do not carry (drawn mesh, a displacement) or inside a solid prop's column: nothing
                # to flood from there, and a cell made up under it would grow sites over air
                self.unseated += 1
                continue
            self.seated += 1
            self.y[ci] = fy
            queue.append(ci)
        head = 0
        while head < len(queue):
            ci = queue[head]
            head += 1
            ix, iz = ci % self.nx, ci // self.nx
            c0 = self.centre(ci)
            for jx, jz in ((ix + 1, iz), (ix - 1, iz), (ix, iz + 1), (ix, iz - 1)):
                if jx < 0 or jz < 0 or jx >= self.nx or jz >= self.nz or (jz * self.nx + jx) in self.y:
                    continue
                x, z = self.o[0] + (jx + 0.5) * self.step, self.o[1] + (jz + 0.5) * self.step
                y1 = self.floor_at(x, z, c0[1])
                if y1 is None or self.blocked((c0[0], c0[1] + 0.5, c0[2]), (x, y1 + 0.5, z)):
                    continue
                self.y[jz * self.nx + jx] = y1
                queue.append(jz * self.nx + jx)
        return queue

    def validate(self, at, clearance=CLEAR, open_min=OPEN_MIN):
        """The yaw (degrees, 0 looks down -z) a site at `at` should face, or None when it is no place to stand."""
        for k in range(8):
            a = math.tau * k / 8
            out = (math.cos(a), 0.0, math.sin(a))
            for h in (0.4, 0.9, 1.7):
                p = (at[0], at[1] + h, at[2])
                if self.blocked(p, (p[0] + out[0] * clearance, p[1], p[2] + out[2] * clearance)):
                    return None
            ex, ez = at[0] + out[0] * clearance * 0.7, at[2] + out[2] * clearance * 0.7
            g = self.drop(ex, ez, at[1] + STEP_H * 0.5, STEP_H * 1.5)
            if g is None or abs(g - at[1]) > STEP_H * 0.5:
                return None
        eye = (at[0], at[1] + 1.6, at[2])
        longest, yaw = 0.0, None
        for k in range(16):
            a = math.tau * k / 16
            dx, dz = math.cos(a), math.sin(a)
            length = OPEN_RANGE
            d = LOOK
            while d <= OPEN_RANGE:
                if self.s.solid((eye[0] + dx * d, eye[1], eye[2] + dz * d)):
                    length = d
                    break
                d += LOOK
            if length > longest:
                longest, yaw = length, math.degrees(math.atan2(-dx, -dz))
        return yaw if longest >= open_min else None

    def sample(self, need, existing, min_gap=MIN_GAP):
        """Up to `need` [(x, y, z, yaw)], furthest from `existing` and from each other first."""
        cells = self.flood(existing)
        spots = [self.centre(ci) for ci in cells]
        near = [min((((s[0] - e[0]) ** 2 + (s[1] - e[1]) ** 2 + (s[2] - e[2]) ** 2) for e in existing), default=math.inf) for s in spots]
        dead = [False] * len(spots)
        out = []
        gap2 = min_gap * min_gap
        while len(out) < need:
            best, best_d = -1, -1.0
            for i, d in enumerate(near):
                if d > best_d and not dead[i]:
                    best, best_d = i, d
            if best < 0 or best_d <= gap2:
                break
            yaw = self.validate(spots[best])
            if yaw is None:
                dead[best] = True
                continue
            at = spots[best]
            out.append((at[0], at[1], at[2], yaw))
            for i, s in enumerate(spots):
                near[i] = min(near[i], (s[0] - at[0]) ** 2 + (s[1] - at[1]) ** 2 + (s[2] - at[2]) ** 2)
        return out


def bake(manifest, world, blob, target):
    """The `ffa_spawns` (manifest rows, world rows) for a map, and how many cells the floor had."""
    solids = Solids(world, blob)
    if not solids.hulls or target <= 0:
        return [], [], 0
    own = [tuple(v * SCALE for v in s["origin"]) for s in manifest.get("spawns") or []]
    need = target - len(own)
    if need <= 0:
        return [], [], 0
    lo = [min(h[0][a] for h in solids.hulls) for a in range(3)]
    hi = [max(h[1][a] for h in solids.hulls) for a in range(3)]
    floor = Floor(solids, lo, hi)
    made = floor.sample(need, own)
    if floor.seated < max(MIN_SEATED, (len(own) + 3) // 4):
        # most of the floor is drawn mesh or displacement the world's hulls do not carry (an outdoor map, gg-woods: terrain with
        # only clip, sky and glass hulls): a flood from the few spawns that do sit on hulls would cover a corner and leave the
        # game's top-up to find the rest anyway, so the runtime search stays right for it
        print("  floor under %d of %d own spawns in the world's hulls (need %d); nothing baked, the game searches at load" % (
            floor.seated, len(own), max(MIN_SEATED, (len(own) + 3) // 4)), file=sys.stderr)
        return [], [], len(floor.y)
    rows = [{"origin": [round(x / SCALE, 1), round(y / SCALE, 1), round(z / SCALE, 1)], "yaw": round(yaw, 1)} for x, y, z, yaw in made]
    wrows = [{"at": [round(x, 4), round(y, 4), round(z, 4)], "yaw": round(yaw, 1)} for x, y, z, yaw in made]
    return rows, wrows, len(floor.y)


def apply(doc, key, rows):
    if rows:
        doc[key] = rows
    else:
        doc.pop(key, None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest")
    ap.add_argument("world")
    ap.add_argument("--target", type=int, default=80)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    mpath, wpath = Path(a.manifest), Path(a.world)
    manifest, world = json.loads(mpath.read_text()), json.loads(wpath.read_text())
    blob = gzip.decompress((wpath.parent / world["bin"]["file"]).read_bytes())
    rows, wrows, cells = bake(manifest, world, blob, a.target)
    before = (manifest.get("ffa_spawns"), world.get("ffa_spawns"))
    apply(manifest, "ffa_spawns", rows)
    apply(world, "ffa_spawns", wrows)
    changed = before != (manifest.get("ffa_spawns"), world.get("ffa_spawns"))
    print("%s: %d own spawns, %d floor cells, %d sites baked toward %d%s" % (
        wpath.stem, len(manifest.get("spawns") or []), cells, len(rows), a.target, "" if changed else " (unchanged)"))
    if changed and not a.check:
        mpath.write_text(json.dumps(manifest, indent=1))
        wpath.write_text(json.dumps(world, sort_keys=True, separators=(",", ":")))
    return 1 if (changed and a.check) else 0


if __name__ == "__main__":
    sys.exit(main())
