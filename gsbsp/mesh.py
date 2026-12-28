"""A map's drawn world as triangles, and its solid world as convex hulls: the full geometry.

The box path (`boxes`, `gamebox`) cuts every brush into axis boxes, which is lossy by design:
a ramp is slabs, an arch is steps, a displacement (terrain) and a curved tunnel wall are
missing or blocky, and 4-Way Tunnel kept 86% of its drawn area that way. This module keeps
what the mapper drew instead, game-neutral, in game metres and Godot axes:

- `build(bsp, ...)` reads every drawn face of the world and of the drawn brush entities
  (`DRAWN_BRUSH_ENTITIES`, offset by their `origin`), triangulates brush faces in the order
  vbsp stored them (already Godot's front face) and subdivides displacements, and groups the
  triangles into surfaces by (model, material). Each surface carries the source material name,
  the generic material id and tint from `source_textures.tsv` (what a game draws it with: no
  source texture is ever used), the average colour of the original texture as the compiler
  measured it (`colour`, so a replacement can be tinted to the original's palette), and the
  texel size of the original so a game can keep the mapper's texture scale.
- Every player-solid brush of the world and of the solid brush entities becomes a convex hull
  (points and planes), which is the exact solid the mapper drew. Convex per brush, never one
  trimesh: a body sliding along a concave triangle soup catches on every interior edge.
  Displacements collide as their triangles (terrain is not convex), flagged `collide`; a
  displacement under a TOOLS/ texture Source never draws (toolsinvisibledisplacement, clips) is
  kept only for that collision and flagged `hidden`: a game must not draw it.
- `write(mesh, prefix)` writes `<prefix>.json` (the manifest) and `<prefix>.bin` (the data);
  `coverage(bsp, mesh)` point-samples the source's drawn faces and solids against what was
  written, and `silhouette` compares the two from above.

Kept from game-airdrift's `tools/bsp_import.py` (where the mesh path was first built and
measured): the face normal is the face's own plane, never negated by `dface_t.side`; the
winding is not reversed; displacement normals are averaged over the grid while a brush face
keeps its exact plane normal; `rendermode 10`, an alpha render mode at `renderamt 0` and a
`func_brush` that starts disabled are not drawn. The 3D skybox
(`skybox_of`, `sky_scale`) is Airdrift's too: its room's faces are moved out and scaled up around the
world origin as the engine draws them, flagged `sky3d`, and never collide. Its see-through cards (translucent or
additive) are not drawn: the sky shows instead; an alpha-tested one (a tree line) is a cut-out as anywhere. Left in Airdrift for now:
packed textures (never shipped) and coplanar brush merging. The map's own baked light
(`lightmap.py`) is imported: a second UV set per vertex into RGB9E5 atlas pages.

The binary (`gs-bsp-mesh`, version 1; version 2 when the map carries lighting), little-endian:

- a surface's vertices are `vertex_count` records of eight float32: position (3, metres),
  normal (3), uv (2: the source texture's own coordinate divided by its size, so one repeat
  of a replacement is one repeat of the original, laid where the mapper laid it);
- version 2 adds, per lightmapped surface, `uv2_offset`: `vertex_count` float32 pairs into
  the atlas page `lightmap_page`, and the manifest's `lightmap` record (pages of RGB9E5
  texels, `page_width` wide, stored in the same blob). A v1 reader ignores both;
- a displacement of a `blend` material adds `alpha_offset`: `vertex_count` float32, the vertex's blend
  between the material's two layers (the surface's `free` at 0, `free2` at 1). Its `layers` are the names of the base
  and second source texture and `colour2` the second's average, where a record gives them. An original
  (`build(terrain_alpha=True)`) carries it on every displacement;
- then `index_count` uint32 triangle indices into that surface's vertices;
- a hull is `point_count` float32 triples and `plane_count` float32 quads (nx, ny, nz, d with
  n.p <= d inside), in metres and Godot axes.
"""

import collections
import gzip
import hashlib
import json
import math
import os
import random
import re
import struct

from . import docboxes, footing as _footing, lightmap as _lightmap, materials as _materials, reader, texturemap
from . import origmodels as _origmodels, overlays as _overlays, vis as _vis
from . import pbrmap as _pbrmap, units as _units

FORMAT = "gs-bsp-mesh"
VERSION = 2

# Brush entities a player SEES. The solid list decides collision and is the wrong list for
# drawing: func_clip_vphysics is solid and invisible, func_illusionary visible and not solid.
DRAWN_BRUSH_ENTITIES = (reader.SOLID_BRUSH_ENTITIES - {"func_clip_vphysics"}) | {
    "func_illusionary", "func_wall_illusionary",
}
# Brush entities a body stands on or is stopped by. A door, a button and a lift are solid
# where they rest; making them move is the entity layer's (map-import-entities), which finds
# the surfaces and hulls by model index.
SOLID_BRUSH_ENTITIES = reader.SOLID_BRUSH_ENTITIES - {"func_illusionary"}

# Render modes whose alpha is `renderamt` (Color, Texture, Glow, Solid, Additive and the
# additive variants). Normal (0) ignores renderamt.
ALPHA_RENDER_MODES = {"1", "2", "3", "4", "5", "7", "8", "9"}

# The .bin is planar per surface (positions, normals, uvs, indices), so a reader slices each
# block straight into a typed array (Godot's PackedByteArray.to_vector3_array) instead of
# de-interleaving in a script loop, and it is gzip'd: float planes compress well apart.
LAYOUT = "per surface: vertex_count float32 xyz positions, then normals, then float32 uv pairs, then index_count uint32"


# The tool textures Source never draws (source_textures.tsv maps them `invisible`): the source's drawn area leaves their
# brush faces out, as `build` does.
UNSEEN_TOOLS = re.compile(r"TOOLS/TOOLS(?:INVISIBLE|CLIP|PLAYERCLIP|NPCCLIP|BLOCK)")


def _hidden_collider(name, f, hit):
    """Whether an `invisible` face is still a collider: a displacement under a TOOLS/ texture
    (toolsinvisibledisplacement, a clip). Its brush is no hull, so its triangles are its collision;
    the surface is kept, flagged `hidden` (not drawn) and `collide`. A brush face is left out: its hull collides."""
    return hit is not None and hit[0] == "invisible" and f[6] >= 0 and \
        reader.clean_material(name).upper().replace("\\", "/").startswith("TOOLS/")


def hidden(e):
    """Whether a brush entity starts invisible: `rendermode 10`, an alpha render mode at
    `renderamt 0` (a brush an output fades in), a func_brush that starts disabled, or a
    func_wall_toggle that starts off."""
    mode = str(e.get("rendermode", "0")).strip()
    if mode == "10":
        return True
    try:
        if mode in ALPHA_RENDER_MODES and float(str(e.get("renderamt", "255")).strip()) <= 0.0:
            return True
    except ValueError:
        pass
    if e.get("classname") == "func_wall_toggle":    # spawnflag 1: starts off (the document boxes leave it out too)
        sf = str(e.get("spawnflags", "0")).strip()
        return sf.isdigit() and int(sf) & 1 == 1
    return e.get("classname") == "func_brush" and str(e.get("StartDisabled", "0")).strip() == "1"


# Brush entities that only stand where they were built: no rule of the source moves or breaks them.
STATIC_BRUSH_ENTITIES = {"func_lod", "func_brush", "func_wall", "func_physbox", "func_physbox_multiplayer",
                         "func_illusionary", "func_wall_illusionary", "func_Detail"}


def joins_world(e):
    """Whether a brush entity is part of the world: a static class no input can name (no targetname) and nothing
    carries (no parentname). Its faces and hulls are the world model's, chunked like any wall, because a runtime
    draws brush models apart from the world or not at all (gs-map's `only_world`), and a mapper builds whole
    houses of func_lod."""
    return e.get("classname") in STATIC_BRUSH_ENTITIES and not hidden(e) and \
        not str(e.get("targetname") or "").strip() and not str(e.get("parentname") or "").strip()


def model_entities(bsp):
    """{model index: entity index} for every brush entity (`model` "*N")."""
    out = {}
    for i, e in enumerate(bsp.entities):
        m = str(e.get("model", ""))
        if m.startswith("*") and m[1:].isdigit():
            out[int(m[1:])] = i
    return out


def srgb(refl):
    """The compiler's measured average albedo of a texture (linear) as sRGB, or None when it
    is black and the name does not say black: a `$selfillum` panel measures black and is not."""
    if refl is None or len(refl) < 3 or max(float(c) for c in refl[:3]) < 0.004:
        return None

    def one(c):
        c = max(0.0, min(1.0, float(c)))
        return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return [round(one(c), 4) for c in refl[:3]]


def leaf_of(bsp, point):
    """The world leaf a map-unit point is in, by walking model 0's BSP tree."""
    node = bsp.models[0][9]
    while node >= 0:
        n = bsp.nodes[node]
        pl = bsp.planes[n[0]]
        node = n[1] if pl[0] * point[0] + pl[1] * point[1] + pl[2] * point[2] - pl[3] >= 0 else n[2]
    return -1 - node


def skybox_of(bsp):
    """The 3D skybox: (sky camera origin, its scale, (lo, hi) of its room in map units), or None.

    [b]A 3D skybox is a small room outside the play space, built at a sixteenth of the size
    (the `sky_camera`'s `scale`) and drawn by the engine behind everything, that many times
    larger, as if it surrounded the map.[/b] Imported as ordinary faces it is two faults at
    once: the backdrop is missing and a miniature of it hangs where it was compiled. The room
    is the area the sky camera stands in (every non-solid leaf with that area number, boxed);
    a face all of whose corners are inside that box belongs to it. From game-airdrift, where
    ten of 26 maps had one; 66 of the 200 maps surveyed here do.
    """
    cams = [e for e in bsp.entities if e.get("classname") == "sky_camera"]
    if not cams or not bsp.nodes:
        return None
    o = tuple(reader.entity_vec(cams[0]))
    try:
        k = float(cams[0].get("scale", "16")) or 16.0
    except ValueError:
        k = 16.0
    leaf = leaf_of(bsp, o)
    if not 0 <= leaf < len(bsp.leafs):
        return None
    area = bsp.leafs[leaf][2] & 0x1FF
    boxes = [(lf[3:6], lf[6:9]) for lf in bsp.leafs if (lf[2] & 0x1FF) == area and not lf[0] & 1]
    if not boxes or area == 0:
        return None
    lo = tuple(min(b[0][a] for b in boxes) - 1 for a in range(3))
    hi = tuple(max(b[1][a] for b in boxes) + 1 for a in range(3))
    return o, k, (lo, hi)


def in_box(p, box, margin=0.0):
    return all(box[0][a] - margin <= p[a] <= box[1][a] + margin for a in range(3))


# The room's shell is a wall brush thick beyond the leaves the room is boxed from: its faces sit this far outside the box.
SKY_SHELL = 24.0


# How far from the world origin the 3D skybox may reach, in map units: inside a camera's
# default 4000 m far plane with room for a player at the edge of a ~300 m map.
SKY_REACH = 3500.0 / _units.VISUAL


def sky_scale(bsp, sky, drawn):
    """The scale the 3D skybox is drawn at: the camera's own, unless that puts its farthest
    face past SKY_REACH; then the largest that brings it inside, but never so small that its
    nearest face comes inside the map's own bounds (the engine draws the sky behind
    everything; drawn into the world here it could stand in the play space). `drawn` is
    [(face, offset)]. Airdrift measured this on a sky camera saying 512: its islands were 20 km
    out, behind the far plane, imported and invisible."""
    if sky is None:
        return None
    o, k, box = sky
    near, far = math.inf, 0.0
    for f, off in drawn:
        pts = [(p[0] + off[0], p[1] + off[1], p[2] + off[2]) for p in bsp.face_points(f)]
        if pts and all(in_box(p, box) for p in pts):
            for p in pts:
                d = math.dist(o, p)
                near, far = min(near, d), max(far, d)
    if far <= 0.0:
        return k
    lo, hi = bsp.model_bounds(0)
    radius = max(math.dist((0.0, 0.0, 0.0), (x, y, z))
                 for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2]))
    if far * k > SKY_REACH:
        return min(k, max(float(int(SKY_REACH / far)), float(math.ceil(radius / max(near, 1.0)))))
    return k


# The smallest share of its distance from the sky camera one tile of a 3D sky room's texture is drawn at (about 20 pixels of a
# 1080p view): below it a far mountain is a grid of tiny repeats that shimmers and bands.
SKY_TILE = 0.02


def sky_repeats(bsp, sky, k):
    """{material name: how often its texture repeats over the engine's one tile} in the 3D sky room: `k`, which keeps the room's
    own texel density, held to what SKY_TILE allows at the material's farthest face. One number per material, so neighbouring
    faces still meet. (surf_meister_v3_final2: its mountains, 45 times enlarged, had a 2.4 m tile 950 m away.)"""
    if sky is None:
        return {}
    far, tile = {}, {}
    for f in bsp.model_faces(0):
        ti = bsp.texinfo[f[5]]
        td = int(ti[17])
        if bsp.face_material(f)[1] & reader.SKIP_MASK or not 0 <= td < len(bsp.texdata) or not _sky_face(bsp, f, (0.0, 0.0, 0.0), sky):
            continue
        name = bsp.face_material(f)[0]
        pts = [p for t in bsp.displacement_tris(f) for p in t] if f[6] >= 0 else bsp.face_points(f)
        far[name] = max([far.get(name, 0.0)] + [math.dist(p, sky[0]) for p in pts])
        size = min(max(1, bsp.texdata[td][4 + a]) / (math.hypot(*ti[4 * a:4 * a + 3]) or 1.0) for a in (0, 1))
        tile[name] = min(tile.get(name, size), size)
    return {name: min(k, max(1.0, tile[name] / (SKY_TILE * d))) if d > 0.0 else k for name, d in far.items()}


# How much of the ceiling and of every side wall solid material must cover before the 3D sky room counts as sealed.
SKY_SEALED = 0.9


def sky_shell(bsp, sky):
    """ids of the world faces that wall a 3D sky room in, when they cover its ceiling and all four sides: no sky brush is
    left to see, so the room draws as a closed box of wall material over the sky the map names (surf_legends: a stone box
    800 m wide, fogged to one flat grey). Empty for a room open to the sky anywhere, whose ground slab is scenery, and for a
    room with nothing in it but its walls, whose colour is the sky its author wanted (surf_lt_omnific's black one)."""
    if sky is None:
        return set()
    lo, hi = sky[2]
    size = [hi[a] - lo[a] for a in range(3)]
    ids, cover, inside = set(), {}, 0
    for f in bsp.model_faces(0):
        if f[6] >= 0 or bsp.face_material(f)[1] & reader.SKIP_MASK or not _sky_face(bsp, f, (0.0, 0.0, 0.0), sky):
            continue
        pts, inside = bsp.face_points(f), inside + 1
        for a in range(3):
            for end, wall in enumerate((lo[a], hi[a])):
                if all(abs(p[a] - wall) <= SKY_SHELL for p in pts):
                    b, c = [i for i in range(3) if i != a]
                    area = abs(sum(p[b] * q[c] - q[b] * p[c] for p, q in zip(pts, pts[1:] + pts[:1]))) / 2.0
                    ids.add(id(f))
                    cover[(a, end)] = cover.get((a, end), 0.0) + area / max(size[b] * size[c], 1.0)
    sides = [(0, 0), (0, 1), (1, 0), (1, 1), (2, 1)]
    return ids if inside > len(ids) and all(cover.get(side, 0.0) >= SKY_SEALED for side in sides) else set()


def _drawn_models(bsp, drawn_classes):
    """[(model, entity index or None, entity, offset)] of the world and every drawn brush entity."""
    owners = model_entities(bsp)
    out = [(0, None, {}, (0.0, 0.0, 0.0))]
    for mi in sorted(owners):
        if 0 < mi < len(bsp.models):
            e = bsp.entities[owners[mi]]
            if e.get("classname") in drawn_classes and not hidden(e):
                out.append((mi, owners[mi], e, tuple(reader.entity_vec(e))))
    return out


def _sky_setup(bsp, drawn_classes):
    """(sky, scale) for `build` and `source_drawn` alike, so both move the same faces."""
    sky = skybox_of(bsp)
    if sky is None:
        return None, None
    drawn = [(f, off) for mi, _ei, _e, off in _drawn_models(bsp, drawn_classes) for f in bsp.model_faces(mi)
             if not bsp.face_material(f)[1] & reader.SKIP_MASK]
    return sky, sky_scale(bsp, sky, drawn)


def _sky_face(bsp, f, off, sky):
    if sky is None:
        return False
    # A displacement is placed by the flat quad the mapper drew in the room: its terrain may bulge out of the box,
    # and a bulge left at the room's own place floats over the map as a stray sliver.
    if f[6] >= 0:
        pts = [p[1] for t in bsp.displacement_tris(f, with_base=True) for p in t]
        if not pts:
            return False
        c = [sum(p[i] for p in pts) / len(pts) + off[i] for i in range(3)]
        return in_box(tuple(c), sky[2], SKY_SHELL)
    pts = bsp.face_points(f)
    return bool(pts) and all(in_box((p[0] + off[0], p[1] + off[1], p[2] + off[2]), sky[2], SKY_SHELL) for p in pts)


class Surface:
    __slots__ = ("model", "entity", "classname", "targetname", "material", "generic", "tint",
                 "colour", "uniform", "texels", "water", "water_colour", "glass", "displacement", "collide", "sky3d", "chunk", "verts",
                 "index", "_dedupe", "clusters", "page", "emissive", "uv2", "alpha", "props", "two_sided", "decal", "hidden", "layers", "colour2", "footing")

    def __init__(self, model, entity, classname, targetname, material):
        self.model, self.entity, self.classname, self.targetname = model, entity, classname, targetname
        self.material = material
        self.generic, self.tint, self.colour, self.texels = None, None, None, None
        self.uniform = False
        self.layers = self.colour2 = None
        self.water_colour = None
        self.water = self.displacement = self.collide = self.sky3d = False
        self.glass = self.decal = None
        self.chunk = self.clusters = None
        self.page, self.emissive = None, False
        self.hidden, self.footing = False, ""
        self.props, self.two_sided = None, False
        self.verts, self.index, self._dedupe, self.uv2, self.alpha = [], [], {}, [], []

    def vertex(self, p, n, uv, uv2=None, alpha=None):
        k = (round(p[0], 4), round(p[1], 4), round(p[2], 4), round(n[0], 3), round(n[1], 3),
             round(n[2], 3), round(uv[0], 4), round(uv[1], 4),
             None if uv2 is None else (round(uv2[0], 5), round(uv2[1], 5)),
             None if alpha is None else round(alpha, 3))
        i = self._dedupe.get(k)
        if i is None:
            i = len(self.verts)
            self._dedupe[k] = i
            self.verts.append((p, n, uv))
            self.uv2.append(uv2)
            self.alpha.append(alpha)
        return i

    def retain(self, keep):
        """Keeps the triangles whose centroid (metres) `keep` accepts, dropping vertices no kept
        triangle uses; uv2 and the first-seen vertex order follow so a lightmapped surface stays packable."""
        kept, remap = [], {}
        for t in range(0, len(self.index), 3):
            tri = self.index[t:t + 3]
            if not keep([sum(self.verts[i][0][k] for i in tri) / 3.0 for k in range(3)]):
                continue
            for i in tri:
                if i not in remap:
                    remap[i] = len(remap)
                kept.append(remap[i])
        verts = [None] * len(remap)
        uv2 = [None] * len(remap)
        alpha = [None] * len(remap)
        for old, new in remap.items():
            verts[new] = self.verts[old]
            uv2[new] = self.uv2[old] if old < len(self.uv2) else None
            alpha[new] = self.alpha[old] if old < len(self.alpha) else None
        self.verts, self.index = verts, kept
        self.uv2 = uv2 if any(u is not None for u in uv2) else []
        self.alpha = alpha
        self._dedupe = {}
        return self

    def area(self):
        a = 0.0
        for t in range(0, len(self.index), 3):
            a += _tri_area(*(self.verts[self.index[t + k]][0] for k in range(3)))
        return a


class Mesh:
    """What `build` returns: `surfaces`, `hulls`, the source's identity and what was left out."""

    def __init__(self):
        self.surfaces = []
        self.hulls = []
        self.source = {}
        self.scale = _units.VISUAL
        self.y0 = 0.0
        self.notes = []
        self.sky = None
        self.skipped = collections.Counter()
        self.translucent_unmapped = collections.Counter()
        self.vis = None
        self.atlas = None
        self.ambient = []
        self.fullbright = False

    def triangles(self, displacements=True):
        """Every drawn triangle as three game-metre points, for a coverage test."""
        for s in self.surfaces:
            if s.displacement and not displacements:
                continue
            for t in range(0, len(s.index), 3):
                yield tuple(s.verts[s.index[t + k]][0] for k in range(3))

    def counts(self):
        return {"surfaces": len(self.surfaces), "vertices": sum(len(s.verts) for s in self.surfaces),
                "triangles": sum(len(s.index) // 3 for s in self.surfaces), "hulls": len(self.hulls),
                "models": len({s.model for s in self.surfaces} | {h["model"] for h in self.hulls})}


def repeat_metres(surface):
    """Metres one repeat of the surface's texture spans: the root of drawn area over texture-space area.
    Zero when the surface has no texture area (flat uv)."""
    world = uv = 0.0
    for t in range(0, len(surface.index), 3):
        v = [surface.verts[i] for i in surface.index[t:t + 3]]
        world += _tri_area(v[0][0], v[1][0], v[2][0])
        uv += abs((v[1][2][0] - v[0][2][0]) * (v[2][2][1] - v[0][2][1]) - (v[2][2][0] - v[0][2][0]) * (v[1][2][1] - v[0][2][1])) * 0.5
    return math.sqrt(world / uv) if uv > 1e-9 and world > 0 else 0.0


def _tri_area(a, b, c):
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    x, y, z = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
    return 0.5 * math.sqrt(x * x + y * y + z * z)


_LIQUID = re.compile(r"WATER|SLIME|SLUDGE|(?<![A-Z])LAVA(?!TOR)")


def _is_water(name, generic, disp=False):
    """A liquid surface (water, slime or lava): the runtime draws it with its liquid shader by name.

    Source cannot make a displacement liquid, so a displacement named for water
    (gm_bigisland's island/blend_sandwatersand) is a terrain blend: beach, not sea.
    """
    return not disp and (generic == "water" or bool(_LIQUID.search(name.upper())))


# A material named for the underside of water is a `$bottommaterial` (nature/water_dx70_beneath, dev/dev_waterbeneath2,
# nature/sewer_water001_bottom): the sheet as seen from below.
_BENEATH = re.compile(r"BENEATH|_BOTTOM")


def _is_beneath(name, disp=False):
    return _is_water(name, "", disp) and bool(_BENEATH.search(name.upper()))


def _water_sheets(bsp, mi):
    """The liquid faces of model `mi` that can cover a coplanar twin: ({plane: [bounds]} of the tops, the same of the
    `$bottommaterial` faces that do not face down)."""
    tops, beneath = {}, {}
    for f in bsp.model_faces(mi):
        name, flags = bsp.face_material(f)
        if flags & reader.SKIP_MASK or not _is_water(name, "", f[6] >= 0):
            continue
        under = _is_beneath(name)
        if under and _faces_back(bsp.planes[f[0]]):
            continue
        key, box = _sheet(bsp, f)
        if box:
            (beneath if under else tops).setdefault(key, []).append(box)
    return tops, beneath


def _faces_back(plane):
    """Of a coplanar pair, the face that points down (or, on a wall of water, to the negative side)."""
    n = plane[2] if abs(plane[2]) > 0.5 else max(plane[:3], key=abs)
    return n < 0


def _sheet(bsp, f):
    """(the face's plane, the same for either side of it; its bounds)."""
    n = bsp.planes[f[0]]
    k = -1 if _faces_back(n) else 1
    pts = bsp.face_points(f)
    box = pts and tuple(min(p[i] for p in pts) for i in range(3)) + tuple(max(p[i] for p in pts) for i in range(3))
    return (tuple(round(k * v, 2) + 0.0 for v in n[:3]), int(round(k * n[3]))), box


def _overlap(a, b):
    """Two coplanar boxes share area: they overlap by over a unit on at least two axes and touch on the third."""
    d = [min(a[i + 3], b[i + 3]) - max(a[i], b[i]) for i in range(3)]
    return min(d) >= -1.0 and sum(1 for v in d if v > 1.0) >= 2


def _water_underside(bsp, f, name, hit, sheets):
    """A liquid face that is the underside of a sheet drawn anyway: vbsp's `$bottommaterial` copy of a water face, coplanar with it.

    The runtime liquid shader draws without culling, so keeping both draws two overlapping translucent sheets; the top
    alone already shows from below. A `*_beneath` face goes only when such a twin is there: some maps paint the bottom
    material on the water itself, and dropping it by name took all the water from surf_fastspiral_retro.
    """
    if not _is_water(name, hit[0] if hit is not None else "", f[6] >= 0):
        return False
    if bsp.planes[f[0]][2] < -0.5:
        return True
    if not _is_beneath(name, f[6] >= 0):
        return False
    key, box = _sheet(bsp, f)
    if not box:
        return True
    tops, beneath = sheets
    twins = tops.get(key, []) + (beneath.get(key, []) if _faces_back(bsp.planes[f[0]]) else [])
    return any(_overlap(box, t) for t in twins)


SURF_TRANS = 0x10
GLASS_CLASSES = ("func_reflective_glass",)
# Generic ids drawn as a see-through generated pattern (alpha-cut wire, bars, foliage; additive energy) in the glass path.
SEE_THROUGH = ("fence", "grate", "bars", "ladder", "foliage_card", "shield")
# The cutout kinds among them are generated as a square tile (see `_add_face`).
CUTOUT_TILES = ("fence", "grate", "bars")
# A displacement is a ground sheet, never a see-through card: gm_fork's river bed is displacements of nature/canal_reeds
# (an alpha-tested reed texture), which drew as bright green opaque card tiles among the water. It is bed, so mud.
DISPLACEMENT_CARD_GROUND = "mud"
BREAKABLE_CLASSES = ("func_breakable", "func_breakable_surf")


def glass_kind(generic, classname):
    """The glass kind (a generic id starting `glass`, from `source_textures.tsv`) or None. A
    reflective-glass brush is glass whatever its texture is called."""
    if generic and (generic.startswith("glass") or generic in SEE_THROUGH):
        return generic
    return "glass" if classname in GLASS_CLASSES else None


def pinned_over_card(surfaces, pinned, texture):
    """A cut-out material with no name hint draws the leaf-card look; where a person pinned a photo set
    on it (banners, shirts, tapestries, printed signs) it draws that set, solid. So does a pinned face
    that only the compile flag calls see-through (its material is not at hand: `why` unknown). A guessed card nobody
    pinned stays leaves only when its measured colour is a plant's: a grey crack decal or a white sign drew as a hedge.
    `pinned(material)` and `texture(material)` are `rules.RuleSet`'s. Returns the material names changed."""
    changed = set()
    for s in surfaces:
        why = (s.props or {}).get("why")
        guessed = why == "alpha_test" and s.glass in ("foliage_card", "grate")
        if not guessed and not (why == "unknown" and not s.glass and not s.decal and not s.water):
            continue
        if _materials._card_by_name(s.material.upper()):
            continue
        pin = pinned(s.material)
        if not str(pin or "").startswith(_pbrmap.GENERIC):
            colour = getattr(s, "colour", None)
            if pin or not guessed or s.glass == "grate" or not colour or _materials.leafy(colour):
                continue
            if (texture(s.material) or ("",))[0] == "foliage_card":     # a person's row
                continue
            pin = None
        hit = texture(s.material)
        s.glass, s.generic = None, pin or s.generic
        s.tint = list(hit[1]) if hit and hit[1] else None
        s.props = dict(s.props, translucent=False, alpha_test=False, why="pin" if pin else "no_plant")
        s.two_sided = s.props["two_sided"]
        changed.add(s.material)
    return changed


def decal_kind(generic):
    """The decal kind (a generic id starting `decal_`, from `source_textures.tsv`) or None: a surface the
    runtime draws alpha-blended over the face under it (parking lines, a painted sign, a fade to black)."""
    return generic if generic and generic.startswith("decal_") else None


import os as _os

# Metres of a drawn-world cell across (x, z) and up (y). A cell is the unit the renderer and GSMapVisibility cull, so
# it is as small as the draw-call cost of a map seen whole allows; GSBSP_CHUNK / GSBSP_CHUNK_Y override for measuring.
CHUNK = float(_os.environ.get("GSBSP_CHUNK", "16"))
CHUNK_Y = float(_os.environ.get("GSBSP_CHUNK_Y", "6"))


def crop_keep(crop):
    """A `keep(point)` for a crop `x0,z0,x1,z1[,ymin,ymax]` (metres, Godot axes), or None for no crop."""
    if crop is None:
        return None
    c = [float(v) for v in crop]
    if len(c) not in (4, 6) or c[0] > c[2] or c[1] > c[3]:
        raise ValueError("a crop is x0,z0,x1,z1[,ymin,ymax] with the low corner first, got %r" % (crop,))
    return lambda p: c[0] <= p[0] <= c[2] and c[1] <= p[2] <= c[3] and (len(c) == 4 or c[4] <= p[1] <= c[5])


def build(bsp, tmap=None, scale=_units.VISUAL, y0=0.0, classify=docboxes.classify_material,
          drawn_classes=DRAWN_BRUSH_ENTITIES, solid_classes=SOLID_BRUSH_ENTITIES, chunk=CHUNK,
          visibility=True, lighting=True, crop=None, materials=None, overlays=False, detail=False, sky_detail=True,
          terrain_alpha=False):
    """The drawn and solid world of a loaded `reader.Bsp` as a `Mesh`, in metres and Godot axes.

    `tmap` is a `texturemap.TextureMap` (the shared list by default). `y0` is subtracted from
    every height, for a game whose floor is at 0. `drawn_classes` and `solid_classes` say which
    brush entities are drawn and which collide. The world's faces are split into `chunk`-metre
    columns (x, z), and `CHUNK_Y` bands up, one surface per material per column, so a renderer culls what is out of
    view instead of drawing one map-sized surface per material (0 turns it off). `visibility` keeps
    the map's precomputed visibility and occluders (`vis.attach`). `lighting` imports the map's
    baked lightmap (`lightmap.pack`) as a second UV set. `crop` is `x0,z0,x1,z1[,ymin,ymax]` in the
    output's metres: a face, hull or brush model whose centre is outside is left out of the mesh, the
    lightmap atlas, the occluders and the visibility sets alike, and so is the 3D sky. `materials` is a
    `materials.tsv` view (`get(name, generic)`); each surface's properties come from its packed
    material record (`materials.Resolver`). `overlays` draws the `info_overlay` decals and `detail`
    the detail grass (`overlays.py`); both are off by default. `sky_detail=False` leaves out the detail
    sprites standing in the 3D skybox room (counted as skipped `detail:sky`): scaled up with the room
    they are cards metres wide, and a runtime that draws them as cut-out cards shows their outlines.
    `terrain_alpha` writes the blend alpha of every displacement, not only of a `blend` material: an original draws
    the material's own second texture, whatever the material is called.
    """
    tmap = tmap or texturemap.load()
    out = Mesh()
    # stock materials as the map's own game has them: two games ship different pixels under one name
    stock = _materials.stock_game()
    stock = stock.for_map(_origmodels.stock_names(bsp, set(bsp.pak_names()))) if stock else stock
    res = _materials.Resolver(bsp.read_pak(out.notes, only=(".vmt", ".vtf")), materials, stock)
    out.scale, out.y0 = scale, y0
    out.source = {"file": os.path.basename(bsp.path), "bytes": len(bsp.d),
                  "sha256": hashlib.sha256(bsp.d).hexdigest(), "bsp_version": bsp.version}
    owners = model_entities(bsp)
    keep = crop_keep(crop)
    sky, k = _sky_setup(bsp, drawn_classes)
    shell, repeats = sky_shell(bsp, sky), sky_repeats(bsp, sky, k)
    if sky is not None:
        out.sky = {"camera": list(sky[0]), "scale": k, "camera_scale": sky[1],
                   "room": [list(sky[2][0]), list(sky[2][1])]}

    def g(p, off):
        q = (p[0] + off[0], p[1] + off[1], p[2] + off[2])
        return (q[0] * scale, q[2] * scale - y0, -q[1] * scale)

    def g_sky(p, off):
        # the engine draws sky point q where the world has (q - camera) * scale
        q = [(p[i] + off[i] - sky[0][i]) * k for i in range(3)]
        return (q[0] * scale, q[2] * scale - y0, -q[1] * scale)

    def gn(n):
        return (n[0], n[2], -n[1])

    models = [(0, None)]
    for mi in sorted(owners):
        if 0 < mi < len(bsp.models):
            models.append((mi, owners[mi]))

    # Per face for the world, per model for a brush entity (a door must not be split by the edge).
    dropped = set()
    model_in = {}
    if keep is not None:
        for mi, ei in models:
            off = tuple(reader.entity_vec(bsp.entities[ei])) if ei is not None else (0.0, 0.0, 0.0)
            if mi > 0:
                pts = [p for fp in (bsp.face_points(f) for f in bsp.model_faces(mi)) if fp for p in fp]
                model_in[mi] = bool(pts) and keep(g([sum(p[i] for p in pts) / len(pts) for i in range(3)], off))
                continue
            for f in bsp.model_faces(0):
                fp = bsp.face_points(f) if f[6] < 0 else [p for t in bsp.displacement_tris(f) for p in t]
                if fp and (_sky_face(bsp, f, off, sky) or not keep(g([sum(p[i] for p in fp) / len(fp) for i in range(3)], off))):
                    dropped.add(id(f))
    if lighting:
        out.ambient = _lightmap.ambient(bsp, scale, y0)
        out.atlas = _lightmap.pack(bsp, [f for f in bsp.faces if not bsp.face_material(f)[1] & reader.SKIP_MASK and id(f) not in dropped])
        out.fullbright = _lightmap.fullbright(bsp)
        if out.atlas is None:
            out.ambient = []  # the cubes of a bake that lit next to nothing go with it

    surfaces = {}
    for mi, ei in models:
        e = bsp.entities[ei] if ei is not None else {}
        cls = e.get("classname", "worldspawn")
        off = tuple(reader.entity_vec(e)) if ei is not None else (0.0, 0.0, 0.0)
        # `at`: the model it is written to. mi stays the source's, whose faces and brushes these are.
        at, at_ei, at_cls = (0, None, "worldspawn") if mi > 0 and joins_world(e) else (mi, ei, cls)
        drawn = mi == 0 or (cls in drawn_classes and not hidden(e))
        if not drawn and mi > 0:
            out.skipped["model:" + cls] += 1
        if drawn:
            sheets = _water_sheets(bsp, mi)
            for f in bsp.model_faces(mi):
                name, flags = bsp.face_material(f)
                if id(f) in dropped or (keep is not None and mi > 0 and not model_in[mi]):
                    out.skipped["crop:face"] += 1
                    continue
                if flags & reader.SKIP_MASK:
                    out.skipped["face:" + reader.clean_material(name)] += 1
                    continue
                hit = tmap.lookup(classify(name))
                if hit is not None and hit[0] == "invisible":
                    if not _hidden_collider(name, f, hit):
                        out.skipped["face:invisible"] += 1     # a decal or fog card drawn opaque is a slab
                        continue
                if _water_underside(bsp, f, name, hit, sheets):
                    out.skipped["face:water_beneath"] += 1     # the liquid shader draws both sides of the top sheet
                    continue
                if id(f) in shell:
                    out.skipped["face:sky3d_shell"] += 1     # the sky the map names shows instead of a closed box
                    continue
                in_sky = _sky_face(bsp, f, off, sky)
                if in_sky and res is not None and not (hit is not None and hit[0] == "water") and res.sky_card(name):
                    out.skipped["face:sky3d_card"] += 1     # the sky behind it shows instead of a slab
                    continue
                if in_sky:
                    out.skipped["face:sky3d_moved"] += 1
                cell = None
                if at == 0 and chunk > 0 and not in_sky:
                    fp = bsp.face_points(f)
                    if fp:
                        c = g([sum(p[i] for p in fp) / len(fp) for i in range(3)], off)
                        cell = [int(math.floor(c[0] / chunk)), int(math.floor(c[2] / chunk))]
                        if CHUNK_Y > 0:
                            cell.append(int(math.floor(c[1] / CHUNK_Y)))
                _add_face(bsp, f, name, at, at_ei, at_cls, e.get("targetname", ""), off, surfaces, tmap,
                          classify, g_sky if in_sky else g, gn, in_sky, cell,
                          out.translucent_unmapped if flags & SURF_TRANS else None, out.atlas, res, flags,
                          repeats.get(name, k) if in_sky else 1.0, terrain_alpha)
        solid = mi == 0 or cls in solid_classes
        if not solid:
            continue
        for bi in sorted(bsp.model_brushes(mi)):
            if bi >= len(bsp.brushes):
                continue
            contents = bsp.brushes[bi][2]
            if not contents & reader.MASK_PLAYERSOLID:
                continue
            pts = bsp.brush_hull(bi)
            if len(pts) < 4:
                out.skipped["hull:degenerate"] += 1
                continue
            if keep is not None and not (model_in[mi] if mi > 0 else keep(g([sum(p[i] for p in pts) / len(pts) for i in range(3)], off))):
                out.skipped["crop:hull"] += 1
                continue
            if sky is not None and all(in_box((p[0] + off[0], p[1] + off[1], p[2] + off[2]), sky[2]) for p in pts):
                out.skipped["hull:sky3d"] += 1      # the sky room is scenery, never stood in
                continue
            names = docboxes.brush_material_names(bsp, bi)
            kind = _materials.hull_kind(names, contents, res.is_opaque)
            planes = []
            for (nx, ny, nz, d) in bsp.brush_planes(bi, off):
                # n.p <= d in map units; in metres with y0, n' = (nx, nz, -ny), d' = d*s - nz*y0
                planes.append((nx, nz, -ny, d * scale - nz * y0))
            out.hulls.append({"brush": bi, "model": at, "entity": at_ei, "classname": at_cls, "kind": kind,
                              "contents": contents, "points": [g(p, off) for p in pts], "planes": planes})
    if overlays:
        _add_overlays(bsp, out, surfaces, tmap, classify, (g, g_sky), gn, chunk, dropped, sky, res)
    if detail:
        _add_detail(bsp, out, surfaces, tmap, classify, (g, g_sky), gn, chunk, keep, sky, sky_detail)
    out.surfaces = [s for s in surfaces.values() if s.index]
    _tint_looks(out.surfaces, tmap, classify)
    for s in out.surfaces:
        s.footing = _footing.word_for(s.material, s.generic, res.surfaceprop(s.material) if res is not None else None)
    out.surfaces.sort(key=lambda s: (s.model, s.chunk or [], s.sky3d, s.displacement, s.material))
    n_glass = sum(1 for s in out.surfaces if s.glass)
    if n_glass:
        out.notes.append("%d glass surfaces (kinds %s)" % (n_glass, ", ".join(sorted({s.glass for s in out.surfaces if s.glass}))))
    n_decal = sum(1 for s in out.surfaces if s.decal)
    if n_decal:
        out.notes.append("%d decal surfaces (kinds %s)" % (n_decal, ", ".join(sorted({s.decal for s in out.surfaces if s.decal}))))
    if out.translucent_unmapped:
        out.notes.append("translucent faces whose texture maps to no glass kind or water, drawn opaque (add a row to "
                         "source_textures.tsv): " + ", ".join("%s %d" % kv for kv in out.translucent_unmapped.most_common(12)))
    if visibility:
        _vis.attach(bsp, out, tmap, classify)
    return out


def _tint_looks(surfaces, tmap, classify):
    """Tint each glass or cut-out surface to its original's colour: untinted, a black pane, a dark combine
    window and a red one all drew as the same pale blue glass. A table row's own tint wins, and an additive
    sheet keeps its tint (alpha-blended dark would darken what the original brightens)."""
    for s in surfaces:
        if not s.glass or s.props and s.props.get("additive"):
            continue
        hit = tmap.lookup(classify(s.material))
        if hit is not None and hit[1]:
            continue
        s.tint = _materials.look_tint(s.glass, s.props and s.props.get("colour") or s.colour) or s.tint


def triangulate(pts, normal):
    """Triangles (index triples into `pts`) for a face's ring. A convex ring is a fan from its first
    point, as ever; a concave one (a doorway cut in a wall face, an L-shaped floor) is ear-clipped,
    because a fan across a concave ring covers what the face does not, and that drew a wedge over a house."""
    n = len(pts)
    ax = max(range(3), key=lambda i: abs(normal[i]))
    u, v = [i for i in range(3) if i != ax]
    flip = normal[ax] < 0
    q = [(p[u], p[v]) for p in pts]
    if flip:
        q = [(y, x) for x, y in q]

    def cross(a, b, c):
        return (q[b][0] - q[a][0]) * (q[c][1] - q[a][1]) - (q[b][1] - q[a][1]) * (q[c][0] - q[a][0])

    area2 = sum(q[i][0] * q[(i + 1) % n][1] - q[(i + 1) % n][0] * q[i][1] for i in range(n))
    sign = 1.0 if area2 >= 0 else -1.0
    if all(sign * cross(i, (i + 1) % n, (i + 2) % n) >= -1e-6 for i in range(n)):
        return [(0, k, k + 1) for k in range(1, n - 1)]
    rest = list(range(n))
    out = []
    guard = n * n
    while len(rest) > 3 and guard > 0:
        guard -= 1
        m = len(rest)
        for i in range(m):
            a, b, c = rest[i - 1], rest[i], rest[(i + 1) % m]
            if sign * cross(a, b, c) <= 1e-9:
                continue
            if any(sign * cross(a, b, d) >= 0 and sign * cross(b, c, d) >= 0 and sign * cross(c, a, d) >= 0
                   for d in rest if d not in (a, b, c)):
                continue
            out.append((a, b, c))
            del rest[i]
            break
        else:
            break
    if len(rest) >= 3:
        out.extend((rest[0], rest[k], rest[k + 1]) for k in range(1, len(rest) - 1))
    return out


def _reads_properties(hit, res, name, flags):
    """Whether a face's material record decides its look. An `invisible` row and a `flat` colour row do, except that a
    flat row never makes an additive sheet (`EFFECTS/*`: a laser beam, a portal) an opaque wall."""
    if hit is None or hit[0] not in ("invisible", "flat"):
        return True
    return hit[0] == "flat" and bool(_pbrmap.plain(name) or res.properties(name, flags)["additive"])


def _surface_props(s, res, name, flags):
    """The surface's material properties; a translucent, cut-out or additive one no table made see-through
    takes the generated look its record implies, so it is never an opaque slab."""
    props = res.properties(name, flags)
    if not (props["translucent"] or props["alpha_test"] or props["additive"] or props["two_sided"]):
        return
    s.props = props
    if s.glass is None:
        kind, why = res.kind(name, s.generic, props)
        if kind:
            s.glass = kind
            faithful = props["additive"] and (props.get("unflagged") or s.generic == "flat")
            s.tint = _materials.tint(props) or s.tint
            if faithful and props.get("colour"):
                # the glow look adds half its tint: twice the texture's own colour keeps a dark sheet dark
                s.tint = [round(min(2 * v, 1.0), 3) for v in props["colour"][:3]]
        # flagged see-through, but its alpha is opaque, or a materials.tsv `opaque` row says so: a wall like any other
        if why == "solid" or (why == "row" and not kind):
            props = dict(props, translucent=False, alpha_test=False)
        s.props = dict(props, why=why)
    s.two_sided = props["two_sided"] and not s.glass


def _cell(g, p, chunk):
    if chunk <= 0:
        return None
    c = g(p, (0.0, 0.0, 0.0))
    cell = [int(math.floor(c[0] / chunk)), int(math.floor(c[2] / chunk))]
    if CHUNK_Y > 0:
        cell.append(int(math.floor(c[1] / CHUNK_Y)))
    return cell


def _extra_surface(surfaces, key, name, cls, tmap, classify, chunk, sky3d=False):
    """The overlay or detail surface of `key`. It takes its texture row's look only: an overlay's packed
    material is nearly always translucent, and read as glass or a leaf card a dirt track would be a sheet
    of glass, so a row that wants a see-through look names a glass kind (`OVERLAYS/DARKEDGE`)."""
    s = surfaces.get(key)
    if s is None:
        s = Surface(0, None, cls, "", reader.clean_material(name))
        hit = tmap.lookup(classify(name))
        if hit is not None:
            s.generic, s.tint = hit[0], (list(hit[1]) if hit[1] else None)
        s.decal = decal_kind(s.generic)
        s.glass = None if s.decal else glass_kind(s.generic, cls)
        s.chunk, s.sky3d = chunk, sky3d
        surfaces[key] = s
    return s


def _add_overlays(bsp, out, surfaces, tmap, classify, gs, gn, chunk, dropped, sky, res=None):
    """Every `info_overlay` on a drawn world face, cut to its faces and lifted off them by render order; one
    in the 3D skybox room moves out with the room's faces (`gs` is the world and the sky transform)."""
    zero = (0.0, 0.0, 0.0)
    faces = {fi for fi in _overlays.world_faces(bsp) if id(bsp.faces[fi]) not in dropped}
    drawn = 0
    for o in bsp.overlays():
        ti = bsp.texinfo[o["texinfo"]] if 0 <= o["texinfo"] < len(bsp.texinfo) else None
        td = int(ti[17]) if ti is not None else -1
        if not 0 <= td < len(bsp.texdata):
            out.skipped["overlay:no_texture"] += 1
            continue
        name = bsp.texnames[bsp.texdata[td][3]]
        hit = tmap.lookup(classify(name))
        if hit is not None and hit[0] == "invisible":
            out.skipped["overlay:invisible"] += 1
            continue
        polys = _overlays.overlay_polys(bsp, o, faces)
        if not polys:
            out.skipped["overlay:no_face"] += 1
            continue
        in_sky = _sky_face(bsp, bsp.faces[polys[0][0]], zero, sky)
        g = gs[1] if in_sky else gs[0]
        pts = [v[0] for q in polys for v in q[2]]
        cell = None if in_sky else _cell(g, [sum(p[i] for p in pts) / len(pts) for i in range(3)], chunk)
        lift = _overlays.LIFT * (1 + o["order"])
        drawn += 1
        for fi, n, ring in polys:
            f = bsp.faces[fi]
            page = (out.atlas.place[id(f)][0] if id(f) in out.atlas.place else 0) if out.atlas is not None else None
            s = _extra_surface(surfaces, ("overlay", name, tuple(cell) if cell else None, page, in_sky), name,
                               "info_overlay", tmap, classify, cell, in_sky)
            s.page = page
            if s.colour is None:
                s.colour = (res.average(name) if res is not None else None) or srgb(bsp.texdata[td][0:3])
                s.texels = [max(1, bsp.texdata[td][4]), max(1, bsp.texdata[td][5])]
            fti = bsp.texinfo[f[5]]
            ids = [s.vertex(g([p[i] + n[i] * lift for i in range(3)], zero), gn(n), uv,
                            _lightmap.uv2(out.atlas, f, fti, base)[1] if out.atlas is not None else None)
                   for p, base, uv in ring]
            for k in range(1, len(ids) - 1):
                if len({ids[0], ids[k], ids[k + 1]}) == 3:
                    s.index.extend((ids[0], ids[k], ids[k + 1]))
    if drawn:
        out.notes.append("%d info_overlay decals drawn" % drawn)


def _add_detail(bsp, out, surfaces, tmap, classify, gs, gn, chunk, keep, sky, sky_detail=True):
    """Every `dprp` detail sprite as two crossed cards in the worldspawn's `detailmaterial`; one in the 3D
    skybox room moves out and scales up with the room's faces."""
    sprites, props = bsp.detail_sprites()
    if not props:
        return
    name = (bsp.entities[0] if bsp.entities else {}).get("detailmaterial", "detail/detailsprites")
    hit = tmap.lookup(classify(name))
    if hit is not None and hit[0] == "invisible":
        out.skipped["detail:invisible"] += len(props)
        return
    zero, up = (0.0, 0.0, 0.0), gn((0.0, 0.0, 1.0))
    drawn = 0
    for p in props:
        if p["type"] != 1 or p["index"] >= len(sprites):
            out.skipped["detail:not_sprite"] += 1
            continue
        in_sky = sky is not None and in_box(p["origin"], sky[2])
        if in_sky and not sky_detail:
            out.skipped["detail:sky"] += 1
            continue
        g = gs[1] if in_sky else gs[0]
        if keep is not None and (in_sky or not keep(g(p["origin"], zero))):     # a crop drops the sky room
            out.skipped["detail:outside"] += 1
            continue
        cell = None if in_sky else _cell(g, p["origin"], chunk)
        s = _extra_surface(surfaces, ("detail", name, tuple(cell) if cell else None, in_sky), name, "detail_sprite",
                           tmap, classify, cell, in_sky)
        s.two_sided = not s.glass
        for card in _overlays.sprite_cards(sprites[p["index"]], p):
            ids = [s.vertex(g(q, zero), up, uv) for q, uv in card]
            s.index.extend((ids[0], ids[1], ids[2], ids[0], ids[2], ids[3]))
        drawn += 1
    if drawn:
        out.notes.append("%d detail sprites drawn as crossed cards (%s)" % (drawn, name))


def _add_face(bsp, f, name, mi, ei, cls, targetname, off, surfaces, tmap, classify, g, gn, sky3d=False,
              chunk=None, trans=None, atlas=None, res=None, flags=0, uv_scale=1.0, terrain_alpha=False):
    disp = f[6] >= 0
    ti = bsp.texinfo[f[5]]
    page = None
    if atlas is not None:
        page = atlas.place[id(f)][0] if id(f) in atlas.place else 0
    emissive = bool(int(ti[16]) & _lightmap.SURF_LIGHT)
    key = (mi, name, disp, sky3d, tuple(chunk) if chunk else None, page, emissive)
    s = surfaces.get(key)
    if s is None:
        s = Surface(mi, ei, cls, targetname, reader.clean_material(name))
        hit = tmap.lookup(classify(name))
        if hit is not None:
            s.generic, s.tint = hit[0], (list(hit[1]) if hit[1] else None)
        if disp and s.generic == "foliage_card":
            s.generic = DISPLACEMENT_CARD_GROUND
        if _is_beneath(name, disp):
            s.generic, s.tint = "water", None    # kept because it is the water; a plaster pin drew it as an opaque slab
        s.water = _is_water(name, s.generic, disp)
        s.water_colour = res.water_colour(name) if s.water and res is not None else None
        s.decal = None if s.water else decal_kind(s.generic)
        s.glass = None if s.water or s.decal else glass_kind(s.generic, cls)
        if res is not None and not s.water and not s.decal and (not sky3d or res.properties(name).get("alpha_test")) and _reads_properties(hit, res, name, flags):
            _surface_props(s, res, name, flags)
        s.displacement = disp
        s.collide = disp and not sky3d
        s.hidden = _hidden_collider(name, f, hit)
        s.sky3d = sky3d
        s.chunk = chunk
        s.page, s.emissive = page, emissive
        surfaces[key] = s
    if trans is not None and not s.water and not s.glass and not s.decal:
        trans[classify(name)] += 1
    td = int(ti[17])
    tw = th = 1
    if 0 <= td < len(bsp.texdata):
        tw, th = max(1, bsp.texdata[td][4]), max(1, bsp.texdata[td][5])
        # The 3D skybox is drawn larger than it was built; its texture is repeated `uv_scale` times so it keeps the texel
        # density of the room it was painted in (not a few huge blurred blocks), as far as `sky_repeats` allows.
        if s.colour is None:
            # the texture's own pixels first: the compiler's reflectivity can be far brighter than them (brick 0.52 for
            # 0.39), which tints a dark floor pale
            s.colour = (res.average(name) if res is not None else None) or srgb(bsp.texdata[td][0:3])
            s.uniform = res is not None and res.uniform(name)
            s.texels = [tw, th]
            if disp and res is not None and "blend" in name.lower():
                mixed = res.layers(name)
                s.layers, s.colour2 = mixed.get("names"), mixed.get("colour2")
        tw, th = tw / uv_scale, th / uv_scale
        # A cutout kind (bars, grate, fence) is generated as a square tile whatever the source texture's
        # shape (512x128 metalrail) or the face's axis scales, so it covers a square of world (the mean of
        # the two sides the source repeat covered) or the bars stretch.
        if s.generic in CUTOUT_TILES:
            lu, lv = math.hypot(*ti[0:3]), math.hypot(*ti[4:7])  # texels per world unit
            if lu > 0 and lv > 0:
                side = math.sqrt((tw / lu) * (th / lv))
                tw, th = side * lu, side * lv

    def uv(p):
        return ((p[0] * ti[0] + p[1] * ti[1] + p[2] * ti[2] + ti[3]) / tw,
                (p[0] * ti[4] + p[1] * ti[5] + p[2] * ti[6] + ti[7]) / th)

    def lm(p):
        return _lightmap.uv2(atlas, f, ti, p)[1] if atlas is not None else None

    if disp:
        blend = terrain_alpha or "blend" in name.lower()
        tris = bsp.displacement_tris(f, with_base=True, with_alpha=True)
        acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
        for t in tris:
            a, b, c = t[0][0], t[1][0], t[2][0]
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - a[i] for i in range(3)]
            # The stored order is the front face, whose right-hand cross points INTO the
            # surface; the outward normal is its negation.
            nn = [-(u[1] * v[2] - u[2] * v[1]), -(u[2] * v[0] - u[0] * v[2]), -(u[0] * v[1] - u[1] * v[0])]
            for p, _base, _al in t:
                k = (round(p[0], 2), round(p[1], 2), round(p[2], 2))
                for i in range(3):
                    acc[k][i] += nn[i]
        for t in tris:
            ids = []
            box = _stretched(t, ti, tw, th)
            for p, base, al in t:
                nn = acc[(round(p[0], 2), round(p[1], 2), round(p[2], 2))]
                ln = math.sqrt(sum(c * c for c in nn)) or 1.0
                # A displacement's texture lies on the flat quad it was drawn from, but where the surface
                # rises steeply that stretches it into blocks; those triangles are box-projected instead,
                # at the texture's own scale.
                ids.append(s.vertex(g(p, off), gn([c / ln for c in nn]), box(p) if box else uv(base), lm(base), al if blend else None))
            if len(set(ids)) == 3:
                s.index.extend(ids)
        return
    pts = bsp.face_points(f)
    if len(pts) < 3:
        return
    n = gn(bsp.planes[f[0]][:3])
    ring = [s.vertex(g(p, off), n, uv(p), lm(p)) for p in pts]
    for a, b, c in triangulate(pts, bsp.planes[f[0]][:3]):
        tri = (ring[a], ring[b], ring[c])
        if len(set(tri)) == 3:
            s.index.extend(tri)


STRETCH = 1.8   # a displaced triangle this many times the area of its flat base triangle has its texture box-projected


def _area(a, b, c):
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    return 0.5 * math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2 + (u[2] * v[0] - u[0] * v[2]) ** 2 + (u[0] * v[1] - u[1] * v[0]) ** 2)


def _stretched(tri, ti, tw, th):
    """None while a displaced triangle's flat-quad texture is not stretched; else a function mapping a
    source-space point to a box-projected texture coordinate (dominant axis of the triangle, the texinfo's own scale)."""
    p = [v[0] for v in tri]
    base = _area(*[v[1] for v in tri])
    cur = _area(*p)
    if base <= 1e-6 or cur < STRETCH * base:
        return None
    u = [p[1][i] - p[0][i] for i in range(3)]
    w = [p[2][i] - p[0][i] for i in range(3)]
    n = [abs(u[1] * w[2] - u[2] * w[1]), abs(u[2] * w[0] - u[0] * w[2]), abs(u[0] * w[1] - u[1] * w[0])]
    axis = n.index(max(n))
    ia, ib = [(1, 2), (0, 2), (0, 1)][axis]
    su = math.sqrt(ti[0] ** 2 + ti[1] ** 2 + ti[2] ** 2) / tw
    sv = math.sqrt(ti[4] ** 2 + ti[5] ** 2 + ti[6] ** 2) / th
    return lambda q: (q[ia] * su, q[ib] * sv)


# --- writing ------------------------------------------------------------------------------

def manifest(mesh, credit=None, name=None):
    # A map without a 3D skybox room has no `sky3d` key: a null got past readers' `get("sky3d", {})` and broke them.
    sky = {} if mesh.sky is None else {"sky3d": mesh.sky}
    return {"format": FORMAT, "version": VERSION if mesh.atlas is not None or mesh.ambient else 1, "name": name,
            "units": {"length": "metres", "metres_per_unit": mesh.scale, "y0": mesh.y0,
                      "axes": "Godot (x, z, -y) of the map's", "vertex": LAYOUT,
                      "uv": "source texture coordinate / source texture size"},
            "source": mesh.source, "credit": credit or {}, "counts": mesh.counts(), **sky,
            "skipped": dict(sorted(mesh.skipped.items())), "notes": mesh.notes}


def write(mesh, prefix, credit=None, name=None, extra=None):
    """Write `<prefix>.json` and `<prefix>.bin`; returns the manifest. `extra` is merged into
    the manifest (the CLI puts `movers`, `volumes`, `destinations` and `entity_report` there)."""
    doc = manifest(mesh, credit, name)
    doc.update(extra or {})
    blob = bytearray()
    surfaces = []
    for s in mesh.surfaces:
        n = len(s.verts)
        poff = len(blob)
        blob += struct.pack("<%df" % (3 * n), *[c for v in s.verts for c in v[0]])
        noff = len(blob)
        blob += struct.pack("<%df" % (3 * n), *[c for v in s.verts for c in v[1]])
        uoff = len(blob)
        blob += struct.pack("<%df" % (2 * n), *[c for v in s.verts for c in v[2]])
        uv2off = None
        if s.page is not None:
            uv2off = len(blob)
            blob += struct.pack("<%df" % (2 * n), *[c for uv in s.uv2 for c in uv])
        aoff = None
        if s.alpha and any(a is not None for a in s.alpha):
            aoff = len(blob)
            blob += struct.pack("<%df" % n, *[0.0 if a is None else a for a in s.alpha])
        ioff = len(blob)
        blob += struct.pack("<%dI" % len(s.index), *s.index)
        area = 0.0
        for t in range(0, len(s.index), 3):
            a, b, c = (s.verts[i][0] for i in s.index[t:t + 3])
            ux, uy, uz, vx, vy, vz = b[0] - a[0], b[1] - a[1], b[2] - a[2], c[0] - a[0], c[1] - a[1], c[2] - a[2]
            area += 0.5 * ((uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2 + (ux * vy - uy * vx) ** 2) ** 0.5
        rec = {"area": round(area, 2), "model": s.model, "entity": s.entity, "classname": s.classname, "material": s.material,
               "generic": s.generic, "vertex_count": n, "position_offset": poff,
               "normal_offset": noff, "uv_offset": uoff,
               "index_offset": ioff, "index_count": len(s.index)}
        if aoff is not None:
            rec["alpha_offset"] = aoff
        if uv2off is not None:
            rec["uv2_offset"] = uv2off
            rec["lightmap_page"] = s.page
        if s.emissive:
            rec["emissive"] = True
        for k in ("targetname", "tint", "colour", "water_colour", "texels", "chunk", "layers", "colour2"):
            v = getattr(s, k)
            if v:
                rec[k] = v
        word = s.footing or _footing.word_for(s.material, s.generic)
        if word and s.collide:
            rec["surface"] = word
        for k in ("water", "displacement", "collide", "sky3d", "hidden", "uniform"):
            if getattr(s, k):
                rec[k] = True
        if s.glass:
            rec["glass"] = s.glass
        if s.decal:
            rec["decal"] = s.decal
        if s.two_sided:
            rec["two_sided"] = True
        if s.props:
            rec["material_flags"] = sorted(k for k in ("translucent", "alpha_test", "additive", "two_sided", "selfillum") if s.props.get(k))
        if s.clusters is not None:
            rec["clusters"] = s.clusters
        surfaces.append(rec)
    grid = None
    if any("surface" not in h for h in mesh.hulls):
        grid = _footing.face_samples([(s.footing or _footing.word_for(s.material, s.generic),
                                       [v[0] for v in s.verts], s.index)
                                      for s in mesh.surfaces if not (s.sky3d or s.decal or s.water)])
    hulls = []
    for h in mesh.hulls:
        poff = len(blob)
        for p in h["points"]:
            blob += struct.pack("<3f", *p)
        qoff = len(blob)
        for q in h["planes"]:
            blob += struct.pack("<4f", *q)
        hulls.append({"brush": h["brush"], "model": h["model"], "entity": h["entity"], "kind": h["kind"],
                      "point_offset": poff, "point_count": len(h["points"]),
                      "plane_offset": qoff, "plane_count": len(h["planes"])})
        word = h["surface"] if "surface" in h else _footing.hull_word(grid, h["points"], h["planes"], h["kind"])
        if word:
            hulls[-1]["surface"] = word
    if mesh.atlas is not None:
        pages = []
        for img, height in zip(mesh.atlas.pages, mesh.atlas.heights):
            pages.append({"offset": len(blob), "width": _lightmap.PAGE, "height": height})
            blob += img.astype("<u4").tobytes()
        doc["lightmap"] = {"format": "rgbe9995", "page_width": _lightmap.PAGE, "pages": pages,
                           "lit_faces": mesh.atlas.lit_faces, "texels": mesh.atlas.texels, "scale": mesh.atlas.scale,
                           "burnt_fraction": round(mesh.atlas.burnt, 4)}
        if mesh.fullbright:
            doc["lightmap"]["fullbright"] = True
    if mesh.ambient:
        aoff = len(blob)
        for x, y, z, cube in mesh.ambient:
            blob += struct.pack("<21f", x, y, z, *[c for rgb in cube for c in rgb])
        doc.setdefault("lightmap", {})["ambient"] = {"offset": aoff, "count": len(mesh.ambient), "stride": 84}
    doc["surfaces"] = surfaces
    doc["hulls"] = hulls
    if mesh.vis is not None:
        doc["vis"] = _vis.pack(mesh.vis, blob)
    packed = gzip.compress(bytes(blob), compresslevel=9, mtime=0)
    doc["bin"] = {"file": os.path.basename(prefix) + ".bin", "compression": "gzip", "bytes": len(blob),
                  "stored_bytes": len(packed), "sha256": hashlib.sha256(packed).hexdigest()}
    os.makedirs(os.path.dirname(os.path.abspath(prefix)) or ".", exist_ok=True)
    with open(prefix + ".bin", "wb") as f:
        f.write(packed)
    dump_manifest(doc, prefix + ".json")
    return doc


def dump_manifest(doc, path):
    """Write a manifest compact (sorted keys, no padding): indent=1 made it nearly twice the size, and it is generated, never hand-edited."""
    with open(path, "w") as f:
        json.dump(doc, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")


def read(prefix):
    """(manifest, Mesh) back from `write`'s files: the round trip the tests and a checker use."""
    with open(prefix + ".json") as f:
        doc = json.load(f)
    with open(prefix + ".bin", "rb") as f:
        blob = f.read()
    # A .bin is gitignored next to a committed .json: a stale one decodes into garbage hulls without this check.
    want = doc.get("bin", {}).get("sha256")
    if want and hashlib.sha256(blob).hexdigest() != want:
        raise ValueError("%s.bin does not match its manifest (stale or partial; regenerate the pair)" % prefix)
    if doc.get("bin", {}).get("compression") == "gzip":
        blob = gzip.decompress(blob)
    if doc.get("format") != FORMAT or int(doc.get("version", 0)) > VERSION:
        raise ValueError("%s is not a %s v%d manifest" % (prefix, FORMAT, VERSION))
    m = Mesh()
    m.scale = doc["units"]["metres_per_unit"]
    for rec in doc["surfaces"]:
        s = Surface(rec["model"], rec["entity"], rec["classname"], rec.get("targetname", ""), rec["material"])
        s.generic, s.water, s.displacement = rec.get("generic"), rec.get("water", False), rec.get("displacement", False)
        s.glass, s.decal = rec.get("glass"), rec.get("decal")
        s.collide, s.sky3d, s.tint, s.colour = rec.get("collide", False), rec.get("sky3d", False), rec.get("tint"), rec.get("colour")
        s.water_colour = rec.get("water_colour")
        s.texels, s.chunk = rec.get("texels"), rec.get("chunk")
        s.hidden, s.uniform = rec.get("hidden", False), rec.get("uniform", False)
        s.footing = rec.get("surface", "")
        s.layers, s.colour2 = rec.get("layers"), rec.get("colour2")
        n = rec["vertex_count"]
        pos = struct.unpack_from("<%df" % (3 * n), blob, rec["position_offset"])
        nor = struct.unpack_from("<%df" % (3 * n), blob, rec["normal_offset"])
        uvs = struct.unpack_from("<%df" % (2 * n), blob, rec["uv_offset"])
        uv2 = struct.unpack_from("<%df" % (2 * n), blob, rec["uv2_offset"]) if "uv2_offset" in rec else None
        s.page, s.emissive = rec.get("lightmap_page"), rec.get("emissive", False)
        al = struct.unpack_from("<%df" % n, blob, rec["alpha_offset"]) if "alpha_offset" in rec else None
        for i in range(n):
            s.alpha.append(al[i] if al else None)
            s.verts.append((pos[3 * i:3 * i + 3], nor[3 * i:3 * i + 3], uvs[2 * i:2 * i + 2]))
            s.uv2.append(uv2[2 * i:2 * i + 2] if uv2 else None)
        s.index = list(struct.unpack_from("<%dI" % rec["index_count"], blob, rec["index_offset"]))
        m.surfaces.append(s)
    for rec in doc["hulls"]:
        pts = [struct.unpack_from("<3f", blob, rec["point_offset"] + 12 * i) for i in range(rec["point_count"])]
        pls = [struct.unpack_from("<4f", blob, rec["plane_offset"] + 16 * i) for i in range(rec["plane_count"])]
        m.hulls.append({"brush": rec["brush"], "model": rec["model"], "entity": rec["entity"], "kind": rec["kind"],
                        "points": pts, "planes": pls, "surface": rec.get("surface", "")})
    return doc, m


def write_collision(src_prefix, out_prefix, select=None):
    """A hull-only copy of a written mesh (no faces): what a server that draws nothing collides
    with. `select(hulls)` returns the hulls to keep; the movers stay, for their model origins."""
    man, m = read(src_prefix)
    m.y0, m.source, m.sky = man["units"].get("y0", 0.0), man.get("source") or {}, man.get("sky3d")
    m.surfaces, m.vis = [], None
    m.hulls = select(m.hulls) if select else m.hulls
    return write(m, out_prefix, man.get("credit"), man.get("name"), {"movers": man.get("movers", [])})


# --- checking what was kept ---------------------------------------------------------------

class _TriGrid:
    """Triangles bucketed on a coarse 3D grid, for "is this point on some triangle?"."""

    def __init__(self, tris, cell=1.0):
        self.cell, self.cells = cell, collections.defaultdict(list)
        for t in tris:
            if _tri_area(*t) < 1e-12:
                continue        # a sliver has no surface to be near, and its edges divide by zero
            lo = [min(p[k] for p in t) for k in range(3)]
            hi = [max(p[k] for p in t) for k in range(3)]
            for x in range(int(math.floor(lo[0] / cell)), int(math.floor(hi[0] / cell)) + 1):
                for y in range(int(math.floor(lo[1] / cell)), int(math.floor(hi[1] / cell)) + 1):
                    for z in range(int(math.floor(lo[2] / cell)), int(math.floor(hi[2] / cell)) + 1):
                        self.cells[(x, y, z)].append(t)

    def near(self, p, eps):
        c = tuple(int(math.floor(p[k] / self.cell)) for k in range(3))
        for t in self.cells.get(c, ()):
            if _point_tri_distance(p, t) <= eps:
                return True
        return False


def _point_tri_distance(p, t):
    """Distance from a point to a triangle (Ericson's closest-point test)."""
    a, b, c = t

    def sub(u, v):
        return (u[0] - v[0], u[1] - v[1], u[2] - v[2])

    def dot(u, v):
        return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
    ab, ac, ap = sub(b, a), sub(c, a), sub(p, a)
    d1, d2 = dot(ab, ap), dot(ac, ap)
    if d1 <= 0 and d2 <= 0:
        q = a
    else:
        bp = sub(p, b)
        d3, d4 = dot(ab, bp), dot(ac, bp)
        cp = sub(p, c)
        d5, d6 = dot(ab, cp), dot(ac, cp)
        vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
        if d3 >= 0 and d4 <= d3:
            q = b
        elif d6 >= 0 and d5 <= d6:
            q = c
        elif vc <= 0 and d1 >= 0 and d3 <= 0:
            v = d1 / (d1 - d3)
            q = (a[0] + v * ab[0], a[1] + v * ab[1], a[2] + v * ab[2])
        elif vb <= 0 and d2 >= 0 and d6 <= 0:
            w = d2 / (d2 - d6)
            q = (a[0] + w * ac[0], a[1] + w * ac[1], a[2] + w * ac[2])
        elif va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
            w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
            q = (b[0] + w * (c[0] - b[0]), b[1] + w * (c[1] - b[1]), b[2] + w * (c[2] - b[2]))
        else:
            den = 1.0 / (va + vb + vc)
            v, w = vb * den, vc * den
            q = (a[0] + ab[0] * v + ac[0] * w, a[1] + ab[1] * v + ac[1] * w, a[2] + ab[2] * v + ac[2] * w)
    d = sub(p, q)
    return math.sqrt(dot(d, d))


def _sample_tri(t, rng):
    r1, r2 = rng.random(), rng.random()
    if r1 + r2 > 1.0:
        r1, r2 = 1.0 - r1, 1.0 - r2
    a, b, c = t
    return tuple(a[k] + r1 * (b[k] - a[k]) + r2 * (c[k] - a[k]) for k in range(3))


def source_drawn(bsp, scale=_units.VISUAL, y0=0.0, drawn_classes=DRAWN_BRUSH_ENTITIES):
    """Every triangle the SOURCE draws, independently of `build`'s grouping: the reference.
    3D skybox faces are placed where the engine draws them, as `build` places them."""
    sky, k = _sky_setup(bsp, drawn_classes)
    shell = sky_shell(bsp, sky)
    out = []
    for mi, _ei, _e, off in _drawn_models(bsp, drawn_classes):
        for f in bsp.model_faces(mi):
            name, flags = bsp.face_material(f)
            if flags & reader.SKIP_MASK or (f[6] < 0 and UNSEEN_TOOLS.match(reader.clean_material(name).upper())):
                continue
            if id(f) in shell:
                continue
            if _sky_face(bsp, f, off, sky):
                def g(p, off=off):
                    q = [(p[i] + off[i] - sky[0][i]) * k for i in range(3)]
                    return (q[0] * scale, q[2] * scale - y0, -q[1] * scale)
            else:
                def g(p, off=off):
                    return ((p[0] + off[0]) * scale, (p[2] + off[2]) * scale - y0, -(p[1] + off[1]) * scale)
            if f[6] >= 0:
                out.extend((g(t[0]), g(t[1]), g(t[2])) for t in bsp.displacement_tris(f))
            else:
                p = [g(q) for q in bsp.face_points(f)]
                out.extend((p[0], p[k2], p[k2 + 1]) for k2 in range(1, len(p) - 1))
    return out


def coverage(bsp, mesh, per_m2=4.0, eps=0.02, solid_samples=20000, seed=1):
    """How much of the source survived, by sampling the source and asking the output.

    `drawn`: area-weighted points on every face the source draws (world and drawn brush
    entities, displacements included), each counted when it lies within `eps` metres of an
    output triangle. `solid`: points inside the source's player-solid brushes, counted when
    inside an output hull (by the hull's own planes). Both are shares 0..1, with the source
    totals; `missing` lists the materials whose drawn area went missing most.
    """
    rng = random.Random(seed)
    grid = _TriGrid(list(mesh.triangles()), cell=1.0)
    src = source_drawn(bsp, mesh.scale, mesh.y0)
    total = hit = 0
    area = 0.0
    for t in src:
        a = _tri_area(*t)
        area += a
        n = int(a * per_m2) + (1 if rng.random() < (a * per_m2) % 1.0 else 0)
        for _ in range(n):
            total += 1
            if grid.near(_sample_tri(t, rng), eps):
                hit += 1
    # Solids: brushes of the world and the solid brush entities that a player is stopped by.
    # The 3D skybox room is skipped as `build` skips it: scenery, never stood in.
    owners = model_entities(bsp)
    sky = skybox_of(bsp)
    brushes = []
    for mi in [0] + sorted(owners):
        if not 0 <= mi < len(bsp.models):
            continue
        e = bsp.entities[owners[mi]] if mi in owners else {}
        if mi > 0 and e.get("classname") not in SOLID_BRUSH_ENTITIES:
            continue
        off = reader.entity_vec(e) if mi > 0 else (0.0, 0.0, 0.0)
        for bi in bsp.model_brushes(mi):
            if bi < len(bsp.brushes) and bsp.brushes[bi][2] & reader.MASK_PLAYERSOLID:
                pts = bsp.brush_hull(bi)
                if len(pts) < 4 or (sky is not None and all(
                        in_box((p[0] + off[0], p[1] + off[1], p[2] + off[2]), sky[2]) for p in pts)):
                    continue
                brushes.append((bi, off, pts))
    vols = []
    for bi, off, pts in brushes:
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        vols.append(max(1e-6, (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2])))
    hulls = collections.defaultdict(list)
    for h in mesh.hulls:
        lo = [min(p[k] for p in h["points"]) for k in range(3)]
        hi = [max(p[k] for p in h["points"]) for k in range(3)]
        for x in range(int(math.floor(lo[0] / 2.0)), int(math.floor(hi[0] / 2.0)) + 1):
            for z in range(int(math.floor(lo[2] / 2.0)), int(math.floor(hi[2] / 2.0)) + 1):
                hulls[(x, z)].append(h)
    s_total = s_hit = 0
    if brushes:
        for _ in range(solid_samples):
            bi, off, pts = rng.choices(brushes, weights=vols)[0]
            lo = [min(p[k] for p in pts) for k in range(3)]
            hi = [max(p[k] for p in pts) for k in range(3)]
            for _try in range(20):
                q = tuple(lo[k] + rng.random() * (hi[k] - lo[k]) for k in range(3))
                if bsp.point_in_brush(bi, q, epsilon=-0.01):
                    break
            else:
                continue
            gp = ((q[0] + off[0]) * mesh.scale, (q[2] + off[2]) * mesh.scale - mesh.y0, -(q[1] + off[1]) * mesh.scale)
            s_total += 1
            for h in hulls.get((int(math.floor(gp[0] / 2.0)), int(math.floor(gp[2] / 2.0))), ()):
                if all(pl[0] * gp[0] + pl[1] * gp[1] + pl[2] * gp[2] <= pl[3] + 1e-3 for pl in h["planes"]):
                    s_hit += 1
                    break
    return {"drawn": hit / total if total else 1.0, "drawn_samples": total, "drawn_area_m2": round(area, 1),
            "solid": s_hit / s_total if s_total else 1.0, "solid_samples": s_total,
            "source_triangles": len(src), "output_triangles": mesh.counts()["triangles"]}


def silhouette(tris, cell=0.5, axis=1):
    """The set of grid cells a list of triangles covers seen along `axis` (1: from above)."""
    keep = [k for k in range(3) if k != axis]
    out = set()
    for t in tris:
        a, b, c = ([p[k] for k in keep] for p in t)
        lo = [min(a[i], b[i], c[i]) for i in range(2)]
        hi = [max(a[i], b[i], c[i]) for i in range(2)]
        for x in range(int(math.floor(lo[0] / cell)), int(math.floor(hi[0] / cell)) + 1):
            for y in range(int(math.floor(lo[1] / cell)), int(math.floor(hi[1] / cell)) + 1):
                px, py = (x + 0.5) * cell, (y + 0.5) * cell
                if _in_tri2(px, py, a, b, c, cell * 0.5):
                    out.add((x, y))
    return out


def _in_tri2(px, py, a, b, c, pad):
    def side(p, q):
        return (q[0] - p[0]) * (py - p[1]) - (q[1] - p[1]) * (px - p[0])
    d1, d2, d3 = side(a, b), side(b, c), side(c, a)
    if (d1 >= 0 and d2 >= 0 and d3 >= 0) or (d1 <= 0 and d2 <= 0 and d3 <= 0):
        return True
    # A sliver seen edge-on (a wall from above) covers the cells it passes through.
    for p, q in ((a, b), (b, c), (c, a)):
        dx, dy = q[0] - p[0], q[1] - p[1]
        ln2 = dx * dx + dy * dy
        tt = 0.0 if ln2 == 0 else max(0.0, min(1.0, ((px - p[0]) * dx + (py - p[1]) * dy) / ln2))
        if math.hypot(px - (p[0] + tt * dx), py - (p[1] + tt * dy)) <= pad:
            return True
    return False


def silhouette_diff(bsp, mesh, cell=0.5):
    """Top-down and side silhouettes of the source and the output: the share of source cells
    the output also covers, per view."""
    src = source_drawn(bsp, mesh.scale, mesh.y0)
    got = list(mesh.triangles())
    out = {}
    for label, axis in (("top", 1), ("side_x", 0), ("side_z", 2)):
        a, b = silhouette(src, cell, axis), silhouette(got, cell, axis)
        out[label] = {"source_cells": len(a), "kept": len(a & b) / len(a) if a else 1.0, "extra": len(b - a)}
    return out


def breakables(bsp, mesh):
    """One record a brush entity that breaks (`func_breakable`, `func_breakable_surf`): `model`,
    `entity`, `classname`, `targetname`, `health` (the map's, else 1: one hit breaks a pane),
    `glass` (the kind when every drawn surface of the model is glass, else None) and `material`
    (the entity's own material number). The game decides what each does; a glass one is what
    `GSMapGlass` breaks."""
    drawn = collections.defaultdict(list)
    for s in mesh.surfaces:
        drawn[s.model].append(s)
    out = []
    for mi, ei in sorted(model_entities(bsp).items()):
        e = bsp.entities[ei]
        if e.get("classname") not in BREAKABLE_CLASSES or mi == 0:
            continue
        kinds = {s.glass for s in drawn.get(mi, [])}
        try:
            health = float(str(e.get("health", "")).split()[0])
        except (ValueError, IndexError):
            health = 0.0
        out.append({"model": mi, "entity": ei, "classname": e["classname"], "targetname": e.get("targetname", ""),
                    "health": health if health > 0 else 1.0,
                    "glass": next(iter(kinds)) if len(kinds) == 1 and None not in kinds else None,
                    "material": _int(e.get("material"))})
    return out



def _int(v):
    try:
        return int(float(str(v).split()[0]))
    except (ValueError, IndexError):
        return 0
