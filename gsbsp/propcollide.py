"""Where a converted map's collision and its drawing disagree: a solid prop nothing collides for, and collision a player
can reach with nothing drawn at it. `propaudit --collision` prints both per map, the coverage report keeps them.

The collision is what the game loads, not the world's own hulls: the legacy document's hull table (`maps/<id>/<id>.json`
and `.bin`), or the horde document's `solid_props` over the world's hulls (`maps/<id>.json`). With neither, the world's
hulls alone.
"""

import json
import math
import os
import re
import struct

from . import phys

CELL = 4.0
NEAR = 0.2          # metres round a hull within which a drawn triangle or prop is what it belongs to
REACH_SIDE = 0.6    # a player stands this near a hull...
REACH_DOWN = 1.8    # ...on ground this far under its bottom, to walk into it
COVER = 0.5         # of a prop's width and depth its collision must span
SPILL = 0.5         # metres a prop's collision may reach past its box
UNSIZED = 1.5
FLAT = 0.35         # a prop lower than this is stepped over: no collision there is not missed
SOLID = (2, 3, 6)
CHEST = 0.7         # metres over a door frame's foot at which its opening is tested
FRAME = re.compile(r"door[a-z_]*frame(?!.*_door)", re.I)     # a door frame's model name, not the leaf that hangs in one
BIG = 6.0           # gs-map boxes no prop wider than this (`solid_max_side`)
QUIET = ("sky", "clip")   # tools-only brushes: the original has them where nothing is drawn too


def table_hulls(manifest, blob):
    """[(lo, hi, kind, is prop)] in metres of a legacy document's hull table."""
    col, out = manifest["collision"], []
    kinds = {i: k for k, rows in (col.get("hull_kinds") or {}).items() for i in rows}
    at, first_prop = col["hull_offset"], col["hull_count"] - col.get("prop_hulls", 0)
    for i in range(col["hull_count"]):
        n = struct.unpack_from("<I", blob, at)[0]
        c = struct.unpack_from("<%df" % (3 * n), blob, at + 4)
        at += 4 + 12 * n
        out.append(([min(c[k::3]) * phys.UNIT for k in range(3)], [max(c[k::3]) * phys.UNIT for k in range(3)],
                    kinds.get(i, "solid"), i >= first_prop))
    return out


def world_hulls(mesh_obj):
    out = []
    for h in mesh_obj.hulls:
        pts = h["points"]
        if pts:
            out.append(([min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)], h.get("kind", "solid"), False))
    return out


def rows_hulls(rows):
    """A horde document's `solid_props` ([x, y, z, sx, sy, sz, yaw]) as upright boxes."""
    out = []
    for x, y, z, sx, sy, sz, yaw in rows:
        c, s = abs(math.cos(math.radians(yaw))), abs(math.sin(math.radians(yaw)))
        hx, hz = (c * sx + s * sz) / 2.0, (s * sx + c * sz) / 2.0
        out.append(([x - hx, y - sy / 2.0, z - hz], [x + hx, y + sy / 2.0, z + hz], "solid", True))
    return out


def prop_box(rec):
    """(lo, hi) of a prop, or None."""
    b = phys._upright(rec)
    return b and ([b[4][0] - b[0], b[2], b[4][2] - b[1]], [b[4][0] + b[0], b[3], b[4][2] + b[1]])


def corners(box):
    """The 8 corners (metres) of a [size, origin, basis x, y, z] box."""
    size, at, *axes = box
    return [tuple(at[i] + sum(s[k] * size[k] / 2.0 * axes[k][i] for k in range(3)) for i in range(3))
            for s in ((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1))]


def inside(box, point, grow=(0.0, 0.0, 0.0)):
    size, at, *axes = box
    d = [point[i] - at[i] for i in range(3)]
    return all(abs(sum(d[i] * axes[k][i] for i in range(3))) < size[k] / 2.0 + grow[k] for k in range(3))


def fills_opening(rec, box):
    """True when `box` lies across the opening of a door frame. The source's frame is open; a stand-in drawn as a closed door is
    not, and its box would seal a doorway the map needs."""
    bounds = rec.get("bounds")
    if not bounds or not FRAME.search(rec.get("model", "").rsplit("/", 1)[-1]):
        return False
    x, y, z = bounds["at"]
    return inside(box, (x, y - bounds["box"][1] / 2.0 + CHEST, z), (0.0, 0.0, 0.0))


def extent(points):
    return [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]


def read_boxes(path, id):
    out, done = {}, False
    with open(path, encoding="utf-8", errors="replace") as log:
        for line in log:
            at = line.find("PROPBOX {")
            if at >= 0:
                row = json.loads(line[at + 8:])
                if row["id"] == id:
                    out[row["prop"]] = row["boxes"]
            done = done or "PROPBOXES failed=0" in line or "PROPBOXES id=%s failed=0" % id in line
    if not done:
        raise ValueError("%s: the prop_boxes run did not finish clean" % path)
    return out


def placed(records, boxes=None):
    """[(lo, hi)] of the props: as the game measured them (`boxes`, read_boxes()), else by prop_box()."""
    out = {i: prop_box(r) for i, r in enumerate(records)}
    out.update({i: extent([p for b in bs for p in corners(b)]) for i, bs in (boxes or {}).items() if bs})
    return [b for b in out.values() if b]


class Grid:
    """(lo, hi) boxes by horizontal cell."""

    def __init__(self, boxes):
        self.cells, self.boxes = {}, boxes
        for i, (lo, hi) in enumerate(boxes):
            for g in self._keys(lo, hi):
                self.cells.setdefault(g, []).append(i)

    @staticmethod
    def _keys(lo, hi):
        return [(x, z) for x in range(int(lo[0] // CELL), int(hi[0] // CELL) + 1)
                for z in range(int(lo[2] // CELL), int(hi[2] // CELL) + 1)]

    def touching(self, lo, hi):
        seen = set()
        for g in self._keys(lo, hi):
            for i in self.cells.get(g, ()):
                if i not in seen:
                    seen.add(i)
                    b = self.boxes[i]
                    if all(b[0][k] <= hi[k] and b[1][k] >= lo[k] for k in range(3)):
                        yield i


def left_out(document):
    """The props a maps repository gives no hull on purpose (bake_prop_hulls.py --leave-out): tools/prop_hulls_leave_out.json."""
    document = os.path.abspath(document)
    id, folder = os.path.splitext(os.path.basename(document))[0], os.path.dirname(os.path.dirname(document))
    for root in (folder, os.path.dirname(folder)):      # maps/<id>.json, or maps/<id>/<id>.json
        p = os.path.join(root, "tools", "prop_hulls_leave_out.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return set(json.load(f).get(id, ()))
    return set()


def bare_props(records, hulls, boxes=None, skip=()):
    """Indices of the solid props with no collision in their place. With the game's own `boxes` a prop is looked for where
    those are (a tree's trunk, a thin rail), and one the game finds too small to collide is not missed. Nor is a door frame
    drawn as a shut door, whose opening the bake leaves free, a physics body, which is solid by itself, or one of `skip`."""
    solid = [h for h in hulls if h[2] != "sky"]
    grid, out = Grid([h[:2] for h in solid]), []
    for i, r in enumerate(records):
        if int(r.get("solid", 0) or 0) not in SOLID or r.get("sky3d") or not r.get("stand_in") or "phys" in r or i in skip:
            continue
        box = prop_box(r)
        mine = (boxes or {}).get(i)
        if mine and any(fills_opening(r, b) for b in mine):
            continue
        if mine:
            box = extent([p for b in mine for p in corners(b)])
        elif mine is not None and box and max(box[1][k] - box[0][k] for k in (0, 2)) <= BIG:
            continue
        if box is None or box[1][1] - box[0][1] < FLAT:
            continue
        lo, hi = box
        mine = []
        for j in grid.touching(lo, hi):
            a, b = solid[j][:2]
            # a floor or wall the prop stands against has its middle outside it, unless it swallows the prop whole
            if all(lo[k] - 0.1 <= (a[k] + b[k]) / 2.0 <= hi[k] + 0.1 for k in range(3)) or \
                    all(a[k] <= (lo[k] + hi[k]) / 2.0 <= b[k] for k in range(3)):
                mine.append((a, b))
        if not mine or any(min(hi[k], max(b[k] for _a, b in mine)) - max(lo[k], min(a[k] for a, _b in mine))
                           < COVER * (hi[k] - lo[k]) for k in (0, 2)):
            out.append(i)
    return out


def _is_face(triangle, lo, hi):
    """Whether a drawn triangle at a hull can be its own face: the floor it stands on and the wall behind it face into it.
    A thin panel's two faces are both near either side, so a triangle is judged against the side it is nearer."""
    a, _b, axis, sign = triangle
    if axis is None:
        return True
    low, high = abs(a[axis] - lo[axis]), abs(a[axis] - hi[axis])
    return not (low <= NEAR and low < high and sign > 0 or high <= NEAR and high < low and sign < 0)


def undrawn(records, hulls, triangles, props=None):
    """Indices of the hulls a player can walk into with nothing drawn at them. `triangles`: `triangles()` of the world,
    `props`: the boxes of its props, when they are known better than prop_box() does."""
    props = [b for b in map(prop_box, records) if b] if props is None else props
    drawn, stand = Grid([t[:2] for t in triangles]), Grid(props + _unsized(records))
    out = []
    for i, (lo, hi, kind, _prop) in enumerate(hulls):
        if kind == "sky":
            continue
        a, b = [v - NEAR for v in lo], [v + NEAR for v in hi]
        if next(stand.touching(a, b), None) is not None or any(_is_face(triangles[j], lo, hi) for j in drawn.touching(a, b)):
            continue
        if next(drawn.touching([lo[0] - REACH_SIDE, lo[1] - REACH_DOWN, lo[2] - REACH_SIDE],
                               [hi[0] + REACH_SIDE, hi[1], hi[2] + REACH_SIDE]), None) is not None:
            out.append(i)
    return out


def triangles(mesh_obj):
    """[(lo, hi, axis, sign)] of the drawn triangles; `axis` (with the way it faces) of one lying flat across an axis."""
    out = []
    for s in mesh_obj.surfaces:
        v = s.verts
        for i in range(0, len(s.index or ()) - 2, 3):
            t = [v[s.index[i + j]][0] for j in range(3)]
            lo, hi = [min(p[k] for p in t) for k in range(3)], [max(p[k] for p in t) for k in range(3)]
            axis = next((k for k in range(3) if hi[k] - lo[k] < 0.02), None)
            out.append((lo, hi, axis, 0 if axis is None else v[s.index[i]][1][axis]))
    return out


def _unsized(records):
    """A box round each prop whose record names no size: something is drawn there, its extent is not known here."""
    return [([v - UNSIZED for v in r["at"]], [v + UNSIZED for v in r["at"]]) for r in records if prop_box(r) is None]


def oversized(records, hulls, props=None):
    """Indices of the prop hulls that reach more than SPILL past every prop they stand at. `props` as in undrawn()."""
    props = [b for b in map(prop_box, records) if b] if props is None else props
    grid, unsized, out = Grid(props), Grid(_unsized(records)), []
    for i, (lo, hi, _kind, prop) in enumerate(hulls):
        if prop and next(unsized.touching(lo, hi), None) is None:
            near = [props[j] for j in grid.touching(lo, hi)]
            if near and all(max(max(a[k] - lo[k], hi[k] - b[k]) for k in range(3)) > SPILL for a, b in near):
                out.append(i)
    return out


def document_of(world_path):
    """The game document beside a world: maps/<id>/<id>.json, or maps/<id>.json. None without one."""
    id = os.path.splitext(os.path.basename(world_path))[0]
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(world_path))))
    for p in (os.path.join(root, "maps", id, id + ".json"), os.path.join(root, "maps", id + ".json")):
        if os.path.exists(p):
            return p
    return None


def audit(world_path, document=None, boxes=None):
    """{"solid_props", "props_without_collision", "undrawn_collision", "undrawn_props", "undrawn_clip", "oversized_props", "bodies", "bare", "ghosts"}.
    `boxes`: a tools/prop_boxes.gd log of the world, which knows the props' true extent."""
    from . import mesh
    with open(world_path, encoding="utf-8") as f:
        world = json.load(f)
    obj = mesh.read(os.path.splitext(world_path)[0])[1]
    document = document or document_of(world_path)
    hulls = None
    if document:
        with open(document, encoding="utf-8") as f:
            doc = json.load(f)
        if "hull_count" in (doc.get("collision") or {}):
            with open(document[:-len(".json")] + ".bin", "rb") as f:
                hulls = table_hulls(doc, f.read())
        else:
            hulls = world_hulls(obj) + rows_hulls(doc.get("solid_props") or ())
    hulls = world_hulls(obj) if hulls is None else hulls
    records = world.get("props", [])
    boxes = read_boxes(boxes, os.path.splitext(os.path.basename(world_path))[0]) if boxes else None
    props = placed(records, boxes)
    bare, ghosts = bare_props(records, hulls, boxes, left_out(document) if document else ()), undrawn(records, hulls, triangles(obj), props)
    loud = [i for i in ghosts if hulls[i][2] not in QUIET]
    return {"solid_props": sum(int(r.get("solid", 0) or 0) in SOLID for r in records), "bodies": sum("phys" in r for r in records),
            "props_without_collision": len(bare), "undrawn_collision": len(loud), "undrawn_props": sum(hulls[i][3] for i in loud),
            "undrawn_clip": len(ghosts) - len(loud), "oversized_props": len(oversized(records, hulls, props)),
            "bare": bare, "ghosts": loud}
