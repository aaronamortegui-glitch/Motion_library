# 3D Blocker: a Blender block-out as the camera guide for a video model

**What it is.** You stage a shot (or a short cut of several shots) in Blender with grey stand-ins and a keyed camera,
render it, and give that clip to a video model as a *reference*: the model takes the camera path, the framing, the cuts
and where things stand from it, and takes everything it must look like from the prompt and from styled keyframes. You
direct the camera like a 3D layout artist; the model does the art department.

Status: research (Dec 2026), tested on Flora with Seedance 2.5 and HappyWan video-to-video. Not part of the plugin yet.

## The three inputs (all three, every time)

| Input | Made with | It tells the model | It must NOT tell the model |
|---|---|---|---|
| **1. Block-out video** (`blocker.mp4`) | `blocker.py` + a shot list | camera path and rhythm, framing, the cuts, object positions and sizes | the look: grey surfaces, CG shading, its light |
| **2. Styled keyframes** (one per shot) | the first frame of each shot restyled with an image model (Nano Banana 3 image-to-image) | materials, textures, light, mood, the character on-model | the camera move (a still has none) |
| **3. Prompt** | the style bible (`styles/<style>.md`) + a per-shot timeline | what each input is for, the world, the light, the emotion, the animation technique | (it is the glue: name every input and its job) |

Skipping input 2 is the most common mistake: with only the grey clip and a text prompt, the model re-skins the
block-out and the result still looks like the 3D (v1 and v2 tests below).

## Steps

1. **Write a shot list** (`example_robot_lab.json`): the set (any `mdna_3d.py` scene keys) plus `shots`, each with
   `frames` (global, so object animation runs across the cuts) and a `camera` (`target`, `distance`, `height`,
   `azimuth`, `lens`, `move`: push / dolly_in / dolly_out / orbit / truck / crane / reveal / static).
   - Close the set: a back wall wide and tall enough that no shot sees the empty world (it leaks into the result as a
     grey sky). Keep side walls out of the camera's path.
   - Give the props their real silhouettes (crates, desk, display), not just cubes, when you can: the model keeps shapes.
     Props can also be modelled outside Blender as `.glb`, for example with [Sculta](https://github.com/wrong-nebula/sculta)
     (see `research/platforms/README.md`, *Related 3D tools*; GPL, not bundled, not tested here yet).
   - Cut early and often if you want energy: the example has cuts at 1 s, 2 s and 3 s, then a 2 s hero shot.
2. **Render**: `python research/platforms/blender/blocker/blocker.py <shotlist.json>` → `blocker.mp4` (24 fps, hard
   cuts), `keyframes/shotNN.png`, `shots.json` (every shot's seconds). Look at every keyframe before going on.
3. **Write the style bible** (`styles/<style>.md`): character (for The Agent, its traits and `never` list pasted
   verbatim from `library/characters/the-agent/character.json`), the world object by object with materials and wear,
   what is on any screen, the floor, the air, the light as sources (key, second source, fill, contrast, colour
   temperatures), the emotion of the place, and the animation technique of the style.
4. **Style the keyframes**: one image-to-image run per shot with the bible + "keep the composition exactly" + one line
   for this shot. Check each against the character sheet before spending on video.
5. **Generate the video** in low resolution first (Seedance draft, HappyWan 480p): `video_urls` = the block-out,
   `image_urls` = the keyframes in shot order, prompt = REFERENCE AUTHORITY (one line per input and its job) + the
   bible + a timeline `[0-1s] Shot 1 …` built from `shots.json`. Upscale only the take you keep.
6. **Check** the result against the block-out side by side (camera follow, cut points) and against the sheet (identity).

## Prompt skeleton

```
TASK / FORMAT   video-to-video, reference mode, 5 s, 16:9, 4 shots with hard cuts at 1 s, 2 s, 3 s.
REFERENCE AUTHORITY
  @Video1  - a rough 3D layout guide: ONLY camera path and timing, framing, cut points, where things stand.
             Take nothing from its look. The result must not look like a 3D render.
  @Image1..4 - the look of shots 1..4: materials, light, mood, the character. Not their camera.
CHARACTER / SET / LIGHT   from the style bible
SHOTS   [0-1s] Shot 1 (@Image1) ... [1-2s] Shot 2 (@Image2) ... with the action and the emotion of each
ANIMATION TECHNIQUE   from the style bible (e.g. stop motion: on twos, boiling, no motion blur, motion-control camera)
CONTINUITY   identity rules, no text, no watermark, SFX only
```

## Results so far (Flora, Dec 2026, all at the lowest resolution)

| Test | Inputs | Seedance 2.5 v2v (draft) | HappyWan v2v (480p) |
|---|---|---|---|
| v1: one orbit + push, prompt "photoreal studio" | block-out only | follows the camera almost frame for frame, but only re-skins it: grey sky and plain floor stay (1.29 USD) | finished look, but drifts from the camera: starts frontal, turns the orbit into a push (0.695 USD) |
| v2: closed set, structured stop-motion prompt | block-out only | real stop-motion look (wooden crates, felt rug, clay robot), camera kept; Flora's IP check flagged **High** (Android logo 0.89) for the cream robot with antenna (1.29 USD) | clay look, camera close to the guide, but off-model: plus-sign eyes, a red rug (0.695 USD) |
| v3: 4 shots, cuts at 1/2/3 s, style bible, styled keyframes | block-out + 4 keyframes | **every cut and camera move kept**, the keyframes' look in every shot, The Agent on-model, IP Low (1.29 USD) | **same**: cuts, moves and look kept; acts the last beat (lifts a claw); IP Low (0.695 USD) |

**Verdict:** the three inputs together are what make it work. v3 cost 2.19 USD for two 5 s takes (0.21 keyframes +
1.29 + 0.695). Seedance draft and HappyWan 480p are both usable for previs; pick by the acting you need.

Costs are recorded in `docs/LEARNINGS.md` §8.

## Known issues

- **IP check on The Agent**: Flora flagged a stop-motion take as close to the Android logo. Keep every trait of the
  sheet (CRT screen face, red dome light in a collar, antenna leaning right, vents, pedestal) explicit in the prompt and
  in the keyframes; a generic "cream robot with antenna" drifts toward known mascots.
- LTX is not on Flora (Dec 2026). The local route (LTX-2.5 layout-to-render IC-LoRA in the central ComfyUI) exists but
  needs the GPU.
