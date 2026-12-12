# BodyX Obsidian V2

The editable Blender master includes the registered atlas, the 73-piece runtime exterior and an uninterrupted body surface in the **Sculpt master · isolate to edit** collection. Hide the runtime surface collection when editing the continuous sculpt. The GLB contains the exterior and an embedded contour texture. Live selection, cutaways and exercise roles use the BXM, catalog and BodyX viewer included under `runtime/` in the archive. Serve the runtime folder with a static HTTP server and open `/web/`. The studio control opens the V1 fallback.

## Sculpture and benchmark

The new surface follows cross-sections through the skeleton and named muscle meshes. A registered Heracles cast supplied reference planes for the torso. The fascia layer bridges muscle bellies into a continuous surface. The pectoral fan, rectus and oblique transitions, upper arms, posterior thigh, quadriceps and calf contours received local geometric shaping. A new triangulation carries 71 peelable skin regions. Interpolated semantic boundaries are cut into the mesh for continuous inlays. Exercise color comes from a live lookup into existing muscle IDs.

The three cast heads were fitted to the same landmarks and photographed with identical lighting. Heracles was selected for the short carved hair, defined cheek and mandibular planes, and neutral profile. Antinous gives a heavier lower face. Apollo gives a longer silhouette and more elaborate hair. The comparison board uses neutral clay and the same four studio cameras for V1 and V2.

| Model measurement | V1 | V2 | Height-matched ANSUR II male 10th–90th percentile |
|---|---:|---:|---:|
| Deltoid breadth | 57.7 cm | 54.0 cm | 47.3–55.2 cm |
| Waist breadth | 26.1 cm | 31.7 cm | 28.4–37.0 cm |
| Shoulder / waist breadth | 2.21 | 1.71 | 1.44–1.72 |
| Chest depth | 34.0 cm | 28.7 cm | 22.1–28.8 cm |

V2 spans 176.7 cm from sole to crown including sculpted hair. The comparison uses 1,778 male survey records within 4 cm of that span. The model measurements use outer deltoid width and horizontal torso sections at 1.055 m and 1.296 m in model space. The survey measures living military personnel with a defined protocol. These geometry proxies describe proportions and do not establish athletic performance, clinical accuracy or a likeness to a particular athlete. [ANSUR II data and measurement manuals](https://github.com/hkair/anthropometric-stats/tree/main/data/ansur)

## Integration and limits

The active pack retains 642 IDs, including all 321 muscle structures. All 569 interior meshes retain their original connectivity and UVs. Requantizing positions changed an interior vertex by at most 0.006 mm. The external asset has 259,765 triangles, down from 272,731 in V1. The optimized GLB was imported back into Blender with all 73 exterior IDs. The project’s 21 core tests passed, including 198 athlete and 267 anatomy tap replays.

Of 38,092 sampled interior vertices, two right cervical points gave ambiguous nearest-normal signs. Six independent ray directions classified each point inside. The check samples the neutral pose. The manual cutaway views and exercise captures are from the web viewer. Mobile images use a 390 × 844 browser viewport. Native iPhone frame time, thermal behavior, and deformation under load remain unmeasured. Fingers and toes are the least detailed parts of the exterior at close zoom.

The combined sculpture is CC BY-SA 4.0. The credits identify the upstream atlas, SMK casts, earlier assets and applicable fallback likeness notices. See the accompanying license and cast records.
