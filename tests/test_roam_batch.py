#!/usr/bin/env python3
"""roam_batch skips what is current, isolates a bad map, keeps "the capture never ran" apart from "the map failed", and resumes."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import roam_batch  # noqa: E402


def put(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Fake:
    """Stands in for every subprocess: staging, regen, the capture, nightly."""

    def __init__(self, root, bad=(), gpu=True, unpublished=False, lost=0):
        self.root, self.bad, self.gpu, self.unpublished, self.lost, self.captures = root, bad, gpu, unpublished, lost, []

    def __call__(self, cmd, **kw):
        rc = 0
        if "stage_packs.sh" in " ".join(cmd):
            put(os.path.join(cmd[2], cmd[3], "worlds", cmd[3] + ".json"))
            put(os.path.join(cmd[2], cmd[3], "worlds", "t.webp.import"))
        elif "regen" in cmd:
            out = cmd[cmd.index("--out") + 1]
            put(out + ".json"), put(out + ".bin")
        elif "tools/map_roam.sh" in cmd:
            rc = self.capture(cmd)
        elif cmd[:3] == ["nightly", "review", "media"] and self.unpublished:
            raise OSError("no nightly")
        return NS(returncode=rc)

    def capture(self, cmd):
        ids = cmd[cmd.index("--maps") + 1].split(",")
        local, orig = cmd[cmd.index("--local-packs") + 1], cmd[cmd.index("--orig-packs") + 1]
        assert sorted(os.listdir(local)) == sorted(ids), os.listdir(local)
        assert not [f for _, _, fs in os.walk(local) for f in fs if f.endswith(".import")]
        self.captures.append(ids)
        if not self.gpu:
            return 76
        shots = os.path.join(cmd[2], "screenshots", "map_roam")
        if self.lost:  # rendered on the box, but gpu.sh never got the result back
            self.lost -= 1
            put(os.path.join(shots, "capture.log"), "".join("ROAM %s: 1 spawns\n" % m for m in ids))
            return 76
        hit = [m for m in ids if m in self.bad]
        log = "map_roam: mounting %s failed: broken\n" % hit[0] if hit else ""
        for m in [] if hit else ids:
            for name in [m] + ([m + "_orig"] if os.path.isdir(os.path.join(orig, m + "_orig")) else []):
                put(os.path.join(shots, name, "roam_fp_sheet.png"))
                put(os.path.join(shots, name, "report.json"), json.dumps({"map": name, "coverage_pct": 90.0, "frames": 9, "flag_counts": {}}))
                log += "ROAM %s: 1 spawns\n" % name
        put(os.path.join(shots, "capture.log"), log)
        return 1 if hit else 0


def main():
    roam_batch.INFRA_WAIT = 0
    env = roam_batch.shot_env(roam_batch.MIN_TIMEOUT)
    assert 0 < int(env["GPU_SHOT_QUEUE_S"]) < roam_batch.MIN_TIMEOUT and env["GPU_SHOT_WAIT"] == env["GPU_SHOT_QUEUE_S"], env
    with tempfile.TemporaryDirectory() as d:
        root, src = os.path.join(d, "godot"), os.path.join(d, "mapsrc")
        for repo, ids in (("fc-dm-maps", ["a-b", "c"]), ("fc-surf-dm-maps", ["surf_x", "surf_y"])):
            put(os.path.join(root, repo, "content.lock.json"), json.dumps(
                {"packs": [{"id": "owner/" + i, "into": "maps/" + i, "version": "1.0.0", "manifest_sha256": "0"} for i in ids] + [{"id": "store", "into": "pbr"}]}))
            for i in ids:
                put(os.path.join(root, repo, "worlds", i, i + ".json"))
        put(os.path.join(src, "store", "index.json"), json.dumps({"arena/a_b": "1", "arena/c": "2", "arena/surf_x": "3"}))
        games = [os.path.join(d, "g1"), os.path.join(d, "g2")]

        def go(fake, **kw):
            a = NS(root=root, mapsrc=src, out=os.path.join(src, "roam"), model_store="", game_dir=games[:1], maps="", pack="", batch=4, limit=0,
                   timeout=1, key="k", force=False, retry_failed=False, no_publish=False, dry_run=False)
            a.__dict__.update(kw)
            os.makedirs(os.path.join(a.out, "logs"), exist_ok=True)
            b = roam_batch.Batch(a, run=fake)
            return b.go(), b.state

        rc, st = go(Fake(root, gpu=False), batch=1)
        assert rc == 76 and {r["state"] for r in st.values()} == {"pending"}, (rc, st)

        fake = Fake(root, lost=99)
        rc, st = go(fake)
        assert len(fake.captures) == roam_batch.INFRA_LIMIT and {r["state"] for r in st.values()} == {"pending"}, "a lost result blamed the maps: %s %s" % (fake.captures, st)
        assert [f for f in os.listdir(os.path.join(src, "roam", "logs")) if f.endswith(".capture.log")], "capture log not kept"

        out = os.path.join(d, "blip")
        os.makedirs(out)
        fake = Fake(root, lost=1)
        rc, st = go(fake, out=out)
        assert rc == 0 and len(fake.captures) == 2 and {r["state"] for r in st.values()} == {"current"}, "one lost capture must be repeated in the same run: %s %s" % (rc, st)
        shutil.rmtree(os.path.join(src, "orig"), ignore_errors=True)

        fake = Fake(root, bad=("c",))
        rc, st = go(fake)
        assert rc == 1 and len(fake.captures) == 5, (rc, fake.captures)
        assert st["c"]["state"] == "failed" and "mounting c failed" in st["c"]["reason"], st["c"]
        assert st["a-b"]["state"] == "current" and st["a-b"]["original"] and st["a-b"]["published"], st["a-b"]
        assert not st["surf_y"]["original"] and "no source" in st["surf_y"]["original_reason"], st["surf_y"]
        assert roam_batch.counts(st) == {"maps": 4, "current": 3, "pending": 0, "failed": 1, "published": 3, "with_original": 2, "without_original": 1}
        assert not os.listdir(os.path.join(src, "roam", "stage")), "staging left behind"

        fake = Fake(root)
        assert go(fake)[0] == 1 and not fake.captures, "current and failed maps were captured again"
        rc, st = go(fake, retry_failed=True)
        assert rc == 0 and fake.captures == [["c"]], (rc, fake.captures)

        put(os.path.join(root, "fc-dm-maps", "worlds", "c", "c.json"), "changed")
        fake = Fake(root, unpublished=True)
        rc, st = go(fake, game_dir=games)
        assert fake.captures == [["c"]] and not st["c"]["published"], (fake.captures, st["c"])
        fake = Fake(root)
        rc, st = go(fake)
        assert st["c"]["published"] and not fake.captures, "a publish retry must not capture"

        shutil.copytree(os.path.join(src, "orig", "c_orig"), os.path.join(src, "orig", "surf_y_orig"))
        for e in (".json", ".bin"):
            os.rename(os.path.join(src, "orig", "surf_y_orig", "c_orig" + e), os.path.join(src, "orig", "surf_y_orig", "surf_y_orig" + e))
        rc, st = go(fake)
        assert fake.captures == [["surf_y"]] and st["surf_y"]["original"], "an original that turned up is captured"
        put(os.path.join(src, "maps", "original", "a_b", "materials", "w.vtf"))
        b = roam_batch.Batch(NS(mapsrc=src, out=os.path.join(src, "roam")), run=Fake(root))
        assert b.content("a-b") == ["--orig-content", os.path.join(src, "maps", "original", "a_b")] and b.content("c") == []
    print("test_roam_batch: ok")


class Suite(unittest.TestCase):
    def test_all(self):
        main()


if __name__ == "__main__":
    unittest.main()
