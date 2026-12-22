#!/usr/bin/env python3
"""roam_publish pairs <id> (after) with <id>_orig (before) and sends each file once with the right slot."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import roam_publish  # noqa: E402
import map_progress  # noqa: E402


class R:
    returncode = 0


def main():
    with tempfile.TemporaryDirectory() as d:
        for name in ("m1", "m1_orig", "m2"):
            os.makedirs(os.path.join(d, name))
            open(os.path.join(d, name, "roam.mp4"), "w").close()
        open(os.path.join(d, "m1", "roam_fp_sheet.png"), "w").close()
        calls = []
        n = roam_publish.publish(d, "k", {"m1"}, run=lambda c, **kw: (calls.append(c), R())[1])
        media = [c for c in calls if c[2] == "media"]
        assert n == 3 and len(media) == 3, (n, calls)
        assert {(c[4], c[c.index("--variant") + 1], c[c.index("--slot") + 1]) for c in media} == {
            ("m1", "after", "clip"), ("m1", "after", "filmstrip"), ("m1", "before", "clip")}, media
        if shutil.which("ffmpeg"):     # the size fit re-encodes; CI has no ffmpeg
            big = os.path.join(d, "roam.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=2", "-c:v", "libx264", "-crf", "5", big], check=True)
            size, tmp = os.path.getsize(big), os.path.join(d, "tmp")
            os.makedirs(tmp)
            assert roam_publish.fit(big, tmp) == big
            out = roam_publish.fit(big, tmp, size // 2)
            assert out != big and out.endswith("/roam.mp4") and 0 < os.path.getsize(out) <= size // 2 and os.path.getsize(big) == size
    rows = [{"repo": "r", "map": "a", **{f: True for f in map_progress.FIELDS}}]
    assert map_progress.totals(rows)["roam_original"] == 1
    assert "0 new facts" in map_progress.summary(rows, {"r/a": {f: True for f in map_progress.FIELDS}})
    print("test_roam_publish: ok")


class Suite(unittest.TestCase):
    def test_all(self):
        main()


if __name__ == "__main__":
    unittest.main()
