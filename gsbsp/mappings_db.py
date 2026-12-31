"""Mappings kept in a database, layered over the JSON and TSV tiers.

`MappingSource` is the one interface the converter reads a database through: `tiers(game, map)`
answers JSON-shaped documents, the same shape a `--map-rules` file has. `SqliteMappings` is the
SQLite implementation (the table `map_mapping`, shared with Nightly's Mappings tab).

Precedence, highest first: database map rows, database game rows, database global rows, then the
JSON/TSV tiers (map > game > addon > default). With no database nothing changes.
"""

import datetime
import glob
import json
import os
import re
import sqlite3
import sys

from . import licence, standins, texturemap

ENV_DB = "GS_MAP_MAPPINGS_DB"
ENV_GAME = "GS_MAP_MAPPINGS_GAME"
SCOPES = ("global", "game", "map")     # lowest first: the order the tiers are appended in
KINDS = ("texture", "free", "model", "sound", "class", "material", "role")
TABLE_OF = {"texture": "textures", "free": "free", "model": "models", "sound": "sounds",
            "class": "classes", "material": "materials", "role": "roles"}
CREDITED = ("free", "model", "sound")  # rows that put a work in a map, so they carry its licence
CREDIT_COLS = ("source", "url", "author", "licence")

SCHEMA = """
CREATE TABLE IF NOT EXISTS map_mapping (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scope TEXT NOT NULL DEFAULT 'global', game TEXT NOT NULL DEFAULT '', map TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL, original TEXT NOT NULL, matching TEXT NOT NULL DEFAULT 'exact',
  replacement TEXT NOT NULL DEFAULT '', data TEXT NOT NULL DEFAULT '{}',
  source TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '',
  licence TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
  createdAt TEXT NOT NULL DEFAULT '', updatedAt TEXT NOT NULL DEFAULT '', updatedBy TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS map_mapping_scope_game_map_kind_original_key
  ON map_mapping (scope, game, map, kind, original);
"""


def game_of(path):
    """The game a converted map belongs to, from a `<repo>-maps/...` folder, else `<repo>/world/<id>/...`; '' elsewhere.
    A renamed repo's old name is a link to the new one, so links are followed."""
    parts = os.path.realpath(path).split(os.sep)
    for p in reversed(parts[:-1]):
        if p.endswith("-maps"):
            return p[:-len("-maps")]
    for i in range(len(parts) - 2, 0, -1):
        if parts[i] in ("world", "worlds"):
            return parts[i - 1]
    return ""


def _pattern(kind, original, matching):
    """The JSON tier key of a row: a texture glob or a model/sound regex; other tables take the key as written."""
    if kind == "model":
        if matching == "exact":
            return "^%s$" % re.escape(re.sub(r"^models/", "", original.lower().replace("\\", "/")))
        return original
    if kind == "sound":
        return "^%s$" % re.escape(original.lower().replace("\\", "/")) if matching == "exact" else original
    if kind == "texture" and matching == "exact":
        return glob.escape(original)
    return original


def check_row(row):
    """Raise ValueError when a row cannot be used: an unknown kind or scope, a bad pattern, or a work without an allowed licence."""
    kind, where = row.get("kind"), "mapping %s %s" % (row.get("kind"), row.get("original"))
    if kind not in KINDS:
        raise ValueError("%s: kind must be one of %s" % (where, ", ".join(KINDS)))
    if row.get("scope", "global") not in SCOPES:
        raise ValueError("%s: scope must be one of %s" % (where, ", ".join(SCOPES)))
    if row.get("scope") in ("game", "map") and not row.get("game"):
        raise ValueError("%s: a %s row names its game" % (where, row["scope"]))
    if row.get("scope") == "map" and not row.get("map"):
        raise ValueError("%s: a map row names its map" % where)
    if not row.get("original"):
        raise ValueError("%s: no original" % where)
    if kind == "texture" and not row.get("replacement"):
        raise ValueError("%s: no replacement" % where)
    if kind in ("model", "sound") and row.get("matching") == "pattern":
        try:
            re.compile(row["original"])
        except re.error as e:
            raise ValueError("%s: bad pattern: %s" % (where, e))
    # an empty sound stand-in is silence on purpose: no work, nothing to credit
    if kind in CREDITED and (kind == "free" or row.get("replacement")) and row.get("licence") not in licence.ALLOWED:
        raise ValueError("%s: licence %r is not one of %s" % (where, row.get("licence", ""), ", ".join(sorted(licence.ALLOWED))))


def document(rows):
    """One tier's JSON-shaped document from database rows; exact rows come before patterns."""
    doc = {}
    for r in sorted(rows, key=lambda r: (r["matching"] != "exact", r["id"] or 0)):
        check_row(r)
        kind, data = r["kind"], json.loads(r["data"] or "{}")
        key = _pattern(kind, r["original"], r["matching"])
        if kind == "texture":
            val = {"material": r["replacement"], "tint": data.get("tint", "")}
        elif kind == "free":
            val = dict({"kind": r["replacement"]}, **{c: r[c] for c in CREDIT_COLS})
        elif kind in ("model", "sound"):
            val = dict({"stand_in": r["replacement"]}, **{c: r[c] for c in CREDIT_COLS})
        elif kind == "class":
            val = dict(data, treatment=r["replacement"])
        elif kind == "role":
            val = [r["replacement"]]
        else:
            val = dict(data, kind=r["replacement"]) if r["replacement"] else data
        doc.setdefault(TABLE_OF[kind], {}).setdefault(key, val)
    return doc


def usable(rows):
    """The rows the converter can load. A bad one is named on stderr and left out: rows are typed in by people,
    and one mistake must not stop every conversion."""
    from . import rules
    out = []
    for r in rows:
        try:
            if not isinstance(json.loads(r["data"] or "{}"), dict):
                raise ValueError("data is not an object")
            rules._from_json(rules.Tier("check"), document([r]), "mapping %s %s" % (r["kind"], r["original"]))
            out.append(r)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            print("mappings database: row %s skipped: %s" % (r["id"], e), file=sys.stderr)
    return out


class MappingSource:
    """What the converter needs of a mapping database."""

    def rows(self, scope, game="", maps=()):
        raise NotImplementedError

    def tiers(self, game="", maps=()):
        """[(tier name, document)] lowest first; scopes with no row are left out."""
        out = []
        for scope in SCOPES:
            if scope != "global" and not game or scope == "map" and not maps:
                continue
            found = usable(self.rows(scope, game, maps))
            if found:
                out.append(("db-" + scope, document(found)))
        return out


class SqliteMappings(MappingSource):
    def __init__(self, path):
        if not os.path.isfile(path):
            raise ValueError("mappings database: %s does not exist" % path)
        self.path = path

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def rows(self, scope, game="", maps=()):
        sql, args = "SELECT * FROM map_mapping WHERE enabled = 1 AND scope = ?", [scope]
        if scope != "global":
            sql, args = sql + " AND game = ?", args + [game]
        if scope == "map":
            sql, args = sql + " AND map IN (%s)" % ",".join("?" * len(maps)), args + list(maps)
        db = self._connect()
        try:
            db.execute("PRAGMA query_only = 1")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'map_mapping'").fetchone():
                return []
            return [dict(r) for r in db.execute(sql, args)]
        finally:
            db.close()


def write_rows(path, rows, by="import", replace=False):
    """Insert rows into the database (created when missing). An existing (scope, game, map, kind, original) is kept
    unless `replace`. Returns (written, kept)."""
    for r in rows:
        check_row(r)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db = sqlite3.connect(path, timeout=30)
    try:
        db.executescript(SCHEMA)
        written = 0
        with db:
            for r in rows:
                full = dict({"scope": "global", "game": "", "map": "", "matching": "exact", "replacement": "", "data": "{}",
                             "source": "", "url": "", "author": "", "licence": "", "note": ""}, **r)
                full.update(createdAt=now, updatedAt=now, updatedBy=by)
                cols = list(full)
                upsert = "DO UPDATE SET " + ", ".join("%s = excluded.%s" % (c, c) for c in cols if c != "createdAt") if replace else "DO NOTHING"
                cur = db.execute("INSERT INTO map_mapping (%s) VALUES (%s) ON CONFLICT (scope, game, map, kind, original) %s"
                                 % (", ".join(cols), ", ".join("?" * len(cols)), upsert), [full[c] for c in cols])
                written += cur.rowcount
        return written, len(rows) - written
    finally:
        db.close()


def _tint(t):
    return ",".join("%g" % c for c in t) if t else ""


def tier_rows(tier, scope="global", game="", map_name=""):
    """A loaded `rules.Tier` (from JSON or TSV) as database rows."""
    out = []

    def add(kind, original, replacement="", matching="exact", data=None, **credit):
        out.append(dict({"scope": scope, "game": game, "map": map_name, "kind": kind, "original": original,
                         "matching": matching, "replacement": replacement, "data": json.dumps(data or {}, sort_keys=True)}, **credit))

    for r in tier.textures.rows:
        add("texture", r.pattern, r.material, "exact" if r.exact else "pattern", {"tint": _tint(r.tint)} if r.tint else None)
    for k, r in tier.free.items():
        add("free", k, r["kind"], **{c: r[c] for c in CREDIT_COLS})
    for kind, table in (("model", tier.models), ("sound", tier.sounds)):
        for rx, r in table.rows:
            add(kind, rx.pattern, r["stand_in"], "pattern", **{c: r[c] for c in CREDIT_COLS})
    for k, c in tier.classes.items():
        add("class", k, c[0], data={"meaning": c[1], "component": c[3]})
    for k, v in tier.materials.items():
        data = dict(zip(("kind", "water", "blend"), v)) if isinstance(v, (list, tuple)) else v
        add("material", k, data.get("kind", ""), data=data)
    for k, v in tier.roles.items():
        add("role", k, v[0] if v else "")
    return out


def cmd_import(args):
    """`bsp.py import-mappings`: JSON or TSV tiers into the database."""
    from . import rules
    db = args.db or os.environ.get(ENV_DB)
    if not db:
        print("import-mappings: give --db or set %s" % ENV_DB, file=sys.stderr)
        return 2
    total = kept = skipped = 0
    for src in args.sources:
        rows = tier_rows(rules.load_tier("import", src), args.scope, args.game or "", args.map or "")
        good = []
        for r in rows:
            try:
                check_row(r)
                good.append(r)
            except ValueError as e:
                skipped += 1
                print("skipped: %s" % e, file=sys.stderr)
        w, k = write_rows(db, good, replace=args.replace)
        total, kept = total + w, kept + k
    print("import-mappings: %d written, %d already there, %d skipped" % (total, kept, skipped))
    return 1 if skipped and not total and not kept else 0


def add_parser(sub):
    im = sub.add_parser("import-mappings", help="copy JSON or TSV mapping tiers into the mappings database (gsbsp/mappings_db.py)")
    im.add_argument("sources", nargs="+", help="a rule tier: a JSON file or a directory of tables")
    im.add_argument("--db", help="the SQLite database; default $%s" % ENV_DB)
    im.add_argument("--scope", choices=SCOPES, default="global")
    im.add_argument("--game", help="with --scope game or map")
    im.add_argument("--map", help="with --scope map")
    im.add_argument("--replace", action="store_true", help="overwrite rows already there (default: keep them)")
