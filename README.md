# BodyX

A skin-covered athlete you can explore. Turn him around and tap anywhere: the tap goes through the skin to the actual muscle underneath. The skin opens over it, the muscle turns orange, the rest of the body turns grey, and a sheet lists the exercises that train it. Switch to **Anatomy** to open the skin wherever you tap and peel down to the deep muscles, or to **Exercise** to see every muscle a lift uses, coloured by role.

Native iPhone app (SwiftUI + RealityKit), with a web version of the same experience (three.js, phones and desktop).

| | |
|---|---|
| **Character** | One model for everything. The skin is MakeHuman's full-body mesh (CC0): posed onto the anatomy's own joints with MakeHuman's rig (palms forward, like the anatomy), fitted to the muscles' overall shape (without carving between them), with real hands, feet, navel and nipples, and welded edge to edge to the head along the jaw line (`make_body.py`). The head is fitted to the face turnaround photos: landmarks and the profile set its shape and the depth of the eyes, and the photos, aligned by optical flow, become its skin texture. The neck and head carriage are fitted to the photos too (`neck_fit.py`), and the face carries small left/right differences (no real face is mirror-symmetric). Real photographed skin micro-detail (pores, fine lines, gloss) comes from a Microsoft Rocketbox head (MIT), registered to our head in 3D and carried over in texture space, with the source's own folds and wrinkles filtered out (`skin_detail.py`); the body gets a tile of the same pores. Eyes: a smaller warm-brown iris, a dark pupil, lashes rooted on the lid margins, a wet line on the lower lid. Hair is hundreds of separate ringlet curls with drifting radius and pitch, split tips, frizz and strays: tens of thousands of strands in the studio renders, alpha-tested hair cards on phones. |
| **Muscles** | 319 individual muscles (plus tendons, aponeuroses and bones) with stable ids, names, left/right and layers, from Z-Anatomy / BodyParts3D. Each one carries its fibre direction. |
| **Body · Anatomy · Exercise** | **Body:** the skin-covered character; selecting a muscle cuts the skin away over exactly that muscle. **Anatomy:** tap the skin to open local cutaways, reveal everything, peel layers, isolate. **Exercise:** the movers of a lift revealed and coloured primary / secondary / stabiliser. |
| **Links** | Muscle → its training target → ranked exercises; exercise → its targets → the actual muscles (both sides). 43 training targets, 70 exercises, 7 Exercise Labs, 13 cited studies. |
| **Phones** | Body mode draws about 300k triangles in 87 draw calls. A cutaway only draws the anatomy near it. The pack is 15 MB. |
| **Studio view** | A pre-rendered 36-angle turntable of the statue (Military Press board style), with a pixel-exact muscle map under every frame. See [docs/HERO_PIPELINE.md](docs/HERO_PIPELINE.md). |
| **App** | Atlas · Library · Train (SwiftData log, rest timer, Live Activity) · Progress (weekly volume / recovery painted on the body) · Ask (on-device Apple Intelligence where available) · AR placement · widget |

<p align="center">
  <img src="docs/images/app_body.jpg" width="24%" alt="Body mode: the skin-covered athlete">
  <img src="docs/images/app_select.jpg" width="24%" alt="Tap the chest: the skin opens over the pectoralis major, which turns orange">
  <img src="docs/images/app_anatomy.jpg" width="24%" alt="Anatomy mode: a local cutaway over the thigh with rectus femoris selected">
  <img src="docs/images/app_exercise.jpg" width="24%" alt="Exercise mode: barbell bench press, primary and secondary muscles">
</p>
<p align="center">
  <img src="docs/images/studio_front.jpg" width="24%" alt="Studio sculpture, front">
  <img src="docs/images/studio_back.jpg" width="24%" alt="Studio sculpture, back">
  <img src="docs/images/studio_tap.jpg" width="24%" alt="Tap the side delt: it lights up and the view zooms in">
  <img src="docs/images/studio_chip.jpg" width="24%" alt="Pick Hamstrings: the sculpture turns to the back and zooms in">
</p>
<p align="center">
  <img src="docs/images/front.jpg" width="24%" alt="Sculpture, front">
  <img src="docs/images/back.jpg" width="24%" alt="Sculpture, back">
  <img src="docs/images/torso.jpg" width="24%" alt="Torso close-up with fibres">
  <img src="docs/images/back_close.jpg" width="24%" alt="Back close-up with fibres">
</p>
<p align="center">
  <img src="docs/images/web-2_tap.jpg" width="24%" alt="Tap a muscle: it glows and the camera flies in">
  <img src="docs/images/web-3_isolate.jpg" width="24%" alt="Isolate the muscle on the skeleton">
  <img src="docs/images/web-5_deep.jpg" width="24%" alt="Peel a layer and tap a deep muscle">
</p>

## Run the iOS app

Requirements: a Mac with **Xcode 16 or later** (Xcode 26 recommended; Liquid Glass and Apple Intelligence features need the iOS 26 SDK), and an iPhone on **iOS 17+**.

```bash
brew install xcodegen
xcodegen generate          # creates BodyX.xcodeproj from project.yml
open BodyX.xcodeproj
```

In Xcode, select the **BodyX** target, then **Signing & Capabilities**, and pick your team (repeat for **BodyXWidgets**). Run on a device. The simulator works too, but AR and Live Activities need hardware.

> The project was written without access to a Mac, so it has not been compiled yet. Expect a first build pass to fix small API mismatches. Platform-neutral logic lives in `Packages/BodyXCore` with unit tests (`swift test` in that folder, or ⌘U in Xcode).

## Web preview (any device, including iPhone Safari)

```bash
python3 -m http.server 8000      # from the repo root
# open http://localhost:8000/web/              (skin-covered athlete: Body · Anatomy · Exercise)
#      http://localhost:8000/web/hero.html     (studio view)  ·  /web/?model=anatomical  (full écorché)
```

The preview loads the same `Assets/Anatomy/body.bxm` the app ships. Tap a muscle to fly in, use DEPTH to peel layers, and search by name.

## Repository map

```
App/                    SwiftUI app (Atlas, Library, Exercise Lab, Compare, Train, Progress, Ask, AR, Onboarding)
  Sculpture/            RealityKit sculpture: mesh pack → entities, materials, picking, orbit camera
Packages/BodyXCore/     Pure-Swift core: BXM decoder, catalog, content, picking maths, analytics, search (+ tests)
Widgets/                Muscle-of-the-day widget + rest-timer Live Activity
Shared/                 ActivityKit attributes shared by app + widget
Assets/Anatomy/         body.bxm (mesh pack), catalog.json, fibre textures   ← CC BY-SA 4.0 (see LICENSE-ANATOMY.md)
Assets/Hero/            studio frames (WebP), muscle-ID maps (PNG), hero_regions.json  ← CC BY-SA 4.0
Content/content.json    Targets, exercises, labs, studies                   ← built by tools/content/build_content.py
tools/anatomy-pipeline/ Blender (bpy) pipeline that builds the sculpture from Z-Anatomy
tools/render/           Studio turntable + muscle-ID maps (Cycles), packed into Assets/Hero
tools/content/          Content source + validator
web/                    three.js preview viewer (bxm.js decoder shares the app's format)
docs/PLAN.md            Product plan and research
```

## Rebuild the sculpture

```bash
python3 -m venv .venv && .venv/bin/pip install bpy numpy pillow scipy
git clone --depth 1 https://github.com/Z-Anatomy/Models-of-human-anatomy za && (cd za && unzip -o Z-Anatomy.zip)
.venv/bin/python tools/anatomy-pipeline/build_model.py -- za/Z-Anatomy/Startup.blend Assets/Anatomy
python3 tools/anatomy-pipeline/make_fibre_textures.py Assets/Anatomy 1024
python3 tools/content/build_content.py Assets/Anatomy/catalog.json

# Sculpted athlete variant (head from the MakeHuman base mesh, CC0)
git clone --filter=blob:none --no-checkout https://github.com/makehumancommunity/makehuman mh && (cd mh && git checkout HEAD -- \
  makehuman/data/3dobjs/base.obj makehuman/data/targets/{macrodetails,head,chin,cheek,nose,eyes,eyebrows,forehead,mouth,neck})
.venv/bin/python tools/anatomy-pipeline/make_head.py -- mh/makehuman/data Assets/Anatomy/body.bxm build/head
.venv/bin/python tools/anatomy-pipeline/build_model.py -- za/Z-Anatomy/Startup.blend build/athlete --variant athlete --head build/head
# skin, patches, head with real-time hair, decimated muscles -> the app's pack
.venv/bin/python tools/anatomy-pipeline/make_skin.py -- build/athlete/body.bxm build/athlete/catalog.json Content/content.json build/head Assets/Anatomy

# Photoreal character. The head is fitted to the face turnaround (landmarks in tools/anatomy-pipeline/
# reference/face_reference.json; the photo itself is not in the repo) and cut along the jaw line; the body is
# MakeHuman's full-body mesh posed onto the anatomy with its own rig and fitted to the muscles (make_body.py),
# welded to the head; the pack then cuts that skin into the cutaway patches. Order matters: head, body, skin.
(cd mh && git checkout HEAD -- makehuman/data/rigs makehuman/data/targets/{armslegs,torso,stomach,hip,measure})
.venv/bin/python tools/anatomy-pipeline/make_head.py -- mh/makehuman/data Assets/Anatomy/body.bxm build/head \
  --ref tools/anatomy-pipeline/reference/face_reference.json
.venv/bin/python tools/anatomy-pipeline/make_body.py -- mh/makehuman/data build/athlete/body.bxm build/athlete/catalog.json build/head build/body
.venv/bin/python tools/anatomy-pipeline/make_skin.py -- build/athlete/body.bxm build/athlete/catalog.json Content/content.json build/head Assets/Anatomy \
  --body build/body
# what covers each muscle (a selected muscle lying under others gets them out of the way in the apps)
.venv/bin/python tools/anatomy-pipeline/annotate_cover.py -- Assets/Anatomy/body_athlete.bxm Assets/Anatomy/catalog_athlete.json
.venv/bin/python tools/anatomy-pipeline/annotate_cover.py -- Assets/Anatomy/body.bxm Assets/Anatomy/catalog.json
.venv/bin/pip install opencv-python-headless       # optical-flow alignment of the photos
# real skin micro-detail (pores, fine lines, gloss): one Rocketbox avatar's textures and mesh (MIT licence)
git clone --filter=blob:none --no-checkout https://github.com/microsoft/Microsoft-Rocketbox rocketbox && (cd rocketbox && \
  git checkout HEAD -- Assets/Avatars/Adults/Male_Adult_13/Textures/m010_head_{color,normal,specular}.tga \
  Assets/Avatars/Adults/Male_Adult_13/Export/Male_Adult_13.fbx)
.venv/bin/python tools/render/render_photo.py -- --pack Assets/Anatomy --head build/head --content Content/content.json \
  --face-photo face_turnaround.png --face-ref tools/anatomy-pipeline/reference/face_reference.json \
  --skin-detail rocketbox/Assets/Avatars/Adults/Male_Adult_13 --out build/photo --bake build/bake
python3 tools/render/install_textures.py build/bake build/photo build/head Assets/Anatomy
python3 tools/render/make_hair_texture.py Assets/Anatomy/hair_strands.png
# photographic stills (Cycles, one continuous skin): add --body build/body --bg studio
#   --views face_front,face_tq,face_tq_l,face_side,face_close,bust,bust_front,eye_close,front,tq,side,back
# Without --skin-detail (or with --asym 0 in make_head, --iris-scale 1 here) the earlier character is rebuilt;
# its textures are kept in Assets/Fallback/Anatomy until the upgrade is validated.

# Studio view (render from the full-detail build, not the phone pack): turntable + ID maps, then pack
.venv/bin/python tools/render/render_hero.py -- --bxm build/athlete/body.bxm --catalog build/athlete/catalog.json \
  --content Content/content.json --textures Assets/Anatomy --head build/head --out build/hero --frames 36 --size 720x1280 --samples 40
python3 tools/render/pack_hero.py build/hero Assets/Hero
# after a group / target correction only the ID maps change (the frames stay): re-render them with
# --ids-only against the catalog the frames were rendered from, with the corrected groups, and pack
```

The pipeline welds and smooths each mesh, peels the body with ray casts to find each structure's layer, decimates to a per-layer budget, and computes a fibre parameterisation per muscle (curved centreline, flat-sheet or fan mode, with direction hints for pecs, lats, traps, deltoid heads, obliques, glutes…). It then writes the compact `BXM1` mesh pack.

## Anatomical validation

Passing a tap test is not proof that the right muscle lights up. Two audits check the meshes and what
the app shows against anatomy, for the priority muscles in `tools/anatomy-pipeline/reference/anatomy_spec.json`
(deltoid parts, pectoralis major heads, biceps and triceps heads, trapezius parts, latissimus dorsi; both sides):

```bash
# geometry: attachments (origin + insertion bones within 1 cm), side, left/right mirroring, anatomical
# order against neighbours, overlaps, and the tap test: rays from the skin must meet the same muscle the
# unsculpted source anatomy puts there (a neighbour poking through shows as lost territory)
.venv/bin/python tools/anatomy-pipeline/validate_anatomy.py -- Assets/Anatomy/body_athlete.bxm Assets/Anatomy/catalog_athlete.json \
  --reference Assets/Anatomy/body.bxm --reference-catalog Assets/Anatomy/catalog.json --out build/anatomy_report.json
# the app: selects each muscle by id in web/index.html, compares the on-screen highlight with the mesh's
# own id pass (precision: nothing else lit), checks it lies between its attachments, the sheet's name and
# side, and that Body mode's cutaway really shows it. Needs playwright, pngjs and three@0.160.0.
node tools/validate/render_audit.cjs --report build/anatomy_report.json --out build/render_audit
node tools/validate/exercise_shots.cjs --ids barbell-shrug,prone-y-raise --out build/exercise_shots
```

The whole catalog (every muscle and connective structure of both models, about 360 in the athlete and
510 in the anatomical model) goes through the same gate whenever the packs are built. `tools/build_assets.py`
runs the build stages and then every audit, and installs into `Assets/Anatomy` only when all pass
(`Assets/Fallback` is never touched):

```bash
# build (model, skin, annotate) + gate + install; head/body/textures come from the steps above
python3 tools/build_assets.py --python .venv/bin/python --zanatomy za/Z-Anatomy/Startup.blend \
  --head build/head --body build/body --bake build/bake --work build/pipeline
# stages: model, skin, pose (repose.py: the athlete stands relaxed, arms in, palms toward the thighs;
# skin, muscles and bones move together), annotate, textures (harmonize_face.py: the face de-lit and
# matched to the body; skin_maps.py: occlusion, colour variation and roughness from the final geometry),
# audit, install
# the gate alone, on the installed packs (or any folder holding both)
python3 tools/build_assets.py --python .venv/bin/python --audit-only Assets/Anatomy
```

| check | tool | what fails it |
|---|---|---|
| geometry | `audit_catalog.py` + `reference/muscle_attachments.json` | an origin/insertion bone more than 1 cm away; a structure outside its body segment, or grouped / targeted with another segment (a shin muscle with the forearms); id suffix, side and centroid disagreeing; a left/right pair that does not mirror; versus the source atlas: a lost bone contact, a tap territory below 70 % (70–80 % warns), interpenetration beyond the source's; a skin patch in two places |
| priority | `validate_anatomy.py` + `reference/anatomy_spec.json` | the detailed checks above for the most-used muscles |
| app | `tools/validate/app_audit.cjs` (web app, headless) | the selection highlight is not ≥ 90 % the selected mesh; the sheet's name or side is wrong; a tap where it is the nearest structure selects something else; Body mode cannot show it from any side |
| iOS | `swift test` (`AssetValidationTests`) | the BXM and catalog disagree; sides, mirrors, groups, targets; the cutaway planner opens other patches than the web app or none; step-aside crosses sides; the web app's taps, replayed through the iOS picker, select something else |

Deviations the audits accept are listed with their reason in `reference/audit_allowances.json`; anything
worse fails. The web audit writes its taps as rays to `tools/validate/fixtures/tap_rays_<model>.json` for
the Swift replay (`BODYX_ASSETS` / `BODYX_FIXTURES` point the Swift tests at a candidate pack).

Corrections found this way live in the pipeline, not in the labels:
`build_model.py` fixes the source's swapped trapezius part names (`NAME_FIXES`), and the athlete's bulk is
one smooth outward field from the bones for all soft tissue, so muscles thicken without overtaking the
ones over them (`--legacy-bulk` restores the earlier per-muscle swelling). The full-catalog audit found
and the pipeline now fixes: extensor digitorum longus / brevis grouped with the forearms (the foot's
muscle had the forearm extensors' target and skin patch), pubo-analis and the suboccipitals grouped with
the head, and the left iliocostalis colli carrying a central id (side now from geometry:
`iliocostalis_colli_muscle_l`). `make_skin.py` no longer lets the base skin open (it listed structures
under it, so selecting them bared the whole body), keeps each patch's list to its own side, folds
pinhole patches into the base skin and gives the hands and feet patches; `annotate_cover.py` projects
every structure onto the skin so deep ones open the patch over them.

## Licences

- Code: see repository owner.
- Anatomy model, derived textures and muscle definitions: **CC BY-SA 4.0** (see `LICENSE-ANATOMY.md`). The app shows this attribution in About.
