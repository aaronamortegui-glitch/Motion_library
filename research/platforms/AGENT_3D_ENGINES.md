# Agent 3D engines (Sculta, BoneDry, Hullyeah, Jolteon) and Motion DNA

Research note, 2026-12-11. Status: **analysed from their docs, nothing installed or tested yet**. The proof plan at the
end lists what to run first.

## What the stack is

Four small headless engines by the same GitHub organisation (`wrong-nebula`), written in Rust, built to be driven
by an AI agent rather than a person. They share the same design: a short declarative "pipe" language, a CLI, a
4-tool MCP server (`eval`, `inspect`, `tx`, `export`), metres and Z-up, `.glb` handed from one to the next, and a
`--strict` mode that checks the result and rolls back a bad edit. A Python **goal planner** (`achieve`) chains them:
you name the outputs you want and it runs only the engines needed, caching by file digest.

| Engine | Job | Licence | Version (2026-12-11) | Windows build | Size |
|---|---|---|---|---|---|
| [Sculta](https://github.com/wrong-nebula/sculta) (was "Forma") | geometry: primitives, booleans, bevels, lofts, text, CAD export (`.glb .step .stl .obj .3mf`), 4-view preview PNG | **GPL-3.0** | 0.4.6 | npm WASM (`npx sculta-3d`), Linux binaries | ~1.6 MB |
| [BoneDry](https://github.com/wrong-nebula/bonedry) | rigging and animation: rig from parts, joints, IK, springs, walk cycles, cloth, hair, `lip_sync` visemes, 2D SVG rigs, exports animated `.glb`, `.usda`, Spine, Godot, `.anim.svg` | MIT | 0.2.0 | `bonedry-windows-x86_64.zip` | ~1.0 MB |
| [Hullyeah](https://github.com/wrong-nebula/hullyeah) | mesh conditioning: clean scans and AI-generated meshes, decimate, UV atlas, LODs, collision hulls, PBR baking | MIT or Apache-2.0 | 0.4.0 | `windows-x86_64.zip` | ~1.1 MB |
| [Jolteon](https://github.com/wrong-nebula/jolteon) | rendering: realtime / fast / path tracing, OpenPBR, HDRI, EXR with Cryptomatte, a "render oracle" that checks framing, clipping, occlusion and exposure | MIT | no release | none: needs the Rust toolchain to build | ~1 MB |

All numbers above are their own (benchmarks on Apple M1). The projects are weeks old, versions are 0.x, one was
renamed during December 2026, and their claims have not been reproduced here.

## Short answer to "can the same logic do animation?"

Yes, and it already exists in that family: **BoneDry is "Sculta for animation"**. But it animates a different kind
of thing than Motion DNA does:

| | BoneDry animates | Motion DNA animates |
|---|---|---|
| What | characters and mechanisms: skeletons, joints, IK, gaits, springs, cloth, hair, ragdolls, mouths | layers, text, cameras and 3D objects with designed timing: moves, transitions, kit pieces, styles |
| Timing comes from | physics and procedural solvers (springs, inertialization, stride) | our token curves (cubic-bezier, exact) and measured durations by energy |
| Camera | none (it renders contact sheets, not shots) | camera rigs (orbit, push, dolly, truck, crane, reveal) on token curves, matched in After Effects |
| Footage, tracking | none | Blender camera solve, `track_points.py`, `screen_track.py` (corner pin with homography) |
| Output for us | animated `.glb` (and `.anim.svg`, Spine) | editable After Effects layers, Blender renders with anchors, depth and mattes |

So the integration is not "replace our motion logic with theirs". It is: **let their engines produce the things we
do not have (modelled props, rigged motion of a character or a mechanism, clean meshes), as `.glb`, and keep
Motion DNA as the brain that decides the shot, the camera, the timing, the look and the edit.** None of the four
engines does camera choreography, footage tracking, compositing or editable AE output; those stay ours.

## Where each engine plugs into what we have

| Need | What we have today | Engine | Verdict |
|---|---|---|---|
| Props and set pieces for a shot (crates, desk, CRT monitor, devices) | Blender primitives in `mdna_3d.py` (cube, cylinder, rounded box...) or a GLB someone supplies | **Sculta** → `.glb` → `mdna_3d.py` object `"type": "glb"` (already supported) | **Good fit**, external only (GPL). Makes the 3D Blocker sets read as real objects: the video model keeps silhouettes |
| Clean a generated 3D model (from an image-to-3D model) before lighting it | nothing; we take the mesh as it comes | **Hullyeah** (decimate, fix, UVs, LODs) → `.glb` | **Good fit**, MIT. Worth a test as soon as we use image-to-3D |
| Character motion of The Agent in 3D (roll, claw reach, look at a point, antenna spring, head turn) | hand keys in `mdna_3d.py` (`keys`, `spin`), the AE vector mascot (`ss_mascot.jsx`) | **BoneDry**: `rig_from_parts` on The Agent's parts, `look_at`, IK, springs, `blink_cycle`, `lip_sync` → animated `.glb` | **Best fit of the four**, MIT. Their springs and secondary motion are what our hand keys lack |
| Mechanisms in product shots (hinges, gears, pistons, lids, an exploded view) | hand keys | **BoneDry** `actuate`, `explode`, `turntable`, closed-loop linkages | Good fit, MIT |
| Cloth and hair (a flag, a cape, a cable swinging) | none in 3D | **BoneDry** XPBD cloth | Nice to have |
| 2D character rigs from SVG (bones, IK, Spine / `.anim.svg` export) | `pixel_rig.js`, `ss_mascot.jsx`, `character_kit.py` | **BoneDry 2D** | Possible later; our AE mascot already works and is editable |
| Lipsync visemes | `lipsync` MCP (AE), `character_kit.py fit` | **BoneDry** `lip_sync` (morph targets) | Ours already fits keys to the voice; theirs would only matter for a 3D mouth |
| Camera moves, cuts, block-outs | `mdna_3d.py` camera rig on token curves, `blocker.py` (cuts), AE camera match | none | **Keep ours** |
| Render with passes for AE (anchors, depth, masks, shadow, emit) | Blender EEVEE / Cycles via `mdna_3d.py` | Jolteon renders stills (EXR + Cryptomatte), no anchors, no sequences, no Windows release | **Keep Blender.** Take Jolteon's oracle idea (below) |
| Tracking, camera solve, screen replacement, roto | Blender solve, `track_points.py`, `screen_track.py`, mattes | none | **Keep ours** |

## Ideas worth taking even without installing anything

These are design ideas, rebuilt in our own code if we take them (as with MotionMaxxing X and the Blender agents in
`docs/OPEN_SOURCE.md`):

1. **A render oracle in `look`.** Jolteon checks every still for framing (hero fill), camera clipping into walls,
   hero occlusion (naming what covers it), exposure (median luminance, % black, % blown) and NaNs, in ~95 tokens.
   Our `look` step has geometry checks; adding these image checks would catch the v2 Blocker problem (a wall cutting
   frame 1) automatically.
2. **Strict edits that roll back.** Their `eval` refuses a broken result and returns to the last good state. Our
   bridge tools could keep a checkpoint per edit (AE undo groups already exist) and report a compact diff.
3. **Motion lint.** BoneDry flags quaternion flips, loops that do not close, velocity seams at the loop point, jerk
   spikes and foot slide. `motion_qa.py` checks pops, freezes and loop closure on the render; a keyframe-level lint
   (before rendering) would be cheaper.
4. **A goal planner over our tools.** "I want the AE comp and the Seedance take" → run only `blocker.py`, the
   keyframe styling and the video model needed, reuse cached results by digest. This is close to what
   `production.py` records; the planner would also decide the order.
5. **A compact spec for the agent.** Each engine prints its whole language in ~500-1,000 tokens (`spec`) and a GBNF
   grammar. Our scene JSON is documented in a docstring; a printed spec per tool (and a JSON schema) would make
   Claude's first call right more often.

## How it would sit in Motion DNA

```
brief / storyboard ──► Motion DNA brain (tags, tokens, styles, brands, characters, production gates)
                           │
          ┌────────────────┼─────────────────────────┐
          ▼                ▼                         ▼
   Sculta (props)   BoneDry (rigged motion)   Hullyeah (clean meshes)      ← optional producers, separate processes
          └──────── .glb ──┴──────── .glb ────────────┘
                           ▼
        mdna_3d.py / blocker.py in Blender: camera on token curves, light, passes, anchors
                           ▼
        After Effects (ss_3d.jsx: pinned live layers, matched camera, GLB in Advanced 3D)
        or a video model (3D Blocker: block-out + styled keyframes + prompt)
```

Rules for it:

- **Separate processes only.** Our code calls the engines' CLI or MCP and reads their `.glb`; nothing of theirs is
  copied into the repo. This is mandatory for Sculta (GPL-3.0) and the cleanest route for the MIT ones too.
- **Optional, never required.** Blender stays the one 3D dependency of the plugin. If an engine is missing, the
  tool says so and falls back to Blender primitives and hand keys.
- **CPU only, Mac-friendly.** All four run on the CPU (Metal is optional on a Mac), so they meet the "no CUDA-only
  tools in the plugin" rule; teammates on Macs are their main target platform.
- **Credits.** A model or rig made by one of them goes into the project's `credits.json` like any outside material.
- **Our look.** Anything shown uses Motion DNA's tokens and The Agent built from its `character.json`.

## Risks

- Very young projects (weeks old, 0.x, one rename); APIs may change. Pin versions in any recipe.
- All benchmarks are theirs, on Apple M1. Nothing is measured on our machines.
- Sculta's GPL-3.0 means it can never be bundled with or linked into Motion DNA.
- Jolteon has no Windows binary; building it needs the Rust toolchain (~1 GB), which this machine does not have.
- BoneDry's animated `.glb` must survive `mdna_3d.py`'s GLB import (Blender's glTF importer brings actions in; our
  wrapper re-centres and scales the model) and After Effects' Advanced 3D (animated GLB playback not verified).

## Proof plan (no paid generation; small downloads, each needs the owner's OK)

| # | Test | Engine (download) | Done when |
|---|---|---|---|
| P1 | Model the 3D Blocker set props (balsa crates, plywood bench, CRT wall monitor, cardboard pillars) as one `.glb`, drop them into `example_robot_lab.json` as `"type": "glb"`, re-render the 4-shot block-out | Sculta via `npx sculta-3d` (~1.6 MB) | the v3 keyframes show real silhouettes instead of boxes, same camera and cuts |
| P2 | Export The Agent's parts from `agent_3d.py` as `.glb`, rig them in BoneDry (pedestal root, head, antenna spring, arms with IK), animate a 3 s "notice, look at the screen, lift a claw" clip, render it through `mdna_3d.py` with anchors | BoneDry Windows zip (~1.0 MB) | the clip plays in Blender, anchors stay on the parts (`pin-compare`), The Agent stays on-model |
| P3 | Clean a generated 3D model and light it with our rig | Hullyeah Windows zip (~1.1 MB) | watertight, under a polygon budget, renders without artefacts |
| P4 | Add Jolteon-style image checks (framing, clip, occlusion, exposure) to `look` | none (our own code) | `look` flags the v2 Blocker frame-1 wall automatically |

P4 needs no download and is the safest first step; P2 is the one with the most value for the "brain".

## Results (2026-12-11, all four run)

Installed outside the repo, each in its own folder under `D:\ai\tools` (hash checked against the release, Defender
scan clean); CPU only, separate processes, nothing bundled.

| # | Result |
|---|---|
| P2 | **Works.** `tools/bonedry.py parts` builds The Agent and exports its 7 rigid groups (`agent_3d.RIGID_GROUPS`: base, body, antenna, upper/lower arm L/R) with their pivots, and writes the rig header (yaw, antenna, shoulders, elbows, contact exclusions). `tools/bonedry.py run motion.bd --out motion.glb` prepends it and runs BoneDry with `--strict` (exit 0 needed). In an `mdna_3d.py` spec the character takes `"motion": "motion.glb"`: each group gets its node's track, applied to our own meshes, so materials, emotions and the sheet stay ours. Named anchors now ride on their part (`mdna_point_parts`), so they follow the rigged motion: a 3 s idle, turn, claw lift with an antenna spring rendered at 0.045 px max pin error (claw, antenna tip, dome light), `motion_qa` clean. Lint keeps LDLJ jerk warnings on the arms (they ride the body yaw), not errors. |
| P4 | **Works.** `look` (MCP `look`, option `hero`) adds shot checks on the scene camera: camera inside an object, the hero hidden and by what (ray casts from the camera to points on the hero), the hero's share of the frame, exposure (median luminance, % black, % blown). A wall put between the camera and The Agent is reported as "Agent is 100 % hidden from the camera, mostly by Side wall"; the clean blocker set reports nothing new. |
| P1 | **Works.** Bench with lamp, mug and coil, slatted balsa crate, taped cardboard tube, CRT monitor: four short `.sculta` scripts, each exported as `.glb` with `--strict` in about a second. Dropped into the blocker shot list as `"type": "glb"` with the same cameras, the four keyframes read as a workshop instead of grey boxes. Sculta stays GPL: the scripts and GLBs live with the project, never in the repo's code. |
| P3 | **Works, modestly.** `weld + fix_normals + audit` with `--quantize` on our robot head GLB: 633 KB to 139 KB, render unchanged (SSIM 0.978 against the original). It did not make it watertight (open by design: separate parts). Worth it for generated or scanned models before they enter a scene, not for our own clean builds. |

