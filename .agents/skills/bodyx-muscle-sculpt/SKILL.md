---
name: bodyx-muscle-sculpt
description: Sculpt and evaluate superficial athletic anatomy on the registered BodyX athlete in Blender, preserving semantic selection and cutaways.
---

# Sculpting the BodyX athlete

Use this skill when changing the athlete's visible muscular anatomy. Read [the surface anatomy context](references/surface-anatomy.md) before assigning a form to skin. Check the user's actual reference image at full size if available. Record which view, pose and loading condition it depicts. A dissected plate establishes the order and direction of muscles. An unflexed athlete has softer separations.

1. Render the current model in matte clay from the intended camera. Record camera position, orthographic span, lights and exposure. Check front, three-quarter and back. Locate the sternum, clavicles, acromia, elbows, iliac crests, patellae and ankles on the registered atlas.
2. Inspect the corresponding internal muscle objects in the Blender atlas. Trace where each superficial belly broadens, changes direction and becomes tendon. Mark interfaces shared with the next muscle. Preserve bone landmarks, joint widths, pose and individual proportions.
3. Establish silhouette and broad masses first. Shape the anterior axillary fold, taper both deltoid and biceps towards the humerus and elbow, wrap the latissimus around the posterior axilla and stagger the two calf bellies. Preserve a quiet tendon interval. Give each major form its own editable Blender shape key.
4. Work on the continuous registered sculpt. Apply smooth, tapered displacement over several edges. Author local cross-sections with explicit attachment positions. Blend across the surface normals at shared boundaries and constrain the rise at the sternum, elbows, knee and Achilles. Review the fitted head and extremities against the baseline.
5. Render with contours disabled and one matte material. At matched framing compare the anterior axillary fold, deltoid insertion, posterior armpit, medial knee and calf taper. Inspect the oblique view for stripes, stacked beads or tubes. Widen or diminish any feature that reads as an incision. Turn lines back on only after the volumes read independently.
6. Bake the approved form into the existing mobile mesh. Keep the layered sculpt in the Blender master. Check the semantic ID set, internal geometry, true contour-off viewer, one upper- and one lower-body exercise, cutaway selection and a mobile viewport. Save the comparison and the old runtime pack.

The executable study is in `tools/obsidian/v2/muscle_sculpt.py`. Rebuild the baseline using `v2/build.py` if its registered surface is missing. Use the configured BodyX Python and run the sculpt from the project root. The Blender studio tool accepts the resulting pack and continuous surface.

## Rebuild this study

From the project root, run the following after preparing the V2 registered body. The first command writes the candidate to `out/muscle-study`. The second exports the editable master and an exterior GLB from that candidate.

```sh
/workspace/.bodyx-3d/venv/bin/python tools/obsidian/v2/muscle_sculpt.py
BODYX_PACK="$PWD/out/muscle-study" BODYX_DELIVERY="$PWD/out/muscle-study/delivery" \
  /workspace/.bodyx-3d/bin/blender-bodyx -b -P tools/obsidian/studio.py -- front back three-quarter
```

Optimize the exported GLB with `tools/obsidian/optimize.mjs` using the project’s glTF Transform dependencies and its three arguments (raw GLB, destination GLB and candidate BXM). In Blender, hide the visible **Obsidian · surface** collection and reveal **Sculpt master · isolate to edit**. Select the continuous body and use its named shape keys in Object Data Properties. The runtime BXM holds the full anatomical atlas. The portable GLB contains the exterior with semantic metadata.
