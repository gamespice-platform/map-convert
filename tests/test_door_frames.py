"""A door frame's stand-in leaves its doorway open: the runtime collides with what is drawn, so a closed door picked
for a frame seals the exit it frames (cp-station's spawn gates). Run: python3 -P tests/test_door_frames.py"""

import json
import os
import re
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import modeldims, modelmap, ownset, standins  # noqa: E402

FRAME = re.compile(r"(door[^/]*frame|doorway|operativespawndoor)[^/]*\.mdl$")   # the last is a surround by another name
NOT_A_FRAME = re.compile(r"doorandframe|frame[^/]*_door")     # a leaf that comes with its frame is a door

# modelled surrounds (tools/models/village_frames.py), measured open by the test below
MODELLED_OPEN = {"fxwaystone", "fxwayarched", "fxwaywood", "fxarchlow"}


def glb_triangles(path):
    """World-space triangles of a glb whose nodes are only translated (the fx models)."""
    with open(path, "rb") as f:
        d = f.read()
    n = struct.unpack_from("<I", d, 12)[0]
    doc, blob = json.loads(d[20:20 + n]), d[28 + n:]

    def read(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        size = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        kind = {5123: "H", 5125: "I", 5126: "f"}[a["componentType"]]
        step = v.get("byteStride") or size * struct.calcsize(kind)
        at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return [struct.unpack_from("<%d%s" % (size, kind), blob, at + step * k) for k in range(a["count"])]
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        assert not {"matrix", "rotation", "scale"} & set(node), path
        t = node.get("translation", (0, 0, 0))
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            pts = [tuple(c + o for c, o in zip(p, t)) for p in read(prim["attributes"]["POSITION"])]
            idx = [i[0] for i in read(prim["indices"])] if "indices" in prim else range(len(pts))
            idx = list(idx)
            yield from ([pts[i] for i in idx[k:k + 3]] for k in range(0, len(idx), 3))


class DoorFramePicks(unittest.TestCase):
    def test_every_door_frame_is_open_in_the_middle(self):
        sets = ownset.load()
        with open(os.path.join(modeldims.RULES, modelmap.PICKS), encoding="utf-8") as f:
            rows = [line.rstrip("\n").split("\t") for line in f if not line.startswith("#")]
        closed = []
        rows = [r for r in rows if r[1] not in MODELLED_OPEN]
        for model, ident, *_ in (r for r in rows if FRAME.search(r[0]) and not NOT_A_FRAME.search(r[0])
                                  and not standins.has_parts(r[0])):      # part blocks win over a pick
            own = modelmap.OWN_ID.match(ident)
            if not own or ident not in sets:
                closed.append((model, ident))
                continue
            wide = 0 if int(own.group(2)) > int(own.group(4)) else 2     # glb axis the doorway spans
            # a player's middle, a third of the way up the doorway
            if any(b[wide] < 0.5 < b[wide + 3] and b[1] < 0.3 < b[4] for b in sets[ident][1]):
                closed.append((model, ident))
        self.maxDiff = None
        self.assertEqual(closed, [])

    def test_modelled_surrounds_leave_a_player_wide_opening(self):
        root = os.path.join(modelmap.library_root(), "own")
        if not os.path.isdir(os.path.join(root, "fxwaystone")):
            self.skipTest("no model library here")
        for ident in sorted(MODELLED_OPEN):
            tris = list(glb_triangles(os.path.join(root, ident, ident + ".glb")))
            low, high = min(p[1] for t in tris for p in t), max(p[1] for t in tris for p in t)
            # nothing drawn (so nothing solid) in a 0.62 m wide band between 20% and 75% of the height
            y0, y1 = low + 0.2 * (high - low), low + 0.75 * (high - low)
            shut = [t for t in tris if min(p[0] for p in t) < 0.31 and max(p[0] for p in t) > -0.31
                    and min(p[1] for p in t) < y1 and max(p[1] for p in t) > y0]
            self.assertEqual(shut, [], ident)


if __name__ == "__main__":
    unittest.main()
