#!/usr/bin/env bash
# Rebuild the clay athlete end to end and install it for web/clay.html:
#   1. rebuild.py: every visible muscle regrown to the 'mass3' preset (tools/muscle/data/build_presets.json):
#      soft growth cap, smoothed floor height, belly peaks per muscle (tools/muscle/data/muscle_specs.json)
#   2. skin.py: the clay surface derived from those muscles, with per-vertex muscle labels for the highlight;
#      larger fills and extra smoothing round the hips, knees, elbows, shoulders and upper back
#   3. pose.py: the relaxed standing pose (palms toward the thighs, soft elbows, curled fingers, toes out)
#   4. copy surface.bxm + surface_labels.{json,bin} to Assets/Clay/
#   5. with a studio model (GLB/OBJ, e.g. from 3D AI Studio): ai_surface.py carries the muscle labels onto it
#      (check the model's licence before shipping it); studio_muscles.py then relabels the lower body, then the trunk
#      and neck, then the shoulders, arms and hands, from the atlas's real muscles and writes the deep ones as x-ray
#      meshes (each pass starts from the last one's output and keeps its deep meshes); group_lines.py moves the
#      outlines of the training groups (chest, shoulders, abs...) into the sculpt's grooves; borders.py redraws every
#      muscle border as a smooth curve along the grooves (same areas); cut_borders.py cuts the mesh along those curves,
#      so colours and per-muscle meshes change on a clean line; clay_pack.py builds the app pack, with the muscle map's
#      chart colours; all of it is installed to Assets/ClayStudio/ and docs/anatomy/{lower-body,trunk,arms}.md are
#      regenerated
# Usage: tools/muscle/build_clay.sh <python-with-bpy> [workdir] [studio-model.glb]
#        (about 12 minutes and 10 GB RAM, plus about 8 minutes for a studio model)
set -euo pipefail
PY=${1:?usage: build_clay.sh <python-with-bpy> [workdir]}
WORK=${2:-$(mktemp -d)}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
"$PY" "$HERE/rebuild.py" -- "$WORK/pack" --muscles @"$HERE/data/full_order.txt" --preset mass3 --mirror --dcap 0.05 \
  --soft --hsig 2.0,3.0
"$PY" "$HERE/skin.py" -- "$WORK/pack" "$WORK/skin" --inset 0.009 --blur 2.0 --close-trunk 0.02 --close-limb 0.012 \
  --groove-depth 0.0025 --groove-width 0.005 --label-smooth 80 --fill 0.02 \
  --fill-zones hips:0.045,knees:0.03,elbows:0.03,shoulders:0.03 --final-zones hips:40,back:30 --hip-relax 60 \
  --nsmooth 80 --dsmooth 70 --crotch 80 --final-smooth 20
"$PY" "$HERE/pose.py" -- "$WORK/skin" "$WORK/pack" "$WORK/posed"
"$PY" "$HERE/review/measure.py" "$WORK/posed" "$WORK/pack/catalog.json" --json "$WORK/posed/girths.json" || true
mkdir -p "$REPO/Assets/Clay"
cp "$WORK/posed/surface.bxm" "$WORK/posed/surface_labels.json" "$WORK/posed/surface_labels.bin" "$REPO/Assets/Clay/"
echo "installed $REPO/Assets/Clay (work files in $WORK)"
if [ -n "${3:-}" ]; then
  "$PY" "$HERE/ai_surface.py" -- "$3" "$WORK/posed" "$WORK/studio"
  "$PY" "$HERE/studio_muscles.py" -- "$REPO/Assets/Anatomy" "$WORK/posed" "$WORK/studio/registered" "$WORK/studio" \
    "$WORK/studio_lower" --region lower --deep
  "$PY" "$HERE/studio_muscles.py" -- "$REPO/Assets/Anatomy" "$WORK/posed" "$WORK/studio/registered" "$WORK/studio_lower" \
    "$WORK/studio_trunk" --region trunk --deep
  "$PY" "$HERE/studio_muscles.py" -- "$REPO/Assets/Anatomy" "$WORK/posed" "$WORK/studio/registered" "$WORK/studio_trunk" \
    "$WORK/studio_arms" --region arms --deep
  "$PY" "$HERE/group_lines.py" "$WORK/studio_arms" "$WORK/studio_groups"
  "$PY" "$HERE/borders.py" "$WORK/studio_groups" "$WORK/studio_borders"
  "$PY" "$HERE/cut_borders.py" "$WORK/studio_borders" "$WORK/studio_cut"
  "$PY" "$HERE/clay_pack.py" -- "$WORK/studio_cut" "$REPO/Assets/Anatomy/catalog.json" "$WORK/studio_cut"
  mkdir -p "$REPO/Assets/ClayStudio"
  (cd "$WORK/studio_cut" && cp surface.bxm surface_labels.json surface_labels.bin deep.bxm deep.json studio_muscles.json \
    body_clay.bxm catalog_clay.json "$REPO/Assets/ClayStudio/")
  python3 "$HERE/anatomy_doc.py" lower_body "$REPO/docs/anatomy/lower-body.md"
  python3 "$HERE/anatomy_doc.py" trunk "$REPO/docs/anatomy/trunk.md"
  python3 "$HERE/anatomy_doc.py" arms "$REPO/docs/anatomy/arms.md"
  echo "installed $REPO/Assets/ClayStudio"
fi
