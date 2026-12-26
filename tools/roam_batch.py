#!/usr/bin/env python3
"""Camera roam of every map, original beside converted, on the Nightly review item `map-roams`. Resumable: run the same command again.

For each map of the map repositories (`content.lock.json`) it regenerates a missing `_orig` pack, stages the converted pack, captures a small
batch on a GPU box through the game's `tools/map_roam.sh --no-judge --require-gpu`, keeps the sheets, publishes them and drops the staging.
A map is skipped while its key (lock version, manifest hash, the converted json/bin on disk, original there or not) is the one last captured.

    sudo -n -u gamedev python3 -P tools/roam_batch.py --game-dir ~/wt/fc-x [--game-dir ~/wt/fc-y]     capture what is missing or stale
    python3 -P tools/roam_batch.py --status [--json]                                                 counts and the maps with a problem

One `--game-dir` (a game-fatal-contact worktree) is one capture job at a time; two is the limit. It needs its
addon and world links: run `hv <dir> local true` once in a new one. Batches wait in gpu.sh's queues, not for a build slot of this host.
`--maps a,b`, `--pack fc-dm-maps`, `--batch 6`, `--limit N`, `--force`, `--retry-failed`, `--no-publish`, `--dry-run`, `--key map-roams`.

Under `--out` (default $MAPSRC/roam): `status.json` (one row per map: state current|failed|pending, reason, original, original_reason, coverage,
flags, published), `screenshots/map_roam/<id>[_orig]/` (sheet, clip, coverage map, report), `logs/` (per batch: the steps, and `.capture.log`). A failed map is not tried again until its key
changes or `--retry-failed`. Exit 0 all current, 1 some map failed, 2 usage or another run holds the lock, 76 no GPU box took the captures.
"""
import argparse
import concurrent.futures
import datetime
import fcntl
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import roam_publish  # noqa: E402

CONVERT = os.path.dirname(HERE)
REPOS = ("fc-dm-maps", "fc-surf-dm-maps")
SHEET = "roam_fp_sheet.png"
KEEP = (SHEET, "roam.mp4", "coverage.png", "report.json")
NO_GPU = 76
SHOT_MAX = 3500  # gs_game_visual_qa.sh stops one shot on the box after this
MIN_TIMEOUT = 6000  # one capture's limit covers the GPU queue and the file copy; at 885 s all of them were killed before rendering (2026-12-25)
INFRA_LIMIT = 6  # captures in a row that did not come back before the run stops (about half an hour with INFRA_WAIT)
INFRA_WAIT = 330  # gpu.sh refuses a box at once for 300 s after two missed answers (GPU_DOWN_S), so an earlier retry is refused too


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def stores(base):
    """The folder holding the repository's pbr-library and model-library."""
    s = os.path.join(base, ".stores")
    return s if os.path.isdir(os.path.join(s, "pbr-library")) else base


class Batch:
    def __init__(self, a, run=subprocess.run):
        self.a, self.run = a, run
        self.out = a.out
        self.sheets = os.path.join(a.out, "screenshots", "map_roam")
        self.status_path = os.path.join(a.out, "status.json")
        self.lock = threading.Lock()
        self.state = (load(self.status_path) or {}).get("maps", {})
        self.infra = 0
        self.stop = False

    # -- what there is, and what is current

    def orig_dir(self, mid):
        return os.path.join(self.a.mapsrc, "orig", mid + "_orig")

    def has_original(self, mid):
        return all(os.path.isfile(os.path.join(self.orig_dir(mid), mid + "_orig" + e)) for e in (".json", ".bin"))

    def catalogue(self):
        rows = {}
        for repo in REPOS:
            base = os.path.join(self.a.root, repo)
            for p in (load(os.path.join(base, "content.lock.json")) or {}).get("packs", []):
                tier, _, mid = p.get("into", "").partition("/")
                if tier == "maps" and mid:
                    rows[mid] = {"pack": repo, "version": p["version"], "manifest": p.get("manifest_sha256", "")}
        return rows

    def key(self, mid, row):
        h = hashlib.sha256(("%s %s" % (row["version"], row["manifest"])).encode())
        base = os.path.join(self.a.root, row["pack"])
        for tier in ("worlds", "maps"):
            for ext in (".json", ".bin"):
                path = os.path.join(base, tier, mid, mid + ext)
                h.update(("\n%s%s " % (tier, ext)).encode())
                if os.path.isfile(path):
                    with open(path, "rb") as f:
                        h.update(hashlib.file_digest(f, "sha256").digest())
        return h.hexdigest()[:16]

    def due(self, mid, key):
        a, s = self.a, self.state.get(mid, {})
        if a.force:
            return True
        if s.get("tried_key") != key:
            return True
        if s.get("state") == "failed":
            return a.retry_failed
        if s.get("state") != "current":
            return True
        # an original that turned up since, or sheets that were captured but never published
        return (not s.get("had_original") and self.has_original(mid)) or (not a.no_publish and not s.get("published"))

    # -- the status file

    def save(self, mid=None, **row):
        with self.lock:
            if mid:
                self.state[mid] = {**self.state.get(mid, {}), **row, "at": now()}
            tmp = self.status_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"updated": now(), "review_item": self.a.key, "sheets": self.sheets, "counts": counts(self.state),
                           "maps": dict(sorted(self.state.items()))}, f, indent=1)
            os.replace(tmp, self.status_path)

    # -- the steps

    def sh(self, cmd, log, env=None, timeout=1800):
        with open(log, "a", encoding="utf-8") as f:
            f.write("$ %s\n" % " ".join(cmd))
            f.flush()
            try:
                return self.run(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})}, timeout=timeout).returncode
            except subprocess.TimeoutExpired:
                f.write("timed out after %d s\n" % timeout)
                return 124

    def make_original(self, mid, row, log):
        """Reason there is no original, or "" once its pack is on disk."""
        if self.has_original(mid):
            return ""
        index = load(os.path.join(self.a.mapsrc, "store", "index.json"), {})
        # both spellings can exist and differ (cp-gold-rush): the exact one wins
        digest = index.get("arena/" + mid) or index.get("arena/" + mid.replace("-", "_"))
        if not digest:
            return "no source map in the store index"
        lib = stores(os.path.join(self.a.root, row["pack"]))
        os.makedirs(self.orig_dir(mid), exist_ok=True)
        rc = self.sh([sys.executable, "-P", os.path.join(CONVERT, "bsp.py"), "regen", digest, "--name", mid + "_orig",
                      "--out", os.path.join(self.orig_dir(mid), mid + "_orig"), "--pbr-store", lib + "/pbr-library",
                      "--model-store", lib + "/model-library", "--orig-textures", "--orig-models"] + self.content(mid), log, self.env())
        return "" if rc == 0 and self.has_original(mid) else "regen of the original failed (exit %d), see %s" % (rc, log)

    def content(self, mid):
        """--orig-content of the map's unpacked addon under maps/original, when there is one."""
        for n in (mid, mid.replace("-", "_")):
            d = os.path.join(self.a.mapsrc, "maps", "original", n)
            if os.path.isdir(os.path.join(d, "materials")) or os.path.isdir(os.path.join(d, "models")):
                return ["--orig-content", d]
        return []

    def env(self):
        return {"GSBSP_STORE": os.path.join(self.a.mapsrc, "store"), "GS_MAP_DIR": os.path.join(self.a.root, "gs-map"),
                "GS_MAP_CONVERT": CONVERT, "GS_PY": sys.executable + " -P", "MODEL_STORE": self.a.model_store,
                # pin the base game to the sources' copy: ~ is the runner's, and without it an original comes out untextured
                "GS_BASEGAME": os.environ.get("GS_BASEGAME") or os.path.join(self.a.mapsrc, "basegame")}

    def stage(self, mid, row, local, log):
        """Reason the converted pack could not be staged, or ""."""
        base = os.path.join(self.a.root, row["pack"])
        pbr = stores(base) + "/pbr-library"
        rc = self.sh(["bash", os.path.join(base, "tools", "stage_packs.sh"), local, mid], log, {**self.env(), "PBR_STORE": pbr})
        pack = os.path.join(local, mid)
        # The checks after staging (credits, props, wants_pick) gate a release, not a picture: only a pack that is not there stops the roam.
        if not os.path.isfile(os.path.join(pack, "worlds", mid + ".json")) and not os.path.isfile(os.path.join(pack, "worlds", mid, mid + ".json")):
            return "stage_packs.sh staged no world (exit %d), see %s" % (rc, log)
        # A failed check ends the script before it drops these; with one left the texture would load null.
        for d, _, files in os.walk(pack):
            for f in files:
                if f.endswith(".import"):
                    os.remove(os.path.join(d, f))
        # Only the DM script bundles the PBR sets itself.
        if not os.path.isdir(os.path.join(pack, "pbr-library")):
            rc2 = self.sh([sys.executable, "-P", os.path.join(CONVERT, "bsp.py"), "bundle-pbr", pack, "--store", pbr, "--strict"], log, self.env())
            if rc2:
                return "bundle-pbr failed (exit %d), see %s" % (rc2, log)
        self.save(mid, stage_exit=rc)
        return ""

    def capture(self, ids, game, stage, log):
        """(exit code, text of the capture log); the log is "" when the capture never ran."""
        shots = os.path.join(game, "screenshots", "map_roam")
        shutil.rmtree(shots, ignore_errors=True)
        # Not through `hv local`: that holds a build slot of this host for the whole wait, and --require-gpu renders nothing here.
        # The upload counts against the shot wait (23 min against the default 25 on 2026-12-21), so the wait is the batch's own limit.
        rc = self.sh(["env", "-C", game, "timeout", str(self.a.timeout), "bash", "tools/map_roam.sh", "--maps", ",".join(ids), "--map-count", str(len(ids)),
                      "--local-packs", os.path.join(stage, "local"), "--orig-packs", os.path.join(stage, "orig"), "--no-judge", "--require-gpu"],
                     log, shot_env(self.a.timeout), self.a.timeout + 600)
        try:
            # the next capture deletes it, and it is the only record of why this one ended
            kept = shutil.copyfile(os.path.join(shots, "capture.log"), log[:-4] + ".capture.log")
            with open(kept, encoding="utf-8", errors="replace") as f:
                return rc, f.read()
        except OSError:
            return rc, ""

    def keep(self, mid, game):
        """Archives one map's roams; (converted report or None, original report or None)."""
        reps = []
        for name in (mid, mid + "_orig"):
            src, dst = os.path.join(game, "screenshots", "map_roam", name), os.path.join(self.sheets, name)
            rep = load(os.path.join(src, "report.json"))
            if rep is None or not os.path.isfile(os.path.join(src, SHEET)):
                reps.append(None)
                continue
            shutil.rmtree(dst, ignore_errors=True)
            os.makedirs(dst)
            for f in KEEP:
                if os.path.isfile(os.path.join(src, f)):
                    shutil.copy2(os.path.join(src, f), dst)
            reps.append(rep)
        if reps[0] and not reps[1]:
            shutil.rmtree(os.path.join(self.sheets, mid + "_orig"), ignore_errors=True)
        return reps

    def publish(self, mid):
        if self.a.no_publish:
            return False
        try:
            return roam_publish.publish(self.sheets, self.a.key, {mid}, run=self.run) > 0
        except (subprocess.CalledProcessError, OSError) as e:
            print("roam_batch: publishing %s failed: %s" % (mid, e), flush=True)
            return False

    def batch(self, ids, rows, game, tag):
        """Runs one batch; the ids that need a run of their own (one bad pack ends the whole batch), None when no capture came back."""
        stage = os.path.join(self.out, "stage", tag)
        log = os.path.join(self.out, "logs", tag + ".log")
        shutil.rmtree(stage, ignore_errors=True)
        for d in ("local", "orig"):
            os.makedirs(os.path.join(stage, d))
        try:
            ready, why = [], {}
            for mid in ids:
                bad = self.stage(mid, rows[mid], os.path.join(stage, "local"), log)
                if bad:
                    shutil.rmtree(os.path.join(stage, "local", mid), ignore_errors=True)
                    self.fail(mid, rows[mid], bad)
                    continue
                why[mid] = self.make_original(mid, rows[mid], log)
                if not why[mid]:
                    # hard links: nothing is copied until gpu.sh sends it
                    shutil.copytree(self.orig_dir(mid), os.path.join(stage, "orig", mid + "_orig"), copy_function=link)
                ready.append(mid)
            if not ready:
                return []
            rc, text = self.capture(ready, game, stage, log)
            if rc in (NO_GPU, 124) or ("map_roam:" not in text and "ROAM " not in text):
                # no box, a queue timeout, a lost connection: says nothing about the maps, which stay pending. The log can
                # still hold ROAM lines then: rendered on the box, but the result never came back (2026-12-21).
                self.infra += 1
                self.stop = self.stop or self.infra >= INFRA_LIMIT
                for mid in ready:
                    self.save(mid, pack=rows[mid]["pack"], state="pending", reason="no capture came back (exit %d), see %s" % (rc, log))
                return None
            self.infra = 0
            again = []
            for mid in ready:
                conv, orig = self.keep(mid, game)
                if conv:
                    self.done(mid, rows[mid], conv, orig, why[mid] or original_reason(text, mid))
                elif len(ready) > 1:
                    again.append(mid)
                else:
                    self.fail(mid, rows[mid], failure(text, mid) or "no roam written (exit %d), see %s" % (rc, log))
            return again
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    def fail(self, mid, row, reason):
        self.save(mid, pack=row["pack"], version=row["version"], tried_key=row["key"], state="failed", reason=reason)
        print("roam_batch: %s FAILED: %s" % (mid, reason), flush=True)

    def done(self, mid, row, conv, orig, why):
        self.save(mid, pack=row["pack"], version=row["version"], tried_key=row["key"], state="current", reason="", original=bool(orig), had_original=self.has_original(mid),
                  original_reason="" if orig else why, coverage_pct=conv.get("coverage_pct"), frames=conv.get("frames"),
                  flags=conv.get("flag_counts") or {}, original_coverage_pct=(orig or {}).get("coverage_pct"),
                  published=self.publish(mid))
        print("roam_batch: %s current, original %s" % (mid, "yes" if orig else "NO: " + why), flush=True)

    def go(self):
        rows = self.catalogue()
        only = set(filter(None, self.a.maps.split(",")))
        if only - set(rows):
            print("roam_batch: not in any content.lock.json: " + ", ".join(sorted(only - set(rows))), file=sys.stderr)
            return 2
        for mid, row in rows.items():
            row["key"] = self.key(mid, row)
            if mid not in self.state:
                self.state[mid] = {"pack": row["pack"], "state": "pending", "reason": "not captured yet"}
        # DM and surf in turn, so both have sheets early
        by_repo = [[m for m in rows if rows[m]["pack"] == r and self.a.pack in ("", r) and (not only or m in only) and self.due(m, rows[m]["key"])] for r in REPOS]
        todo = [m for _, _, m in sorted((i / max(1, len(ms)), n, m) for n, ms in enumerate(by_repo) for i, m in enumerate(ms))]
        todo = todo[: self.a.limit] if self.a.limit else todo
        print("roam_batch: %d maps, %d to capture" % (len(rows), len(todo)), flush=True)
        if self.a.dry_run:
            print("\n".join(todo))
            return 0
        self.save()
        # captured already, only the publishing failed
        ready = [m for m in todo if not self.a.force and self.state[m].get("state") == "current" and self.state[m].get("tried_key") == rows[m]["key"]
                 and os.path.isfile(os.path.join(self.sheets, m, SHEET)) and (self.state[m].get("had_original") or not self.has_original(m))]
        for mid in ready:
            self.save(mid, published=self.publish(mid))
        todo = [m for m in todo if m not in ready]
        jobs = queue.Queue()
        for i in range(0, len(todo), self.a.batch):
            jobs.put(todo[i:i + self.a.batch])
        stamp = datetime.datetime.now().strftime("%m%d-%H%M%S")

        def worker(slot):
            n = 0
            while not self.stop:
                try:
                    ids = jobs.get_nowait()
                except queue.Empty:
                    return
                n += 1
                again = self.batch(ids, rows, self.a.game_dir[slot], "%s-%d-%d" % (stamp, slot, n))
                if again is None:
                    jobs.put(ids)
                    if not self.stop:
                        print("roam_batch: no capture came back, trying again in %d s" % INFRA_WAIT, flush=True)
                        time.sleep(INFRA_WAIT)
                for one in again or []:
                    jobs.put([one])
                print("roam_batch: %s" % json.dumps(counts(self.state)), flush=True)

        with concurrent.futures.ThreadPoolExecutor(len(self.a.game_dir)) as ex:
            for f in [ex.submit(worker, i) for i in range(len(self.a.game_dir))]:
                f.result()
        if self.stop:
            print("roam_batch: stopped, %d captures in a row did not come back; the same command resumes" % self.infra, file=sys.stderr)
            return NO_GPU
        return 1 if any(self.state[m]["state"] != "current" for m in rows if (not only or m in only) and self.a.pack in ("", rows[m]["pack"])) else 0


def shot_env(timeout):
    """gpu.sh's waits, both under the batch's own limit: a full queue ends as a clean refusal (75), not a kill."""
    wait = str(max(60, timeout - SHOT_MAX))
    return {"GPU_SHOT_WAIT": wait, "GPU_SHOT_QUEUE_S": wait}


def link(src, dst, **_kw):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def failure(text, mid):
    """The capture log's own line about why MID has no roam."""
    for line in text.splitlines():
        if re.search(r"map_roam: (mounting %s failed|no map %s\b)" % (re.escape(mid), re.escape(mid)), line):
            return line[line.index("map_roam:"):][:300]
    errors = [l.strip() for l in text.splitlines() if re.search(r"SCRIPT ERROR|Program crashed|handle_crash", l)]
    return errors[-1][:300] if errors else ""


def original_reason(text, mid):
    if "no original of %s," % mid in text:
        return "the original pack is there but did not load in the game"
    return "no original roam in the capture"


def counts(maps):
    rows = list(maps.values())
    c = {"maps": len(rows)}
    for s in ("current", "pending", "failed"):
        c[s] = sum(r.get("state") == s for r in rows)
    c["published"] = sum(bool(r.get("published")) for r in rows)
    c["with_original"] = sum(r.get("state") == "current" and bool(r.get("original")) for r in rows)
    c["without_original"] = c["current"] - c["with_original"]
    return c


def show(a):
    st = load(os.path.join(a.out, "status.json")) or {"maps": {}}
    if a.json:
        json.dump(st, sys.stdout, indent=1)
        return 0
    print("%s  %s" % (st.get("updated", "never run"), json.dumps(counts(st["maps"]))))
    for mid, r in st["maps"].items():
        if r.get("state") == "failed":
            print("  failed       %s/%s: %s" % (r["pack"], mid, r.get("reason")))
        elif r.get("state") == "current" and not r.get("original"):
            print("  no original  %s/%s: %s" % (r["pack"], mid, r.get("original_reason")))
    return 0


def main():
    mapsrc = os.environ.get("MAPSRC", "/home/gamedev/projects/mapsrc")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.environ.get("GS_GODOT_ROOT", "/home/gamedev/godot"))
    ap.add_argument("--mapsrc", default=mapsrc)
    ap.add_argument("--out", default="")
    ap.add_argument("--model-store", default="/home/gamedev/art-library/models")
    ap.add_argument("--game-dir", action="append", default=[])
    ap.add_argument("--maps", default="")
    ap.add_argument("--pack", default="", choices=("",) + REPOS)
    ap.add_argument("--batch", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=14400, help="seconds one batch may take, the upload and GPU queues included")
    ap.add_argument("--key", default="map-roams")
    for flag in ("--force", "--retry-failed", "--no-publish", "--dry-run", "--status", "--json"):
        ap.add_argument(flag, action="store_true")
    a = ap.parse_args()
    a.out = a.out or os.path.join(a.mapsrc, "roam")
    if a.status:
        return show(a)
    if a.timeout < MIN_TIMEOUT:
        print("roam_batch: --timeout %d is too short to queue, copy and render; using %d" % (a.timeout, MIN_TIMEOUT), file=sys.stderr)
        a.timeout = MIN_TIMEOUT
    a.game_dir = [os.path.abspath(os.path.expanduser(d)) for d in a.game_dir]
    if not a.dry_run and not 1 <= len(set(a.game_dir)) == len(a.game_dir) <= 2:
        ap.error("give one or two different --game-dir worktrees")
    for d in a.game_dir:
        if not all(os.path.exists(os.path.join(d, p)) for p in ("tools/map_roam.sh", "addons/gs_game", "worlds")):
            ap.error("%s has no map_roam.sh, addon or world links: run `hv %s local true` once" % (d, d))
    os.makedirs(os.path.join(a.out, "logs"), exist_ok=True)
    with open(os.path.join(a.out, ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("roam_batch: another run holds %s/.lock" % a.out, file=sys.stderr)
            return 2
        return Batch(a).go()


if __name__ == "__main__":
    sys.exit(main())
