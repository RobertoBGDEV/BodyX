# Building better 3D assets with AI

BodyX production field guide · 7 December 2026

## 1. Choose a method by the evidence you have

**For Obsidian V2, start with a licensed cast for the major forms, fit it to the existing anatomical atlas, sculpt the transitions, and judge the exported result on a phone.** A cast supplies the brow, jaw, ears, and hair from angles a front photograph cannot constrain. The atlas supplies muscle identity and spatial relationships. Artistic judgment connects the two where an idealized statue and a living body differ.

There is no published head-to-head benchmark for a stylized athlete with 642 selectable structures, dynamic exercise activation and cutaways. This is a production recommendation based on those requirements. A different brief changes the choice.

| Starting point or objective | First method I would use | Main uncertainty to resolve |
|---|---|---|
| Specific physical object, access to all sides | Calibrated multi-view photography, dense reconstruction, editable mesh cleanup | Occlusion, gloss, motion and scale |
| Designed human, exact internal anatomy | Artist-led sculpt over landmarks or a licensed registered base, with scans for selected forms | Tissue depth, attachment points and silhouette |
| One concept painting, many possible designs | Image-to-3D proposals, then select with front, side and back views | The model invents the hidden surfaces and topology |
| Dimensioned manufactured part | Constrained curves, CAD or Blender modifiers and bevels | Dimensions, tolerances and manufacturing edges |
| Repeated detail such as hair clumps or a fabric weave | Artist-authored guide curves or physically scaled procedural patterns | Repetition, silhouette breakup and screen-space aliasing |
| Photographic walk-around of a fixed scene | NeRF or Gaussian splatting for novel views | Editable topology, relighting, selection and mobile integration need additional work |

**Cloud or local?** The assistant can write Blender operations, inspect renders and measure a mesh wherever the same files and tools are available. This cloud is a good place to iterate on the sculpture today. A local GPU workstation helps with an artist holding a stylus, high-resolution look development, or CUDA inference. A physical target phone answers frame-time, thermal and visual questions. Moving the same script between two CPU machines gives no inherent artistic advantage.

**How long?** For one experienced artist or technical artist with the registered BodyX foundation, I would budget **52–120 hands-on hours** for a serious candidate through on-device review. A hero-quality photographic human from zero is a multiweek assignment. Section 7 breaks out the assumptions. The current package and hardware were inspected for this guide. All generated-model speed figures below are publishers' figures.

Method references · [COLMAP capture and reconstruction](https://github.com/colmap/colmap/blob/main/doc/tutorial.rst) · [NeRF](https://github.com/bmild/nerf) · [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting) · [CadQuery](https://github.com/CadQuery/cadquery)

## 2. What a generative model can contribute

**Use a proposal model where several answers could work. Use measurements where only one answer is acceptable.** Hair silhouette can be explored from a concept image. The relation between a deltoid, its pick region and the exposed muscle beneath a cutaway can be checked against BodyX data. A visually plausible unseen side is a design proposal until another view or measurement supports it.

| Tool or workflow | Practical use | Evidence and limits |
|---|---|---|
| TripoSR | Fast single-image blockout for an object or a silhouette study | Authors report under 0.5 s on an A100 and about 6 GB VRAM at default settings. MIT covers code and weights according to the project. Textures can be baked. |
| TRELLIS.2 | Generate textured candidates with base color, roughness, metallic and opacity | Authors report about 3, 17 and 60 s at 512³, 1024³ and 1536³ on H100. Linux and at least 24 GB NVIDIA VRAM are specified. Model and code are MIT. Some rendering dependencies have separate terms. |
| Hunyuan3D 2.1 | Research comparison for splitting shape generation from PBR texture synthesis | Project lists 10 GB VRAM for shape, 21 GB for texture and 29 GB combined. Its community license expressly restricts territory, including use of outputs outside it. Exclude from a general worldwide BodyX pipeline under those terms. |
| ECON and NextFace | Study human-specific priors and inverse rendering | ECON targets clothed people and is licensed for noncommercial scientific research. NextFace documents camera dependence and the ambiguity of estimating face shape, reflectance and light from one view. |
| COLMAP and Meshroom | Reconstruct observed surfaces from overlapping photographs | Strong choice when the subject is accessible and still. Dense reconstruction leaves holes and noise around reflective, smooth or occluded parts. Record camera poses and carry a real-world scale reference through export. |
| Blender, NumPy/SciPy and a registered atlas | Fit a sculpt, preserve source correspondence, author curves, bake and export | Runs on this CPU installation. Stable IDs, named landmarks and reproducible camera settings make shape edits and regressions observable. |

I would only spend GPU time on a generative trial if it answers a concrete question, such as whether it yields a more convincing ear and hair silhouette within the same cleanup budget. To compare alternatives fairly, give them the same reference, display framing and artist time. Record the model revision, seed, hardware, inference time, cleanup time and rejection rate. Compare the **cost per accepted, editable asset**. Use several fixed seeds and include every attempt in the time budget. Selecting the best of many seeds without counting the failures favors the generator.

For texture generation, PhotoMat is a useful example of learning a material prior from single-flash photographs. Treat inferred maps as candidate reflectance and test them under lights excluded from fitting. Training a new 3D generator from scratch would require a rights-cleared corpus, view sampling, optimization compute and independent evaluation. Building a single asset does not require that investment.

Sources · [PhotoMat, SIGGRAPH 2023](https://github.com/xilongzhou/PhotoMat) · [TripoSR](https://github.com/VAST-AI-Research/TripoSR) · [TRELLIS.2 requirements, timings and licensing](https://github.com/microsoft/TRELLIS.2) · [Hunyuan3D 2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) · [Tencent license §§2–5](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE) · [ECON](https://github.com/YuliangXiu/ECON) · [NextFace](https://github.com/abdallahdib/NextFace) · [Meshroom](https://github.com/alicevision/Meshroom)

## 3. Runbook for building an editable model from zero

1. **Define its job.** Set units, nearest camera distance, target poses, light environments, silhouette views and required interactions. For BodyX, reserve the live catalog, fallback and three representative exercise activations before making a candidate.
2. **Assemble references by question.** Use front, side and rear references in comparable poses. Choose a cast for the planes of the face, an anatomy resource for muscle attachments and athlete photographs for the softening effect of tissue over muscle. Record source, scale, pose and permitted uses. Keep an unused angle for evaluation. A photo taken close with a wide lens is an unreliable reference for nose-to-ear depth.
3. **Block out at real scale.** Start from a primitive or a simple connected cage. Establish pelvis, rib cage, head, limb axes and joint centers before refining an abdominal segment. Check shoulder-to-pelvis width, depth of rib cage, jaw angle and tilt of the head in orthographic and perspective views. For a scan, align landmarks, scale and orientation first.
4. **Sculpt primary and secondary forms.** In Blender, use low subdivision for profile and silhouette, a higher level for transitions, and save fine detail for the end. On the athlete, follow the pectoral fan toward the humerus, wrap the three deltoid heads over the shoulder, carry the forearm taper through the wrist, and distinguish the calf heads from the Achilles tendon. Let the rib cage, fat, skin and fascia soften internal boundaries. Use asymmetry where the pose or reference supports it.
5. **Build production topology.** Keep the dense sculpt as the master. Build a lighter mesh with loops around eyelids, lips, shoulders, finger joints and cutaway boundaries. Reproject to the sculpt and inspect thin surfaces from both sides. Triangulate consistently for baking and export. Test a representative pose or cut before detailing further.
6. **Transfer meaning and surface detail.** Register with landmarks, then a constrained smooth local deformation. Use named side and region constraints when transferring IDs. Nearest-surface matching alone can jump from an arm to the chest or between fingers. Inspect signed clearance where surfaces have reliable orientation, cross-sections at joints, and the cutaway rim at the shoulder. Preserve UV islands, vertex attributes and tangents used by the runtime.
7. **Finish and deliver.** Unwrap with intentional seams and sufficient bake margins. Bake multires detail to the production mesh, author materials, generate lower-detail variants as needed, then test in the actual display pipeline. For BodyX, build the editable master, portable exterior GLB, and live BXM/catalog from corresponding IDs. An exercise activation and a skin cutaway are part of the deliverable.

For an original design without a scan, steps 2–4 carry most of the artistic work. With a good scan, more time shifts to fitting, repairing occlusions, retopology and relighting. In either route, change the geometry whenever the defect alters the outer contour.

Guides · [Blender multiresolution](https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/multiresolution.html) · [Blender retopology](https://docs.blender.org/manual/en/latest/modeling/meshes/retopology.html) · [Open3D registration example](https://github.com/isl-org/Open3D/blob/main/examples/python/pipelines/colored_icp_registration.py) · [Khronos real-time asset creation guidelines](https://github.com/KhronosGroup/3DC-Asset-Creation/blob/main/asset-creation-guidelines/RealtimeAssetCreationGuidelines.md)

## 4. Runbook for capturing believable real-life materials

**Capture.** For a real surface, photograph a physical color and scale reference, use RAW if available, lock exposure and white balance, and avoid clipping dark or glossy regions. For shape, move the camera with high overlap and consistent light. COLMAP recommends that each feature be visible in at least three images. Reserve a separate camera angle and light direction for review. A living face moves between sequential shots. Synchronized capture reduces expression and eyelid drift.

**Separate what the material does from the light that was present.** For a flat swatch, keep the camera fixed and move a light through known directions to recover surface normals from shading. Where practical, compare cross- and parallel-polarized exposures under matched conditions to help separate diffuse color and surface reflection. Use a chart, exposure compensation and multiple angles. Roughness controls the spread of reflections and deserves an angular observation of its own. A single intensity or polarization difference does not uniquely determine it. A self-captured swatch or a documented CC0 material is a stronger starting point than generating unrelated maps independently.

**Build the maps.** Keep base color free of directional shadows and specular highlights. Use a tangent-space normal map for small-scale orientation, roughness for highlight width, and height or geometry for details that cast meaningful shadows or change the silhouette. Keep occlusion separate. In glTF, base color uses sRGB. Normal, roughness, metallic and occlusion data are linear. A shared packed texture can use red for occlusion, green for roughness and blue for metallic. Check tangent handedness, green-channel orientation, seam padding, tiling frequency and mipmaps after export.

**Skin and stone have different requirements.** Photographic skin needs regional pigmentation, pore directions and roughness variation, moist eye margins and controlled light transport through tissue. Evaluate any mobile diffuse-wrap or thickness approximation at the ear and nose with backlighting, and compare the added cost and error. For Obsidian, use the appearance of dark, satin-finished stone at the reference scale. Set metallic near zero, allow broad reflections to travel over real form, and review microtexture at the intended phone zoom. Use a raking light to expose uneven surface normals.

![Two surface explanations under opposite light directions.](images/relighting-study.png)

**Measured example.** Both rows reproduce the same synthetic capture. The top uses a ridged normal field. The bottom assigns the shading to base color on a flat surface. With the light reversed, the flat model's mean absolute linear RGB error rises from effectively zero to **0.0681** on a 0–1 scale. The pigment cannot move its painted shadow. This diffuse-only demonstration isolates one ambiguity. Real skin adds specularity and subsurface transport.

For mobile, start from the closest supported zoom. A single 4096² RGBA8 map occupies 64 MiB before mipmaps, about 85.3 MiB with a full chain. Download size alone understates GPU memory. Evaluate a lower resolution or supported KTX2/Basis texture path, then inspect fine normals and seams on the device.

References · [FacePSNet facial detail recovery](https://github.com/Juyong/FacePSNet) · [Filament material model](https://github.com/google/filament/blob/main/docs/Filament.md.html) · [glTF 2.0 material and texture definitions](https://github.com/KhronosGroup/glTF/blob/main/specification/2.0/Specification.adoc) · [Measured BRDF evaluation](https://github.com/rgl-epfl/brdf-loader) · [Poly Haven asset terms](https://github.com/Poly-Haven/polyhaven.com/blob/master/public/locales/en/license.json)

## 5. How I would direct an AI-assisted sculpting session

**Give the agent an observable defect, editing authority, fixed evidence and a stopping condition.** A request to “make the face premium” leaves too many variables free. An instruction to preserve eye spacing, correct the profile of the chin against a side reference, and return the same three clay views makes the result inspectable. A script is especially good at repeating the same cameras, reporting surface distances, projecting an artist-selected curve or rebuilding an export with preserved IDs.

| What goes wrong | Diagnostic | Edit I would try first |
|---|---|---|
| Attractive front, weak jaw in profile | Compare side and low three-quarter landmarks with fixed focal length | Move chin projection and mandibular angle at a low subdivision level. Check posterior jaw and ear placement together. |
| Inflated chest or shoulder | Clay render, contours off, broad light, then raking light | Rebuild insertion, plane change and neighboring volume. Check a cross-section against clavicle, rib cage and deltoid. |
| Hair reads as a cap | Examine crown, temple and nape silhouettes from several angles | Separate a few large directional masses. Carve secondary locks with tapered ends and vary the hairline. |
| Markings look like cracks | Inspect the semantic region overlay and the model in motion at phone size | Choose major anatomical interfaces, smooth a surface-conforming path, taper selected ends and compare line coverage at several zooms. |
| Attractive texture in one view, waxy or painted in another | Rotate the key light while camera and tone mapping stay fixed | Remove baked lighting, calibrate roughness and check the normal bake before adjusting skin scattering. |
| Blender looks right, phone looks wrong | Compare exported mesh in a standard glTF viewer and the BodyX runtime | Inspect color space, tangent basis, units, material support, exposure, mipmaps, cutaway shader and region interpolation. |

**One iteration.** Save a candidate. Write down one defect and a prediction. Apply the smallest edit that could test it at the right scale. Render the same front, oblique and held-out view under the same exposure. Inspect a crop and the whole figure, then keep or revert the edit. If two passes fail for the same reason, change representation or reference. For example, switch from painted pec shading to a geometric edit.

**Reusable brief.** “The outer shoulder looks spherical in the front three-quarter view. Change the deltoid surface over the existing atlas. Preserve joint center and selection ID. Return the same two clay views and a shoulder cutaway. Keep the change only if the insertion reads in profile and the correct muscle is still selected.”

**One decision record.** Save the before and after, camera/light preset, changed parameter or sculpt region, result on the target device, and one sentence about when to reuse the technique. Only promote a rule to the next project after it also works on a different asset or lighting setup. This develops project memory through reviewable artifacts. It does not retrain model weights.

Research precedent · [BlenderGym editing and evaluation harness](https://github.com/richard-guyunqi/BlenderGym-Open) · [3DGen-Bench pairwise preference methodology](https://github.com/3DTopia/3DGen-Bench) · [Khronos glTF Sample Viewer](https://github.com/KhronosGroup/glTF-Sample-Viewer)

## 6. Benchmark the claim you actually want to make

| Question | Benchmark or measurement | Interpretation |
|---|---|---|
| Does this reconstruction match a known face? | NoW uses aligned scan-to-mesh distances. On an owned scan, report median and 95th-percentile regional errors in millimeters and a distance heat map. | Landmark alignment removes coordinate mismatch. Also report fixed-scale error when physical fit matters. A small average can hide a bad eyelid or ear. |
| Does the surface contain the observed shape? | Sample both meshes by area. Report bidirectional distance or precision/recall F-score at a declared physical tolerance, following Tanks and Temples. | Direction matters. Missing fingers and extra surfaces fail in different ways. Use the same samples, units and alignment for every method. |
| Does it resemble held-out photographs? | Compare camera-matched silhouettes and landmarks, then SSIM or LPIPS on masked, exposure-matched held-out renders. | Perceptual agreement combines geometry, lighting and material. Supplement it with normal, depth and relighting views. Scores between unmatched artist references have little meaning. |
| Which design do people prefer? | Blind, randomized A/B turntables with identical camera, material and lighting. Borrow the comparison design from 3DGen-Bench. | Ask separately about face, physique and contour readability. Record disagreement. A preference for a stylized jaw can coexist with greater scan distance. |
| Is it usable in BodyX? | Round-trip asset, compare IDs and cutaway regions, replay front/back taps, test exercises, and instrument a physical phone. | A valid GLB passes syntax and schema checks. Functional parity and phone performance require their own evidence. |

**BodyX acceptance shots.** Save clay front, profile, back and three-quarter views with contours disabled. Repeat the three-quarter under a side light. Capture the final mobile and desktop viewer, the neck and shoulder at close zoom, and bench press, lat pulldown and leg extension. Confirm the expected primary, secondary and stabilizer roles against the exercise data. Test left/right picks with adjacent body parts in view, then reveal the corresponding underlying structures.

**Performance protocol.** Specify the phone model, OS, renderer, internal render resolution and display refresh rate. Measure cold load, warm orbit, exercise switching and repeated cutaway changes. Record p50 and p95 frame time, peak memory, visible triangles, draw calls, texture memory and thermal state over a sustained run. For an agreed 60 Hz target there are 16.7 ms per frame, or 33.3 ms at 30 Hz. A desktop browser emulating a phone viewport answers layout questions. It cannot measure the phone's GPU or thermals.

**Current scale.** The active BXM contains 642 IDs and 789,674 triangles across all meshes. Its 73 exterior meshes account for 272,731 triangles. The three existing V2 head studies alone have about 327k–469k triangles apiece. Keep the study meshes as editable sources and derive a runtime version. Select the lightest version whose silhouette, eyelids, hair edges and ID boundaries remain stable at the maximum supported zoom. These counts are file inventory, not a measurement of triangles drawn per frame.

Sources · [NoW evaluation procedure](https://github.com/soubhiksanyal/now_evaluation) · [Tanks and Temples evaluation code](https://github.com/isl-org/TanksAndTemples/blob/master/python_toolbox/evaluation/evaluation.py) · [LPIPS](https://github.com/richzhang/PerceptualSimilarity) · [glTF Validator](https://github.com/KhronosGroup/glTF-Validator)

## 7. Hardware, time and cost

**This cloud today.** The task has a four-core CPU-time quota, 32 GiB cgroup memory limit and about 48 GiB free on the workspace filesystem at inspection. Blender 4.3.2 and the separate BodyX Python environment are available. No NVIDIA or DRI graphics device was exposed. The previous six 536 × 620 head studies, using Cycles at 18 samples and four threads, logged **3.36–4.56 seconds per frame** in Blender. Those are render times for that scene and exclude scene construction, modeling and review.

| Where | What I would do there | Decision rule |
|---|---|---|
| Existing CPU cloud | Reference preparation, scripted Blender edits, mesh registration, low-sample clay renders, baking small studies, exports and repeatable viewer captures | Keep it while turnaround is fast enough to see and correct each edit. |
| Local GPU workstation | Interactive multires sculpting with a tablet, high-resolution material work, frequent lighting changes, supported local inference | Choose it if available and responsive. CUDA-only projects depend on a supported NVIDIA card and VRAM. A Mac with Metal can be excellent for Blender or iOS work while having different inference compatibility. |
| Dedicated GPU cloud | A bounded generation comparison, demanding bakes or final path tracing | Estimate total wall time including transfers, setup, asset rights checks and cleanup. Use approved compute only. |
| Physical target iPhone | RealityKit material parity, touch selection, frame pacing, memory pressure and sustained thermals | Required for a device performance claim. The web renderer and iOS renderer can differ with identical geometry. |

**Planning estimate for BodyX.** One experienced generalist, existing registered interiors, licensed candidate sources, static exterior, one mobile target and two focused art reviews. These ranges are hands-on estimates, separate from machine runtime.

| Work | Person-hours |
|---|---:|
| Reference, attribution, landmarks and capture setup | 4–8 |
| Candidate evaluation, selected head, hair and neck | 8–20 |
| Torso and limbs, anatomical registration and silhouette review | 16–36 |
| Runtime topology, UVs, contours and shading | 12–28 |
| Integration, real-device review and corrective pass | 12–28 |
| **Total** | **52–120** |

For scope comparison, budget roughly half a day to two days for a simple textured static prop and **4–12+ person-weeks** for a new realistic full-body hero with bespoke head, skin, hair and mobile optimization. These are starting estimates for one experienced generalist, excluding a facial animation rig, bespoke capture hardware, legal clearance delays and prolonged stakeholder review. Calibrate them with one representative head or torso slice. Compute cost on a rented machine would be hourly rate × billable hours plus storage and transfers. A generated candidate that needs two days of repair can cost more than an hour of precise sculpting. No rental or paid inference was used for this research.

## 8. A learning structure I can reuse

I would learn the workflow through six small studies. Each has an input, skill, result and test that could expose a failure. Keep only the best and failed example for each study, alongside the source and a short correction. An artist and a vision-language assistant can use the same sequence and compare both results.

| Study | Skill and tools | Evidence of mastery |
|---|---|---|
| 1. One object from primitives | Block out a common object with Blender transforms, bevels and real dimensions. Match silhouette and camera. | A withheld side view reads correctly before texture. Dimensions survive GLB reimport. |
| 2. One material swatch | Photograph a licensed or owned sample under multiple lights. Separate color, normals and roughness with Blender, a RAW tool and an image editor. | A light direction excluded from authoring reproduces the position and width of the highlight and the direction of relief. |
| 3. One head, several geometries | Compare independently shaped candidates, register a few stable landmarks and sculpt eyelids, cheek plane and jaw. | Compare profile, rear hairline and three-quarter in clay at fixed framing. The selected candidate has a documented reason and a known weak angle. |
| 4. One shoulder and upper arm | Use the atlas, Blender multires and cross-sections. Rebuild tissue transitions over real muscle. | The shoulder reads with lines off. Cut away the exterior and inspect the inner structure and seam on both sides. |
| 5. One shippable asset | Retopologize and bake. Use the existing BXM exporter, Blender glTF I/O, meshoptimizer or glTF Transform only as needed. | The actual viewer and an exported reference view agree at close zoom. Tangents, region IDs and picking survive optimization. |
| 6. One controlled method comparison | Same brief and time allowance for a manual blockout, fitted scan or generated proposal as applicable. Track cleanup and run the section 6 tests. | Record which route won which criterion and the conditions for changing that choice. A win on an object study does not establish a win on a human. |

**First BodyX exercise after research.** Use the three existing cast head studies. Render the missing side and rear views at the same scale, check the neck join and eyelid silhouette, then try an efficient runtime mesh on the leading candidate. Review it together with one unlined shoulder and an underlying muscle selection in the actual viewer before investing in full-body detail. This is a proposed next modeling milestone.

**Where to learn each craft.** The Blender manual explains multires and retopology. COLMAP teaches capture coverage. The Disney BRDF notes and Filament explain how highlights encode material properties. Digital Emily is useful for studying real facial reflectance and eyes in controlled lighting. The Royal Cast Collection examples are useful for classical facial planes and sculpted hair. The Khronos guidelines cover authoring for reliable exchange. The project’s picking and cutaway tests connect an external form to an actual BodyX action.

Reading shelf · [Blender manual mirror, topology](https://github.com/hoangduytran/blender-manual-mirror/blob/main/manual/modeling/meshes/retopology.rst) · [Disney BRDF research viewer](https://github.com/wdas/brdf) · [Digital Emily project and renderer studies](https://github.com/hpd/DigitalEmily) · [SMK casts, per-object credits](https://github.com/joonlab/museum-models/blob/v3/CREDITS.md) · [glTF Transform](https://github.com/donmccurdy/glTF-Transform) · [meshoptimizer](https://github.com/zeux/meshoptimizer)

## 9. Source rights and limits of the research

**Keep a rights record per artifact.** Record the author, object or model revision, source URL, license text, required attribution, permitted commercial uses and modifications. Track code, weights, input images, scans, generated output, dependencies and likeness separately. A reference that may be viewed for study can still be unsuitable for copying into a shipped texture. Publication of a research dataset or a downloadable model does not itself establish commercial clearance.

| Resource | Decision for BodyX |
|---|---|
| Z-Anatomy and BodyParts3D | Preserve project attribution and the combined character's CC BY-SA 4.0 distribution obligations. BodyX also identifies the underlying BodyParts3D license as CC BY-SA 2.1 Japan. |
| Three SMK cast candidates | The distributor marks Lansdowne Heracles KAS224, Belvedere Antinous KAS1161 and Apollo Belvedere KAS353 with Public Domain Mark 1.0. This is a rights designation. Retain identifiers and provenance. Direct confirmation from the museum catalog remains outstanding. |
| Previous human assets | The BodyX notice lists MakeHuman, Rocketbox and the Lee Perry-Smith scan with distinct terms. Keep applicable notices with derivatives and fallbacks. BodyX records no separate commercial likeness release for the scan. Reassess if any identifiable scan-derived portrait is retained. |
| PBR samples and HDRIs | Poly Haven publishes its asset CC0 policy. Keep a specific asset record. Digital Emily and measured BRDF examples in this guide are study references. None were incorporated. |
| AI tools and comparison data | TripoSR and TRELLIS.2 state MIT terms for their code and weights. Audit dependencies and the source image separately. ECON and the original INRIA Gaussian Splatting implementation carry research-use restrictions. Tencent 2.1's license restricts territory. These are version-specific findings. |

**What was verified.** I consulted author repositories and technical documents for generation, reconstruction, inverse rendering, PBR, benchmarking and asset exchange. I read the active BodyX mesh header, existing candidate triangle counts, render logs and local runtime limits. I ran a reproducible synthetic relighting test. This guide contains no newly trained model, competitive inference trial or physical-device performance measurement. The hardware recommendation assumes no information about the user's local machine.

**Source access.** Direct access to the Blender manual, USC face-scanning page and Poly Haven license site returned HTTP 403 from this environment. I used the manual mirror, the renderer-study repository linking to USC, and Poly Haven's own website source. The SMK catalog limitation is material to the release decision. The published per-scan record is available and individually identifies all three objects.

Rights and interoperability · [Z-Anatomy upstream terms](https://github.com/Z-Anatomy/Models-of-human-anatomy/blob/master/License.txt) · [SMK distributor record](https://github.com/joonlab/museum-models/blob/v3/CREDITS.md) · [Poly Haven website license source](https://github.com/Poly-Haven/polyhaven.com/blob/master/public/locales/en/license.json) · [INRIA software license](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/LICENSE.md) · [Blender glTF I/O](https://github.com/KhronosGroup/glTF-Blender-IO) · [KTX2 texture extension](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Khronos/KHR_texture_basisu)

BodyX project records · `LICENSE-ANATOMY.md` · `Assets/Obsidian/body_obsidian.bxm` · `tools/obsidian/studio.py` · `tools/obsidian/v2/casts.py`. The active pack and study renders predate this guide.
