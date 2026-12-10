---
name: motion-dna
description: Apply, grow and document Motion DNA, a motion library for After Effects that gives AI-made motion its own identity (moves, techniques, scripts, styles). Use when asked to animate layers or text with Motion DNA presets or styles, tune them (duration, intensity, direction, easing), pick animations by energy (soft/medium/dynamic) or use (social, corporate, UI), create a new preset, harvest Animation Composer presets as behavioral reference, or regenerate the GIF thumbnails and the HTML visualizer.
---

# Motion DNA

**Where the repo is.** `tools/setup.py` also installs this skill for every folder (a link in `~/.claude/skills`). When
you are not inside the Motion DNA clone, its path is in `REPO_ROOT.txt` next to this file: every path below is relative
to it, and its `CLAUDE.md` has the rules. If the `motion-dna` MCP tools are missing in this folder, say that
`python tools/setup.py --mcp-user` (run in the clone) lets Claude drive After Effects from any folder.

Read `docs/LEARNINGS.md` before non-trivial AE work: it lists every pitfall already solved (rendering, ExtendScript, Flora, roto, layout, audio).

Our own motion library for After Effects. Everything creates native keyframes/expressions (no plugins).
All repo content is English: write code, comments, messages, metadata and commit messages in English.

## Start here: read the request before building
Motion DNA is a Swiss army knife: never answer an open request with the same thing every time.
1. An **open request** ("I want a video for…", "make something for our launch", "quiero un video…"): call the MCP tool
   `read_brief` with the user's words (and `project_dir` when you work in a project). Without the MCP:
   `python tools/intake.py "<words>"` in the repo.
2. Ask **only** the questions it returns, short and with their options, in the user's language (what it is for and
   where it runs, what they already have, length, feel, the one line). Skip anything they already told you. A whole
   piece adds a few more in the same message (phase 1 below).
3. Propose **2-3 routes** in plain words (a template, a technique or a kit piece, each with a style and the character
   if one was asked for), say what each needs, and build the one they choose.
4. Record it: `read_brief(project_dir=…, chose=[ids])`, so the next brief in that project offers something different.
5. A **precise order** ("apply Land to the selected layers") comes back as `direct`: just do it.
Characters live in `library/characters/<slug>/character.json`: paste its `traits` word for word into every brief or
prompt, respect `never`, and use its emotions, poses and acts by name.

## A whole piece: phases and gates
For anything longer than a move or two (a spot, a reel, an explainer, a social ad), work in phases and stop at each
**gate** for the user's OK. The steps above are phase 1 (run phase 0 before asking their questions); *Timing, notes
and review* below holds in every phase, and CLAUDE.md's *Before every render* closes it.
0. **Preflight, before any question.** Check what the piece needs and report it in **one list**: connected, missing,
   and what each missing piece blocks. After Effects (`ae_status`, panel docked), Figma (the storyboard), Flora or Krea
   (stills, cut-outs, footage), ElevenLabs (VO and music; Krea's `generate_audio` runs it too; sound effects come from
   `add_sound`), a browser (to watch references). Deferred tools count as connected: load them with ToolSearch before
   you call one missing. Go on with what works only if the user agrees. The only command to give the user is setup's
   (`--mcp-user`, above); never hand them build scripts to run in place of a missing connector.
1. **Brief, asked once.** The questions `read_brief` returns (purpose, assets, length, energy, the line) and, in the
   same single message, only what a whole piece needs beyond them and is still unknown: fps and extra formats, whether
   the copy is approved (client work: approved copy only, never invented or "improved"), the brand (`get_brand`; a new
   client: CONTRIBUTING §10), 1-3 references, and what will be delivered. The route the user chooses is the pitch's base.
2. **Pitch (gate).** The concept, a scene table (time · on-screen text · visual · VO) and the numbers: the profile from
   `library/pace_norms.json` (real cuts/min, median shot, picture changes/min), the **sync lock by name** (grid, hit or
   phrase), VO yes or no (and words/min), the one continuous device that carries the piece, what you take from each
   reference, and the energy and tones with the style or brand that carry them (`suggest_mix`, `list_packs`). Up to 3
   open questions. Nothing is built before the OK.
3. **Sound, then the timing lock.** Music first (its measured drops win), then the VO, then a timing table (phrase →
   time) that every cut and word reveal lands on. VO, beyond *Sound first* and *Pace from numbers* below: Spanish and
   Portuguese run 10-15 % longer for the same message; a launch, explainer or manifesto VO covers 50-70 % of the runtime,
   with 1.5-3 s gaps without voice for picture moments; words land on the word and a key word's picture changes 0.1-0.3 s before it is said (CONTRIBUTING §9 rule 16; `prerender_check` measures it); tighten pauses
   over 0.6 s to about 0.45 s. After the cost is quoted (CLAUDE.md), two takes with different voices, one steady
   direction tag per connected read; the user picks; check the transcript against the approved copy.
4. **Storyboard (gate).** In Figma, in a new section, never over existing work: a header (idea, motion system, cast),
   one frame per scene at the comp's size (1920×1080 for 16:9, so its coordinates carry into After Effects) showing the
   real end pose with real copy, fonts and colours, and under it `SCENE 01 · 0:00.0-0:03.0 · NAME`, `VO` with times,
   `VISUAL`, `MOTION`. Notes are **numbers, not adjectives**: background hex, font PostScript name, size, tracking and
   colour, positions; for each animated property from → to, start, duration and token curve (`Arrive` on `Land`);
   stagger, hold, and the transition into the next scene. Add a frame per extra format for the key scenes. Screenshot
   it, fix alignment and overlaps, then show it to the user. After approval, a structural change in After Effects
   updates the storyboard too.
5. **Assets.** Quote USD before generating; versioned names, never overwrite; note source, model or author, prompt and
   license for each. Anything not there yet is a `PLACEHOLDER · …` precomp (CLAUDE.md, editable by default).
6. **Build.** One precomp per scene; the storyboard's pixels become fractions of the comp size (never fixed 1920/1080),
   so `resize_comp` and new formats reflow. The hero acts fully (anticipation, settle, secondary motion); the rest stay
   alive but quiet (a hold is never static, *Restraint*); the camera moves only when the story moves it. **Never drive
   the whole frame with the music** (a kick-driven scale pump or snap reframes read as screen shake): beat-reactivity
   belongs to elements (an accent, a counter, a type hit).
7. **Mix.** `mix_audio` from data (*Timing* below), music shaped by the edit: quieter intro, full on the first drop.
8. **Review (gate).** Scene comps on their own first, then the master: `render_frame` at each entrance, the peak of
   each action and the frame before each cut; `check_layout`; after a preview render `pace_check` and `python
   tools/motion_qa.py`. Tell the user what to preview (comp names, markers), two or three sentences per area changed.
9. **Iterate.** Notes by scene and second, **one kind of change per round** (*Notes by scene and second* below); look
   again, update the storyboard when the structure changed, and save each note as a brand rule (`add_brand_note`; from
   the panel's Agent, end with `RULE:` lines instead).

**The flow is enforced, not only written** (`tools/production.py`, state in `<project>/production.json`; a case lives in
`media/<case>/`). Start it with `production_set(project, init={title, brand, profile})` and keep it current:
`production_set(numbers=…)` with the pitch's numbers, `sync_lock` + `timing_table` after phase 3, `phase=…` as you move.
After the user says OK at a gate, record it with `approve_phase(gate, by, said=<their words>)`; never call it on your own
judgement (a gate they choose to skip: the same call with `waive=<their reason>`). While a project is active, `apply_*`,
`add_*`, `move`, `resize_comp`, `mix_audio`, `render_comp` and `pace_check` answer with a *Production flow* warning when a
gate is open, the lock is missing or a review round mixes kinds of change: read it to the user, nothing was blocked. In
phase 9 open each round with `production_set(round="new", kind=…)` and file each note with `add_brand_note(project=…)`
(or `production_set(note=…)` without a brand). Before calling a render done, `prerender_check(project, comp, comps,
video | render=true, vo=<mix.json>)` runs CLAUDE.md's whole *Before every render* list and records it; explain what stays
with `production_set(explain={id: why})`. `production_status` says where the piece stands; `python tools/production.py
report <case>` is the record for the case study and `HANDOFF.md`.

## Repo pieces
| File | What it is |
|---|---|
| `tokens/superside_motion_tokens.json` | Durations (Tick→Stage), curves (Flat, Land, Launch, Settle, Cruise, Pop, Recoil), font roles |
| `tools/ss_motion_lib.jsx` | `SSM.animate(prop, t0, v0, v1, "<duration>", "<curve>")`, `SSM.animateBezier`, `SSM.font(role)` |
| `tools/ss_presets.jsx` | `SSP.apply` (motion), `SSP.applyFx` (loops), `SSP.applyText` (text), `SSP.applyRecipe` (harvested) + metadata |
| `tools/ss_panel.jsx` | ScriptUI panel for designers (Motion / Text / Effects / Recipes) |
| `library/INDEX.txt` | **Compact index for LLMs**: the only file you need to read |
| `library/library.json`, `library/recipes.json` | Tool-facing catalog and harvested recipes (they generate the HTML/INDEX) |
| `library/index.html` | Human visualizer with filters |
| `bridge/` | AE bridge: `.jsx` jobs in `inbox/` → result in `outbox/<name>.txt` |

## Tags and references (read first)
- `library/tags.json` tags every preset, curve and technique (roles, targets, channels, direction, energy 1–5, tones);
  `library/packs.json` tags every style. MCP: `list_tags`, `suggest_mix`, `list_packs`.
- A reference analysis (brand/video → energy range + tones + observed moves/curves/techniques) goes to
  `library/references/<slug>.json` and through `match_reference`. Build what fits; **create what is missing** (presets,
  token curves, transitions, techniques), tag it in `tools/tag_library.py`, render the samples
  (`bash tools/rebuild_previews.sh`) and add a style. CONTRIBUTING §8 has the steps.
- **Brand profiles** (templates in `library/brands/`, client brands in `library/brands.local/` or their own folder, never
  in the repo): a custom style per brand that learns. Before animating for a
  brand, read it (`get_brand` / `python tools/brand.py show <slug>`) and follow its rules; save every review note as a
  rule (`add_brand_note` / `python tools/brand.py note <slug> "…" --cat … --why …`). Apply its style with `apply_brand`
  or the panel's *Brands* category. CONTRIBUTING §10.

## Existing animation: modify it, or generate it
When the layers already move, keep their animation unless the user says replace: `apply_preset` / `apply_pack` /
`apply_brand` take `existing` = `modify` (default: keyframe values stay, timing scaled by `duration`, every segment
re-eased with the preset's or style's curve) or `replace` (channel by channel: properties the new preset does not animate keep their keys). Layers with no animation get the preset generated. In ExtendScript:
`SSP.animationOf(L)`, `SSP.restyle(L, {factor | frames, ease | bz})`, `SSP.smartApply(L, name, existing, generateFn)`, `SSP.replaceWith(L, generateFn, isText)`, `SSP.brandTiming(comp, layers, timing, curves)`.

## Picking a preset
Read ONLY `library/INDEX.txt` (one line per preset: `kind|name|channels|energy s/m/d|use`, tokens in the header).
Do not open `index.html`, `library.json`, GIFs or MP4s to decide: they are for humans/tools and waste context.
Rules:
- Dynamic video / social → `dynamic` (Scale Pop, Squash Warp, Jitter, Chars Pop) + `Tick` stagger.
- Corporate / explainer / UI → `soft` (Fade, Fade Up, Blur In, Words Fade Up).
- Presentations / general → `medium`.
- Text layers always use `SSP.applyText`, never `SSP.apply`, when you want per-character/word animation.

## Applying in AE (bridge)
1. Write the job inside `tools/` (so relative `#include`s resolve), e.g. `tools/_job_title.jsx`.
2. Run it: `bash tools/bridge.sh tools/_job_title.jsx` (starts the bridge if needed, waits, returns `OK` or `ERROR line N`). Delete the job afterwards.
```js
#include "ss_presets.jsx"
(function () {
    var c = app.project.activeItem;            // or find the comp by name
    var L = c.layer("Title");
    SSP.applyText(L, "Chars Rise", "both");    // in + out
    return "ok";
})();
```
3. Verification render: through the AE render queue (`tools/render_comps.jsx` + `tools/wait_files.sh`), or `aerender` only if the project has NO Animation Composer layers (with them `aerender` hangs). Check frames with ffmpeg (contact sheet with `tile`).

## Creating a new preset
1. Add it to `tools/ss_presets.jsx` (object `P`, `FX` or `TX`) with `channels`, `energy` (soft/medium/dynamic), `use` and `in`/`out` built only with `SSM.animate` + tokens.
2. `bash tools/expand_library.sh` → thumbnail comps, render (AE queue), GIFs, `library.json`, `index.html` and `INDEX.txt`.

## Growing it with Animation Composer (behavior only)
- Never decrypt `.mhcitem/.mhitemdata`, never modify the extension, never enable CEP debug modes.
- Flow: the user opens `tools/ss_harvest_station.jsx` in AE (section + Start) and the same folder in the AC panel → `python tools/ac_driver.py run` (UI automation: double-clicks each thumbnail, waits for the entry in `research/harvest/station/_log.csv`, scrolls; ESC stops; run `calibrate` and `preview` first) → `bash tools/expand_library.sh` (name OCR, `harvest_to_library.py` → `library/recipes.json`, thumbnails, index).
- Recipes are applied with `SSP.applyRecipe(L, id, "both")`; they reproduce the behavior with our own keyframes/expressions.

## Asset packs (SFX, overlays) — local only
Animation Composer's asset packs (≈300 SFX, light leaks, grain, film burns, VHS, glitch masks, textures) are licensed: never copy them into the repo or publish them.
1. `python tools/fetch_free_assets.py` (free CC0 packs into `assets.free/`, git-ignored: Unity Labs fire/smoke/explosion sequences, Kenney particles, SFX and jingles), then `python tools/index_assets.py` → `library/ASSETS.local.txt` (git-ignored): `type|category|name|seconds|mean dB|peak dB|flags|path`. Free packs carry the flag `cc0`; place VFX sequences with `SSA.vfx` or MCP `add_asset` type `vfx`.
2. Pick by category (sfx: whoosh, ui, impact, glitch, slide, sparkle, cartoon, sci-fi, film, riser; overlays: light-leak, grain, film-burn, scratches, vhs, glitch, film-texture). Avoid `loud` SFX for UI sounds, or drop them 12 dB or more; trim `long` ones with `len`.
3. In AE: `#include "ss_assets.jsx"` → `SSA.sfx(comp, name, t, gainDb, len)` and `SSA.overlay(comp, name, t, blend, opacity)` (blend defaults by family: light leaks/burns screen, grain/film overlay).

4. **Freesound and credits:** `list_assets source=freesound query=…` (CC0 only; `license=by` adds CC-BY, credited for you) → `list_assets preview=<id>` for the user to listen → `add_asset name=freesound:<id>`. No key or offline: the local packs and the sounds downloaded before. The key lives in the OS keychain (`python tools/freesound.py key`, typed by the owner): never ask for it in chat. Every import (packs, Freesound, `import_media` with `credit={model, prompt}`, `add_sound`, `mix_audio`) lands in the project's `credits.json`; run MCP `credits` before delivery.

## MCP, markers, packs and classics
- **Sound by default:** when an animation is final, `add_sound` gives it sound effects made in code (Tone.js kit in
  `tools/sound/`, `tools/sound_kit.py`): it reads the comp (cuts, big moves, pops, text, `sfx: <name>` markers) and
  adds one audio layer *Motion DNA sound*. Skip it only for silence or muted pieces; rerun after retiming. Listen to
  the kit: `tools/sound/kit.html`.
- **Open-source engines** (`docs/OPEN_SOURCE.md`): `apply_spring` (react-spring / anime.js springs and eases, beyond
  the tokens' ~8 % overshoot), `physics` (matter.js fall / drop_in / burst, baked to keys), `gl_transition` (73 shader
  wipes as luma mattes), `add_fx` (confetti, fireworks, sparks, scribble around a layer, flowfield, gradient, helix3d,
  drop3d), `record_screen` (OBS).
- **3D:** `render_3d` (a scene JSON: objects, GLB models, a rig from `library/3d.json`, a token camera move, anchors)
  renders in Blender in the background; `import_3d` brings it into AE with a null per anchor and the matched camera and
  pins layers to anchors (`pins: [{layer, anchor, dx, dy, scale, mode, behind}]`); `add_model` puts a GLB in Advanced 3D with the
  same camera moves. Keep labels as live text; check `pin_error_px` when the scene has markers.
- If the `motion-dna` MCP server is available, use it: `list_presets` / `list_packs` / `list_assets` to choose, `apply_preset` (phase in|out|both, `marker_timing`) / `apply_pack` / `add_asset` to act, `import_media` to bring a file or an https URL (a Krea or Flora generation, a Figma export) into the comp (downloaded into a `generated` folder next to the project, placed at a time, scaled to cover), `render_frame` to look at the result (several times at once; the frames come back as images), `contact_sheet` to judge timing and easing of a whole animation in one grid, `compare_frame` to match a reference image (render | reference | difference), `apply_transition` to link two layers (one leaves as the other arrives), `matte` / `text_behind` for cut-outs and text behind a subject, `check_layout` before calling a build done (overlaps, safe area, size, contrast), `resize_comp` for social resizes (9:16, 1:1, 4:5 or WxH; keys kept, content reframed into the title-safe area, QA run on each), `versions` for one comp per row of data (languages, A/B, offers; texts, footage, colours), `animate_to_audio` to drive a property from the music or voice (level, hits, beats), `list_kit` to see every building block beyond presets with energy and tones, `solid_transition` for flat transitions over a cut or clip-to-clip moves (46 named looks), `add_element` for 27 self-sizing elements (titles, callouts, counters, timers, social, quotes, lists, chat, rating, cinematic titles, glass card, the logo end card…), `add_shape` for animated shapes and Shape-Elements families, `move` for 3D flips/hinges/orbits/fly-ins, `animate_text` for per-unit text animation and typewriters, `add_captions` for word-timed captions, `add_look` for backgrounds and finishing looks, `add_behavior` for behaviours (an algorithm apart from what it draws: bubbles, voronoi, flow, spring, rope, growth… into a shape, background, text matte, element box or transition; `line_boil` makes any layer hand-drawn), `keyframes` to re-time what is there (stagger, mirror an entrance into an exit, sequence, loop, bake, copy animation between layers) and `anchor_point` to move an anchor without moving the layer. `list_resources` lists outside resources (open-source scripts, CC0 VFX, sound effects, royalty-free music) with their license and when to use them; ask the user before downloading any of them. Never save the AE project unless asked.
- The kit (`library/kit.json`, `library/transitions.json`; `list_kit`) is also browsable in the panel (*Agent › Library › Kit*), `docs/CATALOG.md` and `library/index.html`. Videos made for Motion DNA itself close on our logo: `add_element(kind="end_card")` (technique *Stroke build*; manual in Figma "Motion DNA — Logo & Library"). Keep the logo out of other previews.
- Marker timing: `SSP.markerTiming(true)` before applying adds layer markers `SS in` / `SS out`; moving them retimes the animation (expression remap, the curve is kept). Off by default for scripted builds.
- Packs: `SSP.applyPack(comp, "Dynamic"|"Elegant"|"Modern"|"Playful"|"Tech", layers?, phase?)` classifies layers by role (title/subtitle/body by font size, shape, media, logo by name) and applies the role's preset.
- Classics (`family: "classic"` in INDEX): animate.css 4.1.1 (MIT) effects as native keyframes; same `SSP.apply` call. Attention moves (Rubber Band, Tada, Heart Beat…) play at the `in` time.

## HUD overlays, scenes and edits
- `tools/ss_hud.jsx` (`#include "ss_hud.jsx"`): `SSHUD.init(comp)`, then `SSHUD.bracket({anchor:"TRK face", size:[w,h], label, t0})`, `SSHUD.callout({anchor, offset:[dx,dy], title, lines:[...], t0, color})`, `SSHUD.meter({at:[x,y], label, value, t0})`, `SSHUD.chip({anchor, offset, text, color, t0})`. Anchors are tracking nulls named `TRK <name>` (anchor point at the null center).
- Tracking: `python tools/track_points.py clip.mp4 tracks.json --regions regions.json --debug debug.mp4`; pick regions from a gridded first frame (`ffmpeg ... drawgrid`), check the debug sheet, and give items that leave the frame a `t1`.
- Scenes are JSON (`media/whisky/scenes.json` is the reference): `bash tools/bridge.sh tools/build_scene.jsx`. Edits (cut + music + Animation Composer SFX by name + end card): `media/whisky/edit.json` → `bash tools/bridge.sh tools/build_edit.jsx`. Render with `render_comps.jsx`; target about -16 LUFS for web.
- Roto/depth: add `"matte": "<people matte .mov>"` to a scene to get `behind` text between background and people; `contour` items read `tools/matte_contours.py` JSON (use `--split-x` when people touch); `faceScan` needs the plate layer named "Plate". Breakdown: `tools/build_breakdown.jsx` (scenes.json → `breakdown`). Full worked example: `docs/case-studies/the-1974-boardroom.md`.
- Edits: shots may carry `"freeze": {"at", "dur", "title", "sub", "titleAt", "x", "y", "lineW"}`; place `vo` and `sfx` with `{"shot": i, "local": s}` so freezes shift them; music auto-ducks under VO (`duckDb`). VO: one ElevenLabs v3 file per line, trimmed + loudnorm; size freezes from measured line lengths.
- Organic lines: use `Organic Draw` (draw and stay) or `Organic Stroke` (traveling) instead of `Line Draw`; for any property use `SSM.animateStops(prop, t0, v0, SSM.organicStops(v0, v1, frames, seed))`.
- Layout rules (CONTRIBUTING §9, checked by `tools/check_layout.jsx`): no text on text, 40 px safe area, labels that do not fit sideways stack into up to 3 lines (`wrap`, `label` arrays, `labelSide`), ≥ 32 px, contrast or a `"card": true`, nothing on faces (anchor callouts on the torso; `tools/face_boxes.py` → `"faces"`), no cut inside a word, audio tails past cuts, key moments on the beat.
- Techniques by script: people mattes `tools/video_matte.py` (InSPyReNet, local GPU), head/body tracks from a matte `tools/matte_points.py`, planar (2.5D) tracks `tools/planar_track.py` → `planar` items, HUD `rays` (halo) and `burst` (action lines), freeze `mono` + `split` (person in colour, name on both sides), `screen` (corner-pin a comp or clip onto a screen) and `pixels` (pixel art) in `build_explainer.jsx`.

## Timing, notes and review (a piece with a voice or a beat)
- **Sound first.** Time the voice before the scenes: `audio_markers(layer=<VO>, mode="phrases")` puts a marker per
  spoken phrase and returns the timing table; `audio_markers(layer=<music>, mode="beats", every=2)` gives the beat grid.
  Cuts, word reveals and hero moves land on those markers; `duck=<music>` lowers the music under the voice. Keep a voice
  near 2 to 2.5 words per second and start the first word around 1 s in.
- **Pick one sync lock and name it in the pitch.** Grid (every shot a whole number of beats; `mode="bars"`), hit (cuts on
  the strong hits; `mode="cuts"` gives them already 2 frames early: cut before the hit, never after) or phrase (cuts on the
  voice-over). Put the big moments on the measured `mode="drops"`: generated music rarely drops where the prompt asked;
  `python tools/audio_markers.py scan <tracks>` picks among candidates by numbers.
- **Pace from numbers, not adjectives.** Before pitching, read the group that fits in `library/pace_norms.json` (a fast
  brand reel: 45-75 real cuts/min, median shot 0.5-0.9 s, 120-190 picture changes/min; most reels have no voice-over;
  a VO film runs 100-165 words/min). A dead hold (nothing moving for 1.5 s or more, the norm's definition) needs something moving inside it; `motion_qa`'s
  3 s frozen-frame check is the hard floor. After a preview render,
  `pace_check(video=…, profile=…)` scores it and draws the timeline; fix holds, pace or sync and check again.
- **Mix last, from data.** `mix_audio(spec=<mix.json>)`: VO phrases, music ducked under them (-12 to -15 dB under dense
  music), a 0.3-0.5 s music stop before one drop or before the logo, -14 LUFS for a VO film (-10/-11 for a music-only
  reel), -1 dBTP. Read the "VO over music on speech" line: a median of 10 dB or more.
- **End poses first.** Agree on the last frame of each scene (Figma storyboard, or `render_frame`) before animating
  the moves between them. Every final pose holds at least 1 s.
- **Timing on the tokens.** Entrances Arrive or Sweep, exits Glide, micro-moves Tick or Blink, staggers 2 to 4 frames
  per word; Stage for a camera or a big reveal. Tech feels crisp (Arrive), lifestyle calm (Sweep, Stage).
- **Notes by scene and second.** Ask for and write notes as "S03, 12.3 s, the cursor is too slow", not "more dynamic".
  Turn a vague note into a principle (`library/glossary.json`, Principles): more travel (exaggeration), an answer to the
  main move (secondary action), an arc, firmer timing (weight). One kind of change per round, then look again.
- **Interface stories.** `add_element(kind="cursor")` is a named collaborator cursor that clicks on arcs and leaves;
  `kind="selection"` drags a marquee open; `animate_text(font_swap=True)` swaps display faces per letter and settles on
  the brand font (After Effects 2025+). Two cursors with two names read as people working together; never leave a
  cursor parked on screen.

## The 12 principles, in motion graphics
Use them to decide how a thing moves and to turn a vague note into a change; the words to say them are in
`library/glossary.json` (Easing, Movement, Principles).
1. **Squash & stretch:** an impact deforms a few frames (105/95, volume kept); never on type or a client logo.
2. **Anticipation:** a 3-5 % move against the main one first (`Wind-up`).
3. **Staging:** one idea per frame; a frame that needs explaining fails.
4. **Pose to pose:** the end poses first (*End poses first*), then the moves between them.
5. **Follow-through & overlap:** parts stop at different times; overshoot (`Pop`) is follow-through for UI.
6. **Slow in, slow out:** almost everything eased on the token curves: `Land` for entrances, `Settle` for exits,
   `Launch` only for an exit that chains into the next entrance; `Flat` for opacity and micro-interactions.
7. **Arcs:** things travel on curves, not on rails.
8. **Secondary action:** a float, a ripple on a click, a settle; never louder than the hero.
9. **Timing (weight):** timing tells weight before any effect does (*Weight*; durations in *Timing on the tokens*).
10. **Exaggeration:** a little past real so it reads small, and stop before it turns theatrical.
11. **Solid drawing:** one grid, margins, baselines and perspective across every scene and format.
12. **Appeal** (*Restraint* in the glossary): simple and clear; cut any motion that does not serve the message.

## Typography
Use `SSM.font("display" | "ui" | "ui_regular")`: returns Instrument Serif / Inter Tight when installed (files in `assets/fonts/`, OFL), otherwise Georgia / Arial. Never hard-code font names.

## Renders and media
- Test comps: list them in `research/_render_list.txt` → `bash tools/bridge.sh tools/render_comps.jsx` → `bash tools/wait_files.sh research/_render_expected.txt` → `renders/<comp>.mp4`.
- Uploading local files to Flora: `flora_create_asset(source="signed-url")`, then `python tools/signed_upload.py <file> '<upload json>'`.
- Never call `app.newProject()` in jobs: rebuild only your own comps (find them by name and remove them) so the rest of the project survives.

## Known ExtendScript pitfalls
- Regex `/\\/g` breaks the parser → use `.split("\\").join("/")`.
- `new File()` with `#` in the name fails → use `Folder.getFiles("Name*")`.
- Parenting by script keeps the world position → parent first, then set the position.
- Properties with ranges (text selectors ±100) → the lib already clamps.
- Syntax check: strip `#include` lines and run `node --check` on a `.js` copy.
- `rq.render()` does not run inside the bridge task → `render_queue.jsx` / `render_comps.jsx` schedule it with `app.scheduleTask`, and `wait_files.sh` waits for the files.
- Recipe ids contain `__`: comp names are `GIF__<kind>__<rest>`; take everything after the second `__`.
- Windows console: export `PYTHONIOENCODING=utf-8` (the scripts already do).
