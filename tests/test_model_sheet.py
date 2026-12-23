import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import model_sheet


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def glb(doc):
    body = json.dumps(doc).encode()
    body += b" " * (-len(body) % 4)
    return b"glTF" + struct.pack("<IIII", 2, 20 + len(body), len(body), 0x4E4F534A) + body


class ModelSheet(unittest.TestCase):
    def test_staged_with_its_textures_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = os.path.join(tmp, "kit", "models", "m.glb")
            write(model, glb({"images": [{"uri": "../Textures/color%20map.png"}, {"uri": "data:image/png;base64,x"},
                                         {"uri": "/etc/passwd"}, {"uri": "../../../../x.png"}]}))
            write(os.path.join(tmp, "kit", "Textures", "color map.png"), b"p")
            stage = os.path.join(tmp, "stage")
            [staged] = model_sheet.stage_models([model], stage)
            self.assertTrue(os.path.isfile(staged))
            self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(staged), "..", "Textures", "color map.png")))
            self.assertEqual(sum(len(f) for _, _, f in os.walk(stage)), 2)

    def test_obj_materials_and_maps(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "m.obj"), b"mtllib m.mtl\nv 0 0 0\n")
            write(os.path.join(tmp, "m.mtl"), b"newmtl a\nmap_Kd -s 1 1 1 skin.png\n")
            write(os.path.join(tmp, "skin.png"), b"p")
            self.assertEqual(model_sheet.references(os.path.join(tmp, "m.obj")), ["m.mtl", "skin.png"])

    def test_dev_vm_never_runs_blender_itself(self):
        ran = []

        def fake(cmd, cwd=None):
            ran.append(cmd)
            return ["m"]

        with tempfile.TemporaryDirectory() as tmp:
            model = os.path.join(tmp, "m.glb")
            write(model, glb({}))
            with mock.patch("socket.gethostname", return_value="x-tmc-dev"), mock.patch.object(model_sheet, "run_blender", fake):
                self.assertEqual(model_sheet.render_all([model], tmp, 64), ["m"])
        [cmd] = ran
        self.assertNotEqual(cmd[0], "blender")
        self.assertIn(os.environ.get("GPU_SH", model_sheet.GPU_SH), cmd)
        self.assertEqual(cmd[cmd.index(os.environ.get("GPU_SH", model_sheet.GPU_SH)) + 1], "blender")

    def test_modes_and_audit_reach_blender(self):
        a = model_sheet.parse(["m.glb", "--out", "s.png", "--modes", "tex,wire", "--tris-budget", "500"])
        cmd = model_sheet.local_command("/o", 64, ["m.glb"], a.modes, a.tris_budget)
        self.assertEqual(cmd[cmd.index("--inside") + 1:], ["/o", "64", "tex,wire", "500", "m.glb"])
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            model_sheet.parse(["m.glb", "--out", "s.png", "--modes", "xray"])


if __name__ == "__main__":
    unittest.main()
