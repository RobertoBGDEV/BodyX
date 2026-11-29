# Studio sculpture: how BodyX draws the body

BodyX is a gym app. Users tap a muscle and see how to train it. They don't need 786 anatomical structures, the skeleton or deep layers on the home screen. What matters is a body that looks as good as the reference boards (Military Press, character sheets), and taps that always land on the right muscle.

So the home screen no longer draws the body live. **It shows pre-rendered studio images of one 3D model, with an invisible muscle map under every image.**

```
             one 3D source of truth (the sculpture)
                          │
     ┌────────────────────┼─────────────────────────┐
     ▼                    ▼                         ▼
 beauty pass          ID pass                  3D pack (BXM)
 (Cycles, studio      (flat colour per         interactive anatomy:
 light, fibres)       training target)         layers, bones, AR
     │                    │
     └──── 36 frames ─────┘   →  app home: drag to spin, tap → ID pixel → target,
                                 highlights and heat maps tinted per pixel
```

## Why

- **Looks:** offline path tracing gives the soft studio light, shadows and ambient occlusion of the reference boards. A phone can't do that in real time.
- **Exact taps:** the ID map comes from the same geometry and camera as the image, so taps and highlights always match what's on screen. AI-painted images can't promise that: muscle edges and identity drift between angles.
- **Gym-level targets:** the 43 training targets in `Content/content.json` are the tappable units. Of these, 35 are visible from outside. A tap on any forearm muscle means "forearm flexors" or "forearm extensors", not one of 56 structures.
- **Cheap on the phone:** about 2.5–4 MB of images. Spinning means switching images, with no 3D engine running and no battery drain.
- **3D stays for depth:** "Anatomy in 3D" opens the RealityKit model, with layers, the skeleton and AR.

## Pipeline

| Step | Tool | Output |
|---|---|---|
| Anatomy + bulk | `tools/anatomy-pipeline/build_model.py --variant athlete` | `body_athlete.bxm` (muscles with fibre UVs) |
| Head | `tools/anatomy-pipeline/make_head.py` | `head_skin.obj`, `head_eyes.obj` (MakeHuman CC0, curly hair sculpted procedurally) |
| Studio render | `tools/render/render_hero.py` | `beauty/fNNN.png` + `ids/fNNN.png` + `regions.json` |
| Pack | `tools/render/pack_hero.py` | `Assets/Hero/hero_NNN.webp`, `hero_id_NNN.png`, `hero_regions.json` (per target: pixels per frame, best frame, bounding box) |

```bash
.venv/bin/python tools/render/render_hero.py -- --bxm Assets/Anatomy/body_athlete.bxm \
  --catalog Assets/Anatomy/catalog_athlete.json --content Content/content.json \
  --textures Assets/Anatomy --head build/head --out build/hero --frames 36 --size 720x1280 --samples 40
python3 tools/render/pack_hero.py build/hero Assets/Hero
```

Options:
- `--style statue`: the Military Press look, a monochrome sculpture.
- `--style color`: the character-sheet palette.
- `--fit/--tz/--cz`: frame close-ups, for example `--fit 0.4 --tz 1.58 --cz 1.6` for the head.

## Getting to an exact match with the reference character

The references were made with an image generator. Matching them exactly needs the character itself in 3D. Procedural sculpting from a base mesh, which is what this repo does today, gets the style and proportions but not a person's exact face. The production route is:

1. **Generate clean views with the same image tool.** Make a neutral A-pose turnaround of the character (front, side, back; orthographic; even light; 2K or more per view). Make one version as the grey statue and one in skin. Add a head turnaround with front, 3/4 and profile. The "Body Type & Build" panel of the full-body sheet is exactly this kind of view, only too small.
2. **Image-to-3D from multiple views.** Feed those views to a multi-view image-to-3D model:
   - Hunyuan3D-2mv is open source and takes several views. It needs a GPU with about 12–16 GB VRAM.
   - Tripo takes 2–4 ordered views and does well on characters.
   - Rodin is rated highly for geometry.

   Tested comparisons rate Tripo and Hunyuan3D as strong on characters, and recommend treating the result as a base for clean-up rather than a final asset.
3. **Head likeness.** KeenTools FaceBuilder / KeenFace builds a textured head from several photos of a face. Feed it the face-sheet views. FLAME-fitting research (Pixel3DMM and similar) is the open alternative.
4. **Clean up and detail.** Retopologise, sculpt the muscle fibres and separations (ZBrush or Blender), then bake normal and AO maps. This is the standard AI-concept → 3D production workflow; a character artist does it in days with the sheets as the brief.
5. **Plug it in (experimental).** `render_hero.py --hero body.obj` renders any body mesh instead of the built-in statue. It scales the mesh onto the anatomy, and each vertex takes the training target of the nearest muscle surface. ID maps, the app and the web preview stay unchanged.
   - **The mesh must be in the anatomy's pose** (standing, arms down about 15° from the body) **and roughly its build.** A test with the MakeHuman body, which stands in an A-pose with a slimmer build, labels the back and legs well, but the arms and chest come out wrong.
   - **How to get a matching pose:** use the studio renders (`Assets/Hero/hero_000.webp` front, `hero_009` side, `hero_018` back) as the pose and proportion reference when generating the character views in step 1. The image tool then keeps the pose, and image-to-3D returns a mesh that lines up.
   - For an artist-made model, the artist can instead paint the 43 target regions as vertex groups.

## Next steps

- [x] Studio turntable + ID maps, hero screen in the app and web preview.
- [ ] Higher resolution (1440×2560) and 72 frames for the release build.
- [ ] A second turntable with the superficial layer removed, so deep targets (pec minor, rotator cuff, transversus) become tappable.
- [ ] Exercise boards like the Military Press reference: a rigged copy of the sculpture posed at start / mid / lockout, rendered with the same lights and the lab's activation colours.
- [ ] Optional: Gaussian-splat version of the offline render for free rotation at render quality. MetalSplatter renders splats on iOS; per-splat muscle labels would need custom work.

## Sources

- Image-to-3D comparisons: [vitalify.asia, July 2026](https://www.vitalify.asia/en/blog/ai-image-to-3d-generators-comparison), [3daistudio.com](https://www.3daistudio.com/3d-generator-ai-comparison-alternatives-guide/best-image-to-3d-tools-2026), [inker.si](https://inker.si/blog/best-ai-3d-model-generators-2026), [rundiffusion.com](https://learn.rundiffusion.com/ai-3d-model-generators/)
- Hunyuan3D-2 multi-view and VRAM: [ComfyUI docs](https://docs.comfy.org/ko/tutorials/3d/hunyuan3D-2.md), [deployment options](https://deepwiki.com/Tencent/Hunyuan3D-2/8.2-deployment-options), [Hunyuan3D 2.0 paper](https://arxiv.org/html/2501.12202v3)
- Concept → 3D production workflow: [Tripo guide](https://www.tripo3d.ai/blog/2d-concept-art-to-3d-model), [80.lv ZBrush concept-to-sculpt](https://80.lv/articles/how-to-turn-the-2d-concept-of-a-girl-into-a-3d-sculpt-with-zbrush)
- Head from photos: [KeenFace (Digital Production, Oct 2026)](https://digitalproduction.com/2026/10/22/keenface-photos-3d-heads/), [FaceBuilder for Blender](https://keentools.io/products/facebuilder-for-blender), [Pixel3DMM](https://arxiv.org/html/2505.00615v1)
- ID masks from renders: [Blender ID Mask / Cryptomatte](https://docs.blender.org/manual/en/dev/compositing/types/mask/id_mask.html)
- Splats on iOS: [MetalSplatter](https://github.com/scier/MetalSplatter)
- Reference apps: [Muscle & Motion Strength (animated 3D by animators)](https://apps.apple.com/app/id1302056349), [Seebody (real-time 3D)](https://apps.apple.com/app/id1589926535)
