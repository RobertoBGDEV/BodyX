# Placeholder sculpture (portfolio renders only)

A quick procedural stand-in for the BodyX sculpture. Muscles are oriented ellipsoids blended with signed-distance smooth-union, meshed with marching cubes and shaded in three.js. It produced the grey body renders in the design portfolio.

**Not the production asset.** The app ships a professionally sculpted, per-muscle USDZ model (see `docs/PLAN.md` §7).

```bash
npm install
npm run render        # writes PNGs for every shot in cfg_final.json to ./out
```

- `sdf.js`: anatomy primitives (`PARTS`), field + marching cubes, colouring (`paint` by muscle group or id), lighting.
- `cfg_final.json`: shots (view, framing, highlighted groups / heat colours).
- Muscle groups: `chest`, `chest_upper`, `delt_front`, `delt_side`, `delt_rear`, `biceps`, `triceps`, `forearms`, `abs`, `obliques`, `serratus`, `traps`, `lats`, `rotator_cuff`, `lower_back`, `glutes`, `quads`, `adductors`, `hamstrings`, `calves`, `shins`, `neck`.
