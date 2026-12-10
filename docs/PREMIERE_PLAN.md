# Motion DNA for Premiere — audit and plan (draft v2, 2026-11-27)

Goal: an editor opens Premiere, connects Motion DNA (panel + Claude), and gets the same identity they get in After
Effects: the library's moves on the exact token curves, kit pieces, styles and brands, plus generated footage from
Flora / Krea and their own videos placed on the timeline — editable, never one baked render.

v2 changes after re-checking (same day): **go straight to UXP, not CEP** (Adobe's CEP timeline); **talk to the panel
over a local WebSocket** instead of the file bridge; **design for Adobe's own MCP**, previewed at MAX 2026, so Motion
DNA sits on top of it when it ships instead of competing with it. Premiere Pro is called **Adobe Premiere** since 26.0.

---

## 1. Audit of the repo today

### What is solid and reusable for Premiere
| Piece | Where | Reuse in Premiere |
|---|---|---|
| Library data (tags, packs, kit, techniques, intake, brands) | `library/*.json`, `library/INDEX.txt` | As is: host-neutral JSON |
| Token curves and durations | `tokens/superside_motion_tokens.json` (bezier + AE influence/speed) | As is: the bezier is what baking needs |
| Portable presets + interpreters | branch `platforms-beta` (Blender, Cavalry: 37/37 presets exact) | The pattern to copy: one interpreter per host |
| MCP server pattern | `tools/mcp/ss_motion_mcp.py`, `motion-dna-blender` | Same library calls, new host side |
| Agent (spawns Claude Code, Figma/Krea/Flora connectors, Safe/Full modes) | `panel/js/agent.js` | Logic reused; it moves to a local helper (see §3) |
| Generated media in: `import_media`, Flora marks (`flora_mark`, `flora_queue`) | MCP server | Same ideas, Premiere calls |
| QA (`motion_qa.py`, loudness, blackdetect) | `tools/` | As is: they work on renders |

### Findings
| # | Finding | Risk | Proposal |
|---|---|---|---|
| A1 | Working branch `learnings/composition-and-figma-builder` has **41 modified tracked files and 444 untracked**, and is 1 commit behind `origin/main` (`7b45e0f`) | Work lost or clobbered; parallel sessions step on it | Commit/split it, merge `origin/main` in, before opening a Premiere branch |
| A2 | `platforms-beta` holds 14 unmerged commits (Blender, Cavalry, portable presets) | The portable-preset exporter Premiere needs is not on `main` | Merge the host-neutral part (`portable_presets.json`, exporter) first |
| A3 | MCP server is one 1,700-line file, every tool is ExtendScript-for-AE inside Python strings | Hard to add a second host | Split: `library` (host-neutral: list/tags/suggest/brands) vs `hosts/ae.py`, `hosts/ppro.py` |
| A4 | AE path hard-coded (`After Effects 2026`, env override only) | Breaks on other versions | Detect installed versions, as setup.py does for loaders |
| A5 | 140 temp jobs `tools/_*.jsx` (git-ignored) and leftover `_mcp_*.jsx`; `bridge/*.log` untracked | Noise, confusion for Claude | Move temp jobs to `bridge/tmp/` and add `bridge/*.log` to `.gitignore` |
| A6 | Tokens file still named `superside_motion_tokens.json` after the Motion DNA rebrand | Naming drift (brand rule) | Rename with a compatibility alias, in its own commit |
| A7 | Panel manifest targets only `AEFT`; panel code assumes AE (comps, layers) | — | Premiere gets its own UXP plugin; shared UI pieces only |
| **A9** | **The After Effects panel itself is CEP.** AE's UXP public beta started Nov 2026, GA with hybrid plugins Q2 2027; CEP disabled by default Dec 2028, removed end of 2029 | The main plugin stops loading for people by default in two years | Treat Premiere as the first UXP build; the AE panel follows on the same helper + WebSocket design in 2027 |
| A8 | `media/` is 14 GB on disk, `ae/` 532 MB (mostly ignored) | Disk, slow tools | Out of scope here |

---

## 2. What Premiere can and cannot do (verified Nov 2026 in Adobe's UXP reference)

**CEP timeline (Adobe developer blog, Sept 2026, and the UXP migration center):** Premiere stops taking new CEP
Marketplace panels in Dec 2027; CEP is disabled by default (users notified) in Dec 2028; CEP is removed end of 2029.
Premiere UXP plugins and hybrid plugins are GA since MAX 2026; documented support is Premiere **26.2+**. A new CEP
panel built now would be thrown away. **Build UXP.**

**In the Premiere UXP API today (checked in `AdobeDocs/uxp-premiere-pro`):**
| Need | API | Since |
|---|---|---|
| Insert a MOGRT at a time and track | `SequenceEditor.insertMogrtFromPath`, `insertMogrtFromLibrary` | 25.6 |
| Fill MOGRT text | `MogrtText.setText`, font, size, caps | 25.6+ |
| Insert / overwrite / clone / remove clips | `SequenceEditor.createInsertProjectItemAction`, `createOverwriteItemAction`, … | 25.6 |
| Keyframes | `ComponentParam.createKeyframe`, `createAddKeyframeAction`, `createSetInterpolationAtKeyframeAction` | 25.6 |
| Still frame for Claude to look at | `Exporter.exportSequenceFrame` | listed |
| Export / versions | `EncoderManager.exportSequence`, `encodeFile`, batch | listed |
| Markers, caption tracks, transcripts, transitions, video filters | `Markers`, `CaptionTrack`, `Transcript`, `TransitionFactory`, `VideoFilterFactory` | listed |
| Talk to a local process | `WebSocket` / `fetch` with the manifest `network` permission | UXP |

**The gap stays the same:** keyframes take only an interpolation *mode* (`getTemporalInterpolationMode` /
`setTemporalInterpolationMode`); there is no API for Bezier handles, speed or influence, and Adobe gives no date.
So our curves reach Premiere in two exact ways:
1. **MOGRTs made in After Effects** — the AE curves travel inside the template; text and controls stay editable.
2. **Baked keyframes** — the token bezier sampled every frame (Linear keys). Visually exact, more keys; this is what
   commercial Premiere easing extensions do. A `simple` mode (two keys, Premiere's own ease) stays as the hand-editable option.

Still to test (spike): setting non-text MOGRT controls (colour, sliders, checkboxes) by script; `.prfpse` effect
presets with custom tangents; MOGRT insert speed with many items.

---

## 3. Adobe's own MCP — and where Motion DNA fits

- **Announced:** at Adobe MAX on 10 Nov 2026 Adobe previewed **local MCP integrations** for Photoshop, Illustrator,
  Premiere and After Effects, working on project files on your own machine. **Private beta for Creative Cloud
  customers in early 2027.** No action list for Premiere/AE, no pricing, no general release date, and nothing yet on
  whether third-party plugins can add tools to it. (Reported by third-party coverage; Adobe's developer pages do not
  document it yet.)
- **Not the same thing:** the *Adobe for Creativity* connector already in Claude (Apr 2026) covers Premiere on uploaded
  files, not the project open on your machine. Adobe's in-app AI Assistant (beta) is also separate.
- **Consequence for us:** generic timeline control (insert a clip, add a marker, export) will come from Adobe. What
  Adobe will not have is **Motion DNA itself**: the tagged library, the token curves, MOGRT kit, styles, brands that
  learn, the intake/Agent, QA rules. So:
  1. Keep our Premiere tools **thin**: one host adapter with a small set of calls.
  2. Put the value in the **host-neutral layer** (library MCP tools + recipes that say *what* to do).
  3. When Adobe's MCP ships, the adapter can call it for the generic calls and keep our plugin only for what Adobe
     lacks (baked curves, MOGRT kit, brand fills). Ask to join the private beta.

---

## 4. Architecture

```
Claude (Claude Code / Codex / the Agent in the panel)
   │  MCP: motion-dna-premiere   (library tools shared with AE + Premiere host adapter)
   ▼
local helper (Python, same process as the MCP server or a small daemon started at login)
   │  WebSocket on localhost  ◄──►  UXP plugin in Premiere (panel UI + executes calls)
   ▼
Premiere: sequence, tracks, clips, MOGRTs, keyframes, markers, bins, exports
```

- **UXP plugin** (Premiere 26.2+): the panel (library browser, presets, styles, Connect, Agent chat) and the executor
  of calls. Manifest permissions: `network` (localhost only), local file system.
- **No file bridge:** UXP has no timer-driven ExtendScript; a WebSocket is simpler and two-way.
- **Agent:** UXP cannot spawn processes, so Claude Code runs in the helper; the panel is its chat window over the same
  socket. `agent.js` logic (connectors, Safe/Full modes) moves to the helper.
- **Later, the same helper serves After Effects' UXP panel** (A9), so the two hosts share one design.

---

## 5. Premiere tools (first set)

| Tool | Does | How |
|---|---|---|
| `ppro_status` | Premiere open, project, active sequence, plugin connected | socket ping |
| `list_clips` | tracks, clips, times, markers of a sequence | read API |
| `import_media` | file or URL (Flora/Krea result, user video) → bin → track at time | import + insert/overwrite action |
| `apply_preset` | a library move on a clip's Motion/Opacity/Crop, baked on the token curve; `mode: baked \| simple` | portable preset interpreter → keyframes |
| `add_mogrt` | a kit piece / title / lower third / transition as MOGRT, brand text and colours filled | `insertMogrtFromPath` + `MogrtText` (+ controls, after the spike) |
| `apply_pack` | a style across clips by role (title, b-roll, cut) | presets + MOGRTs per role |
| `add_captions` | captions in the brand style | caption track or a caption MOGRT |
| `audio_markers` | beats / speech onsets → sequence markers; cuts and moves snap to them | reuse `tools/audio_markers.py` |
| `placeholder` | `PLACEHOLDER · <what>` colour matte, named and marked, for a shot not made yet | colour matte + marker with the prompt |
| `ai_mark` / `ai_queue` | marks shots for Flora/Krea (prompt, model, length); replaces the placeholder when the clip arrives | markers + replace |
| `render_frame` | still of the program at a time, for Claude to look at | `exportSequenceFrame` |
| `export` | versions and sizes through Media Encoder | `EncoderManager` |

**Flora / Krea / own videos:** generation stays in their MCP connectors (already wired in the Agent). Premiere tools
only receive the file: generate → `import_media` (bin `Generated/<tool>`, keep the clip's own frame rate) → replace the
placeholder → `render_frame`. Quote USD before generating. User footage: a folder or a Drive file lands in bin `Footage`.

---

## 6. Library changes
- Every preset, kit piece and style gets a `hosts` field (`ae`, `ppro`, `blender`, `cavalry`) and, for Premiere, how
  it is delivered: `keys` (baked), `mogrt`, or `render` (shaders, particles: rendered with alpha).
- `library/mogrt/` built by an AE script (`tools/build_mogrts.jsx`) from kit pieces, with exposed text and brand
  colour controls; previews reuse the existing GIFs.
- Intake entries (EN/ES triggers: "premiere", "edit", "timeline", "secuencia"), an example in `library/guide.html`, and
  an animated GIF of the panel in `docs/screens/` (repo rules).

---

## 7. Phases

| Phase | Deliverable | Done when |
|---|---|---|
| 0 · Clean up (A1–A5) | branch merged with `origin/main`, portable presets on `main`, MCP split host-neutral vs AE | AE tests (`tools/test_mcp.py`) pass unchanged |
| 1 · Spike (2–3 days) | minimal UXP plugin + helper over WebSocket; answers: baked keys at 23.976/25/30; MOGRT non-text controls by script; `.prfpse` tangents | short report in `research/platforms/premiere/` |
| 2 · Read + place | `ppro_status`, `list_clips`, `import_media`, `render_frame` | Claude places a clip and sees the frame |
| 3 · Motion | `apply_preset` (baked), 10 MOGRTs (titles, lower thirds, counters, transitions), `apply_pack`, brands | the AE "proof" choreography matches frame by frame in Premiere |
| 4 · Generators + footage | placeholders, `ai_mark`/`ai_queue`, Flora/Krea import and replace, captions, audio markers | a 30 s edit built from a brief with one generated shot |
| 5 · Ship | `setup.py` installs the plugin (UXP, signed) and the helper, docs, GIF, guide example, intake | a teammate on a Mac installs and runs it with no help |
| 6 · Adobe MCP + AE on UXP (2027) | adapter calls Adobe's MCP where it covers the same; AE panel ported to UXP on the same helper | Premiere and AE share one helper; CEP no longer needed |

Everything lives on a branch (`premiere-beta`) in its own worktree, like `platforms-beta`, so teammates who update the
AE plugin never receive it by accident.

---

## 8. Risks and open questions
- **Adobe's MCP** may cover much of the timeline control in 2027: keep the adapter thin (§3); join the beta.
- **Premiere 26.2+ only** (UXP). Older Premiere is not supported; confirm with the team that this is fine.
- **Baked keys** are exact but less hand-editable than two eased keys; `simple` mode offers the editable version.
- **MOGRTs need AE to author** (we have it); editors only need Premiere to use them.
- **UXP plugin distribution:** signed package via Creative Cloud / the UXP Developer Tool for the beta; check the
  install route on Mac and Windows in the spike.
- **Questions for the team:** Mac and Windows from day one? Do editors want the Agent chat inside Premiere, or is
  Claude Code / the Claude app with the MCP enough until phase 5?

Sources: Adobe UXP for Premiere reference (github.com/AdobeDocs/uxp-premiere-pro, classes `SequenceEditor`,
`ComponentParam`, `Keyframe`, `MogrtText`, `Exporter`, `EncoderManager`); Adobe developer blog, Sept 2026, "UXP comes
to our flagship applications"; developer.adobe.com/uxp/migration-center; Creative Cloud developer forum, "Read/Write
Keyframe Easing" (no handle API, no ETA); filmit.io, thepostflow.com and heise.de on Adobe's MCP preview at MAX 2026.
