"""The right kind of free stand-in for originals the name table draws as the wrong thing (rules/models/kind_standins.tsv)."""
import functools
import os
import re

from . import modeldims, modelmap, propfit

FREE = {"CC0-1.0", "MIT", "public-domain"}
RULES = os.path.join(modelmap.RULES, "kind_standins.tsv")
REFITS = os.path.join(modelmap.RULES, "refit_standins.tsv")     # originals whose picks.tsv model leaves their box half empty


def rows(lib, path=RULES):
    """[(regex, [library record], longest side in metres or None)]. An id the library lacks, or that is denied or not free, raises."""
    out, deny = [], modelmap.denied()
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            rx, ids, *side = line.split("\t")
            row = []
            for i in ids.split(","):
                m = lib.get(i)
                if m is None or i in deny or m["licence"] not in FREE:
                    raise ValueError("%s: %s is %s" % (rx, i, "not in the library" if m is None else "denied" if i in deny else m["licence"]))
                row.append(m)
            out.append((re.compile(rx, re.I), row, float(side[0]) if side else None))
    return out


def drawn_side(size, m, model):
    """How much of the original's box its worst side fills once the game has fitted library record `m` into it (1 = all)."""
    got = propfit.fit(list(size), m["dims"], 90.0 * modelmap.match(size, m, model)[2], None)
    return (propfit.worst_side(size, got[0]) or 0.0) if got else 0.0


def choose(model, table, size=None):
    """(library record, longest side, quarter turns) `table` has for `model`, or None. `size` is its measured box, if any."""
    key = model.replace("models/", "", 1)
    row = next((r for r in table if r[0].search(key)), None)
    if row is None:
        return None
    if size and min(size) > 0.0:
        m = max(row[1], key=lambda r: drawn_side(size, r, model))
        scale, turns = modelmap.match(size, m, model)[1:]
        return m, round(scale * max(m["dims"]), 4), turns
    return (row[1][0], row[2], 0) if row[2] else None


@functools.lru_cache(maxsize=None)
def _shared(path=RULES):
    """The table against the art library, or [] on a machine without one (the name table then draws these)."""
    root = modelmap.library_root()
    if not os.path.isfile(os.path.join(root, "manifest.tsv")):
        return []
    return rows({m["id"]: m for m in modelmap.manifest(root)}, path)


def pick(model, measured, path=RULES):
    """A picks.tsv-shaped entry for `model` ({"size", "centre"} or None), or None when the table has nothing for it."""
    got = choose(model, _shared(path), measured and measured["size"])
    if got is None:
        return None
    m, side, turns = got
    centre = list(measured["centre"]) if measured else [0.0, 0.0, 0.0]
    base = centre[1] - measured["size"][1] / 2.0 if measured else 0.0
    sid = "lib/" + m["id"]
    return {"stand_in": sid, "size": side, "turns": turns, "centre": centre, "base": base,
            "row": dict({k: m[k] for k in ("source", "url", "author", "licence", "file")}, stand_in=sid)}
