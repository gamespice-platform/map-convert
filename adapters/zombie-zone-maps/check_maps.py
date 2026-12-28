#!/usr/bin/env python3
"""Per-map checks of Zombie Zone's documents and drawn worlds (data only, no Godot), in the lines tools/map_queue.py reads.

    tools/check_maps.py [map ...] [--stores DIR]

`FAIL <map>: <kind> N; ...` is breakage, `known <map>: <kind> N; ...` a quality gap a refill agent can work off. Kinds:
spawns_few (fewer survivor spawns than the team), spawns_stacked (two within 0.5 m), spawns_in_solid (one inside an unrotated
visible box), starts_under_ground (a spawn, zombie start, post or cache on hidden
collision with the terrain a metre or more over it; `import_bsp.py --spawns` moves them), mode_bad, next_missing, no_end_area (exodus), no_zombie_spawns, world_missing, world_problems (check_worlds),
art_missing (a store model or PBR folder that is absent with no fallback); known: block_props (props drawn as blocks),
movers_nogeo, stores_unchecked. Whether a map plays is the game's job: examples/headless_maps.tscn -- --map=<id>.
"""
import collections
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
MODES = ("survival", "exodus")


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def inside(p, box):
    """Whether a person standing at p (feet) has their waist inside an unrotated solid box."""
    if box.get("kind") == "clip" or box.get("visible") is False or any(box.get(k) for k in ("yaw", "rot", "pitch", "roll", "tilt")):
        return False
    at, size = box.get("at"), box.get("size")
    point = (p[0], p[1] + 0.9, p[2])
    return all(abs(point[i] - at[i]) < size[i] / 2.0 - 0.05 for i in range(3))


def check_doc(doc, ids):
    fail = collections.Counter()
    spawns = [s["at"] for s in doc.get("spawns", {}).get("survivors", []) if not s.get("disabled")]
    fail["spawns_few"] = max(0, max(4, int(doc.get("survivors", 4))) - len(spawns))
    fail["spawns_stacked"] = sum(1 for i, a in enumerate(spawns) if any(sum((x - y) ** 2 for x, y in zip(a, b)) < 0.25 for b in spawns[:i]))
    boxes = doc.get("boxes", [])
    fail["spawns_in_solid"] = sum(1 for p in spawns if any(inside(p, b) for b in boxes))
    # Waist deep or deeper (import_bsp.DEEP_WATER): the survivor starts the round swimming.
    fail["spawns_in_water"] = sum(1 for p in spawns for w in doc.get("water", [])
                                  if abs(p[0] - w["at"][0]) <= w["size"][0] / 2 and abs(p[2] - w["at"][2]) <= w["size"][2] / 2
                                  and w["at"][1] - w["size"][1] / 2 - 0.5 <= p[1] < w["at"][1] + w["size"][1] / 2 - 0.9)
    if doc.get("terrain"):
        sys.path.append(HERE)
        import import_bsp
        kind = import_bsp.ground_kind(doc, import_bsp.doc_heightfield(doc))
        fail["starts_under_ground"] = sum(kind(p) == "buried" for p in spawns + doc.get("zombie_spawns", []) + doc.get("posts", []) + doc.get("caches", []))
    fail["mode_bad"] = int(doc.get("mode") not in MODES)
    fail["next_missing"] = int(bool(doc.get("next")) and doc["next"] not in ids)
    fail["no_end_area"] = int(doc.get("mode") == "exodus" and not doc.get("areas", {}).get("end"))
    fail["no_zombie_spawns"] = int(not doc.get("zombie_spawns"))
    return fail


def check_world(folder, map_id, stores):
    fail, known = collections.Counter(), collections.Counter()
    path = os.path.join(folder, map_id + ".json")
    if not os.path.isfile(path):
        fail["world_missing"] = 1
        return fail, known
    m = read(path)
    licence = m.get("licence", {})
    known["block_props"] = sum(1 for r in m.get("props", []) if "box" in r and not r.get("stand_in"))
    known["movers_nogeo"] = len(m.get("movers_without_geometry", []))
    if not os.path.isdir(stores):
        known["stores_unchecked"] = 1
        return fail, known
    for r in licence.get("model_stand_ins", []):
        if r.get("store_file") and not os.path.isfile(os.path.join(stores, "model-library", r["store_file"])):
            fail["art_missing"] += 1
    for r in licence.get("textures", []):
        name, fallback = str(r.get("file", "")), r.get("fallback_file")
        if fallback and os.path.isfile(os.path.join(folder, fallback)):
            continue
        if name.startswith("pbr/"):
            there = os.path.isdir(os.path.join(stores, "pbr-library", name[4:]))
        else:
            there = not name or any(os.path.isfile(os.path.join(folder, name + e)) for e in ("", ".webp", ".png", ".jpg"))
        fail["art_missing"] += int(not there)
    return fail, known


def world_problems():
    """{map: count} from check_worlds.py's `FAIL zz_world_<map>: ...` lines."""
    r = subprocess.run([sys.executable, "-P", os.path.join(HERE, "check_worlds.py")], capture_output=True, text=True, timeout=1200)
    found = collections.Counter()
    for line in r.stdout.splitlines():
        if line.startswith("FAIL zz_world_"):
            found[line[len("FAIL zz_world_"):].split(":")[0]] += 1
    if r.returncode and not found:
        sys.exit("check_maps: check_worlds.py broke: " + (r.stderr or r.stdout)[-600:])
    return found


def main(argv):
    args = argv[1:]
    stores = os.path.join(REPO, ".stores")
    if "--stores" in args:
        i = args.index("--stores")
        stores = args[i + 1]
        del args[i:i + 2]
    ids = [e["id"] for e in read(os.path.join(REPO, "provides.json"))["entries"] if e.get("kind") == "map"]
    worlds = world_problems()
    failed = 0
    for map_id in args or ids:
        doc = read(os.path.join(REPO, "maps", map_id + ".json"))
        fail, known = check_doc(doc, ids), collections.Counter()
        if doc.get("world"):
            world_fail, known = check_world(os.path.join(REPO, "world", doc["world"]), map_id, stores)
            fail += world_fail
        fail["world_problems"] = worlds.get(map_id, 0)
        for tag, counts in (("FAIL", fail), ("known", known)):
            text = "; ".join("%s %d" % (k, n) for k, n in sorted(counts.items()) if n)
            if text:
                # one line a map: map_queue keys lines by map, so a second would replace the first
                print("%s %s: %s" % (tag, map_id, text))
                failed += tag == "FAIL"
                break
    print("%d maps, %d failing" % (len(args or ids), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
