"""Free stand-ins for the models and sounds of a map: Kenney's CC0 packs, matched by name.

A map's own models and sounds are the author's and are never shipped. `free_models.tsv` maps a
model path to a glb in `addons/gs_map/props/`, `free_sounds.tsv` a sound name to an ogg in
`addons/gs_map/sounds/` or to a Gamespice audio stock bed. Both are regex tables, first match wins,
with source, URL, author and licence per row so `licence.check` can refuse anything not free.
What matches nothing stays a `placeholder_box` / silent: a wrong chair is better than a box,
a wrong voice is not better than silence.
"""

import math
import os
import re

from . import models as _models
from . import propfit as _propfit
from . import props as _props
from . import entities as _ent
from . import movers as _movers
from . import reader

HERE = os.path.dirname(os.path.abspath(__file__))
COLUMNS = ("stand_in", "source", "url", "author", "licence")

# A model of the 3D skybox (a distant city, forest or refinery) is drawn by the sky, never placed.
# Only a `skybox` or `sky` directory segment (or a skybox-named file): props/sky_scraper and de_sky_sign are props.
SKYBOX = re.compile(r"skybox(?![a-z])|(^|/)sky/|(^|/)3dsky|cloudperimeter")

# Not a prop at all, or a trim too small or flat to be worth a stand-in: light volumes, characters and corpses, cables,
# vents, wall buttons, pictures, hanging growth, distant buildings, the sheets of a fractured water surface, flat ground decals
# drawn as a model, laser beams and path markers. Left out on purpose, so it is not counted as unplaced.
DETAIL = re.compile(
    r"(^|/)(effects|extras|humans|characters|zombie|combine_turrets|cranes)/|vol_light|headcrab|ichthyosaur|(^|/)(stalker|gman|buggy)(\.mdl)?$"
    r"|props_buildings/|destroyed_cityblock|project_building|trainstation/(train00|traintrack|trackmarkers)"
    r"|vent_|(^|[/_])vent\d|wall_vent|grill|wire|cable|conduit|conducter|conduct|spool|button|knob|doorhandle|(^|[/_])handle|hinge|lever|keypad|tpswitch|tpplug|prison_bracket|sprinkler"
    r"|wormhole|offpainting|offinsp|offcert|offcork|gm_painting|(^|/)frame\d|billboard|noparking|nostopssign|clouds|meter(\.mdl)?$"
    r"|icicle|stalactite|moss_|vine|fan_ceiling|roof_dish|antenna|gutter|cleat|dock\d*_pole|pulley|dock_broken|canal_cap|truss"
    r"|(^|/)(player|knight\d|stegosaurus|deinonychus|parrot|tyrant|combine_soldier|rodwy|madebycn/(stryge|artemis)|esther/)|jellyfish|rytirnormal|securityguard|kuctuk"
    r"|wolfhead|(wind|sun)crest|armour|(^|/)(gold|wood(en)?)?shield|herb(\.mdl)?$|(^|/)(modisc|crank|herbicide|g_10|bone_\d+)|g-logo|zombie|statue"
    r"|teleportplatform|satellite|canalmap|lowpoly_|windmill_blade|(^|/)fan\d*(off)?(\.mdl)?$|dock_bumper|pi_arch|pi_orrery|ventilation|cluser|cluster\d|overhaing|stripebox|utilityconn|skylight|shadertest|safetyarm|citadel|combine_(lock|wall|inner)|wallcrushed|combineinner"
    r"|(^|/)deadbodies/|dead_body|dead_(fe)?male_|bodybag|_gore(\.mdl)?$|underwater/c_expos_water_fracture|ground_details\d|train_cursor|lasermachine_laser|banklasers"
    r"|picture_frame|ceiling_fan|(^|/)fan(off)?(\\.mdl)?$|teleplatform|info_speech|snowman_arm|(^|/)donut(\.mdl)?$|extras/")


# Models DETAIL's patterns catch by accident (a spool "wire", a call "button", a "cluster" of pipes or rocks) that read as props
# and have an own CC0 model (tools/models/industrial.py; the door keypad, wall bracket and wall pipe run since 2026-11-17 in
# tools/models/detail_fixtures.py; the FC door knobs and handles, office pictures, ceiling diffusers, rebar, wall pillar, push
# buttons, beam stacks, rooftop plant, sprinklers, dock poles, handrail and flue clusters, statues, keypads and the teleporter
# switch since the 2026-11-17 third batch, tools/models/fc_details.py or existing CC0 models; the cranes, power lines, cable and
# pipe runs, fans, pulleys, floor turret, plug holder, ruined wall, billboard and kitchen hood since the 2026-11-17 final pass,
# tools/models/fc_final.py or existing CC0 models).
DETAIL_KEEP = re.compile(r"(^|/)(train00\d|(de_train_)?securityguard|watertower_\w+|speakercluster\w+|roof_dish\w+|gutter_drain\w+|dock_broken\w+|spoolwire|freightelevatorbutton\d*|rockcliff_cluster\w*|(furniture)?pipecluster\w*|combine_wire\d+|wall_wires\d|antenna\w*|du_antenna\w*|m33_antenna\w*|truss02[d-g]|de_train_truss02d|vent_(large|medium)_grill\w*|vent_medium_straight\w*|vent_cluster\d+|roof_vent\d+|wall_vent|vent001|lights_industrialcluster\w*|trashcluster\d+\w*|ceilingtruss_\w+|truss02h|keypad|prison_bracket\d+\w*|interiorpipecluster\w*|doorknobb?|de_train_doorhandle_\d+|nooze/handle|airduct_hvac_\w+|rebar_cluster\w+|jellyfish\d*|combineinnerwall\d+\w*|firetrap_button\w*|ibeam\d+a_cluster\d+|offpainting[a-z]|offcorkboard[a-z]|offcertificate[a-z]|offinsp[a-z]|frame001a|gm_painting|ventilationduct\d+|rooftopcluser\d+a|prison_sprinkler\d+[ab]|dock03_pole\w+|handrailcluster\w+|chimneypipe_cluster\w+|statue_horse|gate_statue|angel_statue_\d+|keypad_door_control_\w+|tpswitch|elevator_buttons|crane_frame\w*|crane_body_lod|powerwires|prodcables\d+|wirepipe|de_inferno/ceiling_fan(_blade)?|de_prodigy/fanoff|pulleywheels_small\d+|floor_turret|tpplugholder_single|collapsedbuilding\d+awall|cs_assault/billboard|kitchen_vent\d+)(\.mdl)?$")


# No-omission mode (`bsp.py regen --no-omit`, off by default): every placed model is mapped and placed, none is left out
# as detail or sky dressing, and a model of the 3D sky room is moved out and scaled up with the room's faces instead of
# dropped. For a map whose every asset must be accounted for (owner 2026-11-16: gm_fork's free variant maps all 241 models).
NO_OMIT = False


def set_no_omit(on=True):
    global NO_OMIT
    NO_OMIT = bool(on)


DROPPED_PATH = os.path.join(HERE, "..", "rules", "models", "dropped.tsv")
_DROPPED = None


def dropped_rows(path=None):
    """The reviewed drop table (rules/models/dropped.tsv): [(regex, kind, reason)]. A row without a reason is an error."""
    global _DROPPED
    if path is None and _DROPPED is not None:
        return _DROPPED
    rows = []
    with open(path or DROPPED_PATH, encoding="utf-8") as f:
        for n, line in enumerate(f.read().splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            c = line.split("\t")
            if len(c) != 3 or not c[2].strip():
                raise ValueError("%s:%d: want regex, kind, reason" % (path or DROPPED_PATH, n))
            rows.append((re.compile(c[0]), c[1], c[2]))
    if path is None:
        _DROPPED = rows
    return rows


def dropped(model):
    """The drop-table row (kind, reason) of a model left out after review, or None. Never set in no-omission mode."""
    if NO_OMIT:
        return None
    m = str(model or "").lower().replace("\\", "/")
    for rx, kind, reason in dropped_rows():
        if rx.search(m):
            return kind, reason
    return None


def is_detail(model):
    """True for a model left out on purpose (see DETAIL, bar DETAIL_KEEP, and the reviewed `dropped` table); `is_skybox`
    models are a separate, silent case. Never true in no-omission mode."""
    if NO_OMIT:
        return False
    m = str(model or "").lower().replace("\\", "/")
    if is_skybox(m):
        return False
    return dropped(m) is not None or (bool(DETAIL.search(m)) and not DETAIL_KEEP.search(m))


def is_skybox(model):
    """True for a model that only dresses the sky; it is skipped silently, not reported unmapped. Never true in
    no-omission mode."""
    if NO_OMIT:
        return False
    return bool(SKYBOX.search(str(model or "").lower().replace("\\", "/")))


def _load(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f.read().splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            c = line.split("\t")
            if len(c) != 6:
                raise ValueError("%s:%d: want 6 columns, got %d" % (path, n, len(c)))
            rows.append((re.compile(c[0]), dict(zip(COLUMNS, c[1:]))))
    return rows


class Table:
    """An ordered regex table; `get(name)` is the first matching row (a dict) or None."""

    def __init__(self, path):
        self.rows = _load(path)

    def get(self, name):
        n = str(name or "").lower().replace("\\", "/")
        for rx, row in self.rows:
            if rx.search(n):
                return row
        return None


def models(path=os.path.join(HERE, "free_models.tsv")):
    return Table(path)


class Sizes:
    """An ordered regex table to metres (`free_model_sizes.tsv`); `get(name)` is the first match or None."""

    def __init__(self, path=os.path.join(HERE, "free_model_sizes.tsv")):
        self.rows = []
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f.read().splitlines(), 1):
                if line.strip() and not line.startswith("#"):
                    c = line.split("\t")
                    if len(c) != 2:
                        raise ValueError("%s:%d: want 2 columns, got %d" % (path, n, len(c)))
                    self.rows.append((re.compile(c[0]), float(c[1])))

    def get(self, name):
        n = _props.norm_model(name).replace("models/", "", 1)
        for rx, m in self.rows:
            if rx.search(n):
                return m
        return None


SHAPE_LIMIT = 0.4   # normalised shape_distance a stand-in may be from a packed model (a stricter bar than a name)
SHAPE_MIN_SIDE, SHAPE_MAX_SIDE = 0.08, 3.5   # metres: a packed model outside is a decal or a building, not a prop


class ShapeCatalogue:
    """The generic stand-ins (`free_model_dims.tsv`) a packed model can be matched to by its measured shape."""

    def __init__(self, path=os.path.join(HERE, "free_model_dims.tsv")):
        self.dims = {}
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f.read().splitlines(), 1):
                if line.strip() and not line.startswith("#"):
                    c = line.split("\t")
                    if len(c) != 4:
                        raise ValueError("%s:%d: want 4 columns, got %d" % (path, n, len(c)))
                    self.dims[c[0]] = [float(v) for v in c[1:]]
        self.rows = {}
        for _rx, row in models().rows:
            self.rows.setdefault(row["stand_in"], row)

    def match(self, size):
        """(stand-in id, quarter_turns) nearest the measured `size` (x, y, z metres, Godot axes), or None. The
        glb's front is +z and the viewer turns it 90 degrees onto the source's +x, so glb x/z are
        compared with size z/x; quarter_turns is 1 when the other pairing (glb x with size x) fits better."""
        longest = max(size)
        if not SHAPE_MIN_SIDE <= longest <= SHAPE_MAX_SIDE:
            return None
        if size[1] < 0.3 * longest and longest > 0.8:
            return None   # a truss, a rug or a slab: a block stood in for it would be a wall
        s = [v / longest for v in size]
        best = None
        for cid in sorted(self.dims):
            d = self.dims[cid]
            k = max(d)
            n = [v / k for v in d]
            for turns, o in ((0, (n[2], n[1], n[0])), (1, tuple(n))):
                dist = _models.shape_distance_exact(s, o)
                if best is None or dist < best[0] - 1e-9:
                    best = (dist, cid, turns)
        return (best[1], best[2]) if best and best[0] <= SHAPE_LIMIT else None


PICKS_ON = False     # regen turns the library picks on; other callers keep the name and shape tables only
PICKS = os.path.join(os.path.dirname(HERE), "rules", "models", "picks.tsv")


def picks(path=None):
    """{model path: pick} from `bsp.py modelmap`: library id, longest side in metres, quarter turns, the original's centre and base."""
    path = path or PICKS
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line and not line.startswith("#"):
                c = line.split("\t")
                out[c[0]] = {"stand_in": "lib/" + c[1], "size": float(c[2]), "turns": int(c[3]), "centre": [float(c[4]), 0.0, float(c[5])],
                             "base": float(c[6]), "row": {"stand_in": "lib/" + c[1], "source": c[7], "url": c[8], "author": c[9],
                                                         "licence": c[10], "file": c[11]}}
    return out


def ruled(table, name):
    """The row a tier above the shared tables (a map, a game, an addon) has for a model, or None: `table` may be plain."""
    over = getattr(table, "over", None)
    return over(name) if over else None


def _library_row(row):
    """A rule row naming a library model without the `lib/` in front, as the `lib/` row it means. The runtime has no prop of
    that name, so the row drew the name table's shape instead of the model it asked for. A gs-map prop's name stays."""
    ident, plus, turn = row["stand_in"].partition("+")
    if not ident or ident.startswith("lib/") or standin_dims(ident) is not None or standin_dims("lib/" + ident) is None:
        return row
    return dict(row, stand_in="lib/" + ident + plus + turn)


def _ruled_pick(model, row, measured, _cache={}):
    """A picks.tsv-shaped entry for a `lib/<id>` stand-in a map, game or addon rule names, sized and turned to the
    original's measure like any pick. An id the library lacks raises: a pin that silently draws something else is worse."""
    from . import modelmap as _mm
    root = _mm.library_root()
    if root not in _cache:
        _cache[root] = {m["id"]: m for m in _mm.manifest(root)}
    # `lib/<id>+N`: N more quarter turns than the fit found, for a model it left facing the wrong way
    ident, _, extra = row["stand_in"].partition("+")
    m = _cache[root].get(ident[len("lib/"):])
    if m is None:
        raise ValueError("model rule for %s: no library model %s in %s" % (model, row["stand_in"], root))
    size, turns, centre, base = max(m["dims"]), 0, [0.0, 0.0, 0.0], 0.0
    if measured and max(measured["size"]) > 0.0:
        k, turns = _mm.distance(measured["size"], m["dims"])[1:]
        size, centre = k * max(m["dims"]), measured["centre"]
        base = centre[1] - measured["size"][1] / 2.0
    credit = {k: m[k] or row.get(k, "") for k in ("source", "url", "author", "licence")}
    turns = (turns + int(extra or 0)) % 4
    return {"stand_in": ident, "size": round(size, 4), "turns": turns, "centre": list(centre), "base": base,
            "row": dict(credit, stand_in=ident, file=m["file"])}


def shape_matches(bsp, game_table=None, table=None, packed=None, catalogue=None, library=None):
    """{model path: {stand_in, turns, size, centre, row}} for every placed model neither the game's table nor the
    free name table knows and the map packs, matched by measured shape. The model itself is never copied."""
    from . import models as _m
    table = table or models()
    packed = packed if packed is not None else _m.measure(bsp)
    catalogue = catalogue or ShapeCatalogue()
    out = {}
    library = (picks() if PICKS_ON else {}) if library is None else library
    from . import kinds, modelmap as _mm
    combined = parts()
    for m in _m.placed(bsp):
        rec = packed.get(m)
        row = ruled(table, m.replace("models/", "", 1)) if game_table is None or game_table.get(m) is None else None
        if row:
            # what a map, a game or an addon says of a model beats every shared pick, part and shape match, and the shared
            # lists of sky dressing and small detail left out: the row names this very model
            row = _library_row(row)
            if row["stand_in"].startswith("lib/"):
                out[m] = _ruled_pick(m, row, rec or _listed_measure(m))
            continue
        if PICKS_ON and m not in library and not is_skybox(m) and (game_table is None or game_table.get(m) is None):
            # a weapon prop the ranking has not seen: the same category row picks it
            fixed = _mm.fixed_pick(m)
            if fixed:
                out[m] = fixed
                continue
        if m in combined and not is_skybox(m) and not is_detail(m) and (game_table is None or game_table.get(m) is None):
            out[m] = {"stand_in": "parts", "parts": combined[m], "row": None}
            continue
        # a sky model the name table draws anyway takes its library pick; one nothing draws stays out
        sky = is_skybox(m) and table.get(m.replace("models/", "", 1)) is None
        if m in library and not sky and not is_detail(m) and (game_table is None or game_table.get(m) is None):
            out[m] = (kinds.pick(m, rec or _listed_measure(m), kinds.REFITS) if PICKS_ON else None) or library[m]
            continue
        if is_skybox(m) or is_detail(m) or (game_table is not None and game_table.get(m) is not None):
            continue
        kind = kinds.pick(m, rec or _listed_measure(m)) if PICKS_ON else None
        if kind or rec is None:
            if kind:
                out[m] = kind
            continue
        if table.get(m.replace("models/", "", 1)) is not None:
            continue
        hit = catalogue.match(rec["size"])
        if hit is None and _box_ok(m, rec["size"]):
            out[m] = {"stand_in": "box", "box": True, "turns": 0, "size": round(max(rec["size"]), 3), "dims": rec["size"],
                      "centre": rec["centre"], "base": rec["min"][1], "row": None}
        elif hit:
            out[m] = {"stand_in": hit[0], "turns": hit[1], "size": round(max(rec["size"]), 3),
                      "centre": rec["centre"], "base": rec["min"][1], "row": catalogue.rows.get(hit[0])}
    return out


_PARTS = []


def parts():
    """{model: [(centre, size)]}: the combined models `bsp.py modelparts` split into one own block per piece."""
    if not _PARTS:
        from . import modelparts
        _PARTS.append(modelparts.load())
    return _PARTS[0]


def has_parts(model):
    """True when `model` ("models/x.mdl", or "x.mdl" as the rule tables name it) is measured piece by piece."""
    m = _props.norm_model(model)
    return (m if m.startswith("models/") else "models/" + m) in parts()


FALLBACK_MIN_SIDE, FALLBACK_MAX_SIDE, FALLBACK_MAX_HEIGHT = 0.1, 4.0, 2.2   # metres


def _box_ok(model, size):
    """True when a packed model no stand-in fits is still a thing worth a size-correct neutral block: a prop-sized
    solid, not a decal, a hung light, a lattice or trim (`DETAIL`, `BOX_NOT`)."""
    if NO_OMIT:
        return max(size) > 0.0
    if is_detail(model) or BOX_NOT.search(_props.norm_model(model)):
        return False
    lo = min(size)
    longest = max(size)
    if not FALLBACK_MIN_SIDE <= longest <= FALLBACK_MAX_SIDE or size[1] > FALLBACK_MAX_HEIGHT or lo < 0.03:
        return False
    mid = sorted(size)[1]
    return not (lo < 0.06 and mid > 0.6)   # a poster or a panel: a block would z-fight the wall it hangs on


def sounds(path=os.path.join(HERE, "free_sounds.tsv")):
    return Table(path)


class FreeProps(_props.PropTable):
    """A PropTable that answers with the free model table's stand-in id."""

    def __init__(self, table=None):
        super().__init__({})
        self.table = table or models()

    def get(self, model, default=None):
        name = _props.norm_model(model).replace("models/", "", 1)
        if is_detail(model) and not ruled(self.table, name):
            return default
        row = self.table.get(name)
        return row["stand_in"] if row else default


def placements(bsp, game_table=None, table=None, scale=0.01905, y0=0.0, sizes=None, shaped=None, packed=None, built=None):
    """[{stand_in, model, at, yaw, scale, size?}] (`size`: the metres its longest side is drawn at, for a
    small thing a furniture-sized stand-in would swamp) for every placed model the game's table does not
    know and the free table does; positions in metres and Godot axes like the rest of the manifest. `built`: the entity
    indices of the movers the game builds (None: all), the only ones a prop can follow (`movers.riders`)."""
    free = FreeProps(table)
    sizes = sizes or Sizes()
    packed = packed if packed is not None else _models_measure(bsp)
    fol, held = _movers.riders(bsp, built)
    freed = set(_movers.followers(bsp.entities)) - held
    # A door leaf that only its own animation opens is no prop of its own (nothing plays it): `door_leaves` hangs it on the door.
    leaves = _movers.animated_doors(bsp.entities, lambda i: _door_middle(bsp, i))
    # A prop riding a mover keeps no solid of its own (the mover's brush collides) and names the mover it follows.
    doc = {"entities": [{"classname": e.get("classname", ""), "keys": {**e, "solid": "0"} if i in freed else e}
                        for i, e in enumerate(bsp.entities) if i not in leaves], "static_props": bsp.static_props()}
    follows = {(_props.norm_model(bsp.entities[i].get("model")), _spot_key(reader.entity_vec(bsp.entities[i]))): j
               for i, j in fol.items()}
    FIT_STATS.clear()
    out = []
    for p in _props.placed_props(doc, free):
        if game_table is not None and game_table.get(p["model"]) is not None:
            continue
        o = p["origin"]
        rec = {"stand_in": p["id"], "model": p["model"],
               "at": [round(o[0] * scale, 4), round(o[2] * scale - y0, 4), round(-o[1] * scale, 4)],
               "yaw": round(p["yaw"], 2), "scale": round(float(p.get("scale") or 1.0), 3)}
        tilt = tilt_of(p.get("angles"))
        _source_marks(rec, tilt, p.get("skin"))
        if p.get("solid"):
            rec["solid"] = p["solid"]
            _collide(rec, packed.get(p["model"]), p["origin"], p["yaw"], p.get("scale"), scale, y0, tilt=tilt)
        if p["source"] == "entity" and (p["model"], _spot_key(o)) in follows:
            rec["follows"] = follows[(p["model"], _spot_key(o))]
        if not NO_OMIT and p["id"] == "rock" and packed.get(p["model"]) is None and UNMEASURED_DEBRIS.search(p["model"].lower()):
            continue
        size = sizes.get(p["model"])
        if size:
            rec["size"] = size
        else:
            _fit_natural(rec, packed.get(p["model"]), p.get("scale"))
        measured = packed.get(p["model"]) or _listed_measure(_props.norm_model(p["model"]))
        # The original's measured box seats the stand-in (its bottom on the original's, scaled to its sides): without
        # it the stand-in stands on the model origin at its own size, and a model whose origin is not its bottom floats.
        if "collide" not in rec:
            _collide(rec, measured, p["origin"], p["yaw"], p.get("scale"), scale, y0, key="bounds", tilt=tilt)
        rec = fit_prop(rec, measured, p["origin"], p["yaw"], p.get("scale"), scale, y0, tilt=tilt)
        out.append(rec)
    shaped = shape_matches(bsp, game_table, table, packed=packed) if shaped is None else shaped
    spots = _spots(doc)
    libm = {m for m, s in shaped.items() if s["stand_in"].startswith("lib/") or s.get("parts")}
    out = [r for r in out if _props.norm_model(r["model"]) not in libm]
    boxes = _support_boxes(spots, packed, game_table, scale, y0, libm)
    if boxes:
        gone = {(b["model"], tuple(b["origin"])) for b in boxes}
        out = [r for r in out if (r["model"], tuple(r["at"])) not in gone]
    if shaped:
        out += _shaped_placements(spots, shaped, scale, y0, {(b["model"], b["src"]) for b in boxes}, packed, follows)
    for b in boxes:
        if (b["model"], b["src"]) in follows:
            b["follows"] = follows[(b["model"], b["src"])]
    out += [{k: v for k, v in b.items() if k not in ("origin", "src")} for b in boxes]
    fill_doorways(bsp, out, scale, y0)
    return out + door_leaves(bsp, leaves, scale, y0)


LEAF_STAND_IN = "factory/door"
LEAF_WIDE = "lib/own_shutter_%dx%dx%d_8a8c8e"   # a generated roller shutter of the doorway's own size (cm), so nothing is stretched
LEAF_WIDE_FROM = 0.8   # width over height: a one-person door (0.5) pulled wider than this is no door any more
LEAF_ASKEW = 0.12      # metres: how thick a leaf is drawn when the door stands askew
LEAF_MIN_SIDE = 0.05   # metres: a thinner brush still gets a leaf that can be seen edge on


def _brush_model(bsp, i):
    """The brush model index of entity `i`, or None."""
    name = str(bsp.entities[i].get("model") or "")
    mi = int(name[1:]) if name[:1] == "*" and name[1:].isdigit() else 0
    return mi if 0 < mi < len(getattr(bsp, "models", ())) else None


def _door_middle(bsp, i):
    """The middle of a brush entity in map units; its entity origin when it has no brush model."""
    o, mi = reader.entity_vec(bsp.entities[i]), _brush_model(bsp, i)
    if mi is None:
        return o
    lo, hi = bsp.model_bounds(mi)
    return [o[k] + (lo[k] + hi[k]) / 2.0 for k in range(3)]


DOORWAY_INSET = 0.04   # metres: how far a door panel stays inside each face of its brush, which the wall round it shares
DOORWAY_GROWS = 1.25   # a prop this much smaller than its brush is a part of the door (one leaf, a sign), not its panel


def fill_doorways(bsp, records, scale, y0):
    """Moves and grows, in place, the box of each door prop that alone rides an unseen sliding brush door onto that
    brush. The brush fills the doorway and the prop is modelled a little smaller, off its middle; a stand-in at the prop's
    box left a gap beside it and lay in the wall's own face once the door was up (cp_lost). Never shrinks a side but the
    depth, which stays DOORWAY_INSET inside the brush; a brush thinner than the prop changes nothing. Returns how many."""
    riding = {}
    for rec in records:
        if "follows" in rec:
            riding.setdefault(rec["follows"], []).append(rec)
    n = 0
    for j, recs in riding.items():
        rec, e, mi = recs[0], bsp.entities[j], _brush_model(bsp, j)
        b = rec.get("bounds")
        if len(recs) > 1 or mi is None or e.get("classname") != "func_door" or not b or "tilt" in rec \
                or not _propfit.is_door(rec["model"]) or _brush_drawn(bsp, mi, e):
            continue
        lo, hi = bsp.model_bounds(mi)
        turn = (b.get("yaw", 0.0) + 45.0) % 180.0 - 45.0
        if min(abs(turn), abs(turn - 90.0)) > 1.0:
            continue
        side = [(hi[k] - lo[k]) * scale for k in ((0, 2, 1) if abs(turn) <= 1.0 else (1, 2, 0))]
        box, c = b["box"], _door_middle(bsp, j)
        mid = [c[0] * scale, c[2] * scale - y0, -c[1] * scale]
        thin = 0 if box[0] < box[2] else 2
        wide = 2 - thin
        if side[thin] < box[thin] or any(not 1.0 <= side[k] / box[k] <= DOORWAY_GROWS for k in (wide, 1)) \
                or any(abs(mid[k] - b["at"][k]) > max(side) * 0.25 for k in range(3)):
            continue
        new = [round(v, 3) for v in side]
        new[thin] = round(min(box[thin], side[thin] - 2.0 * DOORWAY_INSET), 3)
        if new[thin] <= 0.0:
            continue
        rec["at"] = [round(a + m - o, 4) for a, m, o in zip(rec["at"], mid, b["at"])]
        rec["bounds"] = {**b, "box": new, "at": [round(v, 4) for v in mid]}
        n += 1
    return n


def door_leaves(bsp, leaves, scale, y0):
    """One record per brush door whose visible leaf was an animated prop (`leaves`: movers.animated_doors): a door
    stand-in filling the door brush's own box, not solid, that `follows` the door. The brush of such a door is mostly an
    unseen one, so without the leaf a shut door is an invisible wall. A door whose brush is drawn needs none, and two
    props animated by one door (a leaf and its frame) make one leaf."""
    out, done = [], set()
    for i, j in sorted(leaves.items()):
        mi = _brush_model(bsp, j)
        if mi is None or j in done:
            continue
        done.add(j)
        if _brush_drawn(bsp, mi, bsp.entities[j]):
            continue
        lo, hi = bsp.model_bounds(mi)
        c = _door_middle(bsp, j)
        sx, sy, sz = ((hi[k] - lo[k]) * scale for k in (0, 2, 1))
        yaw = 0.0 if sx >= sz else 90.0
        wide, thin = max(sx, sz), max(min(sx, sz), LEAF_MIN_SIDE)
        own = reader.entity_vec(bsp.entities[i], "angles")[1] % 90.0
        measured = _listed_measure(_props.norm_model(bsp.entities[i].get("model")))
        if min(own, 90.0 - own) > 5.0 and measured:   # a door set askew: the upright box round its brush is no door
            yaw = round(reader.entity_vec(bsp.entities[i], "angles")[1], 2)
            wide, thin = max(measured["size"][0], measured["size"][2]), LEAF_ASKEW
            yaw += 0.0 if measured["size"][0] >= measured["size"][2] else 90.0
        mid = [round(c[0] * scale, 4), round(c[2] * scale - y0, 4), round(-c[1] * scale, 4)]
        wide_one = wide / sy >= LEAF_WIDE_FROM
        out.append({"stand_in": LEAF_WIDE % tuple(round(v * 100) for v in (wide, sy, thin)) if wide_one else LEAF_STAND_IN, "model": _props.norm_model(bsp.entities[i].get("model")), "leaf": True,
                    "at": [mid[0], round(mid[1] - sy / 2.0, 4), mid[2]], "yaw": yaw, "scale": 1.0,
                    "size": round(max(wide, sy), 3), "follows": j,
                    "bounds": {"box": [round(wide, 3), round(sy, 3), round(thin, 3)], "at": mid, "yaw": yaw}})
    return out


def _brush_drawn(bsp, mi, e):
    """Whether any face of entity `e`'s brush model `mi` is drawn (the entity is not hidden, the face no sky, nodraw or
    trigger surface nor an unseen tool texture)."""
    from . import mesh as _mesh
    if _mesh.hidden(e):
        return False
    for f in bsp.model_faces(mi):
        name, flags = bsp.face_material(f)[:2]
        if not flags & reader.SKIP_MASK and not _mesh.UNSEEN_TOOLS.match(reader.clean_material(name).upper()):
            return True
    return False


# Natural stand-ins are far smaller than what they stand in for (a 1.2 m tree for a 9 m one, a 1 m rock for a
# 15 m boulder), so a packed model's measured size is drawn: height for what grows upright (the glb's longest side
# is its height), the longest side for the rest.
NATURAL_UPRIGHT = frozenset({"tree", "plant", "pirate/palm"})
NATURAL_LOW = frozenset({"rock", "bush", "stump", "factory/window", "factory/door", "pirate/boat", "vehicles/sedan", "vehicles/van",
                         "vehicles/truck", "vehicles/garbage-truck"})   # also drawn at the packed model's longest side: openings and vehicles come in every size
# A stock debris model (not packed, so unmeasurable) is left out: a rock at its origin hangs in the air, small or
# sized, where the real chunk lay on or hung from something the converter does not know.
UNMEASURED_DEBRIS = re.compile(r"debris|rubble|cinderblock|concrete_chunk|concretepiece|brick|chunk|gib")
NATURAL_RANGE = (0.2, 40.0)   # metres: outside is a measuring accident (a tree-named sprite sheet), not a plant


def _fit_natural(rec, measured, modelscale):
    """Sets `size` on a natural stand-in `rec` from the packed model's measured size and puts it on the model's own
    base (some origins sit mid-trunk). Leaves it alone with no measure: a stock model cannot be measured."""
    sid = rec["stand_in"]
    if measured is None or sid not in NATURAL_UPRIGHT | NATURAL_LOW:
        return
    sx, sy, sz = measured["size"]
    size = sy if sid in NATURAL_UPRIGHT else max(sx, sy, sz)
    if not NATURAL_RANGE[0] <= size <= NATURAL_RANGE[1]:
        return
    rec["size"] = round(size, 3)
    base = measured["min"][1] * _props._num(modelscale, 1.0)
    if abs(base) > 0.05:
        rec["at"][1] = round(rec["at"][1] + base, 4)


# The prop fit pass. Whatever chose a stand-in and its `size` (the free table with no size, a `Sizes` row, the
# natural fit, a library pick), the drawn box is checked against the source model's measured box at convert time,
# with the runtime's own sum (gs-map mesh_props.gd `_place_prop`: native box x scale x size / native longest side):
# - drawn longest side outside [FIT_LOW, FIT_HIGH] x the source's: `size` is set to the source's longest side
#   (`rescaled`), so a 3.8 m fence is no longer a 1 m kit fence and a 0.8 m sky cluster no longer a 23 m tree;
# - then, a stand-in whose proportions still do not fit (sorted sides, one off by more than FIT_DISTORT times and
#   FIT_SLACK metres; a 12 x 2.4 x 0.08 m window drawn as a 12 x 8 x 4 m block) is replaced by a neutral block of
#   the source's measured box (`boxed`; the record keeps `model`, `solid` and says `misfit: <stand-in>`).
#   Only a panel or a small model is boxed; a large open one is fitted inside its box instead (see `fitted_in` below).
# Upright natural stand-ins (trees, plants) are sized by height on purpose and are only rescaled when FIT_OUTLIER
# times off. No measure (a stock model missing from model_dims.tsv), no check (`unmeasured`). The policy is
# $GS_PROP_FIT: `rescale` (the default), `off`, or `fail` (raise on the first misfit instead of fixing it);
# the thresholds are $GS_PROP_FIT_LOW, _HIGH, _DISTORT, _SLACK and _OUTLIER. Counts land in FIT_STATS and the
# coverage report's `prop_fit`.
FIT_LOW, FIT_HIGH, FIT_DISTORT, FIT_SLACK, FIT_OUTLIER = 0.8, 1.25, 2.5, 0.5, 10.0
FIT_MIN_SIDE = 0.05
FIT_PANEL, FIT_SMALL = 0.3, 2.0
FIT_STATS = {}
_STANDIN_DIMS = None    # gs-map props, from standin_dims.tsv
_LIBRARY_DIMS = {}      # library root -> {lib/<id>: sides}


def _fit_env(name, default):
    v = os.environ.get("GS_PROP_FIT_" + name)
    return float(v) if v not in (None, "") else default


def fit_policy():
    pol = os.environ.get("GS_PROP_FIT", "rescale") or "rescale"
    if pol not in ("rescale", "off", "fail"):
        raise ValueError("GS_PROP_FIT=%r: use rescale, off or fail" % pol)
    return pol


def standin_dims(ident):
    """The native (x, y, z) a stand-in id is drawn at before `size` and `scale`, or None: a gs-map prop from
    `standin_dims.tsv`, a `lib/<id>` from the model library's manifest."""
    global _STANDIN_DIMS
    if _STANDIN_DIMS is None:
        from . import propaudit
        _STANDIN_DIMS = dict(propaudit.load_standin_dims())
    if ident in _STANDIN_DIMS or not str(ident).startswith("lib/"):
        return _STANDIN_DIMS.get(ident)
    if str(ident).startswith("lib/own_shutter_"):    # made to measure, so in no manifest until it is written
        return _propfit.own_dims(ident)
    from . import modelmap
    root = modelmap.library_root()
    if root not in _LIBRARY_DIMS:    # by root: `GS_MODEL_LIBRARY` can change within one process
        try:
            _LIBRARY_DIMS[root] = {"lib/" + row["id"]: tuple(row["dims"]) for row in modelmap.manifest(root)}
        except (OSError, KeyError, ValueError):
            _LIBRARY_DIMS[root] = {}
    return _LIBRARY_DIMS[root].get(ident)


def _count(key):
    FIT_STATS[key] = FIT_STATS.get(key, 0) + 1


def fit_drawn(src, native, size):
    """(drawn sides, rescaled): a stand-in of `native` sides drawn with its longest side at `size` metres (None: native)
    for a source of `src` sides, after the fit pass's rescale (outside [FIT_LOW, FIT_HIGH], the source's longest side)."""
    def drawn(longest):
        f = longest / max(native) if longest else 1.0
        return [v * f for v in native]
    out = drawn(size)
    ratio = max(out) / max(src)
    if _fit_env("LOW", FIT_LOW) <= ratio <= _fit_env("HIGH", FIT_HIGH):
        return out, False
    return drawn(max(src)), True


def wrong_shape(src, out):
    """True when drawn sides `out` do not fit the source's `src` (sorted, one off by FIT_DISTORT times and FIT_SLACK
    metres): the fit pass then boxes a panel or a small model and fits a large one inside its box."""
    dist, slack = _fit_env("DISTORT", FIT_DISTORT), _fit_env("SLACK", FIT_SLACK)
    return any(a >= FIT_MIN_SIDE and b > 0 and max(a / b, b / a) > dist and abs(a - b) > slack
               for a, b in zip(sorted(src), sorted(out)))


def fits_shape(src, native, size):
    """True when the fit pass keeps a stand-in of `native` sides drawn at `size` (longest side, metres) for a source of
    `src` sides, rescaled or not: modelmap picks only what the convert will not box (no measure, no check)."""
    if not src or not native or max(native) <= 0.001 or max(src) < FIT_MIN_SIDE:
        return True
    return not wrong_shape(src, fit_drawn(src, native, size)[0])


def fit_prop(rec, measured, o, yaw, modelscale, scale, y0, tilt=None):
    """`rec` checked against the source's measure (see above): itself, rescaled, or a block in its place."""
    pol = fit_policy()
    if pol == "off" or "box" in rec:
        return rec
    native = standin_dims(rec.get("stand_in", ""))
    if not measured or not native or max(native) <= 0.001:
        _count("unmeasured")
        return rec
    k = _props._num(modelscale, 1.0)
    src = [v * k for v in measured["size"]]
    if max(src) < FIT_MIN_SIDE:
        _count("tiny")
        return rec

    def drawn(size):
        f = k * (size / max(native) if size else 1.0)
        return [v * f for v in native]

    lo, hi = _fit_env("LOW", FIT_LOW), _fit_env("HIGH", FIT_HIGH)
    outlier = _fit_env("OUTLIER", FIT_OUTLIER)
    out = drawn(rec.get("size"))
    ratio = max(out) / max(src)
    upright = rec.get("stand_in") in NATURAL_UPRIGHT or "tree" in rec.get("stand_in", "")
    off = (ratio >= outlier or ratio <= 1.0 / outlier) if upright else not lo <= ratio <= hi
    if off:
        if pol == "fail":
            raise ValueError("prop fit: %s as %s drawn %.2fx its measured size" % (rec.get("model"), rec.get("stand_in"), ratio))
        rec["size"] = round(max(measured["size"]), 3)
        out = drawn(rec["size"])
        _count("rescaled")
    if upright:
        _count("rescaled_upright" if off else "fits")
        return rec
    bad = wrong_shape(src, out)
    if not bad:
        if not off:
            _count("fits")
        return rec
    if pol == "fail":
        raise ValueError("prop fit: %s as %s is the wrong shape (%s m drawn for %s m)" % (rec.get("model"), rec.get("stand_in"),
                         [round(v, 2) for v in out], [round(v, 2) for v in src]))
    # A block of the source's box is faithful only for a panel (thinnest side under FIT_PANEL: a window, a sign, a
    # board) or a small model (longest side under FIT_SMALL). A large open model (a traffic light's pole and arm, a lamp
    # post, a pipe run, a shelf) fills a fraction of its box: a block of it is a 6 x 8 m slab across a street. That one
    # keeps its stand-in, uniformly scaled to fit inside the source's box (`fitted_in`, still labelled `misfit`).
    # $GS_PROP_MISFIT: `auto` (the default), `box` (always the block) or `fitin` (never the block).
    mode = os.environ.get("GS_PROP_MISFIT", "auto") or "auto"
    if mode not in ("auto", "box", "fitin"):
        raise ValueError("GS_PROP_MISFIT=%r: use auto, box or fitin" % mode)
    ssrc = sorted(src)
    blockish = ssrc[0] < _fit_env("PANEL", FIT_PANEL) or ssrc[-1] <= _fit_env("SMALL", FIT_SMALL)
    if mode == "fitin" or (mode == "auto" and not blockish):
        snat = sorted(native)
        f = min(ssrc[i] / (k * snat[i]) for i in range(3) if snat[i] > 0.001)   # drawn side i = k * f * native side i
        rec["size"] = round(f * max(native), 3)
        rec["misfit"] = rec.get("stand_in")
        _count("fitted_in")
        return rec
    tmp = {}
    _collide(tmp, measured, o, yaw, modelscale, scale, y0, key="bounds", tilt=tilt)
    box = _own_block(tmp["bounds"], _props.norm_model(rec.get("model") or ""), measured["size"])
    box["misfit"] = rec.get("stand_in")
    turn = tilt or (0.0, 0.0)
    if turn[0] or turn[1]:
        box["part_tilt"] = list(turn)
    for key in ("solid", "collide", "follows"):
        if key in rec:
            box[key] = rec[key]
    if "collide" in box:
        del box["bounds"]
    elif box.get("solid"):
        box["collide"] = box.pop("bounds")
    _count("boxed")
    return box


def _own_block(at_box, model, dims):
    """A {box, at, yaw} block (at: its middle) as a generated own box record, so it is textured: gs-map draws a bare
    `box` record flat grey."""
    sx, sy, sz = (max(round(v * 100), 2) for v in at_box["box"])
    # the id is in whole centimetres; the box keeps the measured size (a thin side rounded is off by several percent)
    box = {"box": [round(max(v, 0.02), 4) for v in at_box["box"]], "at": at_box["at"], "yaw": at_box["yaw"]}
    return {"stand_in": "lib/own_box_%dx%dx%d_%s" % (sx, sy, sz, part_colour(model, dims)), "model": model, "shape": True,
            "at": [box["at"][0], round(box["at"][1] - box["box"][1] / 2, 4), box["at"][2]], "yaw": box["yaw"], "scale": 1.0,
            "size": max(box["box"]), "bounds": box}


def _models_measure(bsp):
    from . import models as _m
    return _m.measure(bsp)


def _spots(doc):
    """[(model, origin, angles, modelscale, solid, skin)] of every placed .mdl, in source units."""
    spots = [(e["keys"].get("model"), reader.entity_vec(e["keys"]), reader.entity_vec(e["keys"], "angles"), e["keys"].get("modelscale"),
              _props.entity_solid(e["classname"], e["keys"]), int(_props._num(e["keys"].get("skin"), 0)))
             for e in doc["entities"] if e["classname"] in (_ent.PROP_CLASSES | _ent.PHYSICS_PROP_CLASSES)
             and not str(e["keys"].get("model", "")).startswith("*")]
    spots += [(p.get("model"), list(p["origin"]), list(p.get("angles", [0, 0, 0])), p.get("scale"), int(p.get("solid", 0)),
               int(p.get("skin", 0) or 0)) for p in doc.get("static_props", [])]
    return spots


BOX_MAX_SIDE = 4.0       # metres: a bigger packed model is a room or a roof, not furniture something stands on
BOX_MAX_HEIGHT = 1.4     # taller is a tree or a wall, which nothing rests on by its top
BOX_MIN_HEIGHT = 0.25    # a rug or a plate holds nothing up
BOX_NOT = re.compile(r"ceiling|truss|pipe|beam|moss|vine|light|lamp|rail|cable|wire|connector")   # hung or lattice things: a block would shade the room
BOX_REACH = 0.15         # how far past the edge a thing's origin may be and still rest on the model
BOX_TOP = 0.12           # how far from the top a thing's origin may be and still rest on it


def _support_boxes(spots, packed, game_table, scale, y0, skip=frozenset()):
    """[own box record + origin, src]: a size-correct textured block for each placed packed model that
    something else rests on or inside (its origin lies over the model's footprint, at the model's top) and the shape table could not stand in for with the right size. Without it a stand-in table or shelf
    is smaller than the real one and the bottles on it hang in the air. The model itself is never copied."""
    out = []
    pts = [(m, o, k) for m, o, _a, k, *_rest in spots]
    for model, o, ang, sc, sol, *_rest in spots:
        name = _props.norm_model(model)
        rec = packed.get(name)
        if rec is None or name in skip or is_skybox(name) or BOX_NOT.search(name) or (game_table is not None and game_table.get(name) is not None):
            continue
        k = _props._num(sc, 1.0)
        sx, sy, sz = (v * k for v in rec["size"])
        if sy < BOX_MIN_HEIGHT or max(sx, sz) > BOX_MAX_SIDE or sy > BOX_MAX_HEIGHT:
            continue
        a = math.radians(ang[1])
        ca, sa = math.cos(a), math.sin(a)
        base = o[2] * scale + rec["min"][1] * k
        centre = rec["centre"]
        # the footprint in model axes (Godot): x along the model's x, z along its z; yaw turns it as the box is turned
        gx0, gz0 = o[0] * scale, -o[1] * scale
        cx, cz = centre[0] * k, centre[2] * k
        mx, mz = gx0 + cx * ca + cz * sa, gz0 - cx * sa + cz * ca
        held = False
        for m2, o2, k2 in pts:
            if o2 is o or _props.norm_model(m2) == name:
                continue
            dx, dz = o2[0] * scale - mx, -o2[1] * scale - mz
            lx, lz = dx * ca - dz * sa, dx * sa + dz * ca
            dy = o2[2] * scale - base
            if abs(lx) <= sx / 2 + BOX_REACH and abs(lz) <= sz / 2 + BOX_REACH and abs(dy - sy) <= BOX_TOP:
                held = True
                break
        if held:
            block = _own_block({"box": [sx, sy, sz], "at": [round(mx, 4), round(base - y0 + sy / 2, 4), round(mz, 4)],
                                "yaw": round(ang[1], 2)}, name, (sx, sy, sz))
            if sol:
                block["solid"], block["collide"] = sol, block.pop("bounds")
            out.append({**block, "origin": [round(o[0] * scale, 4), round(o[2] * scale - y0, 4), round(-o[1] * scale, 4)],
                        "src": tuple(round(v, 3) for v in o)})
    return out


def sky_room(bsp, room, props, used, scale, y0, moved=None):
    """`props` without the ones inside the 3D skybox room `room` ((lo, hi) in map units, `mesh.skybox_of`): a model built
    there at a sixteenth of the size is backdrop the sky draws, and placed in the world it would hang where it was compiled.
    A model the map places only in that room is marked "skybox" in `used` (a coverage table) unless a row maps it.
    In no-omission mode, with `moved` = (sky camera origin in map units, draw scale) as `mesh` moves the room's faces
    (`Mesh.sky`), those props are kept, moved and scaled up the same way, and nothing is marked."""
    if NO_OMIT and moved is not None:
        return _sky_moved(props, room, moved, scale, y0)
    inside, outside = set(), set()
    for model, o, *_rest in _spots({"entities": [{"classname": e.get("classname", ""), "keys": e} for e in bsp.entities],
                                    "static_props": bsp.static_props()}):
        if model:
            m = _props.norm_model(model).replace("models/", "", 1)
            (inside if all(room[0][a] <= o[a] <= room[1][a] for a in range(3)) else outside).add(m)
    for m in inside - outside:
        if used.get(m) is None:
            used[m] = "skybox"
    lo = (room[0][0] * scale, room[0][2] * scale - y0, -room[1][1] * scale)
    hi = (room[1][0] * scale, room[1][2] * scale - y0, -room[0][1] * scale)
    return [p for p in props if not all(lo[a] <= p["at"][a] <= hi[a] for a in range(3))]


def _sky_moved(props, room, moved, scale, y0):
    """`props` with each one inside the sky room moved out as the room's faces are (`mesh.build`'s `g_sky`: the world
    draws sky point q at (q - camera) * k), drawn k times larger and never solid."""
    (cam, k) = moved
    lo = (room[0][0] * scale, room[0][2] * scale - y0, -room[1][1] * scale)
    hi = (room[1][0] * scale, room[1][2] * scale - y0, -room[0][1] * scale)
    c = (cam[0] * scale, cam[2] * scale - y0, -cam[1] * scale)
    out = []
    for p in props:
        if not all(lo[a] <= p["at"][a] <= hi[a] for a in range(3)):
            out.append(p)
            continue
        q = dict(p)
        q["at"] = [round((p["at"][a] - c[a]) * k - (y0 if a == 1 else 0.0), 4) for a in range(3)]
        q["scale"] = round(float(p.get("scale") or 1.0) * k, 3)      # the runtime fits `size` first, then scales
        if "box" in q:
            q["box"] = [round(v * k, 3) for v in q["box"]]
        q.pop("solid", None)
        q.pop("collide", None)
        if str(q.get("stand_in", "")).startswith("lib/own_box_"):
            q.pop("bounds", None)       # the sky room's own place: the block is exact, so it needs no seating
        q["sky3d"] = True
        out.append(q)
    return out


def _spot_key(o):
    return tuple(round(v, 3) for v in o)


def _shaped_placements(spots, shaped, scale, y0, boxed=frozenset(), packed=None, follows=None):
    """Placements of the models `shape_matches` stood in: put on the packed model's middle, turned to its long side,
    drawn at its measured longest side (`size`, before the placement's own scale). A spot in `boxed` has a block instead.
    A spot in `follows` ({(model, origin): mover entity}) names the mover it rides."""
    out = []
    for model, o, ang, sc, sol, *more in spots:
        skin = more[0] if more else 0
        s = shaped.get(_props.norm_model(model))
        if s is None or (_props.norm_model(model), _spot_key(o)) in boxed:
            continue
        mover = (follows or {}).get((_props.norm_model(model), _spot_key(o)))
        tag = {"follows": mover} if mover is not None else {}
        k = _props._num(sc, 1.0)
        a = math.radians(ang[1])
        if s.get("box"):
            out.append({**_part_record(model, o, ang, k, s["centre"], s["dims"], scale, y0, sol), **tag})
            continue
        if s.get("parts"):
            out += [{**_part_record(model, o, ang, k, c, d, scale, y0, sol), **tag} for c, d in s["parts"]]
            continue
        cx, cz = s["centre"][0] * k, -s["centre"][2] * k
        gx = o[0] * scale + cx * math.cos(a) - cz * math.sin(a)
        gz = -o[1] * scale - (cx * math.sin(a) + cz * math.cos(a))
        rec = {"stand_in": s["stand_in"], "model": _props.norm_model(model), "shape": True,
               "at": [round(gx, 4), round(o[2] * scale - y0 + s["base"] * k, 4), round(gz, 4)],
               "yaw": round(ang[1] + 90.0 * s["turns"], 2), "scale": round(k, 3), "size": s["size"], **tag}
        tilt = tilt_of(ang)
        _source_marks(rec, tilt, skin)
        measured = (packed or {}).get(_props.norm_model(model))
        if sol:
            rec["solid"] = sol
            _collide(rec, measured, o, ang[1], sc, scale, y0, tilt=tilt)
        measured = measured or _listed_measure(_props.norm_model(model))
        if "collide" not in rec:
            _collide(rec, measured, o, ang[1], sc, scale, y0, key="bounds", tilt=tilt)
        out.append(fit_prop(rec, measured, o, ang[1], sc, scale, y0, tilt=tilt))
    return out


_LISTED = None


def _listed_measure(model):
    """A model's measure from `rules/models/model_dims.tsv` (stock models are not packed), or None."""
    global _LISTED
    if _LISTED is None:
        from . import modeldims
        _LISTED = modeldims.load()
    row = _LISTED.get(model)
    if row is None:
        return None
    lo, hi = row[0], row[1]
    return {"size": [b - a for a, b in zip(lo, hi)], "centre": [(a + b) / 2.0 for a, b in zip(lo, hi)]}


def tilt_of(angles):
    """(pitch, roll) of Source `angles` in degrees, (0, 0) when upright (under a hundredth of a degree)."""
    if not angles or len(angles) < 3:
        return (0.0, 0.0)
    p, r = ((float(a) + 180.0) % 360.0 - 180.0 for a in (angles[0], angles[2]))
    return (round(p, 2) if abs(p) >= 0.01 else 0.0, round(r, 2) if abs(r) >= 0.01 else 0.0)


def _turned(centre, size, tilt):
    """(centre, size) of the model box (`centre`, `size`: model axes, Godot) once the placement's pitch and roll
    turn it, as the box upright in the yaw's frame: a lying barrel's box is long and low, its bottom where the
    tilted model's lowest corner is."""
    if not tilt or not (tilt[0] or tilt[1]):
        return list(centre), list(size)
    lo = [c - v / 2.0 for c, v in zip(centre, size)]
    hi = [c + v / 2.0 for c, v in zip(centre, size)]
    a, b = _props.turned_box(_props.tilt_godot(tilt[0], tilt[1]), lo, hi)
    return [(a[i] + b[i]) / 2.0 for i in range(3)], [b[i] - a[i] for i in range(3)]


def _collide(rec, measured, o, yaw, modelscale, scale, y0, key="collide", tilt=None):
    """Sets `collide` {box, at, yaw} on a solid prop record from the original model's measured bounds (metres, Godot
    axes, world position), so the body is the size of what the map had and not of the stand-in drawn for it. Without a
    measure (a stock model is not packed) the game boxes the drawn stand-in, which is sized to the original's longest side.
    `key` "bounds" is the same box for drawing only: the box the runtime seats the stand-in in (gs-map GSMapPropFit),
    and the low-detail box a client draws when the library model is missing. `tilt` (pitch, roll) turns the box first."""
    if not measured:
        return
    k = _props._num(modelscale, 1.0)
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)
    (cx, cy, cz), (sx, sy, sz) = _turned([v * k for v in measured["centre"]], [v * k for v in measured["size"]], tilt)
    rec[key] = {"box": [round(sx, 3), round(sy, 3), round(sz, 3)],
                      "at": [round(o[0] * scale + cx * ca + cz * sa, 4), round(o[2] * scale - y0 + cy, 4), round(-o[1] * scale - cx * sa + cz * ca, 4)],
                      "yaw": round(yaw, 2)}


def _source_marks(rec, tilt, skin):
    """The placement's own pitch, roll and skin on a record: the runtime draws stand-ins upright and in their own
    colours, so these say what it leaves out (propaudit counts them; a faithful model can apply them)."""
    if tilt[0] or tilt[1]:
        rec["tilt"] = [tilt[0], tilt[1]]
    if skin:
        rec["skin"] = int(skin)
    return rec


# Parts blocks whose category colour would texture masonry as metal: openings in walls.
PART_MASONRY = re.compile(r"arch|doorframe|doorway")
PART_STONE, PART_PLAIN = "a8a090", "8a8880"


def part_colour(model, dims, _cache=[]):
    from . import modelmap as _mm
    if PART_MASONRY.search(model.lower().rsplit("/", 1)[-1]):
        return PART_STONE
    if not _cache:
        _cache.append(_mm.categories())
    name = model[len("models/"):] if model.startswith("models/") else model
    cat = _mm.target(name, _cache[0], {name: ((0.0, 0.0, 0.0), tuple(dims))})[0]
    return cat["colour"] if cat else PART_PLAIN


def _part_record(model, o, ang, k, centre, dims, scale, y0, solid=0):
    """One block of a packed model (the whole of it, or a row of model_parts.tsv) as a generated own box, so it is
    textured: gs-map draws a bare `box` record flat grey. One record per block keeps the openings between them."""
    b = _box_record(model, o, ang, k, {"centre": centre, "dims": dims}, scale, y0, solid)
    turn = tilt_of(ang)
    rec = _own_block(b, b["model"], dims)
    if k != 1.0:
        rec["part_scale"] = k   # these two are for propaudit
    if turn[0] or turn[1]:
        rec["part_tilt"] = list(turn)
    if solid:
        rec["solid"], rec["collide"] = solid, rec.pop("bounds")
    return rec


def _box_record(model, o, ang, k, s, scale, y0, solid=0):
    """The size-correct block for a packed model with no stand-in, on the model's own middle and turned with it
    (pitch and roll turn its box before the yaw: the block is the tilted model's box, upright)."""
    a = math.radians(ang[1])
    ca, sa = math.cos(a), math.sin(a)
    (cx, cy, cz), (sx, sy, sz) = _turned([v * k for v in s["centre"]], [v * k for v in s["dims"]], tilt_of(ang))
    return {"box": [round(sx, 3), round(sy, 3), round(sz, 3)], "model": _props.norm_model(model),
            "at": [round(o[0] * scale + cx * ca + cz * sa, 4), round(o[2] * scale - y0 + cy, 4), round(-o[1] * scale - cx * sa + cz * ca, 4)],
            "yaw": round(ang[1], 2), "scale": 1.0, **({"solid": solid} if solid else {})}
