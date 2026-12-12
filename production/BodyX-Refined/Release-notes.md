# BodyX refined athlete

Open **BodyX-Refined.blend** to edit the character. It contains 73 exterior objects and the 569 structures in the hidden **Internal anatomy** collection. The GLB contains the exterior with embedded PBR maps. The **BodyX** directory contains the app pack, cutaway catalog and runtime textures.

The eyes aim at a common point about 3.2 metres ahead of the athlete. Each has a recessed iris, a separate corneal surface, fitted lid margins and a medial tear duct. The new groom layers curved bundles with tapered individual fibres. The face retains the proportions of the Lee Perry-Smith scan.

The athletic build comes from changes to the mesh over the pectorals, deltoids, arms, obliques, lats, quadriceps and abdomen. The medial torso surface and its normals span the old seam. Scan-derived pigmentation and pore relief extend onto the body. In the web viewer, a wavelength-dependent diffuse-light approximation softens the transition into shadow in a single shading pass. The editable master retains the higher-resolution body roughness map.

The default Body mode draws 358,890 triangles in 104 draws, compared with 353,544 in 102 draws on the previous scan. The viewer images were captured in Chromium using software WebGL. The phone-sized capture demonstrates layout and rendering. Frame rate and native iOS appearance on physical devices remain unmeasured.

The app ships in its registered anatomical pose. In Blender, change the scene custom property **wrist_relax** from 0 to 1 to inspect the alternative. It drives the skin and the affected muscles, tendons and bones together across 140 objects. An early version of the relaxed pose moved seven registered hand-tap locations, which prompted the decision to keep it as an editable study.

The refined pack preserves all 642 semantic IDs and selection mappings. The six trapezius meshes split existing triangles along the muscle–tendon transition. The other 563 interior meshes retain their original geometry and UVs. The superior shoulder cutaway is lined to the underlying anatomy. Its appearance depends on viewing angle and which neighboring patches are open.

At portrait distance the fixed expression, the curl clusters and the approximation of skin scattering still distinguish the athlete from a premium animated digital human. The photographic and MetaHuman images informed the work and were used only for comparison. [Portrait photograph](https://github.com/ageitgey/face_recognition/blob/master/examples/lin-manuel-miranda.png) · [Athlete photograph](https://github.com/opencv/opencv/blob/4.x/samples/data/messi5.jpg) · [Epic Games MetaHuman example](https://github.com/EpicGames/MetaHuman-DNA-Calibration/blob/main/docs/img/metahuman_010.png)

The combined character is distributed under CC BY-SA 4.0. Preserve the source credits, modification notices and license when redistributing it. The scan carries CC BY 3.0 copyright permission for commercial adaptation. The included notices contain no separate commercial likeness release. The Microsoft-derived detail retains its MIT notice. Complete terms and provenance are in **LICENSE-ANATOMY.md** and **Credits**.
