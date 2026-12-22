"""A door frame's stand-in leaves its doorway open: the runtime collides with what is drawn, so a closed door picked
for a frame seals the exit it frames (cp-station's spawn gates). Run: python3 -P tests/test_door_frames.py"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsbsp import modeldims, modelmap, ownset, standins  # noqa: E402

FRAME = re.compile(r"(door[^/]*frame|doorway|operativespawndoor)[^/]*\.mdl$")   # the last is a surround by another name
NOT_A_FRAME = re.compile(r"doorandframe|frame[^/]*_door")     # a leaf that comes with its frame is a door


class DoorFramePicks(unittest.TestCase):
    def test_every_door_frame_is_open_in_the_middle(self):
        sets = ownset.load()
        with open(os.path.join(modeldims.RULES, modelmap.PICKS), encoding="utf-8") as f:
            rows = [line.rstrip("\n").split("\t") for line in f if not line.startswith("#")]
        closed = []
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


if __name__ == "__main__":
    unittest.main()
