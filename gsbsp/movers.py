"""What moves in a map, and what a body feels inside a volume: the brush entities as data.

`mesh.build` draws a door, a button and a lift where they were compiled and makes them solid
there; this says how each moves, so a game can move the model's surfaces and hulls (found by
`model` index in the mesh manifest) and wire a press to what it opens. The map format's engine runs
these through outputs (`OnPressed` -> `door1,Open`); the outputs that drive another mover are
kept as `{output, target, input, param, delay, times}` records, because "a button opens a
door" and "a button starts the lift" are what the zombie and escape maps are built around, and
a game can run that much without being a scripting engine. Everything else an output does
(relays, counters, text) stays logic, in the intermediate's entity list.

Every length is in game metres, every direction in Godot axes, every angle in degrees, every
speed per second, as in `mesh`. Modelled on game-airdrift's `tools/bsp_mechanics.py`, which
measured the door, button and conveyor rules over 42 maps; the formulas are the original
engine's (a door travels its size along its direction, less `lip`).

- `movers(bsp)`: one record a moving brush entity (`classes` treatment `mover`).
- `volumes(bsp)`: one record a trigger volume, water and ladder brush (treatment `volume`),
  each with its brushes' planes so a game can test containment exactly.
- `links(bsp)`: the output -> input graph between entities, each end resolved to entity indices.
- `generic(bsp)`: every entity kept as data (logic, unknown classes) with all its keys.
- `paths(bsp)`: the `path_track` chains trains run on.
"""

import fnmatch
import math
import re

from . import reader
from . import units as _units

# spawnflags, as the original engine numbers them
SF_DOOR_START_OPEN = 1
SF_DOOR_PASSABLE = 8
SF_DOOR_TOGGLE = 32
SF_DOOR_USE_OPENS = 256
SF_DOOR_TOUCH_OPENS = 1024
SF_DOOR_LOCKED = 2048
SF_DOOR_SILENT = 4096
SF_ROT_REVERSE = 2
SF_ROT_X = 64
SF_ROT_Y = 128
SF_BUTTON_DONT_MOVE = 1
SF_BUTTON_TOGGLE = 32
SF_BUTTON_TOUCH = 256
SF_BUTTON_USE = 1024
SF_BUTTON_LOCKED = 2048
SF_ROT_BUTTON_NOT_SOLID = 1
SF_ROTATING_START_ON = 1
SF_ROTATING_REVERSE = 2
SF_ROTATING_X = 4
SF_ROTATING_Y = 8
SF_ROTATING_NOT_SOLID = 64
SF_TRAIN_NOT_SOLID = 8
SF_TRIGGER_CLIENTS = 1



def _split_output(value):
    """The engine's split of an output value: on ESC when it holds one (newer compilers write
    ESC so a parameter may carry commas, `RunScriptCode(f(a,b))`), else on commas."""
    value = str(value)
    return value.split("\x1b") if "\x1b" in value else value.split(",")


def _f(e, k, d=0.0):
    try:
        return float(str(e.get(k, d)).split()[0])
    except (ValueError, IndexError):
        return d


def _i(e, k, d=0):
    try:
        return int(float(str(e.get(k, d)).split()[0]))
    except (ValueError, IndexError):
        return d


def angle_vector(text):
    """The engine's AngleVectors forward of "pitch yaw roll", in map axes."""
    try:
        p, y = (math.radians(float(v)) for v in str(text).split()[:2])
    except ValueError:
        return (1.0, 0.0, 0.0)
    return (math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), -math.sin(p))


def gdir(v):
    return [round(v[0], 5), round(v[2], 5), round(-v[1], 5)]


def _output_link(key, line):
    parts = _split_output(line)
    if len(parts) < 2:
        return None
    parts += [""] * (5 - len(parts))
    try:
        delay = float(parts[3] or 0)
    except ValueError:
        delay = 0.0
    try:
        times = int(float(parts[4] or -1))
    except ValueError:
        times = -1
    return {"output": key, "target": parts[0].strip(), "input": parts[1].strip(),
            "param": parts[2].strip(), "delay": round(delay, 3), "times": times}


def output_shaped(value):
    """True for a value written as `target,input,param,delay,times`: the shape decides, because
    input-capture entities name their outputs `PressedAttack` and counters `OutValue`."""
    parts = _split_output(value)
    if len(parts) != 5 or not parts[0].strip() or not parts[1].strip():
        return False
    try:
        float(parts[3])
        int(float(parts[4]))
    except ValueError:
        return False
    return True


def outputs(e):
    """Every output of an entity: [{output, target, input, param, delay, times}].

    Keys starting with `On` first, as always; then, from the ordered pairs, any other key whose
    value has the output shape (repeats included).
    """
    out = []
    for k, v in e.items():
        if k[:2].lower() != "on":
            continue
        for line in str(v).split("\n"):
            rec = _output_link(k, line)
            if rec:
                out.append(rec)
    for k, v in getattr(e, "pairs", ()):
        if k[:2].lower() != "on" and output_shaped(v):
            out.append(_output_link(k, v))
    return out


def openable_doors(entities, height_of):
    """The `func_door*` entities that the map itself opens in play, for importers that run no outputs.

    A door counts when some output sends it `Open` or `Toggle` (a spawn door's trigger, a setup
    gate's timer), or when it opens on touch (spawnflag 1024) and is at least a player high:
    `height_of(e)`, Hammer units. The height keeps bhop blocks, which are touch doors too.
    """
    opened = set()
    for e in entities:
        for o in outputs(e):
            if o["input"].strip().lower() in ("open", "toggle"):
                opened.add(o["target"].strip().lower())

    def named(name):
        if name.endswith("*"):
            return False
        return name in opened or any(t.endswith("*") and name.startswith(t[:-1]) for t in opened)

    out = []
    for e in entities:
        if not e.get("classname", "").startswith("func_door"):
            continue
        name = e.get("targetname", "").strip().lower()
        try:
            flags = int(float(e.get("spawnflags", "0") or 0))
        except ValueError:
            flags = 0
        if (name and named(name)) or (flags & 1024 and height_of(e) >= 72.0):
            out.append(e)
    return out


def spawn_enabled(entities):
    """Lower-case targetnames a map switches on as it spawns and leaves on for the round.

    A trigger that is `StartDisabled` is off only until the map's logic says otherwise, and
    some maps say so at once: surf_the_gloaming's lethal `owie` floor is enabled by its
    `logic_auto`, surf_japan_ptad's `afkpush` twenty seconds in. An importer that runs no
    outputs and drops every StartDisabled trigger dropped those too, though in Source they run
    all round. Followed from every `logic_auto` through what it Triggers (relays, to any
    depth), delays added along the way; a name counts when the last Enable, Disable or Toggle
    it receives is an Enable or a Toggle. One switched on and off again on a timer (bhop_exodus'
    `ppush`, surf_parrot_selector's jail teleports) is an event, not here.
    """
    by_name = {}
    for e in entities:
        n = e.get("targetname", "").strip().lower()
        if n:
            by_name.setdefault(n, []).append(e)
    todo = [(e, 0.0) for e in entities if e.get("classname") == "logic_auto"]
    seen, last = set(), {}
    while todo and len(seen) < 100000:
        e, at = todo.pop()
        if (id(e), at) in seen:
            continue
        seen.add((id(e), at))
        for o in outputs(e):
            target, inp, when = o["target"].lower(), o["input"].lower(), at + o["delay"]
            if inp in ("enable", "toggle", "disable"):
                if target not in last or when >= last[target][0]:
                    last[target] = (when, inp)
            elif inp in ("trigger", "forcespawn"):
                todo.extend((t, when) for t in by_name.get(target, ()))
    return {n for n, (_when, inp) in last.items() if n and inp != "disable"}


def _model_size(bsp, mi):
    lo, hi = bsp.model_bounds(mi)
    return [hi[k] - lo[k] for k in range(3)], lo, hi


def _travel(size, d, lip):
    """How far a door or button moves along unit `d` (map units): its size that way, less lip.
    The engine's formula, `|dx|(sx-2) + |dy|(sy-2) + |dz|(sz-2) - lip`; a lip larger than the size gives a negative
    travel, and the door then moves the other way (ctf_powerhouse's spawn doors, lifts with a lip of 512)."""
    return sum(abs(d[k]) * (size[k] - 2.0) for k in range(3)) - lip


def slide(e, size, scale):
    """The `direction` (Godot axes) and `distance` (metres, never negative) of a func_door or func_button of `size` map units."""
    d = _movedir(e)
    dist = _travel(size, d, _f(e, "lip")) if size else 0.0
    if e.get("classname") == "func_button" and (_i(e, "spawnflags") & SF_BUTTON_DONT_MOVE or abs(dist) < 1.0):
        dist = 0.0
    if dist < 0.0:
        d, dist = [-v for v in d], -dist
    return {"direction": gdir(d), "distance": round(dist * scale, 4)}


def _movedir(e):
    """A door's or button's direction: `movedir` when written, else its `angles`; the
    compiler's special values -1 and -2 of the yaw-only `angle` key are up and down."""
    if "movedir" in e:
        return angle_vector(e["movedir"])
    a = _f(e, "angle", 0.0) if "angle" in e else None
    if a == -1:
        return (0.0, 0.0, 1.0)
    if a == -2:
        return (0.0, 0.0, -1.0)
    if a is not None:
        return angle_vector("0 %g 0" % a)
    return angle_vector(e.get("angles", "0 0 0"))


def _rot_axis(e, flags, x_flag, y_flag):
    if flags & x_flag:
        axis = (1.0, 0.0, 0.0)            # roll: about the map's X
    elif flags & y_flag:
        axis = (0.0, 1.0, 0.0)            # pitch: about the map's Y
    else:
        axis = (0.0, 0.0, 1.0)            # yaw: about up
    return axis


def touch_opens(e):
    """Whether walking into a door opens it. The original's func_door and func_door_rotating spawnflag 1024 is
    "touch opens" (not set: only use and inputs open it), and a named door with no flag
    waits for an input."""
    return bool(_i(e, "spawnflags") & SF_DOOR_TOUCH_OPENS)


PANEL_MIN, PANEL_MAX = 0.6, 1.6   # metres: the range a door panel is clamped to when its width is only inferred


def starts_open(e):
    """Whether a func_door or func_door_rotating starts at its travelled place: the `spawnpos` key ("Open"), or
    the older start-open spawnflag. A map sends such a door Close when it wants the way shut."""
    return bool(_i(e, "spawnflags") & SF_DOOR_START_OPEN) or _i(e, "spawnpos") == 1


def door_state(e):
    """How a door or button starts and who may work it, from its keys alone: {start_open, locked, toggle, use, touch, solid}.
    func_door and func_door_rotating are one base door in the source engine. Bit 1 is "not solid" on a rotating
    button, and a button is pressed by hand only with its use flag (one without it is shot, touched or sent an input)."""
    cls, flags = e.get("classname", ""), _i(e, "spawnflags")
    out = {"start_open": False, "locked": bool(flags & SF_DOOR_LOCKED), "toggle": bool(flags & SF_DOOR_TOGGLE)}
    if cls in ("func_door", "func_door_rotating"):
        out.update(start_open=starts_open(e), use=bool(flags & SF_DOOR_USE_OPENS), touch=touch_opens(e), solid=not flags & SF_DOOR_PASSABLE)
    elif cls == "prop_door_rotating":
        out.update(start_open=bool(flags & SF_DOOR_START_OPEN), toggle=False, use=True, touch=False, solid=True)
    else:
        out.update(use=bool(flags & SF_BUTTON_USE), touch=cls != "momentary_rot_button" and bool(flags & SF_BUTTON_TOUCH),
                   solid=cls == "func_button" or not flags & SF_ROT_BUTTON_NOT_SOLID)
    return out


def closed_door(e):
    """A solid sliding or hinged door that starts shut: it blocks until something opens it."""
    flags = _i(e, "spawnflags")
    return e.get("classname") in ("func_door", "func_door_rotating") and not flags & SF_DOOR_PASSABLE and not starts_open(e)


def movers(bsp, scale=_units.VISUAL, y0=0.0, owners=None):
    """One record per moving brush entity (and per prop_door_rotating, which has no model)."""
    from . import mesh
    owners = owners if owners is not None else mesh.model_entities(bsp)
    by_entity = {ei: mi for mi, ei in owners.items()}
    named = {}
    for i, e in enumerate(bsp.entities):
        if e.get("targetname"):
            named.setdefault(e["targetname"].lower(), []).append(i)

    def g(p):
        return [round(p[0] * scale, 4), round(p[2] * scale - y0, 4), round(-p[1] * scale, 4)]

    out = []
    for i, e in enumerate(bsp.entities):
        cls = e.get("classname", "")
        mi = by_entity.get(i)
        if cls not in KINDS:
            continue
        flags = _i(e, "spawnflags")
        origin = reader.entity_vec(e)
        rec = {"entity": i, "model": mi, "classname": cls, "targetname": e.get("targetname", ""),
               "kind": KINDS[cls], "origin": g(origin), "spawnflags": flags,
               "speed": round(_f(e, "speed", 100.0) * scale, 4), "outputs": outputs(e)}
        size = lo = hi = None
        if mi is not None and 0 <= mi < len(bsp.models):
            size, lo, hi = _model_size(bsp, mi)
            a, b = g([lo[k] + origin[k] for k in range(3)]), g([hi[k] + origin[k] for k in range(3)])
            rec["mins"], rec["maxs"] = [min(a[k], b[k]) for k in range(3)], [max(a[k], b[k]) for k in range(3)]
        if cls in ("func_door", "func_button"):
            rec.update(wait=_f(e, "wait", 4 if cls == "func_door" else 1), **slide(e, size, scale), **door_state(e))
        elif cls in ("func_door_rotating", "func_rot_button", "momentary_rot_button", "prop_door_rotating"):
            axis = _rot_axis(e, flags, SF_ROT_X, SF_ROT_Y)
            dist = _f(e, "distance", 90.0)
            state = door_state(e)
            if cls == "prop_door_rotating":
                # Flag 2 is not "reverse" on a model door; its direction is opendir (0 away from the
                # opener, 1 forward, 2 back) and spawnpos (1 open forward, 2 open back at the start).
                axis = (0.0, 0.0, 1.0)
                rec["model_path"] = e.get("model", "")
                hinge, off = reader.door_hinge(e)
                if off is not None:
                    # The swing is about the authored hinge; the model's origin sits on the panel, which
                    # then runs from the hinge through it. Its yaw is the direction the panel lies in
                    # (source +Y turned to it), and `yaw` is that frame's, so "away from the opener" holds.
                    rec["origin"] = g(hinge)
                    # ASSUMPTION: the model's origin is mid-panel, so the panel is twice the offset. The
                    # converter has no model bounds here, so the width is clamped to a door's range and the
                    # record says it is assumed (`panel_assumed`); a game with the real model overrides it.
                    rec["panel_width"] = round(min(max(2.0 * math.hypot(*off) * scale, PANEL_MIN), PANEL_MAX), 4)
                    rec["panel_assumed"] = True
                    rec["panel_offset"] = round(math.hypot(*off) * scale, 4)   # hinge to the model origin: where a real model sits
                    rec["panel_yaw"] = round(math.degrees(math.atan2(-off[0], off[1])), 3)
                open_dir = _i(e, "opendir")
                spawn = _i(e, "spawnpos")
                dist = abs(dist)
                if open_dir == 2:
                    dist = -dist
                ang = e.get("angles", "").split()
                rec["open_dir"] = open_dir if open_dir in (0, 1, 2) else 0
                rec["yaw"] = _f({"a": ang[1]}, "a") if len(ang) > 1 else 0.0
                flip = False
                if "panel_yaw" in rec:
                    # Forward/back are about the model's own front (+X of its angles). The panel frame is
                    # the one that lies along the hinge-to-origin line, so when that frame faces the other
                    # way (the origin is on the model's -Y side) forward and back swap.
                    flip = math.cos(math.radians(rec["yaw"] - rec["panel_yaw"])) < -0.5
                    rec["yaw"] = rec["panel_yaw"]
                    if flip and open_dir in (1, 2):
                        dist = -dist
                if spawn in (1, 2):
                    rec["spawn_side"] = (1.0 if spawn == 1 else -1.0) * (-1.0 if flip else 1.0)
                state["start_open"] = state["start_open"] or spawn in (1, 2)
            elif flags & SF_ROT_REVERSE:
                dist = -dist
            rec.update(axis=gdir(axis), degrees=round(dist, 3), wait=_f(e, "wait", 4),
                       speed=round(_f(e, "speed", 100.0), 3), **state)
        elif cls == "func_movelinear":
            d = angle_vector(e.get("movedir", "0 0 0"))
            rec.update(direction=gdir(d), distance=round(_f(e, "movedistance", 100.0) * scale, 4),
                       start_position=round(_f(e, "startposition"), 3), solid=True)
        elif cls == "func_rotating":
            axis = _rot_axis(e, flags, SF_ROTATING_X, SF_ROTATING_Y)
            sp = _f(e, "maxspeed", 100.0)
            rec.update(axis=gdir(axis), degrees_per_second=round(-sp if flags & SF_ROTATING_REVERSE else sp, 3),
                       start_on=bool(flags & SF_ROTATING_START_ON), solid=not flags & SF_ROTATING_NOT_SOLID)
            rec.pop("speed")
            if _f(e, "fanfriction") > 0:
                rec["fan_friction"] = round(_f(e, "fanfriction"), 3)
        elif cls in ("func_tracktrain", "func_tanktrain", "func_train"):
            rec.update(path=chain(bsp, e.get("target", ""), named, g, scale), solid=not flags & SF_TRAIN_NOT_SOLID,
                       start_speed=round(_f(e, "startspeed", 0.0) * scale, 4),
                       height=round(_f(e, "height", 0.0) * scale, 4))
        elif cls in ("func_plat", "func_platrot"):
            h = _f(e, "height", 0.0) or ((size[2] - 8.0) if size else 0.0)
            rec.update(direction=[0.0, -1.0, 0.0], distance=round(h * scale, 4), solid=True)
        elif cls == "func_conveyor":
            d = angle_vector(e.get("movedir", "0 0 0"))
            rec.update(direction=gdir(d), carries=not flags & 1, solid=not flags & 2)
        _travel_time(rec)
        if cls in ("func_door", "func_button"):
            rec["lip"] = round(_f(e, "lip") * scale, 4)
        rec["opened_by"] = []
        out.append(rec)
    # Who drives whom: an output of any entity whose target is a mover's name.
    by_name = {}
    for r in out:
        if r["targetname"]:
            by_name.setdefault(r["targetname"].lower(), []).append(r)
    for i, e in enumerate(bsp.entities):
        for o in outputs(e):
            for r in by_name.get(o["target"].lower(), ()):
                r["opened_by"].append({"entity": i, "classname": e.get("classname", ""),
                                       "targetname": e.get("targetname", ""), "output": o["output"],
                                       "input": o["input"], "delay": o["delay"]})
    return out


def _travel_time(rec):
    """Seconds one full travel takes: a slide's distance over its speed, a hinge's degrees over
    its degrees a second; 0 for what does not travel."""
    t = 0.0
    if "degrees" in rec and rec.get("speed"):
        t = abs(rec["degrees"]) / rec["speed"]
    elif "distance" in rec and rec.get("speed"):
        t = rec["distance"] / rec["speed"]
    rec["travel_time"] = round(t, 4)


KINDS = {
    "func_door": "slide", "func_button": "button", "func_door_rotating": "rotate",
    "func_rot_button": "rotate_button", "momentary_rot_button": "rotate_button",
    "prop_door_rotating": "rotate", "func_movelinear": "slide", "func_rotating": "spin",
    "func_tracktrain": "path", "func_tanktrain": "path", "func_train": "path",
    "func_plat": "plat", "func_platrot": "plat", "func_conveyor": "conveyor",
}


# Parents that never move by themselves: the runtime walks through them to the mover above (GSMapVolumeNode._movers_above).
STILL_PARENTS = frozenset({"info_target", "info_null", "func_brush", "func_wall", "func_illusionary", "func_wall_toggle",
                           "func_lod", "info_teleport_destination", "point_template", "path_track", "path_corner"})


def followers(entities):
    """{entity index: mover entity index} for every entity whose `parentname` chain reaches a mover (a KINDS class)
    through still parents. A prop parented to a func_door slides with it in the engine; drawn where it stands and
    solid, it would stay behind and block the opened way (cp_lost's spawn doors)."""
    named = {}
    for i, e in enumerate(entities):
        t = str(e.get("targetname") or "").lower()
        if t:
            named.setdefault(t, i)
    out = {}
    for i, e in enumerate(entities):
        name, seen = str(e.get("parentname") or "").split(",")[0].strip().lower(), set()
        while name and name not in seen:
            seen.add(name)
            j = named.get(name)
            if j is None:
                break
            cls = entities[j].get("classname", "")
            if cls in KINDS:
                out[i] = j
                break
            if cls not in STILL_PARENTS and not cls.startswith("trigger_"):
                break
            name = str(entities[j].get("parentname") or "").split(",")[0].strip().lower()
    return out


def riders(bsp, built=None):
    """(rides, held) of the `followers`: {entity index: mover entity index} of the props that ride a mover the game builds
    (`built`: those entity indices, None for all), and the set of props whose mover is not built and that no output reaches.
    A mover without a drawn face or a hull (modern-shootout's gates are NPC clip only, cp_train's wheels have no brush) is
    nothing to ride, and one nobody can move leaves its prop standing with its own solid. When an output does reach it, its
    prop is neither: it stands still, but keeps no solid that would close for good a way the map opens."""
    fol = followers(bsp.entities)
    if built is None:
        return fol, set()
    lost = {i: j for i, j in fol.items() if j not in built}
    driven = {t for link in links(bsp) for t in link["to"]} if lost else set()
    return {i: j for i, j in fol.items() if i not in lost}, {i for i, j in lost.items() if j not in driven}


DOOR_CLASSES = frozenset({"func_door", "func_door_rotating", "func_movelinear"})


def animated_doors(entities, middle=None):
    """{entity index: mover entity index} for every prop_dynamic whose own animation is the door's visible leaf:
    a door (DOOR_CLASSES) plays `SetAnimation open` on it, or whatever opens the door also plays it (TF2 spawn doors,
    cp_station); of several doors one relay opens, the nearest. The runtime cannot play that animation: left as it is
    the leaf would stand shut and solid in the opened way, so `standins.door_leaves` hangs it on the door instead.
    `middle(door)` is a door's middle in map units (its entity origin otherwise, which most brush doors leave at zero)."""
    named = {}
    for i, e in enumerate(entities):
        t = str(e.get("targetname") or "").lower()
        if t:
            named.setdefault(t, []).append(i)

    def cls(i):
        return str(entities[i].get("classname") or "")

    out = {}
    for i, e in enumerate(entities):
        links = outputs(e)
        anim = [j for o in links if o["input"].lower() == "setanimation" and "open" in o["param"].lower()
                for j in named.get(o["target"].lower(), []) if cls(j).startswith("prop_dynamic")]
        if not anim:
            continue
        doors = [i] if cls(i) in DOOR_CLASSES else [
            j for o in links if o["input"].lower() in ("open", "toggle")
            for j in named.get(o["target"].lower(), []) if cls(j) in DOOR_CLASSES]
        if not doors:  # a locker or a dispenser animating by itself: it stays where it is
            continue
        for j in anim:
            at = reader.entity_vec(entities[j])
            out.setdefault(j, min(doors, key=lambda d: math.dist(at, middle(d) if middle else reader.entity_vec(entities[d]))))
    return out


def chain(bsp, first, named, g, scale=_units.VISUAL, limit=512):
    """The corners of a path from `path_track` named `first`, following `target`, as
    [{name, at, speed?, wait?}]; stops at a loop (marked `loop`) or a missing corner."""
    out, seen = [], set()
    name = first
    while name and len(out) < limit:
        ids = named.get(name.lower())
        if not ids:
            break
        e = bsp.entities[ids[0]]
        if name.lower() in seen:
            out.append({"loop": name})
            break
        seen.add(name.lower())
        c = {"name": name, "at": g(reader.entity_vec(e))}
        if _f(e, "speed"):
            c["speed"] = round(_f(e, "speed") * scale, 4)
        out.append(c)
        name = e.get("target", "")
    return out


VOLUME_KINDS = {"trigger_multiple": "multiple", "trigger_once": "once", "trigger_teleport": "teleport", "trigger_push": "push", "trigger_hurt": "hurt",
                "trigger_gravity": "gravity", "func_water_analog": "water", "func_water": "water",
                "func_ladder": "ladder", "trigger_soundscape": "soundscape", "func_regenerate": "regenerate"}


def volumes(bsp, scale=_units.VISUAL, y0=0.0, owners=None, release=False):
    """One record per trigger volume, water brush and ladder: kind, its keys that matter, and
    its brushes as plane lists (n.p <= d inside, metres, Godot axes).

    Every trigger kind records its `filter` (filtername). A teleport's `target` (and `landmark`)
    is the name its destination is recorded under in `destinations`, matched as the engine
    matches names (case-insensitive, first entity wins). `release` runs `release_pits`, which
    re-aims teleports the author wired; it changes the map's gameplay, so it is off unless a
    caller asks for it by name."""
    from . import mesh
    owners = owners if owners is not None else mesh.model_entities(bsp)

    def planes(bi, off):
        return [[round(nx, 6), round(nz, 6), round(-ny, 6), round(d * scale - nz * y0, 5)]
                for nx, ny, nz, d in bsp.brush_planes(bi, off)]

    out = []
    dests = destinations(bsp, scale, y0)
    canon = {n.lower(): n for n in dests}
    for mi, ei in sorted(owners.items()):
        e = bsp.entities[ei]
        kind = VOLUME_KINDS.get(e.get("classname", ""))
        if kind is None or not 0 < mi < len(bsp.models):
            continue
        off = reader.entity_vec(e)
        rec = {"entity": ei, "model": mi, "classname": e["classname"], "kind": kind,
               "targetname": e.get("targetname", ""), "spawnflags": _i(e, "spawnflags"),
               "disabled": str(e.get("StartDisabled", "0")).strip() == "1", "outputs": outputs(e),
               "brushes": [planes(bi, off) for bi in sorted(bsp.model_brushes(mi)) if bi < len(bsp.brushes)]}
        if kind not in ("water", "ladder"):
            rec["filter"] = e.get("filtername", "")
        if kind in ("multiple", "once"):
            rec["wait"] = -1.0 if kind == "once" else _f(e, "wait", 1.0)
        elif kind == "teleport":
            t = e.get("target", "")
            rec["target"] = canon.get(t.lower(), t)
            lm = e.get("landmark", "")
            if lm:
                rec["landmark"] = canon.get(lm.lower(), lm)
            rec["landmark_angles"] = str(e.get("UseLandmarkAngles", "0")).strip() not in ("", "0")
        elif kind == "push":
            rec["direction"] = gdir(angle_vector(e.get("pushdir", "0 0 0")))
            rec["speed"] = round(_f(e, "speed", 40.0) * scale, 4)
        elif kind == "hurt":
            rec["damage"] = _f(e, "damage", 10.0)
        elif kind == "gravity":
            rec["gravity"] = _f(e, "gravity", 1.0)
        elif kind == "regenerate":
            # The resupply locker: TF TeamNum 2 red, 3 blue, 0 either; the cabinet prop is its `associatedmodel`.
            rec["team"] = _i(e, "TeamNum")
            rec["associatedmodel"] = e.get("associatedmodel", "")
        out.append(rec)
    # World brushes compiled with water or ladder contents (most water is these).
    for bi in sorted(bsp.model_brushes(0)):
        if bi >= len(bsp.brushes):
            continue
        c = bsp.brushes[bi][2]
        kind = "water" if c & (reader.CONTENTS_WATER | reader.CONTENTS_SLIME) else "ladder" if c & reader.CONTENTS_LADDER else None
        if kind:
            out.append({"entity": None, "model": 0, "classname": "worldspawn", "kind": kind, "brush": bi,
                        "slime": bool(c & reader.CONTENTS_SLIME), "brushes": [planes(bi, (0.0, 0.0, 0.0))]})
    if release:
        release_pits(out, dests)
    return out


# A teleport that lands this near a jail cell is a stray unless a gate volume stands by it.
JAIL_REACH = 30.0
GATE_REACH = 40.0
# A landing nearer than this (on the ground plane) is another floor of the jail, not its doorstep.
OUTSIDE_MIN = 20.0


def release_pits(vols, dests):
    """Re-aim a pad that lands beside a jail cell from a volume far from the jail, to the top of the spawn.

    The cell is the most-aimed-at destination (with its neighbours within 5 m), when it lies well
    below the highest destination two or more volumes aim at (the top of a ramp). A teleport
    aimed at nothing else, landing within JAIL_REACH of the cell, whose own volume is farther than
    GATE_REACH from the cell (an exit or gate stands inside the jail) is a release the author
    wired to the jail by mistake; it goes to that highest destination. Sets `retargeted_from`;
    returns the changed entities.
    """
    tele = [v for v in vols if v.get("kind") == "teleport" and v.get("target") in dests]
    aimed = {}
    for v in tele:
        aimed[v["target"]] = aimed.get(v["target"], 0) + 1
    popular = [n for n, c in aimed.items() if c >= 2]
    if not popular:
        return []
    top = max(popular, key=lambda n: (dests[n]["at"][1], aimed[n]))
    first = max(popular, key=lambda n: aimed[n])
    if aimed[first] < 3 or dests[first]["at"][1] >= dests[top]["at"][1] - 10.0:
        return []
    cells = [dests[n]["at"] for n in popular if _dist(dests[n]["at"], dests[first]["at"]) <= 5.0]
    changed = []
    for v in tele:
        at = dests[v["target"]]["at"]
        if aimed[v["target"]] >= 2 or not any(_dist(at, c) <= JAIL_REACH for c in cells):
            continue
        if min(_flat(at, c) for c in cells) < OUTSIDE_MIN:
            continue
        where = _centre(v)
        if where is None or any(_dist(where, c) <= GATE_REACH for c in cells):
            continue
        v["retargeted_from"] = v["target"]
        v["target"] = top
        changed.append(v["entity"])
    return changed


def _flat(a, b):
    return ((a[0] - b[0]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _dist(a, b):
    return sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5


def _centre(v):
    """Centre of a volume from its axis-aligned bounding planes, None for a slanted one (a trigger model's own bounds are local to its origin)."""
    lo, hi = [None] * 3, [None] * 3
    for brush in v.get("brushes", []):
        for n in brush:
            for a in range(3):
                if abs(n[a]) > 0.999:
                    side = hi if n[a] > 0 else lo
                    val = n[3] / n[a] if n[a] > 0 else -n[3] / -n[a]
                    cur = side[a]
                    side[a] = val if cur is None else (min(cur, val) if n[a] > 0 else max(cur, val))
    if any(lo[a] is None or hi[a] is None for a in range(3)):
        return None
    return [(lo[a] + hi[a]) / 2 for a in range(3)]


_SPECIAL = ("!activator", "!caller", "!self", "!player", "!picker")


def _resolve(target, named, classes):
    """The entities a target names: an exact name, else a `*` wildcard over names, else a class name (the engine does all three)."""
    if target in named:
        return named[target]
    if "*" in target:
        return sorted(i for n, ids in named.items() if fnmatch.fnmatchcase(n, target) for i in ids)
    return classes.get(target, [])


def links(bsp):
    """Every output as a graph edge: the output's record plus `from` (entity index), `from_name`
    and `to`, the entity indices its target names (empty for a `!activator`-style special, which
    is flagged `special`, or for a name nothing carries)."""
    named = {}
    for i, e in enumerate(bsp.entities):
        if e.get("targetname"):
            named.setdefault(e["targetname"].lower(), []).append(i)
    classes = {}
    for i, e in enumerate(bsp.entities):
        classes.setdefault(e.get("classname", "").lower(), []).append(i)
    out = []
    for i, e in enumerate(bsp.entities):
        for o in outputs(e):
            t = o["target"].lower()
            rec = dict(o)
            rec.update({"from": i, "from_name": e.get("targetname", ""), "from_class": e.get("classname", ""),
                        "to": _resolve(t, named, classes), "special": t in _SPECIAL or t.startswith("!")})
            out.append(rec)
    return out


# Point classes the runtime also reads as entities: which spawns a side uses follows the points it holds.
LIVE_POINTS = ("info_player_teamspawn", "team_control_point", "dod_control_point")


def generic(bsp, owners=None):
    """Entities kept as data: treatment `data` or undecided, and LIVE_POINTS. {entity, classname, targetname,
    target, origin, model, treatment, keys}; `keys` is every key but the outputs and origin."""
    from . import classes, mesh
    owners = owners if owners is not None else mesh.model_entities(bsp)
    by_entity = {ei: mi for mi, ei in owners.items()}
    k = _units.VISUAL
    out = []
    for i, e in enumerate(bsp.entities):
        cls = e.get("classname", "")
        t = classes.treatment(cls)[0]
        if t not in (None, "data") and cls not in LIVE_POINTS:
            continue
        p = reader.entity_vec(e)
        out.append({"entity": i, "classname": cls, "targetname": e.get("targetname", ""),
                    "target": e.get("target", ""), "model": by_entity.get(i),
                    "origin": [round(p[0] * k, 4), round(p[2] * k, 4), round(-p[1] * k, 4)],
                    "treatment": t or "unknown",
                    "keys": {a: str(v) for a, v in e.items() if not a.startswith("On") and a not in ("origin", "classname")}})
    return out


def spawns(bsp, scale=_units.VISUAL, y0=0.0):
    """Every player spawn the source places: {classname, team, targetname, at, yaw, disabled (only when StartDisabled)}. The game picks
    which team a class is for; `team` is the reader's default reading of the class name."""
    out = []
    for e in bsp.entities:
        c = e.get("classname", "")
        team = reader.SPAWN_CLASSES.get(c)
        if team is None and c.startswith("info_player_"):
            team = "any"
        if team is None:
            continue
        p = reader.entity_vec(e)
        rec = {"classname": c, "team": team, "targetname": e.get("targetname", ""),
               "at": [round(p[0] * scale, 4), round(p[2] * scale - y0, 4), round(-p[1] * scale, 4)],
               "yaw": round(reader.yaw_to_godot(reader.entity_yaw(e)), 3)}
        if str(e.get("StartDisabled", "0")).strip() == "1":
            rec["disabled"] = True
        out.append(rec)
    return out


PICKUP_PATTERNS = ("weapon_*", "item_*", "ammo_*")


def pickups(bsp, scale=_units.VISUAL, y0=0.0):
    """Weapons, items and ammunition the source lays in the map, as the entity dictionaries
    gs-weapon's `GSWeaponSpawner.add_entities` takes: {classname, origin, angle, props}. What each
    one gives is the game's `classes:` mapping in its spawner.yml, never decided here; a class
    the source marks `dropped` (a bomb defuser) is not a pickup."""
    import fnmatch
    from . import classes
    out = []
    for e in bsp.entities:
        c = e.get("classname", "")
        if not any(fnmatch.fnmatchcase(c, pat) for pat in PICKUP_PATTERNS) or classes.treatment(c)[0] != "point":
            continue
        p = reader.entity_vec(e)
        out.append({"classname": c, "origin": [round(p[0] * scale, 4), round(p[2] * scale - y0, 4), round(-p[1] * scale, 4)],
                    "angle": round(reader.yaw_to_godot(reader.entity_yaw(e)), 3),
                    "props": {"targetname": e["targetname"]} if e.get("targetname") else {}})
    return out


DESTINATION_CLASSES = ("info_teleport_destination", "info_target", "info_landmark", "point_teleport")


def destinations(bsp, scale=_units.VISUAL, y0=0.0):
    """{name: {at, yaw}} of every point a teleport may send a body to.

    The engine's trigger_teleport finds its target (and landmark) by name among ALL entities,
    case-insensitively, the first one winning, and lands at its origin: a spawn point, another
    trigger or a prop is a destination as much as an info_teleport_destination. So the named
    destination classes are recorded, and any other entity a teleport names (its target or
    landmark, a SetRemoteDestination, an AddOutput of target or landmark), under the spelling
    of the first entity of that name."""
    wanted = set()
    for e in bsp.entities:
        c = e.get("classname", "")
        if c == "trigger_teleport" or c == "point_teleport":
            for k in ("target", "landmark"):
                if e.get(k):
                    wanted.add(e[k].lower())
    for o in links(bsp):
        il, param = o["input"].lower(), o["param"]
        if il == "setremotedestination" and param:
            wanted.add(param.strip().lower())
        elif il == "addoutput":
            m = re.match(r"\s*(target|landmark)[\s:]+(\S+)", param, re.I)
            if m:
                wanted.add(m.group(2).lower())
    out, seen = {}, set()
    for e in bsp.entities:
        n = e.get("targetname")
        if not n or n.lower() in seen:
            continue
        if e.get("classname") not in DESTINATION_CLASSES and n.lower() not in wanted:
            continue
        seen.add(n.lower())
        p = reader.entity_vec(e)
        out[n] = {"at": [round(p[0] * scale, 4), round(p[2] * scale - y0, 4), round(-p[1] * scale, 4)],
                  "yaw": round(reader.yaw_to_godot(reader.entity_yaw(e)), 3)}
    return out
