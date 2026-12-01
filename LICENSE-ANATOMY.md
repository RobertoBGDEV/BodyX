# Anatomy model licence and attribution

The files in `Assets/Anatomy/` (`body.bxm`, `body_athlete.bxm`, `catalog.json`, `catalog_athlete.json`, `fibre_albedo.png`, `fibre_normal.png`) and the studio renders in `Assets/Hero/` (frames, muscle-ID maps, `hero_regions.json`) are a derivative work. They are distributed under the **Creative Commons Attribution-ShareAlike 4.0 International** licence (https://creativecommons.org/licenses/by-sa/4.0/).

They are derived from:

- **"Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0"**, https://github.com/Z-Anatomy/Models-of-human-anatomy
- **"BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan"**, https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
- Muscle definitions in `catalog.json`: **Wikipedia, CC-BY-SA 3.0**, adapted via Z-Anatomy.

The sculpted head in `body_athlete.bxm` is built from the **MakeHuman** base mesh and macro targets (CC0 1.0, https://github.com/makehumancommunity/makehuman). It is credited here as a courtesy.

The fine skin detail in the character's textures (`face_albedo.jpg`, `face_normal.png`, `face_roughness.jpg`, `skin_albedo.jpg`, `skin_normal.png`, `skin_roughness.jpg`: pores, fine lines and gloss variation) is derived from the head textures of **Microsoft Rocketbox** avatar `Male_Adult_13` (https://github.com/microsoft/Microsoft-Rocketbox), used under the MIT licence:

> MIT License
>
> Copyright (c) 2020 Microsoft
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

Only the detail's fine scale is used (`tools/render/skin_detail.py`); the source textures themselves are not redistributed. The eye texture is MakeHuman's (CC0).

The processing (selection, smoothing, decimation, layer analysis, fibre parameterisation, binary packing) is done by `tools/anatomy-pipeline/build_model.py`. Under ShareAlike, anyone redistributing these files or their derivatives must keep this attribution and use the same licence.

The app's source code is a separate work and is not covered by this file.
