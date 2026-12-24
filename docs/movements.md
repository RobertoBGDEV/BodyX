# The body performs the exercises

Open an exercise and the glowing body moves into it and keeps doing it: all 100 exercises, on all three bodies, with the
bar, bench, machine or cable it needs. The muscles light up as the work comes and goes through the rep. It is our own body
and our own movement: no video, and no animation library.

## How a movement is made

| Step | File | What it does |
|---|---|---|
| Skeleton | `tools/motion/rig.py`, `body.py` | Finds the joints inside each body from its bones and muscles, and works out how much each point of the skin follows which of the 76 bones |
| Joints | `tools/motion/pose.py` | Bends the skeleton in the words an exercise is written in: how deep, where the hands hold, where the feet stand |
| Exercises | `tools/motion/moves.py` | One short function per exercise: the pose at any point of the movement, its equipment, and the side to look at it from |
| Equipment | `tools/motion/props.py` | Bars, plates, benches, machines and cables, with rounded edges |
| Files for the apps | `tools/motion/bake.py` | Writes the movements at 5 to 33 moments each, never more than 3 mm from the real movement in between |

How far the joints bend follows the range of motion in `tools/content/research` where a study measured it. The rest
follows the usual way of doing the exercise. The movements show how an exercise goes; they are not recordings of a person.

`python3 tools/motion/bake.py --moves --only back-squat` writes one exercise again after a change. The first run needs
`rig.py`'s output, which goes into `tools/motion/.cache` (or the folder in `BODYX_MOTION_CACHE`).

## What the apps load

| File | Size | What it is |
|---|---|---|
| `Assets/<body>/motion_<pack>.bin` | 2.0 MB | where every bone and piece of equipment is, for each exercise (format at the top of `bake.py`) |
| `Assets/<body>/skin.bin` | 3.8 MB | which bones each point follows, for the web atlas |
| `Assets/<body>/skin_<pack>.bin` | 3.8 MB | the same for the iPhone app's body |
| `Assets/Motion/props.bxm` | 1.8 MB | the equipment, shared by all bodies |

The files are optional. Without them the body stands, and the muscles light up as before. They come from the anatomy
model and carry its licence (see `LICENSE-ANATOMY.md`).

## In the apps

| | Web | iPhone |
|---|---|---|
| Reading the file, poses, gliding between them | `web/motion.js` | `Motion.swift` in `Packages/BodyXCore` |
| Bending the body | in the vertex shader (`BEND` in `web/clay.js`) | a small RealityKit skeleton per muscle (`SculptureController.makeBending`) |
| Taps | on the body as it is at that moment | the same (`PosedPicker`) |

- From any pose into the next exercise takes 1.3 seconds, joint by joint. The equipment appears as the body arrives.
- The camera goes to the side that shows the main muscles and holds the whole movement in the picture. A drag takes over;
  a double tap on the iPhone goes back.
- Tap a muscle to leave the exercise for that muscle's page. The pause button holds the movement, and on the Movement
  part the dot moves the body through it.
- With Reduce Motion on, the body stands still half way through the movement until you press play.

## Checks

- `node --test web/*.test.mjs` and `swift test` in `Packages/BodyXCore` read the real files: every exercise is there for
  every body, limbs keep their length, loops close, and taps find the moved muscle. Web and Swift give the same poses.
- `node tools/looks/check_viewer.cjs moves` plays all 100 in a browser and checks that they move and stay in the picture.
- `python3 tools/looks/metal_check/draw.py OUT back-squat@0.05 lat-pulldown@0.6:fit` draws the iPhone's files with the
  iPhone's shader.
- The iPhone version has not run on a phone yet: it needs a Mac with Xcode.
