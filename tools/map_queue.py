#!/usr/bin/env python3
"""The work queue of the per-map refill agents: every map of one game's maps repositories (`--game` or $MAP_QUEUE_GAME, default fc), ranked from data that already exists, with claims that are safe under many agents.

    tools/map_queue.py next <agent>              claim the top open map (again: the one you already hold) and print its problems
    tools/map_queue.py claim <map> <agent>       claim one map; repeating it renews the claim (the heartbeat)
    tools/map_queue.py release <map> <agent>     give it back unfinished
    tools/map_queue.py done <map> <agent> --commit SHA [--note T] | --blocked WHY
                                                 --commit is refused while the newest roam saw under MIN_COVERAGE % of the floor, or there is none
    tools/map_queue.py roam-ok <map>             that check alone (exit 1 and the reason), to run before a push
    tools/map_queue.py next <agent> --systemic   the one converter-defect slot (only one holder at a time; done with `done <key> ...`)
    tools/map_queue.py status [--top N] [--post] totals, holders and the top of the queue; --post notes them on one Nightly item
    tools/map_queue.py show <map> | systemic     one map's problems | the defects shared by many maps
    tools/map_queue.py refresh [--no-run]        re-run the repositories' checks and re-rank (minutes; --no-run reuses the last logs)

A defect that hits `--systemic-min` maps or more is a converter or table defect: it goes on the systemic list and adds nothing to any map's score, so 40 agents never fix one thing 40 times. Sources: each repository's tools/check_*.py (run as gamedev, else the source-map checks are silently skipped), its tools/*_known.json held breakage, open RsiFinding rows, the roam reports and judge verdicts under screenshots/map_roam, and the verdicts of the game's Nightly roam review item. State: $MAP_QUEUE_DIR, else one folder per game (claims under one flock, written by rename).
"""
import argparse
import fcntl
import glob
import json
import os
import pwd
import re
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import map_progress  # noqa: E402

FLEET_STATE = "/home/christian/claude/fleet/state/"


def game_config(repos, suffix, checkouts, item):
    # `checkouts` keeps one game's roams out of another's ranking: two games can both have a map id.
    return {"repos": repos, "state": FLEET_STATE + "map-queue" + suffix, "review": "map-roams" + suffix, "checkouts": checkouts, "item": item,
            "rsi": "fc-%maps/%" if not suffix else repos[0] + "/%"}


GAMES = {
    "fc": game_config(("fc-dm-maps", "fc-surf-dm-maps"), "", "*", "map-conversion-routine"),
    "airdrift": game_config(("airdrift-maps",), "-airdrift", "game-airdrift*", "map-setup-airdrift"),
    "playlot": game_config(("playlot-maps",), "-playlot", "game-playlot*", "map-setup-playlot"),
    "zombie": game_config(("zombie-zone-maps",), "-zz", "game-zombie-zone*", "zz-map-refill-1"),
}
# Checks that print `<map>: <problem>` instead of the FAIL/known lines.
PLAIN_CHECKS = ("check_worlds", "check_store_stamps")
ROOT = os.environ.get("GS_GODOT_ROOT", "/home/gamedev/godot")
NIGHTLY_SQL = os.environ.get("NIGHTLY_SQL", "/home/christian/claude/fleet/bin/nightly-sql.sh")
ROAM_ROOTS = os.environ.get("MAP_ROAM_ROOTS", "/home/christian/claude/wt:/home/christian/wt:/home/gamedev/wt")
SKIP_CHECKS = ("check_packs",)  # needs a staged pack folder; stage_packs.sh runs it at publish time
SYSTEMIC_SLOT = "__systemic__"
TTL_H = 4.0
# Percent of the walkable samples a map's newest converted roam must have seen: below it the flags and the judge speak for part of the map only.
MIN_COVERAGE = 80.0
# Coverage is a share of the floor a spawn leads to. Under this % of all floor, with an island left out that is bigger than what was reached, the roam saw a
# corner of the map (gs-game docs/map-roam.md, Hollow roam). Roofs and hill tops alone never make one, and surf islands are joined by ramps nobody walks.
MIN_REACHED = 25.0
GAME = REPOS = STATE = None


def use_game(name):
    global GAME, REPOS, STATE
    if name not in GAMES:
        sys.exit("map_queue: unknown game %s (one of %s)" % (name, ", ".join(GAMES)))
    GAME = GAMES[name]
    REPOS = GAME["repos"]
    STATE = Path(os.environ.get("MAP_QUEUE_DIR") or GAME["state"])
LINE = re.compile(r"^(FAIL|known)\s+([\w.\-]+):\s*(.*)$")
KIND = re.compile(r"(?:^|;)\s*([a-z_]+) (\d+)")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


# ---- gathering ----

def parse_check(text):
    """{map: {kind: (count, held)}} from the `FAIL <map>: ...; kind N` / `known <map>: ...` lines every per-map check prints."""
    out = {}
    for line in text.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        kinds = KIND.findall(m.group(3)) or [("fail", "1")]
        out[m.group(2)] = {k: (int(n), m.group(1) == "known") for k, n in kinds}
    return out


def parse_plain(text, maps):
    """{map: {"fail": (lines, False)}} from `<map>: <problem>` lines; only names that are maps count."""
    out = defaultdict(int)
    for line in text.splitlines():
        mid, sep, _ = line.partition(": ")
        if sep and mid in maps:
            out[mid] += 1
    return {m: {"fail": (n, False)} for m, n in out.items()}


def map_ids(repo):
    """The repository's maps.json ids, else one per maps/*.json document."""
    path = os.path.join(ROOT, repo, "maps.json")
    if os.path.exists(path):
        return [m["id"] for m in load(path, {}).get("maps", [])]
    return sorted(Path(p).stem for p in glob.glob(os.path.join(ROOT, repo, "maps", "*.json")))


def parse_props(text):
    """{map: {column: number}} from the two tables check_props prints."""
    out, cols = defaultdict(dict), None
    for line in text.splitlines():
        f = line.split()
        if not f:
            cols = None
        elif f[0] == "map":
            cols = f[1:]
        elif cols and len(f) >= len(cols):
            for name, value in zip(cols, f[1:]):
                if value.isdigit() and name != "causes":
                    out[f[0]][name] = int(value)
    return dict(out)


def run_checks(logs):
    prefix = []
    if pwd.getpwuid(os.getuid()).pw_name != "gamedev":
        prefix = ["sudo", "-n", "-u", "gamedev"]
    jobs = []
    for repo in REPOS:
        for c in sorted(glob.glob(os.path.join(ROOT, repo, "tools", "check_*.py"))):
            name = Path(c).stem
            if name not in SKIP_CHECKS:
                jobs.append((repo, name, c))

    def one(job):
        repo, name, script = job
        cmd = prefix + ["env", "HOME=/home/gamedev", "PYTHONDONTWRITEBYTECODE=1", "timeout", "1800", "python3", "-P", script]
        r = subprocess.run(cmd, cwd=os.path.join(ROOT, repo), capture_output=True, text=True, errors="replace")
        (logs / ("%s.%s.log" % (repo, name))).write_text(r.stdout + r.stderr + "\nrc=%d\n" % r.returncode, encoding="utf-8")

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, jobs))


def rsi_rows():
    sql = "select subject, code from RsiFinding where status='open' and severity='error' and subject like '%s'" % GAME["rsi"]
    r = subprocess.run([NIGHTLY_SQL, sql], capture_output=True, text=True, timeout=120)
    if r.returncode:
        sys.exit("map_queue: RsiFinding read failed: " + r.stderr[-300:])
    return json.loads(r.stdout)


def review_verdicts():
    r = subprocess.run(["nightly", "review", "open", GAME["review"], "--json"], capture_output=True, text=True, timeout=60)
    try:
        return {x["weapon"]: x.get("note", "") for x in json.loads(r.stdout) if x.get("verdict") == "wrong"}
    except (ValueError, KeyError, TypeError):
        return {}


def roams():
    """{map: {flags, defects, ready}} from the newest converted-variant report and judge verdict."""
    roots = map_progress.roam_roots(ROOT, ROAM_ROOTS)
    out = {}
    for (mid, variant), row in map_progress.roam_reports(roots, GAME["checkouts"]).items():
        if variant == "converted":
            out[mid] = {"flags": row["flags"], "coverage": row["coverage_pct"]}
    paths = [p for root in roots for p in glob.glob(os.path.join(root, GAME["checkouts"], "screenshots", "map_roam", "*", "judge", "verdict.json"))]
    for path in sorted(paths, key=os.path.getmtime):
        v = load(path, {})
        mid = os.path.basename(os.path.dirname(os.path.dirname(path)))
        clips = [c for p in v.get("streak", []) for c in p.get("clips", [])]
        out.setdefault(mid, {}).update(ready=bool(v.get("production_ready")), defects=clips[-1].get("defects", 0) if clips else 0, verdict=path)
    return out


def hollow(mid, row):
    return (not mid.startswith("surf_") and row["reached_pct"] is not None and row["reached_pct"] < MIN_REACHED
            and row["cut_off"] > (row["walkable"] or 0))


def low_coverage(coverage):
    return coverage is not None and coverage < MIN_COVERAGE


def roam_problem(mid):
    """Why the newest converted roam of `mid` does not support calling the map done, or ""."""
    row = map_progress.roam_reports(map_progress.roam_roots(ROOT, ROAM_ROOTS), GAME["checkouts"], mid).get((mid, "converted"))
    if not row or row["coverage_pct"] is None:
        return ("no roam report of %s is readable here: run the game's tools/map_roam.sh --maps %s and copy its report.json to the game "
                "checkout's screenshots/map_roam/%s/" % (mid, mid, mid))
    if low_coverage(row["coverage_pct"]):
        return ("the newest roam of %s (in %s) saw %.1f%% of its floor, under %d%%: read `unseen` in report.json and coverage.png, fix the cause "
                "and roam again" % (mid, row["repo"], row["coverage_pct"], MIN_COVERAGE))
    if hollow(mid, row):
        return ("the newest roam of %s (in %s) got to %.1f%% of its floor from the spawns, under %d%%, so its coverage is of a corner of the map: read "
                "`cut_off` in report.json, open what cuts it (a door baked shut, a missing ladder or teleport) and roam again"
                % (mid, row["repo"], row["reached_pct"], MIN_REACHED))
    return ""


def rank(maps, checks, props, known, rsi, roam, wrong, systemic_min):
    """(rows, systemic) from the gathered data.

    maps: {id: repo}; checks: {(repo, check): parse_check}; props: parse_props over all repos;
    known: {name: {map: value}} held lists (texture_gate, wants_pick, io); rsi: rows of subject and code; roam: roams();
    wrong: {map: note}.
    """
    probs = {m: [] for m in maps}
    shared = defaultdict(lambda: defaultdict(int))  # systemic key -> {map: count}

    def add(mid, score, text):
        if mid in probs:
            probs[mid].append((score, text))

    for (repo, check), found in checks.items():
        per_kind = defaultdict(list)
        for mid, kinds in found.items():
            for kind, v in kinds.items():
                per_kind[kind].append((mid, v))
        for kind, hits in per_kind.items():
            if len(hits) >= systemic_min:
                for mid, (n, _) in hits:
                    shared["%s:%s" % (check, kind)][mid] += n
                continue
            for mid, (n, held) in hits:
                add(mid, (30 if held else 500) + min(n, 20), "%s: %s %d%s" % (check, kind, n, " (held in known list)" if held else " (FAILING)"))

    tex = defaultdict(set)
    for mid, v in known.get("texture_gate", {}).items():
        if isinstance(v, dict):
            for why, names in v.items():
                for n in names:
                    tex[(why, n)].add(mid)
    mine = defaultdict(lambda: defaultdict(list))
    for (why, n), hits in tex.items():
        for mid in hits:
            if len(hits) >= systemic_min:
                shared["texture:%s:%s" % (why, n)][mid] += 1
            else:
                mine[mid][why].append(n)
    for mid, v in mine.items():
        score = sum((4 if why == "wrong" else 2) * len(n) for why, n in v.items())
        add(mid, min(score, 100), "textures (tools/texture_gate_known.json): " + "; ".join("%d %s e.g. %s" % (len(n), why, ", ".join(sorted(n)[:3])) for why, n in sorted(v.items())))

    for mid, n in known.get("wants_pick", {}).items():
        if isinstance(n, int):
            add(mid, min(3 * n, 60), "%d flat stand-in models with a library pick waiting (check_wants_pick)" % n)

    io = defaultdict(set)
    for mid, entries in known.get("io", {}).items():
        if isinstance(entries, list):
            for e in entries:
                io[e].add(mid)
    for e, hits in io.items():
        if len(hits) >= systemic_min:
            for mid in hits:
                shared["io:" + e][mid] += 1
        else:
            for mid in hits:
                add(mid, 0, "entity io gap %s (converter work, not yours: report it; tools/io_known.json)" % e)

    models = defaultdict(lambda: defaultdict(set))  # model -> code -> maps
    for r in rsi:
        m = re.match(r"[^/]+/(?:maps|worlds)__([^_].*?)__.*?models__(.+)$", r["subject"])
        if m:
            models[m.group(2)][r["code"]].add(m.group(1))
    own = defaultdict(list)
    for model, codes in models.items():
        hits = set().union(*codes.values())
        for code, ms in codes.items():
            for mid in ms:
                if len(hits) >= systemic_min:
                    shared["shared-models:" + code][mid] += 1
                else:
                    own[mid].append("%s %s" % (model.split("__")[-1], code))
    for mid, v in own.items():
        add(mid, min(3 * len(v), 60), "%d RsiFinding errors on this map's own models, e.g. %s" % (len(v), ", ".join(sorted(v)[:3])))

    for mid, p in props.items():
        score = p.get("unmap", 0) // 5 + 2 * p.get("10x", 0) + p.get("distort", 0) // 10 + p.get("float", 0) // 10
        if score:
            add(mid, min(score, 80), "props: %d drawn as blocks, %d off 10x, %d distorted, %d floating (check_props)" % (p.get("unmap", 0), p.get("10x", 0), p.get("distort", 0), p.get("float", 0)))

    for mid, note in wrong.items():
        add(mid, 900, "owner/judge marked the roam WRONG: " + note[:300])
    for mid, r in roam.items():
        if low_coverage(r.get("coverage")):
            add(mid, 40 + round(MIN_COVERAGE - r["coverage"]), "roam saw %.1f%% of the floor, under %d%%: it cannot be done with that" % (r["coverage"], MIN_COVERAGE))
        if r.get("ready") is False:
            add(mid, 100 + min(r.get("defects", 0), 100), "roam judge: %d defects, %s" % (r.get("defects", 0), r["verdict"]))
        elif r.get("flags"):
            add(mid, min(r["flags"], 50), "roam report: %d material flags" % r["flags"])

    rows = [{"map": m, "repo": repo, "score": sum(s for s, _ in probs[m]), "problems": [t for _, t in sorted(probs[m], reverse=True)],
             "coverage": roam.get(m, {}).get("coverage")} for m, repo in maps.items()]
    rows.sort(key=lambda r: (-r["score"], r["map"]))
    systemic = [{"key": k, "maps": len(v), "count": sum(v.values()), "examples": sorted(v, key=lambda m: -v[m])[:5]} for k, v in shared.items()]
    # Failing checks first, then by reach.
    systemic.sort(key=lambda s: (not s["key"].startswith("check_"), -s["maps"], -s["count"], s["key"]))
    return rows, systemic


def refresh(args):
    logs = STATE / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if not args.no_run:
        run_checks(logs)
    maps, known = {}, defaultdict(dict)
    for repo in REPOS:
        maps.update(dict.fromkeys(map_ids(repo), repo))
        for name in ("texture_gate", "wants_pick", "io"):
            known[name].update(load(os.path.join(ROOT, repo, "tools", name + "_known.json"), {}))
    checks, props, broken = {}, {}, []
    for path in sorted(logs.glob("*.log")):
        repo, name = path.stem.split(".", 1)
        text = path.read_text(encoding="utf-8", errors="replace")
        if repo not in REPOS:
            continue
        if name in PLAIN_CHECKS:
            found = checks[(repo, name)] = parse_plain(text, maps)
        elif name == "check_props":
            props.update(parse_props(text))
            found = {}
        else:
            found = parse_check(text)
            checks[(repo, name)] = found
        rc = re.search(r"rc=(\d+)\s*$", text)
        if rc and rc.group(1) != "0" and not any(not held for kinds in found.values() for _, held in kinds.values()):
            broken.append("%s %s exit %s, see %s" % (repo, name, rc.group(1), path))
    rows, systemic = rank(maps, checks, props, known, rsi_rows(), roams(), review_verdicts(), args.systemic_min)
    systemic = [{"key": "broken:" + b.split()[1], "maps": 0, "count": 1, "examples": [b]} for b in broken] + systemic
    save(STATE / "queue.json", {"at": time.time(), "maps": rows, "systemic": systemic})
    print("queue: %d maps, %d with problems, %d systemic defects" % (len(rows), sum(1 for r in rows if r["score"]), len(systemic)))


# ---- claims ----

@contextmanager
def claims():
    """The claim table under an exclusive lock; what the block leaves in it is written back atomically."""
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "claims.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = STATE / "claims.json"
        table = load(path)
        if table is None:
            if path.exists():
                sys.exit("map_queue: %s is unreadable; fix it, never delete it" % path)
            table = {}
        yield table
        save(path, table)


def queue():
    q = load(STATE / "queue.json")
    if not q:
        sys.exit("map_queue: no queue yet; run `map_queue.py refresh`")
    return q


def held(c, now, ttl):
    return bool(c) and c["state"] == "claimed" and now - c["at"] < ttl * 3600


def is_open(c, now, ttl):
    return not c or c["state"] == "open" or (c["state"] == "claimed" and not held(c, now, ttl))


def card(row):
    lines = ["%s  repo=%s  score=%d" % (row["map"], row["repo"], row["score"])]
    lines += ["  - " + p for p in row["problems"]] or ["  - no recorded problem: roam it and judge the frames"]
    return "\n".join(lines)


def take(table, key, agent, now, ttl):
    c = table.get(key)
    if held(c, now, ttl) and c["agent"] != agent:
        sys.exit("map_queue: %s is claimed by %s %d min ago" % (key, c["agent"], (now - c["at"]) / 60))
    table[key] = {"state": "claimed", "agent": agent, "at": now}


def cmd_next(args):
    q, now = queue(), time.time()
    with claims() as table:
        if args.systemic:
            slot = table.get(SYSTEMIC_SLOT)
            if held(slot, now, args.ttl) and slot["agent"] != args.agent:
                sys.exit("map_queue: the systemic slot is held by %s on %s (one converter agent at a time)" % (slot["agent"], slot["key"]))
            keys = [s["key"] for s in q["systemic"]]
            mine = held(slot, now, args.ttl) and slot["key"]
            key = mine or next((k for k in keys if is_open(table.get(k), now, args.ttl)), None)
            if not key:
                sys.exit("map_queue: no open systemic defect")
            take(table, key, args.agent, now, args.ttl)
            table[SYSTEMIC_SLOT] = {"state": "claimed", "agent": args.agent, "at": now, "key": key}
            s = next((s for s in q["systemic"] if s["key"] == key), {"maps": 0, "count": 0, "examples": []})
            print("%s  maps=%d count=%d e.g. %s" % (key, s["maps"], s["count"], ", ".join(s["examples"])))
            return
        by_map = {r["map"]: r for r in q["maps"]}
        key = next((k for k, c in table.items() if k in by_map and held(c, now, args.ttl) and c["agent"] == args.agent), None)
        key = key or next((r["map"] for r in q["maps"] if is_open(table.get(r["map"]), now, args.ttl)), None)
        if not key:
            sys.exit("map_queue: nothing open")
        take(table, key, args.agent, now, args.ttl)
    print(card(by_map[key]))


def known_key(q, key):
    row = next((r for r in q["maps"] if r["map"] == key), None)
    if not row and not any(s["key"] == key for s in q["systemic"]):
        sys.exit("map_queue: unknown map or defect " + key)
    return row


def cmd_claim(args):
    q, now = queue(), time.time()
    row = known_key(q, args.map)
    if not row:
        sys.exit("map_queue: systemic defects are claimed with `next <agent> --systemic`")
    with claims() as table:
        take(table, args.map, args.agent, now, args.ttl)
    print(card(row))


def cmd_finish(args):
    now = time.time()
    if args.cmd == "done" and args.commit and not args.blocked and any(r["map"] == args.map for r in queue()["maps"]):
        why = roam_problem(args.map)
        if why:
            sys.exit("map_queue: not done: %s (or --blocked WHY)" % why)
    with claims() as table:
        c = table.get(args.map)
        if not c or c.get("agent") != args.agent or c["state"] != "claimed":
            sys.exit("map_queue: %s does not hold %s (now: %s)" % (args.agent, args.map, c and "%s by %s" % (c["state"], c["agent"])))
        if args.cmd == "release":
            table[args.map] = {"state": "open", "agent": args.agent, "at": now}
        else:
            if not (args.commit or args.blocked):
                sys.exit("map_queue: done needs --commit SHA or --blocked WHY")
            table[args.map] = {"state": "blocked" if args.blocked else "done", "agent": args.agent, "at": now, "commit": args.commit, "note": args.blocked or args.note}
        slot = table.get(SYSTEMIC_SLOT)
        if slot and slot.get("key") == args.map:
            del table[SYSTEMIC_SLOT]
    print("%s %s" % (args.map, "released" if args.cmd == "release" else table[args.map]["state"]))


def status_text(q, table, now, ttl, top):
    ids = {r["map"] for r in q["maps"]}
    mine = {k: c for k, c in table.items() if k in ids}
    working = {k: c for k, c in mine.items() if held(c, now, ttl)}
    done = [k for k, c in mine.items() if c["state"] == "done"]
    blocked = [k for k, c in mine.items() if c["state"] == "blocked"]
    opened = [r for r in q["maps"] if is_open(mine.get(r["map"]), now, ttl)]
    lines = ["map queue (gs-map-convert tools/map_queue.py, ranked %.1f h ago): %d maps: %d open, %d claimed, %d done, %d blocked; %d systemic defects"
             % ((now - q["at"]) / 3600, len(ids), len(opened), len(working), len(done), len(blocked), len(q["systemic"]))]
    lines += ["claimed " + ", ".join("%s(%s)" % (k, c["agent"]) for k, c in sorted(working.items()))] if working else []
    lines += ["blocked %s: %s" % (k, mine[k]["note"]) for k in sorted(blocked)]
    thin = ["%s %.0f%%" % (r["map"], r["coverage"]) for r in q["maps"] if r["map"] in done and low_coverage(r.get("coverage"))]
    lines += ["done, but roamed under %d%%: %s" % (MIN_COVERAGE, ", ".join(thin))] if thin else []
    lines += ["top open:"] + ["  %4d %s" % (r["score"], r["map"]) for r in opened[:top]]
    return "\n".join(lines)


def cmd_status(args):
    q = queue()
    with claims() as table:
        text = status_text(q, table, time.time(), args.ttl, args.top)
    print(text)
    if args.post:
        subprocess.run(["nightly", "note", args.item or GAME["item"], "--by", "map-conversion", text], check=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.environ.get("MAP_QUEUE_GAME", "fc"), help="one of %s" % ", ".join(GAMES))
    ap.add_argument("--ttl", type=float, default=TTL_H, help="hours before an unrenewed claim is stale")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("next")
    p.add_argument("agent")
    p.add_argument("--systemic", action="store_true")
    for name in ("claim", "release", "done"):
        p = sub.add_parser(name)
        p.add_argument("map")
        p.add_argument("agent")
        if name == "done":
            p.add_argument("--commit", default="")
            p.add_argument("--blocked", default="")
            p.add_argument("--note", default="")
    p = sub.add_parser("status")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--post", action="store_true")
    p.add_argument("--item", default="")
    sub.add_parser("show").add_argument("map")
    sub.add_parser("roam-ok").add_argument("map")
    sub.add_parser("systemic").add_argument("--top", type=int, default=20)
    p = sub.add_parser("refresh")
    p.add_argument("--no-run", action="store_true")
    p.add_argument("--systemic-min", type=int, default=8)
    a = ap.parse_args(argv)
    use_game(a.game)
    if a.cmd == "refresh":
        refresh(a)
    elif a.cmd == "next":
        cmd_next(a)
    elif a.cmd == "claim":
        cmd_claim(a)
    elif a.cmd in ("release", "done"):
        cmd_finish(a)
    elif a.cmd == "status":
        cmd_status(a)
    elif a.cmd == "roam-ok":
        why = roam_problem(a.map)
        if why:
            sys.exit("map_queue: " + why)
    elif a.cmd == "show":
        row = known_key(queue(), a.map)
        print(card(row) if row else a.map)
    else:
        for s in queue()["systemic"][:a.top or None]:
            print("%4d maps %6d  %s  e.g. %s" % (s["maps"], s["count"], s["key"], ", ".join(s["examples"][:3])))


if __name__ == "__main__":
    main()
