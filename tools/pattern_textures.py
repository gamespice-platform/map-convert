"""Draw our own patterned wall and ground sets (CC0) for the PBR library: what a plain library photo cannot carry.

A wall painted in two tones with a lower band, a tile or wood dado, a stone face with windows, ashlar, thin rubble courses,
ribbed steel, a grid of dark padded plates, snow with dry tufts and grimy dark or stone-footed faces. Each set is described here as data and drawn by code;
nothing is read from an image. One repeat covers 2.438 m (128 units), the originals' own, and its lower edge sits on a
multiple of that height, so a band is at the foot of a wall that starts there.

Specs are in fractions of the repeat, x to the right and y DOWN from the top. The lightmapped world shader draws an
image's first row lowest, so the picture is stored upside down, as `halftimber_textures.py` does.

`tools/hazard_textures.py` writes these with its own sets: one tool owns the library's `gamespice` rows.
"""

from halftimber_textures import PX, _noise

METRES = 2.438
ROUGHNESS = 0.85
TAGS = "pattern,wall"

_SKIRT = ("flat", 0.952, 1.0, (58, 56, 54))


def _painted(base, *bands, joints=((), ()), skirt=True):
    return base, [*bands, *([_SKIRT] if skirt else [])], joints


def _facade(base, holes, courses=8, ledge=False, plinth=None):
    """A stone or plaster face: `holes` are (x0, x1, y0, y1, panes, glass, frame)."""
    items = [("blocks", 0.0, 1.0, base, courses, 4, 0.04)] if courses else []
    if ledge:
        items += [("flat", 0.0, 0.14, tuple(min(255, c + 22) for c in base)), ("flat", 0.14, 0.19, tuple(c // 2 for c in base))]
    if plinth:
        items.append(("flat", plinth, 1.0, tuple(int(c * 0.86) for c in base)))
    return base, items + [("hole", *h) for h in holes], ((), ())


_STONE = (176, 172, 164)
_FRAME = (214, 208, 196)
_BLIND, _SOOT = (112, 116, 118), (24, 24, 26)


def _pair(glass, frame=_FRAME):
    return [(x, x + 0.32, 0.18, 0.75, 2, glass, frame) for x in (0.09, 0.59)]


_GRID4 = ((0.0, 0.25, 0.75), (0.02, 0.5))
# id -> (base colour, items, (joint xs, joint ys)).
SPECS = {
    "gs_wall_band_red_low": _painted((186, 166, 146), ("flat", 0.81, 0.952, (152, 62, 32))),
    "gs_wall_band_red_high": _painted((186, 166, 146), ("flat", 0.62, 0.952, (152, 62, 32))),
    "gs_wall_skirt_cream": _painted((189, 174, 158)),
    "gs_wall_band_blue_low": _painted((170, 152, 133), ("flat", 0.81, 0.952, (100, 146, 164))),
    "gs_wall_band_blue_high": _painted((170, 152, 133), ("flat", 0.62, 0.952, (100, 146, 164))),
    "gs_wall_skirt_tan": _painted((168, 150, 132)),
    "gs_wall_skirt_grey": _painted((180, 174, 163)),
    "gs_wall_band_grey": _painted((210, 204, 196), ("flat", 0.75, 0.952, (170, 164, 158))),
    "gs_wall_panel_band_blue": _painted((172, 162, 151), ("flat", 0.75, 1.0, (122, 138, 146)), joints=_GRID4, skirt=False),
    "gs_wall_panel_band_dark": _painted((172, 162, 151), ("flat", 0.75, 1.0, (126, 122, 116)), joints=_GRID4, skirt=False),
    "gs_wall_panel_band_red": _painted((172, 162, 151), ("flat", 0.75, 1.0, (160, 96, 82)), joints=_GRID4, skirt=False),
    "gs_wall_panel_concrete": _painted((174, 164, 154), joints=_GRID4, skirt=False),
    "gs_wall_dado_tile_grey": _painted((200, 194, 186), ("blocks", 0.75, 1.0, (150, 146, 140), 4, 16, 0.0), joints=_GRID4, skirt=False),
    "gs_wall_dado_tile_red": _painted((184, 166, 148), ("flat", 0.63, 0.75, (156, 68, 46)),
                                      ("blocks", 0.75, 1.0, (122, 88, 68), 4, 16, 0.0), joints=_GRID4, skirt=False),
    "gs_wall_dado_tile_blue": _painted((184, 184, 176), ("flat", 0.63, 0.75, (90, 128, 150)),
                                       ("blocks", 0.75, 1.0, (72, 82, 90), 4, 16, 0.0), joints=_GRID4, skirt=False),
    "gs_wall_band_steel": _painted((172, 173, 171), ("flat", 0.66, 1.0, (104, 106, 106)), skirt=False),
    "gs_brick_band_green": _painted((184, 174, 140), ("blocks", 0.0, 1.0, (184, 174, 140), 16, 5, 0.04),
                                    ("blocks", 0.75, 1.0, (62, 90, 70), 4, 5, 0.04), skirt=False),
    "gs_brick_band_render": _painted((196, 196, 192), ("blocks", 0.0, 0.6, (198, 198, 194), 9, 4, 0.02),
                                     ("blocks", 0.6, 1.0, (148, 96, 74), 12, 9, 0.12), skirt=False),
    "gs_wainscot_lattice": _painted((178, 168, 150), ("lattice", 0.0, 0.6, (132, 122, 104), 12),
                                    ("flat", 0.6, 0.65, (84, 60, 40)), ("flat", 0.65, 1.0, (118, 86, 58)),
                                    *[("hole", x, x + 0.17, 0.71, 0.92, 1, (104, 74, 50), (84, 60, 40))
                                      for x in (0.04, 0.29, 0.54, 0.79)], skirt=False),
    "gs_facade_windows": _facade(_STONE, _pair(_BLIND), plinth=0.81),
    "gs_facade_windows_dark": _facade(_STONE, _pair(_SOOT), plinth=0.81),
    "gs_facade_window_single": _facade(_STONE, [(0.35, 0.65, 0.18, 0.75, 2, _SOOT, _FRAME)], plinth=0.81),
    "gs_facade_door": _facade((150, 147, 140), [(0.25, 0.75, 0.12, 1.0, 2, (44, 36, 30), (104, 100, 94))], courses=12),
    "gs_facade_windows_tall": _facade((152, 150, 146), [(x, x + 0.29, y, y + 0.385, 2, _SOOT, (100, 96, 90))
                                                       for x in (0.10, 0.60) for y in (0.075, 0.575)]),
    "gs_facade_shopfront": _facade((176, 178, 176), [(0.09, 0.91, 0.21, 0.78, 3, (92, 96, 100), _FRAME)], courses=0, ledge=True),
    "gs_facade_glazing": _facade((120, 118, 114), [(0.03, 0.97, 0.19, 1.0, 3, (20, 20, 22), (84, 82, 80))], courses=0, ledge=True),
    "gs_facade_plaster_window": _facade((160, 140, 100), [(0.13, 0.87, 0.19, 0.74, 3, _SOOT, (170, 166, 156))], courses=0),
    "gs_facade_small_window": _facade((200, 198, 194), [(0.37, 0.63, 0.25, 0.75, 2, (70, 74, 78), (150, 146, 140))], courses=0),
    "gs_ashlar_cornice": ((178, 176, 170), [("blocks", 0.12, 1.0, (176, 174, 168), 4, 3, 0.07),
                                            ("flat", 0.0, 0.12, (132, 130, 124)), ("flat", 0.09, 0.12, (96, 94, 90))], ((), ())),
    "gs_rubble_courses": ((70, 62, 52), [("blocks", 0.0, 1.0, (130, 118, 104), 26, 13, 0.3)], ((), ())),
    "gs_steel_ribbed": ((92, 86, 86), [("ribs", 16)], ((), ())),
    "gs_plate_padded": ((34, 32, 30), [("hole", x / 4 + 0.012, x / 4 + 0.238, y / 4 + 0.012, y / 4 + 0.238, 1,
                                       (66, 62, 58), (108, 84, 62)) for x in range(4) for y in range(4)], ((), ())),
    "gs_snow_tufts": ((178, 182, 186), [("tufts", 260)], ((), ())),
    "gs_stone_dark_ledge": ((56, 58, 56), [("mottle", 0.11, 1.0, 1.6, False), ("flat", 0.0, 0.11, (132, 134, 130)),
                                           ("mottle", 0.0, 0.11, 0.8, False), ("flat", 0.11, 0.125, (20, 20, 20))], ((0.5,), ())),
    "gs_stone_dark_streaks": ((58, 58, 56), [("mottle", 0.0, 1.0, 1.6, True)], ((), ())),
    "gs_plaster_stone_foot": ((158, 154, 144), [("mottle", 0.0, 0.83, 0.5, False), ("blocks", 0.83, 1.0, (86, 80, 70), 3, 9, 0.3)],
                              ((), ())),
}
# The mean colour each set is normalised to (near the originals' it stands for).
MEANS = {
    "gs_wall_band_red_low": (178, 154, 136), "gs_wall_band_red_high": (170, 133, 112), "gs_wall_skirt_cream": (185, 170, 154),
    "gs_wall_band_blue_low": (156, 145, 130), "gs_wall_band_blue_high": (145, 144, 135), "gs_wall_skirt_tan": (164, 146, 127),
    "gs_wall_skirt_grey": (177, 171, 161), "gs_wall_band_grey": (200, 192, 184), "gs_wall_panel_band_blue": (166, 160, 151), "gs_wall_panel_band_dark": (162, 154, 145),
    "gs_wall_panel_band_red": (173, 155, 144), "gs_wall_panel_concrete": (182, 173, 162), "gs_wall_dado_tile_grey": (188, 182, 171),
    "gs_wall_dado_tile_red": (171, 149, 134), "gs_wall_dado_tile_blue": (155, 158, 152), "gs_wall_band_steel": (150, 151, 149),
    "gs_brick_band_green": (165, 156, 126), "gs_brick_band_render": (169, 168, 164), "gs_wainscot_lattice": (160, 149, 135),
    "gs_facade_windows": (157, 154, 146), "gs_facade_windows_dark": (122, 119, 113), "gs_facade_window_single": (161, 156, 149),
    "gs_facade_door": (130, 127, 122), "gs_facade_windows_tall": (127, 125, 121), "gs_facade_shopfront": (152, 154, 152),
    "gs_facade_glazing": (51, 50, 49), "gs_facade_plaster_window": (124, 116, 96), "gs_facade_small_window": (187, 185, 181),
    "gs_ashlar_cornice": (167, 166, 161), "gs_rubble_courses": (121, 111, 98), "gs_steel_ribbed": (89, 82, 82),
    "gs_plate_padded": (62, 60, 58), "gs_snow_tufts": (152, 155, 156),
    "gs_stone_dark_ledge": (56, 58, 56), "gs_stone_dark_streaks": (56, 57, 55), "gs_plaster_stone_foot": (130, 125, 112),
}


def draw(sid, seed=11):
    """The albedo of one set, a PIL image that tiles both ways, stored upside down."""
    import numpy as np
    from PIL import Image
    base, items, (joint_x, joint_y) = SPECS[sid]
    rnd = np.random.default_rng(seed)
    centre = (np.arange(PX) + 0.5) / PX
    xs, ys = np.meshgrid(centre, centre)
    rgb = np.ones((PX, PX, 3)) * np.array(base, float)

    def rows(y0, y1):
        return (ys >= y0) & (ys < y1)

    for item in items:
        kind = item[0]
        if kind == "flat":
            _, y0, y1, colour = item
            rgb[rows(y0, y1)] = colour
        elif kind == "blocks":
            # Courses of stones, bricks or tiles with a darker mortar; `vary` is how far one differs from the next.
            _, y0, y1, colour, courses, across, vary = item
            v = (ys - y0) / (y1 - y0) * courses
            row = np.clip(v.astype(int), 0, courses - 1)
            shift = (np.arange(courses) % 2) * 0.5 + (rnd.random(courses) - 0.5) * vary * 2
            u = xs * across + shift[row]
            col = u.astype(int) % across
            shade = 1 + (rnd.random((courses, across)) - 0.5) * vary * 2.2
            stone = np.array(colour, float) * shade[row, col][..., None]
            gap = 6.0 / PX
            joint = ((u % 1) / across < gap) | ((v % 1) / courses * (y1 - y0) < gap)
            stone = np.where(joint[..., None], stone * 0.62, stone)
            rgb = np.where(rows(y0, y1)[..., None], stone, rgb)
        elif kind == "lattice":
            _, y0, y1, colour, n = item
            line = (np.abs((xs + ys) * n % 1 - 0.5) > 0.42) | (np.abs((xs - ys) * n % 1 - 0.5) > 0.42)
            rgb[line & rows(y0, y1)] = colour
        elif kind == "hole":
            # A window, door or raised plate: frame, then `panes` of glass with a mullion between and a sill shadow.
            _, x0, x1, y0, y1, panes, glass, frame = item
            edge = 0.025 if x1 - x0 > 0.2 else 0.015
            outer = (xs >= x0) & (xs < x1) & rows(y0, y1)
            rgb[outer] = frame
            u = (xs - x0 - edge) / max(x1 - x0 - 2 * edge, 1e-6) * panes
            inner = (u >= 0) & (u < panes) & rows(y0 + edge, y1 - edge)
            mullion = (np.abs(u - np.round(u)) * (x1 - x0) / panes < 0.009) & (np.round(u) > 0) & (np.round(u) < panes)
            tone = 1.25 - 0.5 * np.clip((ys - y0) / (y1 - y0), 0, 1)
            rgb = np.where((inner & ~mullion)[..., None], np.array(glass, float) * tone[..., None], rgb)
            sill = (xs >= x0) & (xs < x1) & rows(y1, min(y1 + 0.02, 1.0))
            rgb[sill] *= 0.6
        elif kind == "ribs":
            wave = np.sin(xs * item[1] * 2 * np.pi)
            rgb = rgb * (1 + 0.42 * wave + 0.18 * np.sign(wave) * (np.abs(wave) > 0.8))[..., None]
        elif kind == "mottle":
            # Heavy blotches and veins of a grimy face; `tall` draws them out into vertical streaks.
            _, y0, y1, strength, tall = item
            cells = (60, 3) if tall else (11, 11)
            n = 0.65 * _noise(np, rnd, *cells) + 0.35 * _noise(np, rnd, cells[0] * 3, cells[1] * 3)
            rgb = np.where(rows(y0, y1)[..., None], rgb * (1 + strength * (n - 0.5))[..., None], rgb)
        elif kind == "tufts":
            for _ in range(item[1]):
                cx, cy = rnd.random(2)
                r = 0.006 + 0.022 * rnd.random() ** 2
                dx, dy = (xs - cx + 0.5) % 1 - 0.5, (ys - cy + 0.5) % 1 - 0.5
                near = np.maximum(1 - np.hypot(dx, dy) / r, 0)
                blade = np.clip(near * 2.2 * (0.4 + rnd.random((PX, PX))), 0, 0.85)[..., None]
                rgb = rgb * (1 - blade) + np.array((66, 62, 54)) * blade
    for x in joint_x:
        rgb[np.abs((xs - x + 0.5) % 1 - 0.5) < 2.5 / PX] *= 0.78
    for y in joint_y:
        rgb[np.abs((ys - y + 0.5) % 1 - 0.5) < 2.5 / PX] *= 0.78
    blot = 0.5 * _noise(np, rnd, 6, 6) + 0.3 * _noise(np, rnd, 23, 23) + 0.2 * _noise(np, rnd, 90, 90)
    rgb = rgb * (0.88 + 0.24 * blot + 0.05 * (rnd.random((PX, PX)) - 0.5))[..., None]
    rgb *= np.array(MEANS[sid]) / rgb.reshape(-1, 3).mean(axis=0)
    return Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")[::-1].copy())


if __name__ == "__main__":
    raise SystemExit("run tools/hazard_textures.py: it writes every GameSpice set")
