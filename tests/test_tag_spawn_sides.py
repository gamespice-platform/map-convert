"""tools/tag_spawn_sides.py: an untagged arena manifest takes the source's sides."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import tag_spawn_sides as ts  # noqa: E402

SOURCE = [([0.0, 0.0, 0.0], "red", False), ([1000.0, 0.0, 0.0], "blue", False), ([10.0, 0.0, 0.0], "blue", True)]


def doc(*at, **kw):
    return dict({"kind": "arena", "spawns": [{"origin": list(p)} for p in at]}, **kw)


class TagTest(unittest.TestCase):
    def test_nearest_enabled_source_spawn_gives_the_side(self):
        d = doc((12, -40, 0), (1100, 0, 0), (5000, 0, 0))
        self.assertEqual(ts.tag(d, SOURCE), 2)
        self.assertEqual([s.get("team") for s in d["spawns"]], ["red", "blue", None])

    def test_left_alone(self):
        self.assertEqual(ts.tag(doc((0, 0, 0), kind="surf"), SOURCE), 0)
        self.assertEqual(ts.tag(doc((0, 0, 0)), SOURCE[:1]), 0)     # one side only
        tagged = doc((0, 0, 0), (1000, 0, 0))
        tagged["spawns"][0]["team"] = "blue"
        self.assertEqual(ts.tag(tagged, SOURCE), 0)


if __name__ == "__main__":
    unittest.main()
