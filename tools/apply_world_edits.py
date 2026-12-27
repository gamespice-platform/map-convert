#!/usr/bin/env python3 -P
"""Apply an in-game editor patch (worlds/<id>/<id>.edits.json) to a regenerated world manifest.

    tools/apply_world_edits.py <edits.json> <world.json>

The patch (format gs-world-edits, written by GameSpice Spawn's GSSpawnWorldPatch) holds set/remove/add ops on the
world's spawns, control_points, volumes and entities. An op finds its item by `match`, the identity a regen gives the
item back (a spawn's `at` and `classname`, a control point's `id`, a volume's or entity's `entity` and `classname`),
a prop's `model` and `at`;
trying `index` first, so a regen that reorders a list does not break it. The rules are GSSpawnWorldPatch.apply's:
applying is idempotent (a set already there, a removal already gone, an add already present count as already), and a
set whose item is gone is an error. A prop can be set or added, never removed: other records and the game document
name props by their index. Setting a prop's `phys` (or unsetting it, for a prop that stays put) also writes
`phys_edit`, which gsbsp/phys.py obeys over its own table from then on. Numbers within EPSILON are equal. Writes the world only when something changed;
prints `applied N already N`; exits 1 on any error (listed on stderr) without writing.
"""
import json
import sys

FORMAT = "gs-world-edits"
VERSION = 1
LISTS = ("spawns", "control_points", "volumes", "entities", "props")
# the converter rounds coordinates to 4 decimals
EPSILON = 0.0005


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def same(a, b):
    """JSON value equality: numbers within EPSILON, lists and dicts element by element."""
    if _num(a) and _num(b):
        return abs(float(a) - float(b)) <= EPSILON
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return len(a) == len(b) and all(k in b and same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def _matches(it, want):
    return all(f in it and same(it[f], v) for f, v in want.items())


def find(items, want, hint=-1):
    """Index in items of the dict every field of want matches, trying hint first; -1 when none (or want is empty)."""
    if not want:
        return -1
    if 0 <= hint < len(items) and isinstance(items[hint], dict) and _matches(items[hint], want):
        return hint
    for i, it in enumerate(items):
        if isinstance(it, dict) and _matches(it, want):
            return i
    return -1


def _prop_op(op):
    """The op with the `phys_edit` its `phys` stands for (or the `phys` its `phys_edit` does)."""
    op = dict(op, unset=list(op.get("unset", [])))
    field = "item" if op.get("op") == "add" else "set"
    new = dict(op.get(field, {}))
    if "phys_edit" in new:
        phys = new["phys_edit"]
    elif "phys" in new:
        phys = new["phys"]
    elif "phys" in op["unset"]:
        phys = False
    else:
        return op
    new.pop("phys", None)
    new["phys_edit"] = phys or False
    if phys:
        new["phys"] = phys
    elif "phys" not in op["unset"] and field == "set":
        op["unset"].append("phys")
    op[field] = new
    return op


def apply(world, patch):
    """Applies patch to world in place; returns (applied, already, errors)."""
    if patch.get("format") != FORMAT:
        return 0, 0, ["not a %s patch (format %s)" % (FORMAT, patch.get("format"))]
    if int(patch.get("version", 0)) > VERSION:
        return 0, 0, ["patch version %s is newer than %d" % (patch.get("version"), VERSION)]
    applied = already = 0
    errors, drops = [], {}
    for op in patch.get("ops", []):
        name = op.get("list", "")
        if name not in LISTS:
            errors.append("unknown list %s" % name)
            continue
        if not isinstance(world.get(name), list):
            world[name] = []
        items = world[name]
        if name == "props":
            if op.get("op") == "remove":
                errors.append("remove: a prop cannot be removed, other records name props by index")
                continue
            op = _prop_op(op)
        hint = int(op.get("index", -1))
        kind = op.get("op")
        if kind == "set":
            i = find(items, op.get("match", {}), hint)
            if i < 0:
                # already applied: the item now carries its identity with the set fields over it
                done = dict(op.get("match", {}), **op.get("set", {}))
                i = find(items, done, hint)
                if i >= 0 and not any(f in items[i] for f in op.get("unset", [])):
                    already += 1
                else:
                    errors.append("set: no %s item matches %s" % (name, json.dumps(op.get("match", {}), sort_keys=True)))
                continue
            it, changed = items[i], False
            for f, v in op.get("set", {}).items():
                if f not in it or not same(it[f], v):
                    it[f] = v
                    changed = True
            for f in op.get("unset", []):
                if f in it:
                    del it[f]
                    changed = True
            applied, already = (applied + 1, already) if changed else (applied, already + 1)
        elif kind == "remove":
            i = find(items, op.get("match", {}), hint)
            if i < 0:
                already += 1
            elif i not in drops.setdefault(name, set()):
                drops[name].add(i)
                applied += 1
        elif kind == "add":
            it = op.get("item", {})
            if find(items, it) >= 0:
                already += 1
            else:
                items.append(json.loads(json.dumps(it)))
                applied += 1
        else:
            errors.append("unknown op %s" % kind)
    for name, idx in drops.items():
        for i in sorted(idx, reverse=True):
            del world[name][i]
    return applied, already, errors


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    patch = json.load(open(argv[0]))
    world = json.load(open(argv[1]))
    applied, already, errors = apply(world, patch)
    for e in errors:
        print("%s: %s" % (argv[0], e), file=sys.stderr)
    if errors:
        sys.exit(1)
    if applied:
        with open(argv[1], "w") as f:
            json.dump(world, f, separators=(",", ":"), sort_keys=True)
    print("applied %d already %d" % (applied, already))


if __name__ == "__main__":
    main(sys.argv[1:])
