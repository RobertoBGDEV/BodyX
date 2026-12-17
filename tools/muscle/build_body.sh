#!/usr/bin/env bash
# Label one sculpted body (an external model, e.g. an image-to-3D model from 3D AI Studio) with every muscle and
# install it for web/clay.html and the iOS app:
#   1. ai_surface.py     fit to the posed clay build (optionally made exactly symmetric first), the clay build drawn
#                        onto it by non-rigid registration, its labels carried over
#   2. studio_muscles.py the lower body, then the trunk and neck, then the shoulders, arms and hands relabelled from
#                        the atlas's real muscles; deep muscles as x-ray meshes
#   3. group_lines.py    the training groups' outlines into the sculpt's grooves
#   4. borders.py        every muscle border as a smooth curve along the grooves (same areas)
#   5. cut_borders.py    the mesh cut along those curves (colours change on a clean line)
#   6. fibres.py         which way the fibres run on every muscle (tools/muscle/data/fibres.json): fibre texture
#                        coordinates for the surface (fibres.bin) and the deep muscles (deep.bxm)
#   7. clay_pack.py      the app pack, with the muscle map's chart colours and the fibre coordinates
# Usage: tools/muscle/build_body.sh <python-with-bpy> <model.glb> <posed clay dir> <workdir> <install dir> [suffix]
#        [--symmetric] [--shared <dir>,<dir>...]
#   posed clay dir  the clay build after pose.py (build_clay.sh's <workdir>/posed)
#   install dir     e.g. Assets/ClayFit: gets surface.bxm, surface_labels.{json,bin}, deep.{bxm,json}, fibres.bin and
#                   studio_muscles.json (web/clay.js), and the app pack body_clay<suffix>.bxm + catalog_clay<suffix>.json
#                   (web/clay.js and the iOS app look for these names: '' for Assets/ClayStudio, _fit for
#                   Assets/ClayFit, _woman for Assets/ClayFitWoman)
#   --symmetric     for a model whose sides differ (ai_surface.py --symmetric); the labelling mirrors the left side
#   --shared        the other bodies' labelled surfaces (their <workdir>/studio_cut): the muscle map is coloured over
#                   all of them, so every body gets the same colours (clay_pack.py --shared)
# About 13 minutes and 6 GB RAM. Check the model's licence before installing it (see ai_surface.py).
set -euo pipefail
PY=${1:?usage: build_body.sh <python-with-bpy> <model.glb> <posed clay dir> <workdir> <install dir> [suffix] [--symmetric] [--shared dirs]}
MODEL=${2:?model}
POSED=${3:?posed clay dir}
WORK=${4:?workdir}
DEST=${5:?install dir}
SUFFIX=${6:-}
SYM=""
SHARED=()
prev=""
for a in "$@"; do
  [ "$a" = "--symmetric" ] && SYM="--symmetric"
  [ "$prev" = "--shared" ] && SHARED=(--shared "$a")
  prev=$a
done
case "$SUFFIX" in --*) SUFFIX="" ;; esac
HERE=$(cd "$(dirname "$0")" && pwd)
ATLAS="$HERE/../../Assets/Anatomy"
mkdir -p "$WORK"
"$PY" "$HERE/ai_surface.py" -- "$MODEL" "$POSED" "$WORK/studio" $SYM
"$PY" "$HERE/studio_muscles.py" -- "$ATLAS" "$POSED" "$WORK/studio/registered" "$WORK/studio" "$WORK/studio_lower" \
  --region lower --deep
"$PY" "$HERE/studio_muscles.py" -- "$ATLAS" "$POSED" "$WORK/studio/registered" "$WORK/studio_lower" "$WORK/studio_trunk" \
  --region trunk --deep
"$PY" "$HERE/studio_muscles.py" -- "$ATLAS" "$POSED" "$WORK/studio/registered" "$WORK/studio_trunk" "$WORK/studio_arms" \
  --region arms --deep
"$PY" "$HERE/group_lines.py" "$WORK/studio_arms" "$WORK/studio_groups"
"$PY" "$HERE/borders.py" "$WORK/studio_groups" "$WORK/studio_borders"
"$PY" "$HERE/cut_borders.py" "$WORK/studio_borders" "$WORK/studio_cut"
"$PY" "$HERE/fibres.py" -- "$ATLAS" "$POSED" "$WORK/studio/registered" "$WORK/studio_cut"
"$PY" "$HERE/clay_pack.py" -- "$WORK/studio_cut" "$ATLAS/catalog.json" "$WORK/studio_cut" ${SHARED[@]+"${SHARED[@]}"}
mkdir -p "$DEST"
DEST=$(cd "$DEST" && pwd)
(cd "$WORK/studio_cut" && cp surface.bxm surface_labels.json surface_labels.bin deep.bxm deep.json fibres.bin \
  studio_muscles.json "$DEST/")
cp "$WORK/studio_cut/body_clay.bxm" "$DEST/body_clay$SUFFIX.bxm"
cp "$WORK/studio_cut/catalog_clay.json" "$DEST/catalog_clay$SUFFIX.json"
echo "installed $DEST"
