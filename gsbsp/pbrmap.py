"""Map every source texture name to a set of the CC0 PBR library (`~/art-library/materials`).

By name first (Source folders and words: `brick/`, `metalfloor005a`), then by the nearest average
colour inside that category. The picks are written as an `addon` rule tier (`textures.tsv` name ->
`pbr_<set id>`, `free_textures.tsv` the set's source, URL, author and licence, kind `pbr`), and the
importer copies the chosen set's albedo, normal, roughness and AO beside the map. A name in
`pins.tsv` (name -> set id) takes that set instead; pin-only sources (the Kenney prototype grids) are
never picked by colour.

    python3 -P bsp.py pbrmap [--root DIR] [--library DIR] [--out DIR]
"""

import csv
import glob
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(os.path.dirname(HERE), "rules", "pbr")
GENERIC = "pbr_"
FLAT_BLACK = 0.1
SEE_THROUGH = frozenset(("glass", "glass_frosted", "water", "bars", "grate", "fence", "shield", "foliage_card", "ladder", "invisible"))

# Library ids and tags that make no wall: food, signs, smudges, toys.
BLOCK = frozenset("""leather christmastreeornament pizza candy paymentcard sign footsteps smear fingerprints scratches chip
surfaceimperfections lava ice styrofoam sponge foam cork foil wicker bamboo tatami rope net chainmail solarpanel stickset
shells flowerset painting sticker rubber porcelain ivory onyx cardboard paper acousticfoam glazedterracotta""".split())
# A photo of a whole building front: right only where a person pinned it, so it loads but no automatic pick takes it.
PIN_ONLY_WORDS = frozenset(("facade", "facades"))

# Sets that are no flat wall: Poly Haven's coral_fort_wall_* are rubble-and-mortar rock whose big blotches read as noise
# when stretched over a plain concrete or plaster wall (crackhouse, 2026-11-30). The ambientCG Facade* sets and the
# *_facade* tiles are photos of whole building elevations (window grids, navy and cream tile mosaics): on a plaster
# wall they printed the owner's navy hex-pattern walls, so `facade` is pin-only above and these ids are blocked here.
NOT_A_WALL = frozenset(("coral_fort_wall_01", "coral_fort_wall_02"))

# Library sets whose photo carries lettering (PaintedMetal017 is a "DANGER DO NOT ENTER" sign,
# PaintedMetal015 a "SECTOR 4B" band). Mappers flip and turn plain wall textures freely, which is
# invisible on the original and prints the lettering upside-down or mirrored on these: never a stand-in.
TEXT_SETS = frozenset(("PaintedMetal015", "PaintedMetal017"))

# A loud pattern a plain source wall never has: a set whose id or tags carry one of these words is picked only for a
# source name holding the word's stem (`terrazzo` for terrazzo, `hex` for hexagon tile). Picked by colour alone they printed
# a coarse terrazzo over cp-lost's plain computer walls and an oversized hex mosaic on plain tile (owner footage 2026-12-05).
PATTERNED = {"terrazzo": "terrazzo", "hexagon": "hex", "hexagonal": "hex", "mosaic": "mosaic", "checker": "checker",
             "checkered": "checker", "checkerboard": "checker", "tartan": "tartan", "plaid": "plaid", "quatrefoil": "quatrefoil",
             "jacquard": "jacquard", "damask": "damask", "paisley": "paisley", "argyle": "argyle"}

# Sets whose photo reads as something else at map scale, never picked by colour (a pin still takes them): Rock062's bright
# veins read as water caustics on harrington's and map D's hills (owner footage 2026-12-05). PaintedBricks005 is black
# paint worn to white flecks: as "brick" it drew modern-shootout's brown building as black noise (footage 2026-12-22).
MISREAD = frozenset(("Rock062", "PaintedBricks005",
                     "climbing_wall", "climbing_wall_02", "climbing_wall_base"))    # bouldering walls, holds and all
# Leaves cut out on black (the set ships an opacity map): as solid ground gm_balkans drew black stripes (2026-12-25).
CUT_OUT = "ScatteredLeaves"

# Laid or built surfaces, and flowers: a blend displacement is open ground or a cliff, so it takes a set whose id holds one of
# these words only for a name that holds one of its stems. By colour alone 20,000 m2 of dry grass drew as a paved grid
# (grass_concrete_pavement on surf_2012_beta12) and every `dirt` layer as a flower bed.
MADE = {"pavement": ("pav", "cobble"), "pavingstones": ("pav", "cobble"), "tile": ("tile",), "tiles": ("tile",),
        "concrete": ("conc",), "wall": ("wall",), "brick": ("brick",), "bricks": ("brick",), "marble": ("marble",),
        "granite": ("granite",), "travertine": ("travertine",), "cobblestone": ("cobble",), "slab": ("slab",),
        "slabs": ("slab",), "flower": ("flower",)}

# A source rock or cliff face takes solid natural rock only: by the word `rock` and nearest colour alone it took a tiled
# rock floor, a pebble bed or a dry-stone wall (de_dust/rockwall01 drew as slate floor tiles on banocanyon, 2026-12-22).
_ROCK_FACE = re.compile(r"rock(?!et)|cliff|cave_?wall")
_ROCK_LAID = re.compile(r"brick|tile|floor|(?<!cliff_)path|cobble|pav|road|gravel|ground|pebble")
SOLID_ROCK = ("Rock022", "Rock026", "Rock038", "Rock049", "Rock050", "Rock060", "cliff_side", "rock_face",
              "rock_face_03", "rock_face_04", "rock_boulder_dry", "marble_rock_02")
# The set a measured rock face is written with, tinted to the original's colour: bright, with the most relief.
ROCK_SET = "Rock026"

# Library category -> id tokens (and, for Poly Haven, tags) that put a set in it.
LIBRARY = {
    "brick": "brick bricks paintedbricks",
    "concrete": "concrete terrazzo cement",
    "metal": "metal metalplates metalwalkway diamondplate sheetmetal corrugatedsteel paintedmetal pipe pipes rails grate steel iron",
    "rust": "rust rusty",
    "wood": "wood planks paintedwood chipboard woodsiding veneer plywood logs",
    "woodfloor": "woodfloor parquet floorboards",
    "tile": "tiles tile officeceiling",
    "stone": "pavingstones rock rocks granite marble travertine stone cobblestone cliff slate",
    "ground": "ground gravel sand mud dirt soil pathway woodchips",
    "grass": "grass moss scatteredleaves leaf",
    "asphalt": "asphalt road tarmac",
    "plaster": "plaster paintedplaster wallpaper paint stucco",
    "fabric": "carpet fabric",
    "roof": "roofingtiles clay thatchedroof",
    "snow": "snow",
}
# Which category to widen to when one is empty.
WIDEN = {"rust": "metal", "woodfloor": "wood", "roof": "tile", "plaster": "concrete"}

# Source word -> category; the earliest word in the name wins, ties go to the earlier row.
NAMES = [
    ("snow", r"snow|ice"),
    ("fabric", r"carpet|carp|crpt|rug|fabric|cloth|couch|sofa|mattress|curtain|cushion"),
    ("brick", r"brick|bricks|brk"),
    ("rust", r"rust|rusty|corrod"),
    ("metal", r"corrug|container|shutter|metal|steel|iron|pipe|grate|vent|duct|rail|girder|catwalk|plate|alum|chrome|panel|truss|hull|beam|locker|tank|pump"),
    ("asphalt", r"asphalt|road|street|tarmac|highway"),
    ("tile", r"tile|tiles|tilefloor|checker|bathroom|kitchen"),
    ("woodfloor", r"parquet|woodfloor|wood_floor|hardwood"),
    ("wood", r"wood|plank|planks|door|crate|barrel|log|bark|timber|board|cabinet|desk|shelf|furniture"),
    ("grass", r"grass|lawn|moss|leaf|leaves|foliage|ivy|hedge|bush|plant|herbe"),
    ("ground", r"dirt|sand|mud|gravel|soil|path|terrain|ground|beach|swamp|terre(?!s)|grnd"),
    ("stone", r"rock|roche(?!s?ter)|cliff|stone|cave|granite|marble|cobble|slate|paving|courtyard"),
    # `[a-z]*roof`: the word rule needs a word start and a roof is `tarpaperroof002a`, `rubberroof002a`
    ("roof", r"[a-z]*roof|shingle|thatch"),
    ("concrete", r"concrete|cement|conc|cinder|pavement|sidewalk|curb|bunker|cmu"),
    # `building_template003b`, `buildingset040a` are facades; unplaced they took the nearest colour of ANY category (paving stones)
    ("plaster", r"plaster|stucco|wallpaper|paint|drywall|wall|ceiling|trim|building|facade|storefront"),
]
# A photo kind of the older tables -> category, for a name no word places.
KIND_CATEGORY = {
    "brick": "brick", "concrete": "concrete", "concrete_clean": "concrete", "metal": "metal", "rust": "rust",
    "corrugated": "metal", "plaster": "plaster", "plaster_worn": "plaster", "wallpaper": "plaster",
    "wallpaper_decrepit": "plaster", "tile_white": "tile", "tile_dark": "tile", "tile_checker": "tile",
    "ceiling_tile": "tile", "wood_planks": "wood", "wood_floor": "woodfloor", "grass": "grass", "ground": "ground",
    "sand": "ground", "rock": "stone", "stone_block": "stone", "asphalt": "asphalt", "snow": "snow",
    "roof_clay": "roof", "carpet_grey": "fabric", "carpet_pattern": "fabric", "carpet_red": "fabric", "carpet_blue": "fabric",
}
# Library sources a texture only gets through a pin, never by name or colour (a prototype grid or a drawn stripe is no photo).
PIN_ONLY = frozenset(("kenney", "gamespice"))
PINS = os.path.join(OUT_DIR, "pins.tsv")
# The world width one repeat of a set covers. A Polyhaven set's is measured (`set_metres.tsv`, from its
# published dimensions); an ambientCG set's is its family's, by the letters of its id (estimates: ambientCG
# publishes none). The runtime tiles the set at that size, so brick, tile and terrazzo keep a real scale.
METRES_PATH = os.path.join(OUT_DIR, "set_metres.tsv")
FAMILY_METRES = {
    "Metal": 2, "Tiles": 1.2, "PavingStones": 2, "Concrete": 2, "Wood": 1, "Bricks": 1.5, "Fabric": 0.5,
    "Planks": 1.5, "Facade": 4, "MetalPlates": 2, "Ground": 2, "WoodFloor": 1.5, "Rock": 2, "MetalWalkway": 1,
    "DiamondPlate": 0.5, "PaintedPlaster": 2, "CorrugatedSteel": 1.5, "Rocks": 2, "Gravel": 1.5, "Terrazzo": 0.75,
    "Snow": 2, "PaintedWood": 1.5, "PaintedMetal": 1.5, "Asphalt": 2, "RoofingTiles": 2, "Plaster": 2,
    "WoodSiding": 2, "Wallpaper": 1, "Travertine": 1.5, "Marble": 1.5, "SheetMetal": 1.5, "Paint": 2, "Road": 4,
    "Grass": 2, "Carpet": 1, "PaintedBricks": 1.5, "OfficeCeiling": 2.4, "Grate": 0.5, "Granite": 1,
    "WoodChips": 1, "ThatchedRoof": 2, "ScatteredLeaves": 2, "Rails": 2, "Pipe": 1, "Moss": 2, "Clay": 2,
    "Chipboard": 1,
}
DEFAULT_METRES = 2.0
METRES_RANGE = (0.25, 8.0)
_metres = None


def set_metres(sid):
    """The world width in metres one repeat of library set `sid` covers, clamped to METRES_RANGE."""
    global _metres
    if _metres is None:
        _metres = {}
        if os.path.isfile(METRES_PATH):
            with open(METRES_PATH, encoding="utf-8") as f:
                for line in f:
                    c = line.rstrip("\n").split("\t")
                    if len(c) == 2 and not c[0].startswith("#"):
                        _metres[c[0]] = float(c[1])
    m = _metres.get(sid)
    if m is None:
        m = FAMILY_METRES.get(re.match(r"[A-Za-z]*", sid).group(0), DEFAULT_METRES)
    return round(min(max(m, METRES_RANGE[0]), METRES_RANGE[1]), 3)
_NAMES = [(c, re.compile(r"(?<![a-z])(?:%s)" % p)) for c, p in NAMES]


def library_root():
    return os.environ.get("GS_ART_LIBRARY", os.environ.get("GS_ART_LIBRARY")) or os.path.expanduser("~/art-library/materials")


def _tokens(text):
    return set(t for t in re.split(r"[^a-z]+", text.lower()) if t)


def load_library(root=None):
    """{set id: entry} from the library manifest: source, url, author, licence, colour, categories, files."""
    root = root or library_root()
    out = {}
    with open(os.path.join(root, "manifest.tsv"), encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            if not row or row[0].startswith("#") or len(row) < 10:
                continue
            sid, source, url, author, lic, tags = row[:6]
            toks = _tokens(sid)
            if toks & BLOCK or sid in TEXT_SETS or sid in NOT_A_WALL or not os.path.isdir(os.path.join(root, source.lower(), sid)):
                continue
            cats = {c for c, words in LIBRARY.items() if toks & set(words.split())}
            if not cats and source == "polyhaven":
                tt = _tokens(tags.replace(",", " "))
                cats = {c for c, words in LIBRARY.items() if tt & set(words.split())}
            pin_only = source.lower() in PIN_ONLY or bool(toks & PIN_ONLY_WORDS)
            pattern = {PATTERNED[w] for w in (toks | _tokens(tags.replace(",", " "))) if w in PATTERNED}
            out[sid] = {"id": sid, "source": source, "url": url, "author": author, "licence": lic, "toks": toks,
                        "idcats": set() if pin_only else {c for c, words in LIBRARY.items() if toks & set(words.split())},
                        "colour": (float(row[6]), float(row[7]), float(row[8])), "cats": set() if pin_only else cats,
                        "dir": os.path.join(root, source.lower(), sid), "files": row[9].split(","), "pattern": pattern}
            if any(_find(out[sid], suff) is None for suff in REQUIRED):
                del out[sid]
    return out


def category(material, kind_hint=None):
    """The library category of a source name: its last path segment first, then the folders, then
    the older photo kind the name already had; None when nothing places it."""
    path = str(material or "").lower().replace("\\", "/")
    for text in (path.rsplit("/", 1)[-1], path):
        best = None
        for i, (c, rx) in enumerate(_NAMES):
            m = rx.search(text)
            if m and (best is None or (m.start(), i) < best[:2]):
                best = (m.start(), i, c)
        if best:
            return best[2]
    return KIND_CATEGORY.get(kind_hint)


def _keyword(material, cat):
    """The word of the source name that put it in `cat` (`grass` of `tides_grass_a`), or None."""
    text = str(material or "").lower().replace("\\", "/").rsplit("/", 1)[-1]
    for c, rx in _NAMES:
        if c == cat:
            m = rx.search(text)
            if m:
                return m.group(0)
    return None


def _terrain(text):
    """The library categories a terrain texture's own name holds, each with its word, in name order. Words count
    anywhere in the name (`islandgravel`), as terrain names run together."""
    hits = []
    for c, p in NAMES:
        if c in ("wood", "plaster", "metal", "fabric", "tile"):
            continue
        for m in re.finditer(p, text):
            hits.append((m.start(), c, m.group(0)))
    hits.sort()
    out, seen_c = [], set()
    for _at, c, w in hits:
        if c not in seen_c:
            seen_c.add(c)
            out.append((c, w))
    return out


def layers(material, textures=None):
    """The two library categories (with their name word) a `blend` terrain texture mixes, base layer first, or [] for a
    name that is not a blend. Name order (`blendcliffgrass001a`: stone from `cliff`, then grass) is only a guess:
    `textures`, the names of the material's base and second texture, say which is which (the base of
    `blendrocksand008d` is `sandfloor009a`) and name a layer the material's own name leaves out."""
    name = str(material or "").lower().replace("\\", "/").rsplit("/", 1)[-1]
    if "blend" not in name:
        return []
    out = _terrain(name.replace("blend", "", 1))[:2]
    if not textures or len(textures) < 2:
        return out
    base, second = (_terrain(str(t or "").lower().rsplit("/", 1)[-1])[:1] for t in textures[:2])
    if len(out) == 2:
        a, b = out[0][0], out[1][0]
        first, last = base[0][0] if base else None, second[0][0] if second else None
        if first == b or first != a and last == a:
            out.reverse()
    elif out and base and second:
        out = base + second
    return out


def rock_face(material):
    """True for a source name that is a natural rock or cliff face, not masonry or a laid floor."""
    low = str(material or "").lower().replace("\\", "/")
    base = low.rsplit("/", 1)[-1]
    return category(low) == "stone" and bool(_ROCK_FACE.search(base)) and not _ROCK_LAID.search(base)


def tint_of(colour, average):
    """The `r,g,b` tint that draws a set of average `average` in `colour` (a multiply, so never past 1)."""
    return ",".join("%g" % round(min(1.0, c / max(a, 0.001)), 2) for c, a in zip(colour[:3], average[:3]))


# Sets that read as one particular thing (id start -> what the source name must hold): by colour alone a grey concrete roof
# drew as thatch, a dark plaster wall as peeling planks and a shipping container as a drain grate.
ONLY_FOR = {"ThatchedRoof": r"thatch|straw|hay", "wood_peeling_paint": r"wood|plank|board", "patterned_clay": r"clay|adobe",
            "Grate": r"grat|grid|grill|vent|drain|mesh|walk",
            "grass_concrete_pavement": r"grass|lawn|turf|paver"}
_FLAT = re.compile(r"pavement|floor|road|roof|ground|sidewalk")     # what lies flat is no masonry wall


def pickable(e, name=None):
    """Whether colour may pick the set `e` for the source `name`: never a MISREAD or CUT_OUT set, a PATTERNED one only for a
    name that holds its pattern's word, an ONLY_FOR one for its words, a wall for nothing that lies flat."""
    if e["id"] in MISREAD or e["id"].startswith(CUT_OUT):
        return False
    low = str(name or "").lower()
    if any(e["id"].startswith(k) and not re.search(rx, low) for k, rx in ONLY_FOR.items()):
        return False
    if "wall" in e["toks"] and "wall" not in low and _FLAT.search(low.rsplit("/", 1)[-1]):
        return False
    return all(w in low for w in e.get("pattern", ()))


SAME_WORD = {"herbe": "grass", "roche": "rock"}     # a source word -> the word the library's ids use
STRICT_WORDS = frozenset(("grate", "pipe", "sand"))      # what these name shows in the shape, not the colour: never widened
FAR = 0.2           # sRGB distance at which a set reads as another material (texgate.WRONG)
# Where a measured colour may look when every set of its category is FAR from it: a tar roof is no clay tile,
# a black-painted wall no white plaster.
ALIKE = {"roof": ("asphalt", "concrete"), "plaster": ("concrete",), "asphalt": ("concrete",), "concrete": ("asphalt",)}


def _off(e, colour):
    return sum((a - b) ** 2 for a, b in zip(colour, e["colour"])) ** 0.5


def pick(lib, cat, colour, word=None, name=None, measured=False):
    """The set of category `cat` nearest `colour` (sRGB, Euclidean); any category when `cat` has none.
    A set the library's id puts in `cat` beats one only a tag does (a tree bark is tagged grass), and one whose id holds `word` beats the rest.
    Sets `pickable` refuses for the source `name` are left out. For a `measured` colour the word, then the category, gives
    way (`ALIKE`) when all it holds is FAR from the colour and the wider pool has a set at most half as far
    (a STRICT_WORDS word never does)."""
    lib = {k: e for k, e in lib.items() if pickable(e, name)}
    if cat == "stone" and rock_face(name):
        solid = [lib[k] for k in SOLID_ROCK if k in lib]
        if solid:
            colour = colour or (0.5, 0.5, 0.5)
            return min(solid, key=lambda e: (sum((a - b) ** 2 for a, b in zip(colour, e["colour"])), e["id"]))
    pool = [e for e in lib.values() if cat in e["cats"]]
    pool = [e for e in pool if cat in e["idcats"]] or pool
    whole = pool
    word = SAME_WORD.get(word, word)
    if word:
        pool = [e for e in pool if word in e["toks"]] or pool
    if measured and pool and word not in STRICT_WORDS:
        for wider in (whole, whole + [e for c in ALIKE.get(cat, ()) for e in lib.values() if c in e["idcats"]]):
            near = min(_off(e, colour) for e in pool)
            if near > FAR and min(_off(e, colour) for e in wider) <= near / 2:
                pool = wider
    while not pool and cat in WIDEN:
        cat = WIDEN[cat]
        pool = [e for e in lib.values() if cat in e["cats"]]
    pool = pool or [e for e in lib.values() if e["cats"]]
    colour = colour or (0.5, 0.5, 0.5)
    return min(pool, key=lambda e: (sum((a - b) ** 2 for a, b in zip(colour, e["colour"])), e["id"]))


def seen(roots):
    """{material name: (average colour, photo kind it had)} over every converted map under `roots`
    (`<root>/*/world/*/`) that has a coverage file; see-through and invisible names are left out."""
    names, skip = {}, set()
    for root in roots:
        for cov in sorted(glob.glob(os.path.join(root, "*", "world", "*", "*.coverage.json"))):
            path = cov[:-len(".coverage.json")] + ".json"
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            kinds = {}
            for t in (doc.get("licence") or {}).get("textures", []):
                for s in t.get("sources", []):
                    kinds[s] = t
            acc = {}
            for s in doc.get("surfaces", []):
                a = acc.setdefault(s.get("material"), [0, 0, 0, 0])
                for i, c in enumerate((s.get("colour") or [0.5, 0.5, 0.5])[:3]):
                    a[i] += c
                a[3] += 1
            for name, t in kinds.items():
                if t["generic"] in SEE_THROUGH or t["generic"].startswith("decal_"):
                    skip.add(name)
                    continue
                a = acc.get(name)
                if a and a[3]:
                    prev = names.get(name)
                    col = tuple(c / a[3] for c in a[:3])
                    names[name] = (col, t["kind"] if t["kind"] != "generated" else (prev or (0, None))[1])
    return {n: v for n, v in names.items() if n not in skip}


def _glob_safe(name):
    return re.sub(r"[*?\[\]]", "?", name)


def load_pins(path=PINS):
    """{source texture name: library set id} from `pins.tsv` (name, set id, a note); {} without the file."""
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for row in csv.reader(f, delimiter="\t"):
                if row and not row[0].startswith("#") and len(row) >= 2:
                    out[row[0].lower()] = row[1]
    return out


def load_pin_tints(path=PINS):
    """{source texture name: "r,g,b"} for the `pins.tsv` rows with a fourth column: the set is right but too bright."""
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for row in csv.reader(f, delimiter="\t"):
                if len(row) >= 4 and row[3] and not row[0].startswith("#"):
                    out[row[0].lower()] = row[3]
    return out


def build(roots, library=None, out=OUT_DIR, pins=None):
    """Write the addon tier at `out`; returns (names mapped, distinct sets used). A pinned name takes
    its pinned set (ValueError when the library lacks it)."""
    from . import licence    # licence imports this module
    lib = load_library(library)
    pins = load_pins(os.path.join(out, "pins.tsv")) if pins is None else pins
    pin_tints = load_pin_tints(os.path.join(out, "pins.tsv"))
    picks, tints, flat, grid, sand = {}, {}, [], [], []
    for name, (colour, kind) in sorted(seen(roots).items()):
        sid = pins.get(name.lower())
        if sid is None and licence.dev_sand(name):
            sand.append(name)
            continue
        if sid is None and licence.dev_grid(name):    # developer measurement textures keep their grid look
            grid.append(name)
            continue
        if sid is not None and sid not in lib:
            raise ValueError("pins.tsv: %s -> %s, a set the library %s lacks" % (name, sid, library or library_root()))
        if sid is None and not wants_set(name):
            continue
        if sid is None and plain(name):    # the name alone: `seen` gives an unmeasured colour as mid grey
            flat.append(name)
            continue
        if sid is None and rock_face(name) and ROCK_SET in lib:
            picks[name], tints[name] = lib[ROCK_SET], tint_of(colour, lib[ROCK_SET]["colour"])
            continue
        if sid is not None and name.lower() in pin_tints:
            tints[name] = pin_tints[name.lower()]
        picks[name] = lib[sid] if sid is not None else pick(lib, category(name, kind), colour, name=name)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "textures.tsv"), "w", encoding="utf-8") as f:
        f.write("# Source texture name -> PBR library set (bsp.py pbrmap). A pins.tsv row first, then name words, then the nearest average colour in that category.\n")
        other = dict.fromkeys(flat, "flat")
        other.update(dict.fromkeys(grid, licence.DEV_GRID))
        other.update(dict.fromkeys(sand, licence.DEV_SAND))
        for name in sorted(set(picks) | set(other)):
            f.write("%s\t%s\t%s\n" % (_glob_safe(name), GENERIC + picks[name]["id"] if name in picks else other[name], tints.get(name, "")))
    used = {e["id"]: e for e in picks.values()}
    with open(os.path.join(out, "free_textures.tsv"), "w", encoding="utf-8") as f:
        f.write("# generic<TAB>kind<TAB>source<TAB>url<TAB>author<TAB>licence: the library sets pbrmap picked; kind pbr = albedo, normal, roughness, ao shipped beside the map.\n")
        for sid, e in sorted(used.items()):
            f.write("\t".join((GENERIC + sid, "pbr", e["source"], e["url"], e["author"], e["licence"])) + "\n")
    return len(picks), len(used)


REQUIRED = ((("_color.", "_diff_")), (("_normalgl.", "_nor_gl_")), (("_roughness.", "_rough_")))


def _find(entry, suffixes):
    for fn in entry["files"]:
        low = fn.lower()
        if any(s in low for s in suffixes):
            return os.path.join(entry["dir"], fn)
    return None


def ship(generic, outdir, library=None):
    """Copy the set `generic` names to `<outdir>/pbr/<id>/{albedo,normal,roughness,ao}.jpg`; ValueError
    when the library lacks the set. Existing files of the same size are left alone."""
    sid = generic[len(GENERIC):]
    lib = _cache.get(library)
    if lib is None:
        lib = _cache[library] = load_library(library)
    if sid not in lib and library is None and not os.path.isdir(library_root()):
        raise ValueError("PBR library %s not found (set GS_ART_LIBRARY)" % library_root())
    e = lib.get(sid)
    if e is None:
        raise ValueError("PBR set %s is not in the library %s" % (sid, library or library_root()))
    dest = os.path.join(outdir, "pbr", sid)
    os.makedirs(dest, exist_ok=True)
    wants = (("albedo", ("_color.", "_diff_")), ("normal", ("_normalgl.", "_nor_gl_")),
             ("roughness", ("_roughness.", "_rough_")), ("ao", ("_ambientocclusion.", "_ao_")))
    for name, suff in wants:
        src = _find(e, suff)
        if src is None:
            if name in ("albedo", "normal", "roughness"):
                raise ValueError("PBR set %s has no %s map" % (sid, name))
            continue
        dst = os.path.join(dest, name + ".jpg")
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
            shutil.copyfile(src, dst)
    return dest


TIERS = {"2k": 2048, "1k": 1024}
# Share of a map's drawn area (m2) from which a set earns the 2K tier; under it 1K is already 500 px per metre.
TIER_2K_SHARE = 0.05
WEBP_QUALITY = {"albedo": 86, "normal": 92, "roughness": 80, "ao": 80}


def tier_for(share):
    return "2k" if share >= TIER_2K_SHARE else "1k"


def ship_shared(generic, store, tier, library=None):
    """Write the set `generic` at `tier` to `<store>/<id>/<tier>/{albedo,normal,roughness,ao}.webp`, once:
    a set already there is shared by every map that names it. The store is the delivered unit (by id and tier)."""
    sid = generic[len(GENERIC):]
    held = os.path.join(store, sid, tier)
    if all(os.path.isfile(os.path.join(held, n + ".webp")) for n in ("albedo", "normal", "roughness")):
        return held        # the store already holds the set (the source library need not be on this machine)
    from PIL import Image
    lib = _cache.get(library)
    if lib is None:
        lib = _cache[library] = load_library(library)
    e = lib.get(sid)
    if e is None:
        raise ValueError("PBR set %s is not in the library %s" % (sid, library or library_root()))
    dest = os.path.join(store, sid, tier)
    os.makedirs(dest, exist_ok=True)
    px = TIERS[tier]
    wants = (("albedo", ("_color.", "_diff_")), ("normal", ("_normalgl.", "_nor_gl_")),
             ("roughness", ("_roughness.", "_rough_")), ("ao", ("_ambientocclusion.", "_ao_")))
    for name, suff in wants:
        src = _find(e, suff)
        dst = os.path.join(dest, name + ".webp")
        if src is None:
            if name in ("albedo", "normal", "roughness"):
                raise ValueError("PBR set %s has no %s map" % (sid, name))
            continue
        if os.path.exists(dst):
            continue
        with Image.open(src) as im:
            im = im.convert("RGB")
            if max(im.size) > px:
                k = px / float(max(im.size))
                im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
            tmp = dst + ".part"
            im.save(tmp, "WEBP", quality=WEBP_QUALITY[name], method=4)
        os.replace(tmp, dst)
    return dest


_cache = {}
ENABLED = False          # `regen` turns it on; the older `ship` path keeps the stock photo sets
_warned = []


def library():
    """The loaded library when the importer should use it, else None (with one warning when it is missing)."""
    if not ENABLED:
        return None
    root = library_root()
    lib = _cache.get(("auto", root))
    if lib is None:
        if os.path.isfile(os.path.join(root, "manifest.tsv")):
            lib = load_library(root)
        else:
            lib = {}
            print("warning: PBR library not found at %s (set GS_ART_LIBRARY); textures use the stock photo sets" % root, file=sys.stderr)
        _cache[("auto", root)] = lib
    return lib or None


WATER_UNDERSIDE = re.compile(r"water[^/]*_?(?:beneath|bottom)")


def wants_set(material):
    """False for a Source tool texture (`tools/toolsblack`, a clip), drawn flat or not at all, and for the underside
    of a water sheet, drawn as the water: neither is ever a photo."""
    low = str(material or "").lower().replace("\\", "/")
    return not low.startswith("tools/") and not WATER_UNDERSIDE.search(low)


# A texture that is one plain black or white by its whole name: `cs_italy/black`, `lights/white001_nochop`. Not a
# patterned one that only has the word (`blackbrick`, `tile_white`).
_PLAIN = re.compile(r"(?:(?:fg|dev|flat|plain|pure|solid|sky_fake)_)*(?:tools)?(black|white)(?:low|\d+)?(?:_?(?:unlit|nochop|nop|nofog|neon|low|\d+))*")
PLAIN_BLACK, PLAIN_WHITE = (0.0, 0.0, 0.0), (0.9, 0.9, 0.9)
PLAIN_WHITE_MIN = 0.85
SOLID_MIN, SOLID_SATURATION = 0.75, 0.8     # how bright and how saturated a solid colour is
_CARTOON = re.compile(r"(?:^|/)(?:simpsons|spongebob)/")    # custom texture sets painted as flat cartoon art


def plain(material, colour=None):
    """The one flat colour of a texture that is plain black or white by name and, where it was measured, by colour
    too; None for any other. The nearest photo to black is a light gravel, so such a texture never takes a set."""
    m = _PLAIN.fullmatch(str(material or "").lower().replace("\\", "/").rsplit("/", 1)[-1])
    if not m:
        return None
    if m.group(1) == "black":
        return PLAIN_BLACK if not colour or max(colour[:3]) <= FLAT_BLACK else None
    if not colour:
        return PLAIN_WHITE
    return tuple(colour[:3]) if min(colour[:3]) >= PLAIN_WHITE_MIN else None


def solid_colour(material, colour, generic=None):
    """The measured colour of a texture that is one bright solid colour (neon, a colour swatch), else None. A shared
    set draws one colour of its own for all of them (white, cyan and blue neon all drew one blue), so these keep
    their own. By name (`neon`, not a neon sign) or a `flat` generic, and by colour: saturated, or a white neon.
    Art in a cartoon set's folder that only reads as `flat` (its signs and posters, no material in the name) draws
    its own colour too: the nearest photo to a painted shop sign is brick, soil or cloth."""
    low = str(material or "").lower().replace("\\", "/")
    neon = "neon" in low and "sign" not in low
    if not colour or not (neon or generic == "flat"):
        return None
    if generic == "flat" and _CARTOON.search(low):
        return tuple(colour[:3])
    hi, lo = max(colour[:3]), min(colour[:3])
    if hi >= SOLID_MIN and (hi - lo) / hi >= SOLID_SATURATION or neon and lo >= PLAIN_WHITE_MIN:
        return tuple(colour[:3])
    return None


def choose(material, colour, kind_hint=None):
    """The library entry for a source texture, or None without a library, for a tool texture or for a flat black one."""
    lib = library()
    if lib is None or not wants_set(material) or plain(material, colour):
        return None
    cat = category(material, kind_hint)
    # A flat black dev tile has no material to find: the nearest dark set is a speckled photo.
    if cat is None and colour and max(colour) <= FLAT_BLACK:
        return None
    return pick(lib, cat, colour, _keyword(material, cat), material, bool(colour))


TYPICAL = {"grass": (0.25, 0.33, 0.15), "snow": (0.85, 0.87, 0.9)}    # a layer's colour when nothing measured it
TYPICAL_GROUND = (0.45, 0.42, 0.36)


def choose_layers(material, colour=None, textures=None, colour2=None):
    """The two library entries a blend texture mixes (first at vertex alpha 0), or []. The first layer is
    the set nearest `colour`, which comes from the base texture alone (bright desert sand took a dark wet beach set
    when every layer used the typical colour), the second the one nearest `colour2`, its category's typical
    colour when it was not measured. `textures` is the material's base and second texture (`layers`)."""
    lib = library()
    if lib is None:
        return []
    low = " ".join([str(material or "").lower()] + [str(t or "").lower() for t in textures or ()])
    lib = {k: e for k, e in lib.items() if all(any(w in low for w in MADE[t]) for t in e["toks"] if t in MADE)} or lib
    named = layers(material, textures)

    def draw(pair):
        return [pick(lib, c, measured or TYPICAL.get(c, TYPICAL_GROUND), w, material, bool(measured))
                for (c, w), measured in zip(pair, (colour, colour2))]
    out = draw(named)
    if len(named) == 2 and colour and not (textures and any(_terrain(str(t).lower().rsplit("/", 1)[-1]) for t in textures)):
        # nothing names the base texture: its colour still tells rock from snow
        other = draw(named[::-1])
        if _off(out[0], colour) > FAR and _off(other[0], colour) < _off(out[0], colour) / 2:
            return other
    if textures and colour and len(out) == 2 and _off(out[0], colour) > FAR:
        # the source textures' names mislead (TF2's `nature/grass_01` is orange dirt): the material's own name wins
        plain = choose_layers(material, colour, None, colour2)
        if len(plain) == 2 and _off(plain[0], colour) < _off(out[0], colour) / 2:
            return plain
    return out


def cmd(args):
    roots = args.root or [os.path.dirname(os.path.dirname(HERE))]
    n, k = build(roots, args.library, args.out or OUT_DIR)
    print("pbrmap: %d source textures -> %d library sets, tier at %s" % (n, k, args.out or OUT_DIR))
    return 0
