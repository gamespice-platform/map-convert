"""What climate a map is in, written as `environment.climate` at conversion: temperate, rainy, snowy, arid, tropical, coastal or indoor.

gs-weather's `core/gs_weather_climate.gd` makes the same guess at map load for maps converted before this; change both together.
A rule tier's `environment.climate` (or a hand edit of the converted manifest) wins over every guess.
"""

CLIMATES = ("temperate", "rainy", "snowy", "arid", "tropical", "coastal", "indoor")

# [text, climate, points]. A text starting "^" must start a word.
SKY_WORDS = (
    ("snow", "snowy", 3), ("glacier", "snowy", 3), ("alpine", "snowy", 3), ("winter", "snowy", 3), ("arctic", "snowy", 3), ("borealis", "snowy", 3),
    ("dust", "arid", 3), ("desert", "arid", 3), ("badlands", "arid", 3), ("goldrush", "arid", 2), ("wasteland", "arid", 1),
    ("jungle", "tropical", 3), ("^rain", "rainy", 3), ("^storm", "rainy", 3),
    ("tides", "coastal", 2), ("ocean", "coastal", 2), ("island", "coastal", 2), ("coast", "coastal", 2), ("strand", "coastal", 2), ("beach", "coastal", 2),
)
NAME_WORDS = (
    ("snow", "snowy", 3), ("winter", "snowy", 3), ("^ice", "snowy", 3), ("frost", "snowy", 3), ("arctic", "snowy", 3), ("alpine", "snowy", 3),
    ("glacier", "snowy", 3), ("boreas", "snowy", 3),
    ("^dust", "arid", 2), ("desert", "arid", 3), ("sahara", "arid", 3), ("^mesa", "arid", 2),
    ("jungle", "tropical", 3), ("tropic", "tropical", 3), ("aztec", "tropical", 2), ("jurassic", "tropical", 2),
    ("beach", "coastal", 2), ("island", "coastal", 2), ("coast", "coastal", 2), ("harbor", "coastal", 2), ("harbour", "coastal", 2),
    ("docks", "coastal", 2), ("ocean", "coastal", 2), ("resort", "coastal", 2),
    ("^rain", "rainy", 3), ("^storm", "rainy", 3),
    ("indoor", "indoor", 3), ("underground", "indoor", 3), ("bunker", "indoor", 2), ("bedroom", "indoor", 3), ("garage", "indoor", 2),
)
# A prop is one point, never enough alone: a cactus in a pot stands in a bank lobby as well as in a desert.
PROP_WORDS = (("palm", "tropical", 1), ("cactus", "arid", 1), ("snow", "snowy", 1), ("de_dust", "arid", 1))
ORDER = ("snowy", "arid", "tropical", "rainy", "coastal", "indoor")  # which climate wins a tie, strongest first
NEEDED = 2  # the points a climate needs before a map stops being temperate
_MARKS = "_-/.\\"


def detect(doc, name=""):
    """The climate of a converted map's manifest `doc`; `name` is the map's id."""
    env = _dict(doc.get("environment"))
    declared = str(env.get("climate", "")).lower()
    if declared in CLIMATES:
        return declared
    fell = _precipitation(doc)
    if fell:
        return fell
    lighting = _dict(doc.get("lighting"))
    sky = str(lighting.get("sky_name", _dict(env.get("sky")).get("name", ""))).lower()
    if "space" in sky:
        return "indoor"
    points = {}
    _match_words(sky, SKY_WORDS, points)
    names = " ".join([name, str(doc.get("id", "")), str(doc.get("name", ""))]).lower()
    _match_words(names, NAME_WORDS, points)
    _ground(doc, points)
    _props(doc, points)
    _fog(lighting.get("fog", env.get("fog")), points)
    best, most = "temperate", NEEDED - 1
    for climate in ORDER:
        if points.get(climate, 0) > most:
            best, most = climate, points[climate]
    return best


def _dict(value):
    return value if isinstance(value, dict) else {}


def _add(points, climate, amount):
    points[climate] = points.get(climate, 0) + amount


def _spaced(text):
    for mark in _MARKS:
        text = text.replace(mark, " ")
    return text


def _match_words(text, table, points):
    """Each climate gains the best of its matching words once, however many match."""
    words = " " + _spaced(text)
    found = {}
    for needle, climate, amount in table:
        if needle.startswith("^"):
            needle = " " + needle[1:]
        # "de_dust" is one thing: a needle with a mark in it is read from the text as written.
        if needle in words or ("_" in needle and needle in text):
            found[climate] = max(found.get(climate, 0), amount)
    for climate, amount in found.items():
        _add(points, climate, amount)


def _precipitation(doc):
    """What the map itself rains or snows (`func_precipitation`), or empty."""
    rain = snow = 0
    entities = doc.get("entities")
    for entry in entities if isinstance(entities, list) else []:
        entity = _dict(entry)
        if str(entity.get("classname", "")) != "func_precipitation":
            continue
        try:
            kind = int(float(str(_dict(entity.get("keys", entity)).get("preciptype", "0"))))
        except ValueError:
            kind = 0
        if kind in (1, 3, 7):
            snow += 1
        elif kind in (0, 4, 6):
            rain += 1
    if not rain and not snow:
        return ""
    return "snowy" if snow >= rain else "rainy"


def _ground(doc, points):
    """How much of the map is snow, ice, sand or water, by its surfaces' or boxes' materials."""
    surfaces = doc.get("surfaces", doc.get("boxes"))
    if not isinstance(surfaces, list):
        return
    shares = {"snow": 0.0, "sand": 0.0, "water": 0.0}
    total = 0.0
    for entry in surfaces:
        surface = _dict(entry)
        weight = float(surface.get("index_count", 0.0))
        size = surface.get("size")
        if isinstance(size, list) and len(size) == 3:
            weight = float(size[0]) * float(size[2])
        total += weight
        for word in _spaced(str(surface.get("material", surface.get("mat", ""))).lower()).split():
            if word.startswith("snow") or word == "ice":
                shares["snow"] += weight
            elif word.startswith("sand") and not word.startswith(("sandst", "sandb")):
                shares["sand"] += weight
            elif word.startswith("water"):
                shares["water"] += weight
            else:
                continue
            break
    if total <= 0.0:
        return
    snow, sand = shares["snow"] / total, shares["sand"] / total
    if snow >= 0.15:
        _add(points, "snowy", 4)
    elif snow >= 0.05:
        _add(points, "snowy", 1)
    if sand >= 0.3:
        _add(points, "arid", 3)
    elif sand >= 0.1:
        _add(points, "arid", 1)
    if shares["water"] / total >= 0.15:
        _add(points, "coastal", 1)


def _props(doc, points):
    props = doc.get("props")
    if not isinstance(props, list):
        return
    models = dict.fromkeys(str(_dict(p).get("model", _dict(p).get("id", ""))).lower() for p in props)
    _match_words(" ".join(models), PROP_WORDS, points)


def _fog(fog, points):
    """A warm, sandy fog is one point towards arid: enough only beside another sign."""
    if isinstance(fog, list):
        fog = fog[0] if fog else {}
    colour = _dict(fog).get("colour")
    if isinstance(colour, list) and len(colour) >= 3 and float(colour[0]) - float(colour[2]) > 0.15:
        _add(points, "arid", 1)
