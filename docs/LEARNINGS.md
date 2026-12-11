# Learnings

Everything we learned building Motion DNA and *The 1974 Boardroom* test, written so the next person (or LLM) doesn't have to rediscover it. Keep this file up to date when something new bites you.

## 1. Driving After Effects from an LLM

| Topic | What works | Why |
|---|---|---|
| Control channel | `tools/ss_bridge.jsx` runs inside AE and polls `bridge/inbox/*.jsx` every second; `bash tools/bridge.sh tools/<job>.jsx` writes the job, waits and prints `OK`/`ERROR line N`. | `AfterFX.exe -s/-r` gives no feedback and modal alerts block AE. A file bridge returns results and error lines. |
| Start the bridge | `AfterFX.exe -s "$.evalFile(new File('<repo>/tools/ss_bridge.jsx'))"` (bridge.sh does it if `bridge/outbox/_bridge_started.txt` is missing). | Running it twice toggles it off — only start once per AE session. |
| Return values | Wrap jobs in an IIFE that `return`s a string. | `$.evalFile` returns the last expression; that string lands in the outbox. |
| Never `app.newProject()` in jobs | Rebuild only your own comps: find them by name, `remove()`, recreate. | A new project + save wipes everything else (calibration comps, sections, other scenes). |
| Relative paths | Every script computes `SS_ROOT = File($.fileName).parent.parent`; `#include "ss_presets.jsx"` resolves relative to `tools/`. | The repo works when cloned anywhere. Keep jobs inside `tools/`. |
| Syntax check | Strip `#include` lines, `node --check` a `.js` copy. | Catches typos before AE does (AE errors are slower to read). |

### ExtendScript pitfalls we hit
- Regex `/\\/g` breaks the parser → use `.split("\\").join("/")`.
- `new File()` with `#` in the name (Animation Composer asset packs) fails → `Folder.getFiles("Name*")`.
- Setting `layer.parent` by script keeps the world position → parent first, then set the position.
- Shape layers drawing comp-space paths from expressions need layer position `[0, 0]`.
- Range-limited properties (text selector Start/Offset ±100) reject overshoot values → `SSM` clamps automatically.
- Text reveal: with *Ramp Up* the first characters are never hidden; animate the selector **Offset** from `-W` to `100` (End = W) instead of Start.
- Track mattes by script: `layer.setTrackMatte(matteLayer, TrackMatteType.ALPHA)` (AE 2023+); hide the matte with `enabled = false`.
- Shape modifier match names are not what the UI says: *Wiggle Paths* = `ADBE Vector Filter - Roughen`; `ADBE Vector Filter - Wiggler` is *Wiggle Transform*. Probe unknown match names with a throwaway comp (see `harvest_lib.jsx` style loops).
- `SSM.animate` on a mask path failed (KeyframeEase got NaN) → the average speed of a `Shape` value is `Shape - Shape` → paths ease with influence only (speed 0), handled in `avgSpeed`.
- A mask set with `setValue` throws once the property has keys (a preset applied in and out on one layer) → write the path only when `numKeys === 0`.
- *Motion Tile* by index: 7 = Phase (angle), 8 = Horizontal Phase Shift (checkbox); a 2D layer's rotation is `ADBE Rotate Z` (there is no `ADBE Rotation`).
- A full-frame plate built by an element and sent to the bottom with `moveToEnd()` lands under the scene's own footage → put it right under the piece's lowest layer (`moveAfter(lowest(layers))`).
- `rq.render()` does nothing inside a scheduled task (the bridge) → schedule it with `app.scheduleTask("app.project.renderQueue.render()", 200, false)` and wait for the files (`tools/wait_files.sh`).
- A locked layer can't be reordered (`moveToEnd`) → lock at the very end.
- **A different font per letter needs no layer per letter** (AE 2025+): a Source Text expression can style one character
  at a time, `text.sourceText.style.setFont(name, i, 1)`, chained per index (`SSTX.fontSwap`). The kit we reviewed
  (MotionMaxxing) split the word into a layer per letter and keyed Source Text; one layer stays editable and retimable.
- `setTemporalEaseAtKey` / `setSpatialTangentsAtKey` need as many values as the property has: Scale is always 3
  (`[100, 100, 100]`), a Position tangent is 3 long when the value is → pad 2D values with a 0 before calling.
- Source Text keyframes hold the first key's value before it: key the start style at the start too, or drive it by expression.
- `Property.setValueAtTime(t, v)` takes **composition time**, not layer time. Offset keys by `layer.startTime` (this broke freeze frames on every shot except the first).
- Time remap: enabling it resets the layer out point, and removing *all* its keys hides the property ("parent property is hidden"). Set your keys first, then delete AE's default keys that aren't yours.
- Font names must be PostScript names; AE only sees newly installed fonts after a restart. Use `SSM.font(role)`.
- **"The source compression type is not supported"** on import (2026-11-25, explainer build) → YouTube downloads are
  often VP9 video and/or Opus audio, which AE cannot read → probe first (`ffprobe -show_entries stream=codec_name`) and
  transcode only those to H.264/AAC into the project's own footage folder (git-ignored); never touch the originals.
- `TextDocument.allCaps` is read-only from a script ("Unable to set allCaps") → uppercase the string itself.
- **A path drawn in comp coordinates lands off screen** (explainer v02 guide line, 2026-11-25) → a new shape layer sits
  at the comp centre, so its path is offset by (960, 540) → set the layer Position to [0, 0] before drawing comp-space paths.
- `float` is a reserved word in ExtendScript ("Expected: (" on `function float`) → name helpers `drift`, `hover`…
- **Looping short footage with Time Remap silenced the audio breaths** → only loop enabled video layers; audio-only uses
  of an .mp4 (disabled video) keep their own timing.
- ElevenLabs account out of credit → the same voices (Chris, Multilingual v2) run through Flora MCP
  (`t2a-elevenlabs-tts`, ~USD 0.12 per 1,350 characters, no timestamps: get word times with faster-whisper).
- **AE ignores per-user fonts**: fonts installed only for the current user (`%LOCALAPPDATA%\Microsoft\Windows\Fonts`) are missing from AE's font cache and render as Times (`app.fonts.missingOrSubstitutedFonts` lists them) → install them *for all users* (right-click › Install for all users) and restart AE. Builders pick the first font of a list that is not substituted, so they fall back to Arial instead of Times.
- **Inter Tight never matched `InterTight-Bold` etc. in AE** (`app.fonts.allFonts` listed no Inter Tight at all, even after restarts) → the repo ships it as one variable file (`InterTight[wght].ttf`) and it was registered per user only → instance static weights with fontTools (`varLib.instancer`, wght 400/500/600/700/800, name IDs 1/2/4/6/16/17 set to `Inter Tight` + style and PostScript `InterTight-<Style>`) into `assets/fonts/static/`, install those and Instrument Serif for all users (elevated copy to `C:\Windows\Fonts` + HKLM registry values) and restart AE; it then lists all seven with the exact PostScript names the builders use.
- **Expressions (JavaScript engine):** arrays have no `+`/`-` (`[1,2] + [3,4]` is a string) → `add()`/`sub()`; `value.points` is undefined on a Mask Path → `thisProperty.points()/inTangents()/outTangents()`.
- **`random()` is seeded per layer and property**, so two properties never draw the same numbers (plexus lines did not meet their dots) → shared positions use a hash, `frac(sin(n * 12.9898 + 78.233) * 43758.5453)`, plus `noise([seed, time])` for drift.
- **A one-point mask path renders black in the render queue**: an expression that returns `createPath([[x, y]])` (an empty fan slice) previews fine and `saveFrameToPng` is fine, but the render queue (multi-frame rendering) outputs black from that frame to the end of the comp. Always return at least a tiny triangle.
- **A hold must never be static (in · hold · out)**: next to plain LLM animation (linear keys, everything at once, a still hold, a hard cut) Motion DNA only reads clearly better when every scene has an entrance on token curves, a living hold (a slow camera push of ~3.5 %, a floating hero, a breathing accent) and a staggered exit on Launch before the cut. Entrances alone still felt static in review (`docs/case-studies/claude-vs-motion-dna.md`).
- **Building a filled logo stroke by stroke**: a traced logo is one compound outline, so Trim Paths has nothing to draw. Split it into pieces with a morphological opening (`tools/logo_parts.py`: what survives an opening of ~14 px at 1024 is the thick strands, the rest are the thin lines), take each piece's skeleton longest path as its centre stroke (wide enough to cover it, round caps, ends extended) and draw it under an alpha matte of that piece's own outline. A skeleton of the whole logo splits at every junction and chaining the branches never reads clean; per-piece skeletons are single lines. `cv2.ximgproc.thinning` is missing from the standard OpenCV wheel: a vectorised Zhang-Suen in NumPy is enough.
- **Granular build edges**: Roughen Edges on the built mark, Border animated from ~9% of the mark height to 0 as the last piece lands. Edge Type 1 (Cut) only erodes alpha; 2 adds an orange edge colour. Scale can't go below 10. A traced logo (integer polyline) also needs its outline smoothed along the contour with corners pinned (`tools/logo_to_shape.py`) before it looks clean at size.
- **Turbulent Displace Amount is a strength, not pixels**: ~55 gives a liquid gradient; 200+ tears holes in the layer.

- **Reframing a comp without touching its keys** (`resize_comp`): parent the layers to a null whose transform is identity first (anchor and position `[0, 0]`), so AE compensates nothing, and only then give the null its anchor/position/scale. Parenting under a non-identity parent rewrites the child's values. Measure where layers *rest* (after their last entrance key, boxes clipped to the frame) or entrances from off-screen inflate the content box. One uniform scale makes 16:9 text unreadable in 9:16 (120 px → 29 px): group layers that rest together and let each group keep its size. Layout checks must walk the whole parent chain: a chip's text under its chip under a rig was misplaced by a one-level calculation.
- **Resizing kit elements: boxes left their text, the glass pane stayed behind** (first real test, a brand scene of a title, a chip and a glass card): elements draw their box, rule and subtitle from the text's `toComp()` corners, which is comp space written into a layer that is assumed unparented; under a rig null it was transformed twice. The controller null they read was measured as a separate group, and the masked adjustment layer of the glass card (its source is the whole frame) counted as a background and merged everything else into one group. Fix in `tools/ss_resize.jsx`: layers that read each other by `layer("…")` move as one group, every `X.toComp(…)` in a parented layer is rewritten to come back into the parent's space (`parent.fromComp`), adjustment layers, nulls and disabled layers take no room when measuring, and a masked adjustment layer is content, not background. Groups that collide when 16:9 folds into 9:16 are stacked in reading order and centred in the safe area; shrinking them (the first try) took the text down to 20 px.
- **Helper names in `ss_presets.jsx` share one scope**: a new `function wipe(L, name, angle)` silently replaced the existing `wipe(L)` and broke *Wipe Reveal* ("Unable to call property… undefined"). Grep `function <name>(` before adding a helper; the Style Map set uses `linearWipe`.
- Multi-key curves (Pop, Recoil, Nudge, Wind-up, Snap) have no 2-key `ae.out/in`: `SSM.animate` dispatches them by their token fields (`overshoot`, `anticipation`, `jump`), and `easeSegment` (the panel's Easing control) re-eases them with their closest 2-key token.
- **Scheduled tasks from a `#targetengine` job did not reach the panel** on the second recording (the `SS_PANEL` calls were no-ops), while the same call sent as a normal bridge job worked. `tools/record_panel.py` drops one bridge job per step into `bridge/inbox` instead.
- **A layer reference dies after `addProperty`** ("null is not an object" on the next line): adding a shape group or effect
  invalidates the JS objects you held for that layer → keep `layer.index` and re-fetch `comp.layer(index)` after every
  `addProperty`, then read the new property by index (`property(numProperties)`).
- **Matchnames that are not what the UI says:** a 2D layer's rotation is `ADBE Rotate Z` (not `ADBE Rotation`);
  `textDocument.tracking` must be an **integer** (240.000001 throws "is not an integer": `Math.round`); a spatial
  property (Position) takes **one** `KeyframeEase` per key, a 3D Scale takes three; ExtendScript has no `forEach`.
- **Shape layers drawn with absolute vertices sit in the wrong place**: `addShape()` puts the layer at the comp centre, so
  a path built from comp coordinates is shifted by (w/2, h/2) → set Position and Anchor Point to `[0, 0]` on any layer
  whose path you build in comp space (callout lines, live curves, leader lines).
- **Extending nested precomps: extend the source first.** Setting `layer.outPoint = 25` while its source comp is still
  20 s long clamps the layer at 20 s even after the source grows (the panels vanished after second 20, the outPoint
  read 25) → recurse into the source comp, then set the layer's outPoint. Screen comps that must outlive their length:
  time remap with `Math.min(time, source.duration - 0.05)`.
- **Time remap can refuse to key** ("can not set value at time… property is hidden") on some footage layers → use
  `layer.stretch` and `startTime` for slow motion instead.
- **`copyToComp` does not keep the stacking you expect**: copied layers landed under the full-frame shot they belong
  on (the box hero lost its whole type column) → after copying, `moveBefore` the overlay layers above their plate.
- **A literal newline in a generated JSX string** ("Unterminated string constant"): a Python patch that writes `\r`
  or `\n` must emit the two characters backslash + letter (`chr(92) + "n"`), not the control character.
- **Text preset names are exact**: `SSP.applyText` takes the text list (`Words Fade Up`, `Chars Rise`, …); motion names
  like `Fade Up` throw "Text preset not found". `Tracking Settle` starts very wide and slow: on a 1 s label it never
  reads (and widens the box past the safe area) → use `Words Fade Up` for short labels and counters.
- **Easing a playhead that drives footage:** a time-remap expression that follows an eased key makes the footage crawl
  at the start of the shot (the callouts arrived before the content) → keep the keys linear wherever the playhead plays
  footage at a known rate.
- **`layer.applyPreset(ffx)` changed nothing** (AE 2027, a text preset on a text layer that was not selected) → it
  applies to the comp's *selected* layers: select the target alone first, then restore the selection (MCP `apply_ffx`
  does this and reports the effects and keyframes each layer gained).
- **A MOGRT export from a script waits on a save dialog** when the project is unsaved or has unsaved changes, and that
  dialog blocks the bridge → MCP `essential_graphics(action='export')` refuses until the user saves (we never save).
- **A run_jsx call that timed out lost its answer, and keeping every timed-out job would apply a retried change
  twice** → each job's first line writes `bridge/outbox/<job>.started`. At the timeout a job AE never started is taken
  off the queue (nothing changed, safe to retry); one AE is running stays, the error names its `job_id`, and MCP
  `job_result` reads the answer when it comes. The inbox stub is removed only after a job runs, so it cannot tell
  "queued" from "running": the marker can.
- **`project_tidy` must not remove empty folders by default**: project setup creates empty bins on purpose
  (01_Static_Assets … 05_Master_Comps).

From the MotionMaxxing X kit's gotchas (MIT, 2026-11-03), only what we had not met ourselves:
- **A child came out with NaN transforms, or 6,000 px off screen, right after parenting** → parenting compensates for
  the parent's value at the comp's current time: a parent at scale 0 there (its pop-in not started) divides by zero, and
  a parent that already has an expression (scroll, shake) or is still off screen bakes that offset into the child →
  parent while the parent rests at its final pose with no expression, then key its pop or flight and add expressions.
  In a rig, scale the root last: a 205 % root parented first gave every part 48.8 %, and expressions that read one
  part from another mixed units (legs flew off the body on a hop).
- **A hidden box still showed its text** → children inherit scale (a parent at scale 0 hides them) but not opacity or
  in/out points → set the children's in/out with the parent's and drive their opacity from it by expression.
- **An expression set after `moveTo()` landed on another property, with no error** → moving a shape group invalidates
  the references to it and its siblings, and the stale object now points at a neighbour → set expressions and keys
  before moving, or fetch the property again by name after.
- **A 2-frame flash ran to 27 s** → setting `inPoint` after `outPoint` pushed the out point later by the new in point
  (AE 26) → set in first, then out; when the new in is past the current out, set out, read it back and set it again.
- **A pop blew a logo up to full frame** → the pop was keyed to an absolute 100 % on a layer that rests at 30 % → key
  pops and stamps as factors of the layer's own scale.
- **Text on a closed path overlapped itself** → the line was longer than one lap of the path → fit it to one lap (size
  or tracking from the path length), or use an open path.
- **An icon in a text layer rendered as nothing** (⏱, some arrows) → the font has no such glyph → draw icons as shapes.
- **A text selector's Units or Max Amount was "not found"** → both live in the Advanced group →
  `sel.property("ADBE Text Range Advanced").property("ADBE Text Range Units")` (2 = index) and
  `"ADBE Text Selector Max Amount"` in the same group.
- **Rotated shape groups swung out along a diagonal** → a group turns around its own anchor → put the offset in the
  group's transform position and keep the path at `[0, 0]`.
- **Strobe negatives turned brand colours purple** → Invert ran before Tint → Tint first, then Invert.
- **A white flash blew a light scene out** → Add-blend white at full strength → about 40 % for about 4 frames, or flash
  only on dark scenes. **A Difference-blend overlay (grid, timecode) turned mint fields magenta** → pure white in
  Difference inverts the field → a mid grey (`#B4B4B4`).
- **Setting a 3D property threw on one renderer only** → the renderer match names are not the menu names:
  `ADBE Advanced 3d` is Classic 3D, `ADBE Calder` is Advanced 3D (3D model layers, environment light; refuses layer
  motion blur), `ADBE Ernst` is Cinema 4D (extrusion, along local +Z; no Blur Level, no reflections) → choose by match
  name and wrap renderer-only properties in try/catch.
- **A long job "timed out", and running it again built everything twice** → After Effects keeps running a script after
  the bridge or the MCP call stops waiting (20+ text precomps, hundreds of shape groups, ~150 layers with expressions)
  → never re-run blindly: query the project (does the comp exist, how many layers), then continue from there; split
  big builds into stages of 30-55 s, and patch a small fix in place instead of rebuilding a scene.
- **A shape that grows to "cover the frame" never quite does** (shape portal, 2026-12-09): a logo or an arch scaled up
  leaves the corners or its concave parts open at the cut, however big the end scale → the matte also holds a
  full-frame rectangle whose group opacity switches on at Progress 100, so the incoming scene owns the frame exactly at
  t; keep the end scale modest (~1.6 frame diagonals across the shape's narrow side) or the growth is spent early.
- **Track mattes from a script:** AE 2023+ `layer.setTrackMatte(matte, TrackMatteType.ALPHA)` takes a matte anywhere in
  the stack (then hide the matte with `enabled = false`); older versions need the matte right above and
  `trackMatteType` → `setMatte()` in tools/ss_transitions.jsx does both.
- **Linear Wipe's angle** reveals from the side opposite the angle: 90° wipes in from the right, 270° from the left.
- **matchNames that look right but are not:** a mask's expansion is `ADBE Mask Offset` (not "Mask Expansion"); Linear
  Color Key is `ADBE Linear Color Key2` (properties -0003 key colour, -0004 match colours 1 RGB / 2 hue / 3 chroma, -0005
  tolerance, -0006 softness); Easy Levels2 -0003 is input black, -0004 input white (setting -0004 veils the whole layer
  grey); Simple Choker's amount is `ADBE Simple Choker-0002`. Re-fetch a property group after adding to a sibling: the
  old reference can be invalid ("null is not an object").
- **A shared After Effects:** the MCP `render_comp` clears the whole render queue; when other sessions use the same AE,
  uncheck their items, render yours, remove it and restore their checks.

### Rendering
- `aerender` **hangs** when the project contains layers with Animation Composer presets (the plugin waits for UI). Use the open AE's render queue: `tools/render_comps.jsx` / `tools/render_queue.jsx`.
- **Prefer `aerender` now that the project has no AC layers**, one process per comp in parallel: `aerender -project <abs .aep> -comp CYPHER_EDIT -OMtemplate "H.264 - Match Render Settings - 15 Mbps" -output <abs .mp4> -mfr ON 100`. The 32 s Cypher edit took **50 s** this way, while the in-app queue sat 40 min at half the file. Paths must be absolute (`cygpath -aw`). It renders the *saved* project, so save after a build.
- **Test File objects against null, never with `!`.** In a bridge job `!app.project.file` was true and `"x" + app.project.file` threw ("Object of type File found where a Number... is needed") although the project was saved. Use `=== null` and `.fsName`. Collect Files has no scripting API: `tools/collect_files.jsx` saves a copy, reduces it, copies and relinks the footage, then reopens the original.
- **A job's variables can break the bridge.** `$.evalFile` runs a file in the caller's scope: a job that declared `var out` overwrote the poll's own `out`, the poll failed ("Function out.open is undefined") and AE showed a modal dialog that froze every script until someone clicked OK. Fixed in `ss_bridge.jsx`: jobs run inside their own function (`SS_BRIDGE_RUN`), the poll runs under `app.beginSuppressDialogs()` with every step in try/catch, and the scheduled string is guarded. `bridge.sh` also forces a poll through `AfterFX -s` when a job sits untouched for 15 s (AE sometimes stops firing scheduled tasks while `-s` still works).
- **Fonts can silently fall back to Times after an AE restart.** The fonts were installed and registered, but the new AE session resolved InterTight-* and InstrumentSerif-* to `times.ttf` (`app.fonts.missingOrSubstitutedFonts`), so the whole render came out in a serif. `ae_status` (MCP) and `tools/check_layout.jsx` now report substituted fonts and stop; fix by restarting After Effects, then rebuild.
- **Panel hover previews flashed black, sometimes never started (Agent › Library).** Cause: the hover clip was shown on its `playing` event, which fires before CEP's Chromium paints a frame, and several WebMs decoded at once (the big preview plus each hovered card) stalled the decoder. Fix (`panel/js/app.js` `hoverPlay`): keep the still until `requestVideoFrameCallback` (or `timeupdate` > 0) reports a painted frame; one clip plays at a time (a hover stops the last hover and pauses the big preview, a click stops the hover); a clip that leaves is unloaded (`removeAttribute("src"); load()`) so its decoder is freed; the big clip gets the still as `poster`.
- **The previews still went black for 1 to 2 s after that fix** (Gian, 2026-11-17 screen recording: Web Motion cards and the big Cube/Cylinder preview) → in CEP the first frames a VP9 clip reports as presented can still paint black while its decoder starts, longer when AE is busy, and a `poster` is dropped as soon as playback starts → `shown()` waits until 0.2 s have actually played, and the big preview is the still and the clip stacked in one cell (`.lib-stage`), the clip hidden until `shown()`.
- **After Effects' cursor flickered to "busy" all day** (Gian, 2026-11-17: "the mouse pointer constantly changes to the loading animation") → every script run in AE shows the wait cursor: the bridge ticked every 1 s idle (every 0.2 s for 2 min after each job), the panel called `mdna_status` + `mdna_sel_info` every 4 s, and `mdna_status` read the date of every file in `bridge/outbox` (2,056 files, never cleaned) → idle tick 2.5 s, fast 0.25 s for 30 s after a job; the panel reads the status every 4 s only while used (else 20 s), the selection hint only while it is on screen, nothing while hidden; `mdna_status` takes "minutes since the last job" from `SS_BRIDGE_BUSY`; the bridge deletes outbox results and done copies older than 3 days when it starts.
- **Web Motion orders made the agent ask "which carousel post?"** (Gian, 2026-11-17) → the orders said "this carousel post" / "a … video for this", and no "this" reaches the agent (the Comp chip sends only the comp's name, size and layer count) → each panel order names its source (the selected layers, else the open comp), says to import the render as a new comp, and to ask when the material is missing (`tools/build_library_guide.py` `panel_create`).
- **The big preview went black while another card was hovered** (Gian, 2026-11-17, second recording) → the hover pauses the big clip, and in CEP a paused clip loses its picture while the hovered clip's decoder starts → `pauseBig` hides the paused clip over its still, `resumeBig` shows it again after two new painted frames.
- **A technique's clip showed other footage than its still** (Gian, 2026-11-17: Tracked labels had the teaser's car under the overpass on the card and the Renault 4 on the coast in the big preview) → the still came from the teaser (`make_technique_stills.py`) and the clip from an older source (`technique_clips.py`) → both from the same shot: the clip now tracks `SF_embarcadero_kling.mp4` with the teaser's label and lower third. When a still changes, remake its clip from the same footage.
- **"Unable to execute script at line 0 … Cannot run a script while a modal dialog is waiting for response", over and over** (Gian, 2026-11-17) → the bridge's `app.scheduleTask` tick fires while any AE dialog is open (Composition Settings, Preferences, a save prompt), and the panel's heal restarts the chain into the same dialog → while the panel is open it runs the jobs itself: Node checks `bridge/inbox` every 0.3 s and calls `mdna_bridge_run` through CEP only when a job is there (a CEP call waits while a dialog is open); the panel writes `outbox/_panel_beat.txt` every 4 s, the bridge timer hands over when the beat is fresh and comes back (MCP `ensure_bridge`) when it is older than 10 s.
- **A carousel asked for in an empty project came back as an MP4** (Gian, 2026-11-17: "I need him to create a comp with all editable assets that I can replace later") → the video-templates route renders to MP4 by default and the Web Motion orders said "import the render" → rule *Editable by default* (CLAUDE.md, the MCP server's instructions, the panel's order header, the video-templates skill): native AE layers, a render only when asked or for what AE cannot build, and `PLACEHOLDER · <what goes here>` precomps for every missing picture; the Web Motion orders ask for that.
- **The brand chip read "LES null"** → `Element.replaceChildren(a, b, null)` writes `null` as text (only the panel's `h()` skips nulls) → filter the children first.
- **The bridge stops when another scheduled task throws.** A ScriptUI palette opened from a job with `#targetengine` scheduled `"SS_PANEL_TICK()"`; that string runs in the main engine, where the function does not exist, and the error stopped the bridge's polling task too (jobs piled up in `bridge/inbox`, AE idle). Guard scheduled strings (`if (typeof F === "function") F();`), close test palettes, and restart the bridge (`app.cancelTask` + `ss_bridge.jsx`). If AE does not even run `AfterFX.exe -s`, a modal error dialog is open: ask the user to dismiss it.
- **`saveFrameToPng` keeps the alpha: the comp's background colour is not in the PNG.** A frame of a comp with a pine background came back transparent (white in a viewer), and a nested comp in a grid showed no background either. Fix (MCP `render_frame`, `contact_sheet`, `compare_frame`): render through a temporary comp with a shape plate in the source's `bgColor` under it, as the final render paints it; mark temporary items (`comment = "mdna-temp"`) and remove them in a second job once the PNG exists, since the save may still be writing when the script returns.
- **A caller could read a bridge answer half-written.** `ss_bridge.jsx` wrote `outbox/<job>.txt` in place while the MCP server polled for it, and the server wrote `inbox/<job>.jsx` in place while the bridge globbed for it. Fix: both write `<job>.part` and rename it into place; restart the bridge (run `ss_bridge.jsx` twice, or reopen AE) to load it.
- **Re-rendering a file AE has imported can leave the footage item broken** (`elegant.mp4` came back with `hasVideo false`, and the builder failed with "property is hidden"). Run `tools/reload_footage.jsx` (it calls `mainSource.reload()`) before rebuilding comps that use it.
- Headless Edge screenshots catch animated GIFs on their first frame (empty for entrances): `tools/make_visualizer_screens.py` shoots a copy of the page that shows the posters, and builds the README GIF by overlaying the preset MP4s on the cards. `PrintWindow` cannot capture Edge (GPU content comes back grey).
- **A stalled in-app render looks like a slow one.** Measure: if the `*.m4v` temp file grows only a few hundred KB in two minutes, it is stuck. Stop it and switch to `aerender`; do not wait.
- Force-closing AE shows a "Crash Repair Options" dialog on the next launch; click **Continue** (Safe Mode disables scripts, so the bridge and the panel would not load). `bridge.sh` can launch two instances if it runs while the dialog is up: close both and start one.
- Output template `H.264 - Match Render Settings - 15 Mbps` includes audio when the comp has it.
- Contact sheets are the fastest QA: `ffmpeg -i out.mp4 -vf "select='eq(n\,30)+eq(n\,90)',scale=800:-1,tile=2x2" -frames:v 1 sheet.png`. Check several frames, not one — push-ins move things into labels.

- Rebuilding a comp (remove + recreate) silently deletes its layers from every comp that nested it (e.g. the breakdown grid lost its composite cell). Rebuild dependents in the same run: `build_scene.jsx` now rebuilds the breakdown.
- Quick QA without a full render: `comp.saveFrameToPng(time, file)` from a bridge job writes stills in seconds (asynchronously: wait for the files).
- Screenshots of ScriptUI windows: open the palette from a job with `#targetengine` (otherwise it closes when the job ends), then `PrintWindow` from a **DPI-aware** process (`SetProcessDPIAware`), or the capture is cropped on scaled displays.
- If AE closes or crashes, the bridge marker (`bridge/outbox/_bridge_started.txt`) goes stale and jobs wait forever. Launching a closed AE with `AfterFX.exe -s "..."` runs the script and then quits; open AE normally with the project first, then attach the bridge. `tools/bridge.sh` now does this on its own (`SS_AE_PROJECT` overrides the project).
- AE shows "Not Responding" during a scripted render queue run; check that the output file keeps growing before assuming a hang.
- **A render looked finished but the MP4 would not open** (MotionMaxxing X) → After Effects pauses writing for seconds
  and writes the MP4 index (moov atom) last, so a stable file size is not the end → wait until ffprobe reads the full
  duration. **A finished render-queue item refused a new path or time span** → done items are locked → clear the queue
  and add a fresh item for each render.
- **Stills too dark, or with no background** (MotionMaxxing X, AE 2026) → `saveFrameToPng` (what `render_frame` uses)
  skips the display transform, so a colour-managed 32 bpc project comes out about 10× too dark, and it never writes the
  comp's background colour → check the project's bit depth and working space when a still looks dark, and give every
  scene a solid background layer.
- **24 fps footage in a 30 fps comp counted as freezes in motion QA** → every 4th frame repeats → frame blending (or a
  24 fps comp); conform the item (`item.mainSource.conformFrameRate = 30`) only for footage without sync sound: it then
  plays 1.25× faster (5 s becomes 4 s), so re-check offsets.

- **Figma text with "Auto" line height sat too high in AE** (Instrument Serif 0.05 em, 13 px on a 260 px title) → `build_figma_slides.jsx` assumed 1.2 em when Figma gave no line height, but Figma's Auto is the font's own (hhea ascent + descent: 1.3 em for Instrument Serif) → it uses `METRICS` for the font; checked against a Figma screenshot to the pixel.
- **Figma storyboard → AE:** keep Figma frames at 1920×1080 and copy element coordinates into a JSON spec; anchor AE text at its `sourceRectAtTime` top-left so `at` means the same as Figma's x/y. Build every composite element (pill, card, rounded media) as its own precomp: opacity and scale presets on a parent layer do not reach parented children, a precomp moves as one piece.
- **A whole Figma map/storyboard into AE as layers** (UGC local recipe explainer, 2026-11-24): `use_figma` returns at most 48 KB, and a 4320×2160 map dumps to ~65 KB → slice the JSON into ~28 KB chunks over parallel read-only calls tagged with a key, then rebuild it from the session transcript (`~/.claude/projects/<proj>/<session>.jsonl`), never by retyping. `build_figma_slides.jsx` now also takes glows (`gl`: Figma 0-offset drop shadow → AE Drop Shadow at distance 0), dashed strokes (`dash`), round caps (`cap`), vector paths (`k:"v"`, icons, stars, polygons and arrowheads already in comp coordinates from `absoluteTransform`) and cover-fit images (`cover`: uniform scale plus a rounded mask, no stretching). Export stills at the clip's native size, so `replaceSource` with the real video keeps the crop.
- Figma screenshots do not render animated GIF fills; use a still in the storyboard. Upload images into existing placeholders with `upload_assets(nodeIds=…)` (multipart POST, one URL per image).
- SVG logos for AE: rasterize with headless Edge (`--default-background-color=00000000`); Edge writes the screenshot a few seconds after the command returns, and a reused `--user-data-dir` makes later calls fail silently (use a fresh one per call).
- **macOS:** run scripts in a running AE with AppleScript (`osascript -e 'tell application "Adobe After Effects 2026" to DoScriptFile "/path/job.jsx"'`; the first call asks for Automation permission), detect AE with `pgrep`, avoid `date +%N` (BSD date) and Windows-only paths: the asset-pack folder comes from `SSM.assetPacks()` / `SS_ASSET_PACKS`. Per-user ScriptUI panels live in `~/Library/Preferences/Adobe/After Effects/<version>/Scripts/ScriptUI Panels`.
- The chained-ternary bug keeps coming back: it broke the panel's "last N min" status, the stagger of styles saved from Mix, and the in/out/loop classification in the harvest tools. Before committing JSX, grep for it: `grep -nE "\? [^:;]+ : [^;]*\? " tools/*.jsx`.
- ScriptUI can show stills in a custom `onDraw` with `graphics.drawImage(ScriptUI.newImage(file), x, y, w, h)`: the panel uses it for style grids, technique frames and asset thumbnails in the preview box.
- ExtendScript has no `JSON.stringify`: the panel writes `library/packs.json` with a small writer (`toJSON` in `tools/ss_panel.jsx`); check the output with `python -c "import json; json.load(open(...))"`.
- **Chained ternaries with comparisons are mis-evaluated by ExtendScript**: `return sz >= max*0.85 ? "title" : sz >= max*0.45 ? "subtitle" : "body"` returned "subtitle" for the largest text, and `L instanceof TextLayer ? "text" : L instanceof ShapeLayer ? …` fell through. Use explicit `if` chains.
- **ScriptUI cannot play GIFs or video.** For live previews, sample each preset's real motion (`tools/sample_previews.jsx` → `library/preview_curves.json`, ~90 KB for 68 presets) and redraw it as vectors in a custom `onDraw`, ticking with `app.scheduleTask(…, 83, true)`; redraw with `hide()/show()`. A flipbook of PNG frames would weigh ~6 MB and stutter.
- **Marker-driven timing** (like Animation Composer): record the keyframes each phase creates, drop `SS in` / `SS out` layer markers, and put `valueAtTime(remapped time)` expressions on those properties; the keyframes and curves stay intact. Never overwrite an expression that is not ours.
- Simulated mouse clicks (SendInput) do not reliably reach ScriptUI palettes; expose a scripting hook instead (`SS_PANEL.select(kind, name)`), which the MCP server also uses.
- **MCP over stdio on Windows:** force UTF-8 on stdin/stdout (`sys.stdout.reconfigure(encoding="utf-8")`); a reader that dies on a non-cp1252 character (`→`) breaks the pipe and looks like a server crash.
- **License drift in open-source sources:** animate.css moved from MIT to the Hippocratic License after 4.1.1; pin the last permissive version and record it next to the data.

### After Effects 2027 (2026-11-29)
- **Claude could not reach After Effects on a machine with only AE 2027** (MCP `[WinError 2] file not found`) → the MCP
  server and the bash tools had `Adobe After Effects 2026\Support Files\AfterFX.exe` written in → they now take the AE
  that is running, else the newest installed (`win_afterfx()` in the MCP, `tools/ae_locate.sh` for bash; `SS_AFTERFX`,
  `SS_AERENDER`, `SS_AE_APP` still override). Never write a version into a path. `setup.py` lists every AE installed
  and says per version whether Motion DNA is ready; a version never opened has no user folder yet: open it once, run
  setup again.
- **The CEP panel runs as is in AE 2027** (CEP 12, `CEPHtmlEngine` still ships; the manifest's `AEFT [22.0,99.9]`
  covers it). AE 2027 also ships UXP and Adobe's own MCP plugin (`Support Files/UXP/plugins/com.adobe.dva.ae.mcp`, "AE
  MCP Bridge": UXP + `uxp.dvaaescripting.evalScriptOnNativeES` to run ExtendScript, WebSocket on localhost). A UXP
  port of our panel can use the same call when CEP is retired in AE.
- **Jobs hung with an empty `.part` answer, then AE crashed** → AE 2027 opened on its Home screen and later showed
  *Crash Repair Options* and *Can't find your project*: every AE dialog blocks the timed bridge (the panel's bridge
  still answers under a script alert) → `tools/ae_dialogs.ps1` lists AE's open dialogs and presses the safe button
  (Continue on Crash Repair, OK on script alerts and missing-project notices; never save prompts, Safe Mode or
  Reset Preferences). The MCP runs it when AE goes quiet and names any dialog it leaves open.
- **The old dialog guard never saw a dialog** → AE draws its dialogs as `Window` elements *inside* its main window
  and their buttons are `Pane`s named "OK", not top-level windows with `Button`s → search the main window's
  descendants for `ControlType.Window`, find the pane by name, click its centre.
- **"After Effects closed unexpectedly" was not a crash**: Windows logged *Application Hang* (AE stopped answering and
  was closed), and the next start asked to recover an auto-save and to start in Safe Mode → one cause found: a bridge
  job whose answer could not be written stayed in the inbox and ran again on every tick, forever → `ss_bridge.jsx`
  runs a job once (it becomes `.failed` if its answer cannot be written). The watchdog (`ae_dialogs.ps1 -Watch`, started
  by the MCP; at sign-in with `setup.py --ae-watchdog`) closes Crash Repair (Continue), an auto-save recovery older
  than 2 h (Cancel; the file stays in Auto-Save) and script alerts, and writes `bridge/outbox/_ae_hung.txt` when AE has
  not answered for 90 s. It never closes AE. Log: `bridge/ae_watchdog.log`.
- **`setup.py --update` (and the panel's Update) stopped on a working branch with no upstream** even with nothing to
  pull → `commits_behind()` returned None without an upstream → it compares with `origin/HEAD` (or `origin/main`).
- **A new AE version starts with fresh preferences**: tick *Allow Scripts to Write Files and Access Network* again,
  and open a project (or start AE with one) so its Home screen does not block scripts (`Show Welcome Screen` in the
  General section of the prefs turns it off).

### Panels: ScriptUI and CEP
- **The floating panel opened with its title bar under the macOS menu bar** (the Mac user could not drag or dock it)
  → the manifest's opening size was 760 px tall, more than a laptop's space under the menu bar, and After Effects
  keeps that floating position → the opening height is now 560 px (`panel/CSXS/manifest.xml`, applied by
  `setup.py --update`); to free a stuck panel: close it (*Window › Extensions*), reset the workspace to its saved
  layout, reopen it, and dock it by its tab.
- **ScriptUI panel crashes AE 2026** (access violation in `dvaui.dll` `UI_DispatchDrawToChild`) → custom-drawn controls
  repainted with `hide()/show()` inside a mouse event, or a control removed by its own click handler → defer rebuilds and
  repaints to a timer; in the end the panel moved to CEP (HTML), which also gives mouse-wheel scrolling.
- **"Cannot run a script while a modal dialog is waiting"** popping repeatedly → a repeating `app.scheduleTask` fires
  while a dialog is open → chain one-shot tasks (each tick schedules the next) and restart them on panel use. The
  bridge itself (`tools/ss_bridge.jsx`) was still a repeating task until 2026-10-19; now its ticks chain and the panel
  restarts the chain when the heartbeat (`SS_BRIDGE_LAST`) is older than 15 s (`host.jsx` `mdna_bridge_heal`).
  That restart then ran on the panel's 4 s status timer and re-armed the bridge into a dialog still open, so the
  message came back every ~15 s (2026-10-22) → the panel restarts it only when someone is there (a click or key in
  the panel in the last 10 s, or an Agent order running), and each restart that does not bring the heartbeat back
  waits twice as long (15 s … 4 min).
- **CEP extension does not load** (log: *Signature verification failed*) → unsigned → sign it: `tools/setup.py` makes a
  self-signed certificate with Adobe's ZXPSignCmd, signs `panel/` into a `.zxp` and unzips it into the user's CEP
  extensions folder; AE 2026 loads it with no developer mode (no UPIA needed; the 2024 UPIA known issue is about
  symlinks inside the package, and ours has none). Only `--dev` (a link to the clone) needs `PlayerDebugMode=1`, which
  the person sets, never Claude. Manifest changes (e.g. `--enable-nodejs`) need an AE restart.
- **"null" printed in the panel** → DOM `append()` / `replaceChildren()` turn a `null` child into the text "null" (our
  `h()` builder filters them, the DOM does not) → pass children through `kids(...)`.
- **The Agent answered "Failed to authenticate: OAuth session expired"** as if it were a normal reply (exit 0, result
  success) → `claude auth status` can still say logged in → the panel watches for that text and opens *Connect*.
- **Headless runs from another folder:** the repo's `.mcp.json` and CLAUDE.md follow the cwd → pass `--mcp-config` as
  inline JSON with the absolute server path, `--add-dir <repo>` and `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1`;
  drop `ANTHROPIC_API_KEY` from the child env (in `-p` it wins over the subscription). Sessions live per cwd in
  `~/.claude/projects/<cwd with - >/<id>.jsonl`, resume with `--resume <id>` from the panel, `claude --resume <id>` in a
  terminal or `claude --desktop --resume <id>` in the Claude app; two writers on one session interleave, so warn.
- **"Connect Figma" opened a list of 71 servers** → `claude "/mcp"` shows every connector of the account, and the
  account already had Figma (`claude.ai Figma`, tools `mcp__claude_ai_Figma__*`); a second `figma` server added by hand
  only asked for authentication again → the panel counts any Figma server as Figma (`claude.ai Figma`,
  `plugin:figma:figma`, `figma`) and Safe orders run with `--strict-mcp-config` (only Motion DNA: faster, no other
  account tools).
- **Connecting Figma with the least friction:** linking to claude.ai › Settings › Connectors opened the Claude app, not
  Figma. `claude mcp login "<server>"` opens Figma's own permission page, but refuses without a terminal ("stdin isn't
  a terminal", even with `--no-browser`) → the panel opens a small minimized window running it (it closes by itself),
  the user presses Allow, and the panel polls `claude mcp list` until Figma is connected. Figma's access expires now
  and then: the same button reconnects it. In the panel the agent may not call `add_brand_note`: the user picks where a rule goes.
- **A conversation per brand that the Claude app also shows:** sessions are per folder, so a brand gets its own folder
  (with `CLAUDE.md` + `.mcp.json`) and the panel runs there; `claude --desktop --resume <id>` (2.1.285+) opens it in the
  app's sidebar. A conversation started with `-p` is not listed by the app on its own, so "Start in Claude app" sends a
  first message that names it ("Motion DNA · Brand: Vela …"), then opens it. The user's words go first in each message
  and the panel context after, so the app titles conversations by what was asked.
- **"Open in Claude app" failed with "--desktop … can't run non-interactively (… or redirected output)"** → Claude Code
  2.1.30x refuses `--desktop` when stdout is not a terminal, and the panel's `execFile` has none (2.1.220 does not know
  `--desktop` at all, so only the desktop-bundled build works) → `runDesktop` in `agent.js`: on Windows a minimized
  console runs it (`start /min`), stderr and `%errorlevel%` go to temp files the panel reads, so real errors still show;
  on macOS `script -q /dev/null` gives it a pseudo-terminal. Testing it from a Claude Code shell needs the
  `CLAUDE*`/`ANTHROPIC*` variables removed, or the CLI reports "requires signing in" (AE has none of them).
- **Our panel cannot sit at the top of the Window menu like Animation Composer**: AC is a native (C++) plugin; CEP
  panels always go under *Window › Extensions*.
- **"Several Motion DNA windows when AE opens"** → a launcher in *ScriptUI Panels* is itself a dockable panel: it opened
  the CEP panel plus an extra window, and AE reopened the old docked one every start → the launcher is a plain script
  (*File › Scripts › Motion DNA*, no window) and setup removes every `ScriptUI Panels/Motion DNA.jsx`.
- **Per-user Startup scripts run** (`%APPDATA%/Adobe/After Effects/<ver>/Scripts/Startup`): the bridge starts with AE,
  before any panel. Keep them silent: an uncaught error there opens a modal dialog that blocks AE (and every MCP call)
  until someone clicks it; ours is wrapped in try/catch.
- **`tools/test_mcp.py` works on the open project** (it added an SFX and animated the active comp of a client project)
  → run it on a scratch project, or close the project without saving afterwards.
- **"Apply" must respect animation that is already there:** applying a preset on top of hand-made keyframes mixed both →
  every entry point (panel, MCP, Agent) goes through `SSP.smartApply`: own animation is retimed and re-eased with its
  values kept (`SSP.restyle` rebuilds the keys, keeping spatial tangents and holds), Motion DNA's earlier animation is
  redone, and a layer with none gets the preset. A "re-eased" note on the layer must not say "Motion DNA", or the next
  apply would treat the user's keyframes as ours and replace them.
- **A docked panel can open before After Effects' scripting answers** (the panel stayed on "Loading" and never booted)
  → the boot retries for a minute. If the panel was not docked when AE closed, nothing starts the bridge until the user
  opens the panel (since then, a Startup script starts the bridge with AE).
- **Recording the panel's Agent outside After Effects:** the Agent needs Node (only inside AE) → `tools/record_cep_panel.py`
  sets `window.__previewAgent` and small stand-ins for `fs`, `child_process` and Claude's answers, plus a fictional demo
  brand, so every GIF tells one story the same way on any machine. Recording found two real issues: the Connect card
  closed itself right after Claude connected (now it stays, green, with Figma next) and the header wrapped with a brand
  chip.
- **`expand_library.sh` re-renders a few existing previews** when their MP4s are missing locally → after adding one
  preset, restore the unrelated GIFs, posters and thumbs it touched (`git checkout`) so the commit only carries the new one.
- **`total_cost_usd` is cumulative per conversation** (and an estimate; with a subscription it is not billed) → the
  per-order cost is the difference from the last total.
- **An MCP server keeps the code it started with**: after editing `tools/brand.py`, the running server still read the
  old paths ("No such file … library/brands/vela") → restart the session (or Claude Code) to load server changes.
- **Engine "undefined" in host functions** → `$.evalFile` runs in the caller's scope → publish to `$.global` after loading.
- **Old panel code after F5** → CEP caches the page's scripts → load CSS/JS with a `?v=Date.now()` query.
- **Open requests got the same kind of video every time** ("I want a video with DNA" → one generic build) → the Agent
  reads the request first: `read_brief` (`tools/intake.py` over `library/intake.json`) returns what fits from different
  kinds, 2-3 routes and only the questions the request leaves open; a precise order comes back as direct. Each project
  keeps `claude/intake_history.json`, and what it already made goes last. The panel's context tells the Agent to do
  this; the skill does it for Claude Code. A route of its own for a character read oddly ("C. The Agent in the modern
  style"): characters ride along with a template or technique instead, and no style is invented without a feel.
- **Claude only knew Motion DNA inside the clone** (the skills lived in `.claude/skills/` of the repo) → `setup.py`
  links them into `~/.claude/skills` as its last step (a junction on Windows: no admin; a symlink on macOS), wrapped so
  a failure only prints a note. A link, not a copy, so updates reach the skill; a real folder of the user's own is never
  replaced, and uninstall removes only links that point to a Motion DNA clone. Outside the repo, relative paths in a
  skill resolve against `~/.claude/skills/<name>`, not the clone → setup writes `REPO_ROOT.txt` (git-ignored) next to
  each SKILL.md and the skill says to read it. A non-ASCII arrow in a setup message crashed a cp1252 console in a test
  run: keep setup output ASCII.
- **Claude Code not found from AE** on Windows → the Store build of the desktop app keeps it under
  `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude-code\<version>\…\claude.exe` → search there too.
- **A text preset over a move wiped the move; Replace wiped the layer's own rotation** (use-case tests UC01, UC02) →
  replacing removed every keyframe of the layer, not only the channels the new preset animates → `SSP.replaceWith`
  snapshots the keys, applies the new preset, and puts back every property it left untouched (text animators stay when
  the new preset is a move). Results now say *replaced* (the layer's own animation) or *redone* (an earlier Motion DNA move).
- **`apply_brand` ignored the brand's own timing** (a 700 ms car with overshoot for a brand that says 900 ms, no bounce;
  UC09) → the style's defaults won → after the style, `SSP.brandTiming` retimes the layers each `motion.timing` entry
  names (by word in the layer name, else by role) on the entry's own curve. Overshoot rules still need a look at a frame.
- **Retiming left marker timing on the old spans** (expressions kept `var A=…, B=…`) → `restyle` only moved keys →
  it now rewrites our marker expressions and moves the SS in / SS out markers by the same factor.
- **The agent saved the AE project unasked and skipped the layout check** (UC08, UC09) → nothing in its context said
  otherwise → the panel's context now says never to save unless asked, names the project's own .aep, says what "the
  selected layers" means when none are selected, and asks for `check_layout` (now an MCP tool) before calling a build done.
- **The panel in After Effects kept showing old screens after a push** → the signed install is a copy of `panel/` made
  when setup ran, so its scripts never changed → the installed `index.html` is now a shell that loads the styles,
  scripts and `host.jsx` from the clone named in `.root`; only changes to `index.html` or the manifest need
  `python tools/setup.py --update`. Close and reopen the panel to see code changes.
- **`setup.py` crashed printing a tool's output** (`UnicodeEncodeError … cp1252`) → a Windows console encoding → it
  reconfigures stdout/stderr to UTF-8 with replacement.
- **Panel rows clipped in a narrow dock** (header status, Modify/Replace row, Agent footer) → fixed-width flex rows →
  rows wrap, the header status shows dots only under 320 px, and the send row stacks.
- **The Agent improvised "text behind people" for 34 turns ($1.24) and fell back to GrabCut** (UC08) → techniques had no
  tools and Full mode cannot run ComfyUI's Python → MCP `matte` (still or video, local GPU) and `text_behind` (matte the
  subject, cut-out above the text, parented to the subject); techniques.json names each technique's tool.
- **Transitions animated each layer on its own** (UC04) → no notion of an outgoing and an incoming layer →
  `SSP.applyTransition` / MCP `apply_transition` / the panel's Transition button with two layers selected: the first
  leaves as the second arrives, from the same cut, keys added to what they already have.
- **HUD labels came out at 18–26 px and white on white** (UC12) → the SSHUD defaults predated the 32 px rule → defaults
  are 32 px; use `"card": true` on light plates. **Callouts drifted out of frame on a moving shot** → they pointed
  outward → point them inward.
- **A style animated a button's label apart from its pill** (UC14) → every text layer got its own role → layers with a
  parent ride it (a style skips them) and fade with it through an opacity expression (opacity is not inherited).
- **`build_scene.jsx` failed with “) does not have a value”** on a scene without tracks → `SSM.readJSON` of a missing file
  evals "()" → no tracks file: the plate gives size and rate.
- **`check_layout` judged text mid-animation and missed parents** (UC11–UC19) → it measured at the first visible frame
  and ignored the parent's transform; a faint shadow counted as help → it waits for the text to settle (its last key
  before the exit, its parent's too), maps parented boxes, counts a shape card under the text as its plate, and only a
  60 %+ shadow as help. It still cannot see products: rule 15 in CONTRIBUTING §9 covers that by eye.
- **A random flicker failed the engine test now and then** → 4 % per frame with a seed that depends on the layer index
  can miss every sampled frame → a random/wiggle expression counts as motion.
- **The engine in After Effects was an older copy** → `$.global.SSP` is loaded once per session → a job that needs the
  latest engine runs `$.evalFile(tools/ss_presets.jsx)` first.
- **The office views for the video disagreed** (windows, doors, desks), and even views generated *from* the master
  moved the screens and swapped the desk props → a generator re-imagines details → close-ups of a set are **crops of the
  master upscaled locally** (`tools/upscale_crop.py`, free, every object identical); a floor plan is **drawn** from the
  master; only an angle the master cannot show (the reverse) is generated, with the master and the close-ups as
  references, then mirrored and cleaned of anything that stands behind the camera. Check each view object by object
  against the master before using it.
- **Remote debugging lands on another extension** → several `.debug` files used the same port → give ours its own.
- **Transition bars ignored their Direction angle** → `layer.parent = ctrl` compensates the parent's rotation so the child keeps its look → pieces that must live in the controller's rotated space use `setParentWithJump(ctrl)` (no compensation).
- **"Object is invalid" right after building a controller** → adding an effect invalidates every property reference fetched before it (a slider grabbed first, then more controls added) → add all controls, then fetch the property you key.
- **Text came out in Times although `getFontsByPostScriptName` found Inter Tight** → the per-user variable font is installed but listed in `app.fonts.missingOrSubstitutedFonts` → pick fonts that are found AND not substituted, and keep same-weight fallbacks behind brand fonts (`ss_elements.jsx` `font()`).
- **A box measured from its text was twice too tall** → `sourceRectAtTime` includes text-animator offsets (characters still rising) → measure at rest: after the entrance has settled, before any exit.
- **A clip slide showed black frames at the cut** → the outgoing shot left the frame before the incoming one entered → slides are pushes: both shots move together, edge to edge; a spin needs the scale to follow the angle (`cos + (W/H)·sin`), not the same ease as the rotation.
- **Position keys with `[x, y]` on a 3-value position made NaN** (overshoot tokens interpolate every dimension) → copy the current value (`slice(0)`) and change x/y so z stays.
- **Generated transitions must use our own tokens, not ad-hoc easing** (review note 2026-10-14) → each piece solves the token cubic-bezier in its expression (y beyond 0..1 keeps the overshoot of Pop/Nudge and the anticipation of Wind-up), picked from Ease In / Ease Out dropdowns; durations are tokens too.
- **`setPropertyParameters` on a Dropdown Menu Control recreates the effect with its default name** → keep the property it returns: set the value on it, then rename `propertyGroup(1)`.
- **A vertical wipe spent most of its time off screen** → the travel used the comp diagonal → travel and band layout come from the live Direction angle (`|cos|·W + |sin|·H` along, `|sin|·W + |cos|·H` across), and the spare length that absorbs overshoot sits behind the piece while covering and ahead of it while uncovering.
- **A background rendered another comp's pixels (an old ad, tinted)** → Fractal Noise, rendered from a script with GPU acceleration, returned a stale buffer → no Fractal Noise in generated looks: liquid = 4-Color Gradient + Turbulent Displace on an oversized solid (so displacement never pulls in emptiness), topographic = thin lines + Turbulent Displace.
- **Shape-layer backgrounds showed only the base colour** → in a shape layer the first group in the list draws on top → add the base last, or `moveTo(numProperties)`.
- **Camera shake turned the frame black** → Transform effect index 0003 is Scale Height, not Uniform Scale (0011) → check effect parameters by matchName in a probe comp before writing them.
- **Twirl and similar distortions showed black corners** → they pull pixels from outside the layer → Motion Tile (300 %, mirror edges) before the distortion. Twirl's radius is a percentage.
- **Shift Channels "Full Off" is 10**, not 11 (the menu runs 1-10). Adding red and blue channel copies over an opaque shot tints it → glitch with three channel copies (R, G, B) and hide the source during the burst.
- **An edited expression on an existing comp still rendered the old result** (`saveFrameToPng` right after the edit) → verify an expression change in a fresh comp, or wait before reading the frame.
- **Chained ternaries struck again** (`a === "x" ? … : a === "y" ? … : …` picked the wrong branch: shapes drew nothing, elements took the display font) → explicit `if` chains in every ExtendScript engine; expression strings (AE's JS engine) are fine.
- **A slice of a moving layer stayed put while its content slid** → a mask expression using `fromComp()` follows the layer every frame → pass the cut time, `fromComp(point, t)`, so the slice travels with its content.
- **Rebuilt pieces looked "simulated" next to the reference** (review note 2026-10-14: if it is low quality or not organic, do not offer it) → compare 8-frame strips side by side with AC previews of the same family before shipping. What made ours mechanical: lines that only draw on (AC's draw on, hold, then *travel off*), constant stroke widths (AC's breathe or thin out), one element at a time (AC echoes 2-3 offsets), flat contrasting colours (AC uses one hue in shades), soft gaussian blur on pushes (AC uses directional or radial blur), incoming shots that overshoot and show an edge. What still does not hold up gets retired from the kit, not kept "just in case".
- `saveFrameToPng` returns before the PNG is on disk: wait a moment (or check the file time) before reading it.
- **Setup kept asking to connect Krea although the Claude account's Krea was connected** → `claude mcp list` lists the account's connectors (`claude.ai Krea`) separately from servers added by hand (`krea`), and its first read after a change can leave the account's connector out (74 lines, then 75 with the same setup). The panel read "missing", added a second `krea` that never finishes its login, and that one kept asking → "not connected" is believed only after another read (Setup, Connect and the Agent's context: 1 more for "needs sign-in", 2 more for "missing"; the Agent asks again after a minute, not five); a server is added only if it stays missing, and a name remembered from an earlier read is dropped once the service is gone; if the read fails, add nothing; a leftover duplicate (hand-added, our URL, not connected, with another connector of the service connected) is shown in Setup with a **Remove duplicate** button that asks `claude mcp get <name>` for its scope (local/user are removed, project `.mcp.json` is never edited). The allow and deny lists of the Agent are built from the same server names (`claude mcp list` spells them `claude.ai Krea`, tools `mcp__claude_ai_Krea__…`), so nothing is allowed without its deny rules (tokens, plans, deletes). Tests: `node tools/test_mcp_status.js` (no CLI needed; it also runs on LF and CRLF checkouts). **Copy diagnostics** in Setup › Having trouble? copies platform, `claude` path and version and the Figma / Krea / Flora lines of `mcp list` (query strings masked); every other server shows only its name and status, because `mcp list` prints their command lines and URLs, which can carry keys. The Agent's deny rules match exact tool names while the allow rule takes the whole server, so every way of writing a file (`write_files`, `_inline`, `_upload`), editing a moodboard or driving a desktop app is listed; a new tool of that kind in a connector must be added to `GEN_DENY`. The status of a connected service is only downgraded after two bad reads in a row.
- **Update stopped with "local change(s) to tracked files" for a person who had only run the tests** → `tools/test_mcp.py`, `test_library.jsx`, `check_layout.jsx` and the mosaic tools rewrite versioned files in `research/tests` (reports and sample images) → `setup.py --update` now restores exactly those from git before the pull (`GENERATED` in `setup.py`; the fixtures are inputs and count as the person's work); any other modified tracked file still stops it with nothing touched, not even those outputs. **A fix in `setup.py` cannot help a clone that is already blocked:** the old `setup.py` on that disk runs the check before it pulls, so that person fixes it once by hand (`git checkout HEAD -- research/tests`, or commit/stash their own change) and every later update is covered. **With the person's own changes and nothing new to pull** (a developer's clone that is already up to date) `--update` no longer stops: it reinstalls the panel from the files on disk and touches none of them; if the remote has commits waiting (or cannot be reached, or there is no upstream) it still stops, and says how many are waiting. Tests: `python tools/test_setup_update.py`.

- **Figma UI exported for AE came out soft when scaled up** (MCP `get_screenshot` ignores `maxDimension` above the node's native size: a 400 px panel stays 400 px) → clone the node, `rescale(2.2)` the clone (detach instances first), export the clone and place it at 1/2.2 in AE; delete the export clones afterwards (T02 tutorial, 2026-10-20).

- **`importFile` failed with "undefined is not an object" on a teaser still** (`storyboard/car_sf/sf_car5.png`): the file is JPEG data with a .png extension (ffprobe: `yuvj444p`) → check the codec, not the extension; re-encode to a real .jpg/.png before importing (T05 tutorial, 2026-10-20). Also: loops such as Float are effects, `SSP.applyFx(L, "Float")`, not `SSP.apply` ("Preset not found").

- **A tutorial showed Modify on a layer Motion DNA had just animated; the panel never offers it there** (review 2026-10-20) → the Modify / Replace switch shows only for keyframes Motion DNA did not make (a client's or hand animation: `mdna_sel_info` `own`); a Motion DNA move is simply redone by Create (`ours`). Check the panel code (`panel/js/app.js` `selHint`), not the Figma screen, before scripting what a button does.

- **"invalid numeric result (divide by zero?)" while building an expression string** (2026-11-04, art-shorts collage test) → in AE 26.5 ExtendScript, concatenating an Array into a string (`"[" + D.spots[s] + "]"`) throws; the error line points one line off → write each element (`a[0] + "," + a[1]`) or `a.join(",")`.
- **Label text sat at the comp's top-left corner, outside its capsule** → the child's position was set before `layer.parent = null`, so AE kept its world position → parent first, then set the child's position (and give the null an anchor of `[0, 0]`).
- **A texture meant to sit on a painting showed up elsewhere and popped out** (art-shorts v4, 2026-11-04) → its expression followed `thisComp.layer("05_ophelia.jpg")`, and the same image was used in three sections: `layer(name)` returns the first match → give every layer an expression looks up a unique name (`"obra " + section + " " + n`).
- **An expression with statements inside parentheses failed silently and left the layer at its static value** (`(posterizeTime(8); var a=…; [x, y]) + s - d`) → compute the value in statements first (`var b = […];`), then use `b` in the final expression.
- **A collage felt static next to its reference although it had as many moving elements** (art-shorts v4, 2026-11-04) → frame differencing at rest (grain ignored, blobs ≥ 25 px at 480 px wide) showed 1.2 % of the area moving against 3.5 % in the reference: ours were small items boiling in place; the reference moves whole regions (shapes filled with footage, streams crossing, figures walking) → measure moving area, not element count; what raised it: the artwork's own figures cut with SAM3 and put back on their place with an 8 fps sway, streams of pieces at 260-520 px/s, a bigger live capsule, a brush sweep behind (v5: 2.4 % overall, 3.0 % on artworks).
- **Caption lines split two sentences and ended on "his", "a shy", "to"** (review 2026-11-04) → cut after `. ? !` always, after a comma once there are two words, at most 3 words, never end on a weak word (articles, prepositions and pronouns: his, her, he, it), and a one-word end of sentence joins the line before. `tools/ss_text.jsx` captions now cuts after `. ? ! : ;` and after a comma once the line has two words (2026-11-28, Jesus opinador v8); the art-shorts test also does it in Python (`tests_ae/tratamientos2/armar2.py`).

- **The bridge stopped answering ("No answer from After Effects") after files were moved on disk** (T05 tutorial, 2026-10-20): AE noticed footage items whose files had moved and opened a modal "Files could not be found" dialog; nothing runs behind a modal → never move or rename files the open project references; archive by copying, or remove/relink the footage items first (`it.footageMissing`, `it.usedIn.length === 0` → `it.remove()`).

- **Film as data: a rebuild after a preset lost track of the layers** (phase 5, 2026-12-10) → `SSP.apply` and several kit builders write `layer.comment`, so per-layer tags do not survive → `tools/ss_film.jsx` keeps its registry (element id → hash, layer ids, main layer) in the comp comment and finds layers by `layer.id`.
- **A failed film element left half-built layers, and the resumed build duplicated them** (check_layout: "overlap … Notes that write themselves" twice) → a builder threw after adding some layers, which were never registered → `SSF.build` notes the layer ids before each element and removes the new ones when its builder throws, then rethrows with the element id.
- **`undefined is not an object` while placing a text** → the text's own `align` option ("center") collided with the alignment data the runtime added under the same key → the runtime's data lives under `place`; never reuse a key the element's own options may carry.
- **Kit pieces landed off-centre at the same `at`** (price tag vs label) → each SSE kind anchors differently (centre, top-left, baseline) → measure the new layers' union box at rest and shift them so the asked `anchor` of the box sits on `at`; pieces that place themselves (underline, highlight, end card…) opt out.
- **The shared placeholder cut its own label in 9:16** → one `PLACEHOLDER ·` precomp serves every format, but each format asked for another box → make it square (side = the largest box), shrink its label to ≤ 42% of the side, and crop to each box with a mask on the layer.

- **Two sessions ran `tools/test_mcp.py` at once in the shared After Effects; one run's cleanup removed the other's `_MCP_TEST` comp** ("Comp not found: _MCP_TEST" on every later check, 2026-12-10) → every run uses the same comp name and removes it at the end → before a live test, look in `bridge/inbox` and `bridge/outbox` for another session's `_mcp` jobs and wait until they stop; a test cleans up only the comps it made by their exact names.
- **Film registry: a designer's note in the comp comment was overwritten, and a damaged registry would have rebuilt every element on top of the old ones** → the registry is the line after `Motion DNA film v1` at the end of the comment (text above it stays); if it does not parse, `build_film` stops and says so instead of guessing.

## 2. Animation Composer as a behavioral reference
- Presets are encrypted (`.mhcitem`/`.mhitemdata`). We never decrypt or modify the plugin, and we never enable CEP debug modes.
- Architecture (observed in AE): a preset creates **no keyframes**. Properties get the expression `getAnimationComposerPresetValue()`, driven by pseudo-effects `MHAC PrCtrl <CODE> <ver>` (`AC IN`, `AC OUT`, `AC FX`) whose parameters are the recipe (offset, angle, bounces, scale; FX = frequency/range/time offset), plus `TR In`/`TR Out` markers.
- So: sample the **evaluated value** frame by frame (`valueAtTime(t, false)`), fit a bezier (`tools/fit_samples.py`) and store a recipe (`tools/harvest_to_library.py`). Loops are stored as amplitude + frequency (FFT).
- There is no scripting API to apply presets; automate the UI instead (`tools/ac_driver.py`, double-click per thumbnail) with the harvest station logging each one.
- Real transitions measured: entrances 12–17 frames, exits 13–20, typical overshoot ~5%, exits often with anticipation. Our tokens were calibrated with this.
- The asset packs (grain, light leaks, VHS, UI SFX) are plain files and usable directly.
- Measured AC fingerprint across ~6,100 previews (`docs/animation-composer-map.md`): short phases with overshoot (Pop
  dominates), blur on most moves, warp on a third; footage transitions are the snappiest (median 434 ms, 81% overshoot).
  Its helper panels (Keyframe Actions, Wingman, Transition Shifter, Anchor Point Mover) are rebuilt from scratch in
  `tools/ss_keyframes.jsx` (MCP `keyframes`, `anchor_point`).

## 3. AI footage (Flora)
- **Consistency across shots:** generate one **master** two-shot with both identity photos, then generate each close-up with `[master, identity photo]` as references ("same scene, lighting, wardrobe as image 1"). Set, wardrobe and light stay consistent.
- Kling 3.0 Pro image-to-video (5 s, 1080p) gives handheld motion that is great for tracking; expect push-ins and objects leaving the frame.
- Kling outputs **1928×1076** at 24 fps → normalize to 1920×1080 before anything else (`scale=1920:1080,fps=24`).
- VEED background removal **fails on the raw Kling URL** ("failed to preprocess input video"); upload the normalized 1080p file and use that URL. Output is VP9 with alpha at a different size → convert with `ffmpeg -c:v libvpx-vp9 -i matte.webm -vf fps=24,scale=1920:1080 -c:v prores_ks -profile:v 4444 -pix_fmt yuva444p10le matte.mov` (the `-c:v libvpx-vp9` *before* `-i` is required to keep alpha).
- Local files → Flora: `flora_create_asset(source="signed-url")` then `python tools/signed_upload.py <file> '<upload json>'`, then `flora_complete_asset`.
- Music: ElevenLabs Music follows duration and structure from the prompt ("26 seconds… breakdown at second 15…"); design the edit to the BPM (96 BPM → 8 beats = 5 s = one shot).
- Use blank labels / fictional brands in prompts ("whisky bottle with a blank cream label") so overlays can carry fictional data.
- **Voices must be one per character for the whole film.** Generic TTS lines (ElevenLabs "Adam") next to Seedance clips
  that already speak in the character's voice sound like two people (similarity 0.64) → convert every line with
  speech-to-speech (`resemble-ai/chatterboxhd/speech-to-speech`, target = the character's reference wav): 0.75–0.87
  similarity, same words and timing, ≈ $0.02/min. Measure with `resemblyzer` instead of guessing by ear. Also level
  every line to the clips' dialogue (−21 LUFS here): TTS came 4–8 dB louder.
- **A shout that has to sync:** do not paste a voice over a silent clip. Kling **v3 pro** image-to-video with
  `generate_audio: true` ($0.14/s) gave a clean, synced "Yes!"; Kling 2.6 audio was garbled, MiniMax H3 reference-to-video
  returned 2.2 s and looked wrong, Veo 3 fast refused (content policy). Write **"no music, no background music"** in every
  video prompt: generated clips with their own score fight the edit's track.
- **Kling image-to-video for living plates:** five R4 stills became moving shots (village, key, coast, sunset, café) at
  $0.35 each; a shot that carries a still cut-out (text behind the car) stays a still, because the car moves in the clip.
- **lipsync** (`fal-ai/sync-lipsync/v2`, $3/min) fixed a talking-to-camera Kling shot in one pass; pad the line with
  silence to the clip's start offset.

- **A generated character drifted from his design** (T03 tutorial, review 2026-10-20: "the character looks a little bit different"; Marcus was made from a teaser frame and the scared close-up) → always source the character sheets: Figma *motion-adn* › `05 · Video assets (4K)` › *Characters · turnarounds and expressions* (`characters/<name>_turnaround`, `<name>_expressions`) plus the location sheet (`locations/office_<name>_desk`), as references for the still and the clip.
- **"Transparent" product cut-outs came back hazy or on a faint backdrop** (MotionMaxxing X: 5 of 6 devices needed a
  second pass) → lighting words in the prompt ("rim light", "glow") bake into the alpha, and devices with screens often
  get a semi-transparent backdrop → prompt "only the object, fully transparent background, no backdrop, no floor, no
  shadow, no glow, no haze", then check the alpha (under ~10 % transparent pixels means a backdrop: regenerate) and
  choke the edge a little.
- **A result link was dead by the time we downloaded it** → ElevenLabs result URLs are signed for about 2 h, and Krea's
  file extension changes per job → download as soon as the job is done, with the extension the job reports (`get_job`).
- **Seedance refused "late night, alone at a desk" prompts** (moderation) → keep a fallback shot for every mood that
  could trip it.
- **Phone footage blew out (faces and hands white, harsh contrast)** next to a client's clip that looked fine → iPhones
  record HDR (HLG, BT.2020, 10-bit) and After Effects in a Rec.709 project does not tone-map it → check every clip
  (`ffprobe`: `bt2020nc/bt2020/arib-std-b67` is HLG) and tone-map before importing (zscale to linear, `tonemap=hable` at
  about 150 nits, back to bt709; keep 10-bit and dither, or flat walls band).

## 3b. Keeping real people's likeness (The 1974 Cypher)
- **Identity references = real photos only.** Using earlier AI shots of the same person as extra references compounds drift (the Boardroom close-ups had already made both collaborators slimmer and younger; reusing them made it worse).
- **Describe the person's traits in the prompt** (age, build, face shape, beard, hair texture, eyelids, nose) and say "same age, not idealized". Models default to a younger, more handsome actor.
- **Wardrobe can break a likeness.** One collaborator stopped reading as himself with a flat cap plus aviators on the face; a cap like the one in his real photo, with the glasses hooked on the collar, fixed it instantly.
- **Never pass the old master as a reference when fixing faces**: the model copies its faces. Build the new master from real photos + approved close-ups, and describe the scene in text.
- **Nano Banana 2.1 (`is2i-elote-gateway`) kept likeness better than Nano Banana Pro** in our tests, even with glasses, at ~USD 0.05 per image; `thinking_level: HIGH`.
- **QA before spending on video:** `python tools/face_check.py --ref <real photo> --out sheet.png <stills or clips>` puts every detected face next to the real one. Run it on stills, then again on the generated clips.
- **Video models, same shot and prompt (orbit around a face):** Seedance 2.5 (`i2v-gengateway-seedance-2-5-i2v`, 1080p) kept the face *and* the background consistent with a real orbit, but billed **USD 6.05** for 5 s (the estimate said 2.48). MiniMax H3 Max (`i2v-minimax-h3-max-gateway`, 768p, ~USD 0.48, ~15 s) kept the face but the background drifted; upscale to 1080 with lanczos + light unsharp. Kling 3.0 Pro is fine for shots without faces. Use Seedance for the hero face shot, MiniMax for the rest.
- **Face refinement pass (MiniMax H3, local):** every generated clip with Aaron or Gian goes through `tools/faceswap_refine.py` before editing. Head inpainting (`h3_swap.py`, SAM3 head mask, denoise 0.9, expand 25, 8 steps, `--ref-size max`) keeps wardrobe, hats, glasses, background and camera, and moves the face back to the real person (Cypher close-up of Gian: ~6.8 min for 5 s on an RTX 5090, 1080p kept by the uncrop). Character Swap would bring the reference photo's t-shirt into the shot; inpainting does not.
- **A screen replacement must look inside the glass:** corner-pin a flat UI and it reads as pasted on. Clean the plate's screen first (OpenCV inpaint of what was on it, keep the glass reflection), then pin with lens distortion (Optics Compensation, the CRT bulge), Add blend so the reflection shows through, and a soft glow (`screen` with `bulge`, `blend`, `glow` in `build_explainer.jsx`). Readable UI needs the screen large in frame (~600 px wide or more).
- **Holy light = a soft glow behind the person, not rays.** Radiating rays read as too much; a warm radial light between plate and people matte (`glow` HUD item) reads as a backlight. Build it as a radial Gradient Ramp on an oversized solid (Add blend): a blurred shape layer is clipped to its bounds and shows a hard rectangle.
- **Scene-cut timestamps are the first frame of the NEXT shot.** Cutting a plate from 0 to the detected cut (ffmpeg `select=gt(scene,…)`) leaks one frame of the next shot: a character flashes in where they are not. End every plate one frame before the cut.
- **Local mattes, no cost:** ComfyUI's embedded Python has `transparent-background` + CUDA; InSPyReNet (MIT) from `models/RMBG/INSPYRENET` gives clean people mattes (`tools/video_matte.py`). Avoid RMBG-2.0 for this (CC BY-NC). For people KLT loses (fast moves, blur), take the track from the matte (`tools/matte_points.py`) or track the clip backwards from the frame where the object is sharp.
- **Scripting gotchas met on the way:** `ADBE Vector Grad Colors` (shape gradient colours) cannot be set by script — use a solid fill + blur; 2D layer rotation is `ADBE Rotate Z`; layer Scale always takes 3 values; `Glide` is a duration token, not an easing.
- **Multi-shot AI clips break spatial continuity at the edges of their shots.** Seedance r2v kept faces and wardrobe, but the last seconds of a shot moved characters to desks they never sat at, and a new shot opened with a prop already in the wrong hand. Fix in the edit, not with a re-generation: scrub every shot at 0.1 s (`fps=10,tile`), trim each one to its action, end a shot on a freeze when what follows is wrong, and bridge to graphics through an object in the world (a corner-pinned screen + camera push) instead of a hard cut to a blank scene. Durations of shots that carry a freeze must be whole frames (time remap goes up to `dur`).
- **Consistent characters: sheets first, then references everywhere.** Generate one character sheet per character (close-up, full body, 3/4), a location sheet and a props sheet, then make every keyframe with Nano Banana 2.1 images-to-image (`is2i-elote-gateway`) passing those sheets as `reference_node_ids`. Text-only shots drift (other face, other shirt). For video, Seedance 2.5 `r2v` takes up to ~6+ reference images and up to 30 s with several cuts and dialogue in one run; passing the keyframes + character sheets kept faces, wardrobe and room identical across 15 s. Ask Flora for a `quote: true` first: its r2v 720p quote was within 2 % of the charge. FLORA's `flora-script-to-video` skill describes the gated pipeline.
- **The reference must be in colour.** Our real portraits are black and white; MiniMax turns a B&W reference into a grey, high-contrast face. Colorize the real photo first (Nano Banana 2.1: "colorize, change nothing else, plain light grey background", ~USD 0.035) and cut the background out (the tool runs `rembg`).
- Two people in one shot: one pass per person, the second fed with the first's result, **and pick the head with `"object": 0|1`** (SAM3 track index, left to right in our shots). The detect text does not single anyone out: "the head of the man in the navy pinstripe suit" tracked both heads, so the second pass painted Gian's face over Aaron too (he lost his beard and his hat).
- Clips longer than 5.17 s (124 frames) run as two overlapping chunks joined by a 0.5 s cross-fade; the first version silently cut a 6.6 s clip to 5.2 s.
- AE locks open footage on Windows: relink it before overwriting (`tools/footage_relink_release.jsx`, `faceswap_apply.py`, `tools/footage_relink_restore.jsx`).
- Flora routes a two-image MiniMax "mixed" request to first-frame/last-frame (`f2v`): the second image becomes the ending, not an identity reference.

## 4c. Speed ramps
- A speed ramp is a time-remap curve: `edit.json` shots take `"speed": [[editLocal, clipTime, "Ramp"|"Surge"|"Whip"|"Flat", "whoosh sfx"], ...]`. A good pattern per 2-bar shot: slow-mo (≈0.5×) → a `Ramp` burst through most of the clip → slow-mo landing, with the whoosh centred on the burst.
- Turn on pixel-motion frame blending for the slow parts (`build_edit.jsx` does it); AI clips at 24 fps stutter otherwise.
- Reversing a clip with a ramp (`[[0, 6.4, "Ramp"], [2.53, 0.6]]`) gives a free "rewind whip" for the last beat.
- Cut the music on the bar grid (tempo + phase from onset flux) and drop long silences; titles go in a soft lower-third band because orbiting shots move the people across the whole frame.

## 4. Tracking, roto and overlays
- **Tracking** (`tools/track_points.py`): pick regions from a gridded first frame (`drawgrid`), radius 40–90 px, textured areas (faces, ties, lapels, glass rims, skyline). Check the debug sheet; low `conf_min` or big drift means the object left the frame → give HUD items a `t1`.
- Nulls are 100×100 with anchor `[50, 50]`; expressions use `a.toComp(a.transform.anchorPoint)` so tracked points are exact in comp space.
- **Roto matte → depth:** plate · *behind* text · people matte · grain · contours · face scans · HUD. That order puts giant titles behind the people for free.
- **Contours** (`tools/matte_contours.py`): biggest external contours per frame, resampled to a fixed point count starting at the top-most point, temporally smoothed → stable animated paths. When subjects touch (a toast), use `--split-x` to cut the mask so each person keeps their own line. Add *Wiggle Paths* (Roughen, smooth points) + an offset echo line for an organic, hand-drawn feel.
- **Face scan:** a sweeping band used as track matte for (a) a sideways-shifted copy of the plate (the "slice") and (b) Find Edges → Threshold → Tint copy screened on top (holographic face). Without Threshold, hair/beard edges turn into a green blob.
- **Holographic look:** Glow + faint Venetian Blinds scanlines + a rare opacity flicker; motion always comes from library presets so timing stays on-brand.
- **Template tracking beats colour tracking** for a small object: tracking a pale blue car by colour locked onto the sea;
  OpenCV `matchTemplate` on a 90×70 crop, re-cut from each new frame, followed it for 5 s. Parent a null to the footage
  layer and key its Position in source pixels; labels and leader lines read `toComp([0, 0])`.

- **Screen replacement** (`tools/screen_track.py`, `SSCR.screenPin`): a colour-key bounding box has no perspective and
  jumps when a hand covers the screen (24 px mean, 56 px worst on a known-answer clip) → track the plane frame to frame
  (KLT, forward-backward check, RANSAC homography, re-seeded every frame), then re-fit each edge on the key and cross the
  lines; blend the two with a complementary filter (pull 0.15): 0.42 px mean, 1.07 px worst.
  - **Keep what is in front as a keyed copy of the plate laid over the content, not as an inverted matte.** As a matte,
    the soft edge of a motion-blurred finger showed the old screen through it (a green fringe between the fingers) and
    a hue key left the skin/green mixes opaque (a yellow-green rim). Keylight (bundled with AE; Screen Colour = the
    tracked key, Clip Black 35 drops the faint glass streak, Clip White 90) turns those mixes into real partial alpha
    without the screen's colour; a hue key + 1 px choke + spill suppressor is the fallback when Keylight is missing.
  - **Grow the pin's edges at right angles (mitred corners), and wide enough.** Grown from the centre along the
    diagonals, the middle of a long edge moved only ~60 % of Bleed and a one-pixel line of the old screen showed; and a
    compressed clip smears the screen colour 3-4 px past the true edge (chroma subsampling). Bleed 6 px with the keyed
    plate's quad 2 px wider: inside that band the key decides, so green shows the content and the bezel stays.
  - A file AE has open cannot be rewritten (OpenCV's VideoWriter fails silently): write a regenerated clip to a new path.
- **Locomotion that never skids:** drive it from the distance the controller has travelled, never from time or a blend
  slider. MotionMaxxing's mascot2 blends a Walk slider in and out over time and its planted feet slide up to 25 px a
  frame; The Agent has no legs (its file forbids them), so its rig turns the wheel hubs by distance / wheel radius and
  the base cannot skid (`SSMC.check`: 0 px). Lean comes from the real velocity through a damped spring, so every stop
  overshoots and settles without extra keys.
- **A character rig stays on model when it is drawn from the sprite's own data:** `ss_mascot.jsx` reads
  `styles.pixel.parts` (the same primitives `pixel_rig.js` rasterises) at 4 px per sprite pixel, with the same bands,
  clipped rows and face bitmaps; a rig drawn apart (Pip, a new mascot) was dropped because the examples must use our robot.
- **A heavy rig makes the bridge answer late:** AE can take more than a second to write a job's answer while it
  re-evaluates many expressions; `run_jsx` read the file at 0 bytes and raised an empty error although the job ran (it
  now waits up to 30 s for the answer to fill). Check what exists before re-running a job that "failed" silently.
- **A hand-made PORTAL guide broke the zoom chain:** reading its transform from another comp raised "invalid numeric
  result" and AE disabled every depth expression (all copies at 100 %, scenes stacked as ghosts). Let `zoomChain` make
  the guides (`portals: [[x, y, scale %], ...]`) and move them afterwards; check one depth layer's `expressionError`.
- **A zoom chain longer than 10 s went blank at the end; `hold: 0` made the loop jump:** the placeholder scenes were made
  before the chain comp was lengthened to the loop, and with no hold the creep key replaced the scene's key. `zoomChain`
  now sets the comp length first, stretches scene comps you pass (and rejects a different size) and skips the creep key
  when hold is 0. Also: a rounded mask path needs the first in-tangent pointing back (`[-c, 0]`), or that corner kinks.
- **Rolls that overlap jumped:** a roll that starts before the previous one ends interleaved position keys. `perform`
  now starts each roll when the previous one ends, from the position at that time, and `character_kit.acts_end` sizes
  the comp to when the last act really ends.
- **Lipsync, scored:** openness (X/A 0, B/F/G .35, C/E/H .7, D 1) against the voice's loudness per frame. Whisper word
  timings left the-agent's sample 4 frames late with the mouth shut on 40 % of loud frames (corr 0.14); shifting by the lag,
  opening X keys on loud frames and resting the mouth on silences gave corr 0.67, 14 %. `character_kit.fit` keeps a fix
  only when the score improves.

## 4b. Organic motion, freezes and voiceover
- **Organic strokes come from keyframe spacing**, not from a single curve: split the travel into 3–5 uneven segments, give each its own duration (some rush, some crawl) and ease (Land/Cruise/Settle), and drop 2–4 frame holds between some of them. `SSM.organicStops(v0, v1, frames, seed)` + `SSM.animateStops` do it with a repeatable seed per layer. A chasing Trim Start (offset by a Glide) turns it into a traveling brush stroke.
- Linear segments inside multi-stop animations (`Flat`) must set linear interpolation, not temporal ease — otherwise `KeyframeEase` gets `NaN`.
- **Freeze frames:** time-remap hold on the shot (keys in comp time!), 7% punch-in (Land in, Launch out), a 2-frame Cloud flash, a 48% Pine scrim, then a big foreground title (Chars Rise) + Tracking Settle subline + Organic Draw underline. A camera-click SFX on the freeze and a pop on the title sell it.
- Place audio in each shot's **local time** (`{"shot": i, "local": s}`) so changing a freeze never desyncs VO/SFX.
- **VO:** ElevenLabs v3 accepts tone tags (`[smooth 1970s TV announcer, dry humor]`, `[chuckles]`, `[short pause]`). Generate one file per line, trim silence (`silenceremove` both ends), loudnorm to −16, and if the edit is tight speed up with `atempo=1.07` (inaudible). Design freezes around the measured line lengths; land the punchline on the freeze title.
- **Freeze with the subject lit:** the scrim darkens only the background — duplicate the frozen shot above the scrim and track-matte it with the person matte (same time-remap keys, scale linked by expression), so the people stay at full brightness while the title lands.
- **Copy must sell the product, not just the joke.** First pass was funny but about the characters; second pass ties every punchline to what the library does ("Zero keyframes", "Tracked.", "Rotoscoped.") and the freeze title repeats the exact keyword the VO says. Use kicker "beats" that pop in sync with each VO phrase (`freeze.beats`, timed from silence detection).
- **Expressive VO:** ElevenLabs v3 at stability ~0.15 with energy tags (`[theatrical 1970s TV commercial announcer, big warm smile in the voice]`, `[beat]`, `[laughs]`) is far less flat than 0.35. Detect phrase starts with `silencedetect=noise=-35dB:d=0.16` to time beats and titles.
- **Harsh SFX:** measure before using — `Single UI Beep 02` sits at −3.9 dB mean with strong highs and sounds like an alarm; soft blips/plastic pops (`Blip 01_Variant Minus 18`, `Pop Plastic Micro 03`) read as "data" without hurting.
- **Text needs effects, not just position:** per-character blur + 118% scale in the reveal animator, animated horizontal blur on tracking reveals, motion blur on every graphic layer, and glow + soft drop shadow on big foreground titles.
- **Ducking:** drop the music ~9 dB under every VO line (0.2 s attack, 0.35 s release); with VO the whole mix lands near −16 LUFS when VO and music sit at −3 dB.

- **Kinetic type on freezes:** one line at a time, big and centered; contrast sizes (small tracked caps lead + huge serif hero) instead of same-size stacked kickers. Lines replace each other (shrink + fade out as the next slams in); beats that fall after the title cycle in the title's lead slot so nothing overlaps. Pivot text around its visual center (`sourceRectAtTime` → anchor) before scaling or tilting. Each entrance gets a short swoosh; the title a soft boom trimmed to ~1.8 s with a fade.
- **Clean freezes:** darken (~66%) *and* defocus the background (adjustment layer with Box Blur) under the type; cut the people from the clean plate, not from the finished scene, so HUD lines don't run through them under the title. Drop heavy glows on titles: they read as saturated noise behind big type.
- **Showing the product in the video:** a real screenshot of the app beats mock panels. Capture each state headless (`msedge --headless --screenshot "index.html?kind=…"`), rebuild it as a browser window comp with a cursor clicking each filter (`tools/build_app_screen.jsx`).

### Behaviours: the algorithm apart from the target (tools/ss_behaviors.jsx)
- **One contract for every target.** A behaviour only reads `BX` (region), `p` (eased progress), `PT(t)` (progress at any time), `OR` (origin) and `LOOP`; each target writes that prelude (a keyed Progress slider, an element's Reveal, SST's cover/reveal). So bubbles feed a shape, a background, a text matte and a wipe without new code. Group them by nature (fill, swarm, physics, modifier) and list per behaviour the targets that passed review: the next Claude picks family → behaviour → target.
- **Wrap behaviour code in a function** (`function BEH() {…} BEH();`): SST's prelude declares `c, o, P, S, k, q, r`, and a behaviour's own `var r` silently clobbered them.
- **Gooey / metaballs:** Gaussian Blur (~0.3 × bubble radius) then *Levels (Individual Controls)* on alpha only: `ADBE Pro Levels2-0032/0033` (Alpha Input Black/White) = 0.45 / 0.55 (values 0..1). Close shapes melt into one; keep one colour per layer or the blur mixes colours at the edges.
- **Motion blur smears a path that grows by expression** (the blob wipe looked out of focus) → no motion blur on behaviour pieces.
- **Springs on token curves:** drive each edge with the curve's own speed, `x(t) = Σ v(t−s)·e^(−d·s)·sin(ω·s)·dt` over the last 1.5 s (`PT` is read back in time). Overshooting curves (Pop) wobble more, Settle barely: the jelly follows the token, no extra keys.
- **Verlet in an expression is cheap:** re-simulate from `max(inPoint, time − 6)` each frame at half-frame steps (16 points × 360 steps × 6 constraint passes). Start coiled at the pinned end: a rope that starts hanging straight down reads as a falling stick.
- **Voronoi without libraries:** clip the region by each neighbour's bisector half-plane (Sutherland–Hodgman), O(n²) per frame is fine for 40 cells. Jitter the seed grid by ≥ 1.5 cells or the cells line up in columns.
- **Hand-drawn line boil:** a new drawing every 3 frames from a short cycle of 3 (`posterizeTime(fps / 3); Math.floor(time * f) % 3`). Shape layers: *Wiggle Paths* (`ADBE Vector Filter - Roughen`) with Wiggles/Second 0, Points smooth and the posterized cycle on Random Seed. Any layer: Turbulent Displace (Amount ~14–22, Size ~7, Pinning 1 = none) with the cycle on Evolution. This is different from the *Boil* preset, which jitters the whole layer; they combine. Styles carry it with `"modifiers": ["line_boil"]` in `library/packs.json` (Collage).
- **Dropped in review (2026-10-14):** spring as a text mask (the jelly box contains the text, so nothing reads), flock as a background (a small cluster in an empty frame), bubbles as an element box (the text lands before the box forms).

## 5. Design and layout rules
- **A rebuilt brand piece felt slow next to its reference** → we eased with tokens by feel (Arrive + Land/Ramp, 470 ms) while the reference *snaps* (85-92 % of a frame-to-card shrink in one frame, then a 0.3 s settle) → measure the reference first: per frame, the bounding box of the moving colour (OpenCV mask), 10-90 % time and the first-frame jump; a first-frame jump over 80 % is `Snap`, not an ease. `oversize` and `bento` now default to the measured curves.
- **A logo slid off after landing** → a pan keyed with a fixed token duration (`Stage`) outlived a shorter landing, so its last key pulled the layer on → end every pan on a key placed right before the landing (linear), never on a token length.
- Keep kickers and meters in empty corners; on push-ins faces move toward top labels.
- Giant behind-the-subject words at ~68% opacity so HUD labels stay readable over them.
- Stagger HUD entrances by ~0.3–0.6 s and sync SFX to them; one UI beep per element reads as "data arriving".
- Brand: Pine/Sea/Cloud/Spark/Coral from the *Essentials* Figma, Instrument Serif for display, Inter Tight for UI (`assets/fonts/`, OFL).

- **Promotional cut (not a slide explainer):** full-screen footage under oversized type (150–300 px), one idea per beat, hard cuts on the spoken word, and big two-colour shape wipes (Spark + Pine bars on the Whip curve) as transitions: the closing bars cover the last frames so the cut happens under a solid colour. Put the type on a bottom band (Pine at ~50 %) or on the empty side of the frame, never on faces. Busy demo footage goes into a big card next to the word, not full screen behind it (its own text fights the title). **One hero per beat**: a huge word (250–330 px) with a small kicker (60–76 px); two stacked lines of similar size read as a fight. Shape wipes need time and **continuity**: the bars that cover the end of a scene and the bars that reveal the next must have the same colours and direction (a colour swap at the cut reads as a flash), accelerate in (Launch) and decelerate out (Land), ~0.5 s + ~0.75 s; and every cut gets one (hard cuts between scenes felt abrupt). Short scenes lose half their time to the bars: open breaths in the VO (silence inserted in the pause before a phrase, `BREATHS` in `make_promo.py`) so each beat stays on screen ≥ 2.5 s and a speed ramp ~3 s. SFX must be set against the bed: at −14/−19 dB under a −13 LUFS pop track they disappear; a whoosh per cut at −3 dB and swooshes on hero words at −8 dB read clearly. Static pattern backgrounds look cheap; slow drifting lines (`lines` element) keep empty frames alive. Over footage, reuse the tracked scene comps (HUD chips, callouts) instead of the bare clip (`media` with `comp` and `hide`). Never put type over footage that has its own titles (the end card's reel showed through a Pine veil); use a clean plate. `tools/build_promo_all.jsx`.
- **Voice for promos:** one continuous read (ElevenLabs Multilingual v2, Chris, stability 0.45), never line by line, never stretched. Cut the scenes to the VO word times (`tools/vo_words.py`, whisper): a scene changes only in a pause, after its last word.
- **UI scenes in a promo for a motion tool must show the tool doing what the line says**, not a screenshot fading in:
  the panel builds on a base that stretches from a line, its sections and cards arrive in reading order, the cursor
  hovers / clicks / drags the real controls (positions read from the panel comps, not guessed), the result happens on
  screen (a live curve built from the dragged handle, its values updating by expression; a rule card flying into the
  brand), and a type block on the side swaps with each step. Split the VO so each phrase lands on its action. Blurred
  *video* behind the UI, never a still.
- **Layout QA before rendering** (`check_layout`): overlay type at 32 px or more, kickers included; microcopy inside a
  rebuilt app UI may stay small (say so). Headlines in a side block are left-aligned with their kicker. On light UI
  (Figma) put labels on a dark pill, never Spark on white.
- **Content on a CRT:** Screen blend plus a feathered mask (≈110 px) so the edge does not show; darken the glass under it
  when the plate already has something on screen; track the glass box frame by frame when the camera pushes in.
- **Callouts must point at what is on screen at that moment:** map the playhead to source time, check frames, and give
  each callout the duration of its shot.

- **Review round v9 (Motion DNA teaser), what went wrong and the fix** — now rules 16-24 in CONTRIBUTING §9:
  supers typed as a sentence and small → one word per beat on the whisper time, 150 px; UI side text 32-34 px in one
  long line → two-line blocks 86-136 px with `Words Slam`, the panels moved left to make the column; a background plate
  went black under the UI → the clip (12.07 s) started at −6.6 s and ran out at 5.47 s (`tools/qa_hidden.jsx` now flags
  it); the curve drag was too small to read → bigger handle travel plus a zoom rig on the editor; "just ask" typed into
  a floating card → a real chat composer, answer included; callouts on random spots → rings on car parts while that
  part is on screen; YES! fully hidden by one person → moved so one person covers it partly; hearts spilled into the
  next shot → outPoint clamped to the shot; the box sticker lost its text → text parented to the disc, stacked above.
- **Review round v10, what went wrong and the fix:** the curve in the panel moved 1.4 s before the cursor dragged it →
  a nested comp runs on its own clock (here editor time = scene time − 2.0 because of the panel's time remap): compute
  the offset through the chain and key the nested animation on it, with the same ease as the cursor; a spot played in
  the AE viewer jumped (the playhead scrubbed 15.5 → 3 → 20 → 9 s) → play the footage forward and cut only on its own
  wipes; cutting inside a wipe showed the spot's own black gaps (an iris that opens from black) → `blackdetect -d 0.04`
  on the source and cut around them; a generated close-up used a different mug than the wide shot → a hard punch-in on
  the liquid hides the prop; a title repeated what the product already says (MOTION DNA on the box) → use the empty wall
  for the presenter's name instead; a plate that ends one frame early still flashes black → `qa_hidden.jsx` now
  flags anything shorter than half a frame, and the final check runs `blackdetect` with `d=0.04`, not 0.3.
- **`blackdetect d=0.04` misses a single black frame at 30 fps** (2026-12-10): one frame lasts 0.033 s, under the
  minimum duration, so the "one black frame counts" check passed a render with a black frame in it (found with a known
  test render: `tools/test_production.py`). → keep `d` under one frame: `min(0.04, 0.9 / fps)`; `prerender_check` does it.
- **Review round v11:** a generated clip can end in black frames of its own (the box shot had 5) → `blackdetect` the
  source and cut at its last image, starting the next shot there; a tracked label froze when the shot got longer →
  re-track the whole new duration; a prop that should not be there (a white mug) is hidden with a punch-in computed in
  source pixels (keep the prop's top edge below the frame and the hands inside), then checked on a rendered frame.
- **Generating with characters that look real (teaser v12):** Flora refused every run with
  BILLING_WORKSPACE_MEMBER_USAGE_LIMIT_EXCEEDED (no charge); fal Seedance 2.5 reference-to-video rejected 4 of 6 shots
  ("likeness of real people", no charge) and accepted only the ones whose references show a robot or a wide shot;
  **Krea's Seedance 2.5** (MCP `https://api.krea.ai/mcp`, enterprise credits) accepted the same faces and references.
  Give each shot reference images (frames of the neighbouring shots) + `reference_audios` (the character's wav): the
  speaking clips came back with the right line and the character's voice (resemblyzer 0.84-0.87), no speech-to-speech
  needed. Seedance sometimes adds its own cut inside a 4 s clip: detect it (frame difference) and use the right part.
- **Continuity across shots → one multi-shot generation (teaser v12 round 2).** Symptom: a prop changed between
  separately generated shots (Marcus's mug went from amber glass to white ceramic), a door "burst" into flying wood,
  a hand came into frame from nowhere. Cause: each clip was its own generation, and "bursts open" reads as breaking.
  Fix: ask Seedance 2.5 for the whole beat in one run, with timed shots (`SHOT 1 — WIDE (0–3.5s) … HARD CUT to SHOT
  2 — CLOSE-UP INSERT … RAMPS TO SLOW MOTION … SNAPS BACK … HARD CUT to SHOT 3`), name the prop's exact look in
  every shot and again in a constraints tail ("the same amber tortoiseshell glass mug in shot 1 and 2, never white"),
  say "swings open fast… stays intact, no splinters, no debris", and "no other hands, no hand from outside the
  frame". Result: 9 s, three cuts exactly where asked (2.92 s, 5.88 s), the same mug in the wide and the insert.
  Whisper `small` can drop the first words of a line said under room noise: re-check with `medium` before regenerating.
- **SFX against dialogue:** measure each SFX window with ebur128 next to the lines around it before normalising. A
  door bang inside a generated clip was 4.5 LU over the line that follows it; duck that clip's first second with
  audio-level keys instead of lowering the whole clip.
- **Clips copied from an older edit keep their old speed.** Symptom: "the end looks slowed down and too short". Cause:
  the box close came from the v5 edit with `stretch` 222 % (2.1 s of source). Fix: read `stretch`/time remap of copied
  layers; play the move at 100 % and hold the last frame with time remap. From a script: enable time remap, set the
  new keys, then remove the default end key (removing every key first leaves the property hidden: "Can not set value
  at time").
- **Relinking ~140 footage items in one `run_jsx`** froze the file bridge and then After Effects closed (the project
  saved before it was fine). Relink or collect in slices of 30-60 items per call; if the bridge stops answering, clear
  `bridge/inbox` and `bridge/outbox/_bridge_started.txt` and start `tools/ss_bridge.jsx` again (`AfterFX -s`) once
  AE has finished loading.
- **Patching big JSX files from Python:** the files are CRLF; detect the newline (`chr(13) + chr(10)`) and replace
  with it. Never write the patch through a bash heredoc that contains `\n` / `\r` escapes meant for Python: write the
  `.py` with an editor tool instead (a heredoc turned them into real line breaks and broke the script).
- **Text over a photo covered the people.** Symptom: "muchas veces cortamos las caras, o el texto se sale del box…
  que las personas no se corten o no las ocultemos" (style previews, 26 Oct 2026). Cause: the text block and its panel
  had a fixed place. Fix: `tools/subjects.py` finds faces (Haar) and bodies (U2-Net) and `frame_people()` picks the
  left column, right column or bottom band that hides nobody, zooming and sliding the still if needed (never cutting a
  head); `tools/style_scenes.py` builds every style scene that way. Detectors take mugs and hands for faces: list them in
  `DROP` after looking at the overlay (`--overlay DIR`).
- **A shape layer whose path is in comp pixels landed off screen.** Cause: a new shape layer sits at the comp centre,
  so path points are offset by half the comp. Fix: set its Position to [0, 0] when the path is in comp pixels.
- **aerender's 15 Mbps H.264 is heavy for photo scenes** (1.2–6.9 MB for a 3.5 s style preview). Re-encode with x264
  CRF 30 (50–200 KB); for the web, VP9 WebM at 640 px (`tools/make_webm.py`) is a quarter of the GIFs' weight and keeps
  the photo's colours.
- **A rebuilt comp vanished from the scenes that used it.** Cause: a builder removed the comp by name and made a new
  one, and removing a comp removes its layers in every comp that nests it. Fix: rebuild in place (clear its layers,
  keep the item), as `tools/character_kit.py` does for `CHAR__<slug>`.
- **A pixel character scaled in After Effects goes soft.** Fix: set the layer's quality to Draft
  (`LayerQuality.DRAFT`), which samples nearest-neighbour, and collapse transformations on the precomp layer.
- **Figma (html_to_figma) drops CSS `clip-path` and elliptic `border-radius`:** slanted or round shapes come in as
  rectangles. Draw them as SVG paths (viewBox equal to the size). Figma's fonts also run a little wider: leave ~16 px
  of slack in pills and strips, and check texts against their painted frames after import.
- **A vertical phone clip in a 16:9 edit was an upscaled extreme close-up with no room for type** (MotionMaxxing X) →
  a 1080-wide vertical source cropped to 16:9 around a face is about a 2× upscale → put the vertical frame in the
  centre over a blurred, brand-tinted copy of itself and set type in the side columns; keep tight full-bleed crops for
  short hit cuts. 4K vertical masters crop to 16:9 at about 1:1.

### Notion page covers (2026-11-25, team space header)
- **The cover was cut top and bottom: title gone, labels half hidden, the page icon over a box** → Notion shows a cover full width at ~30 % of the window height, centred (a 5.9:1 strip on 1080p, ~4:1 on a narrow window), and the page icon sits over its bottom-left (~25-35 % of the width) → keep everything that matters in a centred band of height W/6, leave its bottom-left free, and skip a title (the page title sits right under the cover). `python tools/notion_cover.py fit IMAGE --crop y0,y1 --out OUT.png` scales the content into that band and outpaints the rest with Bria Expand on fal (keeps the original pixels, ~$0.04); `preview` shows the 6:1, 5:1 and 4:1 crops with the icon marked. Look at the preview before setting the cover.

### Composition and connector lines (review 2026-11-24, UGC explainer)
- **Content sat too high or too low, with big empty bands** ("algunas veces queda todo muy arriba o muy abajo, o espacios muy vacíos") → each camera crop was laid out by eye → every 1080 frame has a content band (under the step label, above the subtitles: y 180–900) and its content is one stack centred in it, with fixed gaps (24–40 px) between groups; rows are centred horizontally; badges centred, never left-aligned under a right-hand group.
- **Stroke lines ran over elements and the gaps around them varied** ("algunas líneas se ponen sobre los elementos y no guardamos las distancias proporcionales") → connectors were drawn at fixed coordinates → connectors live only in the gutters between groups or cells: they start 40 px after one group's edge and end 40 px before the next, at the content centre line, and never cross a bounding box; vertical links run on the cell's centre axis. Recompute them after any relayout.
- **Gradient glows cut off at the map edge** in the pulled-back view, and the map sat high with an empty band below → the glows lived inside the moving map comp → background (grid + glows) is one full-frame layer under the camera; the moving map is transparent; a pulled-back map is centred unless other elements share the frame, and then the whole group (map + numbers) is centred.

## 6. Audio
- **The narrator was heard twice** after a pause was inserted in one continuous read (UGC explainer v2, 2026-11-24) → the second half got `adelay` = the pause length (13 s) instead of its absolute start on the timeline (62.35 s), so it played over the first half → `adelay` takes the absolute start; check the gap with an RMS window (it must be silent) and transcribe a stretch of the render before calling it done.
- **Cutting to a reference track, the cuts drifted half a beat by the end** → `audio_markers.py beats` read 122.3 BPM on a 120 BPM track (its grid also sits ~0.1 s off the hits) → check the tempo against the *hits* over the whole track (first to last hit / number of beats) and the phase against the reference's own cuts; put the grid on the first hit and cut on `first_hit + n × 60/BPM`, rounded to the frame per cut (never accumulate scene lengths).
- Target about **−16 LUFS integrated** for web (measure: `ffmpeg -i out.mp4 -af ebur128 -f null -`).
- Music at 0 dB with a 1 s fade at the end; UI SFX around −9 to −11 dB.
- **Fit generated music without splicing:** find the drop with an RMS envelope (0.5 s windows) and offset the whole track so the drop lands on the key word; with ElevenLabs Music the structure in the prompt is followed roughly (asked 6.5 s, got the drop at 16.3 s), so measure, then shift.

- **Level every line, then the master.** Lines from different sources came 2-6 LU apart (TTS, speech-to-speech,
  generated video with its own audio). Measure each line in the mix (`ebur128` over its span), set per-layer gains so
  they sit within ~1.5 LU, then `loudnorm` + `alimiter` on the master (≈ −14 LUFS).

- **Stock TTS for an off-camera line did not match the character's on-camera voice** (Krea ElevenLabs stock voices scored 0.50-0.71 with resemblyzer against `dana_ref.wav`; the Seedance clip with `reference_audios` scored 0.88) → keep the speech-to-speech pass (Chatterbox HD on fal, `FAL_KEY`) for every off-camera line of a generated character. On Windows `pip install resemblyzer` fails building `webrtcvad`: install `webrtcvad-wheels`, then `resemblyzer --no-deps`, `librosa` and CPU `torch`.

- **Sound made in code (Tone.js, `add_sound`), 2026-10-26.** Rendered offline in headless Chrome, two runs match to
  within 1 bit (float rounding), so a track is reproducible from its cue list. Rules borrowed from HyperFrames' sound
  reference: every effect has a cause on screen, few and exact; a sound lands one frame after its picture (light
  arrives first); the same whoosh on every cut is the first thing that reads as a template, so repeats rotate takes;
  synthesised chimes and dings read as synthetic, keep them for one payoff. A sparse SFX-only track can't reach
  −14 LUFS under a −1 dBTP limit: the peak wins, so the mux prints what it measured.
- **faster-whisper failed twice before it ran:** `open() got an unexpected keyword argument 'metadata_errors'` (a PyAV
  that does not match it) → decode with ffmpeg to 16 kHz mono and pass the array; then `cublas64_12.dll is not found`
  on an NVIDIA card without CUDA 12 libraries → retry on the CPU (a VO line takes seconds there).
- **Local Chatterbox on an RTX 50xx:** Chatterbox pins torch 2.6, which has no sm_120 kernels → its own environment
  (`research/voice/voice_setup.py`) with torch 2.7.1 cu128 and Chatterbox installed `--no-deps`; never inside ComfyUI's Python.
  Kept out of the plugin (team rule, 2026-10-26): nothing that needs a GPU-specific install goes in the plugin, because
  most of the team works on Macs.

- **Beats and phrases without librosa** (`tools/audio_markers.py`, 2026-10-26). Spectral flux on a log spectrogram, the
  tempo from its autocorrelation with the peak refined between frames (a plain frame lag read our 100 BPM bed as 99.4;
  refined, 99.8, so a grid does not drift over a minute), and the phase that lands on the most onset energy. Phrases:
  silence below −40 dB relative to the loudest 10 ms for 0.12 s (silencedetect's rule, relative so a quiet take still
  splits). Ducking in AE: Audio Levels keys −9 dB, 0.12 s attack, 0.35 s release, phrases closer than 0.6 s stay ducked.
- **Hit markers landed ~35 ms early, so "2 frames before the hit" cuts were 3 frames early** (2026-12-09). Spectral flux
  rises as soon as the hit enters the 1024-sample window, before it lands → `audio_markers.hits` adds the window lag
  (measured on clicks at known times: 0.464 s → 0.499 s). Check onset tools on a click track before trusting a lock.
- **Re-mixing into a folder After Effects had imported from failed** (`WinError 32`: AE keeps imported audio open, and
  would also show its cached copy) → `audio_mix` writes each round to a new `mix_vNN` folder; `mix_audio` swaps the stem
  layers, removes the old stem items and mutes (never deletes) the raw VO and music it mixed.
- **A sample limiter does not hold a true-peak ceiling** on dense music (−0.9 dBTP against −1): inter-sample peaks →
  measure at 4x and trim inside the loudness loop. Dense or sparse tracks may not reach the LUFS target under the
  ceiling; say so in the report instead of pushing the limiter.
- **Regular "freezes" every ~5 frames are pulldown**, not a stalled render: 24 or 25 fps footage in a 30 fps comp
  repeats a frame every 4-6 frames (Conair film, 11-14 s) → match the comp to the footage, or Frame Blending.
- **Generated music sat flat (LRA about 1.5 LU) and had no breakdown** (MotionMaxxing X) → generators keep one level and
  ignore the structure asked for → shape the sections before the mix, on top of the VO ducking: about −2 dB under the copy, −3 dB and a 900 Hz low-pass
  into a stop, full level on the drop (LRA 3.6, the reels' range is 3.3-7.2; −4/−6 dB overshot to 14 LU); bake a
  breakdown with a ~500 Hz low-pass 6-8 dB down, crossfaded on bar lines.
- **Transcription cost far more than estimated** → each speech-to-text job bills on its own and the estimate
  under-quoted (1.1k ElevenLabs credits estimated, 19.8k charged for an hour) → pack every take and music candidate into one file,
  transcribe once and split by offsets (take durations from ffmpeg: header estimates were off by up to 1 s on short
  MP3s). Words found in a music file mean it has vocals.
- **Two lines of one voice-over sounded like two recordings** → a different direction tag per line (`[calm, intimate]`,
  then `[bold, swagger]`) changes level and intonation → one steady tag for a connected read; level the phrases after.
- **The beat grid read 124 BPM for a 142 BPM half-time trap track** → the kick spacing was taken for the beat → pick
  the tempo whose eighth-note grid fits the onsets best, and check a reported drop against the jump in RMS (here the
  real drop was 0.23 s later).
- **The master limiter pumped the voice** → VO peaks sat far above the music → control the voice's crest (about 11 dB)
  before the master; more than ~6 dB of limiting on the master means the SFX or music are too hot.
- **Stop motion fought the music** → its step rate did not divide the beat → pick one that does (at 144 BPM a beat is
  exactly 5 frames at 12 fps).

### Freesound and credits (phase 9, 2026-12-10)
- **A Freesound API token downloads previews only.** The original file needs OAuth2 (a browser login per user); the
  HQ preview (MP3 ~128 kbps) is what a token gets, so `freesound.py` converts it to 48 kHz WAV with ffmpeg (AE syncs
  WAV better than MP3) and keeps the MP3 when ffmpeg is missing.
- **The API filter is not enough for licenses.** Re-read each result's license URL (`credits.norm_license`) and drop
  anything outside the allowed set: a legacy Sampling+ or a NonCommercial sound must never reach a client project.
- **Signed generation URLs carry tokens** (Krea, Flora CDNs): `import_media` stores the address without its query
  string in `credits.json`, so a credits file can be shared without leaking access.
- **ComfyUI PNGs carry their own credit:** the `prompt` text chunk is the API graph; checkpoint/UNet names and the
  longest text-encode input give model and prompt without asking anyone.

## 7. Repo hygiene
- All repo content is **English** (code, UI, docs, commits).
- LLMs read only `library/INDEX.txt` (~1 line per preset); HTML/GIFs are for humans.
- README GIFs: 400 px, 10 fps, 2.5 s, `hqdn3d` + 48-color palette → ~0.5 MB each even with film grain.
- Binary assets via Git LFS (`.aep`, `.mp4`, `.mov`, `.webm`, `.ttf`); temporaries (`_*.png`, `*_raw.mp4`, renders) are ignored.
- Windows console: `PYTHONIOENCODING=utf-8` (or ASCII-only prints) — `→` crashes cp1252 consoles.
- `ffmpeg` inside a `while read` loop eats the loop's stdin, so later lines arrive cut ("Parse error… 'ount-up…'") → `ffmpeg -nostdin`.
- YouTube references: `yt-dlp` now needs a JS runtime ("No supported JavaScript runtime", then "video is not available") → `python -m yt_dlp --js-runtimes node --remote-components ejs:github …` (Node is installed).
- `match_reference` never matched a measured overshoot curve to `Pop` (it skips Pop / Recoil, which do not fit two AE keys) → they are skipped only when the measured curve stays inside 0–1.

- The preview pipeline re-renders **existing** previews too (text GIFs fall back to Arial when AE cannot see Inter Tight, a per-user variable font): after running it for a few new presets, restore the modified old GIFs/MP4s with `git checkout --` and commit only the new files.
- `make_library_mosaic.py` past ~70 presets: the inline ffmpeg filter graph hit the Windows command-line limit (WinError 206) and the 9-row grid had an odd height for libx264. The graph now goes in a file (`-/filter_complex`) and the grid is padded to even size.
- `pack_demos.jsx` / `queue_previews_and_styles.jsx` call `app.project.save()`: save the open project to `renders/_preview_build.aep` first, or they overwrite whatever project is open.
- Motion Style Map: reference videos stay out of git (`references/`, size and third-party rights); measure 60 fps sources on a 30 fps copy (per-frame thresholds depend on fps); continuous transitions don't count as cuts in the energy metric.
- Subagents can't write `.md` files in this environment: have them return the analysis text and write it from the lead session (never work around the block).
- **Outside resources:** Unity Labs CC0 VFX unpack as uncompressed TGA (372 MB of zips became 2.5 GB) → PNG keeps the alpha at ~1/9 of the size (272 MB), so `fetch_free_assets.py` converts them. Kenney audio ships OGG, which AE does not import → converted to WAV. Kenney particle packs repeat every sprite (black background, rotated, Unity samples) → the indexer skips the copies, and only runs of 60+ numbered frames count as an image sequence (`blackSmoke00-24` are 25 separate puffs).
- **Editing a UTF-8 file with PowerShell 5.1 `Get-Content -Raw | Set-Content` double-encoded every `·` and `…` (read as ANSI) and turned LF into CRLF** → edit repo files with Python (`read_text/write_text(encoding="utf-8")`) or the Edit tool, never `Set-Content`.
- Anonymous GitHub API calls hit the hourly rate limit after a research pass, and `gh` is not installed on this machine → `git clone --depth 1` into a scratch folder and read LICENSE files directly; release assets are listed at `github.com/<repo>/releases/expanded_assets/<tag>`. aescripts.com answers 403 to scripts: browse it in the browser pane.
- **A library item without its preview showed a broken image in the panel** (a style added without its demo) → the panel trusted that every file existed → every panel image now goes through `safeImg` (tries each source, then a named placeholder) and hover GIFs swap in only once loaded; `python tools/check_previews.py` (run by setup and `test_all.py`) lists what is missing.
- **Panel connectors (Agent › Connect):** `claude mcp list` names the same service three ways (`figma:`,
  `plugin:figma:figma:`, `claude.ai Krea:`) and a stale manual entry (`krea: … Needs authentication`) can sit next to a
  connected claude.ai one → match `^(claude\.ai |plugin:[\w-]+:)?<name>:` and call it connected if **any** line is
  connected; log in with the exact server name found (`claude mcp login "claude.ai Krea"`). Codex installs as
  `%APPDATA%\npm\codex.cmd`, which `execFile` only runs with `shell: true`. The Update check reads
  `git rev-list --count HEAD..@{u}` after `git fetch`; offline it fails → show "Update" (unknown), never "up to date".
- **The panel's Agent could not use Krea or Flora although both showed connected** → a headless run (`claude -p`) only
  calls the tools in `--allowedTools`, and the list had Figma but no generator → `FULL_TOOLS` lists
  `mcp__claude_ai_Krea`, `mcp__claude_ai_Flora` (and the hand-added `mcp__krea` / `mcp__flora`) plus `ToolSearch`
  (connector tools are deferred), and `NEVER` blocks the account tools (API tokens, trials, plans, LoRA training,
  sharing, deletes). Claude.ai connectors show `pending` in the init message and connect a moment later: check the
  tools a run actually called, not the init list. Generated media comes in with MCP `import_media` (URL → file →
  layer); Krea's `generate_video` with `preflight: true` gives the exact cost in compute units for free.
- **On a Mac the panel's Agent said the `motion-dna` MCP server "failed to connect (Executable not found in $PATH)"**
  → the panel started it with `python`, which macOS does not have (only `python3`, often in Homebrew, outside AE's
  PATH) → `pyExe()` in `panel/js/agent.js` picks the first python3 that exists on macOS. The same report showed Safe
  mode asked to read Figma: Safe has only the Motion DNA tools, Figma needs Full. A review for macOS found more:
  AE starts with a bare PATH (no Homebrew, no `~/.local/bin`, no `node` for npm-installed `codex`/`claude`) → the panel
  prepends them to `process.env.PATH`; Connect's Terminal window broke on the quotes in `mcp login "claude.ai Krea"`
  (AppleScript string) → every Terminal launch goes through `macTerminal()`, which escapes `\` and `"`; `findClaude`
  now looks in `~/Library/Application Support/Claude/claude-code`, `~/.local/bin` and Homebrew; the repo's `.mcp.json`
  says `python`, so `setup.py` registers `motion-dna` for the clone in Claude Code's local scope (which wins) with its
  own Python's absolute path wherever `python` is missing.
- **Review of the install/update path once teammates were using it** (three independent reviews, each finding
  verified before fixing):
  - `setup.py --update` crashed after the pull on Python < 3.12 (macOS ships 3.9): `os.path.isjunction` is 3.12+ →
    `is_junction()` reads the reparse-point flag. The pull had already happened, and the installed panel is a shell
    that loads its code from the clone, so Reload panel still got the new code; the rest of setup did not run.
  - The panel was deleted before the new one was extracted → it extracts next to it and swaps.
  - An update ran the old installer from memory → after a pull that changed `setup.py`, it runs the new one.
  - `codex.cmd` with `shell: true` split `D:/motion category ai library/…` into words and still reported success →
    run it through `cmd.exe /d /s /c` with each argument quoted (`windowsVerbatimArguments`), and trust
    `codex mcp list`, not the exit code. `where codex` lists the extensionless npm shim first → take the `.cmd`.
  - The first Full-mode message waited ~8 s for `claude mcp list` with Send still enabled → a second Enter started a
    second paid run; the panel is busy from the first moment now, and the generator check waits 3 s at most.
  - `import_media`: names with `%20` or `:` broke the file (unquote and sanitise), HTML error pages were "imported"
    (refused), downloads had no size cap (streamed to a `.part`, 2 GB), python.org's Python on macOS has no CA
    certificates (curl fallback).
  - The Python setup ran with is written to `panel/.python` (git-ignored); the panel uses it, never the Store stub.
- **`tools/record_cep_panel.py` stand-ins are JS inside a Python string:** a `'\n'` became a real newline and broke the
  injected script silently (the sheet never rendered) → write `'\\n'` in the Python source, and check the page console
  when a recorded scene comes out blank.

### Open-source web libraries rendered as video (tools/web_capture.py, 2026-10-26)
- **Real-time libraries (tsParticles, Pixi, p5, three.js) rendered frame by frame:** Playwright's clock: `install`
  before loading, `pause_at` once the page is ready, then `run_for(1000 / fps)` per frame, with `Math.random` seeded
  by an init script. Two traps: `wait_for_function("window.MATTE")` CALLS the function when the expression is one (use
  `typeof window.X === 'function'`), and `evaluate("window.FX_START()")` waits for the promise it returns, which never
  settles while the clock is paused (call it inside an arrow that returns nothing).
- **tsParticles sizes its particles for a screen:** at 1080p confetti read as dust (scalar 3.2) and fireworks as
  specks (draw the canvas at 1/3 and let CSS scale it up).
- **three.js ACES tone mapping washed the spark green to cream** → `NeutralToneMapping` keeps the token colours.
- **Rapier: `world.createCollider(desc, body).setRestitution(…)` throws** (a Collider's setters return nothing) → set
  restitution and friction on the `ColliderDesc` before creating it.
- **gl-transitions as AE mattes:** render each shader from a black texture to a white one; the frame is the mix map.
  Of 125 shaders, 49 give a hard-edged wipe and 25 a soft one; 41 are only a dissolve as a matte (they warp or recolour
  the pictures), 10 need the images or extra textures. A matte layer that ends turns the matted layer invisible:
  time-remap it so its last (white) frame holds.
- **HyperFrames registry components are timed in three places:** the root's `data-composition-duration`, the template
  root's `data-duration` and the inner `.clip`'s `data-duration`. Retiming only the first two left the inner clip at
  1.2 s and the incoming scene blank → change all three (or place the host at the transition's time and keep the
  component's own length). Their `check` also reports craft issues ours does not yet: a line on screen for less than
  0.5 s + 0.3 s a word.

## 8. Costs observed (Flora, USD)
| Item | Cost |
|---|---|
| Office views regenerated from office_wide (Nano Banana 2.1 image-to-image, 4K, 8 variants) | 0.632 |
| Office reverse angle: 2 variants with the master + close-ups as references, then 2 clean-up edits (Nano Banana 2.1, 4K) | 0.316 |
| README banner, 80s software-box poster: 3 variants at 21:9 with the props box as reference (Nano Banana 2.1, 4K) | 0.237 |
| README banner, synthwave version: 2 edits of variant 3 (new tagline, helix behind the box) | 0.158 |
| Team Notion cover, a line-up of service boxes in the banner's style: 2 variants at 21:9 with the README banner as style reference (fal Nano Banana Pro edit, 2K; fal list price, not a Flora charge) | ~0.30 |
| Team Notion cover, aged printed boxes: 2 edits of the chosen variant (worn cardboard, halftone ink, muted colours; fal Nano Banana Pro edit, 2K). One edit misspelt a spine label: check every label before picking | ~0.30 |
| Team Notion cover, too worn for the owner ("se ve muy dañado"): 2 edits of the clean variant with light wear only (intact corners, matte printed ink, slightly muted). Ask for "well-kept vintage", not "old": the model overdoes damage | ~0.30 |
| Team Notion cover refit: box row scaled into the Notion band, rest outpainted (fal Bria Expand) | ~0.04 |
| Nano Banana Pro still (2K) | 0.18 |
| Kling 3.0 Pro, 5 s 1080p | 0.706 |
| VEED background removal (5 s) | 0.135 |
| ElevenLabs Music (20–26 s) | 0.36 |
| ElevenLabs v3 VO line | 0.121 |
| ElevenLabs Multilingual v2, full 56 s read in one take | 0.121 |
| Nano Banana 2.1 colorize a reference photo | 0.035 |
| Nano Banana 2.1 still (2K) | 0.053 |
| Nano Banana 2.1 still (4K, comes back 5504x3072 JPEG) | 0.079 |
| Production components: 28 sheets (locations, characters, props) + 4 car test stills, 4K | 2.528 (2 more failed upstream, not charged) |
| MiniMax H3 Max, 5–6 s 768p | 0.48–0.58 |
| Seedance 2.5, 5 s 1080p | 6.05 (estimate said 2.48) |
| Seedance 2.5 r2v, 15 s 720p, 6 reference images | 7.325 (quote said 7.45) |
| Seedance 2.5 r2v, 15 s 720p, 9 reference images + 1–2 voice references (`audio_urls`) | 7.325 (quote 7.45); 12 s = 5.861 (quote 5.96); 8 s = 3.922 (quote 3.97) |
| Seedance 2.5 r2v, 8 s **1080p**, 4 reference images (keyframes as "reference image 1-4"), ~8 min | 9.648 (quote 9.775) |
| Nano Banana 2.1 is2i still, 2K 16:9 (teaser storyboard fixes and new close-ups) | 0.053 each (22 charged; failed runs are free) |
| ElevenLabs v3 voice line on Flora (`t2a-elevenlabs-tts-v3`) | 0.121 each; ElevenLabs Music 0.36 |
| fal `fal-ai/elevenlabs/tts/eleven-v3` (list price 0.10 / 1k characters) | ≈ 0.01 per short line (9 lines ≈ 0.04) |
| fal `elevenlabs/music/v2.5` (0.60 / min), 102 s teaser track | ≈ 1.02 |
| fal `fal-ai/elevenlabs/tts/multilingual-v2`, one 53.5 s narrator read (796 characters, UGC local recipe explainer) | ≈ 0.08 (list price) |
| fal `fal-ai/kling-video/v2.5-turbo/pro/image-to-video`, 5 s 1080p (1928x1072) | 0.35 list price (3 clips ≈ 1.05) |
| fal `resemble-ai/chatterboxhd/speech-to-speech` (voice conversion) | 0.02 / min (13 lines ≈ 0.02) |
| fal `fal-ai/sync-lipsync/v2`, 5 s | ≈ 0.25 |
| fal `fal-ai/elevenlabs/sound-effects/v2` (0.002 / s) | ≈ 0.03 for 5 effects |
| fal `fal-ai/kling-video/v2.6/pro/image-to-video` with audio, 5 s | 0.35 (audio unusable) |
| fal `fal-ai/kling-video/v3/pro/image-to-video` with audio, 4 s | 0.56 (the one used) |
| fal `fal-ai/kling-video/o3/pro/image-to-video`, 4 s | 0.56 |
| fal `minimax/h3-max/reference-to-video`, 1080P (0.05 / s) | ≈ 0.25 (clip came back 2.2 s) |
| fal Kling 2.5 turbo pro, six R4 plates, 5 s each | ≈ 2.10 |
| fal `elevenlabs/music/v2.5`, 102 s 1985 commercial track | ≈ 1.02 |

- **fal Seedance rejects our fictional characters** (`content_policy_violation` on `bytedance/seedance-2.5/reference-to-video`
  with the character sheets as references; the likeness filter does not know they are generated) → animate each shot from
  its approved still with Kling image-to-video on fal (one clip per shot, no dialogue) and lay the ElevenLabs VO over it.
  The look stays consistent because every still already came from the sheets. fal downloads: use `curl` (Python's
  urllib hit an SSL certificate error on Windows).

- **Flora accepts a batch, then runs fail with `BILLING_WORKSPACE_MEMBER_USAGE_LIMIT_EXCEEDED`** (the create call returns
  `ok: true` with a run id for every item; a few seconds later most runs are `failed`, one or two may still complete and
  bill) → poll every batch before assuming outputs exist, stop launching once one run reports the limit, and ask the
  workspace admin to raise it; failed runs are not charged.
| *The 1974 Boardroom* v3 total (3 stills, 3 clips, 3 mattes, 3 music tracks, 6 VO lines) | ≈ 5.24 |
| Krea Seedance 2.5 r2v, 6 s **1080p**, start image + 1 image + 1 voice reference (T02 opening) | 2,527.2 compute units (Krea enterprise; no USD rate published) |
| 3D Blocker test: Seedance 2.5 video-to-video (`v2v-seedance-2-5`, task reference), 5 s **draft (480p)**, a 5 s Blender clay block-out as the only reference | 1.29 (quote 1.389) |
| 3D Blocker test: HappyWan video-to-video (`v2v-happywan-gateway`), 5 s 480p, no audio, same block-out | 0.695 (quote 0.695) |
| 3D Blocker v2: Seedance 2.5 v2v draft, closed set, structured stop-motion prompt, block-out only | 1.29 (quote 1.389) |
| 3D Blocker v2: HappyWan v2v 480p, same inputs | 0.695 |
| 3D Blocker v3: 4 styled keyframes, Nano Banana 3 image-to-image (`i2i-nano-banana-3-gateway`), 1K 16:9, one per shot | 0.052 each (0.208) |
| 3D Blocker v3: Seedance 2.5 v2v draft, 4-shot block-out + 4 styled keyframes (`image_urls`) + style-bible prompt | 1.29 (quote 1.389) |
| 3D Blocker v3: HappyWan v2v 480p, same inputs | 0.695 |

- **3D Blocker on Flora (Blender clay block-out → video model)**: Seedance 2.5 v2v draft keeps the block-out's camera
  path and layout almost frame for frame but only re-skins it (the grey sky and plain floor stay); HappyWan v2v gives a
  finished scene (reflective floor, metal pillars, a real desk, The Agent closer to its sheet) but drifts from the camera:
  it starts frontal and nearer instead of wide and off-angle, and turns the orbit into a push. Use Seedance when the move
  must match (previs, cuts to a 3D plate), HappyWan for a look pass. Seedance draft can be finalised at 1080p in Flora
  within 7 days. LTX is not on Flora (Dec 2026).
  A block-out with a text prompt alone only re-skins the 3D; the look has to come from **styled keyframes** (the first
  frame of each shot restyled by an image model with the style bible) given as image references next to the block-out.
  Flora's IP check flagged a v2 Seedance take **High** (Android logo 0.89) for a generic cream robot with an antenna:
  paste every trait of The Agent's sheet into the prompt. With all three inputs (v3: block-out with cuts at 1/2/3 s, one styled
  keyframe per shot, a prompt that names each input's job) both Seedance and HappyWan kept every cut, every camera move
  and the keyframes' look, The Agent stayed on-model and the IP check came back Low; without keyframes (v2) HappyWan
  turned the eyes into plus signs and the rug red. Recipe, tool and style bible: `research/platforms/blender/blocker/`.

## 9. Code-rendered video templates (research/video_prompts)
- **A page that animates with timers or the real clock renders differently on every machine** → templates draw each
  frame as a pure function of time (`MDNA.scene({render(t)})`, random only through a seed) and the renderer calls
  `MDNA.frame(t)` per frame before the screenshot: frame N is always the same picture.
- **The first templates read as "basic" next to the Opus remakes** → what the remakes had: content density (kickers,
  meta text, real numbers, several layers at once), a finish (grain, glow, vignette, light), type hierarchy (tracked
  kicker + sans headline + serif-italic accent) and illustration (counters, corona, an illustrated poster). The runtime
  now ships `finish`, `glow`, `rich` and `kicker`; check templates on a `snap.py` sheet before rendering.
- **The Skillry remakes are MP4 only (no code to recolour)** → compare form, not colour: a Hald CLUT gradient map
  (luminance → ink, pine, sea, mint, spark, cloud) puts the remake in our palette next to our render (`compare.py`).
- **Motion blur by averaging 3 screenshots per frame took ~17 min for 15 s and ghosted discrete swaps** (two words at
  once on a beat) → blur only continuous moves; next, accumulate sub-frames inside the page instead of in Python.
- **`glow()` drew at full strength inside a faded group** (it set `globalAlpha` itself) → multiply by the current
  alpha. **`FootageItem.hasAlpha` does not exist** → read `item.mainSource.hasAlpha`.
- **`add_asset` only places indexed assets** → renders go into AE with `research/video_prompts/ae/import_render.jsx`.
- **A curve to AE keys: `setTemporalEaseAtKey` wants one ease per dimension of the property** (Scale is 3D on a 2D
  layer even when you key 2 values) → count the property's value, not the value you pass.
- Third-party prompts and remakes stay in `source/` (git-ignored, `fetch_sources.py`); the index keeps only metadata.
- **Two renders of the same template ran at once and wrote the same MP4** (a background chain that `wmic … terminate`
  did not stop, plus a new one) → before re-rendering, list the processes (`Get-CimInstance Win32_Process` with
  `html_to_mp4`) and stop the old one, or render to a new file name; a shared output is corrupt even if both finish.
- **Captions ran past their card in the tutorial** → `research/video_prompts/text_check.py` hooks `D.txt`/`D.rr`, samples
  the frames and lists every visible text that leaves the safe area or overflows the card under it. Run it before
  every render, with a `snap.py` sheet for centring.
- **The templates themselves looked mediocre once someone looked closely** (a leaf's veins drawn outside the leaf, words
  overlapping on a swap, an end card drawn over a fading dashboard, a sun glowing through the sea, a ray-marched shape
  tearing open, a 9 px final frame) → a strict designer QA pass on every template, at 0.5 s steps plus every transition,
  with full-size crops, then fixes. The recurring causes, now rules for every new template:
  - draw details inside their container with `g.clip()` (veins, illustrations, glows, sun light below a horizon);
  - text ≥ 24 px at 1080p (`kicker()` enforces it), measured masks, nothing cut by the frame unless meant;
  - no empty first frame and no dead static hold at the end: start moving, end on a slow push and a clean resolve;
  - a click must cause the visible change at that moment; a cursor that drags must be locked to what it drags;
  - transitions are designed (a match, a carried wipe), never a hard branch switch; one-sided dissolves on the art's grid;
  - mix colours in OKLab (RGB sea→cloud goes grey); `glow(…, light)` and `finish({light:true})` on light backgrounds;
  - a mix of two signed distance fields is not a distance field: morph with `smin` or sizes inside one field;
  - loops: drive every cycle from `t / duration` with whole cycles, and compare the last frame with the first;
  - `text_check.py` only sees `D.txt`: check `rich()` lines by eye.
- **The README previews looked dated and broken** (a black infinite zoom, banding on gradients, a "slideshow") while
  the renders were fine → the GIFs had 24-40 frames for 12-15 s (about 3 fps), 320 px and a small palette, and some
  started on an empty stretch → `make_previews.py` builds animated WebP from the full renders (480 px, 15 fps, full
  colour, alpha laid over the pine) and each catalog card can set `"preview": [start, end]` for its best stretch; all
  15 stay under 500 KB. GitHub shows animated WebP in a README like a GIF.
- **A template that reads repo data hung on "MDNA_READY"** (t14 loads `library/characters/<slug>/character.json`) →
  the renderers open pages as `file://`, and `fetch` refuses that scheme even with Chromium's
  `--allow-file-access-from-files` → load data with `XMLHttpRequest` (which the flag allows); `html_to_mp4.py`,
  `snap.py` and `text_check.py` pass the flag. In a normal browser, preview such a template through
  `python -m http.server`.
- **Pixel-art characters stay crisp only if nothing is anti-aliased** → `runtime/pixel_rig.js` rasterizes each
  primitive itself (pixel-centre tests), squashes and leans the whole sprite with nearest-neighbour sampling, outlines
  after posing, poses on twos, and the world is drawn at 240x135 then scaled x8; a preview GIF at exactly 2x (480 px,
  `flags=neighbor`, 10 fps, 32 colours) stays under 500 KB. The `rich` serif italic runs wider than its size suggests:
  measure the right edge of a closing line before rendering.
- **A character drifts when its sheet is drawn apart from the videos** → the character sheet is rendered from the same
  `character.json` the videos use (`t14_pixel_character.html?sheet`). The Figma expression sheet of the teaser robot
  shows an older, boxier body: use it for the six expressions only; the turnaround is the canonical body.
- **A second slide showed behind the demo comp in the tutorials' AE viewer** (Gian: "has a green solid on top of it and
  is duplicating the card") → the workspace PNG was exported from the Figma `TUT / AE workspace` component with its
  teal `comp` placeholder rectangle still on → a workspace plate that frames a live comp must have an empty, solid-gray
  viewer; hide the placeholder in the component before exporting. After replacing a footage file at the same path,
  reload it in AE (`item.mainSource.reload()`).
- **Tutorial screens went stale when the panel changed** (Gian, 2026-10-22: "make sure you are using the new UI") →
  the AE builds used PNG exports of the Figma screens, which lag the code → capture the panel itself: run
  panel/index.html in its browser preview mode with the Node stand-ins of tools/record_cep_panel.py (Playwright,
  device_scale_factor 2.2 for the 880 px dock PNGs) and read each element's box from the DOM for the highlights.
- **"Illegal use of reserved word" in an AE builder** → an object key named `with` (ExtendScript is ES3: reserved words
  cannot be bare keys) → rename the key, or quote it.

## 10. UI demos, loops and reels (from external skills we reviewed)
Rebuilt in our own words from two MIT skill sets reviewed on 2026-11-04; every item and what we did with it is in
`library/external_skills.json`. Stageshow 1.1.0 (github.com/benjitaylor/skills, ccb6a38) for UI demos and loops;
claude-animation-skills (github.com/artemnovitckii/claude-animation-skills, 5dbea55) for 9:16 reels. Curves are named
with our tokens; the numbers are theirs.

**Story and pace**
- **A UI loop that feels long or busy** → too many beats or no payoff → 10–16 s, 3–5 beats; the payoff stays readable
  for ~2 s; the next action starts within ~1 s of an exit. Nothing waits more than ~3 s.
- **"Hold the result" vs our rule that a hold is never static** → both stand: the UI result stops changing (data never
  rewinds or flickers in view), while the shot keeps a slow drift or push (Cruise). `tools/motion_qa.py` flags a whole
  frozen frame over 3 s.
- **Everything arrives at once** → one stagger for the whole scene → 40–80 ms inside a group (60 by default),
  80–120 ms between grid tiles; exits are the reverse stagger, all gone within 0.5 s.
- **A reset with no cause** (a value jumps back, a list empties) → nothing on screen did it → every change has a visible
  cause (a click, a drag, a key), and only what changed moves.
- **Moves around a cut look stitched** → the same brake on both sides → the move into a cut does not brake (Whip or
  Ramp, it ends in the cut); the first move after the cut lands (Land, 0.6–0.8 s; 1.6 s for a big pull-out).

**Timings that read as product UI** (our durations in brackets)
- Collapse 0.42–0.46 s on Settle; expand 520 ms (a card) to 640 ms (a launch); fly 750 ms (Sweep); swap 450 ms;
  page swap 200 ms with an 8 px rise (Blink); a state set by a click fades in ~150 ms; colour changes between distant
  hues ~200 ms; a connector draws in ~1 s.
- Counters: digits roll from the last digit, 45 ms apart, ~700 ms in all (an option for the counter pieces).
- Phones: a system response is ~0.5 s on Land; a swipe throw ~0.5 s on Coast.

**The cursor** (full model in `library/cursor_model.json`)
- **The cursor reads as a robot** → constant speed in straight lines → time grows with distance (300–650 ms), a slight
  arc, a short wait before the click, a press to 0.9 and a softer release; drags carry the card at 1.03 with 1–2° tilt.
- **The cursor hides the word it clicks** → aimed at the centre → aim at 85% across, 60% down the target.
- **A cursor parked on screen** → it never leaves → fade it after ~4 s of rest.

**Framing and spacing** (stills and every frame of a demo)
- **The UI looks small and staged** → it floats whole in the middle → crop 10–40% of the hero off the frame; the window
  or phone fills at least ⅔ of the width; satellites (toasts, cards) straddle its edge about half outside; one gutter
  for every edge.
- **Edges that almost touch look like a mistake** → 1–3 px apart → line them up or part them by 8 px or more. Words sit
  12 px in from any edge (under 8 px is a fault); a button sits 8–12 px under the field above; 4–6 px of ink between a
  title and its subtitle.
- **Too much real text** → every label written out → 3–7 real strings per frame; the rest are placeholder bars.
- **Bento grids**: one hero tile; ⅓ to ½ of the tiles show UI; stat numbers 48–72 px with the unit on the same line;
  tile copy 17–24 px.
- **Leader lines** (callouts): 1 px (1.5 at hero scale), stopping 4–6 px short of the object, a 4 px dot at the end,
  at most one bend; labels at least 150 px apart in an exploded view.

**Checking**
- **A one-frame pop nobody saw in the stills** → a missing tween or a key on the wrong frame → run
  `python tools/motion_qa.py <render> [--loop]`: it flags a region that is still, moves in one frame and is still again
  (face swaps on a pixel character are meant), frozen holds, and a loop that does not close; it also proposes the
  poster frame (settled, never mid-change).
- **The builder reviews their own work and sees what they meant** → a second look with only the frames (no notes, no
  script) catches what the builder cannot.

**From the example scenes** (Stageshow's 71 example folders and 9 teaching lessons, read in full)
- **Curves seen most, on our tokens:** the commonest UI curve [0.22, 1, 0.36, 1] and its cousins [0.16, 1, 0.3, 1] and
  [0.19, 1, 0.22, 1] are Land; travel and exits [0.45, 0, 0.1, 1] are Cruise; a single 900 ms choreography move
  [0.72, 0, 0.22, 1] is Surge; closing a popup accelerates ([0.4, 0, 1, 1], 0.24 s): Launch.
- **Typing that reads as a person** → one speed everywhere → by context: 38 ms a character in a chat, 42 in a document,
  52–55 in forms, 60–70 in messages and tables, 95 on a phone keyboard, 110–150 for a teammate; uneven (a fixed set of
  factors around the base); select-all before overwriting a value; the caret is solid while typing and blinks ~1.05 s at
  rest; a streamed AI answer runs ~40 ms a word after a ~1.1 s thinking beat.
- **A label that changes size jolts the layout** → each state laid out on its own → all states share one cell sized to
  the longest; they crossfade 0.25 s with a 2 px blur, the new one 80 ms late; a label grows away from its chevron; a
  number's box is sized to its final value before it counts; an error line has its lane reserved under the field.
- **Text that hops at the end of a scale** → the whole button scaled → scale only the fill or the disc, never the text.
- **Exits and handovers:** an exit fades 4 px up before it is removed; a second choice continues from where the first
  is, never restarts; a flyer lands on the measured object, not its padded slot; a spinner is already turning when it
  appears; a dragged thing keeps the point that was grabbed; an insertion carries its neighbours; in a scene crossfade
  the incoming scene leads (in 0.45 s, out 0.45 s after 0.1 s); exits run in reverse, satellites first (0, 0.22, 0.5 s).
- **Shape morph (a pill that becomes a panel):** grow on a spring (ζ 0.7, ω 15) ~500 ms; shrink stiffer (ζ 0.98, ω 19)
  ~380 ms, 120 ms late; the content leaves in 0.12 s to 0.88 with blur and comes back after 0.16 s.
- **Expand into detail:** the card becomes the detail as the same element (~620 ms on Land); closing, the body fades
  first (0.08 s); the screen behind dims to 0.55 instead of scaling.
- **Drags:** no easing while carried, a 0.32 s settle on release; the drop slot jumps cell to cell and only fades (0.12 s);
  a file's drag image is at 0.82–0.85 opacity and shrinks to 0.5 in 0.24 s on drop; a swipe leaves at the finger's
  last speed (300 ms) and the gap closes in one ease.
- **Cause and loops:** the result follows its cause one beat later (250–350 ms); the loop reset has a visible cause
  (undo, back, clear) with overlays hidden before the state snaps back, or the next loop is a new scene; skeleton rows
  resolve top to bottom 70 ms apart (shimmer 1.6 s); "Delivered" at 600–700 ms, "Read" 0.9–1.2 s later.
- **Charts:** a line draws left to right over ~1.1 s (Cruise), its area 80 ms behind, the end dot lands at the end;
  scrubbing is one 1.5 s stroke while the readout snaps to the nearest point and its digits roll 25 ms apart.
- **Composition:** crop filler, never a value the story needs; the new item is the heaviest thing in the frame; focus by
  depth, never by dimming the neighbours; a crop through repeated items shows 40–75% of the last one; stacks share one
  width with a 12 px gap, tilt only paper and never past 8° (top card straightest); a popover sits 8 px under its
  trigger; masks fade only the edge where content is hidden (8 px).
- **Style faults to avoid in UI demos:** purple gradients, coloured glows, tracked capitals, sparkle "AI" icons, invented
  rainbow icons, text under 11 px; only the subject row gets real detail.

**Reels (9:16)**
- Script for ~40 s: 110–120 words (~2.5 words/s): a hook, the common belief, a turn on "But", examples that build, the
  mechanism, a payoff that answers the hook. A new shot every 2–4 s, cut on caption beats; one dip to black on the turn
  (0.18 s in, 0.1 s hold, 0.16 s out).
- Captions: 1–3 words (the stick-figure engine caps at 2 words and 13 characters, lowercase, no punctuation), never ending on a small word ("the", "a"); each pops from 0.82 on Pop
  in ~0.1 s and stays until the next one if the gap is under 0.5 s. `add_captions max_words=3` applies the word count and
  the small-word rule.
- Trim leading silence (−45 dB) so the hook lands on frame 1. Mix: music ~0.22 under the voice, ducked further while it
  speaks; master to −14 LUFS (our rule already). A new voice take is re-timed onto the shots by its word timings.
- Keep text inside the Instagram safe area: 220 px from the top, below 1500 px kept clear, 100 px from the sides.
  `python research/video_prompts/snap.py <template> out.jpg <times> --safe` draws it on 9:16 frames.
- **Contact sheets that lied about the shape** → `snap.py` squeezed every frame into 640x360, so square and vertical
  templates looked distorted in the check → it now reads the scene size and tiles each frame at its own aspect.

- **A phone or card goes empty (pine/green) mid-shot** → the reel inside its precomp is shorter than the time the layer
  stays on screen (a camera ride lingers, or a showcase outlasts the shortest clip) → after building, give every phone
  layer whose reel ends early a Time Remap expression `Math.min(value, <reel end - 1 frame>)` so it holds its last frame
  (`freezePhones` in `media/local_ugc_explainer/ae/build_v03.jsx`), and end a showcase with its longest clip.

## 11. Other tools: Blender, Cavalry, Affinity (research/platforms)
- **Porting presets one by one would not scale** → the AE engine's animation calls (SSM.animate, animateBezier,
  animateStops, animateRaw) are wrapped while each preset runs on a test solid, so every preset becomes data
  (`portable_presets.json`); each tool only needs an interpreter. 37 of 49 motion presets are fully portable.
- **AE cannot hold a curve that leaves 0-1 (Pop, Recoil) in two keys**, so the engine splits them into three; Blender
  and Cavalry take the cubic-bezier directly, so the recipes keep the token name, not AE's keys. Measured against the
  CSS cubic-bezier, both tools match at 0.000 %.
- **Blender 5:** actions are layered (`action.fcurves` is gone: `action.layers[0].strips[0].channelbag(slot).fcurves`)
  and video left `image_settings.file_format` → render PNGs and join them with ffmpeg.
- **Cavalry:** `setFrame` rounds to whole frames (sampling at fractions looked like a 31 % curve error); y is up and
  rotation counter-clockwise; opacity is 0-100; a text box is 300 px tall by default and hangs below its pivot, so text
  sat ~155 px low on its card → `autoWidth` + `autoHeight`, then centre on `getBoundingBox`. Its MCP server (Canva's
  extension, `localhost:6768/sse`) runs on the free Starter licence and asks for approval in Cavalry the first time;
  Windows' `Get-NetTCPConnection` did not always list its port while it answered.
- **Affinity** has an MCP server of its own (Settings › Model Context Protocol, `localhost:6767`), off by default.

## 12. 3D: Blender in the background, anchors, GLB in Advanced 3D (phase 8)
- **Rigged motion from BoneDry (glTF) landed sideways and the anchors stayed behind** → its GLB is Y-up with one node
  per rigid part (rest identity, world-space TRS from rest): convert vectors (x, y, z) → (x, −z, y) and quaternions
  (x, y, z, w) → (w, x, −z, y), apply D @ rest to each part, keep each quaternion on the previous one's side
  (`make_compatible`), and read times from the input accessor (a 3 s transition clip came out as 91 samples). Named
  anchors sat on the root, so they ignored moving arms → each named point rides on its own part (`mdna_point_parts`):
  0.045 px max pin error on a lifting claw. BoneDry's strict lint flags parts that rest against each other by design
  (arms on the body) as swept interpenetration → `contact_exclude` pairs in the rig header (`tools/bonedry.py`).
- **`look` called every wall "off camera"** → bound-box corners behind the camera project mirrored; judge off-camera
  only when every corner is in front (or every corner behind). Shot checks need the scene evaluated at a frame
  (`frame_set` + `view_layer.update()`) or a camera rig reads as sitting inside the floor.
- **Labels pinned to a bounding-box centre drift** → an asymmetric object that turns moves its bbox centre even when
  the point you meant does not (5.3 px at 960 wide on our robot head, about 10 px at 1080p) → anchors are fixed points
  in the object's own space (`origin`, `center`, `top`, `front`… from the rest-pose bounds, or `[x, y, z]`), projected
  with `world_to_camera_view` every frame. Measured against a rendered marker: 0.02 px mean, 0.06 px max.
- **A lit marker biased the centroid by 0.4 px** (the key light whitened its top) and a red marker merged with the
  robot's red antenna tip → markers are unlit magenta spheres (black base, magenta emission), excluded from mattes,
  the GLB export and the bbox QA. A marker inside a solid object is invisible: test anchors sit in free space.
- **Blender 5 compositor:** the tree is `scene.compositing_node_group` (a node group with a Group Output socket);
  File Output wants `format.media_type = "IMAGE"` before `file_format`, items via `file_output_items.new(type, name)`,
  and a `/` in an item name becomes `_`, so each pass folder gets its own File Output node.
- **EEVEE has no Object Index pass** → per-object mattes come from Cryptomatte (`CompositorNodeCryptomatteV2`,
  `matte_id` = comma-separated object names, output "Matte").
- **GLB in AE (Advanced 3D, `ADBE Calder`)** reads 512 px per glTF metre and re-centres the model on its bounding-box
  centre → `tools/blender3d.py glb_bounds` reads the GLB's own JSON chunk and `SS3D.model` offsets the layer by that
  centre, so the model sits origin-true (probe silhouettes within 0.08 px of Blender's).
- **Position is 3D-spatial even on a 2D layer** → `setSpatialTangentsAtKey` needs three values; `Scale` keys need
  three values too (`[0,0,100]`, not `[0,0]`).
- **A label on an object's own far side stayed visible** (the ray test skipped the anchor's own object) → the own
  object hides its point when the ray crosses it well before the point (1 % of the distance, at least 2 cm); off for
  `origin`/`center`, which sit inside the mesh. Known answer: a box turning 180° hides its front on 16 of 31 frames.
- **Right-justified text already hangs left of its origin** → do not move its anchor to the right edge, or it jumps.
- **The 3D looked flat and CG** (Standard view clipped highlights to white, knife-sharp edges, a holdout floor with no
  contact shadow) → AgX with "Medium High Contrast", a Bevel modifier on every primitive (2.5 % of the size, 4
  segments, limit by angle 30°, harden normals; the Bevel shader node does nothing in EEVEE), lights placed relative to
  the camera's azimuth, and a studio HDRI (Poly Haven CC0 in `research/platforms/assets/hdri`, Blender's bundled `studio.exr` if missing)
  lighting and reflecting only, the camera seeing the plate colour through a Light Path "Is Camera Ray" mix.
- **AgX changes data passes too** → every File Output PNG goes through the scene's view transform; mattes and the
  shadow pass set `format.color_management = "OVERRIDE"` with view "Standard", or a 50 % matte comes out 197.
  QA renders with magenta markers keep "Standard" (AgX turns the marker white and the centroid test fails).
- **An EEVEE holdout floor kills the Shadow pass** (all 255 on the floor) → the floor renders as a normal object (a
  darkened plate tint), is cut out of the beauty by its own Cryptomatte matte (Set Alpha, "Apply Mask"), and its
  Shadow × AO goes to `shadow/` (white = none); only the key casts shadows (a rim's shadow filled the
  whole floor). AE makes it a shadow-coloured alpha layer (next bullet). Cycles keeps `is_shadow_catcher`.
- **A glow baked into the render cannot be tuned** → the Emit pass goes to `emit/` and AE adds it with a Gaussian
  Blur on an Add layer: the bloom stays editable (or off).
- **GLB in Advanced 3D keeps only base colour, metal/rough, normal and emissive** (no clearcoat, transmission or
  subsurface), adding any AE light turns off its default HDRI, and Advanced 3D does not run on Intel Macs with
  integrated GPUs → for hero shots render in Blender and pin live AE layers; use `add_model` for simple, opaque models.
- **An environment light in Advanced 3D takes an HDRI by script** → import the `.hdr`, add it to the comp hidden, and set
  `envLight.lightSource = hdrLayer` (matchName `ADBE Light Env Atom`, "Source"); `SS3D.model` does it with the same
  studio HDRI Blender reflects (`library/3d.json` `hdri_default`).
- **A shadow pass on a Multiply layer turned the frame grey with no plate under it** (blend modes need a layer below)
  → the shadow layer is Invert + Shift Channels (alpha from luminance) + Fill in the Agent's shadow colour: a normal
  layer that darkens whatever is under it. Mattes are written Raw (coverage); the shadow stays sRGB-encoded, because AE
  darkens a display-space plate.
- **The robot in the 3D example was off-model** (a boxy GLB head with a smile, ears and a single antenna) → The Agent is
  built from its character file (`agent_3d.py`): sprite parts give the proportions, the palette the colours, the
  emotions the face, so it can never drift from the sheet. Check it side by side with `robot_turnaround` (Figma 05).
  For cream characters set `"contrast": "punchy"` (the t17 demo does): the default Medium High Contrast washes the
  cream toward white. The default stays provisional until the owner signs off the look.
- **A label stayed on the Agent's screen after it turned away** (8 cm own-mesh tolerance in the occlusion ray, deeper
  than the CRT lip) → the tolerance is `max(6 mm, 0.15 % of the distance)`; and a see-through part (the glass sheet)
  hid the screen label on 50 frames → objects flagged `mdna_no_occlude` never hide a point.
- **Pin error on a convex tip read 1.2-1.5 px and the antenna could not be measured** (a marker sphere at the very top
  of a dome is half buried in it, so its blob centroid shifts up, or it counts as partly hidden) → position QA renders
  with `"markers_only": true` (only the markers reach the camera) at 2x with 7 mm markers, reported at delivery
  width (`blender3d.py pin-compare <out> 1280`); visibility is checked apart on a normal markers render.
- **Turntable labels crossed the body** (a fixed side, then a side from the axis alone put CRT SCREEN over the screen)
  → `SS3D.pin` `side: "auto"` + `axis` (an anchor on the turning axis) + `clear` (px the label keeps from the axis):
  the label stays outside the body on its part's side and switches sides only while faded out near the axis;
  `soften: 3` fades visibility over 7 frames instead of cutting. A loop gets no entrance animation (the seam).
- **Hero stills** → `"quality": "hero"` (library/3d.json qualities): Cycles on Metal (Mac) or the CPU, never
  CUDA/OptiX, 192 samples with adaptive sampling and OpenImageDenoise; EEVEE stays the default for motion.
