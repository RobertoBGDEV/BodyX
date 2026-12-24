# Body looks: shortlist and direction

Status: **Pearl** (the glowing body, white light with periwinkle) was chosen on 2026-12-24 and is built into the web atlas
(`web/clay.html`) and the iPhone app. The iPhone app has not been built in Xcode yet. The rest of this page records how we
got there and the other looks.

The 16 looks were made as prototypes on our own clay bodies. The pictures are in the looks portfolio
(https://claude.ai/artifact/6imqbbPazsqL6HvpW3gwez, private to the owner). The code that renders them is in
`web/looks.html` and `web/looks.js` (see "Re-rendering" below).

## Direction

- **No look switcher.** People won't pick a skin for the body. Instead, each view in the app has its own look,
  chosen by us.
- **One or two looks in the end.** The shortlist below is where they will come from.
- **Mixes are welcome.** Some of the final looks may combine two from the shortlist.

## Shortlist

The owner liked 8 of the 16. Engraving plate is the favourite.

| Look | What it is | Uses from the body's data | Phone cost |
|---|---|---|---|
| **Engraving plate** (favourite) | A hand-engraved anatomy plate. Ink lines follow each muscle's fibres and cross in the shadows; the worked muscles get a watercolour wash. | fibres, muscle borders, surface shape | light |
| Gym machine chart | The chart printed on gym machines. Back and front side by side, flat grey muscle blocks parted by black gaps, a thin white outline, and the worked muscles in flat red and pink. | muscle borders, muscle colours | light (with a cheaper outline, see below) |
| Contour map | The body as a topographic map, with the worked muscles in stepped colour bands. | surface shape, muscle colours | light |
| Neon fibres | A matte black body. The worked muscles' fibres light up as thin neon threads. | fibres, muscle borders | medium (glow) |
| Hologram scan | A cyan body of light with scan lines and a bright band sweeping up it. | muscle borders, fibres, muscle colours | medium (glow) |
| Glass body | Clear glass with the muscle borders etched in; only the worked muscles glow inside. | muscle colours, muscle borders, fibres | medium (glow) |
| Points of light | The body as a cloud of points, with the worked muscles brighter and in colour. | muscle colours | heavy |
| Anatomical wax | Deep red varnished muscles like 18th-century Florentine wax models, with pale lines between them. | fibres, muscle borders | light |

These were not shortlisted: today's clay, marble, bronze, porcelain, chrome, pearl, satin, crystal and risograph. Their
code is still in `web/looks.js`.

## Which view could use which look

This is a proposal, not a decision yet.

- **Exercise screen** ("what this works"): Gym machine chart. Anyone who trains can read it at a glance.
- **Tap a muscle** (the fibre close-up): Engraving plate, because its lines are the real fibre directions. Neon fibres
  would be the dark-screen version.
- **Explore** (walk round the body): Contour map or Hologram scan. Both are dark, and the coloured muscles stay easy
  to read.
- **Opening a workout**: Points of light gathering into the body, or the Hologram band sweeping up it. These are short
  animations, not a look to keep on screen.
- **Learning the muscles**: Anatomical wax.
- **Deep muscles**: Glass body. The muscles on top turn to glass and the deep one glows inside.

## Mixes to try

- **Engraving + wax:** engraved fibre lines on the red wax, like a hand-coloured atlas plate.
- **Engraving + neon:** engraving lines on a dark body, glowing only on the worked muscles.
- **Gym chart + engraving:** the flat chart, with engraving lines inside the worked muscles only.
- **Contour + hologram:** contour lines with the scan band sweeping up.

## Building them into the app

- **Web:** each look is a short patch to the body's three.js material (`onBeforeCompile`), the way the fibre lens
  works now. The glowing looks add a bloom pass.
- **iPhone:** each look is a RealityKit `CustomMaterial` with a Metal surface shader, like
  `App/Sculpture/Obsidian.metal`. Glow needs RealityKit's post-process hook, so the glowing looks are the most work.
- **Gym chart outline:** in the prototype the white outline is a slow test pass (up to about 700 texture reads per pixel).
  The app needs a cheaper one, such as an edge pass on a smaller buffer or an inverted-hull mesh. The prototype tried
  a hull first: it showed white streaks in the creases between muscles.
- **Phone cost:** the costs above are estimates from what each shader does per pixel. None of them were measured on
  a phone.

## Re-rendering

From the repo root:

```
python3 -m http.server 8767 --bind 127.0.0.1
node tools/looks/render.cjs tools/looks/shots.json /tmp/looks engraving,placard   # name filter is optional
```

`tools/looks/shots.json` lists every picture in the portfolio. `tools/looks/ui_shots.json` lists the pictures for the
UI themes portfolio: for each shortlisted look, a full body, a shoulder close-up and a back-and-front pair, in the
theme's own two colours. The spec format is at the top of `web/looks.js`.
`tools/looks/ui_final_shots.json` lists the pictures for the three final UI variants (Halo: mostly glass, Pulse:
mostly neon, Stardust: mostly dots). Each body is also rendered on black and on white with bloom off, so
`tools/looks/cutouts.py` can cut it out and write the masks a page needs to put light behind the body:

```
node tools/looks/render.cjs tools/looks/ui_final_shots.json /tmp/final
python3 tools/looks/cutouts.py /tmp/final /tmp/final/img
```

Light behind a dark body is what makes it stand out. Measured edge contrast on the final page, against the 3:1 that
WCAG asks of graphics people need to see: flat dark background 1.25:1, lit circle 7.2:1, colour-changing circle
7.2 to 7.6:1, ring and floor light 6.8:1, glow outline 4.4 to 4.8:1.

### The body gives off its own light

The lit circles, rings and glows behind the body were dropped. The direction now is the one the points body already
had: the body itself gives off light, so its outline is always brighter than the screen, and nothing sits behind it.
`tools/looks/ui_glow_shots.json` renders each variant's body as a whole phone screen, and `tools/looks/glow_frames.py`
turns the renders into the frames a page crossfades:

```
node tools/looks/render.cjs tools/looks/ui_glow_shots.json /tmp/glow
python3 tools/looks/glow_frames.py /tmp/glow /tmp/glow/img
```

Four ways, all on one shared 8 second beat (4 s brighter, 4 s softer) with the main button, today's dot and the tab
light: a glowing outline that breathes, the two muscle colours trading sides, a band of light that rises with the
breath in and sinks with the breath out, and the glow spread over the whole screen.

The look lab gained three spec keys for this: `rims` (coloured light on the outline, any look), `band` (the moving band
of light) and, tried and not used, `backdrop` (a studio floor and wall that takes the body's real shadow).
Rendering uses Playwright's Chromium with the software GPU: 3 to 8 s per picture, and about 30 s for a gym chart.

### Pulse in calmer colours, as a body atlas

**Chosen: Pearl** (white outline light with periwinkle for the helping muscles), picked by the owner on 2026-12-24.
The other four palettes stay in the shot list for reference. Pearl here is a palette for the neon body; it is not the
pearl material from the original 16 looks, which was not shortlisted.

The orange-red Pulse read as too aggressive, so `tools/looks/ui_atlas_shots.json` renders the same neon body in five calmer palettes: Glacier (sky blue + violet), Mint (mint + blue), Iris (violet + pink), Amber (gold + ice blue) and Pearl (white + periwinkle). Each palette has four images:

- `_lo` and `_hi`: the full-screen home body at low and high outline glow. The page crossfades the two on the shared 8 s beat.
- `_lens`: a close-up of the deltoid. The side part is lit in the main colour; the front and rear parts are in the helper colour.
- `_pair`: the overhead press, back and front. Front and side delts are in the main colour; triceps, upper chest, upper traps and serratus are in the helper colour.

Pearl's outline runs at about half strength (0.5 / 1.4), because white light blooms more than coloured light.

The screens are now an atlas, not a workout planner: home, a muscle with the exercises that train it, an exercise with the muscles it works, and how it moves. The numbers come from `tools/content/research`:

- deltoid effort from Campos 2020;
- the hardest point (sticking region) from Hernández-Belmonte 2021;
- range of motion: shoulder 30→170°, elbow 100→0°.

Effort at each phase of the lift is an estimate from how the joints move, and the screen says so.

### Pearl, polished

`tools/looks/ui_pearl_shots.json` renders the choices that were left open. What we picked, and why:

| Question | Options | Choice |
|---|---|---|
| Which white | cooler `#dfeaff`, pearl `#eef2fa`, warmer `#fff1df` | **Pearl.** The cooler one runs into the blue of the helping muscles; the warmer one turns the body gold. |
| Second colour | periwinkle `#86a8ff`, mint `#7fe3c4`, gold `#f3c57c` | **Periwinkle.** It stands furthest from white: ΔE (OKLab × 100) 24.9, and 23.2 for colour-blind viewers. Mint is 15.6 and 9.2, gold 16.2 and 15.6. |
| Breathing | the whole outline, or a band of light that climbs the body | **The whole outline**, over 8 s. The band pulls the eye away from the chosen muscle; it could suit an opening screen. |

Steadying muscles are `#66779f`. The screen runs from `#151922` to `#040506`.

### How Pearl is built

| | Web | iPhone |
|---|---|---|
| Body light | `web/clay.js`, a patch to the three.js material | `App/Sculpture/Pearl.metal` with `PearlLight.swift`, an unlit `CustomMaterial` |
| Glow round the body | bloom pass | `PearlGlow.swift`, RealityKit's post-process hook (off in the simulator) |
| The beat, reps and joint figures | `web/rep.js` | `Rep`, `JointDial` in `Packages/BodyXCore` |
| Colours, type and shapes | `web/clay.css` | `App/DesignSystem/Theme.swift` |

- One 8 s beat drives the breathing, the reps and the light in each muscle. Everything holds still under Reduce Motion.
- While the body performs an exercise ([movements.md](movements.md)), each muscle is as bright as the studies say it works
  at that moment of the rep. Equipment has the body's outline, dimmer.
- Checks: `node tools/looks/check_viewer.cjs`, `node --test web/rep.test.mjs`, `swift test` in the core package,
  `tools/app_check/check.sh` and `python3 tools/looks/metal_check/draw.py OUT`. None of them measure speed on a phone.
