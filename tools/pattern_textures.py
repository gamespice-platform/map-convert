"""Draw our own patterned wall and ground sets (CC0) for the PBR library: what a plain library photo cannot carry.

A wall painted in two tones with a lower band, a tile or wood dado, a stone face with windows, ashlar, thin rubble courses,
ribbed steel, a grid of dark padded plates, snow with dry tufts and grimy dark or stone-footed faces, brick or plaster
under a cornice, crates, clapboard, corrugated sheet with a rusty cap. Each set is described here as data and drawn by code;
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


_BRICK = ("blocks", 0.0, 1.0, (150, 104, 84), 24, 7, 0.12)


def _crates(brace):
    """Four crate faces, a side of 1.22 m each: a plank face in a frame, with an optional brace from corner to corner."""
    wood, items = (58, 57, 55), []
    for x in (0.0, 0.5):
        for y in (0.0, 0.5):
            items += [("brace", x, y, 0.5, 0.032, wood)] if brace else []
            items += [("rect", x, x + 0.045, y, y + 0.5, wood), ("rect", x + 0.455, x + 0.5, y, y + 0.5, wood),
                      ("rect", x, x + 0.5, y, y + 0.045, wood), ("rect", x, x + 0.5, y + 0.455, y + 0.5, wood)]
    return items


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
    "gs_brick_cornice": ((150, 118, 100), [_BRICK, ("flat", 0.0, 0.2, (74, 64, 56)), ("ledge", 0.0, 0.2, 3), ("stain", 0.2, 0.5, 0.5, (70, 54, 46))], ((), ())),
    "gs_brick_stone_foot": ((150, 118, 100), [_BRICK, ("blocks", 0.64, 1.0, (128, 114, 86), 2, 4, 0.12), ("mottle", 0.64, 1.0, 0.7, False)],
                            ((), ())),
    "gs_ashlar_plinth": ((186, 182, 173), [("blocks", 0.0, 0.84, (188, 184, 175), 7, 4, 0.05), ("flat", 0.84, 1.0, (160, 154, 143)),
                                           ("stain", 1.0, 0.8, 0.45, (96, 90, 80))], ((), ())),
    "gs_block_top_stain": ((170, 168, 160), [("blocks", 0.0, 1.0, (172, 170, 162), 9, 5, 0.05), ("stain", 0.0, 0.42, 0.75, (92, 66, 54)),
                                             ("flat", 0.0, 0.04, (76, 60, 54))], ((), ())),
    "gs_wall_clapboard": ((188, 184, 175), [("slats", 0.0, 0.84, 13, 0.42), ("stain", 1.0, 0.8, 0.45, (120, 112, 100))], ((), ())),
    "gs_wall_boards_cornice": ((150, 146, 138), [("slats", 0.12, 1.0, 7, 0.5), ("flat", 0.0, 0.12, (116, 112, 106)), ("ledge", 0.0, 0.12, 1)],
                               ((), ())),
    "gs_wall_cornice": ((170, 172, 170), [("mottle", 0.1, 1.0, 0.35, False), ("flat", 0.0, 0.1, (112, 98, 90)), ("ledge", 0.0, 0.1, 2),
                                          ("stain", 0.1, 0.4, 0.4, (112, 98, 84))], ((), (0.45, 0.72))),
    "gs_wall_two_tone": ((190, 186, 160), [("flat", 0.32, 1.0, (134, 134, 126)), ("mottle", 0.0, 1.0, 0.3, False)], ((), ())),
    "gs_plaster_top_stain": ((204, 204, 196), [("stain", 0.0, 0.42, 0.85, (134, 116, 100))], ((), ())),
    "gs_plaster_over_brick": ((190, 188, 184), [("ragged", 0.62, 0.06, (120, 94, 82), 9, 6, 0.3)], ((), ())),
    "gs_plaster_peeled_top": ((208, 203, 193), [("ragged", 0.66, 0.16, (182, 154, 112), 1, 1, 0.0), ("flip",)], ((), ())),
    "gs_wall_curb_grime": ((178, 176, 172), [("ragged", 0.5, 0.12, (92, 92, 84), 1, 1, 0.0), ("mottle", 0.0, 1.0, 0.8, True)], ((), ())),
    "gs_wash_fade": ((178, 178, 178), [("stain", 1.0, 0.35, 0.8, (236, 236, 236)), ("mottle", 0.0, 1.0, 0.25, False)], ((), ())),
    "gs_metal_ribbed_cap": ((182, 176, 160), [("corrugated", 22, 0.16), ("stain", 0.0, 0.3, 0.7, (124, 84, 58)), ("flat", 0.0, 0.04, (84, 66, 56))],
                            ((), ())),
    "gs_metal_ribbed_foot": ((182, 176, 160), [("corrugated", 22, 0.16), ("ragged", 0.68, 0.05, (112, 108, 78), 1, 1, 0.0),
                                               ("stain", 1.0, 0.8, 0.8, (58, 52, 40)), ("again", 22, 0.12)], ((), ())),
    "gs_concrete_steel_grid": ((122, 118, 112), [("mottle", 0.0, 1.0, 0.5, False),
                                                 *[("rect", x, x + 0.045, 0.0, 1.0, (78, 56, 50)) for x in (0.11, 0.29, 0.61, 0.79)],
                                                 ("rect", 0.0, 1.0, 0.33, 0.36, (78, 56, 50)), ("rect", 0.0, 1.0, 0.375, 0.4, (78, 56, 50))],
                               ((0.45,), (0.02, 0.7))),
    "gs_panel_grid_dark": ((50, 58, 58), [*[("rect", x - 0.012, x + 0.012, 0.0, 1.0, (150, 154, 152)) for x in (0.13, 0.38, 0.63, 0.88)],
                                          *[("rect", 0.0, 1.0, y - 0.011, y + 0.011, (150, 154, 152)) for y in (0.18, 0.8)]], ((), ())),
    "gs_panel_grid_green": ((52, 60, 60), [*[("rect", x + 0.03, x + 0.22, 0.22, 0.77, (134, 160, 138)) for x in (0.0, 0.25, 0.5, 0.75)],
                                           *[("rect", x - 0.012, x + 0.012, 0.0, 1.0, (156, 160, 158)) for x in (0.0, 0.25, 0.5, 0.75, 1.0)],
                                           *[("rect", 0.0, 1.0, y - 0.011, y + 0.011, (156, 160, 158)) for y in (0.19, 0.8)]], ((), ())),
    "gs_planks_chevron": ((166, 154, 130), [("rising", 0.0, 0.5, 7, 1), ("rising", 0.5, 1.0, 7, -1), ("rect", 0.0, 0.07, 0.0, 1.0, (52, 46, 42)),
                                            ("rect", 0.93, 1.0, 0.0, 1.0, (52, 46, 42)), ("rect", 0.0, 1.0, 0.49, 0.51, (60, 54, 48))], ((), ())),
    "gs_crate_frame": ((112, 98, 82), [("planks", 12, 0.22), *_crates(False)], ((), ())),
    "gs_crate_brace": ((112, 98, 82), [("planks", 12, 0.22), *_crates(True)], ((), ())),
    "gs_slats_batten": ((128, 122, 114), [("slats", 0.0, 1.0, 26, 0.6), *[("rect", x, x + 0.045, 0.0, 1.0, (112, 104, 94))
                                                                         for x in (0.0, 0.25, 0.5, 0.75)]], ((), ())),
    "gs_beam_courses": ((150, 146, 134), [("stain", 0.0, 0.5, 0.3, (120, 112, 96)), ("flat", 0.5, 0.56, (70, 62, 52)), ("flat", 0.56, 0.72, (142, 132, 112)),
                                          ("flat", 0.72, 0.76, (66, 58, 48)), ("flat", 0.76, 0.86, (156, 148, 130)), ("flat", 0.86, 0.91, (62, 54, 46)),
                                          ("mottle", 0.0, 1.0, 0.5, True)], ((), ())),
    "gs_planks_beams": ((92, 82, 72), [("planks", 11, 0.5), ("rect", 0.0, 1.0, 0.0, 0.2, (92, 76, 66)), ("rect", 0.0, 1.0, 0.2, 0.225, (30, 26, 22)),
                                       ("rect", 0.0, 1.0, 0.8, 1.0, (84, 68, 60))], ((), ())),
    "gs_slats_wide": ((104, 78, 68), [*[("rect", 0.0, 1.0, y / 10 + 0.065, y / 10 + 0.1, (44, 34, 30)) for y in range(10)],
                                      ("rect", 0.47, 0.53, 0.0, 1.0, (96, 70, 58))], ((), ())),
    "gs_stone_ivy_top": ((170, 158, 122), [("blocks", 0.0, 1.0, (172, 160, 124), 10, 6, 0.16), ("stain", 0.0, 0.26, 1.0, (62, 74, 34)),
                                           ("stain", 0.0, 0.2, 1.0, (52, 64, 28))], ((), ())),
    "gs_snow_patchy": ((186, 189, 192), [("patches", 13, 0.42, (112, 114, 112)), ("patches", 34, 0.3, (222, 225, 228)), ("patches", 48, 0.2, (92, 92, 88))],
                       ((), ())),
    "gs_sky_clouds": ((92, 128, 158), [("patches", 4, 0.45, (196, 206, 204)), ("mottle", 0.0, 1.0, 0.3, False)], ((), ())),
    "gs_debris_timber": ((74, 72, 68), [("strokes", 900)], ((), ())),
    "gs_facade_many_windows": _facade((178, 182, 180), [(x, x + 0.085, y, y + 0.13, 2, _SOOT if (x * 100 + y * 100) % 3 < 1.5 else (84, 100, 104), (112, 116, 114))
                                                        for x in (0.06, 0.16, 0.36, 0.46, 0.62, 0.72, 0.87) for y in (0.07, 0.26, 0.45, 0.64)],
                                      courses=0, plinth=0.86),
    "gs_wall_dark_foot": ((172, 168, 160), [("ragged", 0.56, 0.12, (84, 72, 60), 1, 1, 0.0), ("mottle", 0.0, 1.0, 0.5, True)], ((), ())),
    "gs_wall_green_foot": ((186, 188, 180), [("flat", 0.5, 1.0, (70, 84, 72)), ("flat", 0.49, 0.51, (52, 58, 52)), ("mottle", 0.0, 1.0, 0.4, True)], ((), ())),
    "gs_wall_slate_foot": _painted((206, 192, 152), ("flat", 0.65, 0.952, (84, 100, 112))),
    "gs_wall_wood_foot": ((206, 200, 182), [("planks", 16, 0.3), ("flat", 0.0, 0.56, (206, 200, 182)), ("rect", 0.0, 1.0, 0.56, 0.6, (92, 58, 28)),
                                            ("tint", 0.6, 0.95, (0.78, 0.5, 0.24)), ("rect", 0.0, 1.0, 0.95, 1.0, (84, 52, 26))], ((), ())),
    "gs_wall_dark_low": ((92, 88, 80), [("stain", 0.0, 0.9, 0.95, (182, 162, 142)), ("mottle", 0.0, 1.0, 0.5, True)], ((), ())),
    "gs_concrete_stained_dark": ((112, 106, 98), [("mottle", 0.0, 1.0, 0.7, False), ("stain", 0.0, 0.5, 0.7, (54, 50, 46)),
                                                  ("stain", 0.52, 0.8, 0.6, (60, 54, 48))], ((0.0, 0.5), (0.0, 0.5))),
    "gs_brick_rust_top": ((168, 142, 112), [("blocks", 0.0, 1.0, (168, 142, 112), 26, 8, 0.07), ("stain", 0.0, 0.4, 0.75, (134, 78, 40))], ((), ())),
    "gs_brick_windows_paned": _facade((92, 70, 62), [(x + d, x + d + 0.15, 0.14, 0.78, 2, (40, 46, 52), (150, 144, 134)) for x in (0.09, 0.59) for d in (0.0, 0.17)], courses=24),
    "gs_facade_ribbon": ((184, 174, 152), [("hole", 0.0, 1.0, 0.56, 0.84, 8, (46, 50, 54), (96, 92, 84)), ("ledge", 0.5, 0.54, 1)], ((), (0.2,))),
    "gs_facade_strips": ((58, 60, 62), [("hole", 0.0, 1.0, y / 4 + 0.09, y / 4 + 0.21, 12, (176, 176, 160), (70, 72, 72)) for y in range(4)], ((), ())),
    "gs_facade_blue_grid": ((182, 180, 172), [("hole", x / 6 + 0.03, x / 6 + 0.14, y / 6 + 0.035, y / 6 + 0.135, 1, (62, 84, 112), (140, 142, 142))
                                              for x in range(6) for y in range(6)], ((), ())),
    "gs_facade_piers": ((64, 62, 58), [*[("flat", y / 4 + 0.15, y / 4 + 0.25, (150, 142, 122)) for y in range(4)],
                                       *[("rect", x, x + 0.07, 0.0, 1.0, (190, 184, 170)) for x in (0.0, 0.25, 0.5, 0.75)]], ((), ())),
    "gs_wall_blind_window": ((190, 186, 176), [("rect", 0.24, 0.76, 0.12, 0.88, (150, 144, 132)), ("rect", 0.28, 0.72, 0.17, 0.84, (110, 88, 74)),
                                               ("rect", 0.22, 0.78, 0.86, 0.9, (120, 114, 104)), ("mottle", 0.0, 1.0, 0.4, False)], ((), (0.02,))),
    "gs_panel_window_grid": ((150, 146, 138), [("hole", 0.12 + x * 0.19, 0.31 + x * 0.19, 0.16 + y * 0.17, 0.33 + y * 0.17, 1, (40, 44, 46), (104, 100, 92))
                                               for x in range(4) for y in range(4)], ((0.0,), (0.0,))),
    "gs_panel_carved": ((186, 178, 158), [("rect", 0.0, 1.0, 0.0, 0.05, (120, 110, 92)), ("rect", 0.0, 1.0, 0.92, 1.0, (120, 110, 92)),
                                          *[("rect", x + 0.05, x + 0.45, 0.14, 0.84, (136, 126, 106)) for x in (0.0, 0.5)],
                                          *[("rect", x + 0.09, x + 0.41, 0.18, 0.8, (196, 188, 168)) for x in (0.0, 0.5)]], ((), ())),
    "gs_tiles_small": ((128, 126, 120), [("blocks", 0.0, 1.0, (128, 126, 120), 16, 16, 0.0), ("grid", 16, 0.12, 0.6), ("mottle", 0.0, 1.0, 0.5, False)], ((), ())),
    "gs_tiles_scattered": ((172, 171, 168), [("rect", x / 8, x / 8 + 0.125, y / 8, y / 8 + 0.125, (82, 80, 78))
                                             for x, y in ((3, 0), (1, 1), (6, 2), (0, 4), (3, 5), (5, 6))], ((), ())),
    "gs_checker_worn": ((160, 152, 142), [("checker", 8, (84, 78, 74)), ("mottle", 0.0, 1.0, 0.6, False)], ((), ())),
    "gs_steps": ((128, 124, 118), [("flat", y / 8 + 0.07, y / 8 + 0.125, (66, 64, 60)) for y in range(8)] + [("mottle", 0.0, 1.0, 0.4, False)], ((), ())),
    "gs_steps_snow": ((88, 92, 88), [*[("flat", y / 4, y / 4 + 0.09, (188, 194, 200)) for y in range(4)], *[("flat", y / 4 + 0.2, y / 4 + 0.25, (40, 42, 42)) for y in range(4)],
                                     ("mottle", 0.0, 1.0, 0.7, False)], ((), ())),
    "gs_road_lines": ((116, 114, 108), [("mottle", 0.0, 1.0, 0.5, False), ("rect", 0.44, 0.56, 0.0, 1.0, (84, 66, 50)), ("rect", 0.03, 0.07, 0.0, 1.0, (190, 188, 182)),
                                        ("rect", 0.93, 0.97, 0.0, 1.0, (190, 188, 182))], ((), (0.0, 0.5))),
    "gs_container_ribs": ((56, 82, 112), [("ribs", 9), ("rect", 0.0, 1.0, 0.0, 0.05, (48, 66, 88)), ("rect", 0.0, 1.0, 0.95, 1.0, (40, 56, 76)),
                                          ("mottle", 0.0, 1.0, 0.4, True)], ((), ())),
    "gs_sheet_batten": ((192, 188, 182), [("corrugated", 26, 0.12), ("mottle", 0.0, 1.0, 0.2, True), ("rect", 0.0, 1.0, 0.0, 0.035, (96, 88, 80)),
                                          ("stain", 0.035, 0.2, 0.4, (128, 116, 104))], ((), ())),
    "gs_rust_panels": ((112, 100, 88), [("mottle", 0.0, 1.0, 0.9, False), ("patches", 9, 0.3, (134, 82, 48)), ("rect", 0.0, 0.05, 0.0, 1.0, (84, 48, 32)),
                                        ("rect", 0.0, 1.0, 0.0, 0.03, (80, 50, 36))], ((), ())),
    "gs_paint_worn_foot": ((92, 114, 142), [("patches", 20, 0.06, (140, 146, 150)), ("ragged", 0.74, 0.08, (150, 148, 142), 1, 1, 0.0), ("flat", 0.94, 1.0, (92, 114, 142))], ((), ())),
    "gs_shingles_worn": ((112, 104, 98), [("blocks", 0.0, 1.0, (112, 104, 98), 13, 17, 0.36), ("courses", 13, 0.55)], ((), ())),
    "gs_rail_track": ((74, 66, 60), [("tufts", 500), *[("rect", 0.1, 0.9, y / 5 + 0.05, y / 5 + 0.15, (50, 54, 54)) for y in range(5)],
                                     *[("rect", x, x + 0.045, 0.0, 1.0, (120, 112, 104)) for x in (0.24, 0.72)]], ((), ())),
    "gs_girders_dark": ((16, 16, 17), [*[("rect", x, x + w, 0.0, 1.0, (58, 58, 60)) for x, w in ((0.06, 0.1), (0.24, 0.02), (0.4, 0.05), (0.56, 0.12), (0.78, 0.02), (0.88, 0.04))],
                                       *[("rect", 0.0, 1.0, y, y + 0.07, (44, 44, 46)) for y in (0.1, 0.62)]], ((), ())),
    "gs_grime_blotch": ((132, 124, 112), [("patches", 7, 0.35, (92, 80, 66)), ("patches", 22, 0.2, (84, 74, 62)), ("mottle", 0.0, 1.0, 0.7, False)], ((), ())),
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
    "gs_brick_cornice": (134, 106, 92), "gs_brick_stone_foot": (134, 106, 86), "gs_ashlar_plinth": (190, 188, 180),
    "gs_block_top_stain": (164, 160, 152), "gs_wall_clapboard": (185, 181, 172), "gs_wall_boards_cornice": (150, 146, 138),
    "gs_wall_cornice": (168, 170, 170), "gs_wall_two_tone": (160, 158, 146), "gs_plaster_top_stain": (205, 208, 202),
    "gs_plaster_over_brick": (172, 170, 166), "gs_plaster_peeled_top": (204, 197, 185), "gs_wall_curb_grime": (134, 134, 130),
    "gs_wash_fade": (200, 200, 200), "gs_metal_ribbed_cap": (184, 178, 170), "gs_metal_ribbed_foot": (180, 174, 160),
    "gs_concrete_steel_grid": (106, 101, 96), "gs_panel_grid_dark": (60, 68, 68), "gs_panel_grid_green": (96, 110, 102),
    "gs_planks_chevron": (139, 129, 110), "gs_crate_frame": (118, 104, 86), "gs_crate_brace": (100, 90, 78), "gs_slats_batten": (118, 110, 102),
    "gs_beam_courses": (146, 142, 128), "gs_planks_beams": (75, 65, 55), "gs_slats_wide": (89, 66, 55), "gs_stone_ivy_top": (154, 144, 111), "gs_snow_patchy": (166, 168, 168),
    "gs_sky_clouds": (118, 148, 166), "gs_debris_timber": (92, 90, 86), "gs_facade_many_windows": (138, 144, 142),
    "gs_wall_dark_foot": (134, 126, 116),
    "gs_wall_green_foot": (132, 138, 128),
    "gs_wall_slate_foot": (163, 161, 139),
    "gs_wall_wood_foot": (168, 146, 114),
    "gs_wall_dark_low": (130, 120, 108),
    "gs_concrete_stained_dark": (92, 86, 80),
    "gs_brick_rust_top": (152, 126, 96),
    "gs_brick_windows_paned": (78, 68, 62),
    "gs_facade_ribbon": (150, 142, 126),
    "gs_facade_strips": (96, 98, 94),
    "gs_facade_blue_grid": (146, 150, 152),
    "gs_facade_piers": (122, 116, 104),
    "gs_wall_blind_window": (158, 148, 136),
    "gs_panel_window_grid": (112, 109, 103),
    "gs_panel_carved": (168, 160, 141),
    "gs_tiles_small": (114, 112, 107),
    "gs_tiles_scattered": (162, 161, 158),
    "gs_checker_worn": (123, 116, 110),
    "gs_steps": (102, 98, 94),
    "gs_steps_snow": (121, 125, 123),
    "gs_road_lines": (116, 111, 104),
    "gs_container_ribs": (56, 80, 108),
    "gs_sheet_batten": (188, 184, 179),
    "gs_rust_panels": (108, 92, 78),
    "gs_paint_worn_foot": (96, 114, 136),
    "gs_shingles_worn": (104, 97, 92),
    "gs_rail_track": (68, 64, 60),
    "gs_girders_dark": (27, 27, 28),
    "gs_grime_blotch": (114, 105, 93),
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
        elif kind == "ledge":
            # The mouldings of a cornice: each lit on top, dark below, with its shadow on the wall.
            _, y0, y1, n = item
            v = (ys - y0) / (y1 - y0) * n % 1
            rgb = np.where(rows(y0, y1)[..., None], rgb * (1.3 - 0.75 * v)[..., None], rgb)
            rgb[rows(y1, y1 + 0.025)] *= 0.5
        elif kind == "slats":
            # Boards laid across: a lit upper edge, a dark joint below.
            _, y0, y1, n, depth = item
            v = (ys - y0) / (y1 - y0) * n
            tone = 1 + 0.1 * (rnd.random(n + 1)[np.clip(v.astype(int), 0, n)] - 0.5) - depth * np.clip((v % 1 - 0.8) * 8, 0, 1)
            rgb = np.where(rows(y0, y1)[..., None], rgb * tone[..., None], rgb)
        elif kind == "planks":
            _, n, vary = item
            u = xs * n
            tone = 1 + vary * (rnd.random(n)[np.clip(u.astype(int), 0, n - 1)] - 0.5) + 0.3 * (_noise(np, rnd, 120, 4) - 0.5)
            rgb = rgb * np.where(u % 1 < 0.07, 0.4, tone)[..., None]
        elif kind == "rising":
            _, y0, y1, n, way = item
            u = (xs + way * ys) * n % 1
            rgb = np.where(rows(y0, y1)[..., None], rgb * np.where(u < 0.1, 0.45, 1.0)[..., None], rgb)
        elif kind == "rect":
            # A beam, bar or board with a lit and a shaded edge.
            _, x0, x1, y0, y1, colour = item
            u, v = (xs - x0) / (x1 - x0), (ys - y0) / (y1 - y0)
            across = u if x1 - x0 < y1 - y0 else v
            inside = (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
            rgb = np.where(inside[..., None], np.array(colour, float) * (1.15 - 0.45 * (across > 0.82))[..., None], rgb)
        elif kind == "brace":
            _, x0, y0, side, half, colour = item
            inside = (xs >= x0) & (xs < x0 + side) & rows(y0, y0 + side) & (np.abs((xs - x0) - (ys - y0)) < half * 1.41)
            rgb[inside] = colour
        elif kind in ("corrugated", "again"):
            wave = np.sin(xs * item[1] * 2 * np.pi)
            rgb = rgb * (1 + item[2] * wave - item[2] * 1.5 * (wave < -0.85))[..., None]
        elif kind == "stain":
            # Dirt, rust or growth that fades from `y0` to `y1`, in runs of uneven length.
            _, y0, y1, strength, colour = item
            reach = 0.55 + 0.9 * (0.6 * _noise(np, rnd, 24, 2) + 0.4 * _noise(np, rnd, 70, 8))
            a = np.clip(1 - (ys - y0) / (y1 - y0) / reach, 0, 1) * strength * (((ys - y0) * (y1 - y0)) >= 0)
            rgb = rgb * (1 - a[..., None]) + np.array(colour, float) * a[..., None]
        elif kind == "ragged":
            # Below an uneven edge the face is another one: courses of brick, or one plain colour with `courses` 1.
            _, y0, swing, colour, courses, across, vary = item
            edge = y0 + swing * (_noise(np, rnd, 9, 1) + 0.5 * _noise(np, rnd, 31, 1) - 0.75)
            under = np.ones((PX, PX, 3)) * np.array(colour, float)
            if courses > 1:
                v = ys * courses / (1 - y0)
                u = xs * across + (v.astype(int) % 2) * 0.5
                shade = 1 + (rnd.random((PX, across)) - 0.5) * vary * 2
                under = under * shade[v.astype(int), u.astype(int) % across][..., None]
                under[(v % 1 < 0.12) | (u % 1 < 0.05)] = (150, 144, 136)
            rgb = np.where((ys > edge)[..., None], under, rgb)
            rgb[(ys > edge) & (ys < edge + 0.012)] *= 0.6
        elif kind == "tint":
            _, y0, y1, factor = item
            rgb = np.where(rows(y0, y1)[..., None], rgb * np.array(factor), rgb)
        elif kind == "checker":
            _, n, colour = item
            rgb[((xs * n).astype(int) + (ys * n).astype(int)) % 2 == 1] = colour
        elif kind == "grid":
            # Square tiles with a wide dark joint, `share` of a tile.
            _, n, share, tone = item
            rgb[(xs * n % 1 < share) | (ys * n % 1 < share)] *= tone
        elif kind == "courses":
            # Shingles: each course darkens under the lower edge of the one above it.
            _, n, depth = item
            rgb = rgb * (1 - depth * np.clip(1 - (ys * n % 1) * 4, 0, 1))[..., None]
        elif kind == "flip":
            rgb = rgb[::-1]
        elif kind == "patches":
            _, cells, share, colour = item
            n = 0.6 * _noise(np, rnd, cells, cells) + 0.4 * _noise(np, rnd, cells * 2, cells * 2)
            a = np.clip((n - np.quantile(n, 1 - share)) * 4, 0, 1)[..., None]
            rgb = rgb * (1 - a) + np.array(colour, float) * a
        elif kind == "strokes":
            # Broken timber and stone heaped up: each piece over the ones before, lit along one edge.
            for _ in range(item[1]):
                (cx, cy), turn = rnd.random(2), rnd.random() * np.pi
                long, wide, tone = 0.03 + 0.13 * rnd.random() ** 2, 0.006 + 0.012 * rnd.random(), 60 + 100 * rnd.random()
                dx, dy = (xs - cx + 0.5) % 1 - 0.5, (ys - cy + 0.5) % 1 - 0.5
                u, v = dx * np.cos(turn) + dy * np.sin(turn), dy * np.cos(turn) - dx * np.sin(turn)
                rgb[(np.abs(u) < long) & (np.abs(v - wide) < wide * 1.3)] *= 0.45
                rgb[(np.abs(u) < long) & (np.abs(v) < wide)] = (tone, tone * 0.98, tone * 0.93)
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
