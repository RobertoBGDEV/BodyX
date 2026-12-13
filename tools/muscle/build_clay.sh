#!/usr/bin/env bash
# Rebuild the clay athlete end to end and install it for web/clay.html:
#   1. rebuild.py: every visible muscle regrown to the 'mass' preset (tools/muscle/data/build_presets.json)
#   2. skin.py: the clay surface derived from those muscles, with per-vertex muscle labels for the highlight
#   3. copy surface.bxm + surface_labels.{json,bin} to Assets/Clay/
# Usage: tools/muscle/build_clay.sh <python-with-bpy> [workdir]      (about 6 minutes, 8 GB RAM)
set -euo pipefail
PY=${1:?usage: build_clay.sh <python-with-bpy> [workdir]}
WORK=${2:-$(mktemp -d)}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
"$PY" "$HERE/rebuild.py" -- "$WORK/pack" --muscles @"$HERE/data/full_order.txt" --preset mass --mirror --dcap 0.05
"$PY" "$HERE/skin.py" -- "$WORK/pack" "$WORK/skin" --inset 0.009 --blur 2.0 --close-trunk 0.02 --close-limb 0.012 \
  --groove-depth 0.0025 --groove-width 0.005 --label-smooth 80 --fill 0.02 --dsmooth 70 --crotch 80 --final-smooth 20
mkdir -p "$REPO/Assets/Clay"
cp "$WORK/skin/surface.bxm" "$WORK/skin/surface_labels.json" "$WORK/skin/surface_labels.bin" "$REPO/Assets/Clay/"
echo "installed $REPO/Assets/Clay (work files in $WORK)"
