# Production plan: what Motion DNA takes from MotionMaxxing X

MotionMaxxing X (kit version 2026-11-03, MIT, built on KumoAE v0.3.2 and two MIT After Effects MCPs) is a *production
director*: a skill that walks Claude from brief to mix with approval gates, plus ExtendScript helpers and shell tools.
Motion DNA is the bigger *library* (tagged presets, kit, styles, brands that learn, signed panel, Premiere and Blender
ports, layout QA, editable placeholders). What we lack is how a piece is **measured, timed to sound and finished**.

Rule for every item: rebuild the idea in our own code and conventions (tokens, tags, kit route of CONTRIBUTING §11,
English, editable by default). Never copy their files verbatim. Data we reuse (their reel numbers) keeps its source,
version and license next to it.

## What we already have (no work)
Brief intake (`read_brief`), tagged library and `suggest_mix`, reference matching (`match_reference`), brands with
notes, resizes with reflow (`resize_comp`), captions, pixel characters with
Rhubarb lipsync, physics, sound effects made in code (`add_sound`), beats / hits / phrases markers with ducking
(`audio_markers`), layout and hidden-layer QA, `motion_qa` (pops, holds, loop seam),
dialog guard and watchdog. On other branches, not merged here yet: `versions`, `contact_sheet`, `compare_frame`,
`animate_to_audio` and a multi-image `render_frame` (uncommitted in the main clone), the Premiere port (`premiere-beta`)
and the Blender port (`platforms-beta`). They touch the same `TOOLS_DEF` block as this branch: merge by hand.

## Phases

| # | Phase | What | Status |
|---|---|---|---|
| 1 | Measure | Pace norms library from our 20 references plus the 54 measured reels (numbers only, credited); `pace_check`: a render scored against the norms (real cuts/min, median shot, picture changes/min, dead holds, freezes, flashes, picture-music correlation, loudness), with a timeline image and frame strips; MCP tool `pace_check` | done (branch production/measure-and-mix) |
| 2 | Music and mix | `audio_markers`: bars, drops, a cut list pulled 2 frames early (hit-lock), `scan` to pick among generated tracks by numbers; `audio_mix`: one JSON mix (VO phrases placed and levelled, per-phrase ducking, music repeat by whole bars, music stops, VO peak control, LUFS target with a true-peak ceiling, the "VO over music" report, stems); MCP tool `mix_audio` | done (branch production/measure-and-mix) |
| 3 | Production flow | The skill gets the phases and gates: preflight of connectors, brief, pitch with numbers (named sync lock: grid, hit or phrase), VO timing rules (≈2.2 words/s, key word 0.1–0.3 s early, 1.5–3 s picture gaps), storyboard notes in numbers, build, mix, review, one kind of change per round; the 12 principles applied to motion graphics; their gotchas merged into LEARNINGS where new. **Enforced**: `production.json` per piece (`tools/production.py`, MCP `production_status`, `production_set`, `approve_phase`, `prerender_check`): gates recorded with who, when and the user's words, the brief's numbers and the sync lock, review rounds with one kind of change each (filed through `add_brand_note`), the build, mix and render tools warn on a skipped gate or a mixed round, and CLAUDE.md's pre-render list runs as one recorded command. The 0.1–0.3 s key-word lead (picture before the word) is adopted into rule 16 (owner, 2026-12-10): on by default in every production with voice (`production_set(keyword_lead={words, keys})`, `pace_check words + keys`) | done (written: branch great-chatelet; enforced: branch production-flow-gates) |
| 4 | MCP engine | From their MCP and KumoAE's operation catalogue: `render_frame` analysis (content bounds, edge bands, coverage per frame); fonts check and replace; project tidy (remove unused, consolidate); a project-structure dump (JSON) for diffs and handoffs; list installed effects and apply .ffx; Essential Graphics / MOGRT export from AE; fetch a late result after a timeout | in progress (own session) |
| 5 | Film as data | One JSON per film (timing keys from words, beats and bars; positions as fractions of the content zone; copy and legal by region; brand tokens) built by a runtime into any format, so a review note is a data edit and a rebuild. Element types map onto our kit pieces; a new need becomes a new element type. `tools/film.py` (compile + lint offline), `tools/ss_film.jsx` (runtime), MCP `build_film`, `library/films/` (schema + example) | done (branch claude/phase5-film-as-data-ff2701) |
| 6 | Kit pieces | Through CONTRIBUTING §11 (builder, kit.json, tags, MCP, GIF): shape portal transition, logo construction grid, torn-paper wipe, sentence cards (one word per shot), hold-and-swap fields, boxed social cut (film in a screen, karaoke captions, chapters, progress bar). Check ticker, sticker, strobe and iris against their quality first | in progress (own session) |
| 7 | Craft | Infinite zoom chain native in AE; screen replacement inside generated footage (track + matte); a vector mascot rig (walk without foot slide, gestures, moods) with a lipsync score | done (branch claude/phase7-craft-bfdf81; every example uses The Agent and the brand colours): MCP `zoom_chain` (loop closes, motion_qa --loop), `screen_replace` (0.42 px mean corner error on a known-answer clip vs 24 px for a key bounding box, `tools/test_screen_track.py`; hands kept in front with Keylight), The Agent as a vector rig on `add_character` style vector (rolls by distance: 0 px skid vs up to 25 px/frame foot slide in mascot2; drawn from its sprite's parts, so on model) and `lipsync` fit + score (corr 0.14 → 0.67 on the-agent's sample) |
| 8 | 3D | Blender in the background with look-dev presets, writing per-object anchors so AE text pins to 3D objects; GLB models in AE's Advanced 3D renderer | done (branch claude/phase8-3d-b0eac5): `render_3d`, `import_3d`, `add_model`; pin error 0.02 px mean / 0.13 px max in AE renders, GLB placement within 0.08 px; 2026-12-10: The Agent from its character file, seamless 360 turntable with labels that fade when a part turns away (pin 0.003 px mean / 0.006 p95 / 0.011 max vs a bounding-box anchor 6.45 / 33.4 / 99.6 px and 171 labels on hidden parts, `pin-compare`), hero stills in Cycles (Metal/CPU, OIDN) |
| 9 | Assets | Freesound search merged into `list_assets` / `add_asset` (CC0 by default, CC-BY with its credit, NonCommercial never offered; preview; download into the project's `sound/freesound`; offline reuse of what was downloaded; key in the OS keychain via `tools/freesound.py key`, never in chat, no key = local packs); `credits.json` per project written by every import path (`add_asset`, Freesound, `import_media` with Flora/Krea/ComfyUI model and prompt, `add_sound`, `mix_audio`, `gl_transition`, `add_fx`, `matte`); MCP `credits` checks licenses against the use, flags AE footage with no entry and prints the end credits (`tools/credits.py`, `tools/freesound.py`, `tools/test_credits.py`) | done (branch claude/phase9-assets-credits-4eeaec) |

## How each change is accepted
Every item, ours or a session's, goes through the same gate before it lands:
1. **Search first.** Look through the whole repo (tools, MCP `TOOLS_DEF`, library JSON, docs, skills, other branches) for
   what already does it, then decide: **adopt** (new), **merge** (an option on what exists: preferred over a near-duplicate)
   or **drop** (covered, or worse than ours). Keep that table in the change's report.
2. **QA pass 1, by the author:** synthetic inputs with a known answer (a video with cuts at known frames, clicks at
   known times), the real sample media, the existing behaviour run again (old modes, old tools) and, for AE tools, a
   temporary comp in the open After Effects, removed after; never save, never close AE.
3. **QA pass 2, independent:** a reviewer that gets only the diff and the repo, not the author's conclusions, hunts
   bugs, behaviour changes, rule breaks and overlaps; every confirmed finding is fixed and pass 1 re-run.
4. **Value line:** one sentence on what it lets us make or catch that we could not before. No line, no merge.

What the gate caught in phases 1-2 (fixed): hit times read ~35 ms early (cuts landed 3 frames before the hit and the hit
score gave them no credit); a bad `group` or a missing sound shut the MCP server down (`SystemExit`); a music-only mix
stopped at 10 s; renders with a short audio track crashed the timeline; the true peak passed the ceiling on dense
music; re-mixing into a folder After Effects held open failed and could re-place old stems; frame-rate pulldown read as
unexplained freezes.

What the gate caught in phase 5 (fixed): a builder that threw left unregistered layers that the next build duplicated
(check_layout saw the overlap); kit pieces anchor differently, so the same `at` put a price tag off-centre; the shared
placeholder cut its label in 9:16; a text's own `align` option collided with the runtime's placement data; a copy value
such as "$0" was read as a copy key; the test film itself used a font role that does not exist (the linter refused it).
The independent review then found (fixed, with a test each): an `end_card` without a logo fell back to the Motion DNA
logo in any film; a rebuilt element could land above a layer a designer had put over it; a damaged comp comment would
rebuild everything twice and the designer's note was overwritten; `z` heights used the zone's width; `@covid-19` read as
a word minus 19 s; key cycles and scalar values crashed the lint; a film's `safe: {"*"}` did not reach 9:16; a chained
ternary set the text alignment; end-card precomps piled up on rebuilds; media `radius` did nothing (dropped).

## Adaptation plan: absorbing it without breaking anything
What the repo-wide review found, and how Motion DNA takes it in.

**Keep (our strengths; every merged flow goes through them):** brands that learn (`get_brand`, `add_brand_note`), the
tagged library chosen by energy and tones (`suggest_mix`, `match_reference` that creates what is missing), editable by
default with `PLACEHOLDER ·` precomps, layout and pre-render QA (`check_layout`, `qa_hidden`, `motion_qa`), the kit route
with its preview gate (`check_previews.py`, an example in `library/guide.html`), the bridge with dialog guard and
watchdog, the signed panel with Safe and Full agent modes, the Premiere and Blender ports on the same tokens, the
likeness and spend rules, and intake that varies its proposals.

**Unify (overlaps to merge, not to keep in parallel):**
| Overlap | Now | Plan |
|---|---|---|
| Cut detection | `pace_check.picture` and `tools/style_research/metrics.py` (similar rules, other thresholds) | one shared detector in `pace_check`; re-measure our 20 references with it so the "measured the same way" rows stop being a rough guide |
| Holds and freezes | `motion_qa` (3 s frozen) and `pace_check` (1.5 s dead hold), two decodes | `pace_check` reuses `motion_qa`'s decode; keep both thresholds, named as two checks (hard floor, pace norm) |
| Loudness reading | `pace_check.loudness`, `audio_mix.ebur128`, `sound_kit` | one helper in `audio_markers` (handles `-inf`) |
| Ducking | `build_edit.jsx` duckDb, `build_explainer.jsx`, `audio_markers duck=`, `audio_mix` | editable keys (`audio_markers duck=`) by default; `mix_audio` for the final master; the builders call one shared JSX ducker with one default (-12 dB, 0.08 s attack, 0.35 s release) |
| Sound effects | `add_sound` layer and `mix_audio` sfx stem | `mix_audio` reads the `add_sound` cue list instead of a second list |
| Style analysis docstrings | `tools/style_research/*` in Spanish | translate (English-only rule) |

**Risks to handle when the other phases land:**
- `TOOLS_DEF` is edited by this branch, the main clone (`versions`, `contact_sheet`, `compare_frame`, multi-image
  `render_frame`) and the phase 4 and 6 sessions: merge by hand, in one pass, then run `tools/test_mcp.py`.
- The panel's Safe mode allows every `motion-dna` tool by prefix (`panel/js/agent.js`): a destructive tool (project tidy,
  font replace, apply .ffx) must be added to its never-list and ask first.
- A new glossary principle needs its live demo in `library/guide.html` (nothing exists without its example).
- `tools/setup.py` does not install numpy, Pillow or scipy, which `pace_check` and `audio_mix` need: they now say so
  and how to install; add them to setup when the plugin's Python needs are next reviewed.
- Changing tokens or kit data means re-exporting `portable_presets.json` for the ports.

## Not adopted
- **KumoAE as a second After Effects engine.** One central install; our bridge, dialog guard and watchdog cover it. Its
  operation ideas come in through phase 4 instead.
- Their installer and Claude-config writer (`tools/setup.py` already does it), their Superside logos (no brand logos in
  the library), downloading the 54 studio reels (only their measured numbers, credited).

## Done means
Each phase lands with its tool, its MCP entry and README/TOOLS line, a LEARNINGS entry when it taught something, and for
UI or kit pieces the preview GIF the repo rules ask for.
