"""How every prop of a converted world is drawn, against the size of the model it stands for.

`bsp.py propaudit <world manifest | dir>...` reads each converted world's `props` and works out, per record,
what the runtime (gs-map `mesh_props.gd`) draws:

- `box` records are neutral blocks (a measured model with no stand-in);
- a `lib/<id>` stand-in is the library model at its manifest dims (`$GS_MODEL_LIBRARY/manifest.tsv`); a missing
  library model is drawn as a grey block of the record's `collide`/`bounds`, else `size` x size/2 x size/2;
- any other stand-in is a gs-map prop (`addons/gs_map/props/<id>.glb`, `$GS_MAP_PROPS`) at its glb bounds;

times `scale`, then times `size / longest side` when the record has a `size`. That drawn box is compared with the
source model's measured box: the record's `bounds` when it has one, else `rules/models/model_dims.tsv` times `scale`.

A prop is off-scale when the ratio of drawn to source longest side is outside [--low, --high] (default 0.8 to 1.25)
and an outlier when it is over --outlier times (default 10) either way; it is distorted when, side for side (both
boxes sorted, the longest sides made equal), one of the shorter sides is more than --distort times (default 2.5) its
partner. Each off-scale record gets a cause:

- `native`: no `size`, so the stand-in is drawn at its own size (a gs-map prop or library model of another scale);
- `picks`: the `size` (from rules/models/picks.tsv or the shape match) disagrees with the measured source;
- `modelscale`: the record's `scale` is not 1 and the source size is only known unscaled;
- `standin`: the stand-in's own proportions (the longest side fits, the rest does not).

Then how each record sits against the original placement (model_dims.tsv, the MDL's own box, is the truth):

- `bounds_off`: the record's `bounds`/`collide` box differs from the model's box (times `scale`, turned by `tilt`) by
  more than --bounds-tol (default 2%) on a side: the converter's placement sum is wrong;
- `lifted`: no `bounds`/`collide`, so the runtime stands the stand-in on the model origin, and the model's bottom is
  more than --lift-tol (default 0.08 m) off its origin: drawn floating (or sunk) by that much;
- `tilted` and `skinned`: records whose original is pitched or rolled (`tilt`) or not on skin 0 (`skin`); the runtime
  draws stand-ins upright in their own colours, so these count what it leaves out;
- with `--support`, each world's `.bin` (its collision hulls and surfaces) and its other props' boxes are read and a
  prop is `floating` when nothing holds its drawn bottom (within --lift-tol at five points; a base sunk into terrain
  up to 0.5 m holds) but the original's bottom was held, and `hung` when the original was not held either (a bird, a
  sign: the map's own, not an error). A prop whose top touches a ceiling or a solid prop is mounted and neither.

`underfilled` counts the records the game's own fit into the measured box (`propfit.py`) leaves with a side under 60% of the
original's; `--worst-per-map N` lists them by model with a place to look at.

`--collision` counts instead where collision and drawing disagree (`propcollide.py`): solid props nothing collides
for, and reachable hulls with nothing drawn at them. `--boxes DIR` reads the boxes `tools/prop_boxes.gd` measured
(without it they are estimated), `--ratchet` fails a map that got worse than its coverage report and records a better
count, `--max-bare N` and `--max-undrawn N` fail a map that is over.

`--json PATH` writes every map's numbers and the flagged records; `--max-outliers N`, `--max-blobs N` and
`--max-offscale-share F`, `--max-bounds-off N`, `--max-lifted N` and `--max-floating N` make the command exit 1 when a map is over (0 turns each check off; none is on by default).
"""

import glob
import json
import math
import os
import struct
import sys

from . import modeldims, modelmap, modelparts, propfit, props as _props

LOW, HIGH, OUTLIER, DISTORT = 0.8, 1.25, 10.0, 2.5
BOUNDS_TOL, LIFT_TOL, SINK = 0.02, 0.08, 0.5
MIN_SIDE = 0.05  # a source side under this is a decal or a sprite; its ratio says nothing
UNMAPPED = ("placeholder_box", "measured_box")
LABELS = UNMAPPED + ("detail", "dropped", "skybox")


def props_dir():
    env = os.environ.get("GS_MAP_PROPS")
    if env:
        return env
    cand = os.path.expanduser("~/godot/gs-map/addons/gs_map/props")
    return cand if os.path.isdir(cand) else ""


def _mat(node):
    if "matrix" in node:
        m = node["matrix"]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    t = node.get("translation", [0, 0, 0])
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    s = node.get("scale", [1, 1, 1])
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][0] * s[0], r[i][1] * s[1], r[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def gltf_json(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] == b"glTF":
        n = struct.unpack_from("<I", data, 12)[0]
        return json.loads(data[20:20 + n])
    return json.loads(data)


def gltf_dims(path):
    """The (x, y, z) size of a glTF's meshes in scene space (accessor min/max through each node's transform), or None."""
    try:
        g = gltf_json(path)
    except (OSError, ValueError):
        return None
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    nodes = g.get("nodes", [])
    scenes = g.get("scenes") or [{"nodes": list(range(len(nodes)))}]
    scene = scenes[g.get("scene", 0)]

    def walk(i, parent):
        node = nodes[i]
        m = _mul(parent, _mat(node))
        if "mesh" in node:
            for prim in g["meshes"][node["mesh"]].get("primitives", []):
                acc = g["accessors"][prim["attributes"]["POSITION"]]
                if "min" not in acc:
                    continue
                for cx in (acc["min"][0], acc["max"][0]):
                    for cy in (acc["min"][1], acc["max"][1]):
                        for cz in (acc["min"][2], acc["max"][2]):
                            p = [m[r][0] * cx + m[r][1] * cy + m[r][2] * cz + m[r][3] for r in range(3)]
                            for k in range(3):
                                lo[k], hi[k] = min(lo[k], p[k]), max(hi[k], p[k])
        for c in node.get("children", []):
            walk(c, m)

    ident = [[1 if i == j else 0 for j in range(4)] for i in range(4)]
    for i in scene.get("nodes", []):
        walk(i, ident)
    if lo[0] == math.inf:
        return None
    return tuple(hi[k] - lo[k] for k in range(3))


class StandIns:
    """Native (x, y, z) dims of every stand-in id, read once."""

    def __init__(self, lib_root=None, props=None):
        self.props = props if props is not None else props_dir()
        self.lib = {}
        try:
            for row in modelmap.manifest(lib_root):
                self.lib[row["id"]] = row["dims"]
        except OSError:
            pass
        self.cache = {}
        self.table = load_standin_dims()

    def dims(self, ident):
        if ident in self.cache:
            return self.cache[ident]
        out = None
        if ident.startswith("lib/"):
            # a block made to measure is generated, not a library row; its id says its size
            out = self.lib.get(ident[4:]) or propfit.own_dims(ident)
        elif self.props:
            for ext in (".glb", ".gltf"):
                p = os.path.join(self.props, ident + ext)
                if os.path.isfile(p):
                    out = gltf_dims(p)
                    break
        if out is None and not ident.startswith("lib/"):
            out = self.table.get(ident)
        self.cache[ident] = out
        return out


STANDIN_DIMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "standin_dims.tsv")


def load_standin_dims(path=STANDIN_DIMS):
    """{stand-in id: (x, y, z)} from the checked-in `gsbsp/standin_dims.tsv` (`bsp.py propaudit --write-standin-dims`)."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                c = line.rstrip("\n").split("\t")
                out[c[0]] = tuple(float(v) for v in c[1:4])
    except OSError:
        pass
    return out


def write_standin_dims(props, path=STANDIN_DIMS):
    """Measures every gs-map prop glb under `props` and writes the table the converter's fit pass reads."""
    rows = []
    for root, _dirs, files in os.walk(props):
        for fn in files:
            if fn.endswith((".glb", ".gltf")):
                full = os.path.join(root, fn)
                d = gltf_dims(full)
                if d:
                    rows.append((os.path.splitext(os.path.relpath(full, props))[0].replace(os.sep, "/"), d))
    if not rows:
        raise SystemExit("propaudit: no prop glbs under %r" % props)
    rows.sort()
    with open(path, "w", encoding="utf-8") as f:
        f.write("# stand-in id<TAB>x<TAB>y<TAB>z: the native drawn size in metres (Godot axes) of every gs-map prop "
                "(addons/gs_map/props/<id>.glb). Written by `bsp.py propaudit --write-standin-dims --props DIR`; read by "
                "the converter's prop fit pass (standins.fit_prop) and by propaudit when the props folder is not at hand.\n")
        for ident, d in rows:
            f.write("%s\t%.3f\t%.3f\t%.3f\n" % (ident, d[0], d[1], d[2]))
    return len(rows)


def source_box(rec, dims_tbl):
    """The measured (x, y, z) box of the source model, and where it came from."""
    b = rec.get("bounds") or rec.get("collide")
    if isinstance(b, dict) and b.get("box"):
        return tuple(float(v) for v in b["box"]), "bounds"
    row = dims_tbl.get(rec.get("model", ""))
    if row:
        s = float(rec.get("scale", 1.0))
        return tuple((row[1][k] - row[0][k]) * s for k in range(3)), "model_dims"
    return None, ""


def drawn(rec, native):
    """The (x, y, z) box the runtime draws for a record whose stand-in measures `native` (mesh_props.gd _place_prop)."""
    s = float(rec.get("scale", 1.0))
    size = float(rec.get("size", 0.0))
    longest = max(native) if native else 0.0
    k = s * (size / longest if size > 0 and longest > 0.001 else 1.0)
    return tuple(v * k for v in native)


def judge(rec, src, out, low=LOW, high=HIGH, outlier=OUTLIER, distort=DISTORT):
    """(ratio, flags, cause) for one record's source and drawn boxes; ratio None when the source is too small to say."""
    ls, ld = max(src), max(out)
    if ls < MIN_SIDE or ld <= 0:
        return None, [], ""
    ratio = ld / ls
    flags = []
    if ratio < low or ratio > high:
        flags.append("offscale")
    if ratio >= outlier or ratio <= 1.0 / outlier:
        flags.append("outlier")
    ss, so = sorted(src), sorted(out)
    for a, b in zip(ss[:2], so[:2]):
        if a >= MIN_SIDE and b > 0 and max(b / (a * ratio), a * ratio / b) > distort:
            flags.append("distorted")
            break
    cause = ""
    if "offscale" in flags:
        if float(rec.get("scale", 1.0)) != 1.0 and not rec.get("bounds"):
            cause = "modelscale"
        elif not rec.get("size"):
            cause = "native"
        else:
            cause = "picks"
    elif "distorted" in flags:
        cause = "standin"
    return ratio, flags, cause


def model_box(rec, dims_tbl):
    """(lo, hi) of the record's model from model_dims.tsv, times `scale` and turned by `tilt`, relative to its origin
    in the yaw's frame (metres, Godot axes), or None for a model with no row."""
    row = dims_tbl.get(rec.get("model", ""))
    if not row:
        return None
    k = float(rec.get("scale", 1.0))
    lo, hi = [v * k for v in row[0]], [v * k for v in row[1]]
    if rec.get("tile"):   # one of a row (propfit.tile): its share of the model's length
        _, n, axis = rec["tile"]
        mid, half = (lo[axis] + hi[axis]) / 2, (hi[axis] - lo[axis]) / 2 / n
        lo[axis], hi[axis] = mid - half, mid + half
    t = rec.get("tilt") or rec.get("part_tilt")
    if t and (t[0] or t[1]):
        lo, hi = _props.turned_box(_props.tilt_godot(t[0], t[1]), lo, hi)
    return lo, hi


def part_of(rec, parts):
    """The model's rows of model_parts.tsv when `rec` is one block of a combined model (standins._part_record), else None."""
    if not (rec.get("shape") and str(rec.get("stand_in", "")).startswith("lib/own_box_")):
        return None
    return parts.get(rec.get("model", "")) or None


def is_part(box, rows, scale=1.0, tilt=None, tol=BOUNDS_TOL):
    """True when `box` is the size of one of the model's blocks, as the record writes it (centimetres, 2 cm at least)."""
    for _centre, dims in rows:
        want = [v * scale for v in dims]
        if tilt:   # the placement's pitch and roll turn the block's box, as _part_record did
            lo, hi = _props.turned_box(_props.tilt_godot(*tilt), [-v / 2.0 for v in want], [v / 2.0 for v in want])
            want = [h - l for l, h in zip(lo, hi)]
        want = [max(v, 0.02) for v in want]
        if all(abs(g - w) <= max(tol * w, 0.0051) for g, w in zip(box, want)):
            return True
    return False


def placement(rec, dims_tbl, bounds_tol=BOUNDS_TOL, lift_tol=LIFT_TOL, parts=None):
    """(flags, drawn bottom, source bottom) of how a stand-in record sits against the original placement (see the module
    docstring); the bottoms are world heights, None when unknown."""
    flags = []
    if rec.get("tilt"):
        flags.append("tilted")
    if rec.get("skin"):
        flags.append("skinned")
    mb = model_box(rec, dims_tbl)
    src = None if mb is None else rec["at"][1] + mb[0][1]
    b = rec.get("bounds") or rec.get("collide")
    if isinstance(b, dict) and b.get("box"):
        bottom = b["at"][1] - b["box"][1] / 2.0   # GSMapPropFit puts the drawn bottom on the box's
        rows = part_of(rec, parts or {})
        if rows:   # one piece of a combined model is held to that piece's size, not to the whole model's
            if not is_part(b["box"], rows, float(rec.get("part_scale", 1.0)), rec.get("part_tilt"), bounds_tol):
                flags.append("bounds_off")
        elif mb is not None:
            want = [hi - lo for lo, hi in zip(*mb)]
            if any(w >= MIN_SIDE and abs(g - w) > bounds_tol * w for g, w in zip(b["box"], want)):
                flags.append("bounds_off")
        return flags, bottom, bottom   # the box is the original's: its bottom is the original's bottom
    bottom = rec["at"][1]
    if src is not None and abs(src - bottom) > lift_tol:
        flags.append("lifted")
    return flags, bottom, bottom if src is None else src


def audit_doc(doc, name, stand, dims_tbl, low=LOW, high=HIGH, outlier=OUTLIER, distort=DISTORT, bounds_tol=BOUNDS_TOL,
              lift_tol=LIFT_TOL, support=None, parts=None):
    parts = modelparts.load() if parts is None else parts
    props = doc.get("props", [])
    out = {"map": name, "props": len(props), "boxes": 0, "lib": 0, "lib_unbounded": 0, "kit": 0, "kit_missing": 0, "lib_missing": 0,
           "measured": 0, "unmeasured": 0, "offscale": 0, "outliers": 0, "distorted": 0, "causes": {}, "worst": [], "unmapped_models": {},
           "licence": {}, "bounds_off": 0, "lifted": 0, "tilted": 0, "skinned": 0, "floating": 0, "hung": 0, "placed": [],
           "fitted": 0, "underfilled": 0, "poor": []}
    for m in doc.get("licence", {}).get("models", []):
        label = m["stand_in"] if m["stand_in"] in LABELS else "stand_in"
        out["licence"][label] = out["licence"].get(label, 0) + m["count"]
        if m["stand_in"] in UNMAPPED:
            out["unmapped_models"][m["model"]] = m["count"]
    rows = []
    for rec in props:
        sid = rec.get("stand_in")
        if not sid:
            if rec.get("box"):
                out["boxes"] += 1
            continue
        if not rec.get("sky3d") and rec.get("follows") is None:
            _placed(out, rec, sid, dims_tbl, bounds_tol, lift_tol, support, parts)
        lib = sid.startswith("lib/")
        out["lib" if lib else "kit"] += 1
        if lib and not rec.get("bounds") and not rec.get("collide"):
            out["lib_unbounded"] += 1
        native = stand.dims(sid)
        if native is None:
            out["lib_missing" if lib else "kit_missing"] += 1
            continue
        got = propfit.record_fit(rec, native)
        if got and got[2] is not None:
            out["fitted"] += 1
            if got[2] < propfit.UNDERFILLED:
                out["underfilled"] += 1
                out["poor"].append({"model": rec.get("model", ""), "stand_in": sid, "at": [round(v, 2) for v in rec["at"]], "fill": round(got[2], 3),
                                    "source": [round(v, 2) for v in propfit.source_box(rec)["box"]], "drawn": [round(v, 2) for v in got[0]]})
        src, how = source_box(rec, dims_tbl)
        if src is None:
            out["unmeasured"] += 1
            continue
        out["measured"] += 1
        d = drawn(rec, native)
        ratio, flags, cause = judge(rec, src, d, low, high, outlier, distort)
        if ratio is None:
            continue
        for fl, key in (("offscale", "offscale"), ("outlier", "outliers"), ("distorted", "distorted")):
            if fl in flags:
                out[key] += 1
        if cause:
            out["causes"][cause] = out["causes"].get(cause, 0) + 1
        if flags:
            rows.append({"model": rec.get("model", ""), "stand_in": sid, "at": rec.get("at"), "ratio": round(ratio, 3), "flags": flags,
                         "cause": cause, "source": [round(v, 3) for v in src], "source_from": how, "drawn": [round(v, 3) for v in d],
                         "size": rec.get("size"), "scale": rec.get("scale", 1.0)})
    rows.sort(key=lambda r: -abs(math.log(max(r["ratio"], 1e-6))))
    out["worst"] = rows
    # what a visitor notices first: the metres missing, not the share of a door knob
    out["poor"].sort(key=lambda r: -max(a - b for a, b in zip(r["source"], r["drawn"])))
    out["blobs"] = out["boxes"] + out["lib_missing"] + out["kit_missing"]
    return out


def _placed(out, rec, sid, dims_tbl, bounds_tol, lift_tol, support, parts=None):
    flags, bottom, src = placement(rec, dims_tbl, bounds_tol, lift_tol, parts)
    if support is not None:
        # a lamp or sign hung from a ceiling is held from above
        if not support.holds(rec, bottom, lift_tol) and not support.mounted(rec, lift_tol):
            flags.append("floating" if support.holds(rec, src, lift_tol) else "hung")
    for fl in flags:
        out[fl] += 1
    if set(flags) & {"bounds_off", "lifted", "floating"}:
        out["placed"].append({"model": rec.get("model", ""), "stand_in": sid, "at": rec.get("at"), "flags": flags,
                              "off": round(bottom - src, 3)})


class Support:
    """What holds a prop up in one converted world: its collision hulls, its walkable surfaces (displacements and
    collide meshes; a hull is only a brush) and the solid boxes of its props."""

    CELL = 4.0

    def __init__(self, mesh_obj, props):
        from . import audit
        boxes = []
        for r in props:
            # a solid prop with only bounds still collides: the game fits its stand-in into them
            b = (r.get("collide") or r.get("bounds")) if r.get("solid") else None
            if "box" in r and r.get("solid"):
                b = {"box": r["box"], "at": r["at"], "yaw": r.get("yaw", 0.0)}
            if isinstance(b, dict) and b.get("box"):
                boxes.append({"at": b["at"], "size": b["box"], "yaw": b.get("yaw", 0.0)})
        self.parts = audit.Union(audit.Hulls(mesh_obj.hulls), audit.Boxes(boxes))
        self.tris = {}
        for srf in mesh_obj.surfaces:
            if not (srf.collide or srf.displacement) or not srf.index:
                continue
            for i in range(0, len(srf.index) - 2, 3):
                t = [srf.verts[srf.index[i + j]][0] for j in range(3)]
                for g in self._cells(t):
                    self.tris.setdefault(g, []).append(t)

    def _cells(self, t):
        c = self.CELL
        x0, x1 = min(p[0] for p in t), max(p[0] for p in t)
        z0, z1 = min(p[2] for p in t), max(p[2] for p in t)
        return [(gx, gz) for gx in range(int(x0 // c), int(x1 // c) + 1) for gz in range(int(z0 // c), int(z1 // c) + 1)]

    def _surface(self, x, y, z, depth, sink=0.02):
        for a, b, c in self.tris.get((int(x // self.CELL), int(z // self.CELL)), ()):
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-9:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            if u < -1e-6 or v < -1e-6 or u + v > 1 + 1e-6:
                continue
            h = u * a[1] + v * b[1] + (1 - u - v) * c[1]
            if y - depth <= h <= y + sink:
                return True
        return False

    def mounted(self, rec, tol):
        """Whether a ceiling or a solid prop touches the top of the record's box."""
        b = rec.get("bounds") or rec.get("collide")
        if not (isinstance(b, dict) and b.get("box")):
            return False
        x, top, z = b["at"][0], b["at"][1] + b["box"][1] / 2, b["at"][2]
        return self.parts.contains(x, top + tol / 2, z, tol / 2)

    def holds(self, rec, bottom, tol):
        """Whether anything is under the record's footprint at height `bottom` (centre and four points inside)."""
        b = rec.get("bounds") or rec.get("collide")
        if isinstance(b, dict) and b.get("box"):
            cx, cz, sx, sz, yaw = b["at"][0], b["at"][2], b["box"][0], b["box"][2], b.get("yaw", 0.0)
            # a base set into terrain (tree roots, a rock) stands; a hull already counts one sunk into a brush
            sink = max(0.02, min(SINK, b["box"][1] / 2))
        else:
            cx, cz, sx, sz, yaw, sink = rec["at"][0], rec["at"][2], 0.2, 0.2, 0.0, 0.02
        a = math.radians(yaw)
        ca, sa = math.cos(a), math.sin(a)
        for fx, fz in ((0, 0), (0.4, 0.4), (-0.4, 0.4), (0.4, -0.4), (-0.4, -0.4)):
            lx, lz = fx * sx, fz * sz
            x, z = cx + lx * ca + lz * sa, cz - lx * sa + lz * ca
            # a hair below the bottom, so the prop's own box (its bottom at `bottom`) does not hold itself up
            if self.parts.ground(x, bottom - 0.03, z, tol) or self._surface(x, bottom, z, tol, sink):
                return True
        return False


def audit_world(path, stand, dims_tbl, support=False, **kw):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    sup, why = None, ""
    if support:
        from . import mesh
        try:
            sup = Support(mesh.read(os.path.splitext(path)[0])[1], doc.get("props", []))
        except (OSError, ValueError) as e:   # no .bin, or a stale one: the placement checks still run
            why = str(e)
    out = audit_doc(doc, os.path.splitext(os.path.basename(path))[0], stand, dims_tbl, support=sup, **kw)
    if why:
        out["support_skipped"] = why
        print("propaudit: %s: support not checked: %s" % (out["map"], why), file=sys.stderr)
    return out


def worst_per_map(result, n):
    """The `n` poorest filled models of a map, one line per model with its largest instance's place and its count: what
    to compare against a roam of the original."""
    seen = {}
    for r in result["poor"]:
        a = seen.setdefault((r["model"], r["stand_in"]), dict(r, count=0))
        a["count"] += 1
    return list(seen.values())[:n]


def collision(paths, ratchet=False, max_bare=-1, max_ghosts=-1, as_json=None, boxes=None):
    """The collision counts of finished worlds (gsbsp/propcollide.py) against the game document beside them. `boxes`: a
    directory of tools/prop_boxes.gd logs, <id>.log, which make the counts exact. With
    `ratchet` each count is held to the one in the world's coverage report, which then takes the new, lower one.
    Returns the exit code."""
    from . import coverage, propcollide
    results, fail = [], []
    print("%-24s %6s %6s %8s %8s %8s %8s %8s" % ("map", "solid", "bodies", "no-coll", "undrawn", "of props", "clip", "oversize"))
    for p in worlds(paths):
        id = os.path.splitext(os.path.basename(p))[0]
        try:
            r = dict(propcollide.audit(p, boxes=boxes and os.path.join(boxes, id + ".log")), map=id)
        except (OSError, ValueError) as e:
            fail.append("%s: collision not checked: %s" % (id, e))
            continue
        results.append(r)
        print("%-24s %6d %6d %8d %8d %8d %8d %8d" % (id[:24], r["solid_props"], r["bodies"], r["props_without_collision"],
              r["undrawn_collision"], r["undrawn_props"], r["undrawn_clip"], r["oversized_props"]))
        for key, cap, what in (("props_without_collision", max_bare, "solid props without collision"),
                               ("undrawn_collision", max_ghosts, "reachable hulls with nothing drawn")):
            if 0 <= cap < r[key]:
                fail.append("%s: %d %s over %d" % (id, r[key], what, cap))
        if ratchet:
            fail += ["%s: %s" % (id, w) for w in coverage.hold_collision(os.path.splitext(p)[0] + ".coverage.json", r)]
    if as_json:
        with open(as_json, "w", encoding="utf-8") as f:
            json.dump({"maps": results}, f, indent=1, sort_keys=True)
    for line in fail:
        print("FAIL " + line, file=sys.stderr)
    return 1 if fail else 0


def _is_world(p):
    try:
        with open(p, "rb") as f:
            head = f.read(4096)
        return b'"breakables"' in head and b'"props"' in head or b'"bin"' in head[:200]
    except OSError:
        return False


def worlds(args):
    for a in args:
        if os.path.isdir(a):
            for p in sorted(glob.glob(os.path.join(a, "**", "*.json"), recursive=True)):
                if not p.endswith((".coverage.json", ".doc.json", ".mappings.json", "credits.json")) and _is_world(p):
                    yield p
        else:
            yield a


def by_model(results):
    """Flagged records grouped by (model, stand-in) across maps, most instances first."""
    agg = {}
    for r in results:
        for w in r["worst"]:
            a = agg.setdefault((w["model"], w["stand_in"]), {"model": w["model"], "stand_in": w["stand_in"], "count": 0, "maps": set(),
                                                             "ratio": w["ratio"], "cause": w["cause"], "flags": set(),
                                                             "source": w["source"], "drawn": w["drawn"]})
            a["count"] += 1
            a["maps"].add(r["map"])
            a["flags"].update(w["flags"])
    out = sorted(agg.values(), key=lambda a: -a["count"])
    for a in out:
        a["maps"], a["flags"] = sorted(a["maps"]), sorted(a["flags"])
    return out


def unmapped_ranked(results):
    agg = {}
    for r in results:
        for m, n in r["unmapped_models"].items():
            a = agg.setdefault(m, {"model": m, "count": 0, "maps": []})
            a["count"] += n
            a["maps"].append(r["map"])
    return sorted(agg.values(), key=lambda a: -a["count"])


def failures(results, max_outliers=0, max_blobs=0, max_offscale_share=0.0, max_bounds_off=0, max_lifted=0, max_floating=0,
             strict=False, require_support=False):
    fail = []
    if strict:
        # any prop at all is over, unless a per-kind cap says how many a held map may keep
        max_bounds_off, max_lifted, max_floating = max_bounds_off or 1e-9, max_lifted or 1e-9, max_floating or 1e-9
    for r in results:
        if require_support and r.get("support_skipped") and r.get("props"):
            fail.append("%s: support not checked (%s)" % (r["map"], r["support_skipped"]))
        for key, cap, what in (("bounds_off", max_bounds_off, "props boxed off their model's size"),
                               ("lifted", max_lifted, "props drawn off their model's bottom"),
                               ("floating", max_floating, "props floating where the original stood")):
            if cap and r.get(key, 0) > cap:
                fail.append("%s: %d %s over %d" % (r["map"], r[key], what, cap))
    for r in results:
        if max_outliers and r["outliers"] > max_outliers:
            fail.append("%s: %d props drawn 10x off over %d" % (r["map"], r["outliers"], max_outliers))
        if max_blobs and r["blobs"] > max_blobs:
            fail.append("%s: %d neutral or missing-model blocks over %d" % (r["map"], r["blobs"], max_blobs))
        if max_offscale_share and r["measured"] and r["offscale"] / r["measured"] > max_offscale_share:
            fail.append("%s: %.0f%% of measured props off-scale over %.0f%%" % (r["map"], 100 * r["offscale"] / r["measured"], 100 * max_offscale_share))
    return fail


def cmd(args):
    if args.write_standin_dims:
        n = write_standin_dims(args.props or props_dir(), args.write_standin_dims)
        print("propaudit: %d stand-in sizes -> %s" % (n, args.write_standin_dims))
        return 0
    if not args.paths:
        raise SystemExit("propaudit: no world manifests given")
    if args.collision:
        if args.ratchet and not args.boxes:
            raise SystemExit("propaudit: --ratchet needs --boxes, or it would hold estimates against measured counts")
        return collision(args.paths, args.ratchet, args.max_bare, args.max_undrawn, args.json, args.boxes)
    stand = StandIns(args.library, args.props)
    dims_tbl = modeldims.load()
    kw = {"low": args.low, "high": args.high, "outlier": args.outlier, "distort": args.distort, "bounds_tol": args.bounds_tol,
          "lift_tol": args.lift_tol}
    results = [audit_world(p, stand, dims_tbl, support=args.support, **kw) for p in worlds(args.paths)]
    print("%-24s %6s %6s %6s %6s %6s %6s %7s %6s  %s" % ("map", "props", "blobs", "meas", "unmeas", "offsc", "10x", "distort", "unmap", "causes"))
    for r in results:
        print("%-24s %6d %6d %6d %6d %6d %6d %7d %6d  %s" % (r["map"][:24], r["props"], r["blobs"], r["measured"], r["unmeasured"], r["offscale"],
                                                           r["outliers"], r["distorted"], sum(r["unmapped_models"].values()),
                                                           " ".join("%s=%d" % kv for kv in sorted(r["causes"].items()))))
    print("\n%-24s %6s %6s %6s %6s %6s %6s" % ("map", "bndoff", "lifted", "float", "hung", "tilted", "skin"))
    for r in results:
        print("%-24s %6d %6d %6d %6d %6d %6d" % (r["map"][:24], r["bounds_off"], r["lifted"], r["floating"], r["hung"], r["tilted"], r["skinned"]))
    print("\n%-24s %6s %6s  (a side drawn under %d%% of the original's by the game's own fit)" % ("map", "fitted", "under", 100 * propfit.UNDERFILLED))
    for r in results:
        print("%-24s %6d %6d" % (r["map"][:24], r["fitted"], r["underfilled"]))
    for r in results if args.worst_per_map else ():
        r["worst_per_map"] = worst_per_map(r, args.worst_per_map)
        for w in r["worst_per_map"]:
            print("WORST %s\t%s\t%s\tx%d\tat %s\t%s -> %s" % (r["map"], w["model"], w["stand_in"], w["count"], w["at"], w["source"], w["drawn"]))
    models = by_model(results)
    print("\nmost frequent flagged models (instances, drawn/source, cause, source box -> drawn box):")
    for a in models[:args.top]:
        print("  %4d x%-7.2f %-10s %-44s -> %-30s %s -> %s" % (a["count"], a["ratio"], a["cause"], a["model"][:44], a["stand_in"][:30],
                                                             a["source"], a["drawn"]))
    um = unmapped_ranked(results)
    if um:
        print("\nmost used unmapped models (drawn as blocks):")
        for a in um[:args.top]:
            print("  %4d  %s  (%s)" % (a["count"], a["model"], ",".join(a["maps"])[:60]))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"maps": results, "models": models, "unmapped": um}, f, indent=1, sort_keys=True)
    fail = failures(results, args.max_outliers, args.max_blobs, args.max_offscale_share, args.max_bounds_off, args.max_lifted,
                    args.max_floating, args.strict, args.require_support)
    for line in fail:
        print("FAIL " + line, file=sys.stderr)
    return 1 if fail else 0


def add_parser(sub):
    p = sub.add_parser("propaudit", help="every prop of converted worlds: what it is drawn as and at what size against the source (gsbsp/propaudit.py)")
    p.add_argument("paths", nargs="*")
    p.add_argument("--write-standin-dims", nargs="?", const=STANDIN_DIMS, default=None,
                   help="measure the gs-map prop glbs and write gsbsp/standin_dims.tsv (or PATH), then exit")
    p.add_argument("--library", default=None)
    p.add_argument("--props", default=None, help="gs-map props folder (default $GS_MAP_PROPS or ~/godot/gs-map/addons/gs_map/props)")
    p.add_argument("--low", type=float, default=LOW)
    p.add_argument("--high", type=float, default=HIGH)
    p.add_argument("--outlier", type=float, default=OUTLIER)
    p.add_argument("--distort", type=float, default=DISTORT)
    p.add_argument("--max-outliers", type=int, default=0, help="exit 1 when a map has more props drawn 10x off (0: off)")
    p.add_argument("--max-blobs", type=int, default=0, help="exit 1 when a map draws more neutral or missing-model blocks (0: off)")
    p.add_argument("--max-offscale-share", type=float, default=0.0, help="exit 1 when a map's off-scale share of measured props is over this (0: off)")
    p.add_argument("--bounds-tol", type=float, default=BOUNDS_TOL, help="share a bounds side may differ from the model's (default 0.02)")
    p.add_argument("--lift-tol", type=float, default=LIFT_TOL, help="metres a drawn bottom may sit off the original's (default 0.08)")
    p.add_argument("--support", action="store_true", help="read each world's .bin and flag props nothing holds up")
    p.add_argument("--max-bounds-off", type=int, default=0, help="exit 1 when a map has more bounds_off props (0: off)")
    p.add_argument("--max-lifted", type=int, default=0, help="exit 1 when a map has more lifted props (0: off)")
    p.add_argument("--max-floating", type=int, default=0, help="exit 1 when a map has more floating props (0: off)")
    p.add_argument("--strict", action="store_true", help="exit 1 when any map has any bounds_off, lifted or floating prop (a per-kind cap given with it allows that many)")
    p.add_argument("--require-support", action="store_true", help="exit 1 when a world with props could not be support-checked (missing, stale or partial .bin); without it that is only a stderr note")
    p.add_argument("--worst-per-map", type=int, default=0, metavar="N",
                   help="also list each map's N worst filled models and where one stands, to check against a roam of the original")
    p.add_argument("--collision", action="store_true",
                   help="instead: solid props without collision and reachable collision with nothing drawn, with the game document's hulls (gsbsp/propcollide.py)")
    p.add_argument("--boxes", metavar="DIR", help="with --collision: the maps' tools/prop_boxes.gd logs, <id>.log (tools/bake_collision.sh keeps them in PROP_BOXES)")
    p.add_argument("--ratchet", action="store_true", help="with --collision: fail when a count is over the one in the world's coverage report, else write it there")
    p.add_argument("--max-bare", type=int, default=-1, help="with --collision: exit 1 when a map has more solid props without collision (-1: off)")
    p.add_argument("--max-undrawn", type=int, default=-1, help="with --collision: exit 1 when a map has more undrawn hulls (-1: off)")
    p.add_argument("--top", type=int, default=40)
    p.add_argument("--json", default=None)
    return p
