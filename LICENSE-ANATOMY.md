# Anatomy model licence and attribution

The files in `Assets/Anatomy/` (`body.bxm`, `body_athlete.bxm`, `catalog.json`, `catalog_athlete.json`, `fibre_albedo.png`, `fibre_normal.png`) and the studio renders in `Assets/Hero/` (frames, muscle-ID maps, `hero_regions.json`) are a derivative work. They are distributed under the **Creative Commons Attribution-ShareAlike 4.0 International** licence (https://creativecommons.org/licenses/by-sa/4.0/).

They are derived from:

- **"Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0"**, https://github.com/Z-Anatomy/Models-of-human-anatomy
- **"BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan"**, https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
- Muscle definitions in `catalog.json`: **Wikipedia, CC-BY-SA 3.0**, adapted via Z-Anatomy.

The sculpted head in `body_athlete.bxm` is built from the **MakeHuman** base mesh and macro targets (CC0 1.0, https://github.com/makehumancommunity/makehuman). It is credited here as a courtesy.

The processing (selection, smoothing, decimation, layer analysis, fibre parameterisation, binary packing) is done by `tools/anatomy-pipeline/build_model.py`. Under ShareAlike, anyone redistributing these files or their derivatives must keep this attribution and use the same licence.

The app's source code is a separate work and is not covered by this file.
