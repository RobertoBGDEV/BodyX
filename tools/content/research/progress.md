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

## Status at stop (2026-12-14, superseded by the part 2 status below)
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
- side-plank-hip-abduction (moderate; Boren 2011, found via Moore 2020 reference list and checked on Europe PMC, PMID 22034614; Garcia-Vaquero 2012, Ekstrom 2007): done. Boren 2011 also added to single-leg-box-squat (single-limb squat 82% / 71% peak MVIC).
- cable-crunch (low; no direct study found while search was down; Sundstrup 2012 elastic-resisted crunch vs crunch machine, Escamilla 2006 JOSPT and Phys Ther): partial.
- wrist-curl, reverse-wrist-curl (retried as asked): still no EMG, range-of-motion or muscle-size study of either exercise. Found two training studies through the Lopez 2025 reference list and checked both on Europe PMC: Szymanski 2004 (PMID 15320673, randomised, 43 high school players: adding wrist and forearm work raised 10RM barbell wrist flexion and extension more than full-body training alone, grip no different) and Lopez 2025 (PMID 41179464, 14 pitchers, 8 weeks, open full text: wrist curl 4.5 to 10.2 kg, reverse wrist curl 4.5 to 8.0 kg; girth rose in both arms). Added as takeaways, one variation and new plain findings. Muscle entries stay anatomy-based, so both stay partial (low) and their "evidence" lines say so.
- dumbbell-pronation-supination (moderate; Gordon 2004 fine-wire EMG, Haugstvedt 2001 cadaver torque, O'Sullivan 2002 sEMG, Szymanski 2004, Lopez 2025; PMIDs found by guessing from the app's citations and reference lists, each checked on the Europe PMC article endpoint). The app's Basmajian & Travill 1961 papers (Anat Rec) could not be found without search, so they are not used.
- hanging-leg-raise (low; no direct study; Escamilla 2006b bent-knee hanging version, Andersson 1997 lying leg lifts, Juan 2024 review): partial.
- cable-fly (low; Schutz 2022 cable cross-over joint ranges and moments, Welsch 2005 and Solstad 2020 dumbbell fly EMG, PMIDs 15903389 and 33239937 found from the Schutz reference list and by checking the citation, Campos 2020): partial. No EMG study of the cable fly itself found while search was down.
- low-to-high-cable-fly (low; no study of the exercise; upper-chest emphasis inferred from Rodriguez-Ridao 2020 incline pressing, plus Solstad 2020 and Campos 2020 fly data): partial.
- reverse-pec-deck (moderate; Reinold 2004 fine-wire, Townsend 1991, Ekstrom 2003, Zhu 2025 model; PMIDs found from the Reinold reference list or by checking the citation): done. All data are from prone horizontal abduction or a dumbbell model, not the machine.
- cable-fly raised from low to moderate after review: same arm movement measured in three dumbbell-fly EMG studies plus direct cable cross-over kinematics (rule used: moderate when the same joint action is measured in several agreeing studies, even with other equipment).
- barbell-shrug (low; Ekstrom 2003 only, one-arm shrug, PMID 12774999 checked on Europe PMC): partial. Andersen 2008 (Phys Ther, shrug among neck/shoulder exercises) could not be located without search.
- barbell-shrug raised to moderate: Andersen 2008 (PMID 18339796, found in the Calatayud 2017 / core reference lists) gives shrug 102% MVC upper trapezius; added as takeaways, a variation and plain findings.
- farmers-carry (low; McGill 2009 strongman events, PMID 19528856 found by scanning PMIDs in the same journal issue; abstract has no farmer's-walk values): partial.
- arnold-press (low; no study of the exercise; Campos 2020, Saeterbakken 2013 and Dicus 2018 dumbbell shoulder press data): partial.
- copenhagen-adduction (high; Serner 2014 EMG, Ishoi 2016 and Haroy 2017 strength trials, Haroy 2019 cluster-randomised injury trial; PMIDs found by checking the app citations and the Haroy/Ishoi reference lists): done.
- band-hip-adduction (moderate; Serner 2014, Jensen 2014 elastic-band training trial, Krommes 2017 partner adduction EMG): done. Note: the Jensen trial is dated 2014 in its Europe PMC record (online 2012), so its id is jensen-2014.
- resisted-foot-adduction (moderate; Kulig 2004 MRI, PMID 15126722, 5 adults): done.
- chin-tuck (moderate; Falla 2003 and Falla 2004 deep neck flexor EMG): done.
- neck-curl (moderate; Conley 1995 MRI, Vasavada 1998 model): done.
- neck-extension (moderate; Conley 1995, Conley 1997 training MRI, Vasavada 1998): done. Conley 1995 and Vasavada 1998 were found in the Falla 2003 reference list; Conley 1997 by checking the likely PMID.
- pelvic-floor-contraction (high; Dumoulin 2018 Cochrane review, Neumann 2002 and Sapsford 2001 fine-wire co-activation; PMIDs checked on Europe PMC): done.
- inspiratory-muscle-training (moderate; Enright 2006 RCT with diaphragm ultrasound, HajGhanbari 2013 review, Hart 2001 sham-controlled trial found in the Enright reference list): done.
- dead-bug (low; no study of the moving exercise; Andersen 2026 open full text tabletop hold on inflatable discs, Juan 2024): partial.
- hand-gripper (moderate; Snijders 1987, Hagg 1997, van Elk 2004, O'Driscoll 1992, Talsania 1998, Cooney 1985; the last four found from the van Elk reference list or by checking the app citations): done.
- band-finger-extension (low; Cooney 1985, Hagg 1997, van Elk 2004; no study of the exercise): partial.
- plate-pinch (low; Cooney 1985, Snijders 1987; the app's Date 2024 could not be located without search): partial.
- expiratory-muscle-training (low; Griffiths 2007 rowers (online 2006; id griffiths-2007), found in the HajGhanbari reference list, plus HajGhanbari 2013; the app's Tsukamoto 2024 could not be located without search): partial. Griffiths 2007 also added to inspiratory-muscle-training.
- pallof-press (low; no study of the exercise found; Garcia-Vaquero 2012 rotation-torque finding only): partial.
- hip-adduction-machine (low; no study of the machine; Krommes 2017 partner adduction, Serner 2014): partial.
- tibialis-raise (low; no study found; anatomy only, studies empty, "evidence" says so): partial.
- band-finger-spread (low; no study found; anatomy only): partial.
- chin-tuck-against-resistance (low; the app's Yoon 2014 could not be located without search; Falla 2003/2004 for the deep neck flexors only): partial.
- band-foot-eversion (low; the app's Mendez-Rebolledo 2026 could not be located without search; Kulig 2004 heel-raise peroneus data only): partial.
- bird-dog: Okubo 2010 (verified earlier but uncited) added as a takeaway and a variation, so every study in studies.json is now cited.

## Status at end of part 2 (2026-12-17)
- All 100 library exercises have files, and every file has a validated `plain` block (dry run of all 100 blocks: 0 errors). 64 done (moderate/high confidence), 36 partial (low confidence), 0 todo. `index.json` regenerated.
- 204 studies in `studies.json`, all checked on Europe PMC (PMID confirmed with the article endpoint) and all cited by at least one file. `exercises_covered` now lists exactly the files that cite each study (32 stale entries corrected, mostly from the original 52 files).
- Study ids follow the year in the Europe PMC record: jensen-2014 (online 2012) and griffiths-2007 (online 2006).
- Europe PMC search stayed down (HTTP 503) for the whole of part 2, and the citations endpoint returned 500. PMIDs came from reference lists of verified papers, from checking the app's citations directly, or from scanning nearby PMIDs in the same journal issue. Every record was read before use.
- Could not be located without search, so not used: Basmajian & Travill 1961 (two papers, Anat Rec; app cites them for dumbbell-pronation-supination), Date 2024 (plate-pinch), Yoon 2014 (chin-tuck-against-resistance), Mendez-Rebolledo 2026 (band-foot-eversion), Tsukamoto 2024 (expiratory-muscle-training). Muyor 2022 (straight-arm pulldown) is not indexed in Europe PMC.
- No study at all was found for tibialis-raise and band-finger-spread (anatomy only, `studies: []`). Pallof press, dead bug, cable crunch, hanging leg raise, Arnold press, low-to-high cable fly and the adduction machine use only indirect studies. These are the first to retry when search works again.
