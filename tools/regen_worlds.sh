#!/bin/bash
# Store each map's source .bsp and rebuild its world for a converted-maps repository.
#   [SRC=dir] [GAME=arena] tools/regen_worlds.sh <maps repo> [map ids...]
# Credit comes from <maps repo>/maps.json (id, author, source) or else maps/<id>/licence.json.
# A map with a <maps repo>/rules/<id>/ directory (textures.tsv, free_textures.tsv ...) gets it as its map tier (--map-rules).
# An existing world keeps its spawns, skin_materials and art-store licence rows (tools/keep_world_fields.py); surfaces, texture credit and props are rebuilt.
# Every rebuilt world must pass tools/check_world_mesh.py (surface table fits its .bin) and tools/check_model_store.py (its lib/ props are in the model store it names) or the map exits 1; no model store at all stops the run.
# Then applies worlds/<id>/<id>.edits.json, the in-game editor's patch, when the map has one (tools/apply_world_edits.py).
# Then bakes `ffa_spawns` (tools/bake_ffa_spawns.py) into the manifest and the world.
# An arena manifest with no spawn tagged takes each side from the source's spawn classes (tools/tag_spawn_sides.py).
# Spawns that face a wall are turned toward open space (tools/face_world_spawns.py), in both documents.
# Run the arena import first when maps/<id>/<id>.json exists: its settled spawns replace the world's (tools/sync_world_spawns.py).
# Last, the solid props' hulls and physics bodies go into the manifest and its .bin (tools/bake_collision.sh, which needs Godot and gs-map; SKIP_PROP_COLLISION=1 leaves them out).
# Default ids: every maps/<id>. Writes worlds/<id>/<id>.*; art stores are <repo>/.stores/{pbr,model}-library when
# .stores exists (the GameSpice Bootstrap lock-store layout the committed manifests point at), else <repo>/{pbr,model}-library.
set -u
# HEAVY= (empty) runs the regen unqueued, for a box without heavy (gpu.sh py).
HERE="$(cd "$(dirname "$0")" && pwd)"
BSP="${GSBSP_PATH:-$HERE/..}/bsp.py"
ROOT="$(cd "${1:?usage: regen_worlds.sh <maps repo> [ids...]}" && pwd)"; shift
SRC="${SRC:-$ROOT/sources}"; GAME="${GAME:-arena}"
STORES="$ROOT"; [ -d "$ROOT/.stores" ] && STORES="$ROOT/.stores"
# no model store here (a worktree without .stores): the regen would name a directory that does not exist and every lib/ prop would draw as missing
[ -d "$STORES/model-library" ] || { echo "regen_worlds: no model store at $STORES/model-library (link the checkout's .stores first)" >&2; exit 1; }
ids=("$@"); [ ${#ids[@]} -eq 0 ] && ids=($(ls "$ROOT/maps"))
# one Godot project for every map of this run
[ -n "${PROP_PROJECT:-}" ] || { PROP_PROJECT="$(mktemp -d)"; trap 'rm -rf "$PROP_PROJECT"' EXIT; }
rc=0
for m in "${ids[@]}"; do
    # A map id is hyphenated (cp-orange-x3) while its source BSP may keep the underscores (cp_orange_x3.bsp).
    # Only the id itself or the id after a prefix separator (cs_mansion); a bare suffix glob took dm-scarletdevilmansion.bsp for mansion.
    f="$(find "$SRC/" -maxdepth 2 \( -iname "$m.bsp" -o -iname "*[_-]$m.bsp" -o -iname "${m//-/_}.bsp" -o -iname "*[_-]${m//-/_}.bsp" \) | head -1)"
    # No source file named for the id: the lossless store may already hold it as <game>/<id> (a map stored once, e.g. from a versioned archive name). store_alias.py prefers the hashed <game>/<id>~<hash> entry to the bare alias and refuses an entry whose source is no BSP.
    entry=""
    if [ -z "$f" ]; then
        entry="$(python3 -P "$HERE/store_alias.py" "${GSBSP_STORE:-$HOME/mapsrc/store}" "$GAME/$m")"
        # last, the old loose suffix match, for a source named with no separator before the id
        [ -z "$entry" ] && f="$(find "$SRC/" -maxdepth 2 \( -iname "*$m.bsp" -o -iname "*${m//-/_}.bsp" \) | head -1)"
        [ -z "$entry" ] && [ -z "$f" ] && { echo "$m NO SOURCE"; rc=1; continue; }
    fi
    read -r author page < <(python3 -P -c 'import json,sys
r,m=sys.argv[1:3]
try:
    for e in json.load(open(r+"/maps.json"))["maps"]:
        if e["id"]==m: print(e.get("author","unknown").replace(" ","_"), e.get("source","-").replace(" ","_")); sys.exit()
except Exception: pass
try:
    for e in json.load(open(r+"/maps/"+m+"/licence.json")):
        if e.get("author") and e.get("source_url"): print(e["author"].replace(" ","_"), e["source_url"]); sys.exit()
except Exception: pass
print("unknown -")' "$ROOT" "$m")
    # The regen below names the entry by the file's hash, not <game>/<name>: a second, different file of the same name (a cut-off first extraction) keeps the name in the store and made a whole map convert empty.
    [ -n "$f" ] && python3 -P "$BSP" store "$f" --game "$GAME" --author "${author//_/ }" --page "${page//_/ }" --licence "none stated" --no-share-check "credited with removal on request" > /dev/null 2>&1
    mkdir -p "$ROOT/worlds/$m"
    # A regen rebuilds spawns and skin materials from raw BSP; an existing world keeps its own. Never its surfaces: their offsets belong to the old .bin.
    keep=""; [ -f "$ROOT/worlds/$m/$m.json" ] && { keep="${TMPDIR:-/tmp}/keep-$m.json"; cp "$ROOT/worlds/$m/$m.json" "$keep"; }
    ${HEAVY-heavy --} timeout 1800 python3 -P "$BSP" regen "${entry:-$(sha256sum "$f" | cut -c1-16)}" --out "$ROOT/worlds/$m/$m" --pbr-store "$STORES/pbr-library" --model-store "$STORES/model-library" $([ -f "$ROOT/maps/$m/$m.json" ] && echo --tier-manifest "$ROOT/maps/$m/$m.json") $([ -d "$ROOT/rules/$m" ] && echo --map-rules "$ROOT/rules/$m") > "${TMPDIR:-/tmp}/regen-$m.log" 2>&1 < /dev/null
    r=$?; [ $r -ne 0 ] && rc=1
    # a manifest imported before the importer tagged sides takes them from the source, before the sync copies its spawns into the world (tools/tag_spawn_sides.py)
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && python3 -P "$HERE/tag_spawn_sides.py" "$ROOT/maps/$m/$m.json" ${f:+--bsp "$f"} > /dev/null
    # a manifest imported before the rules for a map with no usable bake, or for fog that hides the map, gets them here (tools/relight_manifest.py)
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && { python3 -P "$HERE/relight_manifest.py" "$ROOT/maps/$m/$m.json" ${f:+--bsp "$f"} || { r=1; rc=1; }; }
    # team spawns in a sealed room over a team teleport (wn71) move to that teleport's destination, in the manifest (tools/spawns_through_teleports.py)
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && { python3 -P "$HERE/spawns_through_teleports.py" "$ROOT/maps/$m/$m.json" "$ROOT/worlds/$m/$m.json" ${f:+--bsp "$f"} || { r=1; rc=1; }; }
    # a control point the importer left inside solid takes the source's own position back from the world, in the manifest (tools/settle_control_points.py)
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && { python3 -P "$HERE/settle_control_points.py" "$ROOT/maps/$m/$m.json" "$ROOT/worlds/$m/$m.json" > /dev/null || { r=1; rc=1; }; }
    # the world's spawns are the arena importer's settled ones (on the floor, facing open space, 16 a team), not the raw BSP entities
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && python3 -P "$HERE/sync_world_spawns.py" "$ROOT/maps/$m/$m.json" "$ROOT/worlds/$m/$m.json" > /dev/null
    [ -n "$keep" ] && { [ $r -eq 0 ] && python3 -P "$HERE/keep_world_fields.py" "$keep" "$ROOT/worlds/$m/$m.json" > /dev/null; rm -f "$keep"; }
    # a stand-in's box that leaves no lane out of a spawn door gives up its last few decimetres (tools/clear_spawn_exits.py)
    [ $r -eq 0 ] && { python3 -P "$HERE/clear_spawn_exits.py" "$ROOT/worlds/$m/$m.json" || { r=1; rc=1; }; }
    # a surface table that does not fit its bin draws garbage (arches, holes); fail the map rather than ship it
    [ $r -eq 0 ] && { python3 -P "$HERE/check_world_mesh.py" "$ROOT/worlds/$m/$m" || { r=1; rc=1; }; }
    # every lib/ prop's model must be in the store the world names (tools/check_model_store.py)
    [ $r -eq 0 ] && { python3 -P "$HERE/check_model_store.py" "$ROOT" "$m" --require-store > /dev/null || { r=1; rc=1; }; }
    # the in-game editor's committed patch goes over the kept world on every regen (tools/apply_world_edits.py; idempotent, fails on a set whose item is gone)
    edits="$ROOT/worlds/$m/$m.edits.json"
    [ $r -eq 0 ] && [ -f "$edits" ] && { python3 -P "$HERE/apply_world_edits.py" "$edits" "$ROOT/worlds/$m/$m.json" > /dev/null || { r=1; rc=1; }; }
    # spawns the source left facing a wall (no angle in the entity) turn toward open space, in the world and the manifest the game reads (tools/face_world_spawns.py); before the bake so ffa sites see the final world
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && python3 -P "$HERE/face_world_spawns.py" "$ROOT/worlds/$m/$m.json" --manifest "$ROOT/maps/$m/$m.json" > /dev/null
    # free-for-all sites baked from the finished world's floor into both documents, so the game need not search at load (tools/bake_ffa_spawns.py); needs the arena manifest
    [ $r -eq 0 ] && [ -f "$ROOT/maps/$m/$m.json" ] && python3 -P "$HERE/bake_ffa_spawns.py" "$ROOT/maps/$m/$m.json" "$ROOT/worlds/$m/$m.json" > /dev/null
    # what is drawn solid is solid, nothing else is, and the loose props are bodies; after the bake above, whose sites a prop may stand on (tools/bake_collision.sh)
    [ $r -eq 0 ] && [ -z "${SKIP_PROP_COLLISION:-}" ] && [ -f "$ROOT/maps/$m/$m.bin" ] && { PROP_PROJECT="$PROP_PROJECT" bash "$HERE/bake_collision.sh" "$ROOT" "$m" || { r=1; rc=1; }; }
    echo "$m exit $r"
done
exit $rc
