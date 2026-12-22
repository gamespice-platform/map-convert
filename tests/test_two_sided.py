import json
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
from gsbsp import modelmap  # noqa: E402


def glb(path, quads, node=None):
    """A .glb of unit quads, each facing -z (-1) or +z (+1), single sided."""
    pts, idx = [], []
    for z, sign in enumerate(quads):
        base = len(pts)
        pts += [(0, 0, z * 0.1), (1, 0, z * 0.1), (1, 1, z * 0.1), (0, 1, z * 0.1)]
        order = (0, 1, 2, 0, 2, 3) if sign > 0 else (0, 2, 1, 0, 3, 2)
        idx += [base + i for i in order]
    binary = b"".join(struct.pack("<3f", *p) for p in pts) + struct.pack("<%dH" % len(idx), *idx)
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [dict(node or {}, mesh=0)],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}], "materials": [{}],
           "buffers": [{"byteLength": len(binary)}],
           "bufferViews": [{"buffer": 0, "byteLength": len(pts) * 12}, {"buffer": 0, "byteOffset": len(pts) * 12, "byteLength": len(idx) * 2}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pts), "type": "VEC3"},
                         {"bufferView": 1, "componentType": 5123, "count": len(idx), "type": "SCALAR"}]}
    head = json.dumps(doc).encode()
    head += b" " * (-len(head) % 4)
    binary += b"\0" * (-len(binary) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sIII4s", b"glTF", 2, 28 + len(head) + len(binary), len(head), b"JSON") + head
                + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


class TwoSided(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib, self.store = os.path.join(self.tmp.name, "lib"), os.path.join(self.tmp.name, "store")
        os.makedirs(os.path.join(self.lib, "kit"))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, quads, node=None):
        glb(os.path.join(self.lib, "kit", name), quads, node)
        return os.path.join(self.lib, "kit", name)

    def test_facade_with_no_back_is_one_sided_either_way_round(self):
        self.assertTrue(modelmap.one_sided(self.put("front.glb", [-1])))
        self.assertTrue(modelmap.one_sided(self.put("turned.glb", [-1], {"rotation": [0, 1, 0, 0]})))
        self.assertFalse(modelmap.one_sided(self.put("closed.glb", [-1, 1])))

    def test_ship_names_a_double_sided_copy_and_keeps_the_library(self):
        src = self.put("door.glb", [-1])
        before = open(src, "rb").read()
        rel = modelmap.ship({"file": "kit/door.glb"}, self.store, self.lib)
        self.assertEqual(rel, "kit/door_2s.glb")
        doc, binary = modelmap._gltf_doc(os.path.join(self.store, rel))
        self.assertTrue(all(m["doubleSided"] for m in doc["materials"]))
        self.assertEqual(binary, modelmap._gltf_doc(src)[1])
        self.assertEqual(open(src, "rb").read(), before)
        self.assertEqual(modelmap.ship({"file": "kit/door.glb"}, self.store, self.lib), rel)

    def test_ship_keeps_a_solid_model(self):
        self.put("crate.glb", [-1, 1])
        self.assertEqual(modelmap.ship({"file": "kit/crate.glb"}, self.store, self.lib), "kit/crate.glb")


if __name__ == "__main__":
    unittest.main()
