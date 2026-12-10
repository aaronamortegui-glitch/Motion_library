<img src="docs/screens/motion-dna-banner.jpg" alt="Motion DNA: the motion library to boost your skills. New, for After Effects" width="100%">

# Motion DNA

Motion made with AI all looks the same: same curves, same moves, same templates. **Motion DNA** gives it an identity.
It is a motion library for After Effects (80 moves, 14 curves, 9 styles, 12 techniques and a kit of 159 pieces Claude builds for you, built on measured references)
with a panel for designers and an AI agent that works inside After Effects. You direct; it accelerates. Every brand you
animate keeps a profile that **learns from each review**, and everything it makes is native keyframes.

<img src="docs/screens/cep-panel.gif" width="280" align="right" alt="The Motion DNA panel in After Effects">

**What you get**
- **Your motion, not the default.** Pick moves and curves by feel (energy 1 calm → 5 explosive, tone), hover to see
  them move, apply them to the selected layers. Already animated? Keep your keyframes and change only their timing and
  curve.
- **Brands that learn.** Each review note becomes a rule of that brand; the next order, the next video and the next
  person start from everything it learned. Share a brand with one file.
- **An agent that knows the library.** Ask in plain words ("animate these Figma frames in the Editorial style"); it uses
  the library, the brand and your selection, and shows what each order cost.
- **Claude where you prefer.** The same conversation continues in the panel, the Claude app or a terminal: one per brand
  and one per video.
- **A kit Claude builds for you.** 159 semi-finished pieces (transitions, titles and callouts, shapes, organic
  backgrounds, looks, text animations, 3D moves and behaviours) that size themselves to your text, take the brand's
  colours and move on the same token curves. Pick one in *Agent › Prompt library › Kit* or ask for it by name.

<br clear="right">

## What's new

- **3D with live labels (phase 8):** `render_3d` renders a scene in Blender in the background (look-dev rigs and materials from `library/3d.json`, a camera move on our token curves; beauty, depth and per-object mattes with alpha) and writes each anchor's screen position per frame; `import_3d` brings it into AE with a null per anchor and the matched 3D camera, and pins live text to the object (0.02 px mean error in rendered frames, hidden when it goes behind); `add_model` puts a GLB in AE's Advanced 3D with the same camera moves. Technique *3D with live labels*, `docs/examples/3d-live-labels.gif`.

![3D with live labels](docs/examples/3d-live-labels.gif)

- **Two external motion skill sets reviewed item by item (both MIT), rebuilt in our words and tokens:** Stageshow's UI-demo rules (story, framing, spacing, bento, leader lines) in `docs/LEARNINGS.md` §10, its cursor timing in `library/cursor_model.json`, and a motion checker for renders, `tools/motion_qa.py` (one-frame pops, frozen holds, loop seam, poster frame); from claude-animation-skills, four 9:16 templates (**t23** hop steps, **t24** map route, **t25** exploded view, **t26** a number riding a line's tip) and the reel rules; captions get `max_words` and never end on a small word; `snap.py --safe` draws the reel safe area. Every item and its fate: `library/external_skills.json`. Plus **t22**, a square pixel GIF where The Agent eats a repo.
- **A brand sizzle grows the library (Pop palette grid):** from a frame-by-frame analysis of a personal-care brand sizzle (`library/references/pop-palette-grid.json`), six techniques built as kit pieces on our tokens: *Palette strobe* (`oversize`), *Frame to card grid* (`bento`), *Masonry scroll wall* (`masonry`), *Word per cut* (`word_cuts`), *Count-up product drop* (`count_drop`) and *Pattern repeat drift* (`add_look` `repeat`); three moves (`Card Expand`, `Card Shrink`, `Turntable`) and the style **Pop Grid**. Palette pieces take every brand colour (`palette`, or `brand`).
- **From the MotionMaxxing review (MIT), rebuilt on our tokens:** a named collaborator cursor that clicks on arcs and a selection marquee (`add_element` `cursor`, `selection`), a per-letter font swap on one layer (`animate_text` `font_swap`), `audio_markers` (beat grid, hits, voice phrases with a timing table, music ducking; ffmpeg + numpy only), two glossary groups (*Principles*, *Interface & sound*) and five prompts, all playing in the library guide.
- **The panel shows the new work:** *Agent › Library* has a **Web Motion** tab (the 11 social carousels, The Agent talking, the videos made in code, the 3D turntable), each playing its clip with its order; techniques play their moving example on hover. Data in `library/create.json`, built with the library guide.
- **The library guide shows everything:** `library/guide.html`, in the deck's language and gallery first, in four groups:
  *Library* (moves, text, curves with the springs, styles, kit), *Create* (effects and 3D from the open-source engines,
  characters, whole videos made in code, the sound kit you can play), *Workflows* (techniques, apps and the panel) and
  *Ask* (31 prompts, a 36-word glossary with live demos). Every piece plays an example from our own material.
- **Characters that talk:** a pixel character from its file, drawn in Figma as editable pixel art (motion-adn ›
  11 · Characters), built in After Effects with crisp pixels (`add_character`) and lipsynced to any voice line
  (`lipsync`: word timings to mouth shapes A-H, fitted to the voice and scored). `python tools/character_kit.py`; no GPU, nothing to install.
  The same Agent is also a live vector rig (`add_character style=vector`, `tools/ss_mascot.jsx`), drawn from the same
  part list as the pixel sprite so it stays on model: move its null and it rolls on its base (the hubs turn by the
  distance travelled, so it never skids: its QA measures 0 px), leans into the move and settles; poses, emotions and
  visemes are the file's, the face only on its screen.
- **Craft:** an infinite zoom chain built natively (`zoom_chain`: every scene an editable comp, a PORTAL guide inside
  aims the dive, the last scene opens into the first so it loops) and screen replacement inside footage
  (`screen_replace`: `tools/screen_track.py` tracks the corners in perspective, 0.42 px mean error on a known-answer
  clip, `tools/test_screen_track.py`; a native occluder matte keeps hands in front). `tools/ss_craft.jsx`.
- **Sound by default:** every finished animation gets its sound effects, made in code with
  [Tone.js](https://github.com/Tonejs/Tone.js), so they are ours to ship. `add_sound` reads the comp and gives each
  visible action its sound, few and exact: a whoosh on cuts and big moves, a swish, a pop, a soft tick for text, or what a
  marker `sfx: hit` asks for. Each lands one frame after its picture, repeats rotate takes, and it all arrives as one
  layer, *Motion DNA sound*. Hear the kit in `tools/sound/kit.html`.
- **Twenty open-source engines, put to work** ([the list](docs/OPEN_SOURCE.md)): real springs and wobble from
  react-spring and anime.js (`apply_spring`), 2D physics from matter.js (`physics`: fall, drop in, burst), 73 shader
  transitions from gl-transitions (`gl_transition`), and `add_fx` for confetti and fireworks (tsParticles), sparks
  (PixiJS), hand-drawn annotations (paper.js), generative backgrounds (p5.js, OGL), the DNA helix and product turntables
  in 3D (three.js) and 3D shapes that pile up (Rapier). Screen recordings from OBS (`record_screen`), faster word timings
  (faster-whisper), and, in research, HyperFrames' 450 blocks in our colours and curves and free local voices (Chatterbox, NVIDIA only).
- **More apps for the Agent (Full mode):** Google Drive (search, read and download files; create one when you ask),
  Slack (search and read; it writes drafts for you to send, never sends) and Blender (Blender Lab's MCP, the one the
  Claude app installs; open Blender with its add-on). Drive and Slack come from your Claude account's connectors.
- **Show the agent a video:** *+ Image / video* (or drop a file) takes an MP4, MOV or WebM as a reference. Claude reads
  images, not video, so the panel saves the clip in the project's `Claude/attachments`, sends 8 frames spread across
  it with their times, and its length, size and frame rate; in Full mode the agent can pull more frames around a
  moment you name. On a Mac it needs ffmpeg (`brew install ffmpeg`).
- **A living DNA helix:** the panel header has a mark of two strands of dots that turn slowly while you work and speed
  up while the Agent is busy; the same helix is the chat's "Working…" loader. Eight loader ideas on the tokens (two with
  our robot) are in [`research/loaders/index.html`](research/loaders/index.html).
- **The chat uses the whole panel:** the conversation grows into all the free space and scrolls on its own; the chat box
  and its tools stay at the bottom. *Open old conversation* (under the chat box) goes back to an earlier chat of the
  project, so the Project tab is now just the setup and the folder. Rules are kept per brand or as general rules.
- **Curves on Mac:** a press anywhere in the curve editor grabs the nearest handle, and the drag no longer depends on
  hitting the small dot or on Retina screen maths, so the handles move on a Mac trackpad too.
- **Show the agent an image:** paste a screenshot (Ctrl+V), drop image files on the chat or press *+ Image*. The
  images go to Claude with your order, in Safe and Full mode, and are kept in the project's `Claude/attachments`.
- **A quieter chat:** the agent answers in a few lines, with any question first. The tools it runs fold into one
  line (*▸ 4 steps*, click to open), and while it works you only see *Working…*.
- **Tidier Agent:** *Chat · Prompt library* tabs; under the chat box, one row with *+ New conversation*, *Open in Claude
  app* and *↻ Reconnect AE*, plus *Open old conversation* to go back to an earlier chat of the project. Connecting lives only in the Project tab (no Setup button in the Agent).
- **Claude reads your request first:** describe the video in your own words and the Agent (or Claude Code) calls
  `read_brief`: it asks only what is missing, proposes two or three different routes and builds the one you pick. Each
  project remembers what it already made, so the next brief offers something else.
- **Claude knows Motion DNA in any folder:** setup now installs the `motion-dna` and `video-templates` skills for Claude
  Code. After updating, restart After Effects **and** Claude Code. Update won't run on an older version? Ask Claude:
  *"Update Motion DNA from the repo. Keep my local changes."*
- **Characters, documented:** our robot, **The Agent**, lives in one file (traits, palette, rig, 13 emotions, poses,
  acts); its pixel version and its character sheet are drawn from it, so it never drifts. It stars in a 25 s update
  promo (`t15`), finished in After Effects with a CC0 music bed and sound effects.
- **Every video template, reworked:** a strict designer QA pass on all 15 templates (two redesigned: the infinite zoom
  and the shader hero), and new animated WebP previews made from the full renders.
- **Project comes first:** a new first tab, left of Behaviors. Step 1 connects Claude and your apps (Figma, Krea, Flora,
  Codex, Update); step 2 sets up the project folder. Then you move left to right: Behaviors, Curves, Brands, Agent.
- **Mark AI video in Figma:** name a layer `AI · …` in Figma (any text after it is a hint for the prompt) and, when
  the Agent brings the frame into After Effects, that layer arrives as a placeholder marked for AI video, with the
  Flora label colour. The mark lives in the layer, so it travels with the project. Try *Figma → AE, mark AI* in the
  chat. For now the marks only record which layers become AI video; nothing is sent to Flora from them yet.
- **See what Flora and Krea make, in the chat:** every image or clip a generation returns shows up as a card with the
  outputs side by side (click to open full size), like Flora's widget in the Claude app. Motion DNA's own check frames
  show the same way.
- **The chat lives with the project:** each project (or brand) shows its own conversation, and keeps it in its folder:
  `Claude/agent-chat.md` (readable, with links to every output) and `Claude/sessions/` (the full transcripts).
- **When After Effects stops answering:** type `reconnect` in the chat, press *↻ Reconnect AE* under the chat box or
  click the MCP dot. The bridge also restarts by itself when you use the panel, and an open dialog no longer makes
  After Effects repeat "Cannot run a script while a modal dialog is waiting".
- **Techniques shown with the teaser's characters:** every technique's picture and example order now come from the
  Motion DNA teaser (Dana, Rex, the robot, the car), and the Styles tab lists the styles again.
- **Videos made as code (research):** 12 templates on the Motion DNA tokens, inspired by the Opus 5.5 code-video
  prompts, rendered frame by frame to MP4/MOV or rebuilt in AE, used by Claude through the `video-templates` skill
  ([see them](#videos-made-as-code-research)). The plugin itself is unchanged.
- **The kit: 159 pieces, all on the token curves** ([see them](#the-kit-everything-claude-can-build-by-category), every
  one with a preview in [docs/CATALOG.md](docs/CATALOG.md)): 46 transitions (34 from solids and masks, 12 clip to clip),
  27 self-sizing elements, 39 animated shapes, 10 backgrounds, 11 finishing looks, 10 text animations, 7 3D moves and
  9 behaviours. Rebuilt by behavior from what Animation Composer ships, compared side by side and kept only when they
  looked as good or better ([the map](docs/animation-composer-map.md)).
- **Organic motion:** a plexus `network` (points joined by lines that fade with distance), breathing `blobs`, a `mesh`
  gradient and frosted `glass` backgrounds, a smoky `glass_card`, and `liquid` and `ink` transitions with living edges.
- **Behaviours:** the algorithm apart from what it draws. `bubbles`, `voronoi`, `flow`, `flock`, `spring`, `rope`,
  `grow` and the hand-drawn `line_boil`, each drawn into a shape, a background, a text matte, an element's box or a
  transition (`add_behavior`). Every one carries its review verdict: where it works, where it was dropped and why.
- **In the panel:** *Agent › Prompt library* has a **Kit** tab next to Styles and Techniques, with a preview and a ready order
  for each piece.
- **Our logo, built stroke by stroke:** the helix mark, cleaned into vectors and split into its pieces, assembles
  itself (strands, then rungs, then the arrow, with granular edges), then MOTION / DNA rise below it. The new
  *Stroke build* technique works for any filled logo; the logo manual is in Figma.
- **Keyframe tools** like Animation Composer's helpers: ease every key with a token, copy an ease, reverse, mirror an
  entrance into an exit, stagger, randomize, sequence, distribute, loop, bake, and a 9-point anchor mover (`keyframes`,
  `anchor_point`).
- **Outside resources, license checked:** 180 scripts, libraries, engines, VFX, sound effects and music tracks
  (`list_resources`); `python tools/fetch_free_assets.py` downloads the CC0 packs Claude can drop in (`add_asset`).

## Get started

**Easiest:** open Claude Code and send *"Install Motion DNA from https://github.com/aaronamortegui-glitch/Motion_library"*:
Claude installs it and tells you the two steps only you can do. Seven steps in all, with a short video:
[docs/quick-install](docs/quick-install/README.md). By hand: [docs/quick-install/MANUAL.md](docs/quick-install/MANUAL.md).

1. **Install** (Windows or macOS): double-click `INSTALL-Windows.cmd` / `INSTALL-macOS.command`, or run
   `python tools/setup.py` (or ask Claude to install Motion DNA). The panel is signed on your machine: no Adobe
   developer mode, no admin rights.
2. **Open After Effects** › **Window › Extensions › Motion DNA** (also *File › Scripts › Motion DNA*) and dock it once:
   it comes back every time. The link with Claude starts with After Effects by itself.
3. **Project › Connect** (the first tab): *Connect Claude* (sign in once); optional *Connect Figma*, *Krea* or *Flora* (press Allow) and Codex. *Update* gets new versions.
4. Once, in After Effects: *Preferences › Scripting & Expressions › Allow Scripts to Write Files and Access Network*.

Update with `python tools/setup.py --update` (never over your local changes) · remove with `--uninstall`. After an
update, restart After Effects and Claude Code.

**Update not working?** (older versions could stop on local changes) Open Claude Code in your Motion DNA folder and say:
*"Update Motion DNA from the repo. Keep my local changes (stash them, don't delete them), then tell me the version."*

**No panel needed:** setup also gives Claude Code the `motion-dna` skill in every folder, so you can ask for a video in
your own words from any Claude Code session (add `--mcp-user` so it can drive After Effects from any folder too).

<details>
<summary>Install details: signing, developer mode, the classic panel, where things live</summary>

- `setup.py` signs the panel (`panel/`, a CEP extension) on your machine with a self-signed certificate made with
  Adobe's ZXPSignCmd (downloaded once into `tools/.cache/`) and installs the signed copy, so After Effects loads it with
  no developer mode. The installed copy is a shell that loads the panel's code from your clone: after `git pull`, close
  and reopen the panel.
- It also installs *File › Scripts › Motion DNA* (opens the panel) and a silent Startup script (starts the Claude bridge
  when After Effects opens), and removes entries older versions left. Fonts (Inter Tight, Instrument Serif, OFL) and the
  local asset-pack previews come with it.
- Developers: `python tools/setup.py --dev` runs the panel straight from the clone (edits show with **F5**); that needs
  Adobe's developer mode, and setup asks before turning it on (only you can say yes).
- The previous ScriptUI panel (`tools/ss_panel.jsx`) opens instead when the HTML panel is missing.
- Brands: templates in `library/brands/` (Motion DNA, the 22 rules learned making our promo); yours in
  `library/brands.local/` or a folder you choose. Terminal: `python tools/brand.py new | note | show | export | import`.
  Schema: [`library/brands/_schema.md`](library/brands/_schema.md).
</details>

## Use it

> **Manual:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md) explains every part step by step, with tips by industry and a
> section for Claude. [docs/use-cases](docs/use-cases/README.md) has the tests behind it: each tool on a real-looking
> piece (fashion, eyewear, beauty, kitchen, cars), what broke, and how it was fixed.

### Connect Claude, Figma, Krea, Flora and Codex · Update
<img src="docs/screens/cep-connect.gif" width="300" align="right" alt="Connect Claude, Figma, Krea, Flora and Codex, and update">

*Project* (the first tab) › *Connect Claude and your apps* has one button each. **Connect Claude** opens the sign-in (your Claude account) and turns green by
itself. **Connect Figma**, **Connect Krea** and **Connect Flora** open each service's own permission page: press Allow
(the panel adds the official MCP first when it is missing). The header shows **MCP · Claude · Figma**: green is ready,
a click opens Connect. When a service asks for permission again, the same button reconnects it.
**Codex** (optional): *Sign in to Codex* (ChatGPT) and *Add Motion DNA to Codex*, so OpenAI's Codex drives After
Effects with the same tools. **Update** checks GitHub for a new version and runs `python tools/setup.py --update` in a
window (never over your local changes); then *Reload panel*.

**What the Agent does with them** (Full mode). When an order needs footage, stills, textures or audio that the
library and `list_assets` do not have, the Agent lists the assets the video needs (what, the comp's size and fps,
seconds, the references that keep characters and style consistent), quotes the cost (a free preflight when the
generator has one) and **waits for your yes**. Then it generates with Krea or Flora, brings each result into After
Effects with `import_media` (saved in a `generated` folder next to the project), places it and checks it with
`render_frame`. Figma works the same way in both directions: frames and layers come in through the Figma tools, and
the Agent can build in Figma from what is in the comp. Layers you name `AI · …` in Figma arrive marked as placeholders
for AI video (`flora_mark`): the Agent animates everything else and tells you which layers it marked. Account actions stay yours: the Agent can never create or revoke
API tokens, start trials, train LoRAs, share projects or delete anything in Krea or Flora. Safe mode uses only the
Motion DNA tools.

<br clear="right">

### Animate the selected layers: create, or modify what is there
<img src="docs/screens/cep-create-modify.gif" width="300" align="right" alt="Create, Modify or Replace">

**Behaviors**: choose a type (Moves, Classics, Text, Loops, Transitions, Recipes, Favorites), hover a preset to see it
move, tune *Duration · Intensity · Direction · Easing* and press the button, which says what it will do:
- **Create** when the layers have no keyframes;
- **Modify** when they already move: your keyframes and values stay, they get the preset's timing and curve;
- **Replace** to swap their animation for the preset on the channels it uses (a rotation it does not touch stays);
- **Transition** with two layers selected in *Transitions*: the first leaves as the second arrives.

**Remove** cleans off what Motion DNA added. With *Marker timing*, drag the `SS in` / `SS out` markers to retime.

<br clear="right">

### Shape the curve
<img src="docs/screens/cep-curves.gif" width="300" align="right" alt="The curve editor">

**Curves**: the editor starts on the S curve `(1, 0, 0, 1)`. Drag the handles, type `x1, y1, x2, y2`, or pick a
library curve (the active brand's own curves come first). **Apply to keyframes** eases the selected keyframes; with none
selected, every keyframe of the selected layers. Values never change, only speed. **Read keys** loads a curve from your animation, **Save curve** adds yours to the library
or to the brand.

<br clear="right">

### Styles, techniques and the kit, ready to ask for
<img src="docs/screens/cep-library.gif" width="300" align="right" alt="The Agent library">

*Agent › Prompt library* shows the **Styles** (a whole comp, role by role), the **Techniques** (tracked labels, text behind
people, roto, speed ramps, HUD, stroke build…) and the **Kit** (transitions, elements, shapes, backgrounds, looks, text,
moves and behaviours) with a preview, what each one does and a ready order: **Use in chat** sends it to the
agent, **Copy order** takes it to Claude Code. Layers that already move keep their animation.

<br clear="right">

### A brand learns from every review
<img src="docs/screens/cep-brand-learns.gif" width="300" align="right" alt="A review note becomes a brand rule">

Tell the agent what to fix ("the car bounces, make it glide"): it fixes it and proposes the note as a **rule**. One
click keeps it in the **brand** or the **general** rules. *Brands › Rules* lists them
to add, edit or remove. From then on every order for that brand starts from them, in the panel and in Claude Code.

<br clear="right">

### Share a brand, and know where it lives
<img src="docs/screens/cep-brand-share.gif" width="300" align="right" alt="Where the brand lives and how to share it">

*Brands › brand › Overview* says **where it lives** (its folder, with *Open folder*). **Download to share** writes one
file (`<brand>.motiondna-brand.json`); the other person presses **Import brand file**, and if they already have the
brand, new, edited and removed rules merge into theirs and show as *new*. Client brands never go in this repo (only
templates do); conversations stay on each computer.

<br clear="right">

### One conversation per brand and per video
<img src="docs/screens/cep-workspace.gif" width="300" align="right" alt="Brand conversation and projects">

A brand has its own folder and its own Claude conversation for everything about it (*Brands › Claude › Start in Claude
app* puts it in the Claude app's sidebar). Each video is a **project** inside the brand folder (the *Project* tab, first in the bar:
brief, references, footage, audio, AE, renders, exports), with its own conversations. In the Agent chat, *Open old
conversation* goes back to an earlier one and *Open in Claude app* continues the current one there; the panel warns if
it is open somewhere else.

**Where the chat is saved.** With a project open, the Agent's chat is written into the project folder as you work:
`Claude/agent-chat.md` (each order, the replies, and links to every Flora or Krea output), `Claude/sessions/<id>.jsonl`
(Claude Code's full transcript of each conversation) and `Claude/usage.csv` (time and cost of each order). The panel
finds the project from where the `.aep` is saved, so keep *Save the open AE project in it* ticked when you create it and
always save the `.aep` inside the project folder. Each project shows its own chat; with no project or brand open the
chat stays in the panel only.

<br clear="right">

### Previews of what Flora and Krea make
In the Agent chat, every result from Flora or Krea that carries images or clips becomes a card: the service, the step,
the number of outputs and the outputs side by side (*Output 1, Output 2…*). Click an image to open it full size; click a
clip to play it, double-click to open it. The card fits the panel's width (four in a row, a 2 × 2 grid, or two columns
in a narrow dock). A clip After Effects' browser cannot play shows as *Video · open*.

### When After Effects stops answering
The agent drives After Effects through a small bridge that checks for its requests every second. If a step hangs on
*Working…*: type `reconnect` in the chat (handled by the panel, not by Claude), press **↻ Reconnect AE** in the row
under the chat box, or click the **MCP** dot. Requests that waited too long are answered as skipped, so send that order
again. When the bridge goes quiet (a dialog was open, for example) the panel restarts it the next time you click or
type in the panel, or while an order runs; it never restarts it on a timer into a dialog that is still open.

### Show the agent an image or a video
Paste a screenshot into the chat box (Ctrl+V), drop image or video files on the chat, or press **+ Image / video** next to *With:*.
They wait in a tray above the box (✕ removes one, up to 8) and go to Claude with your order, so it sees them in Safe
and Full mode. Large images are scaled to 1568 px. With a project or brand open each image is saved in its
`Claude/attachments` folder and linked from `agent-chat.md`; click a thumbnail in the chat to open it.

A video (MP4, MOV, M4V, WebM, AVI or MKV, up to 500 MB, two per order) is saved in the same folder and shows in the
tray with its length. Claude cannot play video, so the order carries 8 frames spread across the clip, each with its
time, plus the clip's length, size, frame rate and path. Name the moment you mean ("the title lands at 4 s"): in Full
mode the agent pulls more frames around it with ffmpeg, or imports the clip into After Effects as a reference layer.
**On a Mac** the panel needs ffmpeg: install [Homebrew](https://brew.sh), run `brew install ffmpeg`, then restart
After Effects (the panel finds it in `/opt/homebrew/bin` or `/usr/local/bin`).

### Claude Code and other agents
Open the repo (or a brand or project folder) in Claude Code and approve the `motion-dna` server. Its tools:

| To… | Tools |
|---|---|
| Understand the request | `read_brief` (first, for an open request: what fits — templates, techniques, styles, characters, kit — what is missing, 2-3 routes and the few questions to ask; a precise order comes back as "direct") |
| Browse | `list_presets` · `list_packs` · `list_tags` · `suggest_mix` · `match_reference` · `list_brands` · `get_brand` · `list_assets` · `list_resources` (outside scripts, VFX, SFX and music, license checked) |
| Act in After Effects | `apply_preset` · `apply_pack` · `apply_brand` (`existing` = modify / replace) · `apply_transition` · `add_asset` · `import_media` (a file or an https URL, e.g. a Krea/Flora generation: downloaded, imported, placed) · `remove_animation` |
| Build what AC packs ship (by behavior, on our tokens) | `solid_transition` (46 named looks: solid/mask wipes, iris, fan, dots, liquid, ink, bubbles, shatter, flash, glitch, twirl, slices…) · `add_element` (29 self-sizing kinds: titles, callouts, counters, timers, social, quotes, lists, chat, rating, cinematic, glass card, collaborator cursor, selection marquee, our logo end card…) · `add_shape` (39 animated shapes, lines, impacts, fireworks, glitter…) · `move` (3D flip, hinge, orbit, fly…) · `animate_text` (per char/word/line, decode, mask, typewriter) · `add_captions` · `add_look` (backgrounds incl. plexus, blobs, mesh and frosted glass, tones, grain, letterbox, particles, long shadow, glitch) · `add_behavior` (9 behaviours by family, each drawn into shapes, backgrounds, text mattes, element boxes or transitions: bubbles, blob, voronoi, grow, flow, flock, spring, rope, and the hand-drawn `line_boil`) · `list_kit` |
| Film as data | `build_film` (one JSON per film: timing on spoken words, beats and bars; positions as fractions of each format's content zone; copy and legal by region; brand colours and fonts by role. It lints offline, then builds one editable comp per format × region from the kit; a review note is a data edit, and the next build rebuilds only the elements whose data changed, keeping layers added by hand. Schema and example: `library/films/`) |
| Deliver | `resize_comp` (social resizes 9:16 · 1:1 · 4:5 or any WxH: every keyframe kept, content reframed inside the title-safe area, then the layout QA on each) · `render_comp` · `versions` (one comp per row of data: texts, footage and colours swapped; language versions with right-to-left scripts, A/B and offer swaps; `sizes` resizes each) |
| Open-source engines ([list](docs/OPEN_SOURCE.md)) | `add_sound` (sound effects made in code from what moves on screen, by default) · `apply_spring` (react-spring and anime.js springs and eases) · `physics` (matter.js: fall, drop_in, burst, baked to keys) · `gl_transition` (74 shader transitions as luma mattes) · `add_fx` (confetti, fireworks, sparks, scribble, flowfield, gradient, helix3d, drop3d) · `record_screen` (OBS) |
| 3D | `render_3d` (Blender in the background: look-dev rig, materials, a token camera move; beauty, depth and per-object mattes with alpha, and `anchors.json`: each anchor's screen position per frame, depth, occlusion) · `import_3d` (the render into AE: 2D nulls per anchor, the matched 3D camera, mattes; `pins` puts layers on anchors, editable, hidden behind the object) · `add_model` (a GLB in AE's Advanced 3D, placed origin-true, with the same camera moves) |
| Edit keyframes | `keyframes` (reverse, mirror_out, stagger, shift, to_playhead, sequence, distribute, loop, bake, stretch, copy_to) · `anchor_point` |
| Run techniques | `screen_replace` (a live comp pinned onto a screen inside footage: corners tracked in perspective, hands kept in front, the glass on top) · `zoom_chain` (scenes that zoom into each other natively and loop) · `matte` (a cut-out on the local GPU) · `text_behind` · `audio_markers` (beats, bars, drops, hits, the hit-locked cut list 2 frames early, or the phrases of a voice-over as markers, the timing table, the music ducked under the voice) · `mix_audio` (the soundtrack from one mix.json: VO phrases, ducking, bar repeats, music stops, SFX, mastered to a LUFS target under -1 dBTP, stems in the comp) · `animate_to_audio` (a property follows the loudness, or punches on each hit or beat and settles back) |
| AI video marked in Figma | `flora_mark` (Figma layers named `AI · …` become placeholders marked for AI video; the mark lives in the layer, with the Flora label colour) · `flora_queue` (the marked layers of the comp). Nothing is sent to Flora from the marks yet |
| Credits and licenses | `credits` (the project's `credits.json`, written by every tool that brings outside material in: check the licenses against the use — NonCommercial in client work, unknown licenses, CC-BY with no author, footage in the AE project with no entry — and print the end credits; `add` for what was made elsewhere) · Freesound inside `list_assets source=freesound` / `add_asset name=freesound:<id>` (CC0 by default, key in the OS keychain: `python tools/freesound.py key`) |
| Run a whole piece | `production_status` (phase, gates with who approved and their words, the brief's numbers, the sync lock, the review round) · `production_set` · `approve_phase` (only with the user's words) · `prerender_check` (CLAUDE.md's pre-render list as one command, recorded). While a production is active, the build, mix and render tools warn when a gate was skipped or a round mixes kinds of change; nothing is blocked |
| Learn and check | `add_brand_note` (`project=`: also into the production's review round) · `ae_status` · `list_layers` · `render_frame` (`analyze`: content bounds, empty margins, black bars, coverage and elements cut by the frame edge, as numbers) · `check_layout` · `pace_check` (a render's cut rate, shot length, picture changes, dead holds, freezes, hit lock and loudness scored against 74 measured reels, `library/pace_norms.json`; `words` + `keys`: rule 16, each key word's picture leads the spoken word by 0.1-0.3 s) · `contact_sheet` (a whole animation in one labelled grid) · `compare_frame` (render vs a reference image, with a difference map) |
| Project upkeep and handoff | `project_dump` (comps, layers, effects with matchNames, keyframe counts, expressions with their errors, footage, as JSON; `compare_to` diffs two dumps) · `fonts` (missing fonts, replace one font everywhere, keyframes included, with a report) · `project_tidy` (unused and duplicate footage, empty folders: dry run first) · `list_effects` (installed effects with matchNames, or `.ffx` presets on disk) · `apply_ffx` · `essential_graphics` (add properties to the Essential Graphics panel, export a MOGRT for Premiere) · `job_result` (an answer that came back after its timeout) |

`resize_comp` on a Motion DNA comp: the 16:9 source and the 9:16, 1:1 and 4:5 it made in one call, every keyframe kept
(rendered with `render_comp`, put side by side with `tools/resize_demo_sheet.py`):

![resize_comp: one comp, every feed](docs/examples/resize_comp.gif)

`versions` on the same kind of comp: one call made the English, Spanish and Arabic versions (Arabic set right to left in
an Arabic font), every keyframe kept; `animate_to_audio` drove three shapes from a music bed (loudness, beats, hits):

![versions: one comp, every language](docs/examples/versions.gif)
![animate_to_audio: keys from the sound](docs/examples/animate_to_audio.gif)

The order of work and recipes that worked: [User guide › For Claude](docs/USER_GUIDE.md#for-claude). Without MCP, any
LLM reads `library/INDEX.txt` and runs `.jsx` jobs with `bash tools/bridge.sh`.

**Background resources for Claude** (not in the panel):
- `library/resources.json` catalogs 180 outside scripts, expression libraries, VFX, sound effects and music. Each entry has its license checked, whether it needs credit, and whether it can live in the repo.
- `python tools/fetch_free_assets.py` downloads the free CC0 packs (fire, smoke and explosion sequences, particles, SFX, jingles, music tracks) into `assets.free/`.
- `tools/freesound.py` searches Freesound (CC0, or CC-BY with its credit; never NonCommercial), previews and downloads into the project; `python tools/freesound.py key` stores the owner's API key in the OS keychain. Without a key everything falls back to the local packs.
- `tools/credits.py` keeps `credits.json` next to each project: `check` (licenses against the use, exit 1 on a conflict), `text` (end credits, Title · Author · Source · License), `add`, `list`.
- `vendor/` holds small open-source code (json2, eKeys, aefunctions) with its licenses.
- Behavior maps: [Animation Composer](docs/animation-composer-map.md) and [paid AE tools vs open source](docs/ae-tools-map.md).

## Tested on real work

Every tool, technique and style was run on a small, realistic piece from five industries, with fictional brands. Each case says which part of
Motion DNA it tests, shows the result, and leaves a tip. What broke and how it was fixed:
[docs/use-cases](docs/use-cases/README.md). The manual built from it: [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

| Case | Tests | Result | Tip |
|---|---|---|---|
| **UC01** · Fashion | Behaviors › Moves · Create | <img src="docs/use-cases/img/uc01.jpg" width="360" alt="UC01"> | Select the layers in reading order: the stagger follows it. |
| **UC02** · Eyewear | Behaviors › Modify / Replace | <img src="docs/use-cases/img/uc02.jpg" width="360" alt="UC02"> | A client file that already moves: Modify keeps its poses. |
| **UC03** · Beauty | Behaviors › Text | <img src="docs/use-cases/img/uc03.jpg" width="360" alt="UC03"> | Put text where the texture is calm, or on a card. |
| **UC04** · Kitchen | Behaviors › Loops and Transitions | <img src="docs/use-cases/img/uc04.jpg" width="360" alt="UC04"> | Select both layers and press Transition: the cut is one move. |
| **UC05** · Cars | Curves | <img src="docs/use-cases/img/uc05.jpg" width="360" alt="UC05"> | "Smoother, more premium" = same keys, S curve or Coast. |
| **UC06** · Beauty | Brands | <img src="docs/use-cases/img/uc06.jpg" width="360" alt="UC06"> | Write rules anyone could follow; share the brand as one file. |
| **UC06b** · Beauty | Agent › Chat: a review note becomes a rule | <img src="docs/use-cases/img/uc06b.jpg" width="360" alt="UC06b"> | Keep each rule where it belongs: brand, project or general. |
| **UC07** · Fashion | Agent › Prompt library › Styles | <img src="docs/use-cases/img/uc07.jpg" width="360" alt="UC07"> | No layers selected means the whole comp. |
| **UC08** · Fashion | Agent › Prompt library › Techniques (text behind) | <img src="docs/use-cases/img/uc08.jpg" width="360" alt="UC08"> | Cut-outs with `matte` / `text_behind`; watch the contrast. |
| **UC09** · Cars | Agent (Full): Figma → After Effects, brand timing | <img src="docs/use-cases/img/uc09.jpg" width="360" alt="UC09"> | Put numbers in the brand's timing: `apply_brand` follows them. |
| **UC10** · All | Project | <img src="docs/use-cases/img/uc10.jpg" width="360" alt="UC10"> | Keep the `.aep` in the project's `06_AE_Files`. |
| **UC11** · All | Claude Code (MCP: every tool, 27/27) + layout QA | <img src="docs/use-cases/img/uc11.jpg" width="360" alt="UC11"> | Before calling it done: `render_frame`, then `check_layout`. |
| **UC12** · Cars | Technique: tracked labels + HUD | <img src="docs/use-cases/img/uc12.jpg" width="360" alt="UC12"> | On a moving shot, point callouts inward and give them a card on light plates. |
| **UC13** · Cars | Technique: speed ramp | <img src="docs/use-cases/img/uc13.jpg" width="360" alt="UC13"> | Give the ramp a plate 2.5× longer than the rushed part. |
| **UC14** · Eyewear | All 9 styles on one layout | <img src="docs/use-cases/img/uc14.jpg" width="360" alt="UC14"> | Parent a button's label to the button: styles move them together. |
| **UC15** · Fashion | Techniques: text behind (video), contour, roto breakdown | <img src="docs/use-cases/img/uc15.jpg" width="360" alt="UC15"> | `matte` the plate, then `behind` + `contour` in one scene spec. |
| **UC16** · Fashion | Technique: freeze frame + kinetic type | <img src="docs/use-cases/img/uc16.jpg" width="360" alt="UC16"> | Split the title around the person, in the empty space. |
| **UC17** · Kitchen | Technique: shape wipe | <img src="docs/use-cases/img/uc17.jpg" width="360" alt="UC17"> | A title that would touch the product breaks into two lines and two sizes. |
| **UC18** · Beauty | Technique: marker timing | <img src="docs/use-cases/img/uc18.jpg" width="360" alt="UC18"> | Drag `SS in` to retime without touching a key. |
| **UC19** · Cars | Technique: cut on the voice | <img src="docs/use-cases/img/uc19.jpg" width="360" alt="UC19"> | Cut two frames before each phrase; check brand names in the transcript. |
| **UC20** · Eyewear | Brands: a style that learns (v1 → v3) | <img src="docs/use-cases/img/uc20.jpg" width="360" alt="UC20"> | Each review note becomes a rule; numbers go in the brand's timing. |

## The library

| Moves | Classics | Text | Loops | Recipes | Styles | Techniques | Curves | Kit |
|---|---|---|---|---|---|---|---|---|
| 32 | 17 | 11 | 11 | 9 | 9 | 12 | 14 + 6 durations | 159 |

![Every preset with its energy range and tones](docs/examples/library-mosaic.gif)

<img src="docs/screens/library-guide.gif" width="340" align="right" alt="The library guide: cover, index, an interlude and the moves">

**The library guide, `library/guide.html`:** the whole library in the deck's language: a cover, a numbered index, and
per category an interlude that the section covers, with every move, text, curve, style, technique and kit piece
playing its own preview and the order to copy for the agent. Open it from your clone in any browser; `setup.py` builds
it at install (`python tools/build_library_guide.py` rebuilds it). To send it to someone without the repo, run
`python tools/pack_library_guide.py --single`: one HTML with every preview inside (`guide.html` alone opens empty;
without `--single` it makes a zip).

Full catalog with live thumbnails, kit included: **[docs/CATALOG.md](docs/CATALOG.md)** · filterable: `library/index.html` · for LLMs:
`library/INDEX.txt` · tags: `library/tags.json`. All timing comes from the motion tokens: presets ask for `Arrive` +
`Land`, never a raw speed, so the whole library retunes in one place.

### What runs underneath, and what you can ask for

You don't need to know any of these names. Describe the video in your own words, in the panel's Agent or in Claude
Code, and Claude reads it first (`read_brief`): it asks only what is missing (what it is for, what you already have,
length, feel), proposes two or three different routes, and builds the one you choose. Each project remembers what it
already made, so the next brief offers something else: Motion DNA is a Swiss army knife, not one template.

| Underneath | How many | Ask for it like… |
|---|---|---|
| Presets (moves, classics, text, loops) | 71 + 9 recipes | *"animate the title with Land"*, *"something calm for these layers"* |
| Kit pieces (elements, shapes, looks, backgrounds, text engine, 3D moves, behaviours) | 113 in 48 families | *"add a lower third and a counter"*, *"a liquid background"* |
| Transitions | 46 | *"a playful transition between these two shots"* |
| Techniques (tracked labels, text behind people, speed ramps, cut on the voice…) | 12 | *"put labels that follow the shoe"*, *"text behind the person"* |
| Styles (one look for a whole comp) | 9 | *"make the whole comp feel premium"* |
| Curves and durations (the motion tokens) | 14 + 6 | *"slower and softer"*, *"more snap"* |
| Video templates made as code (research) | 15 | *"a 15 s launch film for our app"*, *"a data story with these numbers"* |
| Characters | 1 (The Agent, our robot) | *"a short with our robot reading the order"* |
| Outside resources (scripts, engines, VFX, SFX, music; licenses checked) | 180 | *"find a whoosh for this cut"* |
| Sound effects made in code (`add_sound`, on by default) | 12 sounds + 3 beds | *"give it sound"*, or nothing: it comes with every finished piece |
| Springs and named eases (react-spring, anime.js) | 16 | *"make it wobble"*, *"a real spring"* |
| Shader transitions (gl-transitions) | 73 | *"a heart wipe between these clips"* |
| Web FX (confetti, fireworks, sparks, annotations, generative backgrounds, 3D) | 8 | *"confetti when the logo lands"*, *"circle the price"* |
| Physics (2D baked to keys; 3D shapes) | 3 + 1 | *"let the icons fall and pile up"* |
| Request routes (`library/intake.json`) | 54 | *"I want a video for…"*: Claude asks, proposes, then builds |

**Characters** are documented like everything else: one file per character (`library/characters/<slug>/character.json`)
with the traits that never change (pasted word for word into every brief), what it never does, its palette, its
references, a pixel rig, emotions, poses and acts. Its character sheet and its videos are drawn from that same file, so
it stays on model. New characters, styles, techniques and templates join `library/intake.json` so Claude can propose
them (CONTRIBUTING §11).

### The kit: everything Claude can build, by category

Besides presets, styles and techniques, Claude builds these pieces on the open comp through the MCP server. They are
semi-finished like Animation Composer's: they size themselves to the text, take brand colours and fonts, and every
movement uses the token curves (acceleration and deceleration, overshoot when the energy asks for it). They come in
48 families (`library/kit_groups.json`): the panel (*Agent › Prompt library › Kit*, with a ready order), `docs/CATALOG.md` and
`library/index.html` show one card per family with its variants as chips, and you ask for any variant by name in the chat. The full list with energy and tones is `library/kit.json`
(`list_kit`); transition looks are in `library/transitions.json`.

| Category | Ask for… | Tool |
|---|---|---|
| **Solid transitions** (36 looks; colour layers and masks, one controller) | `Clean Wipe`, `Diagonal Wipe`, `Vertical Drop`, `Color Stack`, `Stack Rise`, `Slanted Bars`, `Bar Cascade`, `Venetian Blinds`, `Shutter`, `Center Split`, `Horizon Split`, `Zipper`, `Comb`, `Iris Pop`, `Ring Burst`, `Diamond Reveal`, `Pixel Grid`, `Grid Scatter`, `Grid Bloom`, `Soft Wipe`, `Corner Burst`, `Rainbow Rise`, `Dot Matrix`, `Fan Sweep`, `Corner Fan`, `Gradient Wipe`, `Liquid Wipe`, `Liquid Rise`, `Ink Drop`, `Ink Corner`, `Bubble Wipe`, `Bubble Rise`, `Shatter`, `Shard Sweep`, `Shape Portal` (the next scene grows inside any shape or logo outline), `Torn Paper` (a ragged sheet on twos) | `solid_transition` |
| **Clip transitions** (12; shot to shot) | `Zoom Through`, `Spin Through`, `Stretch Slide`, `Whip Slide`, `Vertical Whip`, `Flash Cut`, `Dip to Black`, `Camera Shake`, `Twirl Zoom`, `Slice Cut`, `Glitch Cut`, `Camera Roll` | `solid_transition` |
| **Elements** (self-sizing graphics) | `label`, `lower_third`, `title`, `underline`, `highlight`, `callout`, `counter`, `timer`, `price_tag`, `handle`, `bubble`, `sticker`, `quote`, `list`, `progress`, `button`, `cursor`, `selection`, `kinetic`, `tiles`, `text_box`, `media`, `scale_title`, `cinematic`, `chat`, `rating`, `ring`, `glass_card`, `end_card` (our logo close); edit devices fed with the cuts of `audio_markers`: `swap_fields` (hold-and-swap), `sentence_cards` (one word per shot), `logo_grid` (construction grid), `oversize`, `word_cuts`, `bento`, `masonry`, `count_drop` | `add_element` |
| **Social cut** | `social_box`: a finished film boxed into 9:16 / 4:5 / 1:1 with karaoke captions, chapters, a progress bar and the safe zones | `resize_comp(mode="boxed")` |
| **Shapes** (draw on, hold, leave) | `circle`, `ring`, `square`, `frame`, `triangle`, `diamond`, `pentagon`, `hexagon`, `star`, `sparkle`, `badge`, `heart`, `shield`, `cross`, `plus`, `check`, `line`, `wave`, `zigzag`, `arrow`, `curved_arrow`, `chevrons`, `brackets`, `spiral`, `infinity`, `brush`, `speed_lines`, `burst`, `impact`, `rings`, `loader`, `dots`, `pops`, `shape_row`, `fireworks`, `glitter`, `swoosh`, `confetti`, `blob` | `add_shape` |
| **Backgrounds** (looping, brand colours) | `stripes`, `dots`, `grid`, `gradient`, `liquid`, `topo`, `network`, `blobs`, `mesh`, `glass`, `repeat` (a product or word tiled on a diagonal) | `add_look` |
| **Behaviours** (the algorithm apart from what it draws; by family) | **fill** `bubbles` (metaballs that merge), `blob`, `voronoi` (cells, shards), `grow` (vines) · **swarm** `flow` (noise flow field), `flock` · **physics** `spring` (jelly box), `rope` (verlet) · **modifier** `line_boil` (hand-drawn tremble on 3s, any layer; the Collage style applies it). Targets: `shape`, `background`, `text` / `mask`, `box` (an element's box), `transition`, `layer` | `add_behavior` |
| **Looks** (finishing layers) | `tritone`, `duotone`, `vignette`, `grain`, `scanlines`, `letterbox`, `dust`, `embers`, `snow`, `long_shadow`, `glitch` | `add_look` |
| **Text engine** (per char, word or line) | `Chars Pop Rise`, `Words Decode`, `Lines Mask Rise`, `Chars 3D Flip`, `Chars Wiggly Scale`, `Words Tracking Blur`, `Chars Skew Slide`, `Words Colour Pop`, `Typewriter Cursor`, `Font Swap`, `Captions`; channels fade, rise, drop, slide, scale, rotate, 3D, skew, tracking, blur, decode, colour | `animate_text`, `add_captions` |
| **Moves** (2D/3D entrances and exits) | `flip`, `hinge`, `orbit`, `fly`, `tumble`, `grow_edge`, `squash` | `move` |
| **Infinite zoom** (scenes that zoom into each other and loop) | `Infinite zoom chain` | `zoom_chain` |
| **Shader transitions** (12 here, 73 with `gl_transition`; gl-transitions shaders as luma mattes, clip to clip) | `HeartWipe`, `StarWipe`, `FlowerWipe`, `Pinwheel`, `ClockWipe`, `PolkaDotsCurtain`, `Crosshatch`, `WindowBlinds`, `RadialWipe`, `PerlinDissolve`, `DoomMelt`, `UndulatingBurnOut` | `gl_transition` |
| **Springs and eases** (react-spring 10, anime.js 4; beyond the tokens' ~8 % overshoot) | `react-spring default`, `react-spring gentle`, `react-spring wobbly`, `react-spring stiff`, `react-spring slow`, `react-spring molasses`, `anime spring default`, `anime spring bounce 0 · 500 ms`, `anime spring bounce 0.25 · 600 ms`, `anime spring bounce 0.5 · 628 ms`, `anime spring bounce 0.7 · 800 ms`, `anime outBack`, `anime outElastic`, `anime outBounce`, `anime outExpo`, `anime inOutCirc` | `apply_spring` |
| **Physics** (matter.js, baked to keys) | `fall`, `drop in`, `burst` | `physics` |
| **Web FX** (rendered with alpha from open-source libraries; [list](docs/OPEN_SOURCE.md)) | `confetti cannons`, `particle fireworks`, `sparks`, `scribble`, `flow field`, `living gradient`, `helix 3d`, `drop 3d` | `add_fx` |
| **Keyframe tools** | `ease`, `copy_ease`, `reverse`, `mirror_out`, `stagger`, `randomize`, `shift`, `to_playhead`, `sequence`, `distribute`, `loop`, `copy_to`, `bake`, `stretch`, anchor point (9 positions) | `keyframes`, `anchor_point` |
| **Resources** (outside, licensed) | CC0 SFX, music, VFX sequences, textures, open-source scripts | `list_resources`, `add_asset` |

**Our logo** (the helix mark and its MOTION / DNA lockups) lives in `assets/brand/` and in the Figma file [Motion DNA — Logo & Library](https://www.figma.com/design/oFm28esz50v8d5Cxn54ytA), with its manual (lockups, colours, clear space, misuse, how it moves) and the library overview. Every Motion DNA demo closes on it: `add_element(kind="end_card")` builds the mark piece by piece (the *Stroke build* technique), then MOTION / DNA rise under it.

Example: *"Open on a `mesh` background, a `glass_card` with the title, `Ink Drop` into the plexus (`network`) scene, and
finish with `grain`."*

**Transitions** (`solid_transition`): colour layers and masks over a cut, one controller (Progress, Direction, Stagger,
Ease In / Out, Color 1–3; one colour gives tonal shades), or clip to clip.

![Every transition look](docs/examples/kit_transitions.jpg)

**Elements** (`add_element`): they measure their text and grow with it; Reveal, Padding, Radius, Gap and colours live on
one controller.

![Every element](docs/examples/kit_elements.jpg)

**Shapes** (`add_shape`): primitives, lines that draw on and travel off, and families (impacts, pops, fireworks,
glitter, swooshes, confetti, rings).

![Every shape](docs/examples/kit_shapes.jpg)

**Backgrounds and looks** (`add_look`): looping procedural backgrounds in brand colours, and finishing layers.

![Backgrounds and looks](docs/examples/kit_backgrounds_looks.jpg)

**Text, moves and behaviours** (`animate_text`, `add_captions`, `move`, `add_behavior`).

![Text animations, moves and behaviours](docs/examples/kit_text_moves_behaviours.jpg)

**The logo close** (`add_element(kind="end_card")`, technique *Stroke build*): each piece of the mark is drawn by its own
stroke under its own outline, the edges dissolve into grain and settle, the arrow lands, and MOTION / DNA rise below.
Only for Motion DNA's own videos.

![The Motion DNA logo building itself](docs/examples/logo_end_card.jpg)

### Built on research: the Motion Style Map, by Gian Orsi

![Motion Style Map: reference films placed by measured energy and scored tone](docs/screens/style-map.png)

Gian measured **20 reference films** (brand films, launches, explainers, reels) frame by frame and by ear: cuts, share of
time in motion, speed, colour, fitted Bézier curves for every move, and the music (BPM, pulse clarity, cuts on the beat
vs chance, shot length in beats). Each film sits on a map of **measured energy × scored tone**, and every film is broken
into **209 behaviors** named in Motion DNA's own terms (146 map to a preset, 47 are camera, edit or acting craft, 16 were
open gaps). What the library was missing became new pieces:

- **Curves:** `Coast`, `Nudge`, `Wind-up`, `Snap`.
- **Presets measured on real work:** Coast Rise, Wind-up Slide, Nudge Grow, Snap Scale, Iris Reveal, Wordmark Reveal,
  Push Through, Color Wipe, Chars Blur, Boil, On Twos.
- **Styles:** *Editorial*, *Storybook*, *Collage*.
- **How music shapes the edit:** shot length in beats separates styles better than BPM; key moments (logo, reveal) land on
  musical events; the logo pattern "mark first, wordmark slides out from behind it".

Explore it: [the map](research/style_map/style_map.html) · [taxonomy](research/style_map/taxonomy.md) ·
[behaviors and mapping](research/ontology/) · [family syntheses, music & edit, cross-family patterns](research/styles/) ·
pipeline in `tools/style_research/`.

## How it works

| | What it is | Where |
|---|---|---|
| **Research** | 20 reference films measured frame by frame (Motion Style Map, by Gian Orsi) and brand analyses | `research/`, `library/references/` |
| **Library** | 80 moves, 14 curves, 9 styles, 12 techniques and the kit (46 transitions, 27 elements, 39 shapes, 10 backgrounds, 11 looks, 10 text animations, 7 moves, 9 behaviours), tagged by role, energy 1–5 and tone | `library/`, `tokens/`, `tools/ss_presets.jsx` |
| **Brands** | Rules, curves and timing learned in every review; on your computer, shared as a file | `library/brands.local/` or your folder |
| **Who drives it** | A designer in the panel, or Claude through the MCP server `motion-dna` | `panel/`, `tools/mcp/` |
| **Output** | Native After Effects keyframes, checked by the layout QA and the tests | `tools/check_layout.jsx`, `tools/test_all.py` |

It is a loop: whatever a reference needs and the library lacks becomes a new move, curve or style (CONTRIBUTING §8),
and every review note becomes a brand rule.

## Made with it

**Claude alone vs Claude + Motion DNA** (24 s): the same six deck slides animated twice. Alone, an LLM keys everything
linearly, fades it all in at once, holds still and cuts. With Motion DNA every slide enters on token curves, stays alive
(a slow camera push, floating heroes) and leaves before the cut, with staggered pieces, kit elements and a different kit
transition per cut. [`docs/examples/claude-vs-motion-dna.mp4`](docs/examples/claude-vs-motion-dna.mp4) ·
[step by step](docs/case-studies/claude-vs-motion-dna.md).

| Title | Numbers | Timeline |
|---|---|---|
| ![Title slide, alone vs with Motion DNA](docs/examples/claude-vs-motion-dna-1.gif) | ![Numbers slide](docs/examples/claude-vs-motion-dna-2.gif) | ![Timeline slide](docs/examples/claude-vs-motion-dna-3.gif) |

**The Motion DNA teaser** (102 s): a 1985 TV ad for the plugin, made with it. AI plates and voices, the Figma storyboard
rebuilt in After Effects as live layers, UI scenes where the cursor really drives the panel, word-timed supers, tracked
labels and a car spot the "agent" builds on screen; checked by `tools/qa_hidden.jsx` before every render.
[`docs/examples/motion-dna-teaser.mp4`](docs/examples/motion-dna-teaser.mp4) ·
[step by step](docs/case-studies/motion-dna-teaser.md).

| The curve follows the cursor | "Just ask" | The spot the agent built |
|---|---|---|
| ![Curve drag](docs/examples/teaser-curve.gif) | ![Just ask](docs/examples/teaser-just-ask.gif) | ![The spot](docs/examples/teaser-spot.gif) |

Renders from the test suite (`python tools/test_all.py`): the same layout in every style, moves mixed by tags, and one
move through the panel's controls.

| Tested: styles on one layout | Mix by tags | One move, the panel's controls |
|---|---|---|
| ![Styles](docs/examples/test-styles.gif) | ![Mix](docs/examples/test-mix.gif) | ![Controls](docs/examples/test-controls.gif) |

<details>
<summary>Earlier technique tests: The 1974 Cypher, The 1974 Boardroom and the first experiments</summary>

**The 1974 Cypher** (32 s, speed-ramp test): orbital moves speed-ramped on the beat with the `Ramp` curve, tracked labels
on every detail, and a likeness QA. [`docs/examples/cypher_1974.mp4`](docs/examples/cypher_1974.mp4) ·
[step by step](docs/case-studies/the-1974-cypher.md).

| Ramp on the sneakers | Wide orbit + title | Tracked details |
|---|---|---|
| ![Sneakers](docs/examples/cypher-sneakers.gif) | ![Wide](docs/examples/cypher-wide.gif) | ![Details](docs/examples/cypher-details.gif) |

**The 1974 Boardroom** (45 s): consistent AI shots, OpenCV tracking, AI roto, organic contours, face scans, titles behind
the people, a holographic HUD, freeze frames with kinetic type, a 70s announcer VO and a roto breakdown.
[`docs/examples/whisky_1974_boardroom.mp4`](docs/examples/whisky_1974_boardroom.mp4) ·
[step by step](docs/case-studies/the-1974-boardroom.md).

| "Zero keyframes." | "Tracked." | "Rotoscoped." |
|---|---|---|
| ![Zero keyframes](docs/examples/reel-freeze-keyframes.gif) | ![Tracked](docs/examples/reel-freeze-tracked.gif) | ![Rotoscoped](docs/examples/reel-freeze-rotoscoped.gif) |

| A Figma slide, animated | A draw-on intro | Text tracking on video | HUD on tracked points |
|---|---|---|---|
| ![Figma slide](docs/examples/use-figma-slide.gif) | ![Draw-on](docs/examples/use-icon-intro.gif) | ![Text tracking](docs/examples/text-tracking.gif) | ![HUD](docs/examples/hud-test.gif) |

People in these earlier showcases are the project collaborators (Aaron Amortegui and Gian Orsi), who agreed to be test
subjects; every clip went through the face refinement pass. Prices, bottlings and roles are fictional.
</details>

## Videos made as code (research)

Not part of the plugin yet, and the panel and the MCP are untouched: it lives in
[`research/video_prompts/`](research/video_prompts/REPORT.md) and Claude uses it through the project skill
[`video-templates`](.claude/skills/video-templates/SKILL.md), so anyone who clones the repo can ask for it.

The idea comes from the videos people make by asking Claude to **write the animation as code** (HTML, canvas, SVG,
WebGL) instead of keying it in After Effects ([awesome-opus5-5-videos](https://github.com/yihui-dev/awesome-opus5-5-videos),
703 prompts). We indexed them by use, output route, tech and quality, kept the **archetypes** and rewrote each one as
our own template on the Motion DNA tokens (colours, Inter Tight and Instrument Serif, the 14 curves): the source prompts
stay behavioral references and are never copied into the repo.

**How it works.** A template is a page whose `render(t)` draws the frame at time *t* and depends on nothing else, so
`html_to_mp4.py` screenshots it frame by frame into the same video on any machine: an H.264 MP4, or a ProRes 4444 MOV
with transparency for overlays and transitions. Each template card in `templates/catalog.json` has its uses, energy,
tones, the content you change (`vars`) and our own brief for making a new version.

| Route | When | What you get |
|---|---|---|
| **A · render as an asset** | 3D, shaders, particles, long camera moves, alpha overlays | An MP4/MOV dropped into AE (`ae/import_render.jsx`) |
| **B · native in AE** | Type and a few shapes that must stay editable | Text and shape layers on the text engine and token curves (`ae/route_b.jsx`) |
| **C · hybrid** | Explainers, launch films, data stories | The plate rendered without text (`--notext`), the copy live in AE with Motion DNA presets |

| Showreel on the beat | SaaS launch film | One shape becomes the UI |
|---|---|---|
| ![Showreel](research/video_prompts/previews/t01_showreel.webp) | ![Launch film](research/video_prompts/previews/t02_saas_launch.webp) | ![UI morph](research/video_prompts/previews/t03_morph_ui.webp) |
| **Storybook explainer** | **Timeline** | **Data story** |
| ![Explainer](research/video_prompts/previews/t06_storybook_explainer.webp) | ![Timeline](research/video_prompts/previews/t07_timeline.webp) | ![Data story](research/video_prompts/previews/t08_data_story.webp) |
| **Particle world** | **Shader hero** | **Infinite zoom** |
| ![Particle world](research/video_prompts/previews/t09_particle_world.webp) | ![Shader hero](research/video_prompts/previews/t10_shader_hero.webp) | ![Infinite zoom](research/video_prompts/previews/t04_infinite_zoom.webp) |
| **Kinetic type (alpha)** | **Logo reveal (alpha)** | **The Agent explains (promo)** |
| ![Kinetic type](research/video_prompts/previews/t05_kinetic_type.webp) | ![Logo reveal](research/video_prompts/previews/t12_logo_reveal.webp) | ![The Agent explains](research/video_prompts/previews/t15_agent_update.webp) |

Previews are animated WebP built from the full renders by `make_previews.py` (480 px, 15 fps, the stretch set in
each catalog card).

**Characters are documented too.** A character lives in one file, `library/characters/<slug>/character.json`:
traits pasted word for word into every brief, what it never does, palette, emotions, poses, acts and acting rules.
Its pixel version is drawn from that file (`runtime/pixel_rig.js`), and so is its character sheet
(`t14_pixel_character.html?sheet`), so a character never drifts between videos. First one: **The Agent**, our robot.

![The Agent, a documented pixel character](research/video_prompts/previews/t14_pixel_character.webp)

**Try it** (once per machine, then ask Claude, e.g. *"make a 12 s launch film for a fictional app with the SaaS template
and put it in my comp at 4 s"*):

```
pip install playwright numpy pillow
python -m playwright install chromium
python research/video_prompts/html_to_mp4.py research/video_prompts/templates/t01_showreel.html
```

Renders go to `research/video_prompts/renders/` (git-ignored). `snap.py` checks a few frames before a render,
`fetch_sources.py` downloads the third-party prompts and remakes locally, and `compare.py` puts our render next to the
remake of the same prompt, recoloured to our palette, to judge form and detail. What works, what does not yet (audio
and beat maps, slow motion blur) and the next steps: [REPORT.md](research/video_prompts/REPORT.md).

## Cavalry and Blender (beta)

Motion DNA also works in **Cavalry** (2D motion graphics, free Starter licence) and **Blender** (3D, and 2D through a
camera): the same presets with the exact token curves, 15 kit pieces (blur, wipes, iris, skew, line draw, text by
letter or word, typewriter, loops, counter, bars transition), styles by role and Figma frames, each with a panel inside
the app (Behaviors, Curves, Figma, like the After Effects panel) and a live link for Claude. It is a beta on the branch
`platforms-beta`, kept apart from the After Effects plugin until it is approved.

| | Cavalry | Blender |
|---|---|---|
| Install | `python research/platforms/cavalry/install.py` | `python research/platforms/blender/install.py` |
| Open the panel | Window › Scripts › Motion DNA | 3D Viewport › **N** › Motion DNA |
| Claude's live link | Canva's Cavalry MCP | `motion-dna-blender` MCP (the add-on listens while Blender is open) |
| Figma | Claude prepares the frame in a folder; **Figma › Import frame › Animate by role** | the same |

**The proof:** the same Figma frame and choreography rendered in After Effects, Cavalry and Blender match frame by frame (letters, blur, wipes, the "MOTION DNA" wordmark).

Neither tool has a Figma link of its own, so Claude reads the frame, exports what needs pixels and writes a manifest
with each layer's role; the panel rebuilds it in place with live text. Step by step for each tool, what each can and
cannot do (techniques included) and troubleshooting:
**[research/platforms/README.md](research/platforms/README.md)**.

## For contributors

**Feeding the plugin** (a new kit piece, technique, preset, style or resource) follows one route, the same for people and
for Claude: decide what it is → build it on the tokens → compare it with the reference → register it → expose it to
Claude (MCP) → preview it → publish it (README, catalog, visualizer; the panel reads the files by itself) → pass the gate
(`python tools/check_previews.py`, `python tools/test_mcp.py`) → update Figma *motion-adn* → commit.
The full protocol: [CONTRIBUTING §11](CONTRIBUTING.md#11-feed-the-plugin-the-route-for-every-new-piece).

- [`docs/CATALOG.md`](docs/CATALOG.md): every preset, style and kit piece with its thumbnail.
- [`docs/TOOLS.md`](docs/TOOLS.md): every script, what it does and how to run it.
- [`CONTRIBUTING.md`](CONTRIBUTING.md): adding presets, open-source effects, styles, references, case studies, kit pieces and techniques (§11); the layout and edit rules (§9).
- [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) and [`docs/use-cases/`](docs/use-cases/README.md): the manual and the tests behind it.
- [`docs/LEARNINGS.md`](docs/LEARNINGS.md): every pitfall already solved (driving AE from an LLM, ExtendScript, rendering, AI footage, tracking and roto, typography, audio, costs).
- [`CLAUDE.md`](CLAUDE.md): the rules every Claude follows in this repo.
- [`research/video_prompts/`](research/video_prompts/REPORT.md) (research, not in the plugin yet): videos written as code. 12 templates (showreel, launch film, UI morph, infinite zoom, kinetic type, explainers, data story, particle loop, shader hero, liquid wipe, logo reveal) rendered frame by frame to MP4/MOV on the Motion DNA tokens, or rebuilt in AE; Claude uses them through the `video-templates` skill.

### Rules that keep the work clean

Lessons from real reviews, checked automatically on the built comps by `tools/check_layout.jsx`: no text on text or cards
touching, nothing outside the safe area (labels stack into up to 3 lines instead), at least 32 px, contrast or a card,
nothing on a face, no substituted fonts. Edit rules: never cut a phrase, trim AI shots to their action, music leads the
key moments. All of them: [CONTRIBUTING §9](CONTRIBUTING.md#9-layout-and-edit-rules-every-video-every-comp).

### Tips from making a full video with it

Learned in eleven review rounds of the teaser; each one is a rule in CONTRIBUTING §9 or the checklist in `CLAUDE.md`.
- **Run the QA before every render:** `tools/qa_hidden.jsx` (layers hidden under a plate, footage that ends before its
  layer, overlays that never show), `check_layout`, a look at `render_frame` on each beat you touched, and
  `blackdetect=d=0.03` on the master: one black frame counts.
- **Generated clips lie at the edges:** they can end in black frames or swap a prop between shots. Check the source,
  cut at its last image, and hide a wrong prop with a crop computed in source pixels.
- **Nested comps keep their own clock:** when a cursor drives something inside a panel comp, key it on the nested time,
  with the cursor's ease, or the result happens before the hand.
- **Supers land on the word:** one word per spoken beat (whisper times), 150 px and up, never a typed sentence; text
  beside a UI is a two-line block with its own column.
- **Show the tool doing it:** UI as live layers, a cursor that hovers, clicks and drags, the camera pushing into the
  action, the result happening on screen. Never a screenshot fading in.
- **Footage plays forward:** a playhead that scrubs back and forth reads as a glitch; cut on the footage's own
  transitions and keep the keys linear.
- **Level the voices before the master:** lines from different models came 2-6 LU apart; level each line, then
  normalise the mix (≈ −14 LUFS).
- **Hand it off complete:** `tools/collect_project.jsx` + a `HANDOFF.md` let another person or Claude resume the video.

## Credits and requirements

Built by **Aaron Amortegui** and **Gian Orsi** (Motion Style Map research), with Claude. Classics adapt
[animate.css](https://animate.style) **4.1.1** (MIT, © 2020 Daniel Eden) into native keyframes; later releases changed
license and are not used. Fonts: Inter Tight and Instrument Serif (SIL OFL). Animation Composer is used only as a
behavioral reference: its presets are never decrypted, modified or redistributed, and its asset packs are indexed
locally, never committed.

**Requirements:** Windows or macOS · After Effects 2025, 2026 or 2027 · Python 3 (`numpy`, `opencv-python`, `scipy`, `Pillow`) ·
`ffmpeg` · Git LFS · a bash shell (Git Bash on Windows). Clone anywhere: scripts find the repo root on their own.
Platform details and overrides (`SS_AFTERFX`, `SS_AE_APP`, `SS_AERENDER`, `SS_ASSET_PACKS`): [docs/TOOLS.md](docs/TOOLS.md)
and [docs/LEARNINGS.md](docs/LEARNINGS.md).
