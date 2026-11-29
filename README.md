# BodyX

A sculpted body you can touch. The home screen is a studio sculpture: drag to turn it, tap a muscle and it lights up, the view zooms in, and a glass sheet shows which exercises train it. Behind it sits a full 3D anatomy with layers, the skeleton and AR. Open an exercise for an evidence-graded, phase-by-phase breakdown: scrub the rep and the sculpture re-tints along each muscle's activation curve.

Native iPhone app (SwiftUI + RealityKit), with a web preview of the same sculpture.

| | |
|---|---|
| **Studio view** (home) | A pre-rendered studio turntable of the sculpture (36 angles, Military Press board style) with a pixel-exact muscle map under every frame. Taps, highlights and heat maps are per pixel, at gym level: 35 tappable training targets. See [docs/HERO_PIPELINE.md](docs/HERO_PIPELINE.md). |
| **Models** | Two switchable sculptures: **Sculpted athlete** (default: a realistic head after the character reference sheet: square jaw, deep-set eyes, thick brows, dark voluminous curly hair. It sits on a stronger build with bulked superficial muscles, after the Military Press reference boards) and **Anatomical** (the full écorché: skull, face and eye muscles) |
| **Sculpture** | 786 anatomical structures from real anatomy (Z-Anatomy / BodyParts3D): 464 muscles, tendons and key aponeuroses, 269 bones and the eyes. About 1.23M triangles, with per-muscle fibre direction and a tiling fibre normal map, so striations follow each muscle's real fibres. |
| **Interaction** | Exact triangle picking, a fly-to camera along the tapped surface, layer peeling (superficial → deepest), isolate, skeleton toggle, orbit, pan and pinch |
| **Content** | 43 training targets mapped onto the anatomy, 70 exercises, 7 Exercise Labs (activation curves, phases, modelled share, evidence grade) and 13 cited studies |
| **App** | Atlas · Library · Train (SwiftData log, rest timer, Live Activity) · Progress (weekly volume / recovery painted on the body) · Ask (on-device Apple Intelligence where available) · AR placement · widget |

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
# open http://localhost:8000/web/hero.html   (studio view, like the app's home)
#      http://localhost:8000/web/             (3D athlete)  ·  /web/?model=anatomical  (écorché)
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
python3 -m venv .venv && .venv/bin/pip install bpy numpy pillow
git clone --depth 1 https://github.com/Z-Anatomy/Models-of-human-anatomy za && (cd za && unzip -o Z-Anatomy.zip)
.venv/bin/python tools/anatomy-pipeline/build_model.py -- za/Z-Anatomy/Startup.blend Assets/Anatomy
python3 tools/anatomy-pipeline/make_fibre_textures.py Assets/Anatomy 1024
python3 tools/content/build_content.py Assets/Anatomy/catalog.json

# Sculpted athlete variant (head from the MakeHuman base mesh, CC0)
git clone --filter=blob:none --no-checkout https://github.com/makehumancommunity/makehuman mh && (cd mh && git checkout HEAD -- \
  makehuman/data/3dobjs/base.obj makehuman/data/targets/{macrodetails,head,chin,cheek,nose,eyes,eyebrows,forehead,mouth,neck})
.venv/bin/python tools/anatomy-pipeline/make_head.py -- mh/makehuman/data Assets/Anatomy/body.bxm build/head
.venv/bin/python tools/anatomy-pipeline/build_model.py -- za/Z-Anatomy/Startup.blend build/athlete --variant athlete --head build/head
cp build/athlete/body.bxm Assets/Anatomy/body_athlete.bxm && cp build/athlete/catalog.json Assets/Anatomy/catalog_athlete.json

# Studio view: render the turntable + ID maps, then pack them for the app and the web preview
.venv/bin/python tools/render/render_hero.py -- --bxm Assets/Anatomy/body_athlete.bxm --catalog Assets/Anatomy/catalog_athlete.json \
  --content Content/content.json --textures Assets/Anatomy --head build/head --out build/hero --frames 36 --size 720x1280 --samples 40
python3 tools/render/pack_hero.py build/hero Assets/Hero
```

The pipeline welds and smooths each mesh, peels the body with ray casts to find each structure's layer, decimates to a per-layer budget, and computes a fibre parameterisation per muscle (curved centreline, flat-sheet or fan mode, with direction hints for pecs, lats, traps, deltoid heads, obliques, glutes…). It then writes the compact `BXM1` mesh pack.

## Licences

- Code: see repository owner.
- Anatomy model, derived textures and muscle definitions: **CC BY-SA 4.0** (see `LICENSE-ANATOMY.md`). The app shows this attribution in About.
