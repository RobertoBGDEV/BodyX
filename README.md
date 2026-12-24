# BodyX

An atlas of the body's muscles. A matte black body gives off its own light: tap a muscle to see its fibres, what it does and which exercises train it, or pick an exercise to see the muscles it works, how the joints move and what the studies measured. White marks the muscles that do the work, soft blue the ones that help. The look is called Pearl; see [docs/looks.md](docs/looks.md).

The atlas runs at `web/clay.html` and is the iPhone app's main screen. The earlier Obsidian sculpture is at `web/`, and the scan-based athlete at `web/?look=classic`.

Native iPhone app (SwiftUI + RealityKit), with a web version of the same experience (three.js, phones and desktop).

| | |
|---|---|
| **Atlas** | Three sculpted bodies (muscular man, fit man, fit woman), 185 named muscles, 99 of them deep inside. Pages for muscles, groups, exercises, movement and studies, plus a colour map and the explore view. |
| **Movements** | The body performs all 100 exercises, with the equipment, while its muscles light up with the work. See [docs/movements.md](docs/movements.md). |
| **Obsidian** | The earlier sculpture uses a sculpted athletic shell, swept solid hair and a distance field registered to the underlying muscle bellies. The scan-based and earlier fallback packs remain available. |
| **Muscles** | 319 individual muscles (plus tendons, aponeuroses and bones) with stable ids, names, left/right and layers, from Z-Anatomy / BodyParts3D. Each one carries its fibre direction. |
| **Body · Anatomy · Exercise** | Select the surface, open anatomical layers and cutaways, or inspect exercise activation by role. |
| **Links** | Muscle → its training target → ranked exercises; exercise → its targets → the actual muscles (both sides). 56 training targets, 100 exercises, 212 cited studies. |
| **Phones** | The default sculpture draws 272,731 triangles in 74 calls in the web viewer. A shared activation palette updates all exterior patches. |
| **Explore** | On the clay bodies: walk round the body close up. Only the muscles inside a fixed circle in the middle of the view light up, each in its own colour with its fibres, with a legend, like a colour-coded anatomy chart. See the Explore section of [docs/muscle-rework-plan.md](docs/muscle-rework-plan.md). |
| **Studio view** | A pre-rendered 36-angle turntable of the statue (Military Press board style), with a pixel-exact muscle map under every frame. See [docs/HERO_PIPELINE.md](docs/HERO_PIPELINE.md). |
| **App** | Atlas · Exercises · Ask (on-device Apple Intelligence where available) · AR placement · widget. Workout logging and progress are written but switched off (`AppModel.showsTraining`): for now the app is an atlas. |

<p align="center">
  <img src="docs/images/pearl_muscle.jpg" width="24%" alt="Middle chest: the muscle fills the view with its fibres, above what it does and its exercises">
  <img src="docs/images/pearl_exercise.jpg" width="24%" alt="Barbell bench press: the body lies on the bench and presses, its chest lit">
  <img src="docs/images/pearl_movement.jpg" width="24%" alt="Romanian deadlift: the body moves with a dot you can drag through the rep">
  <img src="docs/images/pearl_map.jpg" width="24%" alt="Map: every muscle in its own colour">
</p>

Earlier looks, still in the repo:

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

Requirements: a Mac with **Xcode 16 or later** (Xcode 26 recommended; Liquid Glass and Apple Intelligence features need the iOS 26 SDK), and an iPhone on **iOS 18+** (every iPhone that runs iOS 17 can).

```bash
brew install xcodegen
xcodegen generate          # creates BodyX.xcodeproj from project.yml
open BodyX.xcodeproj
```

In Xcode, select the **BodyX** target, then **Signing & Capabilities**, and pick your team (repeat for **BodyXWidgets**). Run on a device. The simulator works too, but AR and Live Activities need hardware.

> The project was written without access to a Mac, so it has not been compiled yet. Expect a first build pass to fix small API mismatches. Platform-neutral logic lives in `Packages/BodyXCore` with unit tests (`swift test` in that folder, or ⌘U in Xcode). Without a Mac, `tools/app_check/check.sh` type-checks the app against stand-ins for Apple's frameworks, and `tools/looks/metal_check/draw.py` compiles the body shader and draws the app's models with it. Neither replaces a real build.

## Web preview (any device, including iPhone Safari)

```bash
python3 -m http.server 8000      # from the repo root
# open http://localhost:8000/web/clay.html     (the atlas, in the Pearl look)
#      http://localhost:8000/web/              (Obsidian: Body · Anatomy · Exercise)
#      http://localhost:8000/web/hero.html     (studio view)  ·  /web/?model=anatomical  (full écorché)
```

`node tools/looks/check_viewer.cjs` checks the atlas in a browser, with the server on port 8767. The Obsidian viewer loads `Assets/Obsidian/body_obsidian.bxm`. The previous athlete is available at `/web/?look=classic`, and `/web/?model=anatomical` opens the full atlas.

## Repository map

```
App/                    SwiftUI app (Atlas, Exercises, Compare, Ask, AR, Onboarding; Train and Progress are switched off)
  Sculpture/            RealityKit sculpture: mesh pack → entities, materials, picking, orbit camera
Packages/BodyXCore/     Pure-Swift core: BXM decoder, catalog, content, picking maths, analytics, search (+ tests)
Widgets/                Muscle-of-the-day widget + rest-timer Live Activity
Shared/                 ActivityKit attributes shared by app + widget
Assets/Anatomy/         body.bxm (mesh pack), catalog.json, fibre textures   ← CC BY-SA 4.0 (see LICENSE-ANATOMY.md)
Assets/Motion/          the equipment; each clay body's movements lie next to it (motion_*.bin, skin*.bin)
Assets/Hero/            studio frames (WebP), muscle-ID maps (PNG), hero_regions.json  ← CC BY-SA 4.0
Content/content.json    Targets, exercises, labs, studies                   ← built by tools/content/build_content.py
tools/anatomy-pipeline/ Blender (bpy) pipeline that builds the sculpture from Z-Anatomy
tools/render/           Studio turntable + muscle-ID maps (Cycles), packed into Assets/Hero
tools/content/          Content source + validator
tools/motion/           The skeleton, the 100 movements and the equipment, see docs/movements.md
tools/app_check/        Type-checks the app without Xcode
tools/looks/            Renders the look-lab pictures (web/looks.html), see docs/looks.md
web/                    three.js preview viewer (bxm.js decoder shares the app's format)
docs/PLAN.md            Product plan and research
docs/movements.md       How the body performs the exercises
docs/looks.md           Body looks: the shortlist and which view gets which look
```

## Rebuild the sculpture

The commands below generate the anatomical atlas and the earlier MakeHuman athlete. Use a staging directory for those builds to preserve the fitted scan in the active athlete pack. The scan-based release includes its editable Blender master and packed PBR maps.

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
  --head build/head --body build/body --work build/pipeline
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
