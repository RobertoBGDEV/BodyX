# BodyX: product and build plan

> **One line:** a 3D sculpted body you can touch. Tap any muscle to see which exercises train it, then open any exercise for an evidence-graded, phase-by-phase breakdown of the muscles that do the work.

- **Status:** planning. Prepared 28 Nov 2026.
- **Target:** iPhone first (native iOS 26+). iPad, Apple Watch and visionOS reuse the same code later.
- **Design portfolio:** an interactive canvas with 11 boards (Atlas, Muscle placard, Exercise Lab, Compare, Onboarding, Live session, Balance heat map, Ask BodyX, AR, Widgets/Watch, Design system). It is a private claude.ai artifact; the owner shares it from its Share menu. Link: <https://claude.ai/artifact/7qmCFu6Xht2P3nYcdpwAVP>

---

## 0. TL;DR

| | |
|---|---|
| **Problem** | Gym apps show a flat 2D muscle map and a looping video. Anatomy apps are built for medical students, are expensive, and say nothing about training. No one explains *why* an exercise works, phase by phase, with sources. |
| **Product** | A grey, gallery-lit **3D sculpture** is the home screen and the navigation. Touch a muscle and it glows. A glass sheet then shows what the muscle does and which exercises train it best. Open an exercise to reach the **Exercise Lab**: scrub Start, Press and Lockout and watch the muscles re-tint along their activation curves, each claim graded and sourced. |
| **Why it wins** | (1) A 3D-first interaction no competitor has on iPhone. (2) An evidence engine with grades and citations, which fixes the trust gap. (3) A training log that feeds back into the sculpture through the heat map, recovery estimates and live sessions. (4) Fair, transparent billing, because billing is the #1 complaint category for workout apps. |
| **Stack** | SwiftUI + RealityKit (RealityView), USDZ authored in Reality Composer Pro 3, SwiftData + CloudKit, Swift Charts, Core Haptics, WidgetKit/ActivityKit, App Intents, Foundation Models (on-device AI), ARKit, HealthKit, StoreKit 2. |
| **MVP** | About 12 weeks after a 3-week technical spike: Atlas, muscle placards, 100 exercises with ranked lists, 20 flagship Exercise Labs, logging, sync, paywall. |
| **Biggest risks** | Cost and quality of the 3D model, scientific accuracy and liability, and keeping 60–120 fps with per-muscle interaction. All three are addressed in §7, §8 and §13. |

---

## 1. Vision and positioning

**Concept name for the design direction: "The Living Sculpture."** A matte plaster figure sits in a quiet light-grey gallery space. Colour appears in only two situations:

1. **Ember (#FF5A1F)** means *you touched this*: selection, actions, progress.
2. **The anatomy spectrum** comes from your Military Press boards (red front delt, orange side delt, blue rear delt, green triceps, purple upper chest, yellow traps, cyan serratus). It appears *only* inside analysis, where each colour means one muscle.

Typography takes the museum-label idea from your boards: a serif display face for muscle and exercise names (Apple's **New York** in the app) over **SF Pro** for UI and **SF Mono** for data.

**Who it's for (priority order)**
1. *Curious lifters*, beginner to intermediate, who want to understand what they train. They are the largest group and the most likely to share.
2. *Coaches and PTs* who explain exercises to clients. Reviewers already use Muscle & Motion for this.
3. *Students* (kinesiology, physio, PE). Free anatomy apps are thin on training, and Complete Anatomy is expensive for them.

**Positioning statement:** *For lifters who want to know why, BodyX is the anatomy-first training companion that turns every exercise into a visual, evidence-graded explanation. Unlike flat muscle maps or medical atlases, it starts from a body you can touch and ends in a workout you can log.*

---

## 2. Market research: similar apps and what their reviews say

Research was done on 28 Nov 2026. The App Store pages could not be loaded from this environment, so ratings come from search snapshots, review aggregators and Trustpilot. Treat them as approximate.

| App | What it does well | What reviewers complain about | What BodyX does instead |
|---|---|---|---|
| **MuscleWiki** (iOS, free + IAP) | Huge free library, tap a body map to filter exercises, ad-free. Aggregators report a 4.6–4.8 App Store average. | Apple-ID login failures and unreachable support from a paying user; a blank screen on an iPhone SE; "needs more variations"; missing bodyweight content. The body map is flat 2D. | The same "tap the body" habit, rebuilt in 3D with depth (heads, layers, rotation). Sign-in is optional: the app works fully offline without an account. Variants are first-class (grip, angle, equipment). |
| **Muscle & Motion: Strength / Anatomy** | The closest competitor: 3D visuals, muscle-action videos, isolate a muscle. Used in college curricula. Its Anatomy app's listing shows 4.9. | "Unresponsive and buggy", slow loading; refund and auto-renew problems on Trustpilot (4.5 from 159 reviews, which Trustpilot flags as possibly unrepresentative). The content is pre-rendered video, not interactive. | Real-time 3D (RealityKit), not video, so it is instant and scrubbable. A performance budget is part of the definition of done. Billing is transparent: trial reminders and cancellation from inside the app. |
| **Complete Anatomy** (Elsevier) | The deepest medical 3D: 700+ models, dissection, muscle motion. | Price (e.g. students in Turkey), iPadOS 26 issues, laggy AR. It is built for medicine, not training. | Training-first scope: about 80 selectable muscles rather than every nerve. It costs a fraction of the price and stays focused on exercise. |
| **Fitbod** | A recovery heat map that reviewers call "genuinely useful"; AI workout generation. About $15.99/mo or $79.99/yr per one review. | The recovery figure is an *estimate*, not a measurement; billing issues; a generic algorithm for new users; weight suggestions sometimes wrong. | The heat map is a *side* feature, and estimates are labelled as estimates ("Estimate, not a measurement", see board 07). |
| **Hevy / Strong / Lyfta** | Excellent loggers. Hevy has 450+ animated exercises free; Lyfta has 5,000+ and is about $49/yr. | They are recorders, not explainers. Muscle info is a list of tags. | Logging is solid but secondary. Each logged set feeds the sculpture: muscles fill during a session and the weekly heat map updates. |
| **New "muscle map" apps** (MuscleMap Fitness, BodyAtlas…) | Recovery status across about 21 muscle areas on a body map. | The space is crowded and every one is 2D. | Differentiation comes from 3D, evidence and analysis depth, not from yet another recovery map. |
| **Free 3D anatomy** (3D Bones and Muscles, Muscular System 3D) | Free, 145 muscles, origin/insertion/action. | No training layer. | Each placard has origin, insertion and action, plus how to train the muscle. |

**Patterns across reviews**
1. **Billing and cancellation pain is the top complaint category** in workout apps. Several roundups describe "paywall surprises" where screenshots look free but features are gated. → §10 commits to a fair paywall.
2. **Performance and stability** sink otherwise loved 3D apps. → §7 sets budgets.
3. **Content depth and variations** come up constantly. → the data model treats variants as first-class (§8).
4. **Estimates presented as facts** erode trust. → every number carries a confidence label.

**The gap BodyX fills:** no app combines (a) a sculpted 3D body as navigation, (b) per-exercise, per-phase, evidence-graded analysis, and (c) a log that feeds back into the body.

---

## 3. Design research: patterns to adopt

| Pattern | Evidence / source | How BodyX uses it |
|---|---|---|
| **Liquid Glass** system material (iOS 26), refined in iOS 27 with a user-controlled glass-intensity slider. Reports say the opt-out is gone when building with the iOS 27 SDK. | Liquid Glass (Wikipedia); urdesignmag on the iOS 27 slider; AppleInsider | Floating glass tab bar and sheets over the sculpture (board 01). The design must stay legible at every glass intensity, so contrast is tested from "clear" to "opaque". |
| **3D content as the hero**, rotated and zoomed in real time | DesignRush and Elinext 2026 trend pieces (vendor claims about retention) | The body *is* the home screen. No dashboard of cards. |
| **Haptics confirm gestures**, used sparingly | Muzli 2026 patterns; Dataconomy fitness UX | A rigid tap on muscle select, a selection tick per phase while scrubbing, success when a set is logged (board 11 table). |
| **Minimalism over clutter** | FireArt fitness UI guide | Grey at rest; colour only with meaning. |
| **Progressive disclosure**: sheet → placard → lab | Standard iOS sheet detents | Tap gives the sheet; "Anatomy" gives the placard; an exercise opens the Lab. Three depths, never a wall of text. |
| **Glanceable surfaces**: widgets, Live Activities, Watch | ActivityKit/WidgetKit | Rest timer on the Lock Screen and wrist; "muscle of the day" widget (board 10). |
| **Craft bar** | 2026 Apple Design Award winners (e.g. *Tide Guide* for Visuals & Graphics, *Moonlitt* for Interaction) | Benchmarks for polish when reviewing builds. |

**The "revolutionary" bets** (what people will screenshot)
1. **Scrub-to-see-activation.** Drag through a lift and watch every muscle re-tint live along its curve, while the sculpture performs the movement (board 03).
2. **Museum placards for muscles.** Latin name, origin → insertion, action and "best trained by", typeset like a gallery label (board 02).
3. **Your sculpture remembers you.** The log paints the body: weekly heat, recovery and a live fill during a session (boards 06–07).
4. **Shareable analysis cards.** Your Military Press infographic, generated for any exercise and exported to Stories. This is the growth loop.
5. **Put the sculpture in your room.** Life-size AR, walk around it, play a rep (board 09).

---

## 4. Features: what, why for the user, why for the app

Priority key: **P0** = MVP, **P1** = v1.x, **P2** = v2.

| # | Feature | P | User benefit | App benefit |
|---|---|---|---|---|
| F1 | **3D Atlas**: sculpted body, rotate/zoom, front/back snap, tap-to-select muscles with glow and haptic, layer toggle (superficial/deep) | P0 | Finds a muscle by pointing, not by knowing its name. Learning by touch is sticky and fun. | The unique hook and the screenshot that sells the app. Time-to-wow is under 10 s. |
| F2 | **Selection sheet**: name, Latin name, one-line function, top 3 exercises with tier badges | P0 | An instant answer to "how do I train this?" | Every tap leads somewhere, which drives depth per session. |
| F3 | **Muscle placard**: heads/parts, action, origin → insertion, ranked exercises, coach note, view in AR | P0 | Real understanding; head-level training (e.g. side delt for width). | Credibility with coaches and students; SEO-able content for the web. |
| F4 | **Exercise Lab**: phase scrubber, live muscle tint, activation curves, modelled share of work, cues, "How we know" sources | P0 (20 flagship), P1 (100+) | The *why* behind each lift; better mind-muscle focus; fixes form. | The deepest differentiator and the premium anchor for the subscription. |
| F5 | **Evidence engine**: grade (A–D), study cards, confidence labels on every number | P0 | Trust. Separates fact from bro-science. | Protects against health-claim and App Review issues (see §13); a defensible moat. |
| F6 | **Search and filters** (muscle, equipment, pattern, home/gym), with Spotlight and Siri via App Intents | P0 | Fast access when you already know what you want. | System-level discovery. |
| F7 | **Workout logging**: sets, reps, kg, RIR, rest timer, templates, history | P0 | One app instead of two. | Daily habit and retention; data for F8/F9. |
| F8 | **Live session body**: muscles fill as you log | P1 | Visible progress mid-workout, which is motivating. | Delight; ties the log to the sculpture. |
| F9 | **Balance heat map + recovery estimate** (weekly sets per muscle vs a target range; recovery clearly labelled as an estimate) | P1 | Spots neglected muscles (e.g. "hamstrings 4 sets"). | Weekly re-engagement; drives plan suggestions. |
| F10 | **Compare** two exercises (diverging emphasis, load/fatigue, verdict for your goal) | P1 | Better exercise choices. | Long sessions; very shareable. |
| F11 | **Share cards**: auto-generated infographic per exercise, like your boards | P1 | Bragging rights; teaching friends and clients. | Organic acquisition through Stories, TikTok and coach handouts. |
| F12 | **Widgets, Live Activity, Dynamic Island, Watch logging** | P1 | Phone stays in the pocket; timer on the wrist. | Daily presence on the Home and Lock Screen. |
| F13 | **HealthKit** workout write + optional body-weight read | P1 | Rings and health history stay in sync. | Apple ecosystem fit, a featuring factor. |
| F14 | **Ask BodyX**: on-device assistant (Foundation Models) answering only from the evidence DB, returning exercise cards and highlighting muscles on the sculpture | P2 | Natural-language coaching that is private and offline. | Modern AI feature with no server cost. Grounding avoids hallucinated science. |
| F15 | **AR sculpture**: life-size, walk around it, play a rep | P2 | A "wow" moment and a teaching tool. | Apple featuring potential; press. |
| F16 | **Animated exercises** (rigged sculpture performs the lift) | P1 (top 20), P2 (top 100) | See the movement on the same body you explore. | Removes the need for a video library. |
| F17 | **Programs** (goal-based plans that fill gaps from F9) | P2 | Structure for beginners. | Subscription value. |
| F18 | **Accessibility**: VoiceOver muscle list as an alternative to the 3D view, Dynamic Type, Reduce Motion, colour-blind patterns | P0 | Usable by everyone. | Required for quality and Apple featuring. |
| F19 | **Localization**: English + Spanish at launch | P0 | Native-language anatomy. | Two large markets from day one. |

---

## 5. Why it works: attention and retention

The core loop follows the Hook model, built without dark patterns:

```
Trigger ─────────▶ Action ─────────────▶ Variable reward ─────────▶ Investment
widget "Legs are    open → touch the       the muscle glows; a new      log sets; save muscles;
fresh", Live        sculpture (no typing,  insight, curve or "aha"      the sculpture becomes
Activity, weekly    under 1 s to the       each time; the heat map      *yours* (heat, history),
balance nudge       first glow)            shifts as you train          raising switching cost
```

- **10-second aha.** Onboarding is one screen (board 05). The first tap on the sculpture happens in under 10 s, with no account wall.
- **Curiosity gaps.** Each placard ends with a "did you know" or coach note that pulls toward the Lab.
- **Visible progress.** Muscles fill during a session and the weekly heat map changes, which beats streak counters.
- **Shareability.** Share cards (F11) turn knowledge into social currency.
- **What we refuse to do:** fake urgency, hidden auto-renew, guilt notifications, streak-loss threats, or selling health data.

---

## 6. Technology and architecture

### 6.1 Why native Swift (not React Native or Flutter)
The product *is* real-time 3D with per-muscle interaction, Liquid Glass materials, haptics, widgets, Watch, AR and on-device AI. Every one of these is first-class only in native Swift. Cross-platform 3D (e.g. three.js in a WebView, or Unity as a library) would cost frame rate, battery and system look-and-feel. SceneKit was deprecated by Apple at WWDC25, so **RealityKit is the 3D engine.**

### 6.2 Stack

| Layer | Choice | Notes |
|---|---|---|
| UI | **SwiftUI** (iOS 26+), Liquid Glass | Floating tab bar, sheets with detents, `glassEffect` |
| 3D | **RealityKit** via `RealityView`; content authored in **Reality Composer Pro 3** (WWDC26) | SwiftUI gestures attach directly to entities; `Entity` is observable from SwiftUI; RealityKit adds soft shadows for dynamic lights (WWDC26) |
| Materials | **ShaderGraph** materials: base plaster, Ember highlight, spectrum tint, heat ramp, X-ray/deep layer | One material that reads per-muscle state from a small texture (see §7.3) |
| Charts | **Swift Charts** | Activation curves, share bars, weekly volume |
| Data (user) | **SwiftData** + **CloudKit** private DB | Offline-first, private, no backend for user data |
| Content | Versioned JSON content packs + USDZ assets, delivered with **Background Assets** | Science updates ship without an App Store release |
| AI | **Foundation Models** framework (on-device, iOS 26, Apple Intelligence devices) with `@Generable` guided generation and tool calling into the evidence DB | Fallback on older devices: curated Q&A search. A 26.4 tool-calling regression was reported on Apple's forums, so ground and validate every answer. |
| AR | RealityKit + ARKit (`AnchorEntity(.plane)`) | Life-size placement, people occlusion |
| System | WidgetKit, ActivityKit, App Intents, Core Haptics, HealthKit, watchOS (SwiftUI) | |
| Payments | **StoreKit 2** (+ optional RevenueCat) | Trial reminders, in-app manage/cancel |
| Analytics / crash | TelemetryDeck (privacy-first) + Xcode Organizer | No third-party ad SDKs |
| CI | Xcode Cloud: unit, snapshot, UI tests, plus content-pack schema validation | |

### 6.3 App architecture

```
BodyX (iOS app)
├── Features/
│   ├── Atlas/            RealityView sculpture, selection, camera rig
│   ├── MusclePlacard/
│   ├── ExerciseLab/      phase timeline, curve sampling → muscle tint
│   ├── Compare/
│   ├── Train/            logging, rest timer, Live Activity
│   ├── Progress/         heat map, recovery estimate
│   └── Ask/              Foundation Models session + tools
├── Core/
│   ├── Sculpture/        entity registry (muscleID ↔ Entity), state texture, LOD
│   ├── Content/          ContentPack loader, schema, search index
│   ├── Evidence/         grades, study cards
│   ├── Persistence/      SwiftData models, CloudKit
│   └── DesignSystem/     colours, type, glass, haptics map
├── Widgets/  WatchApp/  Intents/
└── Content (separate repo): muscles.json, exercises/*.json, studies/*.json, usdz/
```

The app is a set of feature modules (Swift packages) with `@Observable` view models. The sculpture is a single shared service, so the Atlas, Lab, Train and Progress screens all reuse the same loaded model and only change its *state* (highlight, tint, heat).

---

## 7. The 3D sculpture: asset pipeline

### 7.1 Sourcing the model (decision needed)

| Route | Pros | Cons |
|---|---|---|
| **A. Commission a custom sculpt** (ZBrush → retopo → USDZ) from a medical/3D artist | Unique look matching "The Living Sculpture"; full IP ownership; built for our segmentation | Highest upfront cost and time; needs an anatomist to review it |
| **B. License a commercial anatomical model** (e.g. Zygote or a marketplace écorché) and restyle it | Anatomically solid fast | Licence terms for app distribution vary; less unique |
| **C. Start from Z-Anatomy / BodyParts3D** (CC BY-SA 4.0, Terminologia Anatomica labels) | Free, labelled, good for the spike | **ShareAlike**: derivative models must be shared under the same licence, so this is not suitable for a proprietary shipped asset without legal review |

**Decision (Nov 2026):** route **C** was taken to get every muscle of the body at high detail now. The Z-Anatomy atlas is processed by `tools/anatomy-pipeline` into the shipped sculpture: 786 structures, about 1.2M triangles, and per-muscle fibre mapping. The derived model files are published under **CC BY-SA 4.0** with attribution (`LICENSE-ANATOMY.md`, shown in the app's About screen), while the app code remains a separate work. A commissioned sculpt (route A) stays an option if a proprietary, more athletic look is wanted later; the pipeline accepts any per-muscle mesh set named the same way.

The renders in the original design portfolio were a quick procedural stand-in. They have been replaced by the anatomical model.

### 7.2 Specification for the artist
- Neutral athletic male and female bodies (female from v1.1), A-pose, real-world scale in metres.
- About 80 selectable muscle meshes per side (≈ 160 entities) grouped into about 24 user-facing groups. Deltoid, trapezius, pectoralis and triceps are split by head.
- LOD0 ≈ 150–200k triangles for the whole body, LOD1 ≈ 60k for widgets and share-card renders; one 4K normal-map atlas for fibre direction (the "striated" look of your boards).
- Second UV channel = muscle ID, so one material can colour any muscle (see 7.3).
- Skeleton rig (Apple-compatible joint names) plus a "contracted" blend shape per major muscle for animated lifts.
- Convex collision hull per muscle for hit-testing.

### 7.3 Rendering and interaction
- **One draw path, many muscles.** All muscles share a ShaderGraph material that looks up each muscle's state (selected, tint colour, activation 0–1, heat) in a 256×1 state texture (`LowLevelTexture`). Updating 160 muscles per frame then means writing one tiny texture, which keeps the Exercise Lab's live tint at 60–120 fps.
- **Selection:** tap → RealityKit hit-test on collision hulls → muscle ID → Ember bloom, a rigid haptic, and the camera eases toward the muscle.
- **Exercise animation:** the rig plays a mocap or hand-keyed clip; the phase scrubber maps to clip time; activation curves sampled at that time drive the state texture and blend shapes.
- **Budgets:** 60 fps on iPhone 12 and 120 fps on ProMotion devices; first sculpture on screen in under 1.0 s warm and 2.0 s cold; under 250 MB memory on the Atlas.

---

## 8. Content and evidence engine

### 8.1 Data model (simplified)
```jsonc
// exercises/overhead-press.json
{
  "id": "overhead-press-barbell-standing",
  "name": { "en": "Overhead Press", "es": "Press militar" },
  "pattern": "vertical-push", "equipment": ["barbell"], "variantOf": "overhead-press",
  "muscles": [
    { "id": "deltoid.anterior", "role": "primary" },
    { "id": "deltoid.lateral", "role": "primary" },
    { "id": "triceps.brachii", "role": "secondary" },
    { "id": "pectoralis.clavicular", "role": "assist" },
    { "id": "trapezius", "role": "stabiliser" },
    { "id": "serratus.anterior", "role": "stabiliser" }
  ],
  "phases": [
    { "id": "start",   "jointAngle": [0, 30],   "notes": { "en": "Front delt initiates via shoulder flexion…" } },
    { "id": "press",   "jointAngle": [30, 120] },
    { "id": "lockout", "jointAngle": [120, 180] }
  ],
  "activation": {               // relative %MVIC per muscle, sampled across the ROM
    "x": [0, 30, 60, 90, 120, 150, 180],
    "deltoid.anterior": [32, 70, 86, 85, 78, 70, 63],
    "method": "synthesised-from-studies", "confidence": "moderate", "studies": ["saeterbakken-2013", "coratella-2022"]
  },
  "share": { "method": "modelled", "confidence": "low", "values": { "deltoid.anterior": [40, 50] } },
  "cues": [ … ], "evidenceGrade": "B", "reviewedBy": ["exercise-scientist", "physio"], "version": 3
}
```

### 8.2 Sources
- **Seed library:** `yuhonas/free-exercise-db` (Unlicense, about 870 exercises in JSON) is a safe starting index. **wger** is AGPL code with *per-exercise* licences, so check each entry before reusing anything.
- **Science:** EMG and training studies, starting with the shoulder (Saeterbakken & Fimland 2013; Coratella et al. 2022; a kettlebell vs dumbbell press EMG study, PMC6033506). Later candidates to verify and add: long-length training (seated vs prone leg curl; overhead vs neutral triceps extension), and hip thrust vs squat, where EMG and hypertrophy disagree. That disagreement is the reason grades exist.

### 8.3 Validation workflow ("evidence as code")
1. Content lives in a Git repo; each exercise is a PR.
2. CI validates the JSON schema, required fields and every `studies` reference.
3. Two sign-offs: an exercise scientist and a physio/anatomist.
4. Each number carries `method` (measured / synthesised / modelled) and `confidence`. The UI always shows it.
5. Published as a versioned content pack; the app downloads it in the background.

### 8.4 Notes on your Military Press boards (validation pass)
They nail the format, and the Exercise Lab is built directly on them. Before data like this ships:
- **"Share of total work" (40–50 %, 30–40 %…) is not what EMG measures.** EMG gives relative activation (%MVIC) per muscle. Shares need a biomechanical model (moment arms, cross-sectional area), so the app labels them *modelled, low confidence* and keeps %MVIC curves as the primary view (board 03).
- The second board says the front delt is "fully stretched" at the bottom. The anterior deltoid is lengthened in shoulder *extension*, not at the start of a press, so that phrase should go.
- The boards disagree on the rear delt (5–10 % in "Shoulder focus" vs < 5 % elsewhere). A single source of truth (the JSON above) removes this kind of drift.
- "Validated" badges should appear only with a named reviewer and citations, and AI-generated anatomy art needs an anatomist's review before it is used in the product.

---

## 9. Information architecture and screens

Tabs: **Atlas · Train · Progress · Ask**, in a floating glass bar. The portfolio boards map one-to-one:

| Board | Screen | Notes |
|---|---|---|
| 01 | Atlas (home) | Interactive: front/back, 12 hotspots, selection sheet |
| 02 | Muscle placard: Deltoid | Interactive head tabs (anterior / lateral / posterior) |
| 03 | Exercise Lab: Overhead Press | Interactive phase scrubber; curves, share, evidence, cues |
| 04 | Compare: OHP vs Lateral Raise | Diverging emphasis tiers, verdict for goal |
| 05 | Onboarding | One screen, goals, no account wall |
| 06 | Live session | Set table, rest ring, muscle load so far |
| 07 | Balance heat map | Interactive Volume ↔ Recovery |
| 08 | Ask BodyX | On-device, cited, safety note |
| 09 | AR | Life-size, callouts, play a rep |
| 10 | Widgets, Live Activity, Watch | |
| 11 | Design system | Plaster & Ember palette, spectrum, type, motion/haptics |

---

## 10. Monetization (fair by design)

- **Free forever:** the full 3D Atlas, all muscle placards, the exercise library with ranked lists, logging, and 3 Exercise Labs per week.
- **BodyX Pro:** unlimited Exercise Labs, Compare, AR, Balance insights, share-card styles, Ask BodyX, and programs. The market range is roughly $24–80/yr (Hevy, Lyfta, Fitbod). The suggested test is around **$39.99/yr or $5.99/mo** with a 7-day trial. *Final price is your call.*
- **Rules:** a trial-ending reminder 24 h before; cancellation reachable inside the app via StoreKit's manage-subscription sheet; no feature looks free in screenshots if it isn't. These rules respond directly to the top complaint category in competitor reviews.
- **Later:** a coach plan (client handouts, branded share cards) and education licences.

---

## 11. Roadmap

Durations assume the team in §12 and are estimates.

| Phase | Duration | Deliverables | Exit criteria |
|---|---|---|---|
| **0. Validate and spike** | 3 wks | Interviews with 10 lifters and 3 coaches using the portfolio prototype. Technical spike: Z-Anatomy muscles in a RealityView with tap-to-highlight, a state-texture shader, 60 fps on iPhone 12. Content schema v1. Model brief to artists. | 60 fps with 160 entities; 8 of 10 testers find a named muscle in under 10 s |
| **1. MVP** | 12 wks | F1–F7, F18, F19; production sculpt (male); 100 exercises; 20 flagship Labs; paywall; TestFlight | Crash-free ≥ 99.5 %; Lab content signed off by two reviewers |
| **2. v1.1–1.3** | 8 wks | F8–F13, F16 (top 20 animated), female sculpture | D30 retention and share-card usage tracked |
| **3. v2** | 10 wks | F14 Ask BodyX, F15 AR, F17 programs, iPad + visionOS | |

## 12. Team

Lean core: **1–2 iOS engineers** (SwiftUI + RealityKit), **1 product designer** (motion and 3D direction), **1 3D artist** under contract (sculpt, retopo, rig), **1 exercise scientist + 1 physio** as part-time reviewers, and you as product owner. The model sculpt and the science review are the two budget items to secure first.

## 13. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Inaccurate science, or health claims that read as medical advice | Evidence grades, two reviewers, "not medical advice" and pain escalation copy (board 08); no diagnosis features; follow App Review health guidance |
| 3D model cost or quality | Phase 0 spike with free data; fixed-scope artist brief; anatomist review gate |
| Performance on older iPhones | State-texture material, LODs, budgets in CI performance tests |
| CC BY-SA ShareAlike contamination | Use Z-Anatomy for internal prototyping only; legal check before any derivative ships |
| Foundation Models availability and quality | Device check with fallback; tools restricted to the evidence DB; schema-validated outputs |
| Liquid Glass legibility as the iOS 27 intensity slider varies | Contrast testing at both slider ends; solid fallbacks behind text |
| Content scale (100 → 1,000 exercises) | Schema plus authoring tools; prioritise by search demand; community requests |

## 14. Proposed KPIs (targets to validate)
- Time to first muscle tap < 10 s for 80 % of new users
- At least 1 Exercise Lab opened in the first session for 50 % of new users
- Weekly active loggers / weekly active users ≥ 35 %
- Share cards exported per 100 WAU (growth loop health)
- Trial → paid conversion, refund rate, and in-app cancellation complaints (target: near zero)
- 60 fps p95 on the Atlas; crash-free sessions ≥ 99.8 %

## 15. Decisions needed from you
1. **Name:** keep *BodyX*? (A trademark search is still to do.)
2. **3D model route:** commission (recommended) vs license, and a rough budget.
3. **Science partner:** an exercise scientist and physio you trust, or should we find them?
4. **Launch languages:** English + Spanish?
5. **Pricing posture:** confirm the free/Pro split and the price test.
6. **Art direction:** approve "Plaster & Ember", or explore an all-dark "lab" variant first?
7. **Accounts:** Apple Developer Program enrolment (organisation vs individual).

---

## Sources

Competitors and reviews
- MuscleWiki App Store listing: <https://apps.apple.com/us/app/musclewiki-app/id1096827640>; JustUseApp reviews: <https://justuseapp.com/en/app/1096827640/musclewiki-app/reviews>; Trustpilot: <https://ca.trustpilot.com/review/musclewiki.com>
- Muscle & Motion Strength: <https://apps.apple.com/us/app/id1302056349>; Anatomy: <https://apps.apple.com/us/app/muscle-motion-anatomy/id1149322730>; Trustpilot: <https://uk.trustpilot.com/review/muscleandmotion.com>
- Complete Anatomy for iPhone: <https://apps.apple.com/app/id1309253074>
- Fitbod muscle recovery help: <https://help.fitbod.me/hc/en-us/articles/360006269014-Muscle-Recovery>; AI Tools Bakery review: <https://aitoolsbakery.com/blog/fitbod-review/>; Indie Hackers review: <https://www.indiehackers.com/post/fitbod-app-review-2026-honest-take-after-real-testing-45d5f07a1b>; TechRadar: <https://www.techradar.com/health-fitness/fitbod-app-review>
- MuscleMap Fitness: <https://apps.apple.com/app/id6782176731>; BodyAtlas: <https://apps.apple.com/app/id6771045369>
- 3D Bones and Muscles: <https://apps.apple.com/us/app/3d-bones-and-muscles-anatomy/id697065866>
- Lyfta review (SensAI): <https://www.sensai.fit/blog/lyfta-review>; Hevy vs Strong (Lyfta, vendor): <https://www.lyfta.app/vs/hevy-vs-strong>
- Paywall surprises analysis: <https://unstar.app/blog/strava-strong-fitbod-nike-run-club-peloton-apple-fitness-workout-apps-ranked-2026>; billing complaints (competitor-authored): <https://dr-muscle.com/mad-muscles-app-review/>

Design and platform
- Liquid Glass: <https://en.wikipedia.org/wiki/Liquid_Glass>; iOS 27 slider: <https://www.urdesignmag.com/ios-27-liquid-glass-slider-apple-design-wwdc26/>; AppleInsider: <https://appleinsider.com/articles/26/03/26/stop-holding-out-hope-liquid-glass-will-be-mandatory-in-ios-27>
- Apple Design Awards 2026: <https://www.apple.com/newsroom/2026/06/apple-reveals-winners-of-the-2026-apple-design-awards/>
- Muzli 2026 UI patterns: <https://muz.li/blog/whats-changing-in-mobile-app-design-ui-patterns-that-matter-in-2026/>; Dataconomy fitness UX: <https://dataconomy.com/2025/11/11/best-ux-ui-practices-for-fitness-apps-retaining-and-re-engaging-users/>; DesignRush trends: <https://www.designrush.com/agency/mobile-app-design-development/trends/mobile-app-design-trends>
- RealityKit updates: <https://developer.apple.com/documentation/updates/realitykit>; visionOS 26 guide (SwiftUI gestures on entities): <https://developer.apple.com/wwdc25/guides/visionos/>; WWDC26 RealityKit session: <https://developer.apple.com/wwdc26/287>; visionOS 27 guide: <https://developer.apple.com/wwdc26/guides/visionos/>
- Foundation Models: <https://developer.apple.com/documentation/foundationmodels>; WWDC25 session 286: <https://developer.apple.com/videos/play/wwdc2025/286/>

3D and data
- Z-Anatomy models (CC BY-SA 4.0): <https://github.com/Z-Anatomy/Models-of-human-anatomy>; Open 3D Model project: <https://anatomytool.org/node/63904>
- free-exercise-db (Unlicense): <https://github.com/yuhonas/free-exercise-db>; wger (AGPL): <https://github.com/wger-project/wger>

Science
- Saeterbakken & Fimland 2013, shoulder press body position and loading: <https://pubmed.ncbi.nlm.nih.gov/23096062/>
- Coratella et al. 2022, front vs back vs machine press: <https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2022.825880/pdf>
- Kettlebell vs dumbbell press EMG: <https://pmc.ncbi.nlm.nih.gov/articles/PMC6033506>
