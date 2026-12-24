# BodyX character rework: analysis and plan (v2)

Status: proposal. Nothing in this document has been built yet. Revised 2026-12-12.

**What changed from v1**
- **Defaults:** work can start without waiting on every decision (section 3).
- **Look:** a concrete target style taken from your references, with numbers (section 2).
- **Muscle build:** six muscle *archetypes* instead of one vague "generator", plus a muscle spec format (section 4).
- **Data:** real anatomical truth sources for attachments and muscle volumes (Holzbaur 2007, Handsfield 2014, OpenSim) instead of eyeballing.
- **Surface:** derived by projecting one fixed, CC0 topology onto the muscles, so UVs and selection regions stay stable across every iteration.
- **Quality:** measurable pass/fail criteria for every muscle and every group (section 5).
- **Highlight:** a concrete web and iOS implementation, including the iOS shader path (section 8).
- **Delivery:** effort ranges, and what you'll see after each phase (section 7).

---

## 1. Diagnosis

The character looks wrong because every version is a **surface inflated, smoothed and painted over a scanned donor's slim average anatomy**. No version has ever modelled a muscle as a muscle (origin, belly, tendon, insertion, fibre direction). The surface can't show what the layer underneath doesn't have.

| Generation | Built from | Fails because |
|---|---|---|
| Atlas | Z-Anatomy / BodyParts3D scans, decimated | Slim donor, scan noise, no tendon shaping or fibres; looks like a diagram |
| Sculpted athlete | Atlas + a smooth outward "bulk field" + MakeHuman skin fitted to a voxel envelope + photo head | Uniform inflation looks swollen, not trained; the envelope erases borders between muscles; the head reads pasted on |
| Obsidian (`0bf6f0c`) | Athlete re-surfaced in graphite, museum-cast head, muscle outlines projected as white lines | Fused stubby arms, mitten hands, long narrow torso, ragged orange edges, lines instead of real borders, a statue head in a gym app |

What is worth keeping: the 320-muscle semantic catalog and IDs, the tap/cutaway/exercise logic, the curated attachment truth (`muscle_attachments.json`, which bone each of 258 muscles attaches to), the validation gate, `repose.py`, the skin-map tools and both viewers.

## 2. Target look (from your seven references)

Two styles, one model:

| | **Clay athlete** (Body and Exercise modes) | **Écorché** (Anatomy mode) |
|---|---|---|
| Seen in | Lateral raise, seated bench, standing curl | Squat, standing curl with fibres |
| Surface | Smooth pale clay, light grey to warm white, matte (roughness about 0.55), faint subsurface warmth, very soft micro-noise | Individual muscles with fibre striation (normal map from each muscle's fibre field), white tendons and aponeuroses |
| Definition | Muscle borders read as soft valleys, not lines; lean but unflexed | Every border is a real gap between objects |
| Selection | Clean orange (`#FF5A1F`) region with a feathered 6–12 mm edge, a soft inner gradient and a gentle rim glow; the rest stays clay | The selected muscle saturates; the others desaturate |
| Head | Neutral mannequin head, no hair, no likeness | Écorché face or the same mannequin head |
| Lighting | Large soft key, cool rim, dark or neutral background | The same, for consistency |

Proportions: adopt the measured targets the Obsidian work already validated against ANSUR II (176.7 cm, deltoid breadth 54.6 cm, waist 31.7 cm, ratio 1.72), but fix the long torso and short arms by building them on the skeleton (phase 2).

The references are web and stock images, so they serve as style and proportion targets only. They are never shipped or traced.

## 3. Defaults I'll use unless you say otherwise

These let the work start now; each one can be reversed cheaply.

1. **Look:** clay athlete plus écorché. Obsidian and photoreal stay as selectable alternates, not deleted.
2. **Head:** neutral mannequin head. This removes the open likeness-rights questions and the uncanny valley.
3. **Who sculpts:** I build everything with approval gates. Your hand edits are optional and never lost (sculpt deltas, section 4.4).
4. **Environment:** phases 1–3 here in the cloud (scripted work). Move look-development to your desktop if you set it up (section 9).
5. **Repo:** new work goes into new files and an `out/` folder until you decide the merge (section 11). Nothing gets committed without your instruction.

## 4. Architecture: muscle first, surface derived

```
skeleton + armature (proportions fixed here)
  └─ muscles, one object each, built from a spec by an archetype generator
       └─ + optional sculpt delta (hand refinement, preserved on rebuild)
            └─ derived surface = smooth union of muscles + fat-thickness map,
               projected onto one fixed CC0 topology (stable UVs and region IDs)
                 ├─ clay athlete (Body / Exercise): selection = region on the surface
                 └─ écorché (Anatomy): the muscle objects themselves, fibre-mapped
```

### 4.1 Truth sources (anatomy is looked up, not guessed)

| Need | Source | Licence / use |
|---|---|---|
| Names, IDs, which bone | Existing catalog + `muscle_attachments.json` | Already ours / CC BY-SA |
| *Where* on the bone (attachment areas) | Contact patches of the atlas muscles on the atlas bones (computable now), cross-checked with the OpenSim full-body model's attachment points (Rajagopal 2016) | Atlas CC BY-SA; the OpenSim software is Apache 2.0, but the model files' licence must be checked before we derive from them |
| Muscle size | Upper limb: Holzbaur 2007 (MRI, 32 muscles, deltoid about 15% of arm volume). Lower limb: Handsfield 2014 (MRI, 35 muscles, scales with height and mass). Trunk: literature per muscle | Numbers only, cited in the spec |
| Proportions | ANSUR II (already used) | Numbers only |
| Hands, feet, base topology | MakeHuman / MPFB2 core assets | CC0 (plugin code GPL; some extra material packs CC BY) |

### 4.2 Muscle archetypes (six generators cover almost every visible muscle)

| Archetype | Examples | Built as |
|---|---|---|
| Fusiform | Biceps heads, brachioradialis, rectus femoris, gastrocnemius heads | Belly lofted along a curved centreline; cross-sections (superellipse width/depth) at 6–10 stations; tendons taper to attachment areas |
| Pennate / multipennate | Deltoid heads, vastus lateralis/medialis, soleus | Central tendon sheet plus fibres angled at the pennation angle; the surface follows the fibre ends |
| Fan / convergent | Pectoralis major (3 heads), gluteus medius, temporalis | Wide origin line converging on a narrow insertion; fibre field interpolates between them; twisting insertion (pec) supported |
| Sheet | Latissimus dorsi, external oblique, trapezius, serratus slips | Thin surface laid on the ribs and fascia by shrinkwrap with a thickness map; aponeurosis regions flagged |
| Strap | Sartorius, gracilis, rectus abdominis | Long flat band; rectus carries the tendinous intersections (the six-pack) as real grooves |
| Multi-belly / complex | Erector spinae, forearm groups, hand and foot intrinsics | A composite of the above; usually last |

Every generated muscle is wrapped against the skeleton (no bone poke-through) and relaxed against already-frozen neighbours, so shared borders meet cleanly without gaps or overlaps.

### 4.3 Muscle spec (one small file per muscle, version-controlled)

```yaml
id: sternocostal_head_of_pectoralis_major_muscle   # existing semantic id (L/R mirrored)
archetype: fan
origin:   {bone: sternum + costal_cartilage_2-6, area: from_atlas_contact}
insertion: {bone: humerus, area: lateral_lip_bicipital_groove, twist_deg: 180}
fibres: converge_to_insertion
volume_target_cm3: {population: 290, training_factor: 1.45, source: "..."}
sections: [...]          # station: width, depth, superellipse exponent
neighbours: [clavicular_head..., deltoid_anterior, serratus_anterior]
surface_read: "lower border is a crisp fold over the ribs; upper fibres blend into the clavicular head"
delta: deltas/pec_major_sternal.npz   # optional hand refinement
```

### 4.4 Sculpt deltas: hand edits survive rebuilds

A hand refinement (yours or mine in Blender sculpt mode, or yours in Nomad) is stored as a displacement field relative to the generated muscle, in the muscle's own (origin→insertion, cross-section) coordinates. When a spec changes and the generator re-runs, the delta is reapplied. This fixes the handoff's "manual edits don't survive a rebuild" problem at the root.

### 4.5 The derived surface

1. **Union:** blend all superficial muscles, tendons and bony landmarks (clavicle, acromion, elbow, patella, ankle) into one signed-distance field. Blender's VDB tools do this: a smooth minimum with a small radius at muscle borders gives soft valleys instead of hard seams.
2. **Fat layer:** add a thickness map (thin over shins, sternum and back of the hand; thicker over the lower abdomen and flanks). One number per region, tunable per look.
3. **Projection:** shrink one fixed CC0 base topology (MakeHuman/MPFB) onto that surface. Because the topology never changes, the UVs, the skin textures, the per-muscle selection regions and the cutaway patches stay stable across every iteration. This is the big fix over v1, where the surface was rebuilt with new topology each time.
4. **Selection regions:** for each muscle, bake which part of the surface lies over it (the existing ray-projection logic), plus a distance-to-edge value for the soft highlight edge.

### 4.6 Deep muscles (about 250 not rebuilt in the first pass)

They stay as atlas meshes, but are warped from the old skeleton to the new one (a smooth deformation driven by matching bone landmarks), so they still sit inside the new muscles and keep their IDs, cutaways and exercise links.

## 5. Quality bar (pass/fail)

| Check | Per muscle | Tool |
|---|---|---|
| Attachment | Origin and insertion areas within 2 mm of the right bone region (today's audit allows 1 cm) | Extend `audit_catalog.py` |
| Volume | Within ±15% of its spec target | New check |
| Overlap | ≤ 1 mm penetration into frozen neighbours or bone | New check (BVH) |
| Symmetry | Left/right mirror difference ≤ 2 mm (before any deliberate asymmetry) | Existing mirror check, tightened |
| Surface quality | Manifold, no self-intersections, no curvature spikes (the "beads and stripes" the handoff warned about) | New curvature-outlier check |
| Fibres | Fibre field continuous, pointing origin→insertion | New check |
| Visual | Contact sheet scored by you, 1–5 on anatomy, athletic read, surface quality; pass ≥ 4 | Contact sheet |

| Check | Per group / release |
|---|---|
| Silhouette | Front, side and back silhouettes within 2% of the proportion sheet from phase 2 |
| Semantics | Every existing ID present; the full gate (geometry, priority, web app audit, iOS tests) green |
| Runtime | Body mode ≤ 350k triangles, ≤ 120 draw calls, pack ≤ 25 MB; phone frame time measured on a device (not possible here) |

## 6. Review loop (how "one muscle at a time" actually runs)

1. Write or update the spec.
2. Generate the muscle and wrap it against the skeleton.
3. Run the automatic checks.
4. Render four fixed "golden" cameras (front, three-quarter, side, back) in two looks (clay, écorché), plus a close-up. Same lights, exposure and lens every time, so changes are comparable.
5. Overlay a style or plate reference at the same camera.
6. Self-critique against the spec's `surface_read`, then fix. I can view the renders, so I iterate until the checks pass and the render reads right to me.
7. At the end of each group: a before/after contact sheet for your score.

Independent muscles in a group (for example the forearm flexors versus the deltoid) generate and render in parallel in the background. Neighbours are frozen in dependency order.

## 7. Phases

Effort is in working sessions (a session is a multi-hour block). These are honest ranges; the pilot calibrates them.

| # | Phase | Deliverable you'll see | Exit criterion | Effort |
|---|---|---|---|---|
| 0 | Setup | Answers to section 10; repo plan; golden-camera render rig | Rig renders the current model reproducibly | 0.5 |
| 1 | Reference kit | Rights ledger; style sheet from your images; attachment-area extraction for all 258 curated muscles; volume table | Every visible muscle has a spec stub with attachments and a target volume | 1–2 |
| 2 | Skeleton and proportions | Re-proportioned skeleton with armature; a clay block-in figure | Silhouettes match the proportion sheet; arms and torso read right before any muscle detail | 1–2 |
| 3 | **Pilot**: pec major (3 heads), deltoid (3 heads), biceps (2 heads) | Clay and écorché turntables, derived surface, the new highlight in the web viewer | You score ≥ 4; all section 5 checks green. **Go/no-go for the whole plan** | 2–3 |
| 4 | Groups A–E (section 7.1) | A contact sheet per group | Each group ≥ 4 and green | 6–10 total |
| 5 | Surface and materials | Final clay material, fat map, écorché fibre maps, tendon geometry | Both looks match the style sheet | 2 |
| 6 | Head, hands, feet | Mannequin head; sculpted hands and feet | No pasted-on read | 1–2 |
| 7 | Motion (stretch) | Armature weights; squat, lateral raise and curl animated with movers glowing | Three lifts play in the viewer | 2–4 |
| 8 | Integration | New packs; full gate; hero tap maps re-rendered; iOS shader | Gate green; no regression in any mode | 1–2 |

### 7.1 Groups, with the typical failure to watch in each

| Group | Muscles | Watch for |
|---|---|---|
| A. Torso front | Pec major (pilot), pec minor, serratus slips, rectus abdominis with intersections, external/internal oblique, SCM | Pec insertion twist and the axillary fold; serratus must interlock with the obliques; abs must be grooves, not tiles |
| B. Shoulder and arm | Deltoid (pilot), biceps (pilot), brachialis, coracobrachialis, triceps (3), brachioradialis, forearm flexors and extensors | Deltoid insertion V on the humerus; brachialis showing between biceps and triceps; forearm taper to a slim wrist |
| C. Back | Trapezius (3), latissimus, rhomboids, infraspinatus, teres major/minor, erector spinae, thoracolumbar fascia | Lat sweep wrapping the armpit; infraspinatus/teres bumps; a flat diamond of fascia low on the back |
| D. Hip and thigh | Glute max/med, TFL + iliotibial tract, quadriceps (4), sartorius, adductors, gracilis, hamstrings (3) | Teardrop vastus medialis; the sartorius spiral; the IT band as a flat groove |
| E. Lower leg | Gastrocnemius (2), soleus, tibialis anterior, peroneals, extensors, Achilles | Staggered calf heads; soleus visible either side; thin ankle |
| F. Deep / remaining | The rest of the ~320 | Warped atlas first, rebuilt as needed |

## 8. Runtime implementation

- **Web (three.js):**
  - The clay material is a physical material with the skin-wrap shading already in the viewer.
  - The highlight is a shader term: a per-vertex muscle region index and edge distance give a smoothstep-feathered orange blend plus a fresnel rim.
  - This replaces the projected-inlay and outline approach that produced ragged edges.
- **iOS (RealityKit):**
  - The same highlight needs a `CustomMaterial` surface shader, written in Metal. Apple supports this on iOS; on visionOS the equivalent is `ShaderGraphMaterial`.
  - I can write it, but it can't be compiled or checked here (no Mac). That stays the one hard blocker until we use your Mac.
- **Budgets:**
  - The source muscles are high resolution; the runtime gets decimated level-of-detail versions.
  - The écorché fibres live in normal maps, not geometry.
  - Cutaways keep drawing only the anatomy near the cut, as today.

## 9. Where to run me, and what I need

I perform the same in both places. What differs is the machine.

| | Cloud (here) | Your desktop (local Claude Code) |
|---|---|---|
| Blender | 4.3.2 headless, CPU rendering (slow, fine for review frames) | Live window; GPU rendering |
| Interaction | You see renders I produce | You watch me drive Blender through the free Blender bridge (MCP) and can grab a brush yourself |
| iOS | Can't build the app | Can build and run on a phone if it's a Mac with Xcode |
| Best for | Generators, checks, batch renders, the gate | Look-development, hand sculpting, device testing |

**Recommendation:** start here (phases 0–3 are mostly scripted), then move look-development and phase 8 to a local Mac if you have one. A Mac also unblocks the iOS build, which has been impossible all project.

To set up local, I'd need:
- the machine's OS, GPU and RAM;
- Blender 4.2 or later installed;
- Claude Code desktop or CLI on that machine with this repo cloned;
- optionally, the Blender bridge add-on, which I'll give exact steps for.

## 10. Skills to create

- **`bodyx-muscle-author`:** the section 6 loop, the spec format, the archetype guide, and the check list with thresholds.
- **`bodyx-reference-qa`:** golden cameras, fixed lights and exposure, overlay and contact-sheet procedure, the scoring rubric.
- **`bodyx-pipeline-gate`:** how to rebuild packs and run the gate after any change.
- **Keep `bodyx-muscle-sculpt`** from the other line of work: its surface-reading advice (axillary folds, calf stagger, tendon intervals) moves into each muscle's `surface_read` field.

## 11. Decisions needed from you

1. Confirm or change the section 3 defaults: look, head, who sculpts, environment.
2. **Repo:** our uncommitted photoreal upgrade overlaps the remote commit `0bf6f0c` on 11 files. I recommend:
   - push our work to its own branch (needs your OK, since I can only push to the current branch);
   - merge `0bf6f0c`;
   - start this rework from that single tree.
3. Any paid item: none is needed. Nomad Sculpt (about $20) only if you want to sculpt on an iPad.
4. Your scoring: who scores the contact sheets, and how quickly you can turn them around. This sets the pace more than compute does.

## 12. Risks

- **Taste:** metrics can't judge beauty. Mitigation: the pilot is a go/no-go gate, every group gets your score, and hand deltas are first-class.
- **Data licences:** confirm the OpenSim model files' licence before deriving attachment data from them; otherwise use atlas contacts only. Atlas-derived geometry stays CC BY-SA. Our authored muscles can carry a cleaner licence. References are never shipped.
- **Regression:** IDs never change. A new muscle replaces an atlas muscle only after it passes. The gate runs after every group.
- **iOS unverified:** until a Mac is available, the iOS shader and frame time are unchecked.
- **Scope creep:** motion (phase 7) is a stretch goal, gated after phase 6.

## Sources

- Muscle data: [Holzbaur et al. 2007, upper limb muscle volumes (PDF)](https://mobl.wordpress.ncsu.edu/files/2018/06/Holzbaur2007b.pdf), [Handsfield 2014 dissertation, lower limb MRI volumes](https://libraetd.lib.virginia.edu/public_view/q811kj852), [Rajagopal et al. 2016 full-body model (SimTK)](https://simtk.org/home/full_body), [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC5507211), [Stanford NMBL software and models](https://nmbl.stanford.edu/software-and-models-for-the-scientific-community/)
- Base topology: [MPFB on Blender Extensions](https://extensions.blender.org/add-ons/mpfb/), [MakeHuman licence](https://static.makehumancommunity.org/about/license.html), [CG Channel on MPFB 2](https://www.cgchannel.com/2025/03/check-out-open-source-blender-character-generation-plugin-mpfb-2)
- iOS shader: [RealityKit CustomMaterial](https://developer.apple.com/documentation/realitykit/custommaterial.md), [surface shader](https://developer.apple.com/documentation/realitykit/custommaterial/surfaceshader.md), [visionOS limitation thread](https://developer.apple.com/forums/thread/745371)
- Sculpting tools and practice: [guideflow overview](https://www.guideflow.com/blog/digital-sculpting-software), [Creative Bloq anatomy tips](https://www.creativebloq.com/advice/10-ways-to-improve-your-human-anatomy-modelling), [80.lv anatomical muscles](https://80.lv/articles/how-to-use-zbrush-to-sculpt-animate-anatomically-accurate-muscles), [Nomad Sculpt](https://apps.apple.com/us/app/nomad-sculpt/id1519508653), [ZBrush alternatives and pricing](https://www.tripo3d.ai/blog/zbrush-alternatives)
- Blender bridge: [blender-mcp](https://github.com/ahujasid/blender-mcp), [headless variant](https://github.com/sandraschi/blender-mcp), [real-world performance](https://www.mindstudio.ai/blog/claude-blender-mcp-real-world-performance)
- Add-ons and ready-made sets (not recommended initially): [X-Muscle System](https://superhivemarket.com/products/x-muscle-system), [Meat Machine](https://superhivemarket.com/products/meatmachine), [rigged écorché set](https://superhivemarket.com/products/muscle-anatomy---ecorche-rigged), [Z-Anatomy](https://github.com/LluisV/Z-Anatomy)
- Cloud vs local: [Claude Code on the web](https://code.claude.com/docs/en/claude-code-on-the-web), [Claude Code in the cloud](https://support.claude.com/en/articles/12618689-use-claude-code-in-the-cloud.md)

## 13. Progress log

### Mass build and clay mannequin (December 13)

What exists now:

- **Muscles**: all 96 visible muscle families (both sides, mirrored) are regrown by `tools/muscle/rebuild.py`
  with the new `mass` preset in `tools/muscle/data/build_presets.json`. The preset targets the clay
  bodybuilder references:
  - arms ×3.8, delts ×3.5, quads/lats/traps ×3.0, chest ×2.4;
  - abs and obliques stay low, and glute medius, glute minimus and TFL are kept near ×1.2, so the waist and
    hips stay tight.
- **Growth cap**: `--dcap 0.05` lets a big muscle rise up to 50 mm over its floor (it was 35 mm), so the volume
  goes into the belly and not along the tendons.
- **Clay surface**: `tools/muscle/skin.py` derives it from those muscles, with per-vertex muscle labels:
  - trench fill (`--fill`, a 20 mm ball closing of the displacement);
  - stronger displacement smoothing (`--dsmooth 70`) and label diffusion (`--label-smooth 80`);
  - a mannequin crotch (`--crotch`);
  - the egg head on a round neck stub.
- **Web page**: `web/clay.html` + `web/clay.js`. (Colours and layout below are the first version. Since 2026-12-24 it
  uses the Pearl look, see [looks.md](looks.md).)
  - Tap a muscle, a group chip or an exercise. The worked muscles glow ember (primary), amber (secondary) or
    pale (stabiliser), feathered over their borders.
  - The camera turns to the selection.
  - The assets are in `Assets/Clay/`.
- **One command**: `tools/muscle/build_clay.sh <python-with-bpy>` (about 6 minutes).

Girths of the clay surface, before (`bodybuilder` preset) → now (`mass`):

| Part | Before | Now |
|---|---|---|
| Upper arm | 36 cm | 45 cm |
| Mid-upper thigh | 70 cm | 76 cm |
| Chest | 118 cm | 124 cm |
| Calf | 44 cm | 49 cm |

Known issues, next:

- The head is now a sculpted mannequin egg (`--head egg`, the default). It is an analytic egg tilted 25°,
  smoothly joined to a plug over the neck tube. The older hull egg is still available as `--head hull`.
- A faint crease remains along the infraspinatus/lat step on the upper back.
- Light striation remains on the upper trapezius at grazing light.
- iOS: the same highlight needs a RealityKit `CustomMaterial` (vertex colour plus emissive). It is not started,
  because it needs Xcode to verify.

### Shape rework, natural pose and the studio body (December 13)

- **Muscle shapes**: the `mass2`/`mass3` presets, soft growth (`--soft`, a tanh cap instead of a hard clamp),
  wider floor smoothing (`--hsig 2.0,3.0`) and a belly peak per muscle (`peak` in `muscle_specs.json`, e.g.
  biceps 0.62, vastus medialis 0.74, gastrocnemius 0.30-0.36). Joints no longer look like beads on a
  string, and thighs and calves taper into the knee and ankle instead of ballooning.
- **Clay surface**: `skin.py` gained zone fills (`--fill-zones`), zone smoothing (`--final-zones`) and
  `--hip-relax` (smooths the deep hollow of the base skin behind the hip before projection). Together they
  removed the stripes across the glutes.
- **Pose**: `tools/muscle/pose.py` turns the anatomical position into a relaxed stance. Palms face the
  thighs (pronation 78°), elbows soften (10°), the fingers curl in a cascade (DIP ≈ 2/3 PIP) and close
  toward the middle finger, and the toes turn out 7°.
- **Measurements**: `tools/muscle/review/measure.py` gives convex-hull girths and McCallum ratios. The
  anatomical build stays top-heavy: waist 0.61-0.64 and hips 0.75 of the chest, against 0.70 and 0.85.
  The base-skin envelope limits how far volume factors can move these.
- **Studio body**: an image-to-3D model from 3D AI Studio (Prism 3.1) reads better than the anatomical
  build. `tools/muscle/ai_surface.py` makes it a clay surface with our labels:
  - it imports, orients, fits and decimates the model;
  - non-rigid ICP draws our labelled surface onto it (about 1 mm median distance);
  - it transfers the labels, then a majority vote cleans speckle.
  - An optional concavity watershed (`--snap`) moves label borders into the model's own grooves. It is
    off by default because it left flecks.
  `web/clay.html` loads it from `Assets/ClayStudio/` when present, with a Studio / Anatomical switch.
- **Licence**: 3D AI Studio grants a worldwide, perpetual, transferable commercial licence (copy, distribute,
  commercial use) for output generated while a paid plan is active. Free-plan output is for personal,
  non-commercial use only. The studio body was generated under a paid plan.

### Lower body: exact muscle regions, deep muscles and exercises (December 13)

- **Every lower-body muscle researched**: 62 atlas muscles from the iliac crest to the toes, plus the pelvic
  floor. `tools/muscle/data/lower_body.json` holds origin, insertion, action, nerve and where each shows on
  the body; `tools/muscle/anatomy_doc.py` turns it into `docs/anatomy/lower-body.md` together with each
  muscle's highlight and exercises, and fails if a muscle has no target, exercise or highlight.
- **Skin regions from the real atlas** (`tools/muscle/studio_muscles.py`): the transferred labels came from
  the inflated clay build, where inflation changed which muscle reaches the skin. The studio body is now
  relabelled from the atlas itself, posed and matched through the registration, with rays aimed at the
  bone axis, border snapping to the sculpt's grooves and mirrored sides. 36 muscles reach the skin (for
  example rectus femoris as the central strip, the vastus medialis teardrop, sartorius crossing the
  thigh, both gastrocnemius heads with soleus either side, tibialis anterior beside the bare tibial crest).
  A sided muscle labels skin on its own side only: where the thighs nearly touch the registration crossed
  legs, and the inner thigh had taken the other leg's gracilis and semimembranosus (about 780 points per
  side; tapping the left gracilis lit the right leg too). Those hits now become their twin.
- **Deep muscles as x-ray meshes** (26 per body: gluteus minimus, the six deep rotators, psoas, vastus
  intermedius, adductor brevis and minimus, popliteus, plantaris, tibialis posterior, the deep foot
  layers, the pelvic floor). They sit inside the studio body, 3 mm under the skin at most, and are drawn
  inside a translucent body when selected or worked by an exercise, on the web and in the iOS clay view.
- **Exercises**: new targets `tfl`, `popliteus`, `foot_intrinsics` and `pelvic_floor`; plantaris moved to
  gastrocnemius; Feet and Pelvic floor are trainable groups. 18 new exercises (side-lying abduction,
  clamshell, lateral band walk, side-plank abduction, hip hitch, single-leg RDL and box squat, seated hip
  external rotation, lying leg raise, cable hip flexion, Copenhagen adduction, band adduction, resisted
  foot adduction, band eversion, short foot, toe spread-out, towel toe curl, pelvic floor contraction).
  Exercises now carry their own `studies`; 15 new studies, each checked on Europe PMC.
- **Muscle actions**: `clay_pack.py` replaces the atlas's coarse function labels ("Adductor" for sartorius,
  "Trapezius" for the IT tract) with the reference's actions; the web card reads them from the pack.
- **Next**: the same pass for the trunk, then the arms and shoulders.

### Trunk and neck: exact muscle regions, deep muscles and exercises (December 13)

- **Every trunk and neck muscle researched**: 73 atlas muscles of the chest, abdomen, back, spine, neck and
  breathing (`tools/muscle/data/trunk.json`, `docs/anatomy/trunk.md`). Head and jaw muscles are not covered.
- **Skin regions** (`studio_muscles.py --region trunk`, run after the lower pass on its output). The rules
  that differ from the legs, each found by probing the atlas against the body:
  - rays go level, toward the spine and ribs at the point's height;
  - the atlas's external oblique carries its aponeurosis over the rectus abdominis, and the latissimus
    carries the thoracolumbar fascia over the lumbar erectors. Both had swallowed the muscle beneath
    (the six-pack became oblique, and the iliocostalis fell from 1,465 to 39 points). A ray now passes
    through these sheets when the muscle beneath is right under them;
  - the pectoralis major's three heads are divided in the atlas's own frontal proportions. Its clavicular
    head mesh is a strip under the collarbone that left a sliver on the bigger chest; it is now the
    upper-chest band (18% of the pec's skin);
  - the clay neck lies 2–4 cm outside the atlas muscles: its gaps are filled from neighbouring muscles.
    Only skull and jaw hits keep the head label;
  - muscles with under 60 skin points a side (scalenus anterior and posterior, spinalis thoracis) are
    shown in x-ray only.
  19 muscles reach the skin: the three pec heads, serratus anterior, the segmented rectus abdominis,
  external oblique, the three trapezius parts, latissimus, teres major, iliocostalis, longissimus,
  levator scapulae, splenius capitis, sternocleidomastoid, scalenus medius, omohyoid and sternohyoid.
- **Deep muscles**: 54 trunk and neck muscles are x-ray meshes, 107 meshes in all. They include the
  pectoralis minor, rhomboids, intercostals, diaphragm, transversus abdominis, quadratus lumborum,
  multifidus and rotatores, the suboccipitals, longus colli and capitis, and the hyoid muscles. The lower
  pass's 52 deep meshes are kept.
  The skin displacement that carries them inside is now smoothed over the clay skin and made symmetric.
  The registration is noisy at the back of the neck, where the spinalis and interspinales colli had
  smeared 2–3 cm across the midline. The lower deep meshes were rebuilt the same way and moved a few mm.
- **Exercises**: new targets for the deep neck flexors, the throat (hyoid) muscles, the deep spine
  muscles, and breathing in and out. Pectoralis minor gains the subclavius; neck extensors gain the
  suboccipitals, plus the neck parts of the erector spinae (iliocostalis colli, longissimus colli and
  capitis, spinalis colli and capitis). These extend the head and neck, so they had been wrongly listed
  under deadlifts and back extensions. Breathing is a trainable group.
  7 new exercises: push-up plus, serratus punch, bird dog, chin tuck, resisted chin tuck, and inspiratory
  and expiratory muscle training. 7 new studies, each checked on Europe PMC. The platysma is the one
  muscle with no exercise: it moves the skin of the neck and face.
- **Groups with nothing on the skin** (Breathing muscles, Deep core) now have a chip in the web viewer.
  Selecting one, on the web or in the iOS clay view, shows its muscles through the translucent body.
  Before, it lit nothing.
- **Search** understands plain words for the new content: breathe, lungs, ribs, swallow, throat, spine and
  posture.
- **Next**: the arms and shoulders (deltoid heads, rotator cuff, arm and forearm muscles, hands).

### Arms, shoulders and hands: exact muscle regions, deep muscles and exercises (December 14)

- **Every arm muscle researched**: 50 atlas muscles of the shoulder (deltoid parts, rotator cuff), upper arm,
  forearm and hand (`tools/muscle/data/arms.json`, `docs/anatomy/arms.md`). The shoulder-girdle muscles
  that move the scapula were already in the trunk pass.
- **Skin regions** (`studio_muscles.py --region arms`, run after the trunk pass on its output). Rays from the
  clay skin failed on the arm in two places, both found by probing the atlas round the limb:
  - the clay's forearm back lies 1.3–1.9 cm from the bones, inside the atlas's extensors, so the whole back
    of the forearm came out as abductor pollicis longus;
  - the clay's inner upper arm is fused to its chest, so the studio's inner arm was labelled serratus and
    latissimus.
  The upper arm and the forearm are now labelled from cylinder charts. Each skin point takes the atlas
  muscle first met from outside at the same height along the bone and the same angle round the limb.
  - Heights are matched by the extent of the skin nearest each segment's bones.
  - Angles are measured round circles fitted to each cross-section: the studio skin's, and the atlas
    muscles' outer surface. A first try that carried the bone axis onto the studio arm by a fitted
    similarity sat 3–6 cm off the much thicker built forearm.
  - The studio's own inner upper arm (skin facing out from the arm, below the armpit) is charted too.
  The shoulder cap, the cuff over the scapula, the elbow point and the hand keep the ray projection. In
  the hand the forearm muscles are tendons, and the fingers are bare.
  31 muscles reach the skin:
  - the three deltoid parts, infraspinatus and teres minor;
  - both biceps heads, brachialis, the three triceps heads and anconeus;
  - pronator teres, the wrist and finger flexors and brachioradialis;
  - the radial, finger and ulnar extensors;
  - the three thumb "outcropping" muscles across the lower forearm (absent from the skin before);
  - the thenar abductor and flexor, and the little-finger abductor.
- **Deep muscles**: 19 arm muscles are x-ray meshes: supraspinatus, subscapularis, coracobrachialis, the
  deep forearm flexors, extensors and rotators, and the small muscles of the palm. That makes 197 deep
  meshes in all; the pack is 13.6 MB. Left and right agree within 2.6 mm.
- **Exercises**:
  - 4 new targets:
    - forearm rotators (pronator teres, pronator quadratus, supinator);
    - thumb extensors (APL, EPB, EPL);
    - thumb pad (thenar muscles and adductor pollicis);
    - hand muscles (interossei, lumbricals, little-finger muscles).
  - Flexor pollicis longus joins the forearm flexors, extensor indicis the extensors.
  - The supinator moves from the extensors to the rotators.
  - 5 new exercises: dumbbell pronation and supination, plate pinch, band finger extension, finger spread
    and squeeze, hand gripper.
  - 7 new studies, each checked on Europe PMC: Gordon 2004, Basmajian and Travill 1961, Travill and
    Basmajian 1961, Cooney 1985, Date 2024, Hägg 1997, van Elk 2004.
  - Hands are now a trainable group, with a chip in the web viewer (as is the rotator cuff).
  - Search understands grip, wrist, hand, fingers, thumb, pinch, pronation and supination.
- **Next**: group highlighting that follows the sculpt's grooves and insertion lines, and the research
  dataset (phases, range of motion, per-muscle activation) into the exercise view.

### Group outlines along the body's lines (December 14)

When the app highlights a training group (chest, shoulders, abs, biceps...), the outline should be the line
the sculpt itself draws around that group. Before this step, only 45% of the outlines between muscle
groups ran in a groove of the sculpt. Many missed a clear groove 2–4 cm away, for example:
- chest and shoulders: the deltopectoral groove;
- abs and obliques: the linea semilunaris;
- biceps and deltoid: the deltoid's insertion line;
- lats and serratus: the serratus digitations.

These borders fall between two region passes, and a pass can move only its own side.

- **`tools/muscle/group_lines.py`** runs after the last region pass:
  - it collapses the labels to training groups, per side;
  - a random walker (the same one the region passes use) re-decides the skin near each border between two
    muscle groups, three rounds of up to 5 cm each. Walks cross the sculpt's valleys reluctantly, so each
    outline settles in the deepest groove nearby;
  - only skin within 3 cm of a real groove may move. Where the skin is smooth (inner thigh, shin, calf),
    the atlas outline stands;
  - skin that changes group takes the muscle of the nearest skin of its new group. Borders between the
    muscles of one group stay where they were;
  - no muscle may lose more than 35% of its skin, small specks join their neighbours, and the right side
    is the mirror of the left.
- **Result**: 65% of the outlines between muscle groups now run in a groove, up from 45%:

  | Border | Before | After |
  |---|---|---|
  | chest and shoulders | 39% | 84% |
  | biceps and shoulders | 37% | 100% |
  | shoulders and triceps | 57% | 98% |
  | glutes and hamstrings | 47% | 92% |
  | abs and obliques | 41% | 76% |
  | obliques and serratus | 40% | 78% |
  | lats and serratus | 43% | 66% |

  - The muscles split into fewer separate patches (131 per side, down from 138), and the left/right balance
    is unchanged.
  - The muscles that moved most follow the grooves:
    - the clavicular deltoid gains 14% from the clavicular chest at the deltopectoral groove;
    - the serratus gains 52% to its digitations;
    - the long head of the biceps loses 23% to the deltoid below the shoulder.
  - `group_lines.json` in the work dir reports each border before and after.
- **Not fixed**: a 3 cm notch where the rectus label juts onto the external oblique beside the 2nd–3rd abs
  blocks. It lies on the oblique's smooth bulge, more than 3 cm from a groove, so this pass leaves it.
  Widening the reach to 4.5 cm would move it, but it also shrank seven small muscles past the 35% guard.
  The fix belongs in the trunk pass.
- **App**: a group highlight is the union of its muscles' skin, feathered across the outline, so the web and
  iOS highlights follow the new lines with no renderer change.


### Exercise research: range of motion, phases and muscle activation (December 14)

- **Goal**: the exercise cards say which muscles work, how hard and in which part of the rep, using
  published studies. The overhead-press infographic the user shared was the model.
- **Data**: `tools/content/research/` holds one file per exercise, `studies.json` and `index.json`. A
  research agent wrote them and `progress.md` logs how. Every study was checked against its Europe PMC
  record (title, authors, journal, year, PMID, DOI), and numbers come only from abstracts or open-access
  full text. Spot checks of 6 random studies, and of the 14 papers the app already cited, all matched.
  - 52 of the 100 library exercises are covered: 5 at high confidence, 34 moderate and 13 low.
  - Each exercise has range of motion for each joint (77 rows), the phases of the rep, and for each muscle
    its role, its action, how it works and its level in each phase (751 phase rows).
  - Each level is marked as measured (EMG, MRI or a model) or as biomechanics where no study measured it.
  - Each exercise also has the sticking point and its cause, key findings, what changes it (grip, stance,
    incline, depth), and where the evidence runs out.
  - Every claim cites its studies.
- **Build**: `build_content.py` attaches the research to each exercise in `Content/content.json`:
  - the research role of a muscle replaces the app's; app-only muscles are kept and research-only muscles
    are added (172 roles changed, each downgrade reviewed);
  - the 7 phase labs are redrawn from the per-phase levels, with summaries grounded in the study numbers;
  - the force-share bars are removed, because no study measures how force is shared between the
    muscles of these lifts;
  - 119 new studies join the 42 the app had, 161 in all, and 133 of them link to PubMed by PMID;
  - the build fails if a research muscle, phase or cited study is unknown, or if a study has no finding.
- **What the studies changed**:
  - Overhead press: the side delt is a prime mover with the front delt (about 28 vs 33% MVIC); the rear
    delt does little (about 11%). The sticking region is mid-press, at about 46% of bar travel.
  - Bench press: the chest and front delt both work near maximal (89–98% MVIC) and hold that to lockout.
  - Back squat: the vasti dominate (about 95% MVIC), with the glute max far lower (about 29%).
  - Hip thrust: the vasti work near maximal as well as the glutes.
  - Lateral raise: the supraspinatus does not start the lift alone, and the rear delt works more than the
    front.
  - Pull-up: the lats stay active through the top of the rep.
- **App**: a "What the studies show" section on the exercise card in web and iOS (`ResearchSection.swift`)
  shows:
  - range of motion and a phase grid (solid = measured, outlined = biomechanics);
  - measured activation bars in one unit;
  - the sticking point, key findings, what changes the exercise and the evidence gaps;
  - the studies, with links.
  `testResearchDecodesAndCitesKnownStudies` checks the decoded data against known values.
- **Gaps**:
  - 48 library exercises have no research file yet (mostly core, rehab, neck, flys, rows, shrugs and
    carries), and `index.json` lists 22 candidate exercises.
  - The wrist curl and reverse wrist curl have no studies.
  - Phase-by-angle EMG is rare: most phase levels are biomechanics, and many numbers sit in closed full
    text.
  - The iOS view is not compiled here, because there is no Xcode.

### Everyday language across the app (December 17)

BodyX is for everyone, not only gym regulars, so everything the app shows is now in everyday words. The
anatomical and gym names stay underneath, for search and as small subtitles.

- **Muscles**: `tools/content/muscle_names.json` gives each of the 185 atlas muscles an everyday name and one
  sentence on what it does, such as "Side shoulder: lifts the arm out to the side". The muscle card shows this
  first, with the anatomical name as a subtitle; the dictionary definition moves into "Anatomy detail".
- **Training targets and groups**: all 56 targets and 29 body groups have everyday names, such as "Front
  shoulder", "Inner thighs" and "Side of the ribs". The old gym name is kept as `aka`, so a search for
  "front delt" still works.
- **Exercises**: the 63 summaries and 16 cues are rewritten. Each exercise has a plain movement label, such
  as "Push overhead" or "Bend at the hips". Muscle roles read "Main", "Helps" and "Steadies".
- **Studies on the exercise card** ("What the studies say"): each research file has a `plain` block. The card
  shows "How you move", "Through the rep", "Which muscles work hardest" (in % of max effort), "Hardest part",
  "Good to know", "Try this" and "How sure we are", with the sources. Research without a plain block is left
  out of the app until it has one.
- **Labs and other screens**: chart axes, captions and evidence grades are plain ("Strong evidence"), and so are
  the progress, train, ask and library screens.
- **Checks**: `testShownTextIsInEverydayWords` fails the build if shown text uses words such as MVIC, EMG,
  eccentric, hypertrophy or prime mover. Both app audits are unchanged against the baseline.
- **Research coverage**: all 100 exercises now have a research file with everyday text (212 studies, each
  checked by its PubMed id). 64 are well supported. 36 are partial: thin or indirect studies, and the tibialis
  raise and band finger spread have none, so their cards say they rest on anatomy. The wrist curls still have no
  study of their muscles; two training studies are cited. Europe PMC search was down during the last stretch,
  so the partial files are the first to retry.

### Clean muscle borders and the muscle map (December 17)

The aim: every muscle on the studio body drawn like a colour-coded anatomy chart, in its own colour with a
clean outline. Before this step the borders came out of the region passes one skin point at a time, so they
were ragged: wiggles of a few millimetres to a centimetre, single-point spikes, a bare notch on the side of
the waist and a toothed edge along every triangle.

**What the research says.** No public per-vertex muscle map exists for a body mesh. SMPL has none, and
SOMA/SKIM is the closest ([SOMA supplement](https://cg.cs.tu-dortmund.de/publications/2026-soma.supplementary.pdf)).
Projects transfer an atlas onto their mesh, as this pipeline does
([Anatomy Transfer](https://users.cs.utah.edu/~ladislav/alihamadi13anatomy/alihamadi13anatomy.html)), and then
clean the borders with mesh segmentation methods:
- **The minima rule**: people see part boundaries in concave creases, so borders should run in the sculpt's
  grooves. See [random-walk segmentation](https://orca.cardiff.ac.uk/5281/1/RandomWalkSegJ.pdf)
  ([also](https://cg.cs.tsinghua.edu.cn/people/~laiyk/papers/spm08seg.pdf)) and
  [concavity-aware fields](https://scholars.cityu.edu.hk/en/publications/mesh-segmentation-with-concavity-aware-fields/).
- **Smooth borders**: borders are made smooth by
  [geodesic curvature flow (Mesh Snapping)](https://diglib.eg.org:443/xmlui/handle/10.2312/CGF.v29i2pp517-526),
  by [heat-flow boundary relaxation](https://diglib.eg.org:443/bitstream/handle/10.2312/stag20171222/017-022.pdf),
  or by smoothing the label indicators and cutting the mesh along their iso-contours
  ([arXiv 1907.10163](https://arxiv.org/pdf/1907.10163)).
- **Interactive tools**: [intelligent scissors](https://www.cs.princeton.edu/~funk/sig04a.pdf) and
  [3D snakes](https://pure.mpg.de/pubman/item/item_1329718_4/component/file_3583446/Intelligent-Mesh-Scissoring-Using-3D-Snakes.pdf)
  snap a drawn border to the nearest groove ([also](https://pmc.ncbi.nlm.nih.gov/articles/PMC7013310)).
- **Artists**: they do the same by hand with
  [ZBrush polygroups](https://novedge.com/blogs/design-news/zbrush-tip-mask-to-polygroup-workflow-for-rapid-segmentation).
- **Outlines**: chart-like outlines are drawn in the shader from a distance field, antialiased with screen-space
  derivatives ([1](https://www.redblobgames.com/x/1730-terrain-shader-experiments/),
  [2](https://docs.kdab.com/kdgpu/unstable/wireframe_geometry.html)).

**What changed.**
- **Rib and scapula rule (trunk pass)**: the ribs, the costal cartilages and the lower 45% of the scapula lie
  under muscle on a living body, so they never name the skin (`covered`). The studio's lean waist brings the
  atlas's 8th–9th costal cartilages 5–7 mm under the skin. That left a bare notch of 283 points per side in the
  external oblique; the oblique now covers it. Over the scapula's blade the skin keeps its label, so the arms
  pass still shares it among the rotator cuff muscles.
- **Pubic rule (lower and trunk passes)**: the rectus abdominis ends at the pubic crest. On the sculpt that
  crest is the crease where the belly meets the bulge between the thighs. The atlas pelvis registers a few
  centimetres low there, so the crease is found on the sculpt: the deepest dip of the front midline profile
  above the atlas crest. Skin below it no longer carries the abs (`below_pubis`), so the bulge is bare clay, as
  on the charts.
- **`tools/muscle/borders.py`** redraws every border, after `group_lines.py`:
  - each muscle's skin becomes an indicator field, and the fields diffuse together for 80 steps (heat flow).
    Diffusion is weak across the sculpt's valleys (the minima rule);
  - the largest field wins at each point;
  - a per-muscle offset keeps every muscle's area within 2%;
  - small hand, foot and face muscles stay as they were;
  - specks join their neighbours, no muscle loses over 15%, and the right side mirrors the left.
- **`tools/muscle/cut_borders.py`** cuts the mesh along the borders:
  - the label indicators are smoothed, and every triangle on a border is split where the two fields are
    equal. A point sticking out past the curve (a stair tooth) keeps its muscle, but the cut hugs it;
  - the points on a cut are doubled, one copy per muscle, with the same position and normal. Shading stays
    seamless, while colours and the per-muscle meshes change exactly at the cut;
  - each point's exact distance to the nearest cut is stored in the surface's spare texture coordinate (u),
    for the outline;
  - no muscle gains or loses a region; only the line between them moves, by less than one edge.
- **`clay_pack.py`** gives every surface muscle chart colours, `mapColor` and `groupColor`:
  - a greedy graph colouring over the muscles that touch (by edge, or by a doubled point on a cut);
  - of the free colours, it picks the one most unlike the neighbours' (CIELAB);
  - the palette has 14 colours, each at least 21 CIELAB units from every other and well away from the clay;
  - both sides of a muscle and all its segments share a colour.

  The pack keeps the outline distance in each mesh's texture coordinates.
- **Web (`web/clay.html` Map button)**:
  - every muscle in its colour, or every training group ("Each muscle" / "Muscle groups");
  - a thin dark outline about two screen pixels wide at any zoom, drawn in the shader from the stored distance
    and the camera depth, with antialiased edges;
  - tapping a muscle shows its card and fades the rest toward the clay; with groups, a tap picks the whole
    group;
  - the ordinary highlight still feathers across the cut, because the doubled points are joined by zero-length
    edges;
  - `?view=map&by=group` opens the map directly.
- **iOS**: a palette button in the Atlas tool column (No colours / Each muscle / Muscle groups) tints every
  clay muscle mesh with its colour. A selection keeps its colour and the rest fades. Showing an exercise uses
  its own colours. The pack's meshes are cut along the smooth borders, so each colour ends on a clean line.
  iOS draws no outline yet: the distance is in the meshes' texture coordinates for a future surface shader. The
  iOS code is parse-checked only (no Xcode here).

**Result.**
- Total border length: 55.2 m → 51.5 m (left side). Share of border points in a groove: 36% → 40%. Separate
  muscle patches: 113 → 111.
- About 11,800 skin points changed muscle; every muscle is within 2% of its area.
- The cut adds 67,900 points (252,200 → 320,148) and 67,500 triangles. The pack grows from 13.6 MB to 14.9 MB,
  and the surface from 11.1 MB to 13.3 MB.
- **Checks**:
  - `testMuscleMapColours` checks every surface muscle's colours on the real pack: both sides match, and no
    two touching muscles (or groups) share one;
  - all 32 Swift tests pass;
  - web: the Map, Muscles and Exercises modes were checked in headless Chromium. A selection costs about
    60 ms of script.

### Fit man and fit woman (December 17)

The muscular studio body is a bodybuilder. Two more clay bodies now sit beside it, with the same work done on
each: every atlas muscle on the skin or as an x-ray mesh, group outlines, smooth cut borders, the muscle map
and the exercises.

**The bodies.**
- **Generation**: 3D AI Studio, a concept image (`gpt-image-2.5-flare`, 2:3) and then image-to-3D
  (`prism-3.1`), both under the paid plan (see the licence note above). The prompts ask for a smooth matte
  white clay store mannequin: a faceless egg head, a smooth doll-like groin, no clothing, subtle natural
  definition and no veins. The pose is the studio body's: relaxed and symmetrical, feet a little apart and
  turned out, arms away from the body, palms toward the thighs.
  - **Fit man**: "a natural everyday athletic build, like a recreational swimmer or someone who trains a few
    times a week, NOT a bodybuilder".
  - **Fit woman**: the same build "like a recreational runner", with "a smooth rounded modest bust with a
    perfectly smooth surface and no nipples (like a fiberglass store mannequin)".
- **Fit to the clay reference**: `build_body.sh` runs `ai_surface.py` on each model, then the region passes.
  Registration onto the posed clay reference is 1.0 mm median for both bodies (95%: 2.4 mm man, 2.2 mm woman).

**What changed.**
- **Symmetry (`ai_surface.py --symmetric`)**: all the labels assume a body whose right side mirrors its left
  about x = 0.001. The studio body is close to that; the new models are not (mirror gap 95%: 15 mm man,
  36 mm woman). Two steps fix that:
  - a rigid correction: the mirror image is fitted onto the body, and half its yaw, roll and sideways shift
    is undone, until the plane of symmetry is x = 0.001;
  - the body is registered onto its own mirror image (the same non-rigid registration), and every point
    moves halfway to its match.

  The mirror gap is now 0.02 mm median and 0.1 mm at 95% on both bodies. An earlier version pulled each point
  along its normal; it cracked the fingers, whose poses differ between the hands.
- **Pubic crease (lower pass)**: the crease is the deepest dip of the front midline above the atlas crest.
  The woman's front has no dip there, so the rule falls back to the sharpest bend (the profile against the
  mean of the points 3 cm above and below). Her crease is at y 0.914, and the mons is bare clay.
- **Twin specks (all passes)**: a skin patch too small to show goes to the x-ray view. Both sides now go
  together. Before, the fit man's left scalenus anterior (59 points) went to x-ray and the right stayed on the
  skin, then the border mirror erased the right.
- **Hidden muscles (lower pass)**: the external anal sphincter never names the skin (`hidden`). Its points go
  to the neighbours, and it is drawn in the x-ray view as on the other bodies. The rays reached it between
  the woman's buttocks; after the borders it held about 300 points per side.
- **One muscle map for every body (`clay_pack.py --shared`)**: the chart colours are chosen once over the
  muscles that touch on any body. So a muscle, or a group, has the same colour on all three, and no two that
  touch on any body share one. `build_clay.sh` re-packs every body this way at the end.
- **Per-body file names**: the iOS bundle is flat, so each body's pack has its own name:
  - `Assets/ClayStudio/body_clay.bxm` and `catalog_clay.json` (muscular);
  - `Assets/ClayFit/body_clay_fit.bxm` and `catalog_clay_fit.json` (fit man);
  - `Assets/ClayFitWoman/body_clay_woman.bxm` and `catalog_clay_woman.json` (fit woman).

  Each folder also holds the web viewer's files: `surface.bxm`, `surface_labels.*`, `deep.*` and
  `studio_muscles.json`.
- **`tools/muscle/build_body.sh`** runs the whole chain for one body, from the model to the installed files.
  `build_clay.sh` calls it for the muscular body and, when given, the fit man and the fit woman.
- **Web**: `web/clay.html` has a body switch (Muscular, Fit, Fit woman, Anatomical). It shows the bodies that
  are installed, and `?body=fit` or `?body=woman` opens one directly.
- **iOS**: the Atlas variant menu lists Muscular, Fit and Fit woman. Each loads its own pack, and every mode
  (muscles, groups, map, exercises) works the same on all three. The iOS code is parse-checked only (no Xcode
  here).

**Result.**
- On the skin / in the x-ray view: muscular 86 / 99, fit man 85 / 100, fit woman 86 / 99. Every muscle has
  both sides on every body. The small differences follow the build: the teres major shows on the muscular
  body and the fit man, the teres minor on the muscular body and the woman, and the scalenus anterior only on
  the woman.
- After the cut the surfaces have 316,716 points (fit man) and 316,647 (woman); the muscular body has 320,148.
  Their app packs are 15.7 MB and 15.6 MB; each folder is about 34 MB.
- One colouring covers the 87 muscles that reach the skin on any of the three bodies, and no colour differs
  between bodies. On the
  muscular body only the catalog's colours changed; its meshes are byte-identical.
- **Checks**:
  - the Swift tests run every pack test on all three bodies, and `testEveryBodyIsInstalled` checks each is
    there; all 33 pass;
  - web, in headless Chromium: each body loads in 2.3–3.0 s, the switch moves between them, the back squat
    lights the woman's thighs, and the Chest group highlights on every body. The only console messages are the
    software renderer's ReadPixels warnings.

### Muscle fibres: tap to zoom in and see how a muscle's fibres run (December 17)

Tapping a muscle now flies the camera in close and draws its fibres on it, in the direction they really run,
as on hand-drawn anatomy charts. The card says the same thing in words ("Fibres: fan-shaped, from the upper
ribs the fibres close to a tendon on the arm..."). This works on all three clay bodies, for the muscles on the
skin and for the x-ray muscles, in the web viewer and the iOS app.

**Research: how the fibres run in every marked muscle (`tools/muscle/data/fibres.json`).**
- One entry per muscle: all 185 the bodies mark (86 on the skin, 99 x-ray). Each gives:
  - the arrangement: parallel 106, unipennate 32, fan 28, bipennate 8, sheet 7, multipennate 3, circular 1;
  - the pennation angle (how far the fibres slant off the tendon);
  - the measured values with their study and the part measured;
  - one plain sentence for the card.
- **Angles**: the drawn angle is the mean of the adult studies (Ward 2009, 21 donors; Charles 2019, 10 living
  adults by diffusion MRI; Liu 2014 for the forearm; Kawakami 1993 for the triceps). The single 104-year-old
  donor (Ruggiero 2016) is used only where nothing else exists. Without a measurement the angle is the type's
  usual value (10° one-sided, 12° two-sided, 15° many-sided), and the entry is flagged `typical` (8 muscles).
- **Shapes**:
  - Brown 2011: the abdominal wall muscles are about 0°;
  - Leijnse 2008: the side deltoid is multipennate with 3–4 tendon sheets, and the front and back parts converge;
  - Kenhub, Physiopedia and GPnotebook: the trapezius's three fibre directions, the 180° twist of the chest and
    lat fibres, and the serratus slips.
- **Sheets**: muscles too thin to have a centre line follow a fixed direction on the body:
  - external oblique: down and toward the middle;
  - internal oblique: up and toward the middle;
  - transversus: straight across;
  - platysma: up and toward the middle;
  - external intercostals: down and forward round the chest;
  - internal and innermost intercostals: up and forward round the chest.
- `build_content.py` copies each sentence into `Content/content.json` (`muscles[].fibres`) and stops the build
  if a muscle has none.

**The fibre field on each body (`tools/muscle/fibres.py`, step 6 of `build_body.sh`, about 10 s per body).**
- **Fan muscles** (chest, lats, front and back deltoid, trapezius, gluteus maximus, serratus...): a Laplace field
  on the atlas muscle (Choi & Blemker 2013). Its value is 0 on the whole origin area and 1 on the whole
  insertion area, so the fibres converge from a wide origin onto a narrow tendon. The field's direction is
  carried onto the clay through the registration.
- **The other muscles**: the tangent of the muscle's centre line. The line is made of slice centres between
  the origin and the insertion, so long muscles follow their own curve (the sartorius crosses the thigh).
  - An earlier version used the Laplace field for every muscle. It ran sideways where an origin is a long strip
    (shin muscle 0.33 along its line of pull, teres minor 0.40).
  - Carrying the field's value instead of its direction made the front deltoid swirl.
- **On the skin**: the field is laid into the surface and smoothed. Two coordinates are then solved on each
  muscle, least squares on its own triangles:
  - one along the fibres;
  - one across them, which keeps one stripe per fibre bundle.
- **Slant**:
  - one-sided: the fibres slant at the muscle's angle from the side nearest the insertion;
  - two-sided: they slant from a seam down the middle (the rectus femoris "feather");
  - many-sided: they zig-zag in bands (side deltoid, soleus).
- **Output**: texture coordinates in tiles of the shared fibre texture (`Assets/Anatomy/fibre_albedo.png` and
  `fibre_normal.png`, 8 bundles per tile, 2.2 cm across and 7 cm along):
  - `fibres.bin` for the web viewer (half floats per point);
  - the app pack (`clay_pack.py` writes them as UVs, with tangents that follow);
  - `deep.bxm` (the x-ray meshes take the atlas mesh's fibre coordinates).

**Web (`web/clay.js`).**
- **Zoom**: a tap flies the camera in on the muscle, from the side that was tapped (or the side nearest the
  camera). The distance frames 95% of the muscle's points; the view looks at the muscle's own surface, so a
  side muscle is seen from the side. Other selections (groups, exercises) keep the full-body framing.
- **Fibres**: drawn on every highlighted muscle. The fibre texture darkens the grooves between bundles and adds
  relief with its normal map, whatever the highlight colour. In the map view only the selection shows its
  fibres. The x-ray muscles use the same texture.

**iOS.**
- `MaterialLibrary` has a `clayfibre` material: the highlight colour times the fibre texture, with the fibre
  normal map, tiling.
- `SculptureController.setTints(_:fibres:)` draws the highlighted clay muscles with it: the selection and its
  twin, a group, or an exercise's muscles. The map view shows fibres only on its focus; heat and recovery maps
  have none.
- A tap already flies to the muscle (`OrbitState.focus`, 1.9× its radius), close enough to see the bundles.
- `StructureSheet` shows the fibre sentence under what the muscle does.
- The iOS code is parse-checked only (no Xcode here). On the device the stripes will look a little softer than
  on the web, because RealityKit multiplies the colour by the texture without the web's extra darkening.

**Result.**
- **Coverage**: every muscle point has fibres on all three bodies (256,771 points on the muscular body, 244,640
  fit man, 248,054 woman), with none off the muscles. All x-ray meshes get fibre coordinates (197, 199 and 197).
- **Along the line of pull** (mean |cos| between the drawn fibres and the origin-to-insertion line):
  - non-fan muscles: median 0.95–0.97, and 90% score above 0.85;
  - fans: median 0.77–0.83, as expected since their fibres converge;
  - the lowest non-fans are the teres major (0.69) and the foot's little-toe abductor (0.69).
- **Checked by eye** on all three bodies against the chart the request came with:
  - the chest fans to the arm, and the lats sweep up and outward;
  - the upper traps run from the neck to the shoulder;
  - the outer obliques run down and in;
  - the middle quad is a feather with a central seam, and the shin muscle a herringbone;
  - the side deltoid shows chevrons, and the front deltoid's lines close onto the arm;
  - x-ray muscles (supraspinatus, psoas, small chest muscle) show their stripes through the clay.
- **Checks**:
  - Swift: 34 tests pass. The new `testFibreCoordinates` checks, on every body:
    - every muscle mesh has finite, non-flat fibre coordinates and tangents on its surface;
    - the drawn lines of the front thigh, shin, six-pack and sartorius run up and down;
    - every muscle has a fibre sentence.
  - Web, headless Chromium: the three bodies, the x-ray muscles and the map view load and zoom with no console
    errors.

### Explore: walk round the body and watch the muscles in the circle light up (December 17)

Asked for: a zoomed-in view where you move 360° round the body and up and down it, with a fixed area in the
middle of the screen. Only the muscles inside that area are coloured, like a colour-coded anatomy chart (the
"Overhead Press" chart the request came with: grey stone with fibres, the worked muscles each in its own colour,
and a legend). As the camera moves, muscles come into the area and light up, and the ones that leave fade back
to grey. This replaces the x-ray and peel ideas from the view portfolio, which were not wanted.

**What you see** (web: the "Explore" mode button; iOS: the scope button in the tool column, clay bodies only).
- The camera comes in close, at the chest, from the side it was on. The circle holds about 20 cm of the body.
- The whole body turns grey stone with faint fibres. The muscles in the circle take their colour with full
  fibres, a thin outline and a soft glow; on the web they fade in and out over a quarter of a second.
- A legend lists the muscles in the circle, the biggest first: colour, everyday name and what it does. Both
  sides of a muscle are one row and one colour, as on a chart. Tapping a row opens the muscle's card.
- **Moving**:
  - drag sideways: walk all the way round the body;
  - drag up and down: move along the body, which stays under the finger;
  - pinch or scroll: come closer or step back;
  - two fingers, the right mouse button or shift-drag: shift the view;
  - arrow keys and +/- on the web.
- **Tap a muscle**: it comes to the middle of the circle, seen square on, and its card opens.
  - An arm or a leg becomes the line the camera turns round, so you can walk round the limb.
  - On the trunk the line stays inside the body, behind the tapped point.
  - "Back to the middle" (iOS: the scope button, or a double tap) returns to the middle of the body.
- **Below the hips** the camera turns round one leg, the one on its side, instead of the gap between the legs.
  It changes leg once it is well round on the other side. The hips are the top of the inner-thigh muscles
  (51% of the height on all three bodies).
- Leaving Explore glides the camera back out to the whole body.

**What is in the circle.**
- A muscle comes in when it covers 4.5% of the circle, or 1% when most of what shows of it near the circle is
  inside (a small muscle). It stays until it drops below 2.5% (0.6% for a small one), so muscles at the edge
  do not flicker. At most 8 are lit, the biggest first.
- **Web** (`web/clay.js`): an ID pass. The surface is drawn again from the same camera into a small picture
  (about 40,000 pixels) with each muscle's label number as its colour, and read back about ten times a second
  while the camera moves. Only visible pixels count, so the far side of the body never lights. The weights live
  in a one-row texture (one texel per label) that the shader reads.
- **iOS** (`BodyXCore/Explore.swift`, `ExploreSamples`): points every 1.2 cm over the surface muscles and the
  bare skin (12,000–17,000 per body). They are projected into a grid round the circle, and each cell keeps the
  nearest point (a small depth buffer). Points facing away are skipped, and each point also fills the cells
  round it so the near surface has no holes. It runs off the main thread in 1–2 ms (debug build), against
  about half a second for the same grid of exact rays through the mesh picker.
- **Colours**: each muscle keeps its map colour unless a muscle already in the circle has one like it. The map
  only keeps touching muscles apart, and here an arm can sit in front of the trunk (the brachialis and the outer
  oblique share a green). Otherwise it takes the chart colour furthest from those in use. A muscle keeps its
  colour while it stays in the circle.

**Code.**
- **Web**:
  - `web/clay.js`: the explore section (the ID pass, focus, legend, camera, gestures), and shader changes (the
    `lid` attribute, `uFocus`, `uStone`, `vFCol`);
  - `web/clay.html`: the mode button, the circle, the legend, and the phone layout. On a phone the card opens
    over the legend and closes as you walk on; the title now has its own row, so four mode buttons fit.
- **Shared** (`Packages/BodyXCore/Sources/BodyXCore/Explore.swift`):
  - `ExploreRig`: the body's height, trunk middle, hips and leg middles; the camera; clamping; the glide;
    centring on a tapped point;
  - `ExploreProbe` and `ExploreSamples`: the grid round the circle;
  - `ExploreFocus`: what is in the circle, with the in/out thresholds;
  - `ExploreColours`: colours told apart.
- **iOS**:
  - `SculptureController`: explore camera, gestures, probe and a dark background;
  - `AppModel.exploring`: the legend rows by everyday name, stone tints with fibres on every surface muscle,
    and the bare skin tinted stone too;
  - `ExploreOverlay`: the circle, the darker surround, the header and the legend;
  - `AtlasView`: the tool button. Explore ends when the atlas screen goes, because other screens share the
    sculpture.

**Checks.**
- **Swift**: 39 tests pass. The new `ExploreTests` run on all three bodies:
  - the trunk middle, the hips (40–60% of the height) and each leg's middle on its own side;
  - the circle from the front lights the chest and no back muscle; from behind it lights the lats or traps and
    no front muscle; from the left it lights the left side deltoid and no right shoulder or back muscle; behind
    the left calf it lights the calf;
  - the fast probe agrees with exact rays on the chest;
  - the thresholds (in at 4.5%, stays at 3%, out below 2.5%, a small muscle in at 1%, at most 8);
  - colours: two muscles with the same map colour get colours more than 95 apart (RGB), and a muscle keeps its
    colour;
  - a tap on the biceps turns the camera round the arm, and a tap on the chest keeps the trunk.
- **Web, headless Chromium** (no console errors besides the GPU's read-back notice):
  - eight places on each body (chest, front and side shoulder, back, abs, thigh, back of the calf, traps from
    above) light the expected muscles;
  - a mouse drag round to the side, a tap on the shoulder (front, side and rear deltoid with the traps, as on
    the chart), the scroll wheel, the legend, and switching to Muscles and Map and back all work;
  - phone size (390×844) works with a touch drag, a two-finger pinch and a tap, with no sideways scrolling.
- **iOS** is parse-checked only (no Xcode here). RealityKit swaps materials at once, so on iOS muscles switch
  colour without the web's fade.
