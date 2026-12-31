"""Mappings from a database, their precedence, the import command and the mappings report.
Run: python3 -P tests/test_mappings_db.py
"""

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import synth                                              # noqa: E402
from gsbsp import importer, mappings_db, mapreport, reader, rules  # noqa: E402

ENTS = [{"classname": "worldspawn", "skyname": "sky_day01"},
        {"classname": "ambient_generic", "message": "Ambient\\Wind_Loop.wav", "health": "5", "radius": "1000",
         "origin": "0 0 0", "spawnflags": "16"},
        {"classname": "prop_physics", "model": "models/props/cs_office/sofa.mdl", "origin": "8 8 8"},
        {"classname": "info_player_terrorist", "origin": "16 16 1"}]
MATS = ("concrete/concretefloor001", "zz_unknown/never_heard_of_it")
CC0 = {"source": "s", "url": "https://example.org/x", "author": "a", "licence": "CC0-1.0"}


def load():
    return reader.Bsp("t.bsp", data=synth.build(entities=ENTS, materials=MATS, faces=True)).load()


def row(kind, original, replacement, scope="global", game="", map_name="", **kw):
    return dict({"kind": kind, "original": original, "replacement": replacement, "scope": scope, "game": game,
                 "map": map_name}, **kw)


def tex(replacement, scope="global", game="", map_name=""):
    return row("texture", "CONCRETE/CONCRETEFLOOR001", replacement, scope, game, map_name)


class Precedence(unittest.TestCase):
    def test_map_beats_game_beats_global_beats_json(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "m.db")
            own = os.path.join(d, "map.json")
            with open(own, "w") as f:
                json.dump({"textures": {"concrete/concretefloor001": {"material": "wood"}}}, f)

            def material(game="g", maps=("t",)):
                rs = rules.RuleSet.build(map_rules=own, mappings_db=db, mappings_game=game, mappings_maps=maps)
                got = rs.texture("concrete/concretefloor001")
                return got[0], got[2]

            mappings_db.write_rows(db, [tex("brick")])
            self.assertEqual(material(), ("brick", "db-global"))
            mappings_db.write_rows(db, [tex("metal", "game", "g")])
            self.assertEqual(material(), ("metal", "db-game"))
            mappings_db.write_rows(db, [tex("glass", "map", "g", "t")])
            self.assertEqual(material(), ("glass", "db-map"))
            self.assertEqual(material(maps=("other",)), ("metal", "db-game"))
            self.assertEqual(material(game="h"), ("brick", "db-global"))

    def test_no_database_is_the_file_tiers_only(self):
        old = os.environ.pop(mappings_db.ENV_DB, None)
        try:
            self.assertFalse([t for t in rules.RuleSet.build().tiers if t.name.startswith("db-")])
            self.assertIsNone(rules.import_rules())
        finally:
            if old is not None:
                os.environ[mappings_db.ENV_DB] = old

    def test_an_exact_row_beats_a_pattern_and_disabled_rows_are_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "m.db")
            mappings_db.write_rows(db, [row("model", "sofa", "chair", matching="pattern", **CC0),
                                        row("model", "models/props/cs_office/sofa.mdl", "table", **CC0),
                                        row("model", "props/x.mdl", "barrel", enabled=0, **CC0)])
            view = rules.RuleSet.build(mappings_db=db).models_view()
            self.assertEqual(view.get("props/cs_office/sofa.mdl")["stand_in"], "table")
            self.assertIsNone(view.get("props/x.mdl"))

    def test_a_work_without_an_allowed_licence_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                mappings_db.write_rows(os.path.join(d, "m.db"), [row("sound", "a.wav", "water_run", licence="proprietary")])

    def test_a_bad_row_is_skipped_and_the_good_ones_still_work(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "m.db")
            mappings_db.write_rows(db, [tex("brick"), row("class", "a_bad_treatment", "nonsense"), row("texture", "a", "brick", data='{"tint": "ff00"}'),
                                        row("texture", "b", "brick", data="[1]"), row("texture", "c", "brick", data="{")])
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rs = rules.RuleSet.build(mappings_db=db)
            self.assertEqual(rs.texture("concrete/concretefloor001")[0], "brick")
            self.assertEqual(err.getvalue().count("skipped"), 4)

    def test_the_replacement_of_a_material_row_wins_over_its_data(self):
        got = mappings_db.document([dict(row("material", "x", "metal", data='{"kind": "wood", "water": true}'), id=1, matching="exact")])
        self.assertEqual(got["materials"]["x"], {"kind": "metal", "water": True})

    def test_the_game_of_a_linked_repo_is_the_real_ones(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "new-maps", "worlds"))
            os.symlink(os.path.join(d, "new-maps"), os.path.join(d, "old-maps"))
            self.assertEqual(mappings_db.game_of(os.path.join(d, "old-maps", "worlds", "x.json")), "new")


class Adapters(unittest.TestCase):
    def test_every_gsbsp_module_the_zombie_zone_builder_uses_is_imported(self):
        """Its own suite needs the maps repo beside this one, so a missing name would pass here unseen."""
        with open(os.path.join(os.path.dirname(HERE), "adapters", "zombie-zone-maps", "build_worlds.py")) as f:
            tree = ast.parse(f.read())
        mods = {os.path.splitext(n)[0] for n in os.listdir(os.path.dirname(mappings_db.__file__)) if n.endswith(".py")}
        bound = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        bound |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}
        used = {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
        self.assertEqual((used & mods) - bound, set())


class Import(unittest.TestCase):
    def test_json_goes_in_once_and_reads_back(self):
        with tempfile.TemporaryDirectory() as d:
            db, src = os.path.join(d, "m.db"), os.path.join(d, "r.json")
            with open(src, "w") as f:
                json.dump({"textures": {"custom/*": {"material": "brick", "tint": "#ff0000"}},
                           "models": {"^models/props/y\\.mdl$": dict(stand_in="chair", **CC0)}}, f)
            rows = mappings_db.tier_rows(rules.load_tier("import", src), "game", "g")
            self.assertEqual(mappings_db.write_rows(db, rows), (2, 0))
            self.assertEqual(mappings_db.write_rows(db, rows), (0, 2))
            rs = rules.RuleSet.build(mappings_db=db, mappings_game="g")
            material, tint, tier = rs.texture("custom/wall")
            self.assertEqual((material, tier), ("brick", "db-game"))
            self.assertEqual(tuple(tint), tuple(rules.load_tier("x", src).textures.lookup("custom/wall")[1]))
            self.assertEqual(rs.models_view().get("props/y.mdl")["stand_in"], "chair")


class Report(unittest.TestCase):
    def test_import_uses_the_database_and_reports_every_mapping(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "m.db")
            mappings_db.write_rows(db, [row("model", "models/props/cs_office/sofa.mdl", "chair", "map", "g", "t", **CC0),
                                        row("sound", "ambient/wind_loop.wav", "", **CC0)])
            prefix = os.path.join(d, "t")
            doc, problems = importer.ship(load(), "t", prefix, allow_unknown=True, mappings=db, game="g")
            self.assertEqual(problems, [])
            with open(prefix + ".mappings.json") as f:
                rep = json.load(f)
            by = {(e["kind"], e["original"].lower().replace("\\", "/")): e for e in rep["entries"]}
            sofa = by[("model", "models/props/cs_office/sofa.mdl")]
            self.assertEqual((sofa["replacement"], sofa["rule"], sofa["licence"], sofa["unmapped"]), ("chair", "db-map", "CC0-1.0", False))
            self.assertIn(("texture", "zz_unknown/never_heard_of_it"), by)
            self.assertIn(("sky", "sky_day01"), by)
            self.assertEqual(by[("sound", "ambient/wind_loop.wav")]["rule"], "db-global")
            self.assertEqual(by[("sound", "ambient/wind_loop.wav")]["replacement"], "")
            self.assertEqual(doc["sounds"]["ambient"][0]["stand_in"], "")
            self.assertTrue([k for k in by if k[0] == "entity"])
            again = mapreport.of_manifest(prefix + ".json", "g")
            self.assertEqual({(e["kind"], e["original"]) for e in again["entries"]},
                             {(e["kind"], e["original"]) for e in rep["entries"]})


if __name__ == "__main__":
    unittest.main()
