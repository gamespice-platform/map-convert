Reads community maps in the VBSP v19-21 format, inventories a folder of them, and writes each as one documented intermediate JSON that a game's thin adapter turns into that game's own map document. Python 3, standard library only (plus `unrar` or `7z` on the path to list `.rar`/`.7z` downloads, and `fastgmad` for `.gma` workshop archives).

This is a tool in the [GameSpice](https://gamespice.net) family, MIT licensed and built with Claude Code. Its tests are plain Python scripts under `tests/` (see Tests below). The maps in [Zee's Games](https://zeesgames.com) were converted with it before they went onto live servers.

It is the one place the family reads VBSP maps. A map repository keeps only its data and a thin adapter; the reader, the brush cutter, the texture, model and sound mapping and the audits live here, so a fix reaches every game.

## Install / Getting started

Always run it as `python3 -P` (never `-I`, which hides numpy): maps are downloads, and `-P` stops a planted module beside one from being imported. Archives are read in memory; nothing is extracted to disk.

```bash
python3 -P bsp.py list ~/mapsrc --markdown                 # inventory a folder of maps
python3 -P bsp.py convert map.zip --out map.json --author "A" --page https://... --licence "CC BY-NC-ND 4.0" --no-share-check "2026-10-19: none"
python3 -P bsp.py import map.bsp --game zz --out <map repo>/world/<id>/<id>   # raw import, then the licence pass
python3 -P bsp.py regen <hash | game/map> --out <prefix>   # rebuild a map from the store and the rules
python3 -P bsp.py audit map.bsp --mesh world/map           # every solid brush and standable top vs the output; exit 1 on loss
python3 -P bsp.py unmapped ~/mapsrc --top 40               # textures that hit no row of source_textures.tsv
```

The converter finds the gs-map addon it writes into as the sibling checkout `../gs-map` (or `$GS_MAP_DIR`). A game finds the converter as `../gs-map-convert` (gs-bootstrap makes it) or `$GSBSP_PATH`. Python 3, standard library only, plus `unrar` or `7z` for `.rar`/`.7z` downloads and `fastgmad` for `.gma` workshop archives.

## What it does

| Command | What it does |
| --- | --- |
| `list` | Inventory maps in folders and archives; `--converted` marks those a map repository already has |
| `convert` | One map to the documented intermediate JSON (see below) |
| `mesh` | The drawn mesh, collision hulls and movers, as `<prefix>.json` and `<prefix>.bin` |
| `import` | The raw import into the store, then the licence pass that swaps every texture, model and sound for a free stand-in |
| `store` | Copy maps into `$GSBSP_STORE` (default `~/mapsrc/store`, outside every repository) with their credit |
| `regen` | Rebuild a map's manifest, textures and `CREDITS.md` from the store and the rules; `--ratchet` fails if coverage drops |
| `original` | The untouched original for local reference: the BSP's own textures and models plus an installed game's, with every asset it could not find listed. Never ship its output |
| `audit` | Check the output keeps every player-solid brush and walkable top |
| `unmapped`, `classes`, `modeldims`, `modelparts`, `ownsets`, `modelmap`, `pbrmap`, `standins` | Coverage reports and the mapping steps for textures, entity classes and models |
| `storepack`, `bundle` | Ship the texture and model stores as GameSpice Cloud slices, or make a world self-contained for a map pack |

To keep a maps repository's `.stores/model-library` (a link tree into `~/art-library/models`) from going stale, run `tools/refresh_stores.sh <maps repo>`: it links each library file the store lacks and never touches what is there.

Shipping a library model over `GSBSP_MODEL_TRI_BUDGET` triangles (default 300000, 0 = off) warns on stderr; decimate it in the library with `art-library/tools/decimate_gltf`.

## How an import works

1. **Raw import**, outside every repository, at `<root>/<game>/raw/<map>/` (`--raw-root`, `$GSBSP_RAW_ROOT`, default `~/mapsrc`): the mesh, every entity key, a texture and model census and the packed file list.
2. **Licence pass** (only with `--out`): each surface maps through `free_textures.tsv` to a CC0 PBR set from [ambientCG](https://ambientcg.com) or to a generated image in the original's average colour; each placed model to a free stand-in; each sound to a CC0 sound or silence. Only CC0, MIT and public-domain stand-ins are accepted. The manifest records every replacement with its URL, author and licence. Sets whose photo carries lettering (`pbrmap.TEXT_SETS`: PaintedMetal015, PaintedMetal017) never stand in for a surface, because a mapper's flipped texinfo shows their text mirrored.
3. **Environment and sound** (sky, sun, fog, tone map, ambient sounds) ship as data that `GSMapBspMesh` applies at load. The author's own baked lightmap is imported too (`gsbsp/lightmap.py`): every light style a face carries is summed at the level it starts at (a flicker at its pattern's mean, a named light that starts off at 0), and a map compiled with no light entity, whose bake is vrad's flat 0.0004 floor, gets no lightmap or ambient cubes at all, so the runtime lights it. A world converted before an exposure rule changed keeps its old brightness until regenerated: `python3 tools/check_exposure.py <maps repo>` lists them.

Rules are read in four tiers, from the least to the most specific: default, addon, game, map. A tier is a folder of `textures.tsv`, `free_textures.tsv`, `models.tsv`, `sounds.tsv`, `classes.tsv`, `materials.tsv` and `roles.tsv`. `regen` writes `<prefix>.coverage.json`, which lists what each tier answered and every name that fell through.

The shared texture list `gsbsp/source_textures.tsv` has one row per pattern: `pattern<TAB>material<TAB>tint`. The most specific row wins (an exact name beats a glob, a longer glob beats a shorter one). A texture with no row shows up in `bsp.py unmapped`; add a row there, not a line in an importer.

The split: this converter reads the format and cuts brushes into boxes. The game's adapter decides what an entity means (which class is a spawn, which brush is a gate) and writes the game's own document. Adapters live in `adapters/<repo>/`; see [tools/README.md](tools/README.md) for what is where.

## Mappings: what stands in for what

A mapping names an original thing in a source map (a texture, model, sound, entity class) and what the
converted map uses instead. Nothing unnamed is lost: a fallback picks a stand-in and the report lists it.

| Where a mapping lives | Use it for |
|---|---|
| Built-in tables (`gsbsp/`, `rules/`) | the shared defaults every map starts from |
| `--addon-rules`, `--game-rules`, `--map-rules` | files kept with an addon, a game or one map |
| SQLite database (`--mappings-db`) | rows edited without a commit, by hand or from [Nightly](#editing-mappings-in-nightly) |

### Precedence

| Highest first | Rows |
|---|---|
| 1 | database, `scope = map` |
| 2 | database, `scope = game` |
| 3 | database, `scope = global` |
| 4 | files: map, then game, then addon, then built-in |

| When several rows of one tier match | The winner |
|---|---|
| textures | an exact name, then the longer glob |
| models, sounds | the first row in the file; in the database `exact` rows come first, then the oldest |
| materials | the longest key |
| roles | the row with a `[key=regex]` test |

### Kinds

| Table (file) | Key | Value | Database `kind` |
|---|---|---|---|
| `textures` (`textures.tsv`) | texture name glob | `material` (`first+second` for a blend), `tint` (`#rrggbb` or `r,g,b` in 0..1) | `texture` |
| `free` (`free_textures.tsv`) | generic material id | `kind`, `source`, `url`, `author`, `licence` | `free` |
| `models` (`models.tsv`) | regex on the model path, without `models/` | `stand_in` and its credit; `lib/<id>+2` adds two quarter turns | `model` |
| `sounds` (`sounds.tsv`) | regex on the sound name | `stand_in` and its credit; empty = silent | `sound` |
| `classes` (`classes.tsv`) | class name or `prefix*` | `treatment`, `meaning`, `component` | `class` |
| `materials` (`materials.tsv`) | texture name glob or generic id | `kind`, `water` (`#rrggbb`), `blend` (`base+second`) | `material` |
| `roles` (`roles.tsv`) | `class` or `class[key=regex]` | what the game calls the entity | `role` |

| Field | Allowed values |
|---|---|
| `treatment` | `world`, `drawn`, `mover`, `volume`, `point`, `data`, `dropped` |
| material `kind` | `opaque`, `glass`, `glass_frosted`, `fence`, `grate`, `bars`, `ladder`, `foliage_card`, `shield`, `glow` |
| `licence` (free, model, sound) | `CC0-1.0`, `MIT`, `Public Domain`, `CC-BY-4.0` |

### JSON

A tier is one JSON file, a folder of TSV tables, or a folder holding both (`rules.json`). Any table may be
left out; `note` is free text and any other key is an error.

```json
{
  "note": "rules for one map",
  "textures": {
    "concrete/concretefloor001": { "material": "concrete", "tint": "#b0b0b0" },
    "BOREAS/EFFECTS/*": { "material": "flat" }
  },
  "models": {
    "cs_office/sofa": {
      "stand_in": "crate", "source": "Kenney Survival Kit",
      "url": "https://kenney.nl/assets/survival-kit", "author": "Kenney", "licence": "CC0-1.0"
    }
  },
  "sounds": {
    "ambient/water/": { "stand_in": "", "source": "", "url": "", "author": "", "licence": "" }
  },
  "classes": {
    "func_train*": { "treatment": "mover", "meaning": "a moving platform", "component": "" }
  },
  "materials": {
    "NATURE/WATER*": { "water": "#1d4f5c" },
    "METAL/METALGRATE*": { "kind": "grate" }
  },
  "roles": {
    "func_button[targetname=^door_]": ["door_button"]
  }
}
```

The `free` table gives a generic material id its texture set:

```json
{
  "free": {
    "concrete": {
      "kind": "surfaces/concrete", "source": "ambientCG",
      "url": "https://ambientcg.com/view?id=Concrete047A",
      "author": "Lennart Demes and contributors", "licence": "CC0-1.0"
    }
  }
}
```

### TSV

Tab-separated, one row per line, `#` starts a comment. The columns are the key, then the values in the order above.

```tsv
BOREAS/EFFECTS/*	flat
```

```tsv
sc_entrance_new	factory/door	Kenney Factory Kit	https://kenney.nl/assets/factory-kit	Kenney	CC0-1.0
```

A folder may also hold `environment.json` with `colour`, `ambient` (`[r, g, b, brightness]`), `ambient_chroma` and
`climate` (`temperate`, `rainy`, `snowy`, `arid`, `tropical`, `coastal`, `indoor`), for a map whose light reads wrong.

### Database

The table is `map_mapping` in any SQLite file ([`gsbsp/mappings_db.py`](gsbsp/mappings_db.py)). Nightly shares it.

| Column | Holds |
|---|---|
| `scope`, `game`, `map` | `global`, `game` or `map`; a game row names its game, a map row both |
| `kind` | `texture`, `free`, `model`, `sound`, `class`, `material`, `role` |
| `original`, `matching` | the original name; `exact`, or `pattern` (texture glob, model or sound regex) |
| `replacement` | material id, stand-in id, treatment, material kind or role |
| `data` | JSON object: texture `tint`; class `meaning`, `component`; material `water`, `blend` |
| `source`, `url`, `author`, `licence` | the credit of the replacement |
| `enabled`, `note` | `0` switches a row off |
| `createdAt`, `updatedAt`, `updatedBy` | who changed it and when |

One row exists per `scope, game, map, kind, original`.

Copy JSON or TSV tiers into it. Existing rows are kept unless `--replace` is given:

```bash
python3 -P bsp.py import-mappings rules.json --db mappings.db --scope map --game zombie-zone --map ze_example
python3 -P bsp.py import-mappings ~/maps-repo/tools/convert --db mappings.db --scope game --game zombie-zone
```

Convert with it:

```bash
python3 -P bsp.py import map.bsp --game zz --out out/map --mappings-db mappings.db --mappings-game zombie-zone
python3 -P bsp.py regen zz/map --out out/map --mappings-db mappings.db --mappings-game zombie-zone
```

| Behaviour | Detail |
|---|---|
| Environment | `GS_MAP_MAPPINGS_DB` and `GS_MAP_MAPPINGS_GAME` replace the two options |
| No database | output is the same as without the feature |
| Bad row | named on stderr and skipped; the conversion goes on |
| What reads what | `import` reads texture, free, model and sound rows; `regen` reads every kind |

### The mapping report

Every conversion writes `<map>.mappings.json`: each texture, material, model, sound, sky and entity,
what replaced it, which rule chose that, and what is still unmapped. A shortened example:

```json
{
  "format": "gs-bsp-mappings",
  "version": 1,
  "map": "demo",
  "game": "demo",
  "counts": { "entries": 9, "unmapped": 0 },
  "entries": [
    {
      "kind": "model", "original": "models/props/cs_office/sofa.mdl", "replacement": "crate",
      "rule": "db-map", "unmapped": false, "count": 1,
      "source": "Kenney Survival Kit", "url": "https://kenney.nl/assets/survival-kit",
      "author": "Kenney", "licence": "CC0-1.0"
    }
  ]
}
```

| `rule` | The replacement came from |
|---|---|
| `db-map`, `db-game`, `db-global` | the database |
| `map`, `game`, `addon`, `default` | a file tier |
| `auto:<how>`, `library`, `recorded`, `environment` | a fallback, the model library, an earlier run, the map's light |
| `none` | nothing: the entry is unmapped |

```bash
python3 -P bsp.py mappings ~/maps-repo/world/*/*.json                 # report maps already converted
python3 -P bsp.py mapsounds reports --out sounds --root ~/mapsrc      # the original sounds they name, for internal comparison only
```

### Editing mappings in Nightly

[Nightly](https://github.com/gamemann/nightly) is the web panel that drives the converter.

| Panel page | Converter feature it uses |
|---|---|
| Maps > Mappings | loads the reports; shows originals and replacements side by side (texture and model pictures, sound players); adds and edits `map_mapping` rows |
| Map converter | queues `bsp.py import` with `--mappings-db` (Nightly's own database) and `--mappings-game`, so saved rows apply to the next conversion |
| Maps > map page | compares the converted map with the original built by `bsp.py original` |

Reports and original files reach the panel through two commands, run from a Nightly checkout:

```bash
node --no-warnings bin/nightly.mjs map-mappings reports ~/maps-repo --out bundle --converter . --original-roots ~/mapsrc --basegame ~/game-content
node --no-warnings bin/nightly.mjs map-mappings ingest bundle
```

The bundle holds original game content: keep it out of git and off public hosts. Details are in Nightly's
[map manager guide](https://github.com/gamemann/nightly/blob/main/docs/map-manager.md#mappings).

## Tests

```bash
python3 -P tests/test_gsbsp.py        # reader, boxes, intermediate, on maps written from scratch
python3 -P tests/test_mesh.py          # mesh, movers and the class table
python3 -P tests/test_licence.py       # raw store, licence pass, environment and sound data
python3 -P tests/test_regen.py         # rule tiers, fallbacks, regen, coverage ratchet
python3 -P tests/test_store.py         # the lossless store
python3 -P tests/test_original.py      # the local-reference original
python3 -P tests/test_audit.py         # the brush and floor audit
python3 -P tests/test_readers.py       # the reader plugin interface
python3 -P tests/test_texturemap.py    # the shared texture list
python3 -P tests/test_lift.py          # the shared helpers (flood, classifier, props, lights, plan, .gma)
python3 -P tests/test_provides_licence.py
GSBSP_TEST_MAPS=~/maps python3 -P tests/test_gsbsp.py RealMaps   # and on real maps
```

## Layout

Per-game importers are in `adapters/<repo>/` (launchers stay in each map repository); see [tools/README.md](tools/README.md) for what is where.

| File | What it is |
| --- | --- |
| `gsbsp/reader.py` | `Bsp`: lumps (LZMA too), brushes and hulls, the BSP-tree walk to a model's brushes, faces, displacements, static props, the packed zip; unit and axis helpers |
| `gsbsp/audit.py` | `audit(bsp, out)`: every brush the map's models reach by owner class and CONTENTS kind (solid, detail, window, grate, ladder, clip, playerclip, npcclip, water, slime, sky, nodraw, origin, areaportal), which player-solid ones the output collides with, and a walk test (a 24-unit grid on every exposed top with body room above, inside the sealed world) asking the output for ground under each point; `Hulls` reads a mesh, `Boxes` a box document |
| `gsbsp/boxes.py` | `decompose(planes, hull)`: a brush as boxes, the union of the converters' fixes |
| `gsbsp/docboxes.py` | the importers' shared passes over a *document's* boxes (metres, Godot axes): `within`, `classify_material`, `brush_material_names`, `majority_material`, `suburban_surface`, `widen_doors`, `drop_door_leaves`, `add_doors`, `prune_far_scenery`, `prune_pockets`, `scatter_cover` |
| `gsbsp/intermediate.py` | `build(bsp, credit)` writes the intermediate; `summary` is what `list` prints; `check(doc)` before trusting one |
| `gsbsp/readers.py` | the reader plugin interface: `Reader(name, kind, extensions, read)`, `register`, `read(path, licence=...)` (refuses an input without author, URL and an accepted licence; attaches the record to the result), `load_plugins` (`$GSBSP_READERS`); built in: `bsp-map`. Model, texture, heightmap and sound readers are plugins still to write |
| `gsbsp/sources.py` | finding maps in folders and archives; which game a prefix belongs to; which maps the `*-maps` repositories already have |
| `gsbsp/units.py` | the two scales (`VISUAL` 0.01905, `HULL` 0.0254), `to_game`, `from_metres` |
| `gsbsp/entities.py` | the entity classifier (`classify_entity`), the brush classifier (`classify_brush`), `teleports` / `teleport_destination` / `pad_rect` |
| `gsbsp/mdl.py`, `gsbsp/vtf.py`, `gsbsp/models.py` | the models a map packs in its pakfile: `mdl.parse` (studio v44-49 with vvd and the dx90 strips, LOD 0, body group 0) to triangles and `to_glb`; `vtf.read` (DXT, BGRA, RGB, 16-bit, I8 and the other LDR formats) to a PNG and `base_texture` of a vmt; `models.extract(bsp, dir)` writes `<raw>/models/<path>.glb` (textures embedded) and `models.json` (triangles, bounds, size and centre in metres, materials with average colours); `models.measure(bsp)` is the sizes alone, in memory, for an importer; `match_size` / `compatible` pick the catalogue prop of a measured shape. `standins.shape_matches` is the converter's own use of it: a placed model no name row knows, that the map packs, gets the nearest of the neutral blocks, drums and rocks in `free_model_dims.tsv` by measured shape (limit 0.4, nothing under 8 cm, over 3.5 m or a flat slab), set down on the model's middle at its measured longest side, with `shape: true` in the manifest's `props` and the stand-in credited like any other. Raw store only: the author's art is never shipped, a game's table of free props is chosen by the measured shape |
| `gsbsp/original.py`, `gsbsp/origmodels.py` | the untouched original of a map for local reference: its real textures and models from the pakfile and the installed games, and `doc["original"]` with what could not be found; refuses an output inside git |
| `gsbsp/vpk.py`, `docs/vpk.md` | the base-game archives (`*_dir.vpk`, CRC-checked) and an internal-only decoded-texture cache, both outside git; Valve assets never committed or published |
| `gsbsp/props.py` | `PropTable` and `placed_props`: a map's placed models (entities and static props) matched to a game's own, `model_census` |
| `gsbsp/lights.py` | `to_game` (lights to metres, range and energy, suns apart), `thin`, `thin_by_gap` and `strengthen` (the `--max-lights` loop exactly), `auto` |
| `gsbsp/gamebox.py` | `model_boxes`: a model's brushes as game-metre boxes with the source material and kind |
| `gsbsp/flood.py` | `Flood`: reachable space over boxes with step, jump, drop and head room, and over terrain by slope; `floor_rects`, `keep_starts`, `terrain_walk` |
| `gsbsp/terrain.py` | `Heightfield`: displacement triangles as a heightfield in metres (highest surface wins), `encode`/`decode` (predicted int16 residuals, deflated, with a walk mask), `fit` to a byte budget over the reached ground, `walk_points`, and a skirt (`outer_edges`, `skirt_level`: `swap_terrain` writes one float, `skirt`, and `GSMapTerrain` hangs a double-sided wall from the field's outer rim down to it, mesh only, so a rim over open air never floats with sky under it; holes the field surrounds get none; `skirt=False` leaves it out); the game reads it with `GSMapTerrain` (collision shape, mesh, nav points). Replaces `boxes.terrain_cells`' stepped boxes, which no flood or body could climb past a step per cell |
| `gsbsp/plan.py` | `extract`: a room plan from walls that do not close (seal, outside flood, doorway erosion, rooms on a coarse grid) |
| `gsbsp/gma.py` | `.gma` workshop archives through fastgmad (`sources.find` and `bsp.py` take a `.gma` like a zip) |
| `gsbsp/texturemap.py`, `gsbsp/source_textures.tsv` | the one list of source texture names to generic material ids (`wood_floor`, `carpet`, `brick_red`...) with an optional tint, most specific row first; `bsp.py unmapped` lists what it misses |
| `gsbsp/mesh.py` | `build(bsp)`: every face the map draws as triangles per (model, material) with normals and texture UVs, displacements, the 3D skybox room moved to where it is seen, and one convex hull (points and planes) per player-solid brush; `write`/`read` (`<prefix>.json` + `<prefix>.bin`, `gs-bsp-mesh` v1); `coverage` and `silhouette_diff`, which sample the source and ask the output |
| `gsbsp/footing.py`, `tools/backfill_surfaces.py` | what a hull sounds like underfoot: a `surface` word from the material's `$surfaceprop` or texture name, written by `mesh.py`; the tool adds the words to already published manifests without a reconvert (the `.bin` is untouched) |
| `gsbsp/movers.py` | `links` (the output to input graph) and `generic` (entities kept as data) beside `movers`: doors, buttons, rotators, trains with their paths, lifts and conveyors as records (direction, distance, speed, wait, what opens them); `volumes` (teleport, push, hurt, gravity, water, ladder with brush planes); `destinations` |
| `gsbsp/phys.py`, `gsbsp/phys_models.tsv` | which props are physics bodies (mass, health, material, explosion): the table by model, then the map's own keys, then an editor's choice; a prop a spawn or objective needs stays static |
| `gsbsp/propcollide.py` | where collision and drawing disagree: solid props nothing collides for, reachable hulls with nothing drawn (`bsp.py propaudit --collision`) |
| `gsbsp/classes.py`, `gsbsp/classes.tsv`, `docs/entity-classes.md` | the one table of entity classes (`classes.tsv`: class or `prefix*`, treatment, meaning, runtime component; the default tier of `rules.py`): what each meant in the source and what it becomes (world, drawn, mover, volume, point, data, dropped); `report(bsp)` is the coverage report `mesh` prints, and an undecided class fails it |
| `bsp.py` | the CLI |
| `tests/` | `synth.py` writes a small VBSP file from scratch (v19, v20, v21 in both record orders, a brush entity); `test_gsbsp.py`; `test_mesh.py` (with `faces=True` synth writes the drawn faces too) |

## The intermediate (`gs-bsp-intermediate`, version 1)

One JSON object. Map units and map axes throughout (Z up, 1 unit = 0.01905 m, Godot = (x, z, -y), yaw about +Z from +X); a game converts on the way out, so one document serves games with different scales.

| Key | Holds |
| --- | --- |
| `format`, `version` | `"gs-bsp-intermediate"`, `1`. A reader refuses a newer version (`intermediate.check`) |
| `units` | the conventions above, in words, and `metres_per_unit` (0.01905 by default; `--scale hull` writes 0.0254) |
| `source` | `name`, `file`, `bytes`, `sha256`, `bsp_version`, `revision`: which download this was |
| `credit` | `author`, `page`, `licence`, `no_share_check` (`DATE, STATUS: evidence URL`; STATUS is `none` when nothing forbids it, `ask` when the author or licence wants to be asked first (NC/ND, permission to alter), `forbidden` when the author refuses; `store --audit` counts the unchecked and exits 1 only on `forbidden`), `notes`, and any other key the caller passed (a credit line for the map-change screen). `convert` warns when there is no author or page |
| `world` | `mins`, `maxs`, and the worldspawn `keys` (sky name and so on) |
| `materials` | `[{name, clean}]`; sides and faces index into it. `clean` drops the compiler's decoration |
| `models` | `[{index, entity, origin, mins, maxs, brushes}]`: model 0 is the world, the rest one brush entity each, already moved to the entity's origin |
| `brushes` | `[{id, model, contents, contents_names, player_solid, sides: [{plane: [nx, ny, nz, d], material, flags}], hull: [[x, y, z]...], mins, maxs, boxes}]`. Planes and hull are where the map put the brush. `boxes` is `decompose` at the default 28-unit slab; an adapter with another scale recomputes from `sides` and `hull` |
| `entities` | `[{index, classname, keys, origin?, model_index?}]`, every key as the map wrote it |
| `spawns` | `[{entity, class, team, origin, yaw}]` for the player-start classes the format's games use (`team` is red, blue or any) |
| `lights` | `[{entity, class, origin, colour, brightness, ...}]`, spot cones and the sun's angles included |
| `static_props` | `[{model, origin, angles, solid, skin, scale}]` (model paths only; the models themselves are the author's art and are never used) |
| `counts` | brushes, entities, spawns, lights, static props, displacements |
| `faces`, `displacements` | only with `--faces` / `--displacements`: drawn world polygons by material, and terrain triangles |

## Games

The adapters in `adapters/` convert a map into each game's own document. A map repository (for example fc-dm-maps or zombie-zone-maps) keeps its data and a thin launcher that calls into this converter.

### Playlot world

`adapters/playlot-maps/import_bsp.py <map.bsp> <config>` writes two things into the maps repository. The first is `maps/<id>.json`, the box document. Its boxes are what collides, and they are drawn only when the second output is missing. The second is the world pack, `maps/world/pg_world_<name>/` beside the document (`<name>` is the id without `pgc_`), which is the map as drawn. The pack comes from the mesh route: `bsp.py store` and then `bsp.py regen`. It holds `<id>.json` and `<id>.bin` (`gs-bsp-mesh` v1), `textures/`, `credits.json`, `CREDITS.md` and `<id>.coverage.json`. The pack contains the map's faces and displacements, free (CC0) textures, model stand-ins, `environment` (sky, sun, fog) and the lightmap. The PBR sets and models it points at are written once, under `maps/world/.stores/{pbr,model}-library`. Pass `--no-world` to skip the regen and `--store=<dir>` to choose the lossless store (the default is `$GSBSP_STORE`).

The document names the pack in a top-level `world` key:

```json
"world": {"pack": "pg_world_boreas", "metres_per_unit": 0.01905, "offset": [0.0, -5.123, 0.0],
          "crop": [-148.9, 96.2, -38.9, 186.0, -2.877, 60.123]}
```

| Key | Meaning |
| --- | --- |
| `pack` | the folder under `world/` beside the document; the manifest is `<doc dir>/world/<pack>/<id>.json` and its mesh `<id>.bin` |
| `metres_per_unit` | the scale the pack was made at; it must equal the manifest's `units.metres_per_unit`, otherwise draw the boxes |
| `offset` | metres to add to a pack point to land in the document's frame. The pack is regenerated at `y0 = 0`, so this is the importer's spawn shift undone: `[0, -y_off, 0]` |
| `crop` | optional: the config's `region` in the pack's frame (`x0,z0,x1,z1,ymin,ymax`), as passed to `regen --crop`. Faces, props and entities centred outside it are left out, just as boxes are |

A game draws the pack in place of the box meshes with `GSMapDrawnWorld.attach(parent, mesh, {"transform": Transform3D(Basis.IDENTITY, offset), ...})` and keeps the boxes' collision. When the pack is missing or will not read, or its scale differs, the game draws the boxes. Once the pack exists, the document's `attribution` names the free textures and stand-ins instead of the box grid.

## Used by

### Zee's Games

Zee's Games is a collection of games I made on GameSpice, for demonstration and for fun. They show what the platform can do, and they run on live servers you can join. Anybody can create games on GameSpice, and each addon is its own repository and can be used separately from the games and from the rest of GameSpice.

No game vendors it. Map repositories run it, and these games have adapters in `adapters/`:

- [Airdrift](https://zeesgames.com/airdrift)
- [Dangerous Delivery](https://zeesgames.com/dangerous-delivery)
- [Deathrun](https://zeesgames.com/deathrun)
- [Hide n Seek](https://zeesgames.com/hide-n-seek)
- [Look At Me](https://zeesgames.com/look-at-me)
- [Murder Mystery](https://zeesgames.com/murder-mystery)
- [Playlot](https://zeesgames.com/playlot)
- [Prop Hunt](https://zeesgames.com/prop-hunt)
- [Wipeout](https://zeesgames.com/wipeout)
- [Zombie Zone](https://zeesgames.com/zombie-zone)

The whole collection is at [zeesgames.com](https://zeesgames.com).

## Credits and removal

Converted maps keep their authors' credit and licence; each map's `CREDITS.md` lists them. If you made one of these maps and want it removed, open an issue.

## Documentation

- [`docs/entity-classes.md`](docs/entity-classes.md): Entity classes, and what the importer makes of each.
- [`docs/entity-io-inventory.md`](docs/entity-io-inventory.md): Entities, inputs and outputs of the converted maps, and what works.
- [`docs/standin-ranking.md`](docs/standin-ranking.md): Stand-in ranking.
- [`docs/valve-asset-map-gm_fork.md`](docs/valve-asset-map-gm_fork.md): gm_fork: Valve texture and model replacements.
- [`docs/vpk.md`](docs/vpk.md): Base-game archives (internal only).

## Status

GameSpice is still a big work in progress and in active development. A lot of it works, but it is not ready yet.

GameSpice and the games built on it are now over 1.5 million lines of code as a whole. There is a lot to it, and that is a big part of why things take time. It is developed by one person right now, [gamemann](https://github.com/gamemann).

Expect rough edges and breaking changes. No dates are promised. Report problems on the [issue tracker](https://github.com/gamespice-platform/map-convert/issues).
