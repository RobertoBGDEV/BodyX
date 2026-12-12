# Anatomy model licence and attribution

The files in `Assets/Anatomy/` (`body.bxm`, `body_athlete.bxm`, `catalog.json`, `catalog_athlete.json`, `fibre_albedo.png`, `fibre_normal.png`) and the studio renders in `Assets/Hero/` (frames, muscle-ID maps, `hero_regions.json`) are a derivative work. They are distributed under the **Creative Commons Attribution-ShareAlike 4.0 International** licence (https://creativecommons.org/licenses/by-sa/4.0/).

They are derived from:

- **"Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0"**, https://github.com/Z-Anatomy/Models-of-human-anatomy
- **"BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan"**, https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
- Muscle definitions in `catalog.json`: **Wikipedia, CC-BY-SA 3.0**, adapted via Z-Anatomy.

The fallback head and the athlete body are built from the **MakeHuman** base mesh and macro targets (CC0 1.0, https://github.com/makehumancommunity/makehuman). It is credited here as a courtesy.

The fine skin detail in the body and original fallback textures (`face_albedo.jpg`, `face_normal.png`, `face_roughness.jpg`, `skin_albedo.jpg`, `skin_normal.png`, `skin_roughness.jpg`: pores, fine lines and gloss variation) is derived from the head textures of **Microsoft Rocketbox** avatar `Male_Adult_13` (https://github.com/microsoft/Microsoft-Rocketbox), used under the MIT licence:

> MIT License
>
> Copyright (c) 2020 Microsoft
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

Only the detail's fine scale is used (`tools/render/skin_detail.py`); the source textures themselves are not redistributed. The iris and sclera texture adapts MakeHuman eye imagery (CC0).

The processing (selection, smoothing, decimation, layer analysis, fibre parameterisation, binary packing) is done by `tools/anatomy-pipeline/build_model.py`. Under ShareAlike, anyone redistributing these files or their derivatives must keep this attribution and use the same licence.

The app's source code is a separate work and is not covered by this file.

## Scan-based athlete

The active athlete uses **Infinite, 3D Head Scan by Lee Perry-Smith**, based on work at Triplegangers, under Creative Commons Attribution 3.0 Unported. This license permits adaptation and commercial redistribution with attribution. BodyX fitted and trimmed the scan, opened the eyelids, reconstructed the eyes, adapted the reflectance and detail maps, and created the scalp and fibre groom. These changes carry no endorsement by the scan subject or creators. [License](https://creativecommons.org/licenses/by/3.0/) · [Geometry, normal, specular and displacement source and original notice](https://github.com/mrdoob/three.js/tree/r180/examples/models/gltf/LeePerrySmith) · [Native 4096-pixel diffuse and accompanying notice, distributed by Morgan McGuire and Guedis Cardenas](https://github.com/BabylonJS/Assets/tree/master/meshes/Lee-Perry-Smith-Head).

The combined BodyX character is distributed under CC BY-SA 4.0 with the above source attributions. The previous athlete pack is preserved under `Assets/Fallback/Athlete-Previous`.

## Refined athlete

This version also uses high-frequency skin detail from the credited Infinite-Realities scan on the body. BodyX reworked the gaze, eyelids, corneal surfaces, curl groom, athletic surface and cutaway edges. The preceding scan-based pack is retained in `Assets/Fallback/Athlete-Scan`.

Commercial distribution of the combined character carries the CC BY-SA 4.0 attribution and ShareAlike obligations above. Retain the Microsoft MIT notice for the included body detail and the CC BY 3.0 scan credit and modification notice. The scan notices establish copyright permission. No separate release for commercial use of the subject’s likeness was found. Publicity and endorsement rights remain unresolved. The photographic and MetaHuman examples were visual references only.

## Obsidian sculpture

BodyX reshaped the registered athlete, adapted the credited scan into a monochrome portrait, sculpted a new solid hairstyle and projected the underlying atlas muscle bellies onto the surface to form the anatomical inlays. The Obsidian pack, editable master and GLB are distributed under CC BY-SA 4.0 with the source credits above. The photographic maps belong to the earlier athletes. The scan copyright licence and the unresolved separate likeness permission remain applicable to the adapted portrait.

## Obsidian V2 athletic sculpture

BodyX reconstructed the external body over the registered anatomical atlas, transferred cutaway ownership and muscle IDs, and adapted the proportions and surfaces of the Lansdowne Heracles cast. The editable master, combined mesh pack and GLB are distributed under CC BY-SA 4.0 with the notices above.

The head studies adapt three 3D scans from Statens Museum for Kunst, Royal Cast Collection. The distributor identifies Lansdowne Heracles (KAS224), Belvedere Antinous (KAS1161) and Apollo Belvedere (KAS353) individually as Public Domain Mark 1.0. BodyX fitted, trimmed and retopologized the selected Heracles portrait and used the cast as a torso reference. Direct museum catalog confirmation remains outstanding. [Per-object records](https://github.com/joonlab/museum-models/blob/v3/CREDITS.md)

The previous Obsidian sculpture and photographic athlete retain their original attribution and likeness notices. V2 uses a classical cast for the portrait. ANSUR II measurements served as a population comparison for external dimensions. [Gordon et al., 2012 Anthropometric Survey of U.S. Army Personnel](https://github.com/hkair/anthropometric-stats/tree/main/data/ansur)

The BodyX muscle study reshapes the superficial musculature of the V2 athlete. The editable Blender master, runtime mesh and GLB carry the same CC BY-SA 4.0 attribution. OpenStax’s anatomical plates were visual references for the sculpt.
