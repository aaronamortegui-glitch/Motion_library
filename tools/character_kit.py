"""Characters, ready to animate: a pixel character (library/characters/<slug>/character.json, style "pixel") as layers
for Figma and After Effects, the same character as a live After Effects vector rig (style "vector", tools/ss_mascot.jsx,
drawn from the pixel parts), and lipsync from a voice line with a score for it. Everything comes from the character file, so Figma, After
Effects and the videos never drift apart. No GPU, nothing to install beyond Playwright and ffmpeg.

  python tools/character_kit.py export the-agent
      -> library/characters/the-agent/kit/: body_<emotion>.png (the sprite with that face, no mouth), mouth_<A-H>.png
         (only the mouth's pixels, transparent elsewhere), kit.json (sizes, layers)
  python tools/character_kit.py figma the-agent
      -> kit/figma_build.js: a script for the Figma MCP (use_figma) that draws the character as editable pixel
         rectangles, one group per layer (Body · <emotion>, Mouth · <viseme>), in a frame named "<Name> · pixel kit"
  python tools/character_kit.py lipsync voice.wav --text "the words" [--out visemes.json]
      -> visemes over time [{t, v}]: word timings from tools/vo_words.py when it runs (faster-whisper), else the text
         spread over the voice's loud stretches; letters become Rhubarb shapes (A-H, X at rest), held at least 2 frames
  python tools/character_kit.py ae the-agent [--audio voice.wav --text "..."] [--emotion happy]
      -> builds "CHAR__<slug>" in the open After Effects: the body layers (one visible), the mouth layers keyed by the
         lipsync, the voice, blinks; nearest-neighbour scaling so the pixels stay crisp
  python tools/character_kit.py ae the-agent --style vector [--audio voice.wav --text "..."] [--perform acts.json]
      -> the vector rig: editable shape layers on one controller null in "CHAR__<slug> · vector" (or --comp): it rolls
         on its base by the distance the null travels (the base never skids), leans into the move and settles, faces,
         mouths and visemes are pixel grids on its screen; acts.json is a list of actions (roll, hop, gesture, mood,
         look, say). --perform alone picks the vector rig
  python tools/character_kit.py lipsync voice.wav --text "the words" --score
      -> also scores the keys against the voice: how mouth openness follows loudness (correlation at lag 0 and the best
         lag), how much of the loud time the mouth is shut, how many shapes flutter (held under 2 frames)
The MCP tools add_character and lipsync call the same functions.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RIG = ROOT / "research/video_prompts/runtime/pixel_rig.js"
FPS = 30


def char(slug):
    return json.loads((ROOT / "library/characters" / slug / "character.json").read_text(encoding="utf-8"))


def kit_dir(slug):
    d = ROOT / "library/characters" / slug / "kit"; d.mkdir(parents=True, exist_ok=True); return d


# ---------------------------------------------------------------- export: the rig's sprites as layers
def export(slug, scale=1):
    sys.path.insert(0, str(ROOT / "tools")); from sound_kit import browser
    from playwright.sync_api import sync_playwright
    C = char(slug); out = kit_dir(slug)
    html = f"""<!doctype html><script>{RIG.read_text(encoding='utf-8')}</script><script>
      const C = {json.dumps(C)}; const rig = PixelRig(C);
      const png = st => rig.render(Object.assign({{pose: "idle", light: 1, sy: 1, t: 0.2}}, st)).toDataURL("image/png");
      window.KIT = {{w: rig.W, h: rig.H,
        bodies: Object.fromEntries(Object.keys(C.emotions).map(e => [e, png({{emotion: e, mouth: null}})])),
        mouths: Object.fromEntries(Object.entries(C.visemes).filter(([k]) => k !== "note").map(([k, v]) => [k, png({{emotion: "neutral", mouth: v}})]))}};
    </script>"""
    with sync_playwright() as p:
        b = browser(p); pg = b.new_page(); pg.set_content(html); kit = pg.evaluate("window.KIT"); b.close()
    import base64, io
    from PIL import Image, ImageChops
    dec = lambda u: Image.open(io.BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGBA")
    for e, u in kit["bodies"].items(): dec(u).save(out / f"body_{e}.png")
    blank = dec(kit["bodies"]["neutral"])
    for v, u in kit["mouths"].items():   # the mouth alone: the pixels that differ from the neutral face without a mouth
        im = dec(u); diff = ImageChops.difference(im.convert("RGB"), blank.convert("RGB")).convert("L").point(lambda x: 255 if x else 0)
        m = Image.new("RGBA", im.size, (0, 0, 0, 0)); m.paste(im, mask=diff); m.save(out / f"mouth_{v}.png")
    meta = {"slug": slug, "name": C["name"], "w": kit["w"], "h": kit["h"], "emotions": list(kit["bodies"]), "visemes": list(kit["mouths"])}
    (out / "kit.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta


# ---------------------------------------------------------------- figma: editable pixel rectangles
def figma(slug, emotions=("neutral", "happy"), px=8):   # two faces keep the script under the Figma MCP's 50 KB
    """use_figma JavaScript: a frame with one group per layer, each pixel run a rectangle (runs merged per row)."""
    from PIL import Image
    d = kit_dir(slug); meta = json.loads((d / "kit.json").read_text(encoding="utf-8")); groups = []
    def runs(path):
        im = Image.open(path).convert("RGBA"); W, H = im.size; px_ = im.load(); out = []
        for y in range(H):
            x = 0
            while x < W:
                c = px_[x, y]
                if c[3] == 0: x += 1; continue
                x0 = x
                while x < W and px_[x, y] == c: x += 1
                out.append([x0, y, x - x0, "%02x%02x%02x" % c[:3]])
        return out
    for e in emotions: groups.append([f"Body · {e}", runs(d / f"body_{e}.png"), e == "neutral"])
    for v in meta["visemes"]:
        if v != "X": groups.append([f"Mouth · {v}", runs(d / f"mouth_{v}.png"), v == "A"])
    js = f"""// Draws {meta['name']} as editable pixel art (built by tools/character_kit.py figma {slug}). One group per layer;
// hidden groups are the other faces and mouths. After editing, export each group as PNG into
// library/characters/{slug}/kit/ (same names) and run: python tools/character_kit.py ae {slug}
const G = {json.dumps(groups)}, PX = {px}, W = {meta['w']}, H = {meta['h']};
const hex = h => ({{r: parseInt(h.slice(0, 2), 16) / 255, g: parseInt(h.slice(2, 4), 16) / 255, b: parseInt(h.slice(4, 6), 16) / 255}});
let maxX = 0; for (const n of figma.currentPage.children) maxX = Math.max(maxX, n.x + n.width);
const frame = figma.createFrame(); frame.name = "{meta['name']} · pixel kit"; frame.resize(W * PX, H * PX); frame.x = maxX + 200; frame.y = 0;
frame.fills = [{{type: "SOLID", color: hex("0A211F")}}];
const ids = [frame.id];
for (const [name, rects, visible] of G) {{
  const nodes = rects.map(([x, y, w, c]) => {{ const r = figma.createRectangle(); r.x = x * PX; r.y = y * PX; r.resize(w * PX, PX); r.fills = [{{type: "SOLID", color: hex(c)}}]; frame.appendChild(r); return r; }});
  const g = figma.group(nodes, frame); g.name = name; g.visible = visible; ids.push(g.id);
}}
return {{createdNodeIds: ids, frame: frame.id}};
"""
    (d / "figma_build.js").write_text(js, encoding="utf-8")
    return d / "figma_build.js"


# ---------------------------------------------------------------- lipsync: letters to mouth shapes on the voice
SHAPE = [("mbp", "A"), ("fv", "G"), ("ou", "F"), ("w", "F"), ("o", "E"), ("a", "D"), ("e", "C"), ("i", "C"), ("y", "C"),
         ("l", "H"), ("tdnsz", "B"), ("kgcjxqrh", "B")]


def letter(ch):
    for keys, v in SHAPE:
        if ch in keys: return v
    return None


def loudness(audio, fps=FPS):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    import numpy as np
    a = np.abs(np.frombuffer(raw, np.int16).astype(float)); hop = 16000 // fps
    e = np.array([a[i:i + hop].mean() for i in range(0, len(a), hop)]); return e / (e.max() or 1)


def words_of(audio, text):
    """[{w, s, e}]: from faster-whisper when it runs, else the text spread over the loud stretches of the voice."""
    try:
        import tempfile
        tmp = pathlib.Path(tempfile.mkdtemp()) / "words.json"
        subprocess.run([sys.executable, str(ROOT / "tools/vo_words.py"), str(audio), str(tmp)], capture_output=True, text=True, timeout=600)
        ws = json.loads(tmp.read_text(encoding="utf-8")) if tmp.exists() else []
        ws = ws.get("words", ws) if isinstance(ws, dict) else ws
        if ws: return [{"w": w.get("w") or w.get("word", ""), "s": float(w.get("s", w.get("start", 0))), "e": float(w.get("e", w.get("end", 0)))} for w in ws]
    except Exception:
        pass
    e = loudness(audio); on = e > .12; words = re.findall(r"[\w']+", text or "")
    spans, i = [], 0
    while i < len(on):   # the loud stretches
        if on[i]:
            j = i
            while j < len(on) and (on[j] or (j + 4 < len(on) and on[j:j + 4].any())): j += 1
            spans.append((i / FPS, j / FPS)); i = j
        else: i += 1
    total = sum(b - a for a, b in spans) or 1; chars = sum(len(w) for w in words) or 1; out, k = [], 0
    for a, b in spans:   # give each stretch its share of the words, by letters
        share = (b - a) / total * chars; acc = 0; t = a
        while k < len(words) and acc < share - .5:
            d = (b - a) * len(words[k]) / max(1, share); out.append({"w": words[k], "s": t, "e": min(b, t + d)}); t += d; acc += len(words[k]); k += 1
    return out


def lipsync(audio, text=""):
    """Visemes over time [{t, v}], held at least 2 frames, X (rest) between words."""
    keys = []
    for w in words_of(audio, text):
        letters = [c for c in w["w"].lower() if letter(c)]
        if not letters: continue
        d = (w["e"] - w["s"]) / len(letters)
        for i, c in enumerate(letters): keys.append({"t": round(w["s"] + i * d, 3), "v": letter(c)})
        keys.append({"t": round(w["e"], 3), "v": "X"})
    out, last = [], None
    for k in sorted(keys, key=lambda k: k["t"]):   # merge repeats, hold each shape 2 frames or more
        if last and (k["v"] == last["v"] or k["t"] - last["t"] < 2 / FPS):
            if k["v"] == "X" and k["t"] - last["t"] >= 2 / FPS: pass
            else: continue
        out.append(k); last = k
    return out


OPEN = {"X": 0, "A": 0, "B": .35, "C": .7, "D": 1, "E": .7, "F": .35, "G": .35, "H": .7}   # how open each Rhubarb shape is


def score(visemes, audio, fps=FPS, open_of=None):
    """How well mouth keys follow a voice: openness (from the held shape) against loudness, per frame.
    corr: Pearson at lag 0 (above ~0.4 reads as synced); best_lag_frames: the shift that correlates best, positive when
    the mouth trails the sound (0 or -1 is right: the mouth may lead by a frame; late by 2+ frames looks dubbed); shut_while_loud: share of loud frames with a closed mouth (keep it
    under ~15%); flutter: share of shapes held under 2 frames (keep it near 0)."""
    import numpy as np
    open_of = open_of or OPEN
    e = loudness(audio, fps); n = len(e)
    keys = sorted(visemes, key=lambda k: k["t"]); o = np.zeros(n); j = 0; cur = 0.0
    for f in range(n):
        while j < len(keys) and keys[j]["t"] <= f / fps + 1e-6: cur = open_of.get(keys[j]["v"], 0); j += 1
        o[f] = cur
    def corr(a, b):
        if a.std() < 1e-9 or b.std() < 1e-9: return 0.0
        return float(np.corrcoef(a, b)[0, 1])
    lags = {L: corr(o[max(0, L):n + min(0, L)], e[max(0, -L):n - max(0, L)]) for L in range(-6, 7)}
    best = max(lags, key=lags.get); loud = e > .35
    held = [keys[i + 1]["t"] - keys[i]["t"] for i in range(len(keys) - 1)]
    return {"corr": round(lags[0], 3), "best_lag_frames": best, "best_corr": round(lags[best], 3),
            "shut_while_loud": round(float((o[loud] < .2).mean()) if loud.any() else 0.0, 3),
            "flutter": round(sum(1 for h in held if h < 2 / fps - 1e-6) / max(1, len(held)), 3), "frames": n}


def fit(visemes, audio, fps=FPS):
    """Corrects mouth keys against the voice they belong to, and keeps the change only when the score improves:
    shifts them by the measured lag (the mouth may lead the sound by one frame, never trail it), opens a shut mouth on
    loud frames and shuts it on every quiet stretch of 3+ frames. Returns (keys, score before, score after)."""
    before = score(visemes, audio, fps); e = loudness(audio, fps); n = len(e)
    lag = before["best_lag_frames"] + 1 if before["best_corr"] > before["corr"] + .05 else 0   # land at -1: a frame early
    keys = [{"t": round(max(0.0, k["t"] - lag / fps), 3), "v": k["v"]} for k in visemes]
    def at(t): return e[min(n - 1, max(0, int(round(t * fps))))]
    keys = [dict(k, v="B") if k["v"] == "X" and at(k["t"]) > .35 else k for k in keys]
    f = 0
    while f < n:   # quiet stretches: the mouth rests
        if e[f] < .08:
            g = f
            while g < n and e[g] < .08: g += 1
            if g - f >= 3: keys = [k for k in keys if not (f / fps - 0.5 / fps <= k["t"] < g / fps)] + [{"t": round(f / fps, 3), "v": "X"}]   # a key on the edge goes too, or the de-dup would drop the X
            f = g
        else: f += 1
    keys.sort(key=lambda k: k["t"]); out = []
    for k in keys:
        if out and (k["v"] == out[-1]["v"] or k["t"] - out[-1]["t"] < 2 / fps - 1e-6): continue
        out.append(k)
    after = score(out, audio, fps)
    good = after["corr"] >= before["corr"] and after["shut_while_loud"] <= before["shut_while_loud"]
    return (out if good else visemes), before, (after if good else before)


# ---------------------------------------------------------------- after effects
def style_of(slug, style=None):
    st = char(slug).get("styles", {})
    if style: return style
    return "pixel" if "pixel" in st else ("vector" if "vector" in st else "pixel")


def acts_end(acts, x0):
    """When the last of these perform actions ends, as SSMC.perform plays them: a roll starts when the previous one has
    ended and lasts |dx| / speed (at least 0.5 s); a gesture holds, then returns (0.34 s); a mood with hold swaps back."""
    end, x, roll_end = 0.0, x0, 0.0
    for a in sorted(acts, key=lambda a: float(a.get("t", 0) or 0)):
        t, kind = float(a.get("t", 0) or 0), a.get("do")
        if kind in ("roll", "walk") and isinstance(a.get("to"), (int, float)):
            ts = max(t, roll_end); d = max(0.5, abs(a["to"] - x) / float(a.get("speed") or 520))
            roll_end, x = ts + d, a["to"]; end = max(end, roll_end)
        elif kind in ("hop", "react"):
            end = max(end, t + float(a.get("len") or 0.36) + 0.3)
        elif kind == "gesture":
            end = max(end, t + max(float(a.get("hold") or 1.0), 0.5) + 0.8)
        elif kind == "mood":
            end = max(end, t + float(a.get("hold") or 0) + 0.3)
        elif kind == "look":
            end = max(end, t + 0.3)
        elif kind == "say":
            cues = a.get("cues") or []
            if cues:
                c = cues[-1]; end = max(end, float(c["t"] if isinstance(c, dict) else c[0]) + float(a.get("offset") or 0) + 0.2)
    return end


def vector_jsx(slug, emotion="neutral", visemes=None, audio=None, perform=None, comp=None, x=None, y=None, scale=100, at=0.0):
    """ExtendScript that builds a vector character rig (tools/ss_mascot.jsx) and performs its actions."""
    acts = list(perform or [])
    if visemes: acts.append({"do": "say", "cues": visemes, "offset": at})
    if emotion and emotion != "neutral": acts.insert(0, {"do": "mood", "t": at, "name": emotion})
    path = (ROOT / "library/characters" / slug / "character.json").as_posix()
    dur = max([4.0] + [(visemes[-1]["t"] + at + 1.0) if visemes else 0] + [acts_end(acts, 960.0 if x is None else float(x)) + 1.0])
    return f"""
var f = new File({json.dumps(path)}); f.encoding = "UTF-8"; f.open("r"); var CH = eval("(" + f.read() + ")"); f.close();
var CN = {json.dumps(comp)}, c = null, AUDIO = {json.dumps(str(audio).replace(chr(92), '/') if audio else None)};
if (CN) {{ for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i) instanceof CompItem && app.project.item(i).name === CN) c = app.project.item(i); }}
if (!c) {{ var nm = CN || ("CHAR__" + CH.slug + " · vector"); for (var k = 1; k <= app.project.numItems; k++) if (app.project.item(k) instanceof CompItem && app.project.item(k).name === nm) c = app.project.item(k);
  if (!c) c = app.project.items.addComp(nm, 1920, 1080, 1, {dur:.3f}, 24); }}
if (c.duration < {dur:.3f}) c.duration = {dur:.3f};
app.beginUndoGroup("Motion DNA character " + CH.slug);
try {{
var rig = SSMC.build(c, CH, {{x: {json.dumps(x)}, y: {json.dumps(y)}, scale: {scale}}});
var r = SSMC.perform(rig.root, CH, {json.dumps(acts)});
if (AUDIO) {{ var file = new File(AUDIO), it = null; for (var j = 1; j <= app.project.numItems; j++) {{ var q = app.project.item(j); if (q instanceof FootageItem && q.file && q.file.fsName === file.fsName) it = q; }}
  if (!it) it = app.project.importFile(new ImportOptions(file)); var A = c.layers.add(it); A.name = "Voice · " + CH.name; A.startTime = {at}; A.moveToEnd(); }}
var qa = SSMC.check(rig.root, CH, 0, c.duration - c.frameDuration);
return c.name + " · " + rig.name + " (" + rig.layers.length + " layers) · " + r + " · QA " + qa.toSource();
}} finally {{ app.endUndoGroup(); }}
"""


def ae_jsx(slug, emotion="neutral", visemes=None, audio=None, scale=6, at=None, dur=None):
    d = kit_dir(slug); meta = json.loads((d / "kit.json").read_text(encoding="utf-8"))
    dur = dur or ((visemes[-1]["t"] + 1.0) if visemes else 4.0)
    return f"""
var KIT = {json.dumps(str(d).replace(chr(92), '/'))}, META = {json.dumps(meta)}, EMO = {json.dumps(emotion)}, VIS = {json.dumps(visemes or [])};
var AUDIO = {json.dumps(str(audio).replace(chr(92), '/') if audio else None)}, S = {scale}, DUR = {dur:.3f};
function imp(f) {{ var file = new File(f); for (var i = 1; i <= app.project.numItems; i++) {{ var it = app.project.item(i); if (it instanceof FootageItem && it.file && it.file.fsName === file.fsName) return it; }} return app.project.importFile(new ImportOptions(file)); }}
var name = "CHAR__" + META.slug;
var c = null;   // rebuilt in place, so scenes that already use it keep it
for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i) instanceof CompItem && app.project.item(i).name === name) c = app.project.item(i);
if (c) {{ for (var j = c.numLayers; j >= 1; j--) c.layer(j).remove(); c.duration = DUR; }} else c = app.project.items.addComp(name, META.w * S, META.h * S, 1, DUR, {FPS});
function layer(file, nm) {{ var L = c.layers.add(imp(KIT + "/" + file)); L.name = nm; L.quality = LayerQuality.DRAFT;   // draft = nearest neighbour: crisp pixels
  L.property("ADBE Transform Group").property("ADBE Scale").setValue([S * 100, S * 100]); L.property("ADBE Transform Group").property("ADBE Position").setValue([c.width / 2, c.height / 2]); return L; }}
for (var e = 0; e < META.emotions.length; e++) {{ var B = layer("body_" + META.emotions[e] + ".png", "Body · " + META.emotions[e]); B.enabled = META.emotions[e] === EMO; }}
var M = {{}};
for (var v = 0; v < META.visemes.length; v++) {{ var k = META.visemes[v]; if (k === "X") continue; M[k] = layer("mouth_" + k + ".png", "Mouth · " + k); M[k].moveToBeginning();
  var op = M[k].property("ADBE Transform Group").property("ADBE Opacity"); op.setValueAtTime(0, 0); op.setInterpolationTypeAtKey(1, KeyframeInterpolationType.HOLD); }}
for (var j = 0; j < VIS.length; j++) for (var k2 in M) {{ var o = M[k2].property("ADBE Transform Group").property("ADBE Opacity"); var idx = o.addKey(VIS[j].t); o.setValueAtKey(idx, VIS[j].v === k2 ? 100 : 0); o.setInterpolationTypeAtKey(idx, KeyframeInterpolationType.HOLD); }}
if (AUDIO) {{ var A = c.layers.add(imp(AUDIO)); A.name = "Voice"; A.moveToEnd(); }}
c.comment = "Motion DNA character: " + META.name + " (" + EMO + "), lipsync " + VIS.length + " keys";
return name + " · " + VIS.length + " mouth keys";
"""


def ae(slug, emotion="neutral", audio=None, text="", scale=6, style=None, perform=None, comp=None, x=None, y=None, at=0.0):
    sys.path.insert(0, str(ROOT / "tools/mcp")); import ss_motion_mcp as m
    if style_of(slug, style or ("vector" if perform else None)) == "vector":
        audio = pathlib.Path(audio).resolve() if audio else None
        vis = fit(lipsync(audio, text), audio)[0] if audio else []
        sc = scale if scale and scale != 6 else 100   # 6 is the pixel default (sprite upscale); a vector rig is 100 %
        return m.run_jsx(vector_jsx(slug, emotion, vis, audio, perform, comp, x, y, sc, at), timeout=300, includes=("ss_presets.jsx", "ss_mascot.jsx"))
    if not (kit_dir(slug) / "kit.json").exists(): export(slug)
    audio = pathlib.Path(audio).resolve() if audio else None   # After Effects needs a full path
    vis = fit(lipsync(audio, text), audio)[0] if audio else []
    out = m.run_jsx(ae_jsx(slug, emotion, vis, audio, scale), timeout=300, includes=())
    return out + ("\nperform was not applied: the pixel style has one body layer; use style vector to act." if perform else "")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("arg"); ap.add_argument("--text", default="")
    ap.add_argument("--audio"); ap.add_argument("--emotion", default="neutral"); ap.add_argument("--out")
    ap.add_argument("--score", action="store_true"); ap.add_argument("--perform"); ap.add_argument("--comp"); ap.add_argument("--style")
    a = ap.parse_args()
    if a.cmd == "export": print(export(a.arg))
    elif a.cmd == "figma": print(figma(a.arg))
    elif a.cmd == "lipsync":
        v = lipsync(a.arg, a.text); s = json.dumps(v, indent=1)
        (pathlib.Path(a.out).write_text(s) if a.out else print(s))
        if a.score:
            v2, b, f2 = fit(v, a.arg)
            print(json.dumps({"raw": b, "fitted": f2}))
            if a.out: pathlib.Path(a.out).write_text(json.dumps(v2, indent=1))
    elif a.cmd == "ae":
        acts = json.loads(pathlib.Path(a.perform).read_text(encoding="utf-8")) if a.perform else None
        print(ae(a.arg, a.emotion, a.audio, a.text, style=a.style, perform=acts, comp=a.comp))
