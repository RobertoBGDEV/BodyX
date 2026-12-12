# BodyX character handoff

## Current default

Continue from [the athletic upper-body master](../production/BodyX-Upper-Body/BodyX-Upper-Body.blend). The matching [mobile exterior](../production/BodyX-Upper-Body/BodyX-Upper-Body.glb), [design portfolio](../production/BodyX-Upper-Body/Upper-body-portfolio.pdf), [before and after](../production/BodyX-Upper-Body/Upper-body-comparison.jpg) and [actual viewer captures](../production/BodyX-Upper-Body/viewer) accompany it. The running web and native apps consume the full atlas in Assets/Obsidian. Open the web viewer at /web/ on a server rooted at the checkout.

## Work completed

- Configured Blender 4.3.2, headless Cycles rendering, GLB import/export, Python geometry tools and Chromium/WebGL capture on the cloud machine. The render and GLB material smoke study is in production/BodyX-3D. The research guide covers cloud/local workflows, reconstruction, texturing, benchmarks and relighting in production/BodyX-3D-Research.
- Built editable photographic athlete studies, then registered a scan-based face, refined skin, eyes, curls, upper-body forms and viewer shading. Historical masters, exports, texture work and comparisons are in production/BodyX-Athlete, BodyX-Next and BodyX-Refined.
- Switched the active art direction to a graphite anatomical sculpture. The web and native viewers support semantic anatomical contours, orange role-based activation, search, selection, cutaways, rotation and zoom. Anatomy and Exercise modes use the underlying atlas. Earlier looks remain accessible through the fallbacks.
- Reconstructed the V2 external body over the registered atlas and compared three museum cast heads under matched lighting. The selected portrait adapts Lansdowne Heracles. Head candidates, four-angle renders and activation demos are in production/BodyX-Obsidian-V2.
- Built a continuous muscle sculpt with 18 editable layers, preserving the pose, internal anatomy and cutaway registration. The gym-athlete pass brought the master to 29 layers. It rebalanced the clavicular and sternocostal chest, rear deltoid, biceps, triceps, scapular planes and lateral lat sweep. The lower-body study carries forward.
- Compared a press-dominant and a balanced upper body against gym photographs, OpenStax plates and height-matched ANSUR II measurements. The selected design measures 176.7 cm tall, 54.6 cm across the deltoids, 31.7 cm across the waist and 31.0 cm in chest depth. The breadth ratio is 1.720. ANSUR II is a military comparison sample. The measured chest remains deep relative to it.

## Continue sculpting

In Blender hide **Obsidian · surface**, reveal **Sculpt master · isolate to edit**, select the continuous body and open its shape keys. The visible runtime mesh is a baked, semantically partitioned copy. Direct manual edits to the master need transferring to the publishing pipeline to survive a scripted rebuild.

Read [.agents/skills/bodyx-muscle-sculpt/SKILL.md](../.agents/skills/bodyx-muscle-sculpt/SKILL.md) and its linked surface anatomy notes. The current generator is tools/obsidian/v2/muscle_sculpt.py with --upper-body. It writes the candidate to out/upper-body. surface.py transfers the inlay and cut regions. studio.py produces the Blender master and raw GLB. optimize.mjs optimizes the exterior and checks its semantic metadata. Exercise logic and viewer shading are in web/viewer.js and web/obsidian.js. The equivalent native integration is under App/Sculpture and App/AppModel.swift.

On the configured cloud machine, run the following from the checkout root. The three saved source files restore the baseline registered body and decoded cast on a clean checkout.

```sh
mkdir -p out/obsidian-v2
cp production/BodyX-Upper-Body/sculpt-source/* out/obsidian-v2/
/workspace/.bodyx-3d/venv/bin/python tools/obsidian/v2/muscle_sculpt.py --upper-body
BODYX_PACK="$PWD/out/upper-body" BODYX_DELIVERY="$PWD/out/upper-body/delivery" \
  /workspace/.bodyx-3d/bin/blender-bodyx -b -P tools/obsidian/studio.py -- front side back three-quarter
npm install --prefix tools/obsidian
node tools/obsidian/optimize.mjs out/upper-body/delivery/BodyX-Upper-Body.glb out/upper-body/optimized.glb out/upper-body/body_obsidian.bxm
```

## Verification and open points

The final pass checked 642 semantic IDs and region mappings, triangle orientation on the 166,440-face welded sculpt, search and biceps selection, cutaways, and bench press, lat pulldown and leg extension activation. The portable GLB contains 73 exterior objects. Use the BXM or the editable master to work with the internal anatomy. The mobile captures use a browser viewport. Physical-device frame time, native iOS presentation and memory use still need measurement.

Use the same camera, clay material, exposure and pose for future comparisons. The last separately mentioned user-uploaded reference was unavailable for direct matching. See [asset licensing](../LICENSE-ANATOMY.md) and the per-object SMK credits. The Obsidian derivative carries CC BY-SA 4.0. The distributor marked the classical casts public domain; direct museum confirmation remains outstanding. The earlier scan-based portrait has unresolved likeness rights. The latest portfolio links the reference images, keeping them outside the active model.
