# OpenSim musculoskeletal models as an attachment reference

Researched 2026-12-12. Files here:

- `opensim/*.osim` are four model files from the `opensim-org/opensim-models` GitHub repository, pinned to commit `d9b05d470b1a481c222372c85b75772faf8f7792` (2025-11-05). They were fetched from `raw.githubusercontent.com` with no login.
- `opensim/Rajagopal_README.txt` is the README that sits next to the Rajagopal models in that repository.
- `opensim_attachments.json` is the output of `../opensim_attachments.py` (standard library only). To regenerate it, run `python3 tools/muscle/opensim_attachments.py`. To print one muscle, add `--show bflh_r`.

| File | Model | Muscles | sha256 (first 12) |
|---|---|---|---|
| `Rajagopal2016.osim` | Rajagopal et al. 2016 full body | 80 (40 per leg; the trunk and arms use torque actuators) | `3f5c5f23e486` |
| `RajagopalLaiUhlrich2023.osim` | Rajagopal + Lai 2017 + Uhlrich 2022 | 80 (updated knee and hip-abductor paths) | `8f30d0b64750` |
| `FullBodyModel_Hamner2010_v2_0.osim` | Hamner 2010 running model | 92 (86 leg + erector spinae and both obliques; arms have no muscles) | `cb854785d780` |
| `arm26.osim` | OpenSim "Arm26", reduced from Holzbaur 2005 | 6 (TRIlong/lat/med, BIClong, BICshort, BRA) | `e2224d0044eb` |

**None of these files has a deltoid, pectoralis major, rotator cuff, latissimus, forearm or hand muscle.** Only the Holzbaur 2005 model and its MoBL-ARMS descendant include them; see the licence notes below.

## Licences

The OpenSim software is Apache 2.0, which does not cover the models. `opensim-core/NOTICE` (https://github.com/opensim-org/opensim-core/blob/main/NOTICE) ends with:

> "If you use plugins, models, or other components contributed by your fellow researchers, you must acknowledge their work as described in the license that accompanies each of these files."

The OpenSim documentation page "License for OpenSim 4.0 and Later" (https://opensimconfluence.atlassian.net/wiki/spaces/OpenSim/pages/53086437) says, according to a search snippet, that models, examples and plug-ins carry their own custom licences. A snippet from the OpenSim 3.0 release notes says most bundled models use CC BY 3.0. This session could not open either page.

The `opensim-org/opensim-models` repository has **no LICENSE file**. `LICENSE` and `LICENSE.txt` return 404, and the README only says the models are "distributed with the OpenSim application". Licences therefore have to be traced per model.

Network limits during this research: `simtk.org` and `opensimconfluence.atlassian.net` are blocked by this session's network policy (proxy 403 / DNS refusal). As a result, **no SimTK licence page was read first-hand**. Licence lines marked *secondary* below come from an unofficial third-party compilation, https://github.com/skizzy1986/SplitIQ/issues/434. That issue says it copied each project's public "View License" text on 2026-12-01 without logging in, and that the SimTK downloads themselves need a SimTK login. Someone with SimTK access should check these lines before relying on them.

| Model | Where | Licence | Status | Commercial use / redistribution of derived data |
|---|---|---|---|---|
| Rajagopal 2016, `full_body` | https://simtk.org/projects/full_body, downloads https://simtk.org/frs/?group_id=773; GitHub copy in opensim-models | **MIT**, "Copyright (c) 2015, Stanford University". The `.osim` file itself has only `<credits>`/`<publications>` and no licence text. | secondary | Allowed under MIT. The copyright and permission notice must go with "all copies or substantial portions". Cite Rajagopal et al. 2016. |
| Lai 2017, `model-high-flex` (part of RajagopalLaiUhlrich2023) | https://simtk.org/projects/model-high-flex, https://simtk.org/frs/?group_id=1302 | MIT, "Copyright (c) 2016, Stanford University" | secondary | As above. |
| Uhlrich 2022, `fbmodpassivecal` (part of RajagopalLaiUhlrich2023) | https://simtk.org/projects/fbmodpassivecal, https://simtk.org/frs/?group_id=2044 | MIT, "Copyright (c) 2020, Stanford University" | secondary | As above. |
| Hamner 2010 | https://simtk.org/projects/runningsim; GitHub copy in opensim-models | **unknown**: no licence text in the file or the repository | not checked | Use only as an internal cross-check until the licence is confirmed. Do not ship anything derived from it. |
| Arm26 | opensim-models `Models/Arm26/arm26.osim` | In-file `<credits>`, quoted: "The OpenSim Development Team (Reinbolt, J; Seth, A; Habib, A; Hamner, S) adapted from a model originally created by Kate Holzbaur (11/22/04) License: Creative Commons (CCBY 3.0). You are free to distribute, remix, tweak, and build upon this work, even commercially, as long as you credit us for the original creation. http://creativecommons.org/licenses/by/3.0/" | **verified** (in the file) | Allowed with attribution. CC BY material can go into a CC BY-SA 4.0 work. |
| Holzbaur 2005 upper limb, `up-ext-model` (50 muscle compartments: shoulder, elbow, forearm, wrist, thumb, index) | https://simtk.org/projects/up-ext-model, https://simtk.org/frs/?group_id=324 | **BSD 3-Clause**, "Copyright (c) 2005, Stanford University and VA Palo Alto Health Care System". Use "must be acknowledged in all publications, presentations, or documents" by citing Holzbaur, Murray & Delp 2005, Ann Biomed Eng 33:829-840. | secondary; **not downloaded**: SimTK only, blocked here, needs a SimTK login | BSD-3 allows commercial use. Keep the notice and the citation, and do not suggest endorsement. This is the model needed for deltoid, pectoralis major, rotator cuff, latissimus, forearm and hand muscles. |
| MoBL-ARMS (Saul 2015, McFarland 2019), `upexdyn` | https://simtk.org/projects/upexdyn, https://simtk.org/frs/?group_id=657. The licence text is reproduced verbatim in the README of https://github.com/CEINMS-RT/UpperLimbModel (commit 459e2eb), which also hosts `MOBL_ARMS_41.osim` | "The MoBL-ARMS upper limb model has been open sourced **solely for non-commercial purposes** (including research, academic, evaluation and personal uses) under the BSD 3-Clause License ... By downloading or using this software, you ... (2) acknowledge that your use of this software is non-commercial and **commercial use requires a commercial license**". Copyright 2014-present NC State, Northwestern, RIC, Valparaiso, Wake Forest, Stanford, VA HCS. | verified via the GitHub copy | **Not allowed for commercial use.** BodyX is distributed commercially (see `LICENSE-ANATOMY.md`), so this model was deliberately not downloaded into the repo or parsed. Do not use it. |
| Thoracoscapular shoulder (Seth 2019) | https://simtk.org/frs/?group_id=1708 | CC BY 4.0, "Copyright (c) 2019, Stanford University and the authors" | secondary; no GitHub copy found | Allowed with attribution. The shoulder-girdle muscles (trapezius, serratus anterior, rhomboids, levator scapulae, pectoralis minor, deltoid, rotator cuff and so on) would be a good permissive source once someone has SimTK access. |
| MyoSim / MyoSuite (MuJoCo) | https://github.com/MyoHub/myo_sim | The repository is Apache-2.0. However, MyoArm is "derived from the MoBL upper-extremity OpenSim model", so the non-commercial restriction carries over. MyoLeg is derived from Rajagopal. | verified (READMEs) | Avoid MyoArm for commercial use. MyoLeg adds nothing beyond Rajagopal. |

### Can derived data be redistributed commercially?

- **Rajagopal family (MIT, secondary) and Arm26 (CC BY 3.0, verified): yes, with attribution.** If attachment data derived from them ever ships, for example as corrected attachment areas, add a credit line and the MIT notice to `LICENSE-ANATOMY.md` and cite the papers. Using them only as an internal QA reference creates no distribution obligation.
- **Hamner (unknown):** internal cross-check only, until its licence is confirmed.
- **MoBL-ARMS and MyoArm: no.**
- **Holzbaur 2005 (BSD-3, secondary): yes**, once someone with a SimTK account downloads it and confirms the licence text.
- Bare coordinates of anatomical landmarks may not be copyrightable in some jurisdictions. Do not rely on that, and keep the attributions. This is not legal advice.

## Frame and pose conventions (OpenSim 4.x, all four files are `Version="40000"`)

- **Units:** metres, radians, kg (`<length_units>meters</length_units>`).
- **Ground frame:** +X anterior, +Y superior (gravity is `0 -9.80665 0`), +Z to the subject's **right**. The frame is right-handed.
- **Body frames:** each muscle path point is stored as `<location>` in the frame named by `<socket_parent_frame>` (always `/bodyset/<body>` in these files). Joints connect bodies through `PhysicalOffsetFrame`s with `<translation>` and an `<orientation>` given as body-fixed X-Y-Z Euler angles.
  - A `CustomJoint`'s `SpatialTransform` applies rotation1 · rotation2 · rotation3 as body-fixed rotations about the given axes, plus Σ translation_i · axis_i in the parent offset frame. This was checked against Simbody's `FunctionBasedImpl` and is what the script implements.
  - `SimmSpline` is the Forsythe-Malcolm-Moler cubic spline. The script ports OpenSim's `SimmSpline::calcCoefficients`, so cubics are reproduced exactly.
- **Default pose:** every coordinate is at its `<default_value>`. All are 0 except Rajagopal's `pelvis_ty = 0.94`, which stands the model with its feet on the floor (y ≈ 0). Hamner leaves the pelvis at the ground origin, so its feet sit at y ≈ -0.93. In this pose the model stands upright: hips, knees and ankles are neutral, the lumbar spine is neutral, the arms hang at the sides (`arm_flex/add/rot = 0`) and the elbows are straight.
  - `pro_sup = 0` is the end of a 0–90° range. In this model family that should be the supinated, palms-forward anatomical position, but check it against the radius and hand meshes before relying on it.
  - In the default pose **every body frame is aligned with ground**: the largest |R - I| is 0.0011, on the patella. So body-frame offsets read directly as anterior (+X), superior (+Y) and right (+Z).
- **Left-side bodies are not mirrored frames.** +Z still points to the subject's right, so left-side points have negative Z. Every `_l` muscle in Rajagopal and Hamner is the exact mirror (x, y, -z) of its `_r` partner.
- **Body origins (from the joint offsets and checked against muscle landmarks in the JSON):**
  - `pelvis`: midline, close to the midpoint between the two ASIS. The sartorius origin is about 1.5–2 cm posterior and 10–12 cm lateral.
  - `femur`: hip joint centre, i.e. the femoral head centre. In Rajagopal it sits at (-0.056, -0.079, ±0.077) in the pelvis frame.
  - `tibia`: knee joint centre, about 0.40 m below the hip.
  - `patella` (Rajagopal only): patellar centre. Its position is a spline function of knee angle.
  - `talus`: ankle joint centre, between the malleoli, 0.40 m below the knee.
  - `calcn`: posterior-inferior heel. This body is the whole foot apart from the toes.
  - `toes`: MTP joint line.
  - `torso`: lumbosacral (back) joint. This body is the whole trunk: lumbar and thoracic spine, ribs, **scapulae and clavicles**, and head (meshes `hat_*`).
  - `humerus`: glenohumeral centre.
  - `ulna`: elbow centre.
  - `radius`: proximal radius.
  - `hand`: wrist centre.
  - Arm26: `base` (thorax, clavicle, scapula and skull) is welded 0.8 m above ground. `r_humerus` starts at the glenohumeral centre. `r_ulna_radius_hand` is the whole forearm plus hand.
- **Size:** a generic, unscaled adult. Total mass is 75.3 kg (Rajagopal) and 75.2 kg (Hamner).
- **Geometry:** the `.vtp` meshes named under each body's `geometry` entry in the JSON are in the body frame. Their scale is 1, except for the hand bones in Rajagopal and Hamner, which are drawn at 0.85 (`scale_factors` in the JSON). They live in the opensim-models `Geometry/` folder (330 files) and were **not downloaded**. They would be the natural targets for registering each OpenSim bone to the corresponding BodyX atlas bone (ICP or landmarks) before comparing attachment points. Check the licence of the geometry before using it for anything beyond internal QA.

## What "origin" and "insertion" mean in the JSON

- `origin` is the **first** path point and `insertion` the **last**. OpenSim paths run proximal to distal, which matches the anatomical origin and insertion for limb muscles.
  - **Trunk muscles are the exception.** Hamner's `extobl`, `intobl` and `ercspn` run from pelvis to torso, so their "origin" is the inferior attachment, which is anatomically the external oblique's insertion.
- Each OpenSim compartment has **one point** where the real muscle attaches over an **area**. Compare a point against the atlas attachment patch by asking whether it lies on or near the patch. Do not compare it centroid to centroid.
- Points between the first and last are via points, not attachments. Wrap objects (cylinders and ellipsoids, listed under `wrap_objects`) also shape the path. Conditional points (26, all in Hamner) are flagged with their coordinate range and whether they are active at the default pose. Moving points (8, Hamner's quadriceps insertions on the tibia, standing in for the missing patella) are evaluated at the default pose.
- Several end points are modelling simplifications, not bone attachments:
  - Quadriceps (`recfem`, `vas*`) end on the **tibia** (tibial tuberosity, through the patellar ligament). In Rajagopal they pass via the patella.
  - Gastrocnemius and soleus end on the calcaneus (Achilles tendon).
  - Long toe muscles (`edl`, `ehl`, `fdl`, `fhl`) end on `toes`.
  - Psoas starts on the **pelvis** body at about L5 level, because there are no separate lumbar vertebra bodies.
- `location` is in metres in the body frame. `location_in_ground_default_pose` is the same point after forward kinematics in the default pose. Use it for whole-body overlays only after a similarity registration to the BodyX skeleton, since OpenSim's proportions and BodyParts3D/Z-Anatomy proportions differ.

## Mapping OpenSim names to anatomical names

OpenSim actuator names are terse model-specific abbreviations with side suffixes (`_r` / `_l`), or with no suffix in the right-arm-only models (Arm26 `BIClong`). One anatomical muscle is often split into numbered compartments, and some actuators lump several muscles together. A hand-made mapping table is needed. Here is a starting point:

| OpenSim (Rajagopal / Hamner) | Anatomical muscle |
|---|---|
| `glmax1/2/3` / `glut_max1/2/3` | Gluteus maximus, superior / middle / inferior portions |
| `glmed1/2/3` / `glut_med1/2/3` | Gluteus medius, anterior / middle / posterior |
| `glmin1/2/3` / `glut_min1/2/3` | Gluteus minimus, anterior / middle / posterior |
| `addbrev` / `add_brev` | Adductor brevis |
| `addlong` / `add_long` | Adductor longus |
| `addmagProx/Mid/Dist/Isch` / `add_mag1/2/3` | Adductor magnus, adductor part split proximal to distal; `Isch` is the ischiocondylar ("hamstring") part |
| `bflh` / `bifemlh` | Biceps femoris, long head |
| `bfsh` / `bifemsh` | Biceps femoris, short head |
| `semimem`, `semiten` | Semimembranosus, semitendinosus |
| `grac`, `sart` / `sar`, `tfl` | Gracilis, sartorius, tensor fasciae latae |
| `iliacus`, `psoas` | Iliacus, psoas major |
| `piri` / `peri` | Piriformis |
| `recfem` / `rect_fem` | Rectus femoris |
| `vaslat`, `vasmed`, `vasint` / `vas_lat`, `vas_med`, `vas_int` | Vastus lateralis, medialis, intermedius |
| `gasmed`, `gaslat` / `med_gas`, `lat_gas` | Gastrocnemius medial, lateral head |
| `soleus` | Soleus |
| `tibant`, `tibpost` / `tib_ant`, `tib_post` | Tibialis anterior, posterior |
| `perlong`, `perbrev` / `per_long`, `per_brev`, `per_tert` | Fibularis (peroneus) longus, brevis, tertius |
| `edl`, `ehl`, `fdl`, `fhl` / `ext_dig`, `ext_hal`, `flex_dig`, `flex_hal` | Extensor digitorum longus, extensor hallucis longus, flexor digitorum longus, flexor hallucis longus |
| Hamner only: `pect`, `quad_fem`, `gem` | Pectineus, quadratus femoris, **gemelli (superior and inferior lumped)** |
| Hamner only: `ercspn`, `intobl`, `extobl` | **Erector spinae (iliocostalis, longissimus and spinalis lumped)**, internal oblique, external oblique |
| Arm26: `BIClong`, `BICshort` | Biceps brachii long head, short head |
| Arm26: `TRIlong`, `TRIlat`, `TRImed` | Triceps brachii long, lateral, medial heads |
| Arm26: `BRA` | Brachialis |
| Holzbaur 2005 / MoBL (not in data): `DELT1/2/3` | Deltoid clavicular (anterior), acromial (middle), spinal (posterior) |
| Holzbaur (not in data): `PECM1/2/3` | Pectoralis major clavicular, sternal and costal (rib) parts |
| Holzbaur (not in data): `LAT1/2/3`, `SUPSP`, `INFSP`, `SUBSC`, `TMIN`, `TMAJ`, `CORB` | Latissimus dorsi (thoracic, lumbar, iliac parts), supraspinatus, infraspinatus, subscapularis, teres minor, teres major, coracobrachialis |
| Holzbaur (not in data): `ANC`, `SUP`, `BRD`, `PT`, `PQ`, `ECRL`, `ECRB`, `ECU`, `FCR`, `FCU`, `PL`, `FDS*`, `FDP*`, `EDC*`, `EDM`, `EIP`, `EPL`, `EPB`, `FPL`, `APL` | Anconeus, supinator, brachioradialis, pronator teres, pronator quadratus, wrist extensors and flexors, palmaris longus, finger and thumb muscles (per-digit compartments) |

Problems to expect when joining this to BodyX's Z-Anatomy/BodyParts3D muscle names:

1. **One-to-many and many-to-one.** Compartments (`glmax1-3`, `addmag*`, and the Holzbaur `DELT1-3` and `PECM1-3`) map to one atlas muscle, or to atlas sub-parts where the atlas splits them. Lumped actuators (`gem`, `ercspn`) map to several atlas muscles.
2. **Gaps.** No model here has obturator internus or externus, popliteus, plantaris, quadratus lumborum, rectus abdominis, transversus abdominis, the deep back muscles, any neck, scapular or shoulder muscle, or the forearm and hand.
3. **Segments do not match bones.** `torso` includes the scapula, clavicle, ribs and spine. `calcn` is the whole foot apart from the phalanges. `hand` is carpals, metacarpals and phalanges together. An attachment's `body` therefore has to be mapped to an atlas bone by a nearest-bone test after registration, not by name.
4. **Origin/insertion direction** differs from anatomy for trunk muscles (see above).
5. **Side naming:** `_r`/`_l` suffixes, versus right-side-only models without suffixes (Arm26, Holzbaur, MoBL).
6. **Scale and posture:** a generic 75 kg adult in OpenSim's default pose, against BodyX's athlete in its own pose. Register per bone before measuring distances.

## Blocked or not done

- `simtk.org` is blocked in this session, so none of the SimTK licence pages could be read first-hand, and none of the SimTK-only models could be fetched. That includes Holzbaur 2005, the thoracoscapular model and the original `full_body` package. The secondary source also says SimTK downloads need a login. Per instructions, nothing was signed up for and the block was not worked around.
- The MoBL-ARMS `.osim` is publicly on GitHub, but its non-commercial licence rules it out for BodyX, so it was not downloaded into the repo.
- OpenSim `.vtp` bone meshes were not downloaded. They would be needed to register OpenSim bones to the atlas.
