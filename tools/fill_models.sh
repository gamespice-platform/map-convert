#!/bin/bash
# Fill the boxed props of every world in a maps repository, with before/after evidence, and report what is still short.
#   tools/fill_models.sh <maps repo> [--apply] [--threshold N] [--post] [--out DIR] [ids...]
# Default is a dry run: count each world's props (resolved / boxed / missing), re-pick the picks the fit pass would box
# (`bsp.py modelmap --misfits`, into a scratch dir, so rules/ is untouched), and print which worlds the new picks would change.
# --apply  installs the new picks.tsv, links new library models into the repo's store, regenerates ONLY the changed worlds,
#          counts again, puts back any world whose boxed or missing count grew, then runs the model-store and texture gates.
# --post   posts the table as a note on the Nightly item fill-models-status and files one item per map over the threshold
#          (idempotent: a map's item key is fill-models-<id>). Exit 3 when a map is over the threshold, as the table does.
# --post-only posts from an --out dir an earlier run wrote (the Nightly job measures as the work user and posts as the panel user).
# Evidence (counts, plan, table) is kept in --out (default ~/fill-models/<timestamp>). Regen runs through heavy unless HEAVY= is set.
# The counts are store-based: a lib/ stand-in is "resolved" when its file is in the store the world names, which is what the
# Nightly Map Manager checks. (propaudit's lib_missing is manifest-based and lists own_* and dm_* ids the manifest does not carry.)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CONV="${GSBSP_PATH:-$HERE/..}"
PY="python3 -P"
usage() { echo "usage: fill_models.sh <maps repo> [--apply] [--threshold N] [--post] [--out DIR] [ids...]" >&2; exit 2; }
[ $# -ge 1 ] || usage
REPO="$(cd "$1" && pwd)" || usage; shift
APPLY=0; POST=0; POSTONLY=0; THRESH=10; OUT=""; ids=()
while [ $# -gt 0 ]; do
    case "$1" in
        --apply) APPLY=1 ;;
        --post) POST=1 ;;
        --post-only) POST=1; POSTONLY=1 ;;
        --threshold) THRESH="$2"; shift ;;
        --out) OUT="$2"; shift ;;
        -*) usage ;;
        *) ids+=("$1") ;;
    esac
    shift
done
OUT="${OUT:-$HOME/fill-models/$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$OUT" && chmod 755 "$OUT" || exit 2
FM="$PY $HERE/fill_models.py"
rc=0

if [ "$POSTONLY" = 0 ]; then
$FM count "$REPO" "${ids[@]}" --out "$OUT/before.json" || exit 2
$PY "$CONV/bsp.py" propaudit "$REPO/worlds" --json "$OUT/propaudit-before.json" > "$OUT/propaudit-before.txt" 2>&1

# the picker, into a scratch dir: it reads the committed picks.tsv for every row it keeps
OLD="$CONV/rules/models/picks.tsv"
mkdir -p "$OUT/picks"
if ! $PY "$CONV/bsp.py" modelmap --misfits --out "$OUT/picks" --report "$OUT/picker-report.txt" > "$OUT/modelmap.log" 2>&1; then
    echo "fill_models: modelmap --misfits failed (see $OUT/modelmap.log)" >&2; tail -5 "$OUT/modelmap.log" >&2; exit 2
fi
$FM plan "$REPO" "$OLD" "$OUT/picks/picks.tsv" --before "$OUT/before.json" --out "$OUT/plan.json" || exit 2
changed="$($PY -c 'import json,sys; print(" ".join(sorted(json.load(open(sys.argv[1]))["worlds"])))' "$OUT/plan.json")"

if [ "$APPLY" = 1 ] && [ -n "$changed" ]; then
    :
    # only worlds where a new pick fills a boxed prop: re-picking props that already resolve is churn, so those stay as they are
    fix="$($PY -c 'import json,sys; p=json.load(open(sys.argv[1]))["worlds"]; print(" ".join(sorted(k for k,v in p.items() if v.get("fill_boxed"))))' "$OUT/plan.json")"
    [ -z "$fix" ] && { echo "fill_models: no new pick fills a boxed prop; nothing to regenerate"; APPLY=0; }
if [ "$APPLY" = 1 ]; then
    cp "$OUT/picks/picks.tsv" "$OLD"
    bash "$HERE/refresh_stores.sh" "$REPO" || { echo "fill_models: refresh_stores failed" >&2; exit 2; }
    HEAVY="${HEAVY-heavy --}" bash "$HERE/regen_worlds.sh" "$REPO" $fix > "$OUT/regen.log" 2>&1 || rc=1
    $FM count "$REPO" "${ids[@]}" --out "$OUT/after.json" || exit 2
    # put back any world that got worse
    for w in $($PY -c 'import json,sys
b=json.load(open(sys.argv[1]))["worlds"]; a=json.load(open(sys.argv[2]))["worlds"]
for k in sorted(a):
    if k in b and a[k]["boxed"]+a[k]["missing"] > b[k]["boxed"]+b[k]["missing"]: print(k)' "$OUT/before.json" "$OUT/after.json"); do
        echo "fill_models: $w got worse, restoring it" >&2
        git -C "$REPO" checkout -- "worlds/$w" && rc=1
    done
    $FM count "$REPO" "${ids[@]}" --out "$OUT/after.json" || exit 2
    $PY "$HERE/check_model_store.py" "$REPO" --require-store > "$OUT/model-store.txt" 2>&1 || { echo "fill_models: model store gate failed" >&2; rc=1; }
    tail -1 "$OUT/model-store.txt"
    $PY "$HERE/texture_gate.py" "$REPO" $fix --json "$OUT/texture-gate.json" > "$OUT/texture-gate.txt" 2>&1 || { echo "fill_models: texture gate failed" >&2; rc=1; }
    tail -1 "$OUT/texture-gate.txt"
fi
fi

fi
args=("$OUT/before.json"); [ -s "$OUT/after.json" ] && args+=("$OUT/after.json")
$FM table "${args[@]}" --plan "$OUT/plan.json" --threshold "$THRESH" | tee "$OUT/table.txt"
trc=${PIPESTATUS[0]}
echo "evidence: $OUT"

if [ "$POST" = 1 ]; then
    NIGHTLY="${NIGHTLY:-nightly}"
    $NIGHTLY show fill-models-status >/dev/null 2>&1 || $NIGHTLY add --key fill-models-status --kind check --by nightly \
        --title "Fill models: boxed and missing props per map" \
        --body "Standing item. tools/fill_models.sh in gs-map-convert counts each world's props (resolved / boxed / missing) and posts the table here as a note." >/dev/null
    $NIGHTLY note fill-models-status --file "$OUT/table.txt" >/dev/null
    $PY -c 'import json,sys
for k,v in json.load(open(sys.argv[1]))["worlds"].items():
    n=v["boxed"]+v["missing"]
    if n>int(sys.argv[2]): print(k, n, ",".join(list(v.get("boxed_models",{}))[:6]))' "$OUT/${args[-1]##*/}" "$THRESH" 2>/dev/null |
    while read -r w n models; do
        key="fill-models-$w"
        $NIGHTLY show "$key" >/dev/null 2>&1 && continue
        $NIGHTLY add --key "$key" --kind task --by nightly --repos fc-dm-maps \
            --title "Fill models: $w has $n boxed or missing props" \
            --body "$w has $n props drawn as a block or missing a model (threshold $THRESH). Boxed models: $models. Run tools/fill_models.sh; what no library model fits needs a new model in the art library (rules/models)." >/dev/null
    done
fi
[ "$trc" = 3 ] && [ $rc = 0 ] && rc=3
exit $rc
