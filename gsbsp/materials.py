"""Surface properties: what a material is made of, from its own record, not from its name.

A packed `.vmt` says whether a surface is translucent, alpha-tested, additive or two-sided; its base
texture's alpha says how much of it is there. The original art is never shipped, so `kind` turns
those facts into one of the runtime's generated see-through looks (`GSMapBspMesh.GLASS_LOOKS`),
and a surface the converter would otherwise draw as an opaque slab is no longer one. A
`materials.tsv` row (texture glob or generic id, then `kind` and `flags`) overrides the derivation;
`kind` `opaque` keeps a surface solid-looking on purpose.
"""

import fnmatch
import os
import re

from . import reader, vpk, vtf

WATER_HUE = 0.05      # the least spread between channels for a water texture's average to be a colour, not grey
SURF_TRANS = 0x10
SIDE = 64           # a base texture is read at this size: enough for the share of it that is there
OPAQUE_SHARE = 0.9  # a card at least this solid is drawn solid; its holes are not worth a pattern
FOLIAGE = re.compile(r"LEAF|LEAVES|BUSH|TREE|GRASS|IVY|VINE|PLANT|FLOWER|WEED|FERN|FOLIAGE|SHRUB|BRANCH|HEDGE|MOSS|REED")
WIRE = re.compile(r"FENCE|WIRE|CHAIN|CAGE|MESH")
BARS = re.compile(r"BAR|RAIL|GATE|REBAR")
GRATE = re.compile(r"GRATE|GRILL|VENT|TRUSS|SCAFFOLD|LATTICE|STAIR")
FRAME = re.compile(r"WINDOW|FRAME")     # cut out, bars with panes missing; only flagged see-through, it may be glass
KINDS = ("opaque", "glass", "glass_frosted", "fence", "grate", "bars", "ladder", "foliage_card", "shield", "glow")


def _flag(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def vmt_record(pak, name):
    """The merged keys of a packed material (a patch's own keys over what it includes), or None."""
    keys = {}
    path = reader.clean_material(name).lower().replace("\\", "/")
    for _ in range(4):
        raw = pak.get("materials/%s.vmt" % path)
        if raw is None:
            return keys or None
        k = vtf.vmt_keys(raw.decode("latin-1"))
        for key, v in k.items():
            keys.setdefault(key, v)
        inc = k.get("include")
        if not inc:
            return keys
        inc = inc.replace("\\", "/").lower()
        path = inc[len("materials/"):-4] if inc.startswith("materials/") and inc.endswith(".vmt") else inc
    return keys


def leafy(colour):
    """Whether an average colour is a plant's: green the strongest channel, well clear of blue."""
    return bool(colour) and colour[1] >= colour[0] and colour[1] > colour[2] * 1.1


def _card_by_name(up):
    """The cut-out look a material's name asks for, or None."""
    if GRATE.search(up):
        return "grate"
    if WIRE.search(up):
        return "fence"
    if FOLIAGE.search(up):
        return "foliage_card"
    if BARS.search(up):
        return "bars"
    return None


_STOCK = {}


def stock_game():
    """The installed base games' archives (`GS_BASEGAME`, else `vpk.DEFAULT_ROOT`), opened once; empty when none are there."""
    root = os.environ.get("GS_BASEGAME") or vpk.DEFAULT_ROOT
    if root not in _STOCK:
        _STOCK[root] = vpk.BaseGame(root)
    return _STOCK[root]


class Resolver:
    """Surface properties of a map's materials, one lookup per name. `pak` is the map's packed files
    (`reader.Bsp.read_pak`); `rows` an object whose `get(name, generic)` is a `materials.tsv` row or None."""

    def __init__(self, pak=None, rows=None, stock=None):
        self.pak, self.rows, self._cache = pak or {}, rows, {}
        self.stock = stock

    def surfaceprop(self, name):
        """The material record's `$surfaceprop` (the map's own file first, else the base game's), or None."""
        k = vmt_record(self.pak, name)
        if k is None:
            stock = stock_game() if self.stock is None else self.stock
            k = stock.material(name)[0] if stock else None
        return k.get("$surfaceprop") if k else None

    def _texture(self, keys, data=None, solid=False):
        base = vtf.base_texture("\"$basetexture\" \"%s\"" % keys.get("$basetexture", "")) if keys.get("$basetexture") else None
        if data is None and base:
            data = self.pak.get("materials/%s.vtf" % base)
        if data is None:
            return None
        try:
            w, h, px = vtf.read(data, SIDE)
        except Exception:
            return None
        n = len(px) or 1
        return {"share": sum(1 for c in px if c[3] >= 128) / n, "mean": sum(c[3] for c in px) / n / 255.0,
                "mid": sum(1 for c in px if 32 < c[3] < 224) / n,
                "colour": vtf.average([c[:3] + (255,) for c in px] if solid else px),
                "uniform": solid and vtf.uniform(px)}

    def properties(self, name, flags=0):
        """{translucent, alpha_test, additive, two_sided, selfillum, source, share?, mean?, colour?}."""
        key = (name, flags & SURF_TRANS)
        if key in self._cache:
            return self._cache[key]
        k, data = vmt_record(self.pak, name), None
        card = _card_by_name(name.upper())
        # a stock material the map only names: its own record says how it is see-through, else it drew as a slab.
        # A cut-out brush face carries no SURF_TRANS, so a grate, truss or fence name is looked up without the flag
        if k is None and (card or flags & SURF_TRANS):
            stock = stock_game() if self.stock is None else self.stock
            theirs, pixels = stock.material(name) if stock else (None, None)
            marks = ("$alphatest",) if card else ("$translucent", "$additive", "$alphatest", "$mod2x")
            if theirs and any(_flag(theirs.get(x, "0")) for x in marks):
                k, data = theirs, pixels
        unflagged = False
        if k is None and not (card or flags & SURF_TRANS):
            # an additive sheet (a laser beam, a portal) carries no SURF_TRANS either: it drew as a plaster wall
            stock = stock_game() if self.stock is None else self.stock
            theirs, pixels = stock.material(name) if stock else (None, None)
            if theirs and _flag(theirs.get("$additive", "0")):
                k, data, unflagged = theirs, pixels, True
        p = {"translucent": bool(flags & SURF_TRANS), "alpha_test": False, "additive": False, "two_sided": False,
             "selfillum": False, "source": "flags" if flags & SURF_TRANS else "none"}
        if k is not None:
            p.update(translucent=_flag(k.get("$translucent", "0")) or p["translucent"], alpha_test=_flag(k.get("$alphatest", "0")),
                     additive=_flag(k.get("$additive", "0")) or _flag(k.get("$mod2x", "0")), two_sided=_flag(k.get("$nocull", "0")),
                     selfillum=_flag(k.get("$selfillum", "0")), source="vmt")
            try:
                a = float(k.get("$alpha", "1"))
            except ValueError:
                a = 1.0
            if a < 1.0:
                p["alpha"] = a
            if p["translucent"] or p["alpha_test"] or p["additive"]:
                t = self._texture(k, data)
                if t:
                    p.update(t)
        if unflagged:
            p["unflagged"] = True
        self._cache[key] = p
        return p

    def sky_card(self, name):
        """True for a see-through material that must not be drawn in the 3D skybox: a mountain or cloud card is shaped
        by its own alpha, which no stand-in can have, so it drew as a slab across the sky."""
        k, data = vmt_record(self.pak, name), None
        if k is None:
            stock = stock_game() if self.stock is None else self.stock
            k, data = stock.material(name) if stock else (None, None)
        if not k:
            return False
        if _flag(k.get("$additive", "0")) or k.get("$cloudalphatexture"):
            return True  # the Cloud shader always blends and carries no flag saying so
        if not _flag(k.get("$translucent", "0")):
            return False
        t = self._texture(k, data)
        return t is None or t["mean"] < OPAQUE_SHARE

    def average(self, name):
        """The average sRGB colour of a material's own base texture (the map's packed one, else the stock one), or None
        when neither has it or the material multiplies it by a `$color`, which the pixels alone do not show."""
        key = ("average", name)
        if key not in self._cache:
            packed = vmt_record(self.pak, name) or {}
            stock = stock_game() if self.stock is None else self.stock
            theirs, data = stock.material(name) if stock else (None, None)
            keys = dict(theirs or {}, **packed)
            t = None
            if "$color" not in keys and "$color2" not in keys:
                # in an opaque material the alpha is a shine mask, not coverage: every pixel counts
                solid = not any(_flag(keys.get(k, "0")) for k in ("$translucent", "$alphatest", "$additive"))
                t = self._texture(packed, solid=solid)
                if t is None and packed.get("$basetexture"):       # a packed material over a stock texture
                    base = vtf.base_texture('"$basetexture" "%s"' % packed["$basetexture"])
                    data = stock.get("materials/%s.vtf" % base) if stock else None
                if t is None and data is not None:
                    t = self._texture(keys, data, solid)
            self._cache[("uniform", name)] = bool(t and t.get("uniform"))
            self._cache[key] = [round(c, 4) for c in t["colour"][:3]] if t and t.get("colour") else None
        return self._cache[key]

    def uniform(self, name):
        """True when the opaque texture `average` measured is one flat colour."""
        self.average(name)
        return self._cache.get(("uniform", name), False)

    def layers(self, name):
        """What a blend material mixes: `{"names": [base texture, second texture], "colour2": the second's average}`,
        each only when known; {} for a material without a `$basetexture2`. The base is the one at vertex alpha 0.
        A `materials.tsv` row's `blend` names both for a material no archive has (a map that ships them loose)."""
        stock = stock_game() if self.stock is None else self.stock
        keys = dict((stock.material(name)[0] if stock else None) or {}, **(vmt_record(self.pak, name) or {}))
        row = self.row(name, None)
        if not keys.get("$basetexture2") and row and row.get("blend"):
            keys = dict(zip(("$basetexture", "$basetexture2"), row["blend"]))
        second = keys.get("$basetexture2")
        if not second:
            return {}
        out = {"names": [vtf.base_texture('"$basetexture" "%s"' % t) or "" for t in (keys.get("$basetexture", ""), second)]}
        data = self.pak.get("materials/%s.vtf" % out["names"][1])
        if data is None and stock:
            data = stock.get("materials/%s.vtf" % out["names"][1])
        t = self._texture({}, data, solid=True) if data is not None else None
        if t and t.get("colour"):
            out["colour2"] = [round(c, 4) for c in t["colour"][:3]]
        return out

    def water_colour(self, name):
        """A water material's own colour, sRGB 0-1: its `$fogcolor` (packed keys over the stock ones), else the average
        of its `$basetexture` when that has a hue (a painted water sheet; grey or a normal map says nothing). None
        without either: the game draws its default water. A `materials.tsv` row's `water` wins: some maps ship their
        materials loose beside the map, where neither archive has them."""
        row = self.row(name, "water")
        if row and row.get("water"):
            return [round(c, 4) for c in row["water"][:3]]
        stock = stock_game() if self.stock is None else self.stock
        theirs = stock.material(name)[0] if stock else None
        keys = dict(theirs or {}, **(vmt_record(self.pak, name) or {}))
        text = keys.get("$fogcolor", "").strip()
        try:
            v = [float(x) for x in text.strip("{}[] ").split()]
        except ValueError:
            v = []
        if len(v) != 3:
            own = self.average(name) if keys.get("$basetexture") else None
            normal = own and own[2] > 0.9 and max(abs(own[0] - 0.5), abs(own[1] - 0.5)) < 0.1
            return own if own and not normal and max(own) - min(own) >= WATER_HUE else None
        scale = 255.0 if text.startswith("{") else 1.0
        return [round(min(max(c / scale, 0.0), 1.0), 4) for c in v]

    def is_opaque(self, name):
        """True when the packed material record exists and has no alpha: nothing about it is see-through."""
        p = self.properties(name)
        return p["source"] == "vmt" and not (p["translucent"] or p["alpha_test"] or p["additive"])

    def row(self, name, generic):
        return self.rows.get(name, generic) if self.rows is not None else None

    def kind(self, name, generic, props):
        """(glass kind or None, why). The row's `kind` first, then what the properties say."""
        row = self.row(name, generic)
        if row and row.get("kind"):
            return (None if row["kind"] == "opaque" else row["kind"]), "row"
        if props["additive"]:
            return "glow", "additive"
        share, mean = props.get("share"), props.get("mean")
        if "alpha" in props and mean is not None:
            mean *= props["alpha"]
        elif "alpha" in props:
            mean = props["alpha"]
        up = name.upper()
        # translucent used as a cut-out (alpha almost all 0 or 255) is a card; smooth alpha is glass
        cut = props["translucent"] and share is not None and (share < 0.5 or props.get("mid", 1.0) < 0.25)
        card = props["alpha_test"] or cut
        if card:
            if share is not None and share >= OPAQUE_SHARE:
                return None, "solid"
            return (_card_by_name(up) or ("grate" if FRAME.search(up) else "foliage_card")), "alpha_test"
        if props["translucent"]:
            if mean is not None and mean >= OPAQUE_SHARE:
                return None, "solid"
            if mean is None and props["source"] == "flags":
                hint = _card_by_name(up)
                return (hint, "name") if hint else (None, "unknown")
            return "glass", "translucent"
        return None, "plain"


def tint(props):
    """The look's multiplier from the base texture's colour: its hue, kept bright enough not to blacken the look."""
    c = props.get("colour")
    if not c:
        return None
    m = max(c) or 1.0
    return [round(max(v / m, 0.35), 3) for v in c]


# The colour gs-map draws each see-through look in before the record's tint multiplies it (GLASS_LOOKS,
# gs_map/bsp/mesh_parts/mesh_glass.gd). Foliage draws its own leaf colours and glow adds, so neither is listed.
LOOK_COLOUR = {"glass": (0.72, 0.86, 0.92), "glass_frosted": (0.85, 0.9, 0.93), "fence": (0.62, 0.64, 0.66),
               "grate": (0.38, 0.39, 0.4), "bars": (0.22, 0.22, 0.24), "ladder": (0.5, 0.42, 0.3)}


def look_tint(kind, colour):
    """The tint that makes gs-map draw the look of `kind` in `colour`, the original texture's average. A colour
    brighter than the look keeps its hue as bright as a 0..1 tint allows. None for another kind or no colour."""
    base = LOOK_COLOUR.get(kind)
    if base is None or not colour or max(colour[:3]) <= 0.02:    # an unmeasured black says nothing
        return None
    t = [c / b for c, b in zip(colour, base)]
    top = max(1.0, max(t))
    return [round(v / top, 3) for v in t]


SEE_THROUGH = re.compile(r"CHAINLINK|CHAIN_?LINK|FENCE|WIRE|CAGE|GRATE|GRATING|GRILL|VENT|LATTICE|JAIL|CATWALK")
SOLID_FENCE = re.compile(r"WOOD|BOARD|PLANK|PICKET|BRICK|CONCRETE|STONE")


def hull_kind(names, contents, opaque=None):
    """The collision kind of one solid brush: `sky` / `clip` (tools-only or player-clip-only) / `glass`
    (CONTENTS_WINDOW) / `fence` (see_through_material) / `solid`. One rule for the drawn mesh's hull
    records and for a game adapter that writes its own hull blob, so the two cannot disagree."""
    if all(n.startswith("TOOLS/") for n in names):
        return "sky" if any("SKYBOX" in n for n in names) else "clip"
    if contents & reader.CONTENTS_PLAYERCLIP and not contents & reader.CONTENTS_SOLID:
        return "clip"
    if contents & reader.CONTENTS_WINDOW:
        return "glass"
    if see_through_material(names, contents, reader.CONTENTS_GRATE, opaque):
        return "fence"
    return "solid"


def see_through_material(names, contents, grate_bit=0x8, opaque=None):
    """`fence` for a brush bullets pass and bodies do not, else None. CONTENTS_GRATE says so on its
    own; otherwise every drawn side must be a fence-like texture (strict: no STAIR/BAR/MESH, which
    name solid things), so one grate face on a wall never turns the wall into a fence. `opaque(name)`
    says a packed material has no alpha at all: a plank fence called "fence" is a wall, not a fence."""
    if contents & grate_bit:
        return "fence"
    drawn = [n for n in names if not n.startswith("TOOLS/")]
    if drawn and all(SEE_THROUGH.search(n) and not SOLID_FENCE.search(n)
                                  and not (opaque and opaque(n)) for n in drawn):
        return "fence"
    return None
