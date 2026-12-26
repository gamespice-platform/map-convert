"""Block sets: a generated stand-in made of a few blocks that follow the original's shape.

A prop no library model fits is drawn as one plain block of its size (`modelmap.own_model`), so a railing is a slab, a
bench is a crate and a strip light is a brick. `bsp.py ownsets` measures where the original's surface is, splits its box
into up to MAX_BLOCKS smaller ones, and writes them to `rules/models/own_sets.tsv` in thousandths of the box. The
generated model is then built from those numbers in the pick's own colour. Only numbers are kept: no vertex, texture or
other model data leaves the importer.

A flat model (a railing, a picket or wire fence) is covered in its own plane instead, much finer: cut by volume its
narrow gaps saved too little to be cut at all, and it was drawn as a wall that hides what is behind it.

A set is kept only when its blocks take KEEP_BELOW or less of the single block's volume: a crate or a cabinet is a block.
"""

import os
import re
import sys
import zlib

from . import modeldims

TABLE = "own_sets.tsv"
HEADER = ("# id<TAB>model<TAB>blocks: x0 y0 z0 x1 y1 z1 each, in thousandths of the generated model's box (glb axes), "
          "split by ';'. bsp.py ownsets\n")
MAX_BLOCKS = 12
KEEP_BELOW = 0.65   # of the single block's volume, over which one block says as much
KEEP_CYL = 0.5      # the same for a cylinder, which leaves its box's corners empty already
GAIN = 0.01         # of the single block's volume a further block must save: a pair of thin legs is only 2 to 5 percent
BINS = 32           # split positions tried per axis
THIN = 0.02         # of the longest side: the least thickness a block is counted (and drawn) with
SAMPLES = 60        # surface samples along the longest side
CELLS = 36          # cells along the longest side when looking for enclosed space (over a sample step, so a wall has no holes)
MAX_POINTS = 60000
FLAT = 0.12         # thinnest side over longest, up to which a model is covered in its plane
CELL = 1 / 160      # of the longest side: the raster a flat model is covered on
MAX_RECTS = 128     # pickets and barbed wire; 12 triangles each
OPEN_BELOW = 0.9    # of its outline: a picket fence covers four fifths and still has to show its gaps
SMALL = 0.002       # of the covered cells: a rectangle adding less is not worth a box
FINE, FINE_POINTS = 320, 600000     # sampling for that raster: a sample at least every half cell

_SETS = {}


def load(path=None):
    """{id: (model, [(x0, y0, z0, x1, y1, z1) in 0..1])}, read once per path."""
    path = path or os.path.join(modeldims.RULES, TABLE)
    if path not in _SETS:
        out = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                for line in f.read().splitlines():
                    if line and not line.startswith("#"):
                        c = line.split("\t")
                        out[c[0]] = (c[1], [tuple(int(v) / 1000.0 for v in b.split()) for b in c[2].split(";")])
        _SETS[path] = out
    return _SETS[path]


def _base(ident):
    """A set id without its revision."""
    return re.sub(r"r[0-9a-f]{4}$", "", ident)


def current(base, path=None):
    """The id the table holds for the set `base` (modelmap.set_id), revised or not; None without one."""
    return next((k for k in load(path) if _base(k) == base), None)


def revision(base, blocks, path=None):
    """The id for `blocks` measured for `base`. Other blocks than the table holds get a new id: the model and map
    stores keep a glb by its name, so one rewritten in place would never reach them."""
    held = current(base, path)
    if held is None:
        return base
    rows = lambda bs: [[int(round(v * 1000)) for v in b] for b in bs]
    if rows(load(path)[held][1]) == rows(blocks):
        return held
    return "%sr%04x" % (base, zlib.crc32(repr(rows(blocks)).encode()) & 0xffff)


def write(sets, path):
    """Writes {id: (model, blocks)} over the table at `path`: the sets given replace their older revisions, the rest are kept."""
    given = {_base(k) for k in sets}
    table = {k: v for k, v in load(path).items() if _base(k) not in given}
    table.update(sets)
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER)
        for ident in sorted(table):
            model, blocks = table[ident]
            f.write("%s\t%s\t%s\n" % (ident, model, ";".join(" ".join("%d" % round(v * 1000) for v in b) for b in blocks)))
    _SETS.pop(path, None)


def surface(meshes, samples=SAMPLES, most=MAX_POINTS):
    """Points over the triangles of `meshes` (mdl.Model.meshes) in the generated model's axes, as an (n, 3) array in
    source units. The runtime turns a stand-in's +Z onto the original's +X, so its z is the original's x and its x the
    original's -z (source y)."""
    import numpy as np
    tris = []
    for _mat, vs, ix in meshes:
        if len(ix) >= 3:
            p = np.array([(v[1], v[2], v[0]) for v in vs], dtype=float)
            tris.append(p[np.array(ix[:len(ix) // 3 * 3]).reshape(-1, 3)])
    if not tris:
        return np.zeros((0, 3))
    t = np.concatenate(tris)
    span = t.reshape(-1, 3).max(0) - t.reshape(-1, 3).min(0)
    step = max(float(span.max()) / samples, 1e-6)
    side = np.linalg.norm(t - np.roll(t, 1, axis=1), axis=2).max(1)
    out = [t.reshape(-1, 3)]
    n = np.clip(np.ceil(side / step).astype(int), 1, samples)
    for k in np.unique(n):
        if k == 1:
            continue
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
        a, b = i[i + j <= k] / k, j[i + j <= k] / k
        s = t[n == k]
        out.append((s[:, None, 0] * (1 - a - b)[None, :, None] + s[:, None, 1] * a[None, :, None] + s[:, None, 2] * b[None, :, None]).reshape(-1, 3))
    p = np.concatenate(out)
    # one point per cell of half a step: a dense mesh costs no more than a plain one
    _u, first = np.unique(np.floor((p - p.min(0)) / (step / 2)).astype(np.int64), axis=0, return_index=True)
    p = np.concatenate([p[np.sort(first)], [p.min(0), p.max(0)]])
    if len(p) > most:
        p = np.concatenate([p[::len(p) // most + 1], [p.min(0), p.max(0)]])
    return p


def inside(p):
    """The points of the space `p`'s surface encloses: a pipe or a post is as solid as a crate, and cut by its surface
    alone it became a cage. Enclosed is between two surfaces on all three axes, or on two with the third at least as long
    as the opening: a pipe without end caps is solid, the opening of a railing is not."""
    import numpy as np
    lo, hi = p.min(0), p.max(0)
    cell = max(float((hi - lo).max()) / CELLS, 1e-6)
    dims = np.floor((hi - lo) / cell).astype(int) + 1
    full = np.zeros(dims, dtype=bool)
    full[tuple(np.minimum(((p - lo) / cell).astype(int), dims - 1).T)] = True
    held, width = [], []
    for k in range(3):
        at = np.arange(dims[k]).reshape([-1 if a == k else 1 for a in range(3)])
        under = np.maximum.accumulate(np.where(full, at, -1), axis=k)
        over = np.flip(np.minimum.accumulate(np.flip(np.where(full, at, 9999), k), axis=k), k)
        held.append((under >= 0) & (over < 9999))
        width.append(over - under)
    solid = held[0] & held[1] & held[2]
    for k in range(3):
        a, b = (x for x in range(3) if x != k)
        solid |= held[a] & held[b] & (np.maximum(width[a], width[b]) <= dims[k])
    at = np.argwhere(solid & ~full)
    return np.minimum(lo + np.concatenate([at + 0.01, at + 0.99]) * cell, hi)     # both corners: no gap between two cells


def _volume(lo, hi, thin):
    import numpy as np
    return np.prod(np.maximum(hi - lo, thin), axis=-1)


def _cuts(p, thin):
    """[(saved, axis, at)] of the ways to cut the points `p` in two, best first: `saved` is the volume of their box less
    that of the two halves'."""
    import numpy as np
    lo, hi = p.min(0), p.max(0)
    whole = float(_volume(lo, hi, thin))
    out = []
    for k in range(3):
        if hi[k] - lo[k] < 2 * thin:
            continue
        b = np.minimum(((p[:, k] - lo[k]) / (hi[k] - lo[k]) * BINS).astype(int), BINS - 1)
        mn, mx = np.full((BINS, 3), np.inf), np.full((BINS, 3), -np.inf)
        for a in range(3):
            np.minimum.at(mn[:, a], b, p[:, a])
            np.maximum.at(mx[:, a], b, p[:, a])
        llo, lhi = np.minimum.accumulate(mn), np.maximum.accumulate(mx)
        rlo, rhi = np.minimum.accumulate(mn[::-1])[::-1], np.maximum.accumulate(mx[::-1])[::-1]
        for i in range(1, BINS):
            if not np.isfinite(mn[i, 0]):
                continue     # an empty slab: the same halves as the cut before or after it
            out.append((whole - float(_volume(llo[i - 1], lhi[i - 1], thin) + _volume(rlo[i], rhi[i], thin)), k, float(lo[k] + (hi[k] - lo[k]) * i / BINS)))
    out.sort(key=lambda c: -c[0])
    return out


def _halves(p, k, at):
    side = p[:, k] < at
    return p[side], p[~side]


def _best(p, thin):
    """(saved per extra block, [point sets]) of the best cut of `p`, looking one cut further: a table top cut off its
    legs saves nothing until the legs are cut apart."""
    cuts = _cuts(p, thin)
    if not cuts:
        return 0.0, [p]
    saved, k, at = cuts[0]
    best = (saved, [h for h in _halves(p, k, at)])
    seen = {0: 0, 1: 0, 2: 0}
    for s, k, at in cuts:
        seen[k] += 1
        if seen[k] > 6:
            continue
        a, b = _halves(p, k, at)
        for one, other in ((a, b), (b, a)):
            if len(one) < 2:
                continue
            more = _cuts(one, thin)
            if more and (s + more[0][0]) / 2 > best[0]:
                best = ((s + more[0][0]) / 2, [other] + list(_halves(one, more[0][1], more[0][2])))
    return best


def _joined(boxes, near):
    """`boxes` with every two that lie flush made one: cutting the legs off a table top may cut the top too."""
    import numpy as np
    boxes = list(boxes)
    i = 0
    while i < len(boxes):
        for j in range(i + 1, len(boxes)):
            (a0, a1), (b0, b1) = boxes[i], boxes[j]
            off = (np.abs(a0 - b0) > near) | (np.abs(a1 - b1) > near)
            if off.sum() <= 1 and (np.maximum(a0, b0) - np.minimum(a1, b1) <= near).all():
                boxes[i] = (np.minimum(a0, b0), np.maximum(a1, b1))
                del boxes[j]
                i = -1
                break
        i += 1
    return boxes


def blocks(points, below=KEEP_BELOW):
    """[(x0, y0, z0, x1, y1, z1) in 0..1 of the points' box] that follow the surface, or [] when their volume is over
    `below` of the box's."""
    import numpy as np
    if len(points) < 4:
        return []
    points = np.concatenate([points, inside(points)])
    lo, hi = points.min(0), points.max(0)
    span = np.maximum(hi - lo, 1e-6)
    thin = float(span.max()) * THIN
    whole = float(_volume(lo, hi, thin))
    parts = [(points,) + _best(points, thin)]
    while True:
        parts.sort(key=lambda r: -r[1])
        p, saved, split = parts[0]
        if saved < GAIN * whole or len(parts) + len(split) - 1 > MAX_BLOCKS:
            break
        parts[:1] = [(q,) + _best(q, thin) for q in split if len(q)]
    out, drawn = [], 0.0
    boxes = _joined([(p.min(0), p.max(0)) for p, _s, _q in parts], thin)
    reach = float(span.max()) / SAMPLES     # the samples stop short of a cut by up to a step: blocks that met still meet
    for a, b in boxes:
        a, b = a - reach / 2, b + reach / 2
        a, b = np.maximum(a, lo), np.minimum(b, hi)
        drawn += float(_volume(a, b, thin))
        out.append(tuple(round(float(v), 3) for v in np.concatenate([(a - lo) / span, (b - lo) / span])))
    # measured as drawn: counted before they are made to meet, the slabs of a round pipe left gaps enough to pass
    return sorted(out) if len(out) > 1 and drawn <= below * whole else []


def _largest(full):
    """(cells, r0, r1, c0, c1) of the largest rectangle of `full` cells."""
    import numpy as np
    cols = full.shape[1]
    height = np.zeros(cols, dtype=int)
    best = (0, 0, 0, 0, 0)
    for r in range(full.shape[0]):
        height = np.where(full[r], height + 1, 0)
        stack = []
        for c, h in enumerate(height.tolist() + [0]):
            start = c
            while stack and stack[-1][1] >= h:
                start, tall = stack.pop()
                got = tall * (c - start)
                if got > best[0]:
                    best = (got, r + 1 - tall, r + 1, start, c)
            stack.append((start, h))
    return best


def panel(points, below=OPEN_BELOW):
    """The blocks of a flat model, as `blocks` gives them: rectangles in its plane over the cells its surface covers.
    [] when it is not flat, or covers more than `below` of its outline."""
    import numpy as np
    if len(points) < 4:
        return []
    lo, hi = points.min(0), points.max(0)
    span = np.maximum(hi - lo, 1e-6)
    k = int(span.argmin())
    if span[k] > FLAT * span.max():
        return []
    a, b = (i for i in range(3) if i != k)
    cell = float(span.max()) * CELL
    n = np.maximum(np.ceil(span[[a, b]] / cell).astype(int), 1)
    at = np.minimum(((points[:, [a, b]] - lo[[a, b]]) / span[[a, b]] * n).astype(int), n - 1)
    full = np.zeros(n, dtype=bool)
    low, high = np.full(n, np.inf), np.full(n, -np.inf)
    full[at[:, 0], at[:, 1]] = True
    np.minimum.at(low, (at[:, 0], at[:, 1]), points[:, k])
    np.maximum.at(high, (at[:, 0], at[:, 1]), points[:, k])
    if full.sum() > below * full.size:
        return []
    new, out = full.copy(), []     # no two rectangles overlap: faces of two depths over one another flicker
    while len(out) < MAX_RECTS:
        got, r0, r1, c0, c1 = _largest(new)
        if got < max(SMALL * full.sum(), 1):
            break
        new[r0:r1, c0:c1] = False
        # a typical cell's depth, not the deepest: one brace or clip must not thicken the whole rail
        z0 = float(np.median(low[r0:r1, c0:c1]))
        z1 = float(np.median(high[r0:r1, c0:c1]))
        box = np.zeros((2, 3))
        box[:, a] = r0 / n[0], r1 / n[0]
        box[:, b] = c0 / n[1], c1 / n[1]
        box[:, k] = (z0 - lo[k]) / span[k], (z1 - lo[k]) / span[k]
        out.append(tuple(round(float(v), 3) for v in box.ravel()))
    return sorted(out) if len(out) > 1 else []


def shape(meshes, below=KEEP_BELOW):
    """The block set of a model: its plane's rectangles when it is flat openwork, else `blocks`."""
    return panel(surface(meshes, FINE, FINE_POINTS)) or blocks(surface(meshes), below)


def cmd(args):
    """Measures a block set for every picks.tsv row drawn as one generated block and moves the row to it."""
    from . import modelmap, modelparts
    root, cats, dims = modelmap.library_root(), modelmap.categories(), modeldims.load()
    folder = args.out or modeldims.RULES
    path = os.path.join(folder, modelmap.PICKS)
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    only = set(modeldims._listed(args.only)) if args.only else None
    jobs = {}
    for i, line in enumerate(lines):
        r = line.split("\t")
        own = modelmap.OWN_ID.match(r[1]) if len(r) >= 12 and r[3] == "0" else None
        if not own or own.group(1) == "hog" or r[0] not in dims or only is not None and r[0] not in only:
            continue
        _cat, size, _centre, _base = modelmap.target(r[0], cats, dims)
        if size:
            jobs[r[0]] = (i, own.group(1), own.group(5), size)
    got, missing = modelparts.walk(jobs, args, lambda src, m: shape(
        modelparts.read_meshes(src, m), KEEP_CYL if jobs[m][1] == "cyl" else KEEP_BELOW))
    table = os.path.join(folder, TABLE)
    sets = {revision(modelmap.set_id(m, jobs[m][3], jobs[m][2]), b, table): (m, b) for m, b in got.items() if b}
    write(sets, table)
    for m, (i, kind, colour, size) in jobs.items():
        if got.get(m):
            r = lines[i].split("\t")
            rec = modelmap.own_model(root, kind, size, colour, model=m)
            r[1], r[11] = rec["id"], rec["file"]
            lines[i] = "\t".join(r)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for m in sorted(missing):
        print("ownsets: %s not found in any game or map" % m, file=sys.stderr)
    print("ownsets: %d block models, %d given a block set (%d blocks), %d well drawn as one block, %d not found" % (
        len(jobs), len(sets), sum(len(b) for _m, b in sets.values()), len(got) - len(sets), len(missing)))
    return 0
