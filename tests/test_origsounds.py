"""`bsp.py mapsounds`: finding the original sounds that mapping reports name.
Run: python3 -P tests/test_origsounds.py
"""

import io
import json
import os
import struct
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from gsbsp import origsounds, reader  # noqa: E402

WAV = b"RIFF" + struct.pack("<I", 40) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8) + b"data" + struct.pack("<I", 4) + b"\0" * 4


def bsp(path, files):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        for k, v in files.items():
            f.writestr(k, v)
    head = bytearray(1036)
    head[:4] = b"VBSP"
    struct.pack_into("<ii", head, 8 + 16 * reader.LUMP_PAKFILE, len(head), len(z.getvalue()))
    with open(path, "wb") as f:
        f.write(bytes(head) + z.getvalue())


def report(d, name, sounds):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + ".mappings.json"), "w") as f:
        json.dump({"map": name, "entries": [{"kind": "sound", "original": s} for s in sounds]}, f)


class Names(unittest.TestCase):
    def test_engine_prefixes_go_and_nothing_leaves_the_folder(self):
        self.assertEqual(origsounds.clean("*#Ambient\\Wind.wav"), "ambient/wind.wav")
        self.assertEqual(origsounds.clean("sound/a.wav"), "a.wav")
        for bad in ("../a.wav", "a/../../b.wav", "/../x", "a\0.wav"):
            self.assertEqual(origsounds.clean(bad), "", bad)
        self.assertFalse(origsounds.clean("/etc/x.wav").startswith("/"))

    def test_a_soundscript_name_is_its_first_wave(self):
        text = '"Ambient.Steam01" // c\n{ "channel" "CHAN_STATIC"\n "rndwave" { "wave" ")ambient/a.wav" "wave" "b.wav" } }\n"X" { "wave" "c.wav" }'
        self.assertEqual(origsounds.waves(text), {"ambient.steam01": "ambient/a.wav", "x": "c.wav"})


class Extract(unittest.TestCase):
    def test_pakfile_then_loose_and_the_index_names_every_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "src")
            os.makedirs(os.path.join(root, "x", "sound", "amb"))
            bsp(os.path.join(root, "other.bsp"), {"sound/hit.wav": WAV + b"other"})
            bsp(os.path.join(root, "mymap.bsp"), {"sound/hit.wav": WAV + b"mine", "maps/mymap_level_sounds.txt": '"My.Script" { "wave" "amb/loose.wav" }'})
            with open(os.path.join(root, "x", "sound", "amb", "Loose.wav"), "wb") as f:
                f.write(WAV)
            with open(os.path.join(root, "broken.bsp"), "wb") as f:
                f.write(b"nope")
            report(os.path.join(d, "rep", "p-maps"), "mymap", ["hit.wav", "my.script", "gone.wav", "../../hit.wav"])
            out = os.path.join(d, "out")
            r = origsounds.extract(os.path.join(d, "rep"), out, [root], os.path.join(d, "none"))
            self.assertEqual((r["found"], r["missing"], r["maps_unreadable"]), (2, ["../../hit.wav", "gone.wav"], 1))
            with open(os.path.join(out, "index.json")) as f:
                self.assertEqual(json.load(f), {"hit.wav": "hit.wav", "my.script": "amb/loose.wav"})
            with open(os.path.join(out, "hit.wav"), "rb") as f:
                self.assertEqual(f.read(), WAV + b"mine")

    def test_it_refuses_a_git_checkout_and_empty_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "repo", ".git"))
            report(os.path.join(d, "rep"), "m", ["a.wav"])
            for args in ((os.path.join(d, "rep"), os.path.join(d, "repo", "o")), (os.path.join(d, "repo"), os.path.join(d, "o")),
                         (os.path.join(d, "rep"), os.path.join(d, "o"))):
                with self.assertRaises(ValueError):
                    origsounds.extract(*args, basegame=os.path.join(d, "none"))


if __name__ == "__main__":
    unittest.main()
