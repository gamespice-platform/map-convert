#!/usr/bin/env python3
"""Which entity classes, inputs and outputs the converted maps use, and what becomes of each.

    python3 -P tools/io_inventory.py --write DOC_ROOT...

DOC_ROOT is a folder with the converter's intermediate files (`*.doc.json`). The result is
`docs/entity-io-inventory.md`. A state comes from three places, in this order: the curated row
in `rules/io_status.tsv`, the runtime's own component tables (`gsbsp/inputs.py` reads them from
gs-map, so set GS_MAP_DIR to the checkout you mean), and the treatment in `gsbsp/classes.tsv`.
"""

import argparse
import collections
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gsbsp import classes, fidelity, inputs  # noqa: E402

STATUS = ROOT / "rules" / "io_status.tsv"
DOC = ROOT / "docs" / "entity-io-inventory.md"
GAMES = ("tf", "dod", "cs", "other")
STATES = ("works", "partial", "dropped", "not needed")
TF = {"team_control_point", "item_teamflag", "info_player_teamspawn", "func_respawnroom", "team_round_timer",
      "func_regenerate", "func_capturezone"}
CS = {"info_player_terrorist", "info_player_counterterrorist"}
PLAYER = ("!activator", "!caller", "!player")


def game_of(names):
    if "info_player_axis" in names or any(c.startswith("dod_") for c in names):
        return "dod"
    if names & TF:
        return "tf"
    return "cs" if names & CS else "other"


def curated(path=STATUS):
    """{class or prefix*: (state, today, proof)}; a wrong state is an error, not a silent row."""
    out = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        c = line.split("\t")
        if len(c) != 4 or c[1] not in STATES:
            raise ValueError("%s:%d: %r" % (path, n, line))
        out[c[0]] = tuple(c[1:])
    return out


def load(roots):
    """{map: entities}; the first copy of a map wins."""
    maps = {}
    for root in roots:
        for f in sorted(Path(root).rglob("*.doc.json")):
            mid = f.name[:-len(".doc.json")]
            if mid not in maps:
                maps[mid] = json.loads(f.read_text(encoding="utf-8"))["entities"]
    return maps


def targets(ents, names, entity, target):
    """The entities one connection reaches: by name, by trailing `*`, or by class."""
    t = target.lower()
    if t == "!self":
        return [entity]
    if t.endswith("*"):
        return [e for n, l in names.items() if n.startswith(t[:-1]) for e in l]
    return names.get(t) or [e for e in ents if e["classname"].lower() == t]


def count(maps):
    used = collections.defaultdict(collections.Counter)
    sent, raised = collections.defaultdict(set), collections.defaultdict(set)
    games = collections.Counter()
    for mid, ents in maps.items():
        g = game_of({e["classname"] for e in ents})
        games[g] += 1
        names = collections.defaultdict(list)
        for e in ents:
            if e.get("targetname"):
                names[e["targetname"].lower()].append(e)
        for c in {e["classname"].lower() for e in ents}:
            used[c][g] += 1
        for e in ents:
            for o in e["outputs"]:
                raised[(e["classname"].lower(), o["output"].lower())].add(mid)
                if o["target"].lower() in PLAYER:
                    sent[("(the player)", o["input"].lower())].add(mid)
                    continue
                for c in {x["classname"].lower() for x in targets(ents, names, e, o["target"])}:
                    sent[(c, o["input"].lower())].add(mid)
    return games, used, sent, raised


def state_of(cls, table, missing):
    """(state, today, proof) of one class. `missing`: inputs maps send it that nothing answers."""
    row = table.get(cls) or next((v for k, v in table.items() if k.endswith("*") and cls.startswith(k[:-1])), None)
    if row:
        return row
    kind, meaning, _how = classes.treatment(cls)
    comp = fidelity.runtime_component(cls)
    if kind is None:
        return "dropped", "Nobody has decided about this class.", "-"
    if comp != "GSMapEntity":
        code = "`%s`" % comp
        if missing:
            return "partial", "Runs in the map's logic, but ignores %s." % ", ".join(sorted(missing)), code
        return "works", "Runs in the map's logic.", code
    if kind == "dropped":
        return "dropped", meaning.partition(" -- ")[2] or meaning, "`classes.tsv`"
    if kind == "data":
        return "dropped", "Kept as data; nothing runs it.", "`classes.tsv`"
    today = "Converted as %s." % {"world": "world geometry", "drawn": "geometry that is not solid", "point": "a point of data",
                                  "mover": "a moving part", "volume": "a volume"}[kind]
    if missing:
        return "partial", today + " Ignores %s." % ", ".join(sorted(missing)), "`classes.tsv`"
    return "works", today, "`classes.tsv`"


def render(maps, table):
    games, used, sent, raised = count(maps)
    missing = collections.defaultdict(set)
    for (cls, name) in sent:
        if cls != "(the player)" and name not in inputs.implemented(cls):
            missing[cls].add(name)
    rows = {c: state_of(c, table, missing[c]) for c in used}
    tally = collections.Counter(r[0] for r in rows.values())
    out = ["# Entities, inputs and outputs of the converted maps", "",
           "Generated by `tools/io_inventory.py`; edit `rules/io_status.tsv`, not this file. It counts %d maps: %d for Team Fortress 2, "
           "%d for Day of Defeat: Source, %d for Counter-Strike: Source and %d others. A number in a table is how many maps use the thing."
           % (len(maps), games["tf"], games["dod"], games["cs"], games["other"]), "",
           "The state is read from code: `works` means the converter or the runtime handles the class, not that every map was played. "
           "The proof column names the component or the test. A `-` means nothing tests it yet.", "",
           "| State | Classes |", "|---|---:|"]
    out += ["| %s | %d |" % (s, tally[s]) for s in STATES]
    out += ["", "## Classes", "", "| Class | TF2 | DoD:S | CS:S | Other | State | What happens today | Proof |",
            "|---|---:|---:|---:|---:|---|---|---|"]
    key = lambda c: (-(used[c]["tf"] + used[c]["dod"]), -sum(used[c].values()), c)
    for c in sorted(used, key=key):
        out.append("| `%s` | %s | %s | %s |" % (c, " | ".join(str(used[c][g] or "") for g in GAMES), rows[c][0],
                                                " | ".join(rows[c][1:])))
    out += ["", "## Inputs nothing answers", "", "| Input | Maps |", "|---|---:|"]
    lost = [(k, m) for k, m in sent.items() if k[0] != "(the player)" and k[1] in missing[k[0]]]
    out += ["| `%s.%s` | %d |" % (c, n, len(m)) for (c, n), m in sorted(lost, key=lambda x: (-len(x[1]), x[0]))]
    out += ["", "## Outputs maps connect", "", "| Output | Maps |", "|---|---:|"]
    out += ["| `%s.%s` | %d |" % (c, n, len(m)) for (c, n), m in sorted(raised.items(), key=lambda x: (-len(x[1]), x[0]))]
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("roots", nargs="+")
    p.add_argument("--write", action="store_true", help="write %s" % DOC.relative_to(ROOT))
    a = p.parse_args(argv)
    maps = load(a.roots)
    if not maps:
        print("no *.doc.json under %s" % " ".join(a.roots), file=sys.stderr)
        return 1
    text = render(maps, curated())
    if a.write:
        DOC.write_text(text, encoding="utf-8")
        print("%s: %d maps, %d lines" % (os.path.relpath(DOC), len(maps), text.count("\n")))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
