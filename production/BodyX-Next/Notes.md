# BodyX athlete

The Blender master contains 73 visible athlete objects with packed textures and 569 editable interior structures in the hidden **Internal anatomy** collection. The **head** object has vertex groups for face, eyelid margins, scalp and strands. The GLB contains the 73 exterior objects and embedded materials. The BodyX folder is a complete runtime asset pack. Its BXM includes the interiors for selection, cutaways and exercise highlighting. The separate micro-height master is in textures/.

The face uses the Lee Perry-Smith head scan, with reconstructed open eyes and eyelids, a fitted neck, a 4096-pixel photographic base-color map, 2048-pixel tangent normals and roughness, an occlusion map, and a separate 4096-pixel micro-height master. The curl groom combines tapered geometry with a textured scalp. The body retains its fitted atlas surface with revised pectoral and abdominal volume, shoulder and arm transitions, wrists, ankles, and nail-bed color and roughness.

Compared with a photographic portrait and athlete reference, the remaining differences are most apparent in the fixed gaze, the relatively uniform curl pattern near the crown, and the relaxed spread of the fingers. At close range the web viewer resolves fewer fine fibres than the studio render. The polished studio views, GLB re-import and web screenshots are included at their original resolutions.

The installed web viewer loaded the default athlete and the fallback independently. The model has 353,544 visible exterior triangles, compared with 426,639 on the previous athlete. The Swift suite passed all 21 tests, including 198 athlete selection rays. Body, Anatomy, local biceps cutaways and the barbell shrug were exercised in Chromium with software WebGL. Physical-device frame rate and native iOS appearance still require device measurement.

The scan's CC BY 3.0 copyright license permits commercial adaptation with credit. The combined character is distributed under CC BY-SA 4.0. The included source notices cover copyright licensing. A separate likeness release was not located. The original Infinite-Realities download page at www.ir-ltd.net/infinite-3d-head-scan-released/ was inaccessible here. The geometry, maps and notices were available through the three.js and BabylonJS mirrors linked in LICENSE-ANATOMY.md.

Visual references, consulted without redistribution: [photographic portrait](https://github.com/ageitgey/face_recognition/blob/master/examples/lin-manuel-miranda.png) and [athlete in motion](https://github.com/opencv/opencv/blob/4.x/samples/data/messi5.jpg).
