"""Draw our own half-timbered wall sets (CC0) for the PBR library: no CC0 library has one.

Ochre plaster between dark oak: `gs_halftimber_braced` has a rail, posts and diagonal braces over it
(wood/wood_halftimber006, b, c), `gs_halftimber_post` one post and the rail (wood/wood_halftimber006d). One repeat covers
2.44 m, the originals' own. The runtime tiles a set over world space, not over the face's own coordinates, so the rail is put
at the height most of the originals' walls have it (RAIL_Y over the map's zero); a wall drawn elsewhere has it higher or lower.
The lightmapped world shader draws an image's first row lowest, so the picture is stored upside down.

`tools/hazard_textures.py` writes these with its own sets: one tool owns the library's `gamespice` rows.
"""

METRES = 2.44
PX = 1024
RAIL_Y = 0.4
TAGS = "plaster,timber,halftimber,wall"
ROUGHNESS = 0.9
PLASTER = (196, 166, 112)
OAK = (78, 50, 42)
BEAM = 0.13                # metres a post is wide
RAIL = 0.17
# Beams as (x0, y0, x1, y1, width) in metres, y up from the bottom rail's lower edge.
_RAILS = [(0.0, RAIL / 2, METRES, RAIL / 2, RAIL), (0.0, 1.88, METRES, 1.88, BEAM)]
_POSTS = [(x * METRES / 4, 0.0, x * METRES / 4, METRES, BEAM) for x in range(4)]
SETS = {
    "gs_halftimber_braced": _RAILS + _POSTS + [(0.05, 1.93, 0.56, 2.44, 0.1), (1.17, 1.93, 0.66, 2.44, 0.1),
                                              (1.27, 1.93, 1.78, 2.44, 0.1), (2.39, 1.93, 1.88, 2.44, 0.1)],
    "gs_halftimber_post": _RAILS[:1] + _POSTS[:1],
}


def _noise(np, rnd, cells_x, cells_y):
    """Smooth noise 0..1 over the whole image that tiles both ways."""
    grid = rnd.random((cells_y, cells_x))
    out = []
    for n in (cells_y, cells_x):
        t = np.arange(PX) * n / PX
        i = t.astype(int)
        f = t - i
        out.append((i % n, (i + 1) % n, f * f * (3 - 2 * f)))
    (y0, y1, fy), (x0, x1, fx) = out
    top = grid[y0][:, x0] * (1 - fx) + grid[y0][:, x1] * fx
    low = grid[y1][:, x0] * (1 - fx) + grid[y1][:, x1] * fx
    return top * (1 - fy[:, None]) + low * fy[:, None]


def draw(beams, seed=6):
    """(albedo, occlusion) of one set, both PIL images, tiling seamlessly."""
    import numpy as np
    from PIL import Image
    rnd = np.random.default_rng(seed)
    step = METRES / PX
    xs, ys = np.meshgrid((np.arange(PX) + 0.5) * step, (np.arange(PX) + 0.5) * step)
    blot = 0.5 * _noise(np, rnd, 5, 5) + 0.3 * _noise(np, rnd, 17, 17) + 0.2 * _noise(np, rnd, 60, 60)
    tone = 0.84 + 0.26 * blot + 0.05 * (rnd.random((PX, PX)) - 0.5)
    rgb = np.array(PLASTER)[None, None, :] * tone[..., None]
    stain = np.clip((_noise(np, rnd, 9, 9) - 0.68) * 3, 0, 1)[..., None] * 0.35
    rgb = rgb * (1 - stain) + np.array((150, 140, 116)) * stain
    ao = np.ones((PX, PX))
    wobble = (_noise(np, rnd, 14, 14) - 0.5) * 0.018
    long_x, long_y = _noise(np, rnd, 6, 170), _noise(np, rnd, 170, 6)
    for i, (x0, y0, x1, y1, width) in enumerate(beams):
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        near = np.full((PX, PX), 9.0)
        for ox in (-METRES, 0.0, METRES):
            for oy in (-METRES, 0.0, METRES):
                px, py = xs + ox - x0, ys + oy - y0
                along = px * ux + py * uy
                past = np.maximum(np.maximum(-along, along - length), 0.0)
                near = np.minimum(near, np.maximum(np.abs(px * uy - py * ux), past * 9.0))
        edge = near - width / 2 + wobble
        shade = np.clip(1 - edge / 0.045, 0, 1)
        ao = np.minimum(ao, 1 - 0.45 * shade)
        rgb = rgb * (1 - 0.32 * shade[..., None] * (edge > 0)[..., None])
        grain = long_x if abs(ux) > 0.8 else long_y if abs(uy) > 0.8 else 0.5 * (long_x + long_y)
        wood = np.array(OAK) * (0.72 + 0.10 * (i % 3) / 2 + 0.55 * grain[..., None])
        inner = np.clip(-edge / 0.012, 0, 1)[..., None]        # the beam's worn arris is darker
        rgb = np.where((edge < 0)[..., None], wood * (0.72 + 0.28 * inner), rgb)
    shift = int(round(RAIL_Y / METRES * PX))                   # rows rise with height: see the module text
    rgb, ao = np.roll(rgb, shift, axis=0), np.roll(ao, shift, axis=0)
    return (Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")),
            Image.fromarray(np.clip(ao * 255, 0, 255).astype("uint8")))


if __name__ == "__main__":
    raise SystemExit("run tools/hazard_textures.py: it writes every GameSpice set")
