"""Calls every tool of the MCP server (tools/mcp/ss_motion_mcp.py) over stdio JSON-RPC, as Claude would, and checks the
answers. The AE tools run against a temporary comp in the open After Effects (bridge active), removed at the end.
  python tools/test_mcp.py   ->  research/tests/mcp_report.json
  python tools/test_mcp.py fonts project_dump   ->  only those tools (plus the temporary comp and its removal)
  python tools/test_mcp.py --skip matte,text_behind   ->  every check but those tools (e.g. no local GPU work)
A check with a 4th item True expects the tool to refuse (an error whose text passes the check).
"""
import json
import re
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
p = subprocess.Popen([sys.executable, str(ROOT / "tools/mcp/ss_motion_mcp.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", cwd=ROOT)
nid = 0


def rpc(method, params=None):
    global nid
    nid += 1
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": nid, "method": method, "params": params or {}}) + "\n")
    p.stdin.flush()
    return json.loads(p.stdout.readline())


def call(tool, args):
    r = rpc("tools/call", {"name": tool, "arguments": args})
    res = r.get("result", {})
    text = "".join(c.get("text", "") for c in res.get("content", []))
    return (not res.get("isError")) and "error" not in r, text


rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
tools = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
COMP = "_MCP_TEST"
# matte, text_behind and add_brand_note write files: they work on copies in research/_mcp_test (git-ignored)
import time  # noqa: E402
shutil.rmtree(ROOT / "research/_mcp_test", ignore_errors=True)   # earlier runs (After Effects may still hold a file: then it stays, git-ignored)
TMP = ROOT / "research/_mcp_test" / time.strftime("%Y%m%d-%H%M%S"); TMP.mkdir(parents=True, exist_ok=True)
PHOTO = TMP / "product_car_side.jpg"; shutil.copy(ROOT / "research/tests/fixtures/product_car_side.jpg", PHOTO)
BED = TMP / "bed.wav"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / "library/sound/bed-pulse.ogg"), str(BED)], check=True)   # AE takes no OGG
CLIP = TMP / "cuts.mp4"   # three colour shots: pace_check must find 2 cuts
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=320x180:r=30:d=1", "-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=1",
                "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=1", "-filter_complex", "[0][1][2]concat=n=3:v=1[v]", "-map", "[v]", "-pix_fmt", "yuv420p", str(CLIP)], check=True)
MIX = TMP / "mix.json"; MIX.write_text(json.dumps({"duration": 4, "out": "mix_out", "music": {"file": BED.name, "fade_out": 0.5},
                                                   "sfx": [{"t": 1.0, "file": BED.name, "db": -12}]}), encoding="utf-8")
subprocess.run([sys.executable, str(ROOT / "tools/brand.py"), "new", "mcp-test", "--name", "MCP Test", "--dir", str(TMP / "brand")],
               capture_output=True, cwd=ROOT)
FILM = {"name": COMP, "fps": 30, "duration": 4, "formats": ["16:9", "9:16"], "regions": ["t"],   # build_film: two formats, one edit
        "timeline": {"words": [{"w": "Hello", "s": 0.4, "e": 0.8}, {"w": "film", "s": 0.9, "e": 1.3}], "music": {"bpm": 120}},
        "copy": {"*": {"hook": "Hello film", "legal": "Fictional test."}},
        "elements": [{"id": "bg", "type": "bg"}, {"id": "hook", "type": "text", "text": "$hook", "at": [0.5, 0.3], "size": 72, "in": "@Hello"},
                     {"id": "shot", "type": "media", "src": "missing.mp4", "what": f"{COMP} shot", "at": [0.5, 0.65], "size": [480, 300], "in": "@bar2"},
                     {"id": "legal", "type": "text", "text": "$legal", "at": [0.5, 1.0], "anchor": [0.5, 1.0], "size": 32, "font": "text"}]}
FILM1, FILM2, FILM_BAD = TMP / "film.json", TMP / "film_edit.json", TMP / "film_bad.json"
FILM1.write_text(json.dumps(FILM), encoding="utf-8")
FILM2.write_text(json.dumps({**FILM, "copy": {"*": {**FILM["copy"]["*"], "hook": "Hello again"}}}), encoding="utf-8")
FILM_BAD.write_text(json.dumps({**FILM, "elements": FILM["elements"] + [{"id": "x", "type": "element", "kind": "laser"}]}), encoding="utf-8")
sys.path.insert(0, str(ROOT / "tools")); import test_screen_track  # noqa: E402
SCREEN = TMP / "screen"; SCREEN.mkdir(); test_screen_track.make(SCREEN)   # the known-answer screen clip: a green screen, a hand over it
NO_GPU = "ComfyUI's Python not found"   # matte needs the local InSPyReNet setup: elsewhere these two are skipped, not failed
setup = f"""var c = app.project.items.addComp("{COMP}", 1280, 720, 1, 4, 30);
var t = c.layers.addText("Motion DNA"); t.name = "Title";
var s = c.layers.addShape(); s.name = "Chip"; var v = s.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");
v.addProperty("ADBE Vector Shape - Rect"); v.addProperty("ADBE Vector Graphic - Fill");
c.openInViewer(); return "ok";"""
checks = [
    ("ae_status", {}, lambda t: t.startswith("AE ") and "panel" in t),
    ("list_presets", {"kind": "motion", "energy": "soft"}, lambda t: "Fade" in t),
    ("list_packs", {}, lambda t: "Calm Modern" in t and "tones" in t),
    ("list_tags", {"role": "transition"}, lambda t: "Whip Pan" in t),
    ("suggest_mix", {"role": "enter", "target": "title", "tones": ["elegant"], "energy": 2}, lambda t: "apply_preset" in t),
    ("match_reference", {"profile_path": "library/references/google-calm-modern.json"}, lambda t: "Gaps" in t),
    ("list_assets", {"type": "sfx", "limit": 3}, lambda t: len(t) > 0),
    ("list_resources", {"category": "music"}, lambda t: "[music]" in t and "CC0" in t),
    ("list_resources", {"query": "explosion", "include_excluded": True}, lambda t: "Unity Labs" in t),
    ("run_jsx", {"code": setup}, lambda t: "ok" in t),
    ("list_layers", {"comp": COMP}, lambda t: "Title" in t and "Chip" in t),
    ("resize_comp", {"comp": COMP}, lambda t: f"{COMP} · 9x16 (1080x1920, reflow)" in t and "1x1" in t and "4x5" in t and "layout QA: 3 comps" in t),
    ("resize_comp", {"comp": COMP, "sizes": ["1200x628"], "mode": "fit", "check": False}, lambda t: "(1200x628, fit)" in t and "layout QA" not in t),
    ("render_frame", {"comp": f"{COMP} · 9x16", "time_s": 0.5}, lambda t: ".png" in t),
    ("render_frame", {"comp": COMP, "times": [0, 1]}, lambda t: "shown at 960x540" in t and t.count(".png") == 2),
    ("contact_sheet", {"comp": COMP, "frames": 4}, lambda t: "4 frames" in t and ".png" in t),
    ("compare_frame", {"comp": COMP, "reference": PHOTO.as_posix(), "time_s": 0.5}, lambda t: f"{COMP} at 0.50 s vs" in t and ".png" in t),
    ("versions", {"comp": COMP, "rows": [{"name": "es", "Title": "Movimiento", "Chip:color": "#D8FF85", "Note": "row data"}], "check": False},
     lambda t: f"{COMP} · es: Title, Chip:color (1 fill(s))" in t and "No layer named (kept as row data): Note" in t),
    ("apply_preset", {"preset": "Surge Rise", "layers": ["Chip"], "comp": COMP, "duration": 1.5, "intensity": 0.7, "direction": "mirror vertical", "ease": "Settle"}, lambda t: "Chip" in t),
    ("apply_preset", {"preset": "Chars Ramp", "layers": ["Title"], "comp": COMP}, lambda t: "Title" in t),
    ("show_in_panel", {"kind": "motion", "name": "Surge Rise"}, lambda t: len(t) > 0),
    ("render_frame", {"comp": COMP, "time_s": 0.5}, lambda t: ".png" in t),
    ("check_layout", {"comps": [COMP]}, lambda t: t.startswith("layout QA")),
    ("apply_transition", {"preset": "Whip Pan", "outgoing": "Chip", "incoming": "Title", "comp": COMP, "at_s": 1.0}, lambda t: "leaves as" in t),
    ("solid_transition", {"energy": 4}, lambda t: "Color Stack" in t),
    ("solid_transition", {"look": "Slanted Bars", "at_s": 1.0, "comp": COMP, "brand": "motion-dna"}, lambda t: "covers the frame at 1" in t),
    ("solid_transition", {"type": "zoom", "at_s": 2.0, "comp": COMP, "outgoing": "Chip", "incoming": "Title"}, lambda t: "Chip → Title (zoom)" in t),
    ("add_element", {"kind": "lower_third", "text": "Dana Ruiz", "sub": "Head of Design", "comp": COMP, "t": 0.5, "out": 3.0, "brand": "motion-dna"}, lambda t: "EL · lower third" in t),
    ("add_element", {"kind": "underline", "layer": "Title", "comp": COMP, "t": 0.5}, lambda t: "EL · underline" in t),
    ("list_kit", {"kind": "element", "energy": 4}, lambda t: "kinetic" in t),
    ("add_shape", {"kind": "impact", "comp": COMP, "t": 0.3, "spread": 90, "brand": "motion-dna"}, lambda t: "SH · impact" in t),
    ("add_element", {"kind": "counter", "comp": COMP, "t": 0.2, "start": 0, "value": 1200, "prefix": "$"}, lambda t: "EL · counter" in t),
    ("add_look", {"kind": "grain", "comp": COMP}, lambda t: "LK · grain" in t),
    ("add_look", {"kind": "dots", "comp": COMP, "brand": "motion-dna"}, lambda t: "BG · dots" in t),
    ("add_look", {"kind": "network", "comp": COMP, "brand": "motion-dna"}, lambda t: "BG · network" in t),
    ("add_look", {"kind": "glass", "comp": COMP}, lambda t: "BG · glass" in t),
    ("add_element", {"kind": "glass_card", "text": "Glass card", "sub": "Frosted and smoky", "comp": COMP, "t": 0.3}, lambda t: "GL · rim" in t),
    ("add_shape", {"kind": "blob", "comp": COMP, "t": 0.2}, lambda t: "SH · blob" in t),
    ("add_element", {"kind": "end_card", "text": "Motion DNA", "sub": "The motion library", "comp": COMP, "t": 0.1}, lambda t: "EL · end card" in t),
    ("add_element", {"kind": "end_card", "style": "horizontal", "comp": COMP, "t": 0.1}, lambda t: "EL · end card" in t),
    ("solid_transition", {"look": "Liquid Wipe", "at_s": 2.5, "comp": COMP}, lambda t: "covers the frame" in t),
    ("solid_transition", {"look": "Ink Drop", "at_s": 3.5, "comp": COMP}, lambda t: "covers the frame" in t),
    ("add_behavior", {}, lambda t: "fill · bubbles" in t and "modifier · line_boil" in t),
    ("add_behavior", {"behavior": "bubbles", "target": "shape", "comp": COMP, "t": 0.3, "brand": "motion-dna"}, lambda t: "BH · bubbles" in t),
    ("add_behavior", {"behavior": "voronoi", "target": "background", "comp": COMP}, lambda t: "BG · voronoi" in t),
    ("add_behavior", {"behavior": "flow", "target": "background", "comp": COMP}, lambda t: "BG · flow" in t),
    ("add_behavior", {"behavior": "bubbles", "target": "text", "layer": "Title", "comp": COMP, "t": 0.2}, lambda t: "matte for Title" in t),
    ("add_behavior", {"behavior": "spring", "target": "box", "element": "EL · lower third 1", "comp": COMP}, lambda t: "spring box" in t),
    ("add_behavior", {"behavior": "rope", "target": "shape", "layer": "Title", "comp": COMP, "t": 0.4}, lambda t: "BH · rope" in t),
    ("add_behavior", {"behavior": "grow", "target": "shape", "comp": COMP, "t": 0.2, "origin": "bottom"}, lambda t: "BH · grow" in t),
    ("add_behavior", {"behavior": "bubbles", "target": "transition", "at_s": 1.5, "comp": COMP}, lambda t: "covers the frame at 1.5" in t),
    ("add_behavior", {"behavior": "line_boil", "target": "layer", "layers": ["Chip"], "comp": COMP}, lambda t: "line boil on 3s" in t),
    ("add_behavior", {"behavior": "flock", "target": "background", "comp": COMP}, lambda t: "does not pass" in t),
    ("solid_transition", {"look": "Shatter", "at_s": 2.0, "comp": COMP}, lambda t: "covers the frame" in t),
    ("add_element", {"kind": "swap_fields", "text": "DNA", "times": [0.5, 1.0, 1.5], "flash": True, "lead": 2, "comp": COMP}, lambda t: "EL · swap_fields" in t),
    ("add_element", {"kind": "sentence_cards", "items": ["Motion", "with", "its", "own", "DNA"], "times": [0.2, 0.6, 0.9, 1.2, 1.6], "italic": [3], "comp": COMP}, lambda t: "EL · sentence_cards" in t),
    ("add_element", {"kind": "logo_grid", "comp": COMP, "t": 0.2}, lambda t: "EL · logo_grid" in t),
    ("solid_transition", {"look": "Shape Portal", "at_s": 2.0, "comp": COMP, "incoming": "Title"}, lambda t: "owns the frame at 2" in t),
    ("solid_transition", {"look": "Torn Paper", "at_s": 2.5, "comp": COMP}, lambda t: "owns the frame at 2.5" in t),
    ("resize_comp", {"comp": COMP, "mode": "boxed", "sizes": ["9:16"], "words": [[0.2, 0.5, "Motion"], [0.5, 0.9, "DNA."]], "marks": [[0, "Intro"]], "check": False}, lambda t: "boxed): screen" in t and "1 caption phrase" in t),
    ("move", {"move": "hinge", "layers": ["Chip"], "comp": COMP, "t": 0.2, "edge": "left"}, lambda t: "hinge in" in t),
    ("animate_text", {"layers": ["Title"], "comp": COMP, "unit": "chars", "channels": ["fade", "rise"], "ease": "Pop", "t": 0.2}, lambda t: "SS Text" in t),
    ("add_captions", {"comp": COMP, "words": [{"w": "Motion", "s": 0.2, "e": 0.5}, {"w": "DNA", "s": 0.5, "e": 0.9}], "style": "highlight"}, lambda t: "caption lines" in t),
    ("keyframes", {"action": "ease", "layers": ["Chip"], "comp": COMP, "type": "Settle"}, lambda t: t.startswith("eased")),
    ("keyframes", {"action": "stagger", "layers": ["Chip", "Title"], "comp": COMP, "frames": 4}, lambda t: t.startswith("staggered 2 layers")),
    ("keyframes", {"action": "mirror_out", "layers": ["Chip"], "comp": COMP}, lambda t: t.startswith("mirrored")),
    ("keyframes", {"action": "copy_to", "source": "Chip", "layers": ["Title"], "comp": COMP}, lambda t: t.startswith("copied")),
    ("anchor_point", {"where": "bottom-left", "layers": ["Chip"], "comp": COMP}, lambda t: "anchor" in t),
    ("remove_animation", {"layers": ["Chip", "Title"], "comp": COMP}, lambda t: "cleared" in t),
    ("apply_pack", {"pack": "Calm Modern", "comp": COMP}, lambda t: "→" in t or "->" in t),
    ("list_brands", {}, lambda t: "motion-dna" in t),
    ("get_brand", {"slug": "motion-dna"}, lambda t: "## Layout" in t and "Snap" in t),
    ("remove_animation", {"layers": ["Chip", "Title"], "comp": COMP}, lambda t: "cleared" in t),
    ("apply_brand", {"slug": "motion-dna", "comp": COMP}, lambda t: "Motion DNA: style Playful" in t),
    ("apply_pack", {"pack": "Collage", "comp": COMP, "layers": ["Title"]}, lambda t: "line boil" in t),
    ("add_asset", {"name": "Swoosh Transition 28", "type": "sfx", "comp": COMP, "time_s": 0.2}, lambda t: "added" in t),
    ("import_media", {"source": str(PHOTO), "comp": COMP, "time_s": 0.5, "name": "imported_photo"}, lambda t: "imported imported_photo as layer" in t),
    ("import_media", {"source": "https://raw.githubusercontent.com/aaronamortegui-glitch/Motion_library/main/library/packs/calm-modern.png",
                      "dest": str(TMP / "generated"), "comp": COMP, "fit": False}, lambda t: ("saved" in t and "imported" in t) or "download failed: <urlopen error" in t),   # offline: skipped, not failed
    ("import_media", {"source": str(TMP / "missing.png"), "comp": COMP}, lambda t: t.startswith("not found")),
    ("add_asset", {"name": "Explosion02HD", "type": "vfx", "comp": COMP, "time_s": 0.5, "scale": 60}, lambda t: "added VFX" in t or "not found" in t),
    ("add_brand_note", {"slug": "mcp-test", "rule": "Product shots glide in, never pop", "category": "motion", "why": "test"},
     lambda t: "Product shots glide in" in t),
    ("matte", {"source": str(PHOTO), "out": str(TMP / "product_cutout.png")}, lambda t: t.startswith("matte:") or NO_GPU in t),
    ("run_jsx", {"code": f'''var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === "{COMP}") c = app.project.item(i);
var L = c.layers.add(app.project.importFile(new ImportOptions(new File({json.dumps(PHOTO.as_posix())})))); L.name = "Product"; L.moveToEnd();
c.layer("Title").moveToBeginning(); return "photo ok";'''}, lambda t: "photo ok" in t),
    ("text_behind", {"subject": "Product", "text": "Title", "comp": COMP}, lambda t: "is behind Product" in t or NO_GPU in t),
    # open-source engines (docs/OPEN_SOURCE.md): the lists, then each tool on the test comp
    ("list_kit", {"kind": "spring"}, lambda t: "react-spring wobbly" in t),
    ("apply_spring", {}, lambda t: "react-spring wobbly" in t and "anime outElastic" in t),
    ("gl_transition", {}, lambda t: "HeartWipe" in t and "LeafWipe" not in t),
    ("add_fx", {}, lambda t: "confetti" in t and "drop 3d" in t),
    ("run_jsx", {"code": f'''var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === "{COMP}") c = app.project.item(i);
var s = c.layers.addShape(); s.name = "Box"; var v = s.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");
v.addProperty("ADBE Vector Shape - Rect"); v.addProperty("ADBE Vector Graphic - Fill"); return "box ok";'''}, lambda t: "box ok" in t),   # a free layer: physics takes no parented ones
    ("physics", {"mode": "fall", "layers": ["Box"], "comp": COMP, "duration": 1.0, "every": 2}, lambda t: "physics fall on 1 layers" in t),
    ("apply_spring", {"name": "react-spring wobbly", "layers": ["Box"], "comp": COMP, "props": ["position"]}, lambda t: "react-spring wobbly on Box" in t),
    ("gl_transition", {"name": "HeartWipe", "outgoing": "Chip", "incoming": "Title", "comp": COMP, "at_s": 1.0, "duration": 0.5}, lambda t: "HeartWipe (MIT" in t),
    ("add_fx", {"kind": "scribble", "target": "Title", "comp": COMP, "at_s": 0.2, "duration": 1.0}, lambda t: "FX · scribble · Title" in t),
    ("add_element", {"kind": "cursor", "text": "Dana", "items": [[500, 300], [900, 500]], "comp": COMP, "t": 0.2}, lambda t: "EL · cursor" in t),
    ("add_element", {"kind": "selection", "text": "Frame 1", "slot": [400, 240], "comp": COMP, "t": 0.2}, lambda t: "EL · selection" in t),
    ("add_element", {"kind": "oversize", "text": "motion", "palette": ["#0A211F", "#174A46", "#D8FF85", "#F7F9F2"], "comp": COMP, "t": 0.2}, lambda t: "EL · oversize" in t),
    ("add_element", {"kind": "word_cuts", "items": ["one", "word", "per", "beat"], "palette": ["#0A211F", "#174A46", "#D8FF85", "#F7F9F2"], "comp": COMP, "t": 0.2}, lambda t: "EL · word cuts" in t),
    ("add_element", {"kind": "bento", "palette": ["#0A211F", "#174A46", "#D8FF85", "#F7F9F2"], "comp": COMP, "t": 0.2, "out": 2.4}, lambda t: "EL · bento" in t),
    ("add_element", {"kind": "masonry", "palette": ["#0A211F", "#174A46", "#D8FF85", "#F7F9F2"], "comp": COMP, "t": 0.2}, lambda t: "EL · masonry" in t),
    ("add_element", {"kind": "count_drop", "palette": ["#0A211F", "#174A46", "#D8FF85", "#F7F9F2"], "comp": COMP, "t": 0.2}, lambda t: "EL · count drop" in t),
    ("add_look", {"kind": "repeat", "text": "motion dna", "colors": ["#174A46", "#D8FF85"], "comp": COMP}, lambda t: "BG · repeat" in t),
    ("animate_text", {"layers": ["Title"], "comp": COMP, "font_swap": True, "t": 0.2}, lambda t: "font swap" in t),
    ("run_jsx", {"code": f'''var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === "{COMP}") c = app.project.item(i);
var L = c.layers.add(app.project.importFile(new ImportOptions(new File({json.dumps(BED.as_posix())})))); L.name = "Bed"; return "bed ok";'''}, lambda t: "bed ok" in t),
    ("audio_markers", {"layer": "Bed", "mode": "beats", "comp": COMP}, lambda t: "beat markers on Bed" in t and "BPM" in t),
    ("animate_to_audio", {"audio": "Bed", "layers": ["Chip"], "mode": "beats", "comp": COMP}, lambda t: "Chip · Scale:" in t and "beats" in t),
    ("audio_markers", {"layer": "Bed", "mode": "cuts", "comp": COMP}, lambda t: "on Bed" in t),
    ("pace_check", {"video": str(CLIP)}, lambda t: "real_cuts_per_min" in t),
    ("mix_audio", {"spec": str(MIX), "comp": COMP}, lambda t: "LUFS" in t and "stem layers in" in t),
    ("add_sound", {"comp": COMP}, lambda t: f"Motion DNA sound in {COMP}" in t or "nothing on screen calls for a sound" in t),
    ("record_screen", {}, lambda t: "recording" in t or "not reachable" in t),   # OBS closed: says how to open it
    # phase 7 craft: the zoom chain loops, the screen is pinned with its matte, the vector Agent rolls without skidding
    ("zoom_chain", {"comp": COMP, "scenes": 3, "hold": 0.3, "dive": 0.6, "name": "ZOOMTEST"}, lambda t: "zoom chain of 3 scenes" in t and "loops every 2.70 s" in t),
    ("screen_replace", {"clip": str(SCREEN / "clip.mp4"), "comp": COMP, "name": "SCRTEST"}, lambda t: "weak frames 0" in t and "screen pinned on" in t),
    ("add_character", {"slug": "the-agent", "style": "vector", "comp": COMP, "scale": 60, "x": 200, "y": 680, "perform": [{"do": "roll", "t": 0.2, "to": 900}, {"do": "gesture", "t": 2.2, "kind": "wave"}]},
     lambda t: "The Agent" in t and "slip_px:0," in t and "rolled_px:700" in t),
    ("lipsync", {"audio": str(ROOT / "library/characters/the-agent/kit/voice_sample.wav")}, lambda t: "score raw" in t and "mouth keys" in t),
    # project-level operations (tools/mcp/ss_ae_ops.py; ideas from KumoAE and the MotionMaxxing MCP)
    ("render_frame", {"comp": COMP, "time_s": 0.5, "analyze": True}, lambda t: "analysis (" in t and "coverage" in t),
    ("list_effects", {"query": "gaussian"}, lambda t: "ADBE Gaussian Blur 2" in t),
    ("list_effects", {"kind": "ffx", "query": "bounce in"}, lambda t: ".ffx preset(s)" in t and "Bounce In" in t),
    ("apply_ffx", {"preset": "Bounce In", "layers": ["Title"], "comp": COMP}, lambda t: "on 1 layer(s), one undo step" in t and re.search(r"keyframes \d+ -> \d+", t) is not None),
    ("apply_ffx", {"preset": "No Such Preset 123", "layers": ["Title"], "comp": COMP}, lambda t: "No .ffx file or preset named" in t, True),
    ("run_jsx", {"code": f'''var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === "{COMP}") c = app.project.item(i);
var st = c.layer("Title").property("ADBE Text Properties").property("ADBE Text Document"), d = st.value; d.font = "ArialMT"; st.setValue(d); return "font ok";'''}, lambda t: "font ok" in t),
    ("fonts", {"comp": COMP}, lambda t: "text layer(s) in" in t and "ArialMT" in t),
    ("fonts", {"action": "replace", "from_font": "ArialMT", "to_font": "Arial-BoldMT", "comp": COMP}, lambda t: "Replaced ArialMT with Arial-BoldMT" in t and "Title" in t),
    ("fonts", {"action": "replace", "from_font": "Arial-BoldMT", "to_font": "NoSuchFont-Regular", "comp": COMP}, lambda t: "is not installed: nothing changed" in t, True),
    ("project_dump", {"comp": COMP, "path": str(TMP / "dump1.json")}, lambda t: "Wrote" in t and "layer(s)" in t),
    ("essential_graphics", {"action": "add", "comp": COMP, "props": [{"layer": "Title", "property": "Source Text", "name": "Headline"}], "template_name": "MCP Test"}, lambda t: "+ Headline" in t),
    ("essential_graphics", {"action": "add", "comp": COMP, "props": [{"layer": "Title", "property": "Transform/Nope"}]}, lambda t: "Property not found" in t, True),
    ("essential_graphics", {"comp": COMP}, lambda t: "Headline" in t and "MCP Test" in t),
    ("essential_graphics", {"action": "export", "comp": COMP, "path": str(TMP / "mogrt")}, lambda t: "Exported" in t or "Save the project first" in t or "unsaved changes" in t, None),   # never saved here: a refusal passes
    ("project_dump", {"comp": COMP, "path": str(TMP / "dump2.json"), "compare_to": str(TMP / "dump1.json")}, lambda t: "diff vs earlier dump" in t),
    ("build_film", {"film": str(FILM_BAD)}, lambda t: "NOT BUILT" in t and "laser" in t),
    ("build_film", {"film": str(FILM1), "dry_run": True}, lambda t: t.count("plan OK") == 2),
    ("build_film", {"film": str(FILM1)}, lambda t: t.count(": created.") == 2 and "layout QA: 2 comps" in t and f"PLACEHOLDER · {COMP} shot" in t),
    ("run_jsx", {"code": f'''// film test: a designer's layer right under hook, and a note in the comp comment
var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === "{COMP} · 16x9 · T") c = app.project.item(i);
var h = c.layers.addSolid([1, 0, 0], "Hand grade", 100, 100, 1, c.duration); h.adjustmentLayer = true; h.moveAfter(c.layer("hook"));
c.comment = "Designer note\\n" + c.comment; return "hand " + c.numLayers;'''}, lambda t: t.startswith("hand ")),
    ("build_film", {"film": str(FILM2)}, lambda t: len(re.findall(r": updated\. Built 1: hook \(\d+ layers?\)\. Kept 3\.", t)) == 2),
    ("run_jsx", {"code": f'''// film test: the rebuilt hook went back right above the designer's layer; nothing doubled; the note stayed
var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === "{COMP} · 16x9 · T") c = app.project.item(i);
var n = 0; for (var j = 1; j <= c.numLayers; j++) if (c.layer(j).name === "hook") n++;
return "film kept " + (c.layer("hook").index === c.layer("Hand grade").index - 1) + " " + n + " " + (c.comment.indexOf("Designer note\\n") === 0);'''}, lambda t: "film kept true 1 true" in t),
    ("run_jsx", {"code": f'''// film test\nvar gone = {{}}, n = 0;   // the film comps, their shared placeholder and the solids only they used
for (var i = app.project.numItems; i >= 1; i--) {{ var it = app.project.item(i);
  if (it instanceof CompItem && (it.name === "{COMP} · 16x9 · T" || it.name === "{COMP} · 9x16 · T" || it.name === "PLACEHOLDER · {COMP} shot")) {{
    for (var j = 1; j <= it.numLayers; j++) {{ var s = it.layer(j).source; if (s instanceof FootageItem && s.mainSource instanceof SolidSource) gone[s.id] = s; }}
    it.remove(); n++; }} }}
for (var k in gone) if (gone[k].usedIn.length === 0) gone[k].remove();
for (var i = app.project.numItems; i >= 1; i--) {{ var f = app.project.item(i); if (f instanceof FolderItem && f.name === "Motion DNA films" && f.numItems === 0) f.remove(); }}
return "film removed " + n;'''}, lambda t: "film removed 3" in t),
    ("project_tidy", {}, lambda t: t.startswith("Dry run (nothing changed)")),   # never apply=true on the user's project
    ("job_result", {}, lambda t: "No job is waiting" in t or "Jobs that timed out" in t),
    ("job_result", {"job_id": "0_mcp"}, lambda t: t.startswith("No job 0_mcp")),
    # production flow (tools/test_production.py has the full dry run): a project in TMP, then the checklist on the temp comp
    ("production_set", {"project": str(TMP / "prod"), "init": {"title": "MCP prod"}}, lambda t: "phase preflight" in t),
    ("approve_phase", {"gate": "pitch", "by": "Test", "said": ""}, lambda t: "said" in t, True),   # never without the user's words
    ("production_status", {}, lambda t: "MCP prod" in t and "gate pitch" in t and "open" in t),
    ("prerender_check", {"comp": COMP, "video": str(CLIP)}, lambda t: "qa_hidden" in t and "check_layout" in t and "blackdetect" in t and "SKIP voice_levels" in t),
    # 3D (phase 8): Blender in the background, the render with its anchors into AE, a GLB in Advanced 3D (last: it turns the comp to Advanced 3D)
    ("render_3d", {}, lambda t: "rigs: studio" in t and "orbit" in t),
    ("render_3d", {"spec_path": str(ROOT / "research/platforms/blender/tests/t16_anchors_3d.json")}, lambda t: "Rendered 30 frame(s)" in t and "pin error against the markers" in t),
    ("import_3d", {"dir": str(TMP / "no_render")}, lambda t: "No anchors.json" in t, True),
    ("import_3d", {"dir": str(ROOT / "research/platforms/blender/out/t16_anchors_3d"), "comp": COMP, "name": "T16 MCP",
                   "pins": [{"layer": "Title", "anchor": "head_label", "dx": 20}]}, lambda t: "layers for T16 MCP" in t and "matched camera" in t),
    ("add_model", {"path": str(ROOT / "assets/models/the-agent_head.glb"), "comp": COMP, "move": "orbit", "name": "Head MCP"}, lambda t: "renderer ADBE Calder" in t and "Head MCP" in t),
    ("run_jsx", {"code": f'for (var i = app.project.numItems; i >= 1; i--) {{ if (i > app.project.numItems) continue; var it = app.project.item(i); if (it.name === "{COMP}" || it.name.indexOf("{COMP} · ") === 0 || (it instanceof FootageItem && it.file && (it.file.fsName.indexOf("_mcp_test") >= 0 || it.file.fsName.indexOf("assets.free") >= 0 || it.file.fsName.indexOf("gl_mattes") >= 0 || it.file.fsName.indexOf("web_fx") >= 0 || it.file.fsName.indexOf("{COMP}_mdna_sound") >= 0)) || (it instanceof FootageItem && /^(TR · |BG · |LK · )/.test(it.name)) || (it instanceof FootageItem && it.file && (it.file.fsName.indexOf("t16_anchors_3d") >= 0 || it.file.fsName.indexOf("the-agent_head.glb") >= 0)) || (it instanceof FolderItem && it.name === "3D · T16 MCP")) it.remove(); }} for (var i = app.project.numItems; i >= 1; i--) {{ var it = app.project.item(i); if (it instanceof FootageItem && it.file && it.file.fsName.replace(/\\\\/g, "/").indexOf("platforms/assets/hdri/") >= 0 && it.usedIn.length === 0) it.remove(); }} for (var i = app.project.numItems; i >= 1; i--) {{ var it = app.project.item(i); if (it instanceof FolderItem && it.name === "3D models" && it.numItems === 0) it.remove(); }} return "removed";'}, lambda t: "removed" in t),
]
args = sys.argv[1:]
SKIP = set()
if "--skip" in args:
    i = args.index("--skip"); SKIP = set(args[i + 1].split(",")); args = args[:i] + args[i + 2:]
ONLY = set(args)
checks = [c for c in checks if c[0] not in SKIP]
if ONLY:   # the temporary comp, the asked tools, the removal
    setup_i = next(i for i, c in enumerate(checks) if c[0] == "run_jsx")
    checks = [c for i, c in enumerate(checks) if i == setup_i or i == len(checks) - 1 or (c[0] in ONLY and " · " not in str(c[1].get("comp", ""))) or (c[0] == "run_jsx" and ("font ok" in c[1]["code"] or ("// film test" in c[1]["code"] and "build_film" in ONLY)))]   # comps made by resize_comp need it; build_film cleans its own
report, ok_n = [], 0
for name, args, check, *refuse in checks:
    ok, text = call(name, args)
    want = refuse[0] if refuse else False   # True: must refuse; None: either way
    good = check(text) and (ok if want is False else (not ok) if want is True else True)
    ok_n += good
    report.append({"tool": name, "ok": good, "args": args if name != "run_jsx" else {"code": "…"}, "answer": text[:300]})
    skip = NO_GPU in text
    print(("SKIP " if skip else "PASS " if good else "FAIL ") + name + ("  (no local GPU matte here)" if skip else "" if good else "  ->  " + text[:200].replace("\n", " ")))
tested = {c[0] for c in checks} | {"render_comp"}
print(f"{ok_n}/{len(checks)} calls passed · tools listed: {len(tools)} · not exercised: {sorted(set(tools) - tested) or 'none'} (render_comp skipped: it blocks AE)")
(ROOT / "research/tests").mkdir(parents=True, exist_ok=True)
json.dump(report, open(ROOT / "research/tests/mcp_report.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
p.terminate()
# leave nothing behind: the temporary brand's registry entry and its folder
sys.path.insert(0, str(ROOT / "tools")); import brand as _b  # noqa: E402
reg = _b.LOCAL / "_registry.json"
if reg.exists():
    d = json.loads(reg.read_text(encoding="utf-8"))
    d["external"] = [x for x in d.get("external", []) if "_mcp_test" not in x]
    reg.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
shutil.rmtree(ROOT / "research/_mcp_test", ignore_errors=True)
