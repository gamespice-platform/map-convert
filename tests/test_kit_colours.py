"""The model scripts' colours are sRGB and reach Blender in linear light, through `modelkit.paint` alone.
Run: python3 -P tests/test_kit_colours.py
"""
import ast
import glob
import os
import re
import sys
import types
import unittest
from unittest import mock

KIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "models")
# a colour input written directly: by name, by index or through a value set on the socket
RAW = re.compile(r"""inputs\[(?:["'](?:Base Color|Emission Color|Emission|Color)["']|0)\]\.default_value|\.diffuse_color\s*=""")


def raw_colours(source):
    return [n for n, line in enumerate(source.splitlines(), 1) if RAW.search(line)]


def modelkit():
    sys.path.insert(0, KIT)
    try:
        with mock.patch.dict(sys.modules, bpy=types.ModuleType("bpy"), mathutils=types.ModuleType("mathutils")):
            sys.modules.pop("modelkit", None)
            import modelkit as mk
            return mk
    finally:
        sys.path.remove(KIT)


class Material(dict):
    pass


class Bsdf:
    def __init__(self):
        self.inputs = {k: types.SimpleNamespace(default_value=None) for k in ("Base Color", "Emission Color")}


class T(unittest.TestCase):
    def test_no_script_sets_a_colour_itself(self):
        files = sorted(glob.glob(os.path.join(KIT, "*.py")))
        self.assertGreater(len(files), 30)
        for path in files:
            with open(path, encoding="utf-8") as f:
                source = f.read()
            self.assertEqual(raw_colours(source), [], "%s: set colours with modelkit.paint" % os.path.basename(path))
            if os.path.basename(path) != "modelkit.py":  # nor converts one first: paint would do it twice
                self.assertNotIn("12.92" if "bpy" in source else "\0", source, os.path.basename(path))

    def test_modelkit_is_imported_before_it_is_used(self):  # Blender exits 0 on a script's NameError
        for path in sorted(glob.glob(os.path.join(KIT, "*.py"))):
            with open(path, encoding="utf-8") as f:
                source = f.read()
            tree = ast.walk(ast.parse(source))
            used, bound = [], []
            for n in tree:
                if isinstance(n, ast.Name) and n.id == "mk":
                    used.append(n.lineno)
                elif isinstance(n, (ast.Import, ast.ImportFrom)) and any((a.asname or a.name) == "mk" for a in n.names):
                    bound.append(n.lineno)
            if used:
                self.assertLess(min(bound, default=1 << 30), min(used), os.path.basename(path))

    def test_the_scan_sees_the_old_mistake(self):
        self.assertEqual(raw_colours('x = 1\nb.inputs["Base Color"].default_value = (*rgb, 1.0)\n'), [2])

    def test_paint_converts_and_records(self):
        mk, m, b = modelkit(), Material(), Bsdf()
        mk.paint(m, b, (0.5, 0.22, 0.03))
        got = b.inputs["Base Color"].default_value
        for a, c in zip(got, (0.21404, 0.03968, 0.00232, 1.0)):
            self.assertAlmostEqual(a, c, 4)
        self.assertEqual(m["srgb"], [0.5, 0.22, 0.03])
        mk.paint(m, b, (1.0, 0.0, 0.0), "Emission Color")
        self.assertEqual(b.inputs["Emission Color"].default_value, (1.0, 0.0, 0.0, 1.0))
        self.assertEqual(m["srgb"], [0.5, 0.22, 0.03])


if __name__ == "__main__":
    unittest.main()
