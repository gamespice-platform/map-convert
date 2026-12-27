"""Add our own sets (CC0) to the PBR library: hazard stripes, the half-timbered walls of `halftimber_textures.py`,
the crooked citadel plates of `citadel_textures.py` and the banded, windowed and coursed faces of `pattern_textures.py`.

No CC0 library has them. Each hazard set is drawn by code here: diagonal stripes of one colour and a near black (white for the red and blue team
hazard signs), worn by seeded speckle, in
`<library>/gamespice/<id>/` as albedo, flat normal and constant roughness, with one `manifest.tsv` row (source
GameSpice). `pbrmap` never picks one by colour: a source texture gets one only through `rules/pbr/pins.tsv`.
`gs_hazard_*` are 4 wide stripe pairs rising to the right (signs/hazard_*; red and blue are `_white`), `gs_caution_*` 8 narrow pairs falling
to the right (metal/prodcaution*). One repeat covers 1 m (`rules/pbr/set_metres.tsv`).

    python3 -P tools/hazard_textures.py [--library DIR]
"""

import argparse
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from gsbsp import pbrmap  # noqa: E402
import citadel_textures as citadel  # noqa: E402
import halftimber_textures as timber  # noqa: E402
import kenney_prototypes  # noqa: E402
import pattern_textures as patterns  # noqa: E402

SOURCE = "gamespice"       # the library folder; the manifest row says GameSpice
URL = "https://github.com/modcommunity/gs-map-convert/blob/main/tools/hazard_textures.py"
TIMBER_URL = URL.replace("hazard_textures", "halftimber_textures")
CITADEL_URL = URL.replace("hazard_textures", "citadel_textures")
PATTERN_URL = URL.replace("hazard_textures", "pattern_textures")
AUTHOR = "TMC (generated for gs-map-convert)"
LICENCE = "CC0-1.0"
PX = 512
ROUGHNESS = 0.6
DARK = (38, 34, 32)
COLOURS = {"yellow": (218, 172, 52), "red": (190, 38, 34), "blue": (32, 62, 160), "white": (214, 214, 210),
           "pink": (188, 30, 90), "black": (72, 72, 72)}
WHITE = (244, 242, 238)
# The team signs are mostly white: the originals' reflectivity is pale pink and pale blue, so their stripes are lighter
# and narrower than the white between them, which keeps the texture gate's colour distance.
TEAM = {"red": (220, 80, 72), "blue": (72, 116, 206)}
TEAM_SHARE = 0.375
# id -> (stripe colour, stripe pairs per repeat, rising, the other stripe's colour)
SETS = {"gs_hazard_yellow": ("yellow", 4, True, DARK)}
SETS.update({"gs_hazard_%s_white" % c: (c, 4, True, WHITE) for c in TEAM})
SETS.update({"gs_caution_%s" % c: (c, 8, False, DARK) for c in COLOURS})


def draw(colour, pairs, rising, other, stripe=None, share=0.5):
    """The albedo of one set; tiles seamlessly because PX holds a whole number of periods."""
    from PIL import Image
    period = PX // pairs
    rnd = random.Random("%s %d %d" % (colour, pairs, rising))
    cell = 16
    wear = [[rnd.random() for _ in range(PX // cell)] for _ in range(PX // cell)]
    img = Image.new("RGB", (PX, PX))
    out = img.load()
    for y in range(PX):
        for x in range(PX):
            base = (stripe or COLOURS[colour]) if (x + (y if rising else -y)) % period < period * share else other
            k = 0.86 + 0.2 * wear[y // cell][x // cell] + 0.12 * (rnd.random() - 0.5)
            out[x, y] = tuple(min(255, int(v * k)) for v in base)
    return img


def build(library):
    """Write every set and merge its rows into `<library>/manifest.tsv`; returns the number of sets."""
    from PIL import Image, ImageStat
    rows = []
    for sid, (colour, pairs, rising, other) in sorted(SETS.items()):
        dest = os.path.join(library, SOURCE, sid)
        os.makedirs(dest, exist_ok=True)
        team = (TEAM[colour], TEAM_SHARE) if sid.startswith("gs_hazard_") and sid.endswith("_white") else ()
        im = draw(colour, pairs, rising, other, *team)
        im.save(os.path.join(dest, sid + "_Color.png"), optimize=True)
        r, g, b = (c / 255.0 for c in ImageStat.Stat(im).mean)
        Image.new("RGB", (64, 64), (128, 128, 255)).save(os.path.join(dest, sid + "_NormalGL.png"))
        v = round(ROUGHNESS * 255)
        Image.new("RGB", (64, 64), (v, v, v)).save(os.path.join(dest, sid + "_Roughness.png"))
        files = sorted(f for f in os.listdir(dest) if f.endswith(".png"))
        rows.append("\t".join((sid, "GameSpice", URL, AUTHOR, LICENCE, "hazard,stripes,%s" % colour,
                               "%.3f" % r, "%.3f" % g, "%.3f" % b, ",".join(files))))
        open(os.path.join(dest, ".done"), "w").close()
    for sid, beams in sorted(timber.SETS.items()):
        dest = os.path.join(library, SOURCE, sid)
        os.makedirs(dest, exist_ok=True)
        im, ao = timber.draw(beams)
        im.save(os.path.join(dest, sid + "_Color.png"), optimize=True)
        ao.save(os.path.join(dest, sid + "_AmbientOcclusion.png"), optimize=True)
        r, g, b = (c / 255.0 for c in ImageStat.Stat(im).mean)
        Image.new("RGB", (64, 64), (128, 128, 255)).save(os.path.join(dest, sid + "_NormalGL.png"))
        v = round(timber.ROUGHNESS * 255)
        Image.new("RGB", (64, 64), (v, v, v)).save(os.path.join(dest, sid + "_Roughness.png"))
        files = sorted(f for f in os.listdir(dest) if f.endswith(".png"))
        rows.append("\t".join((sid, "GameSpice", TIMBER_URL, AUTHOR, LICENCE, timber.TAGS,
                               "%.3f" % r, "%.3f" % g, "%.3f" % b, ",".join(files))))
        open(os.path.join(dest, ".done"), "w").close()
    for sid, spec in sorted(citadel.SETS.items()):
        dest = os.path.join(library, SOURCE, sid)
        os.makedirs(dest, exist_ok=True)
        maps = citadel.draw(*spec)
        for kind, im in maps.items():
            im.save(os.path.join(dest, "%s_%s.png" % (sid, kind)), optimize=True)
        r, g, b = (c / 255.0 for c in ImageStat.Stat(maps["Color"].convert("RGB")).mean)
        rows.append("\t".join((sid, "GameSpice", CITADEL_URL, AUTHOR, LICENCE, citadel.TAGS,
                               "%.3f" % r, "%.3f" % g, "%.3f" % b, ",".join(sorted("%s_%s.png" % (sid, k) for k in maps)))))
        open(os.path.join(dest, ".done"), "w").close()
    for sid in sorted(patterns.SPECS):
        dest = os.path.join(library, SOURCE, sid)
        os.makedirs(dest, exist_ok=True)
        im = patterns.draw(sid)
        im.save(os.path.join(dest, sid + "_Color.png"), optimize=True)
        r, g, b = (c / 255.0 for c in ImageStat.Stat(im).mean)
        Image.new("RGB", (64, 64), (128, 128, 255)).save(os.path.join(dest, sid + "_NormalGL.png"))
        v = round(patterns.ROUGHNESS * 255)
        Image.new("RGB", (64, 64), (v, v, v)).save(os.path.join(dest, sid + "_Roughness.png"))
        files = sorted(f for f in os.listdir(dest) if f.endswith(".png"))
        rows.append("\t".join((sid, "GameSpice", PATTERN_URL, AUTHOR, LICENCE, patterns.TAGS,
                               "%.3f" % r, "%.3f" % g, "%.3f" % b, ",".join(files))))
        open(os.path.join(dest, ".done"), "w").close()
    kenney_prototypes.merge_manifest(library, SOURCE, rows)
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--library", help="the PBR library; default $GS_ART_LIBRARY or ~/art-library/materials")
    a = ap.parse_args(argv)
    lib = a.library or pbrmap.library_root()
    print("hazard_textures: %d sets in %s" % (build(lib), os.path.join(lib, SOURCE)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
