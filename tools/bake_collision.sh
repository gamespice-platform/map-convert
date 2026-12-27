#!/bin/bash
# Give every solid prop of a converted map its collision and its physics body, in the document the game reads.
#   tools/bake_collision.sh <maps repo> [map ids...]
# Works on both layouts: worlds/<id>/<id>.json with a hull table in maps/<id>/<id>.json + .bin (tools/bake_prop_hulls.py),
# and world/zz_world_<id>/<id>.json with `solid_props` rows in maps/<id>.json (they stay as solid_props.sh wrote them).
# Per map: the drawn stand-ins' boxes (tools/prop_boxes.gd), `phys` and `phys_props` (tools/mark_phys.py), the hulls, then
# the collision counts, which may not get worse (bsp.py propaudit --collision --ratchet). regen_worlds.sh runs it last.
# A maps repo's tools/prop_hulls_leave_out.json names the props whose hull would close a way (bake_prop_hulls.py --leave-out).
# Env: GODOT (default godot), GS_MAP_DIR (default ../gs-map), GS_ADDONS_DIR (a directory that already holds the addons),
#   PROP_BOXES (keep the box logs here; a log already there is used), PROP_PROJECT (keep the Godot project here), JOBS (4),
#   HEAVY= (empty) runs Godot unqueued.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
BSP="${GSBSP_PATH:-$HERE/..}/bsp.py"
ROOT="$(cd "${1:?usage: bake_collision.sh <maps repo> [ids...]}" && pwd)"; shift
MAP="${GS_MAP_DIR:-$HERE/../../gs-map}"
STORES="$ROOT"; [ -d "$ROOT/.stores" ] && STORES="$ROOT/.stores"
STORE="$(realpath "$STORES/model-library" 2>/dev/null)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
PROJ="${PROP_PROJECT:-$TMP/proj}"; BOXES="${PROP_BOXES:-$TMP/boxes}"
LEAVE_OUT=; [ -f "$ROOT/tools/prop_hulls_leave_out.json" ] && LEAVE_OUT="$ROOT/tools/prop_hulls_leave_out.json"
mkdir -p "$PROJ/tools" "$PROJ/worlds" "$BOXES" || exit 1

if [ -d "$ROOT/world" ] && [ ! -d "$ROOT/worlds" ]; then
    world() { echo "$ROOT/world/zz_world_$1/$1"; }; game() { echo "$ROOT/maps/$1.json"; }
    ids=("$@"); [ ${#ids[@]} -eq 0 ] && ids=($(cd "$ROOT/world" && ls -d zz_world_* | sed 's/^zz_world_//'))
else
    world() { echo "$ROOT/worlds/$1/$1"; }; game() { echo "$ROOT/maps/$1/$1.json"; }
    ids=("$@"); [ ${#ids[@]} -eq 0 ] && ids=($(ls "$ROOT/maps"))
fi

# The project prop_boxes.gd runs in: gs-map and what it needs, as real files (a link is not scanned the same everywhere).
project() {
    [ -d "$STORE" ] || { echo "bake_collision: no model store at $STORES/model-library" >&2; return 1; }
    [ -f "$PROJ/.imported" ] && return 0
    local name dir from
    for name in gs_map gs_cloud gs_core gs_profile gs_spawn; do
        from=
        for dir in "${GS_ADDONS_DIR:-/nonexistent}/$name" "$MAP/addons/$name" "$MAP/../${name/_/-}/addons/$name"; do
            [ -e "$dir/plugin.cfg" ] && { from="$dir"; break; }
        done
        [ -n "$from" ] || { echo "bake_collision: addon $name not found (set GS_MAP_DIR or GS_ADDONS_DIR)" >&2; return 1; }
        mkdir -p "$PROJ/addons/$name" && cp -rL --no-preserve=mode "$from/." "$PROJ/addons/$name/" || return 1
    done
    printf 'config_version=5\n\n[application]\n\nconfig/name="prop boxes"\nconfig/features=PackedStringArray("4.7", "GL Compatibility")\n\n[rendering]\n\nrenderer/rendering_method="gl_compatibility"\n' > "$PROJ/project.godot"
    cp --no-preserve=mode "$HERE/prop_boxes.gd" "$HERE/prop_boxes.tscn" "$PROJ/tools/" && touch "$PROJ/worlds/.gdignore" || return 1
    ${HEAVY-heavy --} timeout 1800 "${GODOT:-godot}" --headless --path "$PROJ" --import > "$PROJ/import.log" 2>&1 < /dev/null
    [ -f "$PROJ/.godot/global_script_class_cache.cfg" ] || { echo "bake_collision: the project did not import, see:" >&2; tail -5 "$PROJ/import.log" >&2; return 1; }
    touch "$PROJ/.imported"
}

measured() { grep -q "^PROPBOXES id=$1 failed=0" "$BOXES/$1.log" 2>/dev/null; }

boxes() {    # <id> <world prefix>: its box log, measured once
    measured "$1" && return 0
    rm -rf "$PROJ/worlds/$1" && ln -s "$(dirname "$2")" "$PROJ/worlds/$1" || return 1
    ${HEAVY-heavy --} timeout 1800 "${GODOT:-godot}" --headless --path "$PROJ" res://tools/prop_boxes.tscn -- "res://worlds/$1/$1" --store="$STORE" > "$BOXES/$1.log" 2> "$BOXES/$1.err" < /dev/null
    measured "$1" || { echo "$1: prop boxes failed" >&2; grep 'prop_boxes:' "$BOXES/$1.err" | head -5 >&2; return 1; }
}

one() {
    local w g; w="$(world "$1")"; g="$(game "$1")"
    [ -f "$w.json" ] && [ -f "$w.bin" ] || { echo "$1: no world" >&2; return 1; }
    [ -f "$g" ] || { python3 -P "$HERE/mark_phys.py" "$w.json"; return; }    # a world no game document reads yet: only its bodies
    boxes "$1" "$w" || return 1
    python3 -P "$HERE/mark_phys.py" "$w.json" --game "$g" --boxes "$BOXES/$1.log" || return 1
    if [ -f "${g%.json}.bin" ]; then
        python3 -P "$HERE/bake_prop_hulls.py" --world "$w.json" --manifest "$g" --boxes "$BOXES/$1.log" --allow-none \
            ${LEAVE_OUT:+--leave-out "$LEAVE_OUT"} || return 1
        python3 -P "$HERE/face_world_spawns.py" "$w.json" --manifest "$g" --near 0 || return 1    # a spawn may now face a solid prop
    fi
    python3 -P "$BSP" propaudit --collision --ratchet --boxes "$BOXES" "$w.json"
}

for m in "${ids[@]}"; do    # the project only when a map is still to be measured
    measured "$m" || { project || exit 1; break; }
done
for m in "${ids[@]}"; do
    while [ "$(jobs -rp | wc -l)" -ge "${JOBS:-4}" ]; do wait -n; done
    { one "$m" || touch "$TMP/failed"; } &
done
wait
[ ! -e "$TMP/failed" ]
