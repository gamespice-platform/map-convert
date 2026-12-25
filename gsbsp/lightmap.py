"""A map's baked lighting (vrad's lightmap) packed into atlas pages, one placement per face.

Source stores a face's lighting as `width x height` RGBE texels at `lightofs` in lump 8 (LDR) or
53 (HDR): per light style, one base sample and, on a bumped face (`SURF_BUMPLIGHT`), three
directional ones after it. The base samples of a face's styles are summed, each at the level it
shows when the map starts (`style_levels`); the bump directions are not kept. A texel is
`c * 2^e / 255` in linear light.

The atlas pages are `RGB9E5` (Godot's `Image.FORMAT_RGBE9995`): four bytes a texel, HDR, filterable.
A face is placed with one texel of replicated border, and its vertices sample the texel centres.
"""

import numpy as np

from . import reader

PAGE = 2048
PAD = 1
SURF_LIGHT, SURF_NOLIGHT, SURF_BUMPLIGHT = 0x1, 0x400, 0x800
LUMP_LIGHTING_HDR, LUMP_FACES_HDR = 53, 58
WHITE = 4           # the unlit patch at the page-0 origin, in texels
# A bake whose sun is far brighter than the engine's range (light_environment brightness 200: surf_olympics, 11 % of its texels
# above 3 and some at 40) draws every sunlit wall as flat white, textures gone. Source's LDR path clamps such light; when
# `BURNT_FRACTION` of the texels are above `BURNT_PEAK` the whole bake is capped at `BURNT_CAP`, hue kept (a texel's channels
# scale together), so a sunlit wall shows its texture. Ordinary bakes (a few percent above 1, machinery 31 % above 1.5) pass untouched.
BURNT_PEAK, BURNT_FRACTION, BURNT_CAP = 3.0, 0.02, 1.0
# A bake whose 95th-percentile texel peak is under DIM_PEAK (a -fast or lightless compile: bhop_aztec peaks at 0.08) is
# exposed up so its brightest texels reach DIM_TARGET, by at most DIM_MAX_SCALE: the world keeps its shading instead of
# sitting under the renderer's visibility floor as one flat grey.
DIM_PEAK, DIM_TARGET, DIM_MAX_SCALE = 0.35, 0.7, 16.0
# Never past the median texel of the ordinary bakes (0.164 over 176 maps): surf_2heaven_b1 is evenly lit, with few bright
# texels but a median of 0.088, and exposing it by its peak alone (4.4) drew it over twice as bright as an ordinary map.
# Nor may exposure burn a bake that was not: its 99th percentile stays under BURNT_PEAK.
DIM_MEDIAN = 0.164
# A map compiled with no light entity at all (whitehouse, cartersville-highschool, chupong-mountain) still gets a lightmap:
# vrad's floor, 204 * 2^-11 / 255 = 0.0004, on every texel and ambient cube. Exposure cannot bring back shading that was
# never baked, it only drew the map as one flat level, so a bake whose 99th-percentile texel is under EMPTY_PEAK is dropped
# (and its ambient cubes with it) and the map is drawn by the runtime's own light. A map with no lighting lump is another case (`fullbright`).
# The same goes for a map whose few lamps reach a corner of it: surf_greatriver has 97.6 % of its texels at that floor and drew
# its spawn solid black. EMPTY_FRACTION of texels under EMPTY_PEAK is no bake either (the next highest map has 53 %).
EMPTY_PEAK, EMPTY_FRACTION = 0.002, 0.9
# The default patterns of styles 1-12 ('a' is dark, 'm' normal, 'z' double). A styled light is added at its pattern's mean,
# what the eye averages a flicker or pulse to; a style with no pattern draws at 'm'.
PATTERNS = {
    1: "mmnmmommommnonmmonqnmmo", 2: "abcdefghijklmnopqrstuvwxyzyxwvutsrqponmlkjihgfedcba",
    3: "mmmmmaaaaammmmmaaaaaabcdefgabcdefg", 4: "mamamamamama", 5: "jklmnopqrstuvwxyzyxwvutsrqponmlkj",
    6: "nmonqnmomnmomomno", 7: "mmmaaaabcdefgmmmmaaaammmaamm", 8: "mmmaaammmaaammmabcdefaaaammmmabcdefmmmaaaa",
    9: "aaaaaaaazzzzzzzz", 10: "mmamammmmammamamaaamammma", 11: "abcdefghijklmnopqrrqponmlkjihgfedcba",
    12: "mmnnmmnnnmmnn",
}
FIRST_NAMED = 32    # vrad gives each named (switchable) light its own style from 32 up and writes it into the entity's `style`


def rgb9e5(rgb):
    """float (..., 3) -> uint32 (...) in the shared-exponent format the GPU reads."""
    c = np.clip(rgb.astype(np.float64), 0.0, 65408.0)
    top = np.maximum(c.max(axis=-1), 2.0 ** -16)
    exp = np.maximum(-16.0, np.floor(np.log2(top))) + 16
    denom = 2.0 ** (exp - 24)
    over = np.floor(top / denom + 0.5) >= 512
    exp = np.where(over, exp + 1, exp)
    denom = np.where(over, denom * 2, denom)
    m = np.minimum(np.floor(c / denom[..., None] + 0.5), 511).astype(np.uint32)
    return m[..., 0] | (m[..., 1] << 9) | (m[..., 2] << 18) | (exp.astype(np.uint32) << 27)


class Atlas:
    """Pages of packed luxels; `place[id(face)]` is (page, x, y) of the face's first texel."""

    def __init__(self):
        self.pages = []
        self.heights = []
        self.place = {}
        self.lit_faces = 0
        self.texels = 0
        self.burnt = 0.0    # the fraction of texels above BURNT_PEAK in the source bake
        self.scale = 1.0    # the linear exposure the renderer applies to the pages (above 1 for a dim bake)


def _light_lump(bsp):
    ldr = bsp._lump(reader.LUMP_LIGHTING)
    if len(ldr):
        return ldr, bsp.faces
    hdr = bsp._lump(LUMP_LIGHTING_HDR)
    hf = bsp._lump(LUMP_FACES_HDR)
    if len(hdr) and len(hf) == 56 * len(bsp.faces):
        import struct
        return hdr, [struct.unpack_from(reader.FMT_FACE, hf, 56 * i) for i in range(len(bsp.faces))]
    return b"", bsp.faces


def pattern_level(pattern):
    """The mean brightness of a light style pattern, 'm' = 1."""
    codes = [ord(c) - ord("a") for c in str(pattern).lower() if "a" <= c <= "z"]
    return sum(codes) / (12.0 * len(codes)) if codes else 1.0


def style_levels(entities):
    """{style: level} for the styles a map does not start at 1: the patterned ones, and a named style at 0 when every
    light carrying it starts off (spawnflags 1). A style missing from it draws at 1."""
    levels = {k: pattern_level(v) for k, v in PATTERNS.items()}
    named = {}
    for e in entities or []:
        if not str(e.get("classname", "")).startswith("light") or "style" not in e:
            continue
        try:
            style = int(e.get("style"))
            flags = int(e.get("spawnflags") or 0)
        except ValueError:
            continue
        if style >= FIRST_NAMED:
            on = not flags & 1
            level = pattern_level(e["pattern"]) if on and e.get("pattern") else float(on)
            named[style] = max(named.get(style, 0.0), level)
    levels.update(named)
    return levels


def luxels(bsp, face, lumps, levels=None):
    """The (h, w, 3) linear colours of one face, every style's base sample at its starting level (`style_levels`;
    None = all at 1), or None when it has no lighting."""
    light, faces = lumps
    ti = bsp.texinfo[face[5]] if 0 <= face[5] < len(bsp.texinfo) else None
    if ti is None or int(ti[16]) & SURF_NOLIGHT or face[9] < 0:
        return None
    w, h = face[13] + 1, face[14] + 1
    per = 4 if int(ti[16]) & SURF_BUMPLIGHT else 1
    out = None
    for slot, style in enumerate(face[8][:4]):
        if style == 255:
            break
        at = face[9] + slot * per * w * h * 4
        if at + w * h * 4 > len(light):
            break
        raw = np.frombuffer(light, dtype=np.uint8, count=w * h * 4, offset=at).reshape(h, w, 4)
        e = raw[..., 3].astype(np.int8).astype(np.float64)
        lx = raw[..., :3].astype(np.float64) * (2.0 ** e)[..., None] / 255.0
        level = 1.0 if style == 0 or levels is None else levels.get(style, 1.0)
        out = lx * level if out is None else out + lx * level
    return out


def exposure_for(peaks):
    """The `lightmap.scale` of a bake from its texels' peak channels: 1 unless the bake is dim (see `DIM_PEAK`)."""
    p95 = float(np.percentile(peaks, 95))
    if not 0.0 < p95 < DIM_PEAK:
        return 1.0
    p50, p99 = (max(float(np.percentile(peaks, q)), 1e-9) for q in (50, 99))
    return round(max(1.0, min(DIM_MAX_SCALE, DIM_TARGET / p95, DIM_MEDIAN / p50, BURNT_PEAK / p99)), 3)


def page_peaks(doc, blob):
    """The peak channel of every atlas texel a written world's triangles sample (`blob` is its unpacked .bin): each
    triangle's UV2 rectangle, so unused page space, borders and the unlit white patch are left out."""
    pages = (doc.get("lightmap") or {}).get("pages", [])
    used = [np.zeros((p["height"], p["width"]), dtype=bool) for p in pages]
    for s in doc.get("surfaces", []):
        if "uv2_offset" not in s or s.get("lightmap_page") is None or s.get("emissive"):
            continue
        page = s["lightmap_page"]
        height, width = used[page].shape
        uv = np.frombuffer(blob, dtype="<f4", count=2 * s["vertex_count"], offset=s["uv2_offset"]).reshape(-1, 2)
        tri = (uv * (width, height))[np.frombuffer(blob, dtype="<u4", count=s["index_count"], offset=s["index_offset"])]
        tri = tri.reshape(-1, 3, 2)
        lo = np.maximum(np.floor(tri.min(axis=1) + 1e-3).astype(np.int64), 0)
        hi = np.ceil(tri.max(axis=1) - 1e-3).astype(np.int64)
        for (x0, y0), (x1, y1) in zip(lo.tolist(), hi.tolist()):
            used[page][y0:y1, x0:x1] = True
    out = []
    for i, page in enumerate(pages):
        if i == 0:
            used[0][:WHITE + 2 * PAD, :WHITE + 2 * PAD] = False
        v = np.frombuffer(blob, dtype="<u4", count=page["width"] * page["height"], offset=page["offset"])
        v = v[used[i].ravel()]
        top = np.maximum(np.maximum(v & 511, (v >> 9) & 511), (v >> 18) & 511)
        out.append(top * 2.0 ** ((v >> 27).astype(np.float64) - 24))
    return np.concatenate(out) if out else np.zeros(0)


def has_lump(bsp):
    """True when the map has a lighting lump at all, whatever is in it."""
    return bool(len(_light_lump(bsp)[0]))


def fullbright(bsp):
    """True when the map was never lit (no lighting lump): the engine then draws every texture at its own brightness."""
    return not has_lump(bsp)


def _white_atlas():
    """An atlas of only the white patch, which is what a face with no place in it samples: every face at full light."""
    atlas = Atlas()
    height = 1 << (WHITE + 2 * PAD - 1).bit_length()
    img = np.zeros((height, PAGE), dtype=np.uint32)
    img[:WHITE + 2 * PAD, :WHITE + 2 * PAD] = rgb9e5(np.ones((WHITE + 2 * PAD, WHITE + 2 * PAD, 3)))
    atlas.pages, atlas.heights = [img], [height]
    return atlas


def is_empty(peaks):
    """True when texel `peaks` (each texel's highest channel) are a bake that lit nothing, or next to nothing."""
    return not len(peaks) or float(np.percentile(peaks, 99)) < EMPTY_PEAK or float((peaks < EMPTY_PEAK).mean()) >= EMPTY_FRACTION


def _lit(bsp, faces):
    """[(face, luxels)] of the lit faces of `faces`."""
    lumps = _light_lump(bsp)
    if not len(lumps[0]):
        return []
    levels = style_levels(getattr(bsp, "entities", None))
    return [(f, lx) for f, lx in ((f, luxels(bsp, f, lumps, levels)) for f in faces) if lx is not None]


def _peaks(jobs):
    return np.concatenate([lx.reshape(-1, 3).max(axis=1) for _, lx in jobs]) if jobs else np.zeros(0)


def has_bake(bsp):
    """False when the map has no baked light of its own: a lump that lit nothing (the renderer's sun and ambient draw it) or no lump (`fullbright`)."""
    return not is_empty(_peaks(_lit(bsp, [f for f in bsp.faces if not bsp.face_material(f)[1] & reader.SKIP_MASK])))


def pack(bsp, faces):
    """An `Atlas` holding every lit face of `faces` (tuples of `bsp.faces`), all white for a `fullbright` map, or None if none is lit."""
    if fullbright(bsp):
        return _white_atlas()
    jobs = _lit(bsp, faces)
    peaks = _peaks(jobs)
    if is_empty(peaks):
        return None
    jobs.sort(key=lambda j: -j[1].shape[0])
    atlas = Atlas()
    atlas.burnt = float((peaks > BURNT_PEAK).mean())
    atlas.scale = exposure_for(peaks)
    if atlas.burnt >= BURNT_FRACTION:
        capped = []
        for f, lx in jobs:
            top = lx.max(axis=-1, keepdims=True)
            capped.append((f, lx * np.minimum(1.0, BURNT_CAP / np.maximum(top, 1e-9))))
        jobs = capped
    cur = {"x": WHITE + 2 * PAD, "y": 0, "shelf": WHITE + 2 * PAD, "blocks": []}
    pages = []

    def new_page():
        cur.update(x=0, y=0, shelf=0, blocks=[])
        pages.append(cur["blocks"])

    cur["blocks"] = []
    pages.append(cur["blocks"])
    for f, lx in jobs:
        h, w = lx.shape[:2]
        pw, ph = w + 2 * PAD, h + 2 * PAD
        if cur["x"] + pw > PAGE:
            cur["x"], cur["y"], cur["shelf"] = 0, cur["y"] + cur["shelf"], 0
        if cur["y"] + ph > PAGE:
            new_page()
        cur["blocks"].append((cur["x"], cur["y"], lx))
        atlas.place[id(f)] = (len(pages) - 1, cur["x"] + PAD, cur["y"] + PAD)
        cur["x"] += pw
        cur["shelf"] = max(cur["shelf"], ph)
        atlas.texels += w * h
    atlas.lit_faces = len(jobs)
    white = rgb9e5(np.ones((WHITE + 2 * PAD, WHITE + 2 * PAD, 3)))
    for i, blocks in enumerate(pages):
        height = max(b[1] + b[2].shape[0] + 2 * PAD for b in blocks)
        if i == 0:
            height = max(height, WHITE + 2 * PAD)
        height = 1 << (height - 1).bit_length()
        img = np.zeros((height, PAGE), dtype=np.uint32)
        if i == 0:
            img[:WHITE + 2 * PAD, :WHITE + 2 * PAD] = white
        for x, y, lx in blocks:
            padded = np.pad(lx, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")
            img[y:y + padded.shape[0], x:x + padded.shape[1]] = rgb9e5(padded)
        atlas.pages.append(img)
        atlas.heights.append(height)
    return atlas


def uv2(atlas, f, ti, p):
    """(page, (u, v)) of map-unit point `p` on face `f`; an unlit face reads the white patch."""
    pl = atlas.place.get(id(f))
    if pl is None:
        page, u, v = 0, WHITE * 0.5 + PAD, WHITE * 0.5 + PAD
    else:
        page = pl[0]
        lu = p[0] * ti[8] + p[1] * ti[9] + p[2] * ti[10] + ti[11] - f[11]
        lv = p[0] * ti[12] + p[1] * ti[13] + p[2] * ti[14] + ti[15] - f[12]
        u = pl[1] + min(max(lu, 0.0), float(f[13])) + 0.5
        v = pl[2] + min(max(lv, 0.0), float(f[14])) + 0.5
    return page, (u / PAGE, v / atlas.heights[page])


LUMP_AMBIENT_INDEX, LUMP_AMBIENT = 52, 56


def ambient(bsp, scale, y0):
    """Per-leaf ambient cubes (lumps 52 and 56) as [(x, y, z, [6 x (r, g, b)])], metres, Godot axes.

    The colours are +x, -x, +y, -y, +z, -z in Godot's axes (the source's +z is up, +y is -z).
    A leaf's sample sits at x/255 of the way across its bounds, or the leaf's centre when the map
    stores one cube per leaf. Empty for a v19 map, whose leaves carry their cube inline, and for a map
    compiled with no light, whose cubes are all under EMPTY_PEAK. The colours are
    `c * 2^e` with no /255: measured on three maps that lands at about a third of the lightmap's
    level, which a sphere average should; with /255 it is 300 times too dark. A `fullbright` map gets
    one white cube, so its props and players are as bright as its walls.
    """
    if fullbright(bsp):
        return [(0.0, 0.0, 0.0, [(1.0, 1.0, 1.0)] * 6)]
    out = _cubes(bsp, scale, y0)
    return out if any(c > EMPTY_PEAK for x in out for rgb in x[3] for c in rgb) else []


def _cubes(bsp, scale, y0):
    import struct
    idx, amb = bsp._lump(LUMP_AMBIENT_INDEX), bsp._lump(LUMP_AMBIENT)
    leaves = len(bsp.leafs)
    if len(amb) == 24 * leaves and not len(idx):
        return [_cube(amb, 24 * i, [(l + h) / 2.0 for l, h in zip(leaf[3:6], leaf[6:9])], scale, y0)
                for i, leaf in enumerate(bsp.leafs) if leaf[1] >= 0]
    n = len(idx) // 4
    if not n or len(amb) % 28 or n != leaves:
        return []
    out = []
    for li, leaf in enumerate(bsp.leafs):
        count, first = struct.unpack_from("<HH", idx, 4 * li)
        for k in range(first, first + count):
            if (k + 1) * 28 > len(amb):
                break
            fx, fy, fz = struct.unpack_from("<3B", amb, 28 * k + 24)
            lo, hi = leaf[3:6], leaf[6:9]
            p = [lo[i] + (hi[i] - lo[i]) * f / 255.0 for i, f in enumerate((fx, fy, fz))]
            out.append(_cube(amb, 28 * k, p, scale, y0))
    return out


def _cube(amb, at, p, scale, y0):
    import struct
    cube = []
    for j in range(6):
        r, g, b, e = struct.unpack_from("<3Bb", amb, at + 4 * j)
        cube.append([c * 2.0 ** e for c in (r, g, b)])
    order = (0, 1, 4, 5, 3, 2)
    return (p[0] * scale, p[2] * scale - y0, -p[1] * scale, [cube[i] for i in order])
