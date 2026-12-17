# BodyX exercise research — progress log

Started 2026-12-13. Sources verified on Europe PMC (REST API). Files: `exercises/<id>.json`, `studies.json`, `index.json`.

## Method
- Every study is pulled from its Europe PMC record (title, authors, journal, year, DOI/PMID/PMCID copied from the record).
- Numbers only from abstracts or open-access full text; `source_of_numbers` says which.
- Per-phase levels without angle-resolved data are `expert` (no number) or `none`.
- Every exercise file has a top-level `plain` block (everyday language for the app: summary, phase names, rom text, hardest point, 2-4 findings, 0-5 tips, evidence sentence). Each claim keeps its study ids; technical fields are unchanged and stay the evidence base.

## Log
- overhead-press: done (12 studies). No angle-resolved EMG for the barbell press exists; phases are biomechanical.
- barbell-bench-press: done (15 studies). Saeterbakken 2021 table 2 gives full %MVIC set.
- back-squat: done (12 studies). Park 2026 tables give %MVIC by depth; Larsen 2021 phase directions.
- deadlift: done (7 studies). Hanen 2025 tables give phase-specific (lift-off->knee, knee->lockout) task-normalised EMG, ROM, moments.
- romanian-deadlift: done (7 studies). No phase-resolved EMG exists.
- barbell-row: done, low confidence (3 studies) — standing row EMG mostly qualitative.
- pull-up: done (Youdas 2010 ranges + activation sequence). lat-pulldown: done (7 studies).
- hip-thrust: done (6). incline-dumbbell-press: done (7). dumbbell-lateral-raise: done (6).
- bulgarian-split-squat: done, moderate confidence (3 studies). Lean/stride variations only; no phase-by-angle EMG.
- leg-press: done (4 studies). Kinoshita 2026 hypertrophy by ROM; EMG by foot position.
- seated-cable-row: done (4 studies). Lehman 2004 table 1 isometric %MVC; Padovan 2025/2026b HD-sEMG grip/scapula comparisons (figures only). lat-pulldown updated with Lehman 2004 (8 studies).
- chest-dip: done, moderate (2 studies, one lab). McKenzie 2022b table 1 ROM, table 2 bottom-position activation as % of task peak; no %MVIC.
- push-up: done, moderate (7 studies). Lin 2026 table 1 %MVIC at 5 body angles; hand width and training trials from abstracts.
- chin-up: done, moderate (3 studies; abstract ranges from Youdas 2010).
- barbell-curl, hammer-curl, preacher-curl, incline-dumbbell-curl: done (Uysal 2026 table 1-2 %MVIC by phase; Chen 2026 isometric torque by angle; hypertrophy trials for shoulder angle and ROM). Hammer and incline curls low confidence (no direct EMG study).
- overhead-cable-extension (moderate), rope-pushdown (low), skull-crusher (low), close-grip-bench-press (moderate): done. Maeo 2023 overhead vs neutral MRI; Kholinne 2018 model; Saeterbakken 2021 table 2 narrow grip. No pushdown or skull-crusher EMG study in Europe PMC.
- walking-lunge (moderate; Escamilla 2025 tables 1-2 phase %MVIC, Song 2023 split-squat ROM), step-up (low; Muyor 2020 ranks only), standing-calf-raise and seated-calf-raise (moderate; Kinoshita 2023 MRI, Kassiano 2023 ROM): done.
- face-pull (low; no EMG study, Zhu 2025 OpenSim rear-delt force), cable-external-rotation (moderate; Sung 2026 table 2 fine-wire %MVIC by abduction angle): done.
- wrist-curl, reverse-wrist-curl: partial (no studies found; expert anatomy only).
- dumbbell-bench-press, machine-chest-press, seated-dumbbell-press, cable-lateral-raise (moderate) and front-raise (low): done from Saeterbakken 2011/2013, Luczak 2013 table 3, Coratella 2020/2020b, Larsen 2025, Abelleira-Lamela 2024.
- front-squat, leg-extension, lying-leg-curl (moderate); seated-leg-curl, nordic-curl (high; MRI training trials); good-morning (low), back-extension (moderate): done.
- upright-row (low), kettlebell-swing (low), prone-y-raise (moderate; Song 2026 table 2), plank (moderate; Saglam 2026 table 2), serratus-punch and push-up-plus (moderate; Castelein 2016), lying-leg-raise (moderate; Juan 2024 review): done.
- bulgarian-split-squat updated with Song 2023 / Escamilla 2025 stance-length variations.

## Status at stop (2026-12-14)
- 52 of 100 library exercises have files: 39 done (moderate/high confidence), 13 partial (low confidence). 48 todo; `index.json` lists verified studies that already cover some of them.
- 133 studies in `studies.json`, all verified on Europe PMC and all cited by at least one exercise file.
- Not started: most core work (side plank, Pallof, ab wheel, dead bug, cable crunch, hanging raises), hip/foot rehab exercises, neck, breathing, the new hand/forearm items, cable flys, rows (chest-supported, single-arm), shrug, straight-arm pulldown, Arnold press, reverse pec deck, single-leg RDL, farmer's carry, and all `in_library: false` candidates (listed in `index.json` with reasons).

## Plain-language backfill, brief part 1 (2026-12-17)
- `plain` block added to all 52 existing files. Each block is checked by a script: it rejects jargon (EMG, MVIC, flexion/extension, Latin muscle names, %, degrees...) and author names, enforces word limits, requires one phase name per phase id and one rom line per rom row, and allows only study ids that exist in studies.json.
- No errors found in the technical fields while writing them, so no technical field was changed.
- Exception to the schema: wrist-curl and reverse-wrist-curl have no studies, so their 2 findings are anatomy-based with `"studies": []`. The text says plainly that no study has measured them.
- skull-crusher and front-raise: `hardest` has `"studies": []`. These sticking points are mechanics, not measured, and the text says so.
- The exercise names "Overhead Cable Extension" and "Back Extension" are kept as names. In the plain text they are described as "arms overhead" and "a slanted bench".

## New library exercises, brief part 2 (from 2026-12-17)
- Europe PMC search was down (HTTP 503) at the start. Records were checked with the article endpoint (`/rest/article/MED/<pmid>`). PMIDs were found from the reference lists of verified papers.
- side-lying-hip-abduction (high; DiStefano 2009, McBeth 2012, Kim 2026, Bolgla 2005, Philippon 2011), clamshell (high; Selkowitz 2013 + same set), lateral-band-walk (moderate; Selkowitz 2013, DiStefano 2009, Cambridge 2012), hip-hitch (moderate; Ganderton 2017, Bolgla 2005), seated-hip-external-rotation (low; Hodges 2014, Giphart 2012, no direct study): done, with plain blocks.
- Conflict with the app cue for side-lying abduction ("turn the toes slightly up to bring in the deep hip muscles"). McBeth 2012 found that turning the hip out makes TFL (71%) and the hip flexors more active than gluteus medius (53%). Kim 2026 (MRI) found that it also raises deep rotator and gluteus minimus activity. Both are recorded.
- short-foot (moderate; Gooding 2016 MRI, Jung 2011, Mulligan 2013, Kim 2013), toe-spread (moderate; Gooding 2016, Kim 2013/2015, Fraser 2019), towel-toe-curl (low; Jung 2011 toe curl only): done, with plain blocks.
- cable-hip-abduction (low; Moore 2020 meta-analysis, Bolgla 2005; no cable study): done. Moore 2020 also added to hip-hitch, lateral-band-walk and side-lying-hip-abduction.
- straight-arm-pulldown (low; Teixeira 2022 isometric, Marchetti 2011 pullover, Di Fonza 2026 review; the only direct study, Muyor 2022 Appl Sci, is not indexed in Europe PMC): done.
- chest-supported-row (low; Fischer 2025 prone row ROM, Saeterbakken 2015 machine vs free-weight trunk EMG), single-arm-dumbbell-row (low; Saeterbakken 2015 and Fenwick 2009, trunk muscles only): done.
- cable-hip-flexion (low; Juan 2024 review, standing hip flexion holds): done.
- side-plank (high; Horsak 2017, Juker 1998, Garcia-Vaquero 2012, Calatayud 2017, Ekstrom 2007, Imai 2010), bird-dog (moderate; Stevens 2007, Garcia-Vaquero 2012, Ekstrom 2007, Imai 2010), ab-wheel-rollout (moderate; Escamilla 2006/2006b on wheel-type devices, Calatayud 2017), hanging-knee-raise (moderate; Escamilla 2006b with arm straps, Andersson 1997, Juan 2024): done, with plain blocks. These PMIDs came from the reference lists of Martuscello 2013, Moreno-Navarro 2024 and Ekstrom 2007.
- single-leg-box-squat (moderate; Mausehund 2019, DiStefano 2009, Muyor 2020; no box used in the studies), single-leg-rdl (low; DiStefano 2009 only so far): done.
