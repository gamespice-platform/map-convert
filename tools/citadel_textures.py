"""Draw our own alien-citadel metal sets (CC0) for the PBR library: no CC0 library has one.

`gs_shard_plates_pale` and `gs_shard_plates_dark` are tall, crooked, overlapping plates, each at its own angle to the light
(metal/citadel_tilewall005a, metal/citadel_metalwall078a); `gs_shard_strips` is a wall of narrow upright strips
(metal/citadel_metalwall090a, 072c). The layouts are random, not the originals'. One repeat covers 2.44 m, the originals' own.

`tools/hazard_textures.py` writes these with its own sets: one tool owns the library's `gamespice` rows.
"""

from halftimber_textures import METRES, PX, _noise

TAGS = "metal,plates,citadel,wall"
COLUMNS = 7
SEAM = 0.006                # metres from a plate's edge to the joint's middle
# id -> (kind, average sRGB, luminance deviation over mean, roughness, joint brightness)
SETS = {
    "gs_shard_plates_pale": ("plates", (0.507, 0.524, 0.571), 0.15, 0.45, 0.35),
    "gs_shard_plates_dark": ("plates", (0.114, 0.158, 0.186), 0.19, 0.5, 0.35),
    "gs_shard_strips": ("strips", (0.211, 0.205, 0.208), 0.36, 0.55, 0.3),
}


def _plates(np, rnd, xs, ys):
    """(edge distance m, tone, x tilt, y tilt) of a wall of crooked plates."""
    near = np.full((PX, PX), -9.0)
    tone, tx, ty = np.zeros((PX, PX)), np.zeros((PX, PX)), np.zeros((PX, PX))
    knots = np.linspace(0, METRES, 5)
    lefts = []
    for i in range(COLUMNS):
        off = (rnd.random(5) - 0.5) * 0.17
        off[-1] = off[0]
        lefts.append(i * METRES / COLUMNS + np.interp(ys[:, 0], knots, off))
    for i in range(COLUMNS):
        left = lefts[i][:, None]
        right = (lefts[i + 1] if i + 1 < COLUMNS else lefts[0] + METRES)[:, None]
        mid = (i + 0.5) * METRES / COLUMNS
        n = 3 if i % 3 else 4
        cuts = [((j + rnd.random() * 0.75) * METRES / n, (rnd.random() - 0.5) * 0.5) for j in range(n)]
        for j in range(n):
            (lo, lo_s), (hi, hi_s) = cuts[j], cuts[(j + 1) % n]
            hi += METRES if j == n - 1 else 0.0
            level, slope_x, slope_y = rnd.random(), rnd.random() - 0.5, rnd.random() - 0.5
            for ox in (-METRES, 0.0, METRES):
                x = xs + ox
                across = np.minimum(x - left, right - x)
                for oy in (-METRES, 0.0, METRES):
                    y = ys + oy
                    d = np.minimum(across, np.minimum(y - lo - lo_s * (x - mid), hi + hi_s * (x - mid) - y))
                    on = d > near
                    near = np.where(on, d, near)
                    tone = np.where(on, level - 0.5 + 0.9 * slope_x * (x - mid) / 0.35 + 0.9 * slope_y * (y - (lo + hi) / 2) / 0.8, tone)
                    tx, ty = np.where(on, slope_x, tx), np.where(on, slope_y, ty)
    return near, tone, tx * 0.10, ty * 0.10


def _strips(np, rnd, xs, ys):
    """The same of upright strips laid over each other, later ones on top."""
    near, tone = np.zeros((PX, PX)), np.full((PX, PX), -0.6)
    px = METRES / PX
    for k in range(1100):
        w, h = int((0.018 + 0.045 * rnd.random()) / px), int((0.25 + 0.9 * rnd.random()) / px)
        cols = (int(rnd.random() * PX) + np.arange(w)) % PX
        rows = (int(rnd.random() * PX) + np.arange(h)) % PX
        d = np.minimum(np.minimum(np.arange(w), np.arange(w)[::-1])[None, :], np.minimum(np.arange(h), np.arange(h)[::-1])[:, None]) * px
        near[np.ix_(rows, cols)] = d
        tone[np.ix_(rows, cols)] = rnd.random() - 0.5
    return near, tone, np.zeros((PX, PX)), np.zeros((PX, PX))


def draw(kind, colour, deviation, roughness, joint, seed=11):
    """{map suffix: PIL image} of one set, tiling seamlessly, at the average colour and deviation asked for."""
    import numpy as np
    from PIL import Image
    rnd = np.random.default_rng(seed)
    step = METRES / PX
    xs, ys = np.meshgrid((np.arange(PX) + 0.5) * step, (np.arange(PX) + 0.5) * step)
    near, tone, tx, ty = (_plates if kind == "plates" else _strips)(np, rnd, xs, ys)
    blot = 0.5 * _noise(np, rnd, 9, 9) + 0.3 * _noise(np, rnd, 40, 24) + 0.2 * _noise(np, rnd, 160, 160)
    seam = np.clip(near / SEAM, 0, 1)
    k = 0.55 * tone + 0.35 * (blot - 0.5) + 0.03 * (rnd.random((PX, PX)) - 0.5)
    k = (k - k.mean()) / k.std()
    rim = np.clip(1 - np.abs(near - 1.7 * SEAM) / SEAM, 0, 1)          # a worn, brighter arris inside the joint
    gain = deviation
    for _ in range(12):                                                # joints add deviation of their own
        lum = np.clip(1 + gain * k + 0.10 * rim, 0.1, 2.2) * (joint + (1 - joint) * seam)
        gain *= min(1.3, max(0.7, deviation / (lum.std() / lum.mean())))
    lum /= lum.mean()
    hue = 1 + (_noise(np, rnd, 5, 5) - 0.5)[..., None] * np.array((0.08, 0.0, -0.05))
    rgb = np.clip(np.array(colour) * lum[..., None] * hue, 0, 1)
    height = seam * SEAM * (0.5 if kind == "plates" else 1.0)
    nx = tx - (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * step)
    ny = ty + (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * step)
    n = np.stack((nx, ny, np.ones_like(nx)), -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    rough = np.clip(roughness + 0.22 * (blot - 0.5) + 0.25 * (1 - seam), 0, 1)

    def image(a):
        return Image.fromarray(np.clip(a * 255 + 0.5, 0, 255).astype("uint8"))
    return {"Color": image(rgb), "NormalGL": image(n * 0.5 + 0.5), "Roughness": image(rough),
            "AmbientOcclusion": image(0.55 + 0.45 * np.clip(near / (3 * SEAM), 0, 1))}


if __name__ == "__main__":
    raise SystemExit("run tools/hazard_textures.py: it writes every GameSpice set")
