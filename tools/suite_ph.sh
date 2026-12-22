#!/usr/bin/env bash
# Run tools/run_suite.sh on the build box: this tree and the sibling checkouts some suites read are mirrored there,
# so the adapter suites run instead of skipping. Nothing runs locally.
#   tools/suite_ph.sh            (SUITE_HOST, default ph-tmc-dev; SUITE_DIR; SUITE_SIBLINGS, where the checkouts are)
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
host=${SUITE_HOST:-ph-tmc-dev}
dir=${SUITE_DIR:-/mnt/fast/map-regen/suite}/$(id -un)-$(printf %s "$root" | sha1sum | cut -c1-8)
rsh="ssh -o BatchMode=yes -o ConnectTimeout=15"
up() { rsync -rltz --delete --chmod=Du+rwx,Fu+rw -e "$rsh" --exclude=.git --exclude=.godot --exclude=__pycache__ "${@:3}" "$1/" "$host:$dir/$2/"; }
sibling() {
	local d
	for d in ${SUITE_SIBLINGS:+"$SUITE_SIBLINGS"} "$(dirname "$root")" /home/gamedev/godot; do
		[ -d "$d/$1" ] && { echo "$d/$1"; return; }
	done
	echo "suite_ph: no $1 checkout (set SUITE_SIBLINGS)" >&2
	return 1
}
$rsh "$host" "mkdir -p $dir/gs-map-convert $dir/gs-map $dir/game-airdrift/tools $dir/mg-deathrun-maps/tools $dir/zombie-zone-maps/tools"
up "$root" gs-map-convert --exclude=/pbr-library --exclude=/model-library
map=$(sibling gs-map)
up "$map" gs-map --exclude=/shotpacks --exclude=/.gpu-siblings
for r in game-airdrift mg-deathrun-maps zombie-zone-maps; do
	d=$(sibling "$r")
	up "$d/tools" "$r/tools"
done
$rsh "$host" "ulimit -v 16000000; HEAVY= nice $dir/gs-map-convert/tools/run_suite.sh"
