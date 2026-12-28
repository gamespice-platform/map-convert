"""Team barriers: brushes solid to one team only, as records for the manifest's `barriers`.

`func_respawnroomvisualizer` stops the team its spawn room does not belong to, `func_team_wall` and `func_teamblocker`
stop the team they name. The world never carries them (a hull would stop everyone); gs-map builds one body per record on
the layer of the team it stops, so a barrier costs nothing per tick.

`stops` is the engine's team number: 2 red / Allies, 3 blue / Axis, 0 nobody yet. `room` is the entity of the
visualizer's spawn room, whose `SetTeam` input re-aims it."""

from . import reader, units as _units

ROOM = "func_respawnroom"
VISUALIZER = "func_respawnroomvisualizer"
# class -> the key naming the team it stops
WALLS = {"func_team_wall": "blockteam", "func_teamblocker": "teamnum"}
OTHER = {2: 3, 3: 2}
SPAWNS = ("info_player_teamspawn",)


def _team(e, key):
    low = {k.lower(): v for k, v in e.items() if isinstance(v, str)}
    try:
        return int(float(low.get(key.lower(), "0").split()[0]))
    except (ValueError, IndexError):
        return 0


def _model(e):
    m = str(e.get("model", ""))
    return int(m[1:]) if m.startswith("*") and m[1:].isdigit() else None


def _inside(bsp, mi, off, at):
    return any(all(nx * at[0] + ny * at[1] + nz * at[2] <= d + 0.1 for nx, ny, nz, d in bsp.brush_planes(bi, off))
               for bi in bsp.model_brushes(mi) if bi < len(bsp.brushes))


def room_team(bsp, ei):
    """A spawn room's team: its own `TeamNum`, or that of a spawn point standing inside it (the engine's rule)."""
    e = bsp.entities[ei]
    team = _team(e, "TeamNum")
    if team in OTHER:
        return team
    mi = _model(e)
    if mi is None or not 0 < mi < len(bsp.models):
        return 0
    off = reader.entity_vec(e)
    for s in bsp.entities:
        if s.get("classname") in SPAWNS and _team(s, "TeamNum") in OTHER and _inside(bsp, mi, off, reader.entity_vec(s)):
            return _team(s, "TeamNum")
    return 0


def barriers(bsp, scale=_units.VISUAL, y0=0.0):
    """One record per team barrier: which team it stops, whether it starts off, and its brushes as plane lists
    (n.p <= d inside, metres, Godot axes)."""
    rooms = {}
    for i, e in enumerate(bsp.entities):
        if e.get("classname") == ROOM and e.get("targetname"):
            rooms.setdefault(e["targetname"].lower(), i)            # the engine takes the first of a name
    out = []
    for i, e in enumerate(bsp.entities):
        cls, mi = e.get("classname", ""), _model(e)
        if (cls != VISUALIZER and cls not in WALLS) or mi is None or not 0 < mi < len(bsp.models):
            continue
        room = None
        if cls == VISUALIZER:
            low = {k.lower(): v for k, v in e.items()}
            if str(low.get("solid_to_enemies", "1")).strip() == "0":
                continue
            room = rooms.get(str(low.get("respawnroomname", "")).lower())
            if room is None:
                continue                                            # no room, no owner: the engine lets everyone through
            stops = OTHER.get(room_team(bsp, room), 0)
        else:
            stops = _team(e, WALLS[cls])
            stops = stops if stops in OTHER else 0
        off = reader.entity_vec(e)
        brushes = [[[round(nx, 6), round(nz, 6), round(-ny, 6), round(d * scale - nz * y0, 5)]
                    for nx, ny, nz, d in bsp.brush_planes(bi, off)]
                   for bi in sorted(bsp.model_brushes(mi)) if bi < len(bsp.brushes)]
        if not brushes:
            continue
        rec = {"entity": i, "model": mi, "classname": cls, "targetname": e.get("targetname", ""), "stops": stops,
               "disabled": _team(e, "startdisabled") == 1, "brushes": brushes}
        if room is not None:
            rec["room"] = room
        if e.get("parentname"):
            rec["parentname"] = e["parentname"]
        out.append(rec)
    return out
