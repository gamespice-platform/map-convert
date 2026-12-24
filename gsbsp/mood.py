"""A light_environment nobody set, and what the sky says instead.

A mapper who never opened the light_environment compiles with the editor's defaults: white 255
255 255 at 200, angles 0 0 0 (a sun on the horizon), ambient white. The lightmap carries the real
light, but a renderer that reads the entity draws a white noon sun over a dusk map. When the entity
is exactly that default, the sky's name is the only statement the author made, so it picks a mood.

`live` is for a map with no usable bake, where the renderer's sun and ambient are all the light there is. `_light` is what vrad
compiled with, not a level to draw at: a noon sun over a white ambient lands at twice what a bake does and burns pale floors out.
"""

# Sky-name patterns, first match wins. sun: colour, brightness, pitch, yaw; amb: ambient colour;
# top: sky zenith; fog: horizon haze colour, start, end (map units), max density.
MOODS = (
    (("night", "dark", "space", "star", "borealis"), {
        "sun": ([0.45, 0.55, 0.85], 40.0, -35.0, 35.0), "amb": [0.14, 0.17, 0.28],
        "top": [0.03, 0.05, 0.12], "fog": ([0.08, 0.1, 0.18], 4000.0, 30000.0, 0.5)}),
    (("hav", "dusk", "sunset", "day03", "day01_09", "day02_09", "twilight"), {
        "sun": ([1.0, 0.58, 0.32], 90.0, -14.0, 215.0), "amb": [0.34, 0.31, 0.42],
        "top": [0.2, 0.2, 0.38], "fog": ([0.78, 0.52, 0.42], 3000.0, 26000.0, 0.55)}),
)


def is_editor_default(sun):
    """True when `sun` (the manifest's sun block) is the unedited light_environment."""
    if not sun:
        return False
    col, amb = sun.get("colour"), sun.get("ambient_colour")
    return (col is not None and all(c > 0.99 for c in col) and abs(sun.get("brightness", 0) - 200.0) < 1.0
            and amb is not None and all(c > 0.99 for c in amb)
            and not sun.get("yaw_src") and not sun.get("pitch_src"))


def mood_for(sky_name):
    n = (sky_name or "").lower()
    for keys, mood in MOODS:
        if any(k in n for k in keys):
            return mood
    return None


def resolve(lighting):
    """Rewrites `lighting` in place when its sun is the editor default and the sky names a mood;
    the original numbers stay under sun["editor_default"] so nothing is hidden. Returns it."""
    sun = lighting.get("sun")
    mood = mood_for(lighting.get("sky_name", ""))
    if mood is None or not is_editor_default(sun):
        return lighting
    col, bright, pitch, yaw = mood["sun"]
    sun.update({"editor_default": True, "colour": list(col), "brightness": bright,
                "pitch_src": pitch, "yaw_src": yaw, "ambient_colour": list(mood["amb"])})
    lighting["sky_top"] = list(mood["top"])
    if "fog" not in lighting:
        colour, start, end, density = mood["fog"]
        lighting["fog"] = {"enabled": True, "colour": list(colour), "start": start, "end": end,
                           "max_density": density}
    return lighting


# What a renderer makes of the block (gs-lighting): sun energy sqrt(brightness / SUN_UNIT) in SUN_RANGE, ambient at AMBIENT_SHARE.
SUN_UNIT, SUN_RANGE, AMBIENT_SHARE = 200.0, (0.35, 2.0), 0.8
# The most light a surface facing the sun of an unbaked map gets, 1 being its own colour.
LIVE_LEVEL = 1.05
# Dimming takes from the sun first: a wall the sun misses has only the ambient, and keeps up to this much of it.
LIVE_AMBIENT = 0.8
# An unbaked map that names no sun: afternoon light, already within LIVE_LEVEL.
LIVE_SUN = {"colour": [1.0, 0.96, 0.9], "brightness": 64.0, "pitch_src": -55.0, "yaw_src": -35.0, "ambient_colour": [0.5, 0.52, 0.56]}
CLEAR_TOP = [0.36, 0.55, 0.82]
# Fog that starts at the eye and is solid within this share of the map's width hides the map: it is held to FOG_CAP.
FOG_REACH, FOG_CAP = 0.15, 0.6


def live(lighting):
    """Bounds the light of a map with no bake in place, sun plus ambient, to LIVE_LEVEL, with a default sun if it names none and
    a zenith if it has none. Only ever dims, and once: the entity's numbers stay under sun["unbaked"]. Returns `lighting`."""
    sun = lighting.setdefault("sun", {})
    if "colour" not in sun and "brightness" not in sun:
        sun.update({k: (list(v) if isinstance(v, list) else v) for k, v in LIVE_SUN.items() if k not in sun})
        sun["default"] = True
    colour, ambient = sun.get("colour", [1.0, 1.0, 1.0]), sun.get("ambient_colour", LIVE_SUN["ambient_colour"])
    energy = min(max((max(sun.get("brightness", SUN_UNIT), 0.0) / SUN_UNIT) ** 0.5, SUN_RANGE[0]), SUN_RANGE[1])
    level = energy * max(colour) + AMBIENT_SHARE * max(ambient)
    if level > LIVE_LEVEL and "unbaked" not in sun:
        peak = max(ambient)
        fill = max(LIVE_LEVEL / level, min(1.0, LIVE_AMBIENT / peak)) if peak > 0 else 1.0
        k = max(LIVE_LEVEL - AMBIENT_SHARE * peak * fill, 0.0) / (energy * max(colour))
        sun["unbaked"] = {"brightness": sun.get("brightness"), "ambient_colour": sun.get("ambient_colour")}
        sun["brightness"] = round(SUN_UNIT * (energy * k) ** 2, 3)
        sun["ambient_colour"] = [round(c * fill, 4) for c in ambient]
    if "sky_top" not in lighting:
        lighting["sky_top"] = list((mood_for(lighting.get("sky_name", "")) or {"top": CLEAR_TOP})["top"])
    return lighting


def thin_fog(lighting, width):
    """Fog that starts at the eye and is solid within FOG_REACH of the map's `width` (map units) hides the map. Under an
    editor-default sun, whose light `resolve` already takes from the sky's mood, the fog is the editor's too and becomes the
    mood's own (surf_legends: 192 grey, solid at 2700 units of 28,000); else it is held to FOG_CAP. The entity's numbers
    stay under fog["editor_default"]. Idempotent. Returns `lighting`."""
    fog = lighting.get("fog") or {}
    if (not fog.get("enabled") or fog.get("start", 0.0) > 0.0 or not 0.0 < fog.get("end", 0.0) < FOG_REACH * width):
        return lighting
    mood = mood_for(lighting.get("sky_name", ""))
    if mood is not None and (lighting.get("sun") or {}).get("editor_default"):
        colour, start, end, density = mood["fog"]
        was = {k: fog[k] for k in ("start", "end", "colour") if k in fog}
        fog.update({"colour": list(colour), "start": start, "end": end, "max_density": density, "editor_default": was})
    elif fog.get("max_density", 1.0) > FOG_CAP:
        fog["max_density"] = FOG_CAP
    return lighting
