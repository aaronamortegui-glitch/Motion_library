#!/usr/bin/env python3
"""Motion DNA MCP server: lets Claude (or any MCP client) browse the library and drive After Effects.

No dependencies (Python 3 standard library). Speaks MCP over stdio (JSON-RPC 2.0, one message per line) and talks to
After Effects through the repo's file bridge (tools/ss_bridge.jsx polls bridge/inbox and writes bridge/outbox).
The bridge starts by itself when the Motion DNA panel loads in AE (see tools/install_panel.ps1); if it is not running,
the server starts it the same way tools/bridge.sh does.

Registered for Claude Code in .mcp.json at the repo root. Manual run (for debugging): python tools/mcp/ss_motion_mcp.py
"""
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ss_ae_ops  # noqa: E402  project-level AE operations (KumoAE / MotionMaxxing ideas)
import ss_production  # noqa: E402  production flow: gates, rounds, pre-render checklist (tools/production.py)

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
TOOLS = ROOT / "tools"
BRIDGE = pathlib.Path(os.environ["MDNA_BRIDGE"]) if os.environ.get("MDNA_BRIDGE") else ROOT / "bridge"   # a worktree: point at the clone AE polls
INBOX, OUTBOX = BRIDGE / "inbox", BRIDGE / "outbox"
IS_MAC = sys.platform == "darwin"
AE_YEAR = re.compile(r"Adobe After Effects (20\d\d)")


def win_afterfx():
    """AfterFX.exe of the After Effects that is running (2025, 2026 and 2027 can sit side by side), else the newest one
    installed. SS_AFTERFX overrides. Never a fixed version: a machine with only the newest AE must work too."""
    if os.environ.get("SS_AFTERFX"):
        return os.environ["SS_AFTERFX"]
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-Process AfterFX -ErrorAction SilentlyContinue | Select-Object -First 1).Path"],
                             capture_output=True, text=True, timeout=15).stdout.strip()
        if out and pathlib.Path(out).exists():
            return out
    except Exception:
        pass
    found = sorted(pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files"), "Adobe").glob("Adobe After Effects 20*/Support Files/AfterFX.exe"),
                   key=lambda f: int(AE_YEAR.search(str(f)).group(1)))
    if not found:
        raise RuntimeError("After Effects not found under Program Files/Adobe: install it, or set SS_AFTERFX to AfterFX.exe")
    return str(found[-1])



def mac_app():
    """The After Effects that is running (2025, 2026 and 2027 can be installed together), else the newest one installed."""
    if os.environ.get("SS_AE_APP"):
        return os.environ["SS_AE_APP"]
    try:
        out = subprocess.run(["pgrep", "-fl", "Adobe After Effects 20[0-9]+.app/Contents/MacOS/"], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r"(Adobe After Effects 20\d\d)\.app", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    apps = sorted(p.name for p in pathlib.Path("/Applications").glob("Adobe After Effects 20*") if AE_YEAR.search(p.name))
    return apps[-1] if apps else "Adobe After Effects"
PROTOCOL = "2025-06-18"


# ---------------------------------------------------------------- bridge
def ae_running():
    try:
        if IS_MAC:
            return subprocess.run(["pgrep", "-f", "Adobe After Effects 20[0-9]+.app/Contents/MacOS/"], capture_output=True, timeout=10).returncode == 0
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq AfterFX.exe"], capture_output=True, text=True, timeout=10).stdout
        return "afterfx" in out.lower()
    except Exception:
        return False


def start_bridge_script(path):
    if IS_MAC:   # AE's AppleScript dictionary: DoScriptFile runs a .jsx in the running app
        subprocess.Popen(["osascript", "-e", f'tell application "{mac_app()}" to DoScriptFile "{path}"'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen([win_afterfx(), "-s", f"$.evalFile(new File('{path}'))"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


ANSWERED = {"at": 0.0}   # when AE last answered a job: while it answers, skip the process check (tasklist costs ~0.8 s)


def ensure_bridge():
    ensure_watchdog()
    marker = OUTBOX / "_bridge_started.txt"
    beat = OUTBOX / "_panel_beat.txt"   # the Motion DNA panel runs the jobs while it is open (tools/ss_bridge.jsx)
    try:
        if time.time() - beat.stat().st_mtime < 10:
            return
    except OSError:
        pass
    try:   # the panel ran the jobs but has closed: start the timed bridge
        if marker.read_text(encoding="utf-8", errors="replace").startswith("panel"):
            marker.unlink(missing_ok=True)
    except OSError:
        pass
    if time.time() - ANSWERED["at"] < 60 and marker.exists():
        return
    if not ae_running():
        marker.unlink(missing_ok=True)
        raise RuntimeError("After Effects is not running. Open it (with the Motion DNA panel docked the bridge starts by itself).")
    if not marker.exists():
        if os.environ.get("MDNA_BRIDGE"):   # this clone's bridge would watch its own folder, not MDNA_BRIDGE
            raise RuntimeError(f"No bridge answers in {BRIDGE}: dock the Motion DNA panel in After Effects (it serves that clone's bridge)")
        start_bridge_script((TOOLS / "ss_bridge.jsx").as_posix())
        for _ in range(60):
            if marker.exists():
                break
            time.sleep(0.5)


WATCHDOG = {"started": False}


def ensure_watchdog():
    """Starts tools/ae_dialogs.ps1 -Watch once (hidden; it keeps one copy per user): it closes AE's safe dialogs
    (Crash Repair, old auto-save recovery, script alerts) and flags a frozen AE, so Claude is not left waiting."""
    if IS_MAC or WATCHDOG["started"]:
        return
    WATCHDOG["started"] = True
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File",
                          str(TOOLS / "ae_dialogs.ps1"), "-Watch"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, creationflags=0x08000000 | 0x00000200)   # no window, own process group: outlives the MCP call
    except Exception:
        pass


def ae_hung():
    try:
        return (OUTBOX / "_ae_hung.txt").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def ae_dialogs(dismiss=True):
    """Lines from tools/ae_dialogs.ps1: the dialogs AE has open (they block every script) and what was pressed."""
    if IS_MAC:
        return []
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(TOOLS / "ae_dialogs.ps1")] +
                             (["-Dismiss"] if dismiss else []), capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return []
    return [l.strip() for l in out.splitlines() if l.strip() and l.strip() not in ("no dialog", "AE not running")]


def wait_answer(out, timeout):
    """Waits for the bridge's answer. When AE goes quiet, a dialog is usually blocking it: the safe ones (script
    alerts, Crash Repair > Continue, Can't find your project) are closed and the wait goes on; others are reported."""
    step, waited, checked = 0.05, 0.0, False
    while waited < timeout:
        if out.exists():
            return True
        if not checked and waited >= min(15, timeout / 2):
            checked = True
            if any("pressed" in l for l in ae_dialogs()):
                checked = False   # closed one: look again later if AE is still quiet
                waited = max(0.0, waited - 15)
        time.sleep(step)
        waited += step
    return out.exists()


def open_dialogs():
    hung = ae_hung()
    if hung:
        return hung
    lines = ae_dialogs(dismiss=False)
    if not lines:
        return ""
    return "After Effects is blocked by: " + "; ".join(lines) + "."


def run_jsx(body, timeout=180, includes=("ss_presets.jsx", "ss_assets.jsx")):
    """Runs ExtendScript in AE. `body` is the inside of a function: use `return` for the result."""
    ensure_bridge()
    INBOX.mkdir(parents=True, exist_ok=True)
    name = f"{time.time_ns()}_mcp"
    job = TOOLS / f"_mcp_{name}.jsx"
    started = OUTBOX / f"{name}.started"   # the job's first act: tells a timed-out job that AE began from one it never ran
    late = False
    head = "".join(f'#include "{i}"\n' for i in includes)
    job.write_text(head + f'try {{ var mdnaS = new File({json.dumps(started.as_posix())}); mdnaS.open("w"); mdnaS.close(); }} catch (mdnaE) {{}}\n'
                   "(function () {\n" + body + "\n})();\n", encoding="utf-8")
    stub = INBOX / f"{name}.jsx"
    try:
        part = INBOX / f"{name}.part"   # renamed into place: the bridge only picks up whole .jsx requests
        part.write_text(f'$.evalFile(new File("{job.as_posix()}"));\n', encoding="utf-8")
        os.replace(part, INBOX / f"{name}.jsx")
        out = OUTBOX / f"{name}.txt"
        if not wait_answer(out, timeout):
            ANSWERED["at"] = 0.0   # check the process again next time
            if started.exists():   # AE is running it: keep it, job_result reads the answer when it comes
                late = True
                (OUTBOX / f"{name}.late").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
                what = (f"AE started the job and is still running it (job_id {name}): read its answer later with "
                        "job_result; do not send the same change again before that, or it is applied twice.")
            else:   # never started: take it off the queue so it cannot run later (a retry would apply it twice)
                stub.unlink(missing_ok=True)
                time.sleep(0.5)   # AE may have picked it up between the check and the removal
                late = started.exists() or out.exists()
                what = ("AE picked the job up as it timed out (job_id " + name + "): read its answer later with job_result; do not "
                        "send the same change again before that." if late else
                        "The job never started and was taken off the queue: nothing changed, it is safe to try again.")
                if late:
                    (OUTBOX / f"{name}.late").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
            raise RuntimeError(open_dialogs() + " "
                               f"No answer from After Effects in {timeout}s. {what} Something in AE is blocking scripts: its Home "
                               "screen (close it or open a project), a dialog or a render. On a new AE version, also tick "
                               "Preferences > Scripting & Expressions > Allow Scripts to Write Files and Access Network.")
        ANSWERED["at"] = time.time()
        size = -1   # the file appears when AE opens it: read it once its size stops changing (a busy AE can take seconds to write it)
        for _ in range(1000):
            now = out.stat().st_size
            if now and now == size:
                break
            size = now
            time.sleep(0.03)
        text = out.read_text(encoding="utf-8", errors="replace")
        status, _, rest = text.partition("\n")
        if not status.startswith("OK"):
            raise RuntimeError(text.strip())
        return rest.strip()
    finally:
        if not late:   # a job AE started but did not finish in time stays until job_result reads its answer (ss_ae_ops.py)
            job.unlink(missing_ok=True)
            started.unlink(missing_ok=True)


def js(s):
    return json.dumps(s)


COMP_JS = """
function findComp(name) {
    if (!name) { var a = app.project.activeItem; if (a instanceof CompItem) return a; throw new Error("No active comp: open one or pass comp"); }
    for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name === name) return it; }
    throw new Error("Comp not found: " + name);
}
function findLayers(c, names) {
    var out = [];
    if (names && names.length) { for (var i = 0; i < names.length; i++) { var L = c.layer(names[i]); if (!L) throw new Error("Layer not found: " + names[i]); out.push(L); } }
    else for (var j = 0; j < c.selectedLayers.length; j++) out.push(c.selectedLayers[j]);
    if (!out.length) throw new Error("No layers: select layers in the comp or pass layers");
    return out;
}
"""


# ---------------------------------------------------------------- library (no AE needed)
def lib_presets():
    lib = json.loads((ROOT / "library" / "library.json").read_text(encoding="utf-8"))["presets"]
    rec = json.loads((ROOT / "library" / "recipes.json").read_text(encoding="utf-8"))
    rec = rec.get("recipes", rec) if isinstance(rec, dict) else rec
    energy = {"s": "soft", "m": "medium", "d": "dynamic"}
    out = [{"name": p["name"], "kind": p["kind"], "family": p.get("family", "own"), "channels": p["channels"], "energy": p["energy"], "use": p["use"]} for p in lib]
    out += [{"name": r["id"], "kind": "recipe", "family": "recipe", "channels": " & ".join(r.get("channels", [])),
             "energy": energy.get(r.get("energy"), r.get("energy")), "use": "measured reference"} for r in rec]
    return out


def kind_of(name):
    for p in lib_presets():
        if p["name"] == name:
            return p["kind"]
    raise RuntimeError(f"Unknown preset: {name}. Use list_presets.")


# ---------------------------------------------------------------- tools
def t_list_presets(kind=None, energy=None, family=None, query=None):
    q = (query or "").lower()
    rows = [p for p in lib_presets()
            if (not kind or p["kind"] == kind) and (not energy or p["energy"] == energy) and (not family or p["family"] == family)
            and (not q or q in (p["name"] + " " + p["channels"] + " " + p["use"]).lower())]
    return "\n".join(f'{p["kind"]}|{p["name"]}|{p["channels"]}|{p["energy"]}|{p["use"]}' for p in rows) or "no match"


def t_list_packs():
    packs = json.loads((ROOT / "library" / "packs.json").read_text(encoding="utf-8"))["packs"]
    return "\n".join(f'{p["name"]} ({p["energy"]} {p.get("energy_range", "")}, tones {"/".join(p.get("tones", []))}, curve {p.get("curve", "per preset")}, '
                     f'transition {p.get("transition", "-")}, stagger {p.get("stagger", 3)}f): {p["desc"]} · ' +
                     ", ".join(f'{k}={v.get("text") or v.get("motion")}{"+" + v["fx"] if v.get("fx") else ""}' for k, v in p["roles"].items())
                     for p in packs)


# ---------------------------------------------------------------- brand profiles (library/brands, tools/brand.py)
sys.path.insert(0, str(ROOT / "tools"))
import brand as _brand  # noqa: E402


def t_list_brands():
    bs = _brand.all_brands()
    if not bs:
        return "No brand profiles yet. Create one with add_brand_note after `python tools/brand.py new <slug> --name ...`."
    return "\n".join(f"{b['slug']}: {b['name']} · style {b['feel']['style']} · curve {b['feel'].get('curve') or '-'} · tones "
                     f"{'/'.join(b['feel']['tones'])} · energy {b['feel']['energy']} · {len(b['rules'])} rules · {b['_where']}" for b in bs)


def t_get_brand(slug):
    return _brand.digest(slug)


def t_add_brand_note(slug, rule, category=None, why="", project="", by=""):
    # no category given: read it from the note's words (the review round needs the kind right), else layout as before
    r = _brand.note(slug, rule, category or ss_production.PF.guess_kind(rule) or "layout", why, project, by)
    return f"saved rule {r['id']} ({r['category']}) in {_brand.path(slug).as_posix()}: {r['rule']}" + \
        ss_production.note_hook(slug, rule, category or ss_production.PF.guess_kind(rule), project, by)   # also into the production's open review round


def t_apply_brand(slug, comp=None, layers=None, phase="both", marker_timing=True, duration=1.0, intensity=1.0, existing="modify"):
    b = _brand.load(slug)
    f, mo = b["feel"], b.get("motion") or {}
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), names = {js(layers or [])}, ls = null;
if (names.length) ls = findLayers(c, names);
SSP.markerTiming({str(bool(marker_timing)).lower()}); {tune_js(duration, intensity, ease=f.get("curve"))}
app.beginUndoGroup("Motion DNA brand (MCP): {b['name']}");
var r, tm = []; try {{ r = SSP.applyPack(c, {js(f['style'])}, ls, {js(phase)}, {js(existing)});
  tm = SSP.brandTiming(c, ls, {js(mo.get('timing') or [])}, {js(mo.get('curves') or [])}); }} finally {{ SSP.markerTiming(false); SSP.tune(); app.endUndoGroup(); }}
return "{b['name']}: style " + {js(f['style'])} + " with curve " + {js(f.get('curve') or 'of the style')} + "\\n" + (r.length ? r.join("\\n") : "No layers matched") +
  (tm.length ? "\\nBrand timing:\\n" + tm.join("\\n") : "");""") + \
        "\nThe brand's own timing is applied where its entries name a layer or role. Check its motion rules (get_brand) on a rendered frame, then run check_layout."


def t_solid_transition(look=None, type=None, at_s=None, comp=None, colors=None, brand=None, dur=None, duration=None, ease_in=None, ease_out=None,
                       count=None, angle=None, stagger=None, order=None, cols=None, outgoing=None, incoming=None, energy=None, tone=None,
                       shape=None, edge=None, steps=None, position=None, rot=None, torn=None):
    """Flat 2D transition from solids and masks (tools/ss_transitions.jsx). No look/type: list the named looks."""
    lib = json.loads((ROOT / "library" / "transitions.json").read_text(encoding="utf-8"))["transitions"]
    if not look and not type:
        rows = [t for t in lib if (not energy or t["energy"][0] <= energy <= t["energy"][1]) and (not tone or tone in t["tones"])]
        return "\n".join(f"{t['name']} ({t['type']}{', clip to clip' if t.get('clip_to_clip') else ''}, {t['dur']} · {' → '.join(t['curves'])}, energy {t['energy'][0]}-{t['energy'][1]}, {'/'.join(t['tones'])}): {t['use']}"
                         for t in rows) or "no look matches; types: wipe, bars, blinds, split, interleave, stack, iris, diamond, grid"
    if not colors and brand:
        colors = [v for v in (_brand.load(brand).get("identity", {}).get("colors") or {}).values() if str(v).startswith("#")][:3] or None
    o = {k: v for k, v in dict(colors=colors, dur=dur, duration=duration, ease_in=ease_in, ease_out=ease_out, count=count, angle=angle, stagger=stagger, order=order,
                               cols=cols, outgoing=outgoing, incoming=incoming, shape=shape, edge=edge, steps=steps, position=position, rot=rot, torn=torn).items() if v is not None}
    at = "c.time" if at_s is None else str(float(at_s))
    call = f"SST.recipe(c, {js(look)}, {at}, {js(o)})" if look else f"SST.add(c, {js(type)}, {at}, {js(o)})"
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA solid transition");
var ctrl; try {{ ctrl = {call}; }} finally {{ app.endUndoGroup(); }}
if (typeof ctrl === "string") return ctrl + " (clip to clip: both layers are trimmed at the cut and keyed with token curves)";
if (/^TR . (portal|Shape Portal|torn|Torn)/.test(ctrl.name))
  return ctrl.name + ": grows from " + ctrl.inPoint.toFixed(2) + " s and owns the frame at " + {at} + " s (Progress 100). Edit Color 1-2 on the controller; " +
    "portal: Ease In (token curve), Edge and End scale; torn paper: the Progress keys (eased on the token curve) and Steps fps.";
return ctrl.name + ": covers the frame at " + {at} + " s (Progress 50), from " + ctrl.inPoint.toFixed(2) + " to " + ctrl.outPoint.toFixed(2) +
  " s. Edit Direction, Stagger, Ease In / Ease Out (token curves) and Color 1-3 on the controller.";""", includes=("ss_presets.jsx", "ss_behaviors.jsx", "ss_looks.jsx", "ss_transitions.jsx")) + \
        ("" if outgoing or incoming or shape or torn or (look or "").lower() in ("shape portal", "torn paper") else "\nPlace it on a cut: the clip below should change at that time (or pass outgoing/incoming to trim them).")


def _brand_colors(brand):
    b = _brand.load(brand)
    return [v for v in (b.get("identity", {}).get("colors") or {}).values() if str(v).startswith("#")]


def t_add_element(kind, text=None, sub=None, layer=None, point=None, comp=None, t=None, out=None, colors=None, brand=None,
                  size=None, position=None, padding=None, radius=None, text_preset=None, items=None, value=None, start=None,
                  style=None, mode=None, outline=None, slot=None, click=None, pressed=None, prefix=None, suffix=None, decimals=None, width=None, pressed_box=None, logo=None,
                  palette=None, hold=None, swap=None, beat=None, speed=None, count=None, ink=None, strobe=None, times=None, fields=None, flash=None, lead=None, pairs=None, italic=None, end=None, extend=None, stroke=None):
    """Self-sizing graphic elements (tools/ss_elements.jsx): label, lower_third, title, underline, highlight, callout."""
    cols = {}
    if colors:
        cols = dict(zip(("box", "accent", "text"), colors))
    elif brand:
        b = _brand.load(brand); vals = [v for v in (b.get("identity", {}).get("colors") or {}).values() if str(v).startswith("#")]
        cols = dict(zip(("box", "accent", "text"), vals[:3]))
        f = b.get("identity", {}).get("fonts") or {}
    PALETTE_KINDS = ("oversize", "word_cuts", "bento", "masonry", "count_drop")
    if kind in PALETTE_KINDS and not palette:   # palette pieces take every colour: the list given, or all the brand's colours
        palette = colors or (_brand_colors(brand) if brand else None)
    o = {k: v for k, v in dict(t=t, out=out, colors=cols or None, size=size, position=position, padding=padding, radius=radius,
                               textPreset=text_preset, style=style, mode=mode, outline=outline, slot=slot, click=click, prefix=prefix,
                               suffix=suffix, decimals=decimals, width=width, pressedBox=pressed_box, items=items if kind in ("cursor", "bento", "count_drop") else None, sub=sub if kind == "selection" else None, logo=str((ROOT / logo).as_posix()) if logo and not pathlib.Path(logo).is_absolute() else logo, layer=layer if kind == "media" else None,
                               palette=palette if kind in PALETTE_KINDS else None, hold=hold, swap=swap, beat=beat, speed=speed, count=count, ink=ink, strobe=strobe,
                               value=value if kind == "count_drop" else None).items() if v is not None}
    if brand and colors is None:
        fonts = {k: [f[k]] for k in ("title", "text") if f.get(k)}
        if f.get("accent"): fonts["display"] = [f["accent"]]
        if fonts: o["fonts"] = fonts
    at = "c.time" if t is None else None
    if at: o_js = js(o)[:-1] + (", " if o else "") + '"t": c.time}'
    else: o_js = js(o)
    end_o = js(dict(o, t=t, text=text or "Motion DNA", **({"tagline": sub} if sub else {}), **({"layout": "horizontal"} if style == "horizontal" else {}))) if t is not None else js(dict(o, text=text or "Motion DNA", **({"tagline": sub} if sub else {}), **({"layout": "horizontal"} if style == "horizontal" else {})))[:-1] + ', "t": c.time}'
    if kind in ("swap_fields", "sentence_cards", "logo_grid"):   # edit devices: times as options (the cuts / bars of audio_markers)
        ed = {k: v for k, v in dict(t=t, out=out, colors=cols or None, size=size, position=position, fields=fields, flash=flash, lead=lead, pairs=pairs,
                                    italic=italic, end=end, extend=extend, stroke=stroke, hold=hold, style=style, fonts=o.get("fonts"),
                                    text=text if kind == "swap_fields" else None, layer=layer if kind == "swap_fields" else None).items() if v is not None}
        if kind == "sentence_cards" and not items:
            items = (text or "Motion with its own DNA").split()
        o_js = js(ed) if t is not None or times else js(ed)[:-1] + (", " if ed else "") + '"t": c.time}'
    calls = {"label": f"SSE.label(c, {js(text)}, {o_js})",
             "swap_fields": f"SSE.swapFields(c, {js(times or [])}, {o_js})",
             "sentence_cards": f"SSE.sentenceCards(c, {js(items or [])}, {js(times or [])}, {o_js})",
             "logo_grid": f"SSE.logoGrid(c, {js(layer)}, {o_js})", "lower_third": f"SSE.lowerThird(c, {js(text)}, {js(sub)}, {o_js})",
             "title": f"SSE.title(c, {js(text)}, {js(sub)}, {o_js})", "underline": f"SSE.underline(c, {js(layer)}, {o_js})",
             "highlight": f"SSE.highlight(c, {js(layer)}, {o_js})", "callout": f"SSE.callout(c, {js(text)}, {js(point or [0, 0])}, {o_js})",
             "counter": f"SSE.counter(c, {js(start or 0)}, {js(value if value is not None else 100)}, {o_js})", "timer": f"SSE.timer(c, {js(value or 0)}, {o_js})",
             "price_tag": f"SSE.priceTag(c, {js(text)}, {js(sub)}, {o_js})", "handle": f"SSE.handle(c, {js(text)}, {o_js})",
             "bubble": f"SSE.bubble(c, {js(text)}, {o_js})", "sticker": f"SSE.sticker(c, {js(text)}, {o_js})",
             "quote": f"SSE.quote(c, {js(text)}, {js(sub)}, {o_js})", "list": f"SSE.list(c, {js(items or [])}, {o_js})",
             "progress": f"SSE.progress(c, {js(value if value is not None else 70)}, {o_js})", "button": f"SSE.button(c, {js(text)}, {js(pressed)}, {o_js})",
             "kinetic": f"SSE.kinetic(c, {js(items or [])}, {o_js})", "tiles": f"SSE.tiles(c, {js(text)}, {o_js})",
             "text_box": f"SSE.textbox(c, {js(text)}, {js(sub)}, {o_js})", "media": f"SSE.media(c, {js(text)}, {o_js})",
             "scale_title": f"SSE.scaleTitle(c, {js(text)}, {js(sub)}, {o_js})", "cinematic": f"SSE.cinematic(c, {js(text)}, {o_js})",
             "chat": f"SSE.chat(c, {js(text)}, {o_js})", "rating": f"SSE.rating(c, {js(value if value is not None else 5)}, {o_js})",
             "ring": f"SSE.ring(c, {js(value if value is not None else 70)}, {o_js})",
             "cursor": f"SSE.cursor(c, {js(text or 'Dana')}, {o_js})", "selection": f"SSE.selection(c, {js(text or 'Frame 1')}, {o_js})",
             "end_card": f"SSE.endCard(c, {end_o})",
             "oversize": f"SSE.oversize(c, {js(text or 'motion')}, {o_js})", "word_cuts": f"SSE.wordCuts(c, {js(items or [])}, {o_js})",
             "bento": f"SSE.bento(c, {o_js})", "masonry": f"SSE.masonry(c, {o_js})", "count_drop": f"SSE.countDrop(c, {js(layer)}, {o_js})",
             "glass_card": f"{{name: SSL.glassCard(c, {js(text)}, {js(sub)}, {o_js}), inPoint: c.time, outPoint: c.duration}}"}
    if kind not in calls:
        return "unknown kind: " + kind + " (" + ", ".join(calls) + ")"
    if kind in ("underline", "highlight") and not layer:
        return kind + " needs layer: the name of an existing text layer"
    if kind == "callout" and not point:
        return "callout needs point: [x, y] in comp pixels"
    knobs = {"swap_fields": "Field 1-n colours, Flash %, Flash, Box/Text colours, Reveal; move its markers to retime the swaps",
             "sentence_cards": "Field n / Word n colours, Fit %; move the layers to retime the cards",
             "logo_grid": "Stroke, Guides %, Reveal, Box/Accent colours"}.get(kind, "Reveal, Padding X/Y, Radius, Gap, Box/Accent/Text colours")
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA element: {kind}");
var ctrl; try {{ ctrl = {calls[kind]}; }} finally {{ app.endUndoGroup(); }}
return ctrl.name + " built (" + ctrl.inPoint.toFixed(2) + "-" + ctrl.outPoint.toFixed(2) + " s). Restyle it on the controller: {knobs}.";""",
                   includes=("ss_presets.jsx", "ss_shapes.jsx", "ss_behaviors.jsx", "ss_looks.jsx", "ss_elements.jsx")) + "\nCheck it with render_frame and check_layout (text must not touch other objects)."


def t_add_shape(kind, comp=None, t=None, out=None, position=None, size=None, stroke=None, style=None, anim=None, ease=None, dur=None,
                colors=None, brand=None, count=None, loop=None, spread=None, angle=None, mirror=None, item=None, hold=None):
    """Animated shape primitives, lines and AC Shape-Elements families (tools/ss_shapes.jsx)."""
    cols = colors or ((_brand_colors(brand)[1:3] or None) if brand else None)
    o = {k: v for k, v in dict(t=t, out=out, position=position, size=size, stroke=stroke, style=style, anim=anim, ease=ease, dur=dur, colors=cols,
                               count=count, loop=loop, spread=spread, angle=angle, mirror=mirror, item=item, hold=hold).items() if v is not None}
    o_js = js(o) if t is not None else js(o)[:-1] + (", " if o else "") + '"t": c.time}'
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA shape: {kind}");
var L; try {{ L = SSS.add(c, {js(kind)}, {o_js}); }} finally {{ app.endUndoGroup(); }}
return L.name + " (" + L.comment.replace("SS shape: ", "") + "), in at " + L.inPoint.toFixed(2) + " s. Controls on the layer: Reveal, Size, Stroke, Color 1/2.";""",
                   includes=("ss_presets.jsx", "ss_behaviors.jsx", "ss_shapes.jsx"))


def t_move(move, layers=None, comp=None, phase="in", t=None, dur=None, ease=None, axis=None, edge=None, direction=None, origin=None,
           distance=None, angle=None, fade=None, uniform=None):
    """Parametric 2D/3D entrances and exits (tools/ss_moves.jsx): flip, hinge, orbit, fly, tumble, grow_edge, squash."""
    o = {k: v for k, v in dict(dur=dur, ease=ease, axis=axis, edge=edge, direction=direction, distance=distance, angle=angle, fade=fade,
                               uniform=uniform, **({"from": origin} if origin else {})).items() if v is not None}
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers or [])}), r = [];
app.beginUndoGroup("Motion DNA move: {move}");
try {{ for (var i = 0; i < ls.length; i++) r.push(SSMV.apply(ls[i], {js(move)}, {js(phase)}, {js(t)}, {js(o)})); }} finally {{ app.endUndoGroup(); }}
return r.join("\\n");""", includes=("ss_presets.jsx", "ss_keyframes.jsx", "ss_moves.jsx"))


def t_animate_text(layers=None, comp=None, unit="chars", channels=None, mode=None, order=None, phase="in", t=None, dur=None, ease=None,
                   spread=None, amount=None, color=None, mask=None, typewriter=None, cps=None, cursor=None, font_swap=None,
                   settle=None, stagger=None, step=None, fonts=None):
    """Per-character / word / line text animation on token curves (tools/ss_text.jsx), a typewriter with a cursor, or a font swap."""
    if font_swap:
        o = {k: v for k, v in dict(t=t, settle=settle, stagger=stagger, step=step, fonts=fonts, mode="idle" if font_swap == "idle" else None).items() if v is not None}
        call = f"SSTX.fontSwap(ls[i], {js(o)})"
    elif typewriter:
        o = {k: v for k, v in dict(t=t, cps=cps, cursor=cursor).items() if v is not None}
        call = f"SSTX.typewriter(ls[i], {js(o)})"
    else:
        o = {k: v for k, v in dict(unit=unit, channels=channels or ["fade", "rise"], mode=mode, order=order, phase=phase, t=t, dur=dur, ease=ease,
                                   spread=spread, amount=amount, color=color, mask=mask).items() if v is not None}
        call = f"SSTX.animate(ls[i], {js(o)})"
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers or [])}), r = [];
app.beginUndoGroup("Motion DNA text animation");
try {{ for (var i = 0; i < ls.length; i++) if (ls[i] instanceof TextLayer) r.push({call}); }} finally {{ app.endUndoGroup(); }}
return r.length ? r.join("\\n") : "No text layer among the named or selected layers";""", includes=("ss_text.jsx",))


def t_add_look(kind, comp=None, layer=None, t=None, dur=None, colors=None, brand=None, amount=None, length=None, angle=None, color=None,
               ratio=None, speed=None, count=None, particle_color=None, text=None):
    """Backgrounds, finishing looks, long shadow and glitch (tools/ss_looks.jsx)."""
    cols = colors or (_brand_colors(brand) if brand else None)
    bgs = ("stripes", "dots", "grid", "gradient", "liquid", "topo", "network", "blobs", "mesh", "glass")
    if kind == "repeat":
        o = {k: v for k, v in dict(colors=cols, speed=speed, t=t, angle=angle, layer=layer, text=text).items() if v is not None}
        call = f"var r = SSL.background(c, {js(kind)}, {js(o)}).name;"
    elif kind in bgs:
        o = {k: v for k, v in dict(colors=cols, speed=speed, t=t).items() if v is not None}
        call = f"var r = SSL.background(c, {js(kind)}, {js(o)}).name;"
    elif kind == "long_shadow":
        if not layer: return "long_shadow needs layer"
        o = {k: v for k, v in dict(length=length, angle=angle, color=color or (cols[0] if cols else None)).items() if v is not None}
        call = f"var r = SSL.longShadow(c, {js(layer)}, {js(o)});"
    elif kind == "glitch":
        if not layer: return "glitch needs layer"
        o = {k: v for k, v in dict(t=t, dur=dur, amount=amount).items() if v is not None}
        call = f"var r = SSL.glitch(c, {js(layer)}, {js(o)});"
    else:
        o = {k: v for k, v in dict(colors=cols, amount=amount, ratio=ratio, t=t, dur=dur, count=count, particleColor=particle_color).items() if v is not None}
        call = f"var r = SSL.look(c, {js(kind)}, {js(o)});"
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA look: {kind}");
try {{ {call} }} finally {{ app.endUndoGroup(); }}
return r;""", includes=("ss_presets.jsx", "ss_behaviors.jsx", "ss_looks.jsx"))


def t_add_captions(words=None, words_path=None, srt_path=None, comp=None, style="highlight", size=None, position=None, colors=None, brand=None,
                   box=None, stroke=None, max_chars=None, max_words=None):
    """Captions from word timings ([{w, s, e}], tools/vo_words.py) or an SRT file, styled (tools/ss_text.jsx)."""
    if words_path:
        words = json.loads(pathlib.Path(words_path).read_text(encoding="utf-8"))
    elif srt_path:   # cues → words spread evenly over each cue
        import re
        words = []
        for blk in re.split(r"\n\s*\n", pathlib.Path(srt_path).read_text(encoding="utf-8-sig").strip()):
            ls = blk.strip().splitlines()
            tm = next((x for x in ls if "-->" in x), None)
            if not tm: continue
            def sec(x):
                h, mm, rest = x.strip().replace(",", ".").split(":"); return int(h) * 3600 + int(mm) * 60 + float(rest)
            a, b = [sec(x) for x in tm.split("-->")]
            txt = " ".join(ls[ls.index(tm) + 1:]).split()
            for i, w in enumerate(txt):
                words.append({"w": w, "s": round(a + (b - a) * i / len(txt), 3), "e": round(a + (b - a) * (i + 1) / len(txt), 3)})
    if not words:
        return "give words ([{w, s, e}]), words_path (tools/vo_words.py output) or srt_path"
    c = {}
    if colors: c = dict(zip(("text", "accent", "box"), colors))
    elif brand:
        v = _brand_colors(brand); c = {"text": v[2] if len(v) > 2 else "#FFFFFF", "accent": v[1] if len(v) > 1 else "#D8FF85", "box": v[0] if v else "#000000"}
    o = {k: v for k, v in dict(style=style, size=size, position=position, colors=c or None, box=box, stroke=stroke, maxChars=max_chars, maxWords=max_words).items() if v is not None}
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA captions");
var r; try {{ r = SSTX.captions(c, {js(words)}, {js(o)}); }} finally {{ app.endUndoGroup(); }}
return r;""", includes=("ss_text.jsx",))


def t_add_behavior(behavior=None, target="shape", comp=None, t=None, out=None, at_s=None, layer=None, layers=None, element=None, colors=None,
                   brand=None, count=None, seed=None, origin=None, speed=None, size=None, stroke=None, goo=None, dur=None, ease=None,
                   box=None, amount=None, step=None, ease_in=None, ease_out=None, spread=None):
    """Behaviours (tools/ss_behaviors.jsx): an algorithm drawn into a target. No behavior: list them by family."""
    rows = [b for b in json.loads((ROOT / "library" / "kit.json").read_text(encoding="utf-8"))["items"] if b["kind"] == "behavior"]
    if not behavior:
        return "\n".join(f"{fam} · {b['name']} [targets: {', '.join(b['targets'])}] (energy {b['energy'][0]}-{b['energy'][1]}, {'/'.join(b['tones'])}): {b['use']}"
                         + (f"\n    pairs well with: {'; '.join(b['pairs'])}" if b.get("pairs") else "")
                         for fam in ("fill", "swarm", "physics", "modifier") for b in rows if b.get("family") == fam)
    known = {b["name"]: b for b in rows}
    if behavior not in known:
        return f"unknown behavior: {behavior} ({', '.join(known)})"
    tg = "mask" if target == "text" else target
    if tg not in known[behavior]["targets"]:
        why = (known[behavior].get("avoid") or {}).get(tg)
        return (f"{behavior} does not pass on {target}" + (f" ({why})" if why else "") + f": use one of {', '.join(known[behavior]['targets'])}"
                + (f". Pairs well with: {'; '.join(known[behavior]['pairs'])}" if known[behavior].get("pairs") else ""))
    cols = colors or (_brand_colors(brand) if brand else None)
    o = {k: v for k, v in dict(t=t, out=out, layer=layer, layers=layers, element=element, colors=cols, count=count, seed=seed, origin=origin,
                               speed=speed, size=size, stroke=stroke, goo=goo, dur=dur, ease=ease, box=box, amount=amount, step=step,
                               ease_in=ease_in, ease_out=ease_out, spread=spread).items() if v is not None}
    if tg == "transition":
        at = "c.time" if at_s is None else str(float(at_s))
        o["behavior"] = behavior
        call = (f'var R = SST.add(c, "behavior", {at}, {js(o)});\n'
                f'var r = R.name + ": covers the frame at " + {at} + " s (Progress 50), " + R.inPoint.toFixed(2) + "-" + R.outPoint.toFixed(2) + '
                '" s. Edit Progress, Stagger, Ease In / Ease Out and Color 1-3 on the controller.";')
    else:
        o_js = js(o)[:-1] + (", " if o else "") + '"t": c.time}' if (tg in ("shape", "mask") and t is None) else js(o)
        call = f'var R = SSB.add(c, {js(behavior)}, {js(tg)}, {o_js}); var r = typeof R === "string" ? R : R.name + " (" + R.comment.replace(/^SS [a-z]+: /, "") + ")";'
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA behavior: {behavior} on {target}");
try {{ {call} }} finally {{ app.endUndoGroup(); }}
return r;""", includes=("ss_presets.jsx", "ss_behaviors.jsx", "ss_looks.jsx", "ss_transitions.jsx")) + ("\nCheck it with render_frame." if tg != "layer" else "")


def t_list_kit(kind=None, energy=None, tone=None, query=None):
    """The building blocks beyond presets: elements, shapes, moves, text channels, looks, backgrounds and transitions."""
    kit = json.loads((ROOT / "library" / "kit.json").read_text(encoding="utf-8"))
    rows = []
    for it in kit["items"]:
        if kind and it["kind"] != kind: continue
        if energy and not (it["energy"][0] <= energy <= it["energy"][1]): continue
        if tone and tone not in it["tones"]: continue
        if query and query.lower() not in json.dumps(it).lower(): continue
        rows.append(f"[{it['kind']}] {it['name']} (energy {it['energy'][0]}-{it['energy'][1]}, {'/'.join(it['tones'])}): {it['use']} -> {it['call']}")
    tr = json.loads((ROOT / "library" / "transitions.json").read_text(encoding="utf-8"))["transitions"]
    if not kind or kind == "transition":
        for x in tr:
            if energy and not (x["energy"][0] <= energy <= x["energy"][1]): continue
            if tone and tone not in x["tones"]: continue
            if query and query.lower() not in json.dumps(x).lower(): continue
            rows.append(f"[transition] {x['name']} ({x['type']}, energy {x['energy'][0]}-{x['energy'][1]}, {'/'.join(x['tones'])}): {x['use']} -> solid_transition(look=\"{x['name']}\")")
    return "\n".join(rows) if rows else "no match · kinds: element, shape, move, text, look, background, behavior, transition, gltransition, spring, physics, webfx"


def _tags():
    return json.loads((ROOT / "library" / "tags.json").read_text(encoding="utf-8"))


def t_read_brief(text="", project_dir=None, chose=None):
    import intake   # tools/intake.py (tools/ is on sys.path above)
    if chose:
        if not project_dir:
            return "ERROR: chose needs project_dir (the project folder whose history to update)"
        return "recorded for this project: " + ", ".join(intake.record(project_dir, chose if isinstance(chose, list) else [chose])[-10:])
    return intake.as_text(intake.read_brief(text, project_dir))


def t_list_tags(role=None, target=None, tone=None, energy=None, kind=None):
    """Presets, curves and techniques with their tags, filtered. energy: a level 1-5 the preset's range must include."""
    t, out = _tags(), []
    for p in t["presets"]:
        if role and role not in p["roles"]: continue
        if target and target not in p["targets"]: continue
        if tone and tone not in p["tones"]: continue
        if kind and kind != p["kind"]: continue
        if energy and not (p["energy"][0] <= int(energy) <= p["energy"][1]): continue
        out.append(f'{p["kind"]}|{p["name"]}|roles {"/".join(p["roles"])}|targets {"/".join(p["targets"])}|channels {"/".join(p["channels"])}|'
                   f'dir {p["direction"]}|energy {p["energy"][0]}-{p["energy"][1]}|tones {"/".join(p["tones"])}')
    out.append("# curves: " + "; ".join(f'{c["name"]} ({c["family"]}, energy {c["energy"][0]}-{c["energy"][1]}, {"/".join(c["tones"])})' for c in t["curves"]))
    out.append("# techniques: " + "; ".join(f'{c["name"]} (energy {c["energy"][0]}-{c["energy"][1]}, needs {"/".join(c["needs"]) or "-"})' for c in t["techniques"]))
    out.append(f'# energy scale: {t["energy_scale"]} · tones: {", ".join(t["tones"])} (open vocabulary: add new tones in tools/tag_library.py)')
    return "\n".join(out)


def t_match_reference(profile_path=None, profile_json=None):
    """Compare a reference profile (library/references/_schema.md) with the library: what fits, how to build each move, gaps."""
    import contextlib
    import importlib
    import io
    sys.path.insert(0, str(ROOT / "tools"))
    mr = importlib.import_module("match_reference")
    if profile_json:
        data = json.loads(profile_json) if isinstance(profile_json, str) else profile_json
        path = ROOT / "library" / "references" / f'{data.get("slug") or "reference"}.json'
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        path = pathlib.Path(profile_path)
        if not path.is_absolute():
            path = ROOT / path
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        gaps = mr.main(str(path))
    return buf.getvalue() + f'\n(gaps saved to research/references/{gaps["reference"]}.gaps.json)'


def t_suggest_mix(role="enter", target="title", tones=None, energy=None, avoid=None, limit=5):
    """Ranked combinations move x curve x duration for a layer role/target and a feel (tones, energy 1-5)."""
    t = _tags()
    tones, avoid = tones or [], avoid or []
    e = max(1, min(5, int(energy) if energy else 3))
    timing = t["timing"][str(e)]
    moves = []
    for p in t["presets"]:
        if role not in p["roles"] or target not in p["targets"] or p["name"] in avoid or set(p["tones"]) & set(avoid):
            continue
        sc = (2 if p["energy"][0] <= e <= p["energy"][1] else -abs(e - sum(p["energy"]) / 2)) + len(set(p["tones"]) & set(tones))
        moves.append((sc, p))
    moves.sort(key=lambda x: -x[0])
    curves = sorted((((2 if c["energy"][0] <= e <= c["energy"][1] else -1) + len(set(c["tones"]) & set(tones)), c["name"]) for c in t["curves"]
                     if c["family"] not in avoid and c["name"] not in avoid), key=lambda x: -x[0])
    cv = [c for _, c in curves[:2]]
    lines = [f"duration tokens for energy {e}: {', '.join(timing)} · curves for this feel: {', '.join(cv)}"]
    for sc, p in moves[:limit]:
        lines.append(f'{p["name"]} ({p["kind"]}, tones {"/".join(p["tones"])}, energy {p["energy"][0]}-{p["energy"][1]}) -> '
                     f'apply_preset(preset="{p["name"]}", ease="{cv[0]}")')
    if role == "transition":   # the named solid/clip transitions (library/transitions.json) fit the same feel
        looks = json.loads((ROOT / "library" / "transitions.json").read_text(encoding="utf-8"))["transitions"]
        ranked = sorted(((2 if l["energy"][0] <= e <= l["energy"][1] else -1) + len(set(l["tones"]) & set(tones)), l["name"], l.get("clip_to_clip"))
                        for l in looks if l["name"] not in avoid)
        for sc, name, clip in sorted(ranked, key=lambda x: -x[0])[:3]:
            lines.append(f'{name} (named transition{", clip to clip" if clip else ""}) -> solid_transition(look="{name}"' + (', outgoing=…, incoming=…' if clip else '') + ')')
        return "\n".join(lines)
    return "\n".join(lines) if moves else "No preset for that role/target: it is a gap (create it, see CONTRIBUTING.md §8)."


def _project_folder():
    """The folder of the open .aep (where downloads, sound/ and credits.json go), else renders/ for an unsaved project."""
    try:
        aep = run_jsx("return app.project.file ? app.project.file.parent.fsName : '';", includes=()).strip()
    except RuntimeError:
        aep = ""
    return pathlib.Path(aep) if aep else ROOT / "renders"


def _credit(entry, folder=None):
    """Records outside material in the project's credits.json (tools/credits.py). Never breaks the tool that called it."""
    try:
        import credits
        if callable(entry):
            entry = entry()
        folder = pathlib.Path(folder) if folder else _project_folder()
        e = credits.add(folder, entry)
        L = credits.LICENSES[e["license"]]
        warn = (" · ✗ NonCommercial: not for client work" if L.get("nc") else " · ✗ license unknown: record it before delivery" if e["license"] == "unknown"
                else " · credit required (in the end credits)" if L.get("credit") else "")
        return f"\ncredit: {e.get('title') or e.get('file') or e.get('id')} · {e.get('source', '?')} · {e['license']}{warn} → {credits.path_of(folder).as_posix()}"
    except Exception as ex:   # noqa: BLE001  a credit must never undo the import
        return f"\n(credits.json not updated: {ex})"


def _derived_credit(src, dst, via):
    """A file made from another (a matte, a cut-out) carries the license of its source: a matte of a NonCommercial clip is
    still NonCommercial. The source's recorded entry wins over what its path tells."""
    import credits
    folder = _project_folder()
    s = str(pathlib.Path(src).resolve()).lower()
    rec = next((e for e in credits.load(folder)["items"] if e.get("file") and
                str((pathlib.Path(e["file"]) if pathlib.Path(e["file"]).is_absolute() else folder / e["file"]).resolve()).lower() == s), None)
    base = rec or credits.classify(src)
    keep = {k: base[k] for k in ("license", "license_url", "author", "url", "model") if base.get(k)}
    return {**keep, "kind": "video", "file": str(dst), "source": f"{via} of {pathlib.Path(src).name} ({base.get('source', '?')})",
            "title": pathlib.Path(dst).stem, "via": via}


def _asset_line(name):
    f = ROOT / "library" / "ASSETS.local.txt"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            c = line.split("|")
            if len(c) >= 3 and not line.startswith("#") and c[2] == name:
                return c
    return None


def _asset_credit(name, type):
    """The credit of a local pack asset: a free pack's LICENSE.txt (CC0), else a licensed Animation Composer pack."""
    import credits
    c = _asset_line(name)
    flags, rel_path = (c[6].split(",") if c and len(c) > 6 else []), (c[7] if c and len(c) > 7 else "")
    kind = {"music": "music", "vfx": "vfx", "overlay": "overlay"}.get(type, "sfx")
    if "cc0" in flags:
        e = credits.classify(ROOT / rel_path) if rel_path else {}
        if credits.norm_license(e.get("license")) == "unknown" or e.get("source") in (None, "", "Motion DNA", "local file"):
            pack = rel_path.split("/")[1] if rel_path.count("/") >= 1 else "free pack"
            e = {"source": f"{pack} (assets.free)", "license": "CC0"}
        return {**e, "id": f"pack:{name}", "kind": kind, "title": name, "file": "", "via": "add_asset"}
    return {"id": f"pack:{name}", "kind": kind, "title": name, "source": "Animation Composer asset pack", "license": "single-user", "via": "add_asset"}


def t_list_assets(type=None, category=None, query=None, limit=60, source="local", license="cc0", min_s=None, max_s=None, preview=None):
    if preview is not None:   # one Freesound sound's preview MP3, saved on this machine for the user to listen to
        import freesound
        try:
            int(str(preview).split(":")[-1])
        except ValueError:
            return f"preview takes a Freesound id (a number, or freesound:<id>), not {preview!r}"
        try:
            return f"preview of freesound:{int(str(preview).split(':')[-1])} saved at {freesound.preview(str(preview).split(':')[-1]).as_posix()} (open it to listen)"
        except freesound.NoKey:
            return "No Freesound key on this machine (the owner saves it with: python tools/freesound.py key). Use the local packs: list_assets without source."
        except Exception as e:   # noqa: BLE001  offline, or Freesound down
            return f"preview failed ({e}): offline? the local packs still work (list_assets without source)."
    if source in ("freesound", "all"):
        import freesound
        head = ""
        try:
            rows, count = freesound.search(query or category or type or "whoosh", license, min_s or 0, max_s or (300 if type == "music" else 30), min(int(limit), 50))
            fs = [freesound.line(r) for r in rows]
            head = (f"Freesound ({'CC0' if license == 'cc0' else 'CC0 + CC-BY, credit written for you'}; NonCommercial never shown): {len(rows)} of {count}\n"
                    + ("\n".join(fs) or "no match") + "\nPlace one with add_asset name='freesound:<id>' (downloads into the project, credits.json updated); listen first with list_assets preview=<id>.")
        except freesound.NoKey:
            head = "No Freesound key on this machine (the owner saves it once with: python tools/freesound.py key; never paste it in chat). Showing local packs instead."
        except Exception as e:   # noqa: BLE001  offline, timeout, Freesound down: fall back, never fail
            head = f"Freesound unreachable ({e}). Showing local packs instead."
        done = [freesound.line(r) + " (downloaded)" for r in freesound.local_matches(query or "")]
        if done:
            head += "\nDownloaded before (work offline):\n" + "\n".join(done[:limit])
        if source == "freesound" and not head.startswith(("No Freesound", "Freesound unreachable")):
            return head
        rest = t_list_assets(type, category, query, limit)
        return head + "\n\nLocal packs:\n" + rest
    f = ROOT / "library" / "ASSETS.local.txt"
    if not f.exists():
        return "No local asset index. Run: python tools/index_assets.py"
    q = (query or "").lower(); out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        c = line.split("|")
        if (type and c[0] != type) or (category and c[1] != category) or (q and q not in c[2].lower()):
            continue
        out.append(line)
    return "\n".join(out[:limit]) + (f"\n… {len(out) - limit} more" if len(out) > limit else "") if out else "no match"


def t_list_resources(category=None, query=None, commercial_only=True, no_attribution=False, include_excluded=False, limit=40):
    """The catalog of outside resources (library/resources.json): what exists, its license, how to get it, when to use it."""
    data = json.loads((ROOT / "library" / "resources.json").read_text(encoding="utf-8"))
    q = (query or "").lower(); out = []
    for r in data["resources"]:
        if category and r["category"] != category:
            continue
        if r["status"] == "excluded" and not include_excluded:
            continue
        if commercial_only and r.get("commercial_ok") is False:
            continue
        if no_attribution and r.get("attribution_required"):
            continue
        if q and q not in json.dumps(r, ensure_ascii=False).lower():
            continue
        out.append(f"[{r['category']}] {r['name']} ({r['status']}) · {r['license']}" + (" · credit required" if r.get("attribution_required") else "") +
                   (" · can live in the repo" if r.get("vendor_in_repo") else " · local only") + f" · {r['access']} · {r['url']}\n  use: {r['claude_use']}" +
                   (f"\n  why: {r['reason']}" if r.get("reason") else "") +
                   (f"\n  already here: {r['in_repo']} (list_assets / add_asset)" if r.get("in_repo") else ""))
    if not out:
        return "no match · categories: " + ", ".join(sorted({r["category"] for r in data["resources"]}))
    return "\n".join(out[:limit]) + (f"\n… {len(out) - limit} more" if len(out) > limit else "")


def t_ae_status():
    if not ae_running():
        return "After Effects is not running."
    return run_jsx("""var a = app.project.activeItem;
return "AE " + app.version + " · project: " + (app.project.file ? app.project.file.name : "unsaved") +
  " · active: " + (a instanceof CompItem ? a.name + " (" + a.width + "x" + a.height + ", " + a.duration.toFixed(2) + "s, " + a.numLayers + " layers, selected: " + a.selectedLayers.length + ")" : "none") +
  " · panel: " + ($.global.MDNA_CEP ? "loaded (Window > Extensions > Motion DNA)" : (typeof SS_PANEL !== "undefined" ? "loaded (legacy Window > Motion DNA.jsx)" : "not loaded")) +
  (function () { try { var m = app.fonts.missingOrSubstitutedFonts, n = []; for (var i = 0; i < m.length; i++) n.push(m[i].postScriptName);
    return n.length ? " · WARNING fonts substituted (" + n.join(", ") + "): restart After Effects before building" : " · fonts ok"; } catch (e) { return ""; } })();""", includes=())


def t_list_layers(comp=None):
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), o = [];
for (var i = 1; i <= c.numLayers; i++) {{ var L = c.layer(i);
  var ty = "av"; if (L instanceof TextLayer) ty = "text"; else if (L instanceof ShapeLayer) ty = "shape"; else if (L.nullLayer) ty = "null"; else if (L.source instanceof CompItem) ty = "precomp";
  o.push(i + "|" + L.name + "|" + ty +
         "|" + L.inPoint.toFixed(2) + "-" + L.outPoint.toFixed(2) + (L.selected ? "|selected" : "")); }}
return c.name + "\\n" + o.join("\\n");""", includes=())


def tune_js(duration=1.0, intensity=1.0, direction="as designed", ease=None):
    d = (direction or "").lower()
    o = {"speed": float(duration or 1), "intensity": float(intensity if intensity is not None else 1),
         "flipX": d in ("mirror horizontal", "mirror both", "horizontal", "both"), "flipY": d in ("mirror vertical", "mirror both", "vertical", "both"),
         "ease": ease or None}
    return "SSP.tune(" + json.dumps(o) + ");"


def t_apply_preset(preset, layers=None, comp=None, phase="both", stagger_frames=4, marker_timing=True,
                   duration=1.0, intensity=1.0, direction="as designed", ease=None, existing="modify"):
    kind = kind_of(preset)
    call = {"text": f"SSP.applyText(L, {js(preset)}, {js(phase)}, t0)", "fx": f"SSP.applyFx(L, {js(preset)})",
            "recipe": f"SSP.applyRecipe(L, {js(preset)}, {js(phase)})"}.get(kind, f"SSP.apply(L, {js(preset)}, {js(phase)}, t0)")
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers or [])}), st = {float(stagger_frames)} * c.frameDuration, done = [];
SSP.markerTiming({str(bool(marker_timing)).lower()}); {tune_js(duration, intensity, direction, ease)}
app.beginUndoGroup("Motion DNA (MCP): {preset}");
try {{ for (var i = 0; i < ls.length; i++) {{ var L = ls[i], t0 = ({js(phase)} === "out" ? L.outPoint - SSM.seconds("Arrive") : L.inPoint) + i * st;
  if ({js(kind)} === "fx") {{ {call}; done.push(L.name); continue; }}
  var how = SSP.smartApply(L, {js(preset)}, {js(existing)}, (function (L, t0) {{ return function () {{ {call}; }}; }})(L, t0));
  done.push(L.name + (how === "generated" ? "" : " (" + how + ")")); }} }}
finally {{ SSP.markerTiming(false); SSP.tune(); app.endUndoGroup(); }}
return "{preset} ({kind}, {phase}) → " + done.join(", ");""")


def t_keyframes(action, layers=None, comp=None, frames=None, order=None, type=None, factor=None, which=None, at_s=None, source=None):
    """Keyframe toolkit (tools/ss_keyframes.jsx) on named or selected layers."""
    args = {"reverse": "SSK.reverse(ls)",
            "mirror_out": f"SSK.mirrorOut(ls, {js(frames or 0)})",
            "stagger": f"SSK.stagger(ls, {js(3 if frames is None else frames)}, {js(order)})",
            "shift": f"SSK.shift(ls, {js((frames or 0))} * c.frameDuration)",
            "to_playhead": f"SSK.toPlayhead(ls, {js(which or 'start')}, {js(at_s)})",
            "sequence": f"SSK.sequence(ls, {js(frames or 0)})",
            "distribute": "SSK.distribute(ls)",
            "loop": f"SSK.loop(ls, {js(type or 'cycle')})",
            "bake": "SSK.bake(ls)",
            "stretch": f"SSK.stretch(ls, {js(factor or 1.0)})",
            "copy_to": f"SSK.copyTo(c.layer({js(source)}), ls, false)",
            "ease": f"SSK.ease(ls, {js(type or 'Settle')})",
            "copy_ease": f"SSK.copyEase(c.layer({js(source)}), ls)",
            "randomize": f"SSK.randomize(ls, {js(frames or 4)})"}
    if action not in args:
        return "unknown action: " + action + " (use " + ", ".join(args) + ")"
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers or [])});
app.beginUndoGroup("Motion DNA keyframes: {action}");
try {{ return {args[action]}; }} finally {{ app.endUndoGroup(); }}""", includes=("ss_presets.jsx", "ss_keyframes.jsx"))


def t_anchor_point(where="center", layers=None, comp=None):
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers or [])}), o = [];
app.beginUndoGroup("Motion DNA anchor point");
try {{ for (var i = 0; i < ls.length; i++) o.push(SSK.anchor(ls[i], {js(where)})); }} finally {{ app.endUndoGroup(); }}
return o.join("\\n");""", includes=("ss_presets.jsx", "ss_keyframes.jsx"))


def t_remove_animation(layers=None, comp=None):
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers or [])}), n = 0, done = [];
app.beginUndoGroup("Motion DNA (MCP): remove");
try {{ for (var i = 0; i < ls.length; i++) {{ n += SSP.remove(ls[i]); done.push(ls[i].name); }} }} finally {{ app.endUndoGroup(); }}
return "cleared " + n + " properties on " + done.join(", ");""")


def t_apply_pack(pack, comp=None, layers=None, phase="both", marker_timing=True, duration=1.0, intensity=1.0, existing="modify"):
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), names = {js(layers or [])}, ls = null;
if (names.length) ls = findLayers(c, names);
SSP.markerTiming({str(bool(marker_timing)).lower()}); {tune_js(duration, intensity)}
app.beginUndoGroup("Motion DNA style (MCP): {pack}");
var r; try {{ r = SSP.applyPack(c, {js(pack)}, ls, {js(phase)}, {js(existing)});
  var mods = {js(_pack_modifiers(pack))};   // style modifiers from packs.json (e.g. Collage: line_boil, the hand-drawn tremble)
  for (var m = 0; m < mods.length; m++) {{ var tg = [], pool = ls;
    if (!pool) {{ pool = []; for (var i = 1; i <= c.numLayers; i++) pool.push(c.layer(i)); }}
    for (var j = 0; j < pool.length; j++) {{ var L = pool[j];
      if ((L instanceof ShapeLayer || L instanceof TextLayer) && L.enabled && !/^(BG|LK|TR|GL) · /.test(L.name) && String(L.comment).indexOf("line boil") < 0) tg.push(L.name); }}
    if (tg.length) r.push(SSB.add(c, mods[m], "layer", {{layers: tg}})); }}
}} finally {{ SSP.markerTiming(false); SSP.tune(); app.endUndoGroup(); }}
return r.length ? r.join("\\n") : "No layers matched";""", includes=("ss_presets.jsx", "ss_assets.jsx", "ss_behaviors.jsx"))


def _pack_modifiers(pack):
    """Style modifiers a pack carries in library/packs.json ("modifiers": ["line_boil"]): applied after its presets."""
    for x in json.loads((ROOT / "library" / "packs.json").read_text(encoding="utf-8"))["packs"]:
        if pack.lower() in (x["name"].lower(), x.get("slug", "")):
            return x.get("modifiers", [])
    return []


def t_add_asset(name, type="sfx", time_s=None, gain_db=-9, opacity=70, comp=None, blend=None, scale=None, license="by"):
    at = "c.time" if time_s is None else str(float(time_s))
    if str(name).lower().startswith("freesound:"):
        return _add_freesound(str(name).split(":", 1)[1].strip(), type, at, gain_db, comp, license)
    call = {"sfx": f"SSA.sfx(c, {js(name)}, {at}, {float(gain_db)})", "music": f"SSA.sfx(c, {js(name)}, {at}, {float(gain_db)})",
            "vfx": f"SSA.vfx(c, {js(name)}, {at}, {js(blend)}, {js(scale)})"}.get(type, f"SSA.overlay(c, {js(name)}, {at}, {js(blend)}, {float(opacity)})")
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}); app.beginUndoGroup("SS asset (MCP)"); var L = {call}; app.endUndoGroup(); return "added " + L.name + " at " + {at};""")
    return res + _credit(lambda: _asset_credit(name, type))


def _add_freesound(sid, type, at, gain_db, comp, license):
    """A Freesound sound into the project's folder (sound/freesound), credited, then placed as an audio layer."""
    import freesound
    folder = _project_folder()
    try:
        path, e = freesound.get(sid, folder, license=license, kind="music" if type == "music" else "sfx")
    except freesound.NoKey as ex:
        return f"{ex}. The owner saves the key once with: python tools/freesound.py key (never in chat). Meanwhile pick a local sound: list_assets query=…"
    except Exception as ex:   # noqa: BLE001
        return f"Freesound: {ex}. The local packs still work: list_assets query=…"
    import credits
    L = credits.LICENSES[credits.norm_license(e["license"])]
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), f = new File({js(pathlib.Path(path).as_posix())}), it = null;
for (var i = 1; i <= app.project.numItems; i++) {{ var P = app.project.item(i); if (P instanceof FootageItem && P.file && P.file.fsName === f.fsName) {{ it = P; break; }} }}
app.beginUndoGroup("Motion DNA Freesound (MCP)");
try {{ if (!it) it = app.project.importFile(new ImportOptions(f));
  var L = c.layers.add(it); L.name = "SFX · " + {js(e.get("title", sid))}; L.startTime = {at};
  L.property("ADBE Audio Group").property("ADBE Audio Levels").setValue([{float(gain_db)}, {float(gain_db)}]);
}} finally {{ app.endUndoGroup(); }}
return "added " + L.name + " at " + L.startTime.toFixed(2) + " s (layer " + L.index + ")";""", includes=())
    return (res + f"\nfile {pathlib.Path(path).as_posix()} · freesound:{sid} by {e.get('author')} · {e['license']}"
            + (" · credit required: it is in credits.json and in the end credits (credits action=text)" if L.get("credit") else " · no credit required (recorded anyway)")
            + (f"\n(credits.json not updated: {e['credit_error']})" if e.get("credit_error") else f"\ncredit → {(folder / 'credits.json').as_posix()}"))


def t_show_in_panel(kind, name):
    return run_jsx(f"""if (typeof SS_PANEL === "undefined") return $.global.MDNA_CEP ? "The Motion DNA panel (Window > Extensions > Motion DNA) cannot be driven from a script yet: tell the user which preset to pick." : "Motion DNA panel is not open (Window > Extensions > Motion DNA)"; return SS_PANEL.select({js(kind)}, {js(name)});""", includes=())


# ---------------------------------------------------------------- looking at the result (frames come back as images)
VIEW_DIR = ROOT / "research" / "mcp"   # git-ignored
TEMP_JS = """
function mdnaClean() {   // temporary comps and footage of render_frame / contact_sheet / compare_frame
    for (var i = app.project.numItems; i >= 1; i--) { var it = app.project.item(i); if (it.comment === "mdna-temp") try { it.remove(); } catch (e) {} }
}
function mdnaTemp(it) { it.comment = "mdna-temp"; return it; }
function mdnaLabel(sheet, txt, x, y, size) {
    var t = sheet.layers.addText(txt), p = t.property("Source Text"), d = p.value;
    d.fontSize = size; d.fillColor = [1, 1, 1]; d.applyStroke = true; d.strokeColor = [0, 0, 0]; d.strokeWidth = Math.max(2, size / 8);
    d.strokeOverFill = false; d.justification = ParagraphJustification.LEFT_JUSTIFY; p.setValue(d);
    t.property("Position").setValue([x, y]); return t;
}
function mdnaPlate(sheet, col, x, y, w, h) {   // the comp's background colour under its cell: a PNG keeps the alpha, a render paints it
    var P = sheet.layers.addShape(), g = P.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");
    g.addProperty("ADBE Vector Shape - Rect").property("ADBE Vector Rect Size").setValue([w, h]);
    g.addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(col);
    P.property("Position").setValue([x + w / 2, y + h / 2]); return P;
}
function mdnaCell(sheet, src, t, x, y, w, h) {   // the comp at time t, scaled into the cell whose top-left is x, y
    mdnaPlate(sheet, src.bgColor, x, y, w, h);
    var L = sheet.layers.add(src); L.startTime = -t;
    L.property("Scale").setValue([w / src.width * 100, h / src.height * 100]);
    L.property("Position").setValue([x + w / 2, y + h / 2]); return L;
}
"""


def _wait_files(paths, timeout=60):
    for p in paths:
        for _ in range(int(timeout * 4)):
            if p.exists() and p.stat().st_size > 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(f"Frame was not written in time: {p}")
    time.sleep(0.3)


def _images(text, paths):
    """MCP answer with the PNGs inline, so the model looks at them without opening files."""
    import base64
    content = [{"type": "text", "text": text}]
    for p in paths:
        if p.stat().st_size < 4_000_000:
            content.append({"type": "image", "data": base64.b64encode(p.read_bytes()).decode(), "mimeType": "image/png"})
    return {"content": content}


def _clean_temp():
    try:
        run_jsx(TEMP_JS + "mdnaClean(); return 'ok';", includes=())
    except Exception:
        pass


def _stamp():
    return time.strftime("%Y%m%d-%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"


def t_render_frame(time_s=None, comp=None, times=None, max_width=960, analyze=False):
    """One or more frames of a comp, saved as PNG and returned as images. max_width caps the longest side (0 = full size).
    analyze=True renders at full size and adds numbers per frame (ss_ae_ops.analyze_png)."""
    if analyze:
        max_width = 0
    VIEW_DIR.mkdir(parents=True, exist_ok=True)
    ts = [float(t) for t in times] if times else [None if time_s is None else float(time_s)]
    stamp = _stamp()
    outs = [VIEW_DIR / f"frame_{stamp}_{i}.png" for i in range(len(ts))]
    res = run_jsx(COMP_JS + TEMP_JS + f"""var c = findComp({js(comp)}), ts = {js(ts)}, outs = {js([o.as_posix() for o in outs])}, mw = {int(max_width or 0)}, v = c, k = 1;
mdnaClean();
if (mw > 0 && Math.max(c.width, c.height) > mw) k = mw / Math.max(c.width, c.height);   // a scaled view of the comp: smaller images, same picture, background painted
var w = Math.round(c.width * k / 2) * 2, h = Math.round(c.height * k / 2) * 2;
v = mdnaTemp(app.project.items.addComp("_MDNA view", w, h, 1, c.duration, c.frameRate));
mdnaPlate(v, c.bgColor, 0, 0, w, h);
var L = v.layers.add(c); L.property("Scale").setValue([w / c.width * 100, h / c.height * 100]); L.property("Position").setValue([w / 2, h / 2]);
var o = [];
for (var i = 0; i < ts.length; i++) {{ var t = ts[i] === null ? c.time : Math.min(Math.max(ts[i], 0), c.duration - c.frameDuration);
    v.saveFrameToPng(t, new File(outs[i])); o.push(t.toFixed(2) + " s (frame " + Math.round(t / c.frameDuration) + ")"); }}
return c.name + " · " + c.width + "x" + c.height + (k === 1 ? "" : " shown at " + v.width + "x" + v.height) + " · " + o.join(", ");""", includes=())
    _wait_files(outs)
    _clean_temp()
    text = res + "\n" + "\n".join(f"Saved {o}" for o in outs)
    if analyze:   # numbers for off-frame elements, empty margins and black bars
        v = [float(x) for x in run_jsx(COMP_JS + f"""var c = findComp({js(comp)}); return c.width + "," + c.height + "," + c.bgColor.join(",");""", includes=()).split(",")]
        text += "".join("\n" + ss_ae_ops.analyze_png(o, bg=v[2:5], comp_size=v[:2]) for o in outs)
    return _images(text, outs)


def t_contact_sheet(comp=None, frames=9, start_s=None, end_s=None, cols=None, cell_width=480, times=None):
    """N frames of a comp in one labelled grid image: timing, easing and holds at a glance."""
    VIEW_DIR.mkdir(parents=True, exist_ok=True)
    out = VIEW_DIR / f"sheet_{_stamp()}.png"
    res = run_jsx(COMP_JS + TEMP_JS + f"""var c = findComp({js(comp)}), n = Math.max(1, Math.min(36, {int(frames or 9)})), ts = {js([float(t) for t in times] if times else None)};
var a = {js(start_s)}, b = {js(end_s)}; if (a === null) a = 0; if (b === null) b = c.duration - c.frameDuration;
if (!ts) {{ ts = []; for (var i = 0; i < n; i++) ts.push(n === 1 ? a : a + (b - a) * i / (n - 1)); }}
for (var j = 0; j < ts.length; j++) ts[j] = Math.round(Math.min(Math.max(ts[j], 0), c.duration - c.frameDuration) / c.frameDuration) * c.frameDuration;
n = ts.length;
var cw = {int(cell_width or 480)}, ch = Math.round(cw * c.height / c.width), cols = {js(cols)};
if (!cols) cols = Math.max(1, Math.min(n, Math.round(Math.sqrt(n * (16 / 9) * ch / cw))));
var rows = Math.ceil(n / cols), g = 8, W = cols * cw + (cols + 1) * g, H = rows * ch + (rows + 1) * g;
mdnaClean();
var s = mdnaTemp(app.project.items.addComp("_MDNA sheet", Math.round(W / 2) * 2, Math.round(H / 2) * 2, 1, 1, c.frameRate));
mdnaPlate(s, [0.06, 0.06, 0.06], 0, 0, s.width, s.height);
var fs = Math.max(14, Math.round(ch * 0.075));
for (var k = 0; k < n; k++) {{ var x = g + (k % cols) * (cw + g), y = g + Math.floor(k / cols) * (ch + g);
    mdnaCell(s, c, ts[k], x, y, cw, ch);
    mdnaLabel(s, ts[k].toFixed(2) + " s  ·  f" + Math.round(ts[k] / c.frameDuration), x + fs * 0.5, y + ch - fs * 0.5, fs).moveToBeginning(); }}
s.saveFrameToPng(0, new File({js(out.as_posix())}));
return c.name + " · " + n + " frames, " + ts[0].toFixed(2) + "-" + ts[n - 1].toFixed(2) + " s, " + cols + " per row (read left to right, top to bottom)";""", includes=())
    _wait_files([out])
    _clean_temp()
    return _images(res + f"\nSaved {out}", [out])


def t_compare_frame(reference, time_s=None, comp=None, cell_width=640):
    """A frame of the comp next to a reference image, plus their difference (black where they match)."""
    ref = pathlib.Path(reference)
    if not ref.is_absolute():
        ref = ROOT / ref
    if not ref.exists():
        raise RuntimeError(f"Reference not found: {ref}")
    VIEW_DIR.mkdir(parents=True, exist_ok=True)
    out = VIEW_DIR / f"compare_{_stamp()}.png"
    res = run_jsx(COMP_JS + TEMP_JS + f"""var c = findComp({js(comp)}), t = {js(time_s)}; if (t === null) t = c.time;
t = Math.min(Math.max(t, 0), c.duration - c.frameDuration);
mdnaClean();
var r = mdnaTemp(app.project.importFile(new ImportOptions(new File({js(ref.as_posix())}))));
var cw = {int(cell_width or 640)}, ch = Math.round(cw * c.height / c.width), g = 8, fs = Math.max(14, Math.round(ch * 0.06));
var s = mdnaTemp(app.project.items.addComp("_MDNA compare", 3 * cw + 4 * g, ch + 2 * g, 1, 1, c.frameRate));
mdnaPlate(s, [0.06, 0.06, 0.06], 0, 0, s.width, s.height);
function refCell(x) {{ var L = s.layers.add(r); L.startTime = 0;   // stretched to the cell: same frame, same pixels to compare
    L.property("Scale").setValue([cw / r.width * 100, ch / r.height * 100]); L.property("Position").setValue([x + cw / 2, g + ch / 2]); return L; }}
mdnaCell(s, c, t, g, g, cw, ch); refCell(2 * g + cw);
mdnaCell(s, c, t, 3 * g + 2 * cw, g, cw, ch); refCell(3 * g + 2 * cw).blendingMode = BlendingMode.DIFFERENCE;
mdnaLabel(s, "render " + t.toFixed(2) + " s", g + fs * 0.5, g + ch - fs * 0.5, fs).moveToBeginning();
mdnaLabel(s, "reference", 2 * g + cw + fs * 0.5, g + ch - fs * 0.5, fs).moveToBeginning();
mdnaLabel(s, "difference (black = same)", 3 * g + 2 * cw + fs * 0.5, g + ch - fs * 0.5, fs).moveToBeginning();
s.saveFrameToPng(0, new File({js(out.as_posix())}));
var ra = r.width / r.height, ca = c.width / c.height;
return c.name + " at " + t.toFixed(2) + " s vs " + r.name + (Math.abs(ra / ca - 1) > 0.02 ? " (reference is " + r.width + "x" + r.height + ", stretched to the comp's frame)" : "");""", includes=())
    _wait_files([out])
    _clean_temp()
    score = ""
    try:   # how far apart they are, when Pillow is there (the server itself needs only the standard library)
        from PIL import Image, ImageStat
        im = Image.open(out).convert("L")
        w, h = im.size
        cw = (w - 32) // 3
        d = im.crop((w - 8 - cw, 8, w - 8, int(h * 0.8)))   # the difference cell above its label
        score = f"\nMean difference: {ImageStat.Stat(d).mean[0] / 255 * 100:.1f}% (0 = identical)"
    except Exception:
        pass
    return _images(res + score + f"\nSaved {out}", [out])


def t_render_comp(comp=None, wait_s=600):
    out = ROOT / "renders" / "mcp"
    out.mkdir(parents=True, exist_ok=True)
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), rq = app.project.renderQueue;
for (var i = rq.numItems; i >= 1; i--) rq.item(i).remove();
var it = rq.items.add(c), om = it.outputModule(1);
try {{ om.applyTemplate("H.264 - Match Render Settings - 15 Mbps"); }} catch (e) {{}}
var f = new File({js(out.as_posix())} + "/" + c.name + ".mp4"); if (f.exists) f.remove(); om.file = f;
app.scheduleTask("app.project.renderQueue.render()", 200, false); return f.fsName;""", includes=())
    target = pathlib.Path(res)
    last = -1
    for _ in range(int(wait_s / 2)):
        time.sleep(2)
        if target.exists():
            size = target.stat().st_size
            if size == last and size > 0:
                return f"Rendered {target}"
            last = size
    return f"Render queued; still writing {target} (AE shows 'Not Responding' while it renders)"


def t_pace_check(video=None, comp=None, group="all", profile=None, strip=None, hold=1.5, stopmotion=False, words=None, keys=None, lead=None):
    """Pace and motion of a render scored against real reels (tools/pace_check.py, library/pace_norms.json)."""
    import pace_check as pc
    if not video:
        r = t_render_comp(comp)
        if not r.startswith("Rendered "):
            return r
        video = r[len("Rendered "):]
    res = pc.check(video, group, profile, hold, stopmotion, [float(t) for t in (strip or [])])
    txt = pc.report(res)
    if words and keys:   # rule 16: the picture a key word belongs to changes 0.1-0.3 s before it is said
        lead = lead or [0.1, 0.3]
        if len(lead) != 2 or lead[0] > lead[1]:
            return txt + "\nkey-word lead not measured: lead must be [lo, hi] seconds, lo <= hi"
        lo, hi = lead
        wl = _words(None, words) if isinstance(words, str) else _words(words)
        rows = pc.keyword_lead([{"w": w, "s": s, "e": e} for s, e, w in wl], keys, res["cut_times"] + res["change_times"], lo, hi)
        txt += "\n" + pc.lead_report(rows, lo, hi)
    return txt + "\nLook at timeline.png (and strips.png) before deciding what to change."


def t_mix_audio(spec, comp=None, place=True):
    """Mix from a mix.json (tools/audio_mix.py), then put the stems in the comp as three audio layers."""
    import audio_mix as amx
    rep = amx.mix(spec)
    txt = amx.report(rep)
    try:
        cred = _mix_credits(json.loads(pathlib.Path(spec).read_text(encoding="utf-8")), pathlib.Path(spec).resolve().parent,
                            [(k, (pathlib.Path(rep["out"]) / (k + ".wav")).as_posix()) for k in ("vo", "music", "sfx") if (pathlib.Path(rep["out"]) / (k + ".wav")).exists()])
    except Exception as ex:   # noqa: BLE001  credits never block the mix
        cred = f"\n(credits.json not updated: {ex})"
    if not place:
        return txt + cred
    files = [(k, (pathlib.Path(rep["out"]) / (k + ".wav")).as_posix()) for k in ("vo", "music", "sfx")
             if (pathlib.Path(rep["out"]) / (k + ".wav")).exists()]
    spec_d = json.loads(pathlib.Path(spec).read_text(encoding="utf-8")); base = pathlib.Path(spec).resolve().parent
    srcs = [str((base / v["file"]).resolve()).lower() for v in spec_d.get("vo", []) + ([spec_d["music"]] if spec_d.get("music") else []) if v.get("file")]
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), F = {js(files)}, SRC = {js(srcs)}, n = 0, muted = 0;
function same(f, p) {{ return f && f.fsName.toLowerCase() === p.toLowerCase(); }}
app.beginUndoGroup("Motion DNA mix");
try {{
  for (var i = c.numLayers; i >= 1; i--) {{
    var Ly = c.layer(i);
    if (/^Motion DNA mix · /.test(Ly.name)) {{ var old = Ly.source; Ly.remove(); if (old && old.usedIn.length === 0) old.remove(); continue; }}
    var f = Ly.source && Ly.source.file;   // the raw VO and music now play inside the stems: mute them, keep them
    if (f && Ly.hasAudio && Ly.audioEnabled) for (var s = 0; s < SRC.length; s++) if (same(f, SRC[s])) {{ Ly.audioEnabled = false; muted++; break; }}
  }}
  for (var j = 0; j < F.length; j++) {{
    var it = null, nf = new File(F[j][1]);
    for (var k = 1; k <= app.project.numItems; k++) {{ var P = app.project.item(k); if (P instanceof FootageItem && same(P.file, nf.fsName)) {{ it = P; break; }} }}
    if (it) it.replace(nf); else it = app.project.importFile(new ImportOptions(nf));   // replace() re-reads a re-mixed file
    var L = c.layers.add(it); L.name = "Motion DNA mix · " + F[j][0]; L.startTime = 0; L.moveToEnd(); n++;
  }}
}} finally {{ app.endUndoGroup(); }}
return n + " stem layers in " + c.name + (muted ? " (" + muted + " source layers muted)" : "");""", includes=())
    return txt + "\n" + res + cred


def _mix_credits(spec_d, base, stems):
    """credits.json entries for a mix: each input keeps what it already had (or what its path tells), stems are ours."""
    import credits
    folder = _project_folder(); data = credits.load(folder); out = ""
    known = {str((folder / e["file"]).resolve()).lower() if not pathlib.Path(e["file"]).is_absolute() else str(pathlib.Path(e["file"]).resolve()).lower()
             for e in data["items"] if e.get("file")}
    inputs = [("vo", v) for v in spec_d.get("vo", [])] + ([("music", spec_d["music"])] if spec_d.get("music") else []) + [("sfx", v) for v in spec_d.get("sfx", [])]
    import audio_mix as amx
    for kind, v in inputs:
        if not isinstance(v, dict) or not (v.get("file") or (kind == "sfx" and v.get("name"))):
            continue
        try:
            fp = pathlib.Path(amx.resolve(v.get("file") or v["name"], str(base), spec_d.get("sfx_dirs", ["sfx"]) if kind == "sfx" else [])).resolve()
        except ValueError:
            continue
        if str(fp).lower() in known:
            continue
        known.add(str(fp).lower())
        out += _credit({**credits.classify(fp), "kind": kind, "file": str(fp), "via": "mix_audio"}, folder)
    for k, f in stems:
        out += _credit({"kind": "sound", "file": f, "source": "Motion DNA mix (stems of the credited sources)", "license": "own", "via": "mix_audio"}, folder)
    return out


def t_apply_transition(preset, outgoing, incoming, comp=None, at_s=None, duration=1.0, intensity=1.0):
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), A = findLayers(c, [{js(outgoing)}])[0], B = findLayers(c, [{js(incoming)}])[0];
{tune_js(duration, intensity)}
app.beginUndoGroup("Motion DNA transition (MCP): {preset}");
var t; try {{ t = SSP.applyTransition(c, A, B, {js(preset)}, {js(at_s)}); }} finally {{ SSP.tune(); app.endUndoGroup(); }}
return A.name + " leaves as " + B.name + " arrives: " + {js(preset)} + " at " + t.toFixed(2) + " s";""")


def t_matte(source, out=None, size="1920x1080", fps=24, import_to_comp=None):
    """Cuts the subject out of a still or a video with tools/video_matte.py in ComfyUI's Python (local GPU, no cost)."""
    src = pathlib.Path(source)
    if not src.exists():
        return f"not found: {source}"
    still = src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")
    dst = pathlib.Path(out) if out else src.with_name(src.stem + ("_cutout.png" if still else "_matte.mov"))
    py = pathlib.Path(os.environ.get("SS_COMFY_PORTABLE", r"D:\ComfyUI_windows_portable_nvidia\ComfyUI_windows_portable")) / "python_embeded" / "python.exe"
    if not py.exists():
        return f"ComfyUI's Python not found at {py}: set SS_COMFY_PORTABLE to the ComfyUI portable folder"
    args = [str(py), str(ROOT / "tools" / "video_matte.py"), str(src), str(dst)] + ([] if still else ["--size", size, "--fps", str(fps)])
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    if r.returncode != 0 or not dst.exists():
        return "matte failed: " + (r.stderr or r.stdout)[-800:]
    msg = f"matte: {dst.as_posix()}"
    if import_to_comp:
        msg += "\n" + run_jsx(COMP_JS + f"""var c = findComp({js(import_to_comp)}), it = app.project.importFile(new ImportOptions(new File({js(dst.as_posix())})));
var L = c.layers.add(it); L.name = {js(src.stem + (" cutout" if still else " matte"))};
var s = Math.min(c.width / it.width, c.height / it.height) * 100; L.property("ADBE Transform Group").property("ADBE Scale").setValue([s, s, 100]);
return "imported as layer " + L.index + " (" + L.name + ") in " + c.name;""")
        msg += _credit(lambda: _derived_credit(src, dst, "matte"))
    return msg


def t_audio_markers(layer, mode="beats", comp=None, duck=None, duck_db=-9.0, every=1, threshold_db=-40.0, limit=64, replace=True):
    """Markers from sound (tools/audio_markers.py): beats (a steady grid with the tempo), hits (strong accents) or phrases
    (spoken spans of a voice-over). duck = a music layer to lower under the phrases."""
    import audio_markers as am
    info = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), L = findLayers(c, [{js(layer)}])[0];
if (!(L.source instanceof FootageItem) || !L.source.file) throw new Error(L.name + " is not a sound or video file");
return L.source.file.fsName.split("\\\\").join("/") + "|" + L.startTime + "|" + L.stretch + "|" + L.inPoint + "|" + Math.min(L.outPoint, c.duration);""", includes=())
    if "|" not in info:
        return info
    path, start, stretch, tin, tout = info.strip().split("|")[:5]
    start, k, tin, tout = float(start), float(stretch) / 100, float(tin), float(tout)
    y = am.load(path); bpm = None
    if mode == "phrases":
        spans = am.phrases(y, threshold_db=threshold_db)
    elif mode == "hits":
        spans = [[t, t] for t in am.hits(y, limit=limit)]
    elif mode == "cuts":
        fps = float(run_jsx(COMP_JS + f"return findComp({js(comp)}).frameRate;", includes=()) or 30)
        spans = [[t, t] for t in am.cuts(y, fps=fps, lead=2, limit=limit)]
    elif mode == "bars":
        bpm, b = am.bars(y); spans = [[t, t] for t in b]
    elif mode == "drops":
        d = am.drops(y); bpm = d["bpm"]; spans = [[x["t"], x["t"]] for x in d["drops"]]
    else:
        bpm, b = am.beats(y); spans = [[t, t] for t in b[::max(1, int(every))]]
    spans = [[start + a * k, start + e * k] for a, e in spans]
    spans = [sp for sp in spans if tin - 0.001 <= sp[0] <= tout][:max(1, int(limit)) if mode != "beats" else 2000]
    if not spans:
        return f"No {mode} found in {layer} (try another mode, or threshold_db for a quiet voice)"
    label = {"beats": "beat", "hits": "hit", "phrases": "phrase", "cuts": "cut", "bars": "bar", "drops": "drop"}.get(mode, mode)
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), L = findLayers(c, [{js(layer)}])[0], S = {js(spans)}, M = L.property("ADBE Marker");
app.beginUndoGroup("Motion DNA audio markers");
try {{
  if ({js(bool(replace))}) for (var i = M.numKeys; i >= 1; i--) if (/^(beat|bar|drop|hit|cut|phrase) /.test(M.keyValue(i).comment)) M.removeKey(i);   // as before: replace clears every timing marker
  for (var j = 0; j < S.length; j++) {{ var mv = new MarkerValue({js(label)} + " " + (j + 1)); if (S[j][1] > S[j][0]) mv.duration = S[j][1] - S[j][0]; M.setValueAtTime(S[j][0], mv); }}
  var msg = S.length + " {label} markers on " + L.name;
  var D = {js(duck or "")};
  if (D) {{
    var A = c.layer(D); if (!A) throw new Error("Layer not found: " + D);
    var lv = A.property("ADBE Audio Group").property("ADBE Audio Levels"), base = lv.numKeys ? lv.keyValue(1) : lv.value, low = [base[0] + {float(duck_db)}, base[1] + {float(duck_db)}];
    while (lv.numKeys) lv.removeKey(1);
    var G = [];   // phrases closer than 0.6 s stay ducked between them
    for (var g = 0; g < S.length; g++) {{ if (G.length && S[g][0] - G[G.length - 1][1] < 0.6) G[G.length - 1][1] = S[g][1]; else G.push([S[g][0], S[g][1]]); }}
    for (var h = 0; h < G.length; h++) {{
      lv.setValueAtTime(Math.max(G[h][0] - 0.12, 0), base); lv.setValueAtTime(G[h][0], low);
      lv.setValueAtTime(G[h][1], low); lv.setValueAtTime(G[h][1] + 0.35, base); }}
    msg += "; " + A.name + " ducked " + {float(duck_db)} + " dB under " + G.length + " spans";
  }}
}} finally {{ app.endUndoGroup(); }}
return msg;""", includes=())
    head = f"{res}" + (f" · {bpm} BPM" if bpm else "")
    if mode == "phrases":
        rows = "\n".join(f"  {i + 1:>2}  {a:7.2f} – {e:7.2f} s" for i, (a, e) in enumerate(spans[:40]))
        return head + "\nTiming table (comp time):\n" + rows + "\nLand each cut and word reveal on these; the markers sit on the layer."
    return head + "\nFirst: " + ", ".join(f"{a:.2f}" for a, _ in spans[:12]) + (" …" if len(spans) > 12 else "") + " s (comp time). Snap cuts and key moves to the markers."


def t_text_behind(subject, text, comp=None):
    """Text behind a person or product: mattes the subject's footage, then puts the cut-out above the text, parented to
    the subject so it follows its moves (still or video)."""
    info = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), S = findLayers(c, [{js(subject)}])[0];
if (!(S.source instanceof FootageItem) || !S.source.file) throw new Error(S.name + " is not footage from a file");
return S.source.file.fsName.split("\\\\").join("/") + "|" + S.source.width + "x" + S.source.height + "|" + (S.source.frameRate || 24);""")
    if "|" not in info:
        return info
    path, size, fps = info.strip().split("|")[:3]
    still = pathlib.Path(path).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")
    out = pathlib.Path(path).with_name(pathlib.Path(path).stem + ("_cutout.png" if still else "_matte.mov"))
    if not out.exists():
        r = t_matte(path, str(out), size=size, fps=float(fps))
        if not r.startswith("matte:"):
            return r
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), S = findLayers(c, [{js(subject)}])[0], T = findLayers(c, [{js(text)}])[0];
app.beginUndoGroup("Motion DNA: text behind " + S.name);
try {{
  if (T.index > S.index) T.moveBefore(S);   // the text sits above the subject...
  var it = app.project.importFile(new ImportOptions(new File({js(out.as_posix())}))), K = c.layers.add(it);
  K.name = S.name + " cut-out"; K.moveBefore(T);   // ...and the cut-out above the text
  K.parent = S; var tg = K.property("ADBE Transform Group");
  tg.property("ADBE Anchor Point").setValue([it.width / 2, it.height / 2]); tg.property("ADBE Position").setValue([S.source.width / 2, S.source.height / 2]);
  tg.property("ADBE Scale").setValue([S.source.width / it.width * 100, S.source.height / it.height * 100]); tg.property("ADBE Rotate Z").setValue(0);
  K.startTime = S.startTime; K.inPoint = S.inPoint; K.outPoint = S.outPoint;
}} finally {{ app.endUndoGroup(); }}
return T.name + " is behind " + S.name + ": cut-out layer " + K.index + " (" + K.name + "), parented to the subject. Check a frame where they overlap.";""")


def t_check_layout(comps=None):
    names = comps or []
    return run_jsx(COMP_JS + f"""var names = {js(names)};
if (!names.length) {{ var c = findComp(null); names = [c.name]; }}
$.global.QA_COMPS = names; QA_COMPS = names;
return String($.evalFile(new File(SS_ROOT + "/tools/check_layout.jsx")));""", timeout=300)


def t_versions(rows=None, csv_path=None, comp=None, name=None, sizes=None, check=True):
    """Versions from data (tools/ss_versions.jsx): the comp duplicated per row with its texts, footage and colours swapped."""
    if csv_path:
        import csv
        f = pathlib.Path(csv_path)
        f = f if f.is_absolute() else ROOT / f
        with open(f, encoding="utf-8-sig", newline="") as h:
            rows = [{k: v for k, v in r.items() if k and v not in (None, "")} for r in csv.DictReader(h)]
    if not rows:
        raise RuntimeError("Pass rows (a list of {layer: value}) or csv_path (one column per layer, one row per version)")
    if len(rows) > 200:
        raise RuntimeError(f"{len(rows)} rows: make at most 200 versions per call")
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), rows = {js(rows)}, miss = SSV.unknown(c, rows, {js(name)}), r;
app.beginUndoGroup("Motion DNA: versions");
try {{ r = SSV.make(c, rows, {{name: {js(name)}}}); }} finally {{ app.endUndoGroup(); }}
var names = [], lines = [];
for (var i = 0; i < r.length; i++) {{ names.push(r[i].name);
  lines.push(r[i].name + ": " + (r[i].done.length ? r[i].done.join(", ") : "nothing set") + (r[i].failed.length ? " · FAILED " + r[i].failed.join("; ") : "")); }}
return names.join("|") + "\\n" + c.name + " -> " + r.length + " version(s), every keyframe kept:\\n" + lines.join("\\n") +
  (miss.length ? "\\nNo layer named (kept as row data): " + miss.join(", ") : "");""", includes=("ss_versions.jsx",))
    names, _, text = res.partition("\n")
    names = names.split("|")
    if sizes:
        for n in names:
            text += "\n" + t_resize_comp(comp=n, sizes=sizes, check=check)
    elif check:
        text += "\n" + t_check_layout(names)
    return text + "\nLook at them with contact_sheet(comp=...) or render_frame(comp=...)."


AUDIO_PROPS = {   # property -> (ExtendScript path from the layer, default [rest, peak], relative to the current value?)
    "scale": ('L.property("ADBE Transform Group").property("ADBE Scale")', [100, 115], False),
    "opacity": ('L.property("ADBE Transform Group").property("ADBE Opacity")', [40, 100], False),
    "rotation": ('L.property("ADBE Transform Group").property("ADBE Rotate Z")', [0, 8], True),
    "position_x": ('L.property("ADBE Transform Group").property("ADBE Position")', [0, 40], True),
    "position_y": ('L.property("ADBE Transform Group").property("ADBE Position")', [0, -40], True),
}


def t_animate_to_audio(audio, layers, property="scale", mode="level", rest=None, peak=None, smooth=0.5, decay_s=0.35,
                       every=1, threshold_db=-50.0, comp=None):
    """Keyframes from sound (tools/audio_markers.py): a property follows the level of an audio or video layer, or punches
    on its hits or beats and settles back."""
    import numpy as np
    import audio_markers as am
    info = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), A = findLayers(c, [{js(audio)}])[0];
if (!(A.source instanceof FootageItem) || !A.source.file) throw new Error(A.name + " is not a sound or video file");
return A.source.file.fsName.split("\\\\").join("/") + "|" + A.startTime + "|" + A.stretch + "|" + A.inPoint + "|" + Math.min(A.outPoint, c.duration) + "|" + c.frameRate;""", includes=())
    path, start, stretch, tin, tout, fps = info.strip().split("|")[:6]
    start, k, tin, tout, fps = float(start), float(stretch) / 100, float(tin), float(tout), float(fps)
    y = am.load(path)
    if property in AUDIO_PROPS:
        prop_js, dflt, rel = AUDIO_PROPS[property]
    elif "/" in property:   # "Effect name/Parameter name" on the layer
        fx, par = property.split("/", 1)
        prop_js, dflt, rel = f'L.property("ADBE Effect Parade").property({js(fx)}).property({js(par)})', None, False
    else:
        raise RuntimeError("property: scale, opacity, rotation, position_x, position_y or 'Effect name/Parameter'")
    if rest is None or peak is None:
        if not dflt:
            raise RuntimeError("an effect parameter needs rest and peak values")
        rest = dflt[0] if rest is None else rest
        peak = dflt[1] if peak is None else peak
    to_comp = lambda t: start + t * k   # source time -> comp time
    times, vals = [], []
    if mode == "level":
        hop = max(1, int(round(am.SR / fps * k)))
        n = len(y) // hop
        rms = np.sqrt(np.mean(y[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
        db = 20 * np.log10(rms / (np.percentile(rms, 98) + 1e-9))
        x = np.clip((db - threshold_db) / -threshold_db, 0, 1)
        rel_a, out, v = 1 - math.exp(-1 / max(0.5, smooth * fps * 0.4)), [], 0.0   # fast attack, release set by smooth
        for u in x:
            v = u if u > v else v + (u - v) * rel_a
            out.append(v)
        step = max(1, int(every))
        for i in range(0, n, step):
            t = to_comp(i * hop / am.SR)
            if tin <= t <= tout:
                times.append(round(float(t), 4)); vals.append(round(float(rest + (peak - rest) * out[i]), 3))
        punches = []
    elif mode in ("hits", "beats"):
        ts = am.hits(y) if mode == "hits" else am.beats(y)[1]
        punches = [round(float(to_comp(t)), 4) for t in ts if tin <= to_comp(t) <= tout]
        if not punches:
            return "No " + mode + " found in " + pathlib.Path(path).name
    else:
        raise RuntimeError("mode: level, hits or beats")
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), ls = findLayers(c, {js(layers)}), mode = {js(mode)}, rel = {js(rel)}, axis = {js(property)};
var times = {js(times)}, vals = {js(vals)}, punches = {js(punches if mode != "level" else [])}, rest = {js(rest)}, peak = {js(peak)}, dec = {float(decay_s)}, done = [];
function val(P, base, v) {{   // a scalar on the property's own shape (scale [v, v], position offsets one axis)
    if (axis === "position_x") return [base[0] + v, base[1]].concat(base.length > 2 ? [base[2]] : []);
    if (axis === "position_y") return [base[0], base[1] + v].concat(base.length > 2 ? [base[2]] : []);
    if (base instanceof Array) {{ var o = []; for (var i = 0; i < base.length; i++) o.push(axis === "scale" && i < 2 ? v : base[i]); return o; }}
    return rel ? base + v : v;
}}
app.beginUndoGroup("Motion DNA: animate to audio");
try {{ for (var j = 0; j < ls.length; j++) {{ var L = ls[j], P = {prop_js};
  if (!P) throw new Error("No property " + axis + " on " + L.name);
  if (P.dimensionsSeparated) throw new Error(L.name + ": separate dimensions are on, turn them off for " + axis);
  var had = P.numKeys; while (P.numKeys) P.removeKey(1);
  var base = P.value, T = [], V = [];
  if (mode === "level") {{ for (var i = 0; i < times.length; i++) {{ T.push(times[i]); V.push(val(P, base, vals[i])); }} }}
  else for (var h = 0; h < punches.length; h++) {{ var t = punches[h], fd = c.frameDuration;
    if (h === 0 || t - punches[h - 1] > 2 * fd) {{ T.push(Math.max(0, t - fd)); V.push(val(P, base, rest)); }}
    T.push(t); V.push(val(P, base, peak));
    var back = Math.min(t + dec, h + 1 < punches.length ? punches[h + 1] - fd : t + dec);
    if (back > t + fd / 2) {{ T.push(back); V.push(val(P, base, rest)); }} }}
  P.setValuesAtTimes(T, V);
  if (mode !== "level") for (var q = 1; q <= P.numKeys; q++) {{   // a punch: hard in, a long settle out (the token Settle shape)
    var dims = P.propertyValueType === PropertyValueType.TwoD_SPATIAL || P.propertyValueType === PropertyValueType.ThreeD_SPATIAL ? 1 : (P.value instanceof Array ? P.value.length : 1);
    var inE = [], outE = []; for (var d = 0; d < dims; d++) {{ inE.push(new KeyframeEase(0, 16)); outE.push(new KeyframeEase(0, 80)); }}
    try {{ P.setTemporalEaseAtKey(q, inE, outE); }} catch (e) {{}} }}
  done.push(L.name + " · " + P.name + ": " + P.numKeys + " keys" + (had ? " (replaced " + had + ")" : "")); }} }}
finally {{ app.endUndoGroup(); }}
return done.join("\\n");""", includes=())
    what = f"{len(times)} level samples" if mode == "level" else f"{len(punches)} {mode}"
    return f"{pathlib.Path(path).name} → {what}, {property} {rest} → {peak}\n{res}\nLook at it with contact_sheet (around a few {'hits' if mode != 'level' else 'loud passages'})."


def _words(words=None, words_path=None):
    """Word times as [[start, end, word], ...] from a list ([s, e, w] or {w, s, e}) or a words JSON file."""
    if words_path:
        d = json.loads(pathlib.Path(words_path).read_text(encoding="utf-8"))
        words = d.get("words", d.get("segments", d)) if isinstance(d, dict) else d
    out = []
    for w in words or []:
        if isinstance(w, dict):
            out.append([float(w.get("s", w.get("start", 0))), float(w.get("e", w.get("end", 0))), str(w.get("w", w.get("word", w.get("text", ""))))])
        else:
            out.append([float(w[0]), float(w[1]), str(w[2])])
    return out


def _boxed(comp, sizes, words, words_path, marks, colors, brand, caption_size, glow, check):
    """The boxed social cut (tools/ss_resize.jsx SSRZ.boxed)."""
    o = {k: v for k, v in dict(words=_words(words, words_path) or None, marks=marks, captionSize=caption_size, glow=glow,
                               colors=colors or ([c for c in _brand_colors(brand)][:3] if brand else None)).items() if v is not None}
    if brand and not colors:
        f = _brand.load(brand).get("identity", {}).get("fonts") or {}
        fonts = {k: [f[k]] for k in ("title", "text") if f.get(k)}
        if fonts: o["fonts"] = fonts
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), r;
app.beginUndoGroup("Motion DNA: boxed social cut");
try {{ r = SSRZ.boxed(c, {js(sizes or [])}, {js(o)}); }} finally {{ app.endUndoGroup(); }}
var lines = []; for (var i = 0; i < r.length; i++) lines.push(SSRZ.describeBoxed(r[i]));
return lines.join("\\n");""", includes=("ss_presets.jsx", "ss_text.jsx", "ss_resize.jsx"))
    return res + "\nEverything stays live: the screen is the film's own comp; restyle BG / Text / Highlight / Radius on 'SC · boxed'. Look at each size with render_frame" + \
        (" and run check_layout on it." if check else ".")


def t_resize_comp(comp=None, sizes=None, mode=None, safe=None, suffix=None, check=True, words=None, words_path=None, marks=None, colors=None, brand=None,
                  caption_size=None, glow=None):
    """Social resizes (tools/ss_resize.jsx): duplicates the comp per size, keeps every keyframe, reframes on rig nulls, then
    runs the layout QA on each new comp. mode boxed: the boxed social cut (SSRZ.boxed)."""
    if mode == "boxed":
        return _boxed(comp, sizes, words, words_path, marks, colors, brand, caption_size, glow, check)
    o = {k: v for k, v in dict(mode=mode, safe=safe, suffix=suffix).items() if v is not None}
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), r;
app.beginUndoGroup("Motion DNA: social resizes");
try {{ r = SSRZ.resize(c, {js(sizes or [])}, {js(o)}); }} finally {{ app.endUndoGroup(); }}
var lines = [], names = [];
for (var i = 0; i < r.length; i++) {{ lines.push(SSRZ.describe(r[i])); names.push(r[i].name); }}
return names.join("|") + "\\n" + c.name + " (" + c.width + "x" + c.height + ") -> " + r.length + " resize(s), every keyframe kept:\\n" + lines.join("\\n");""",
                  includes=("ss_presets.jsx", "ss_resize.jsx"))
    names, _, text = res.partition("\n")
    text += "\nAdjust a framing by moving or scaling its 'SS resize · content' / 'SS resize · bg' nulls (shy guide layers)."
    if check:
        text += "\n" + t_check_layout(names.split("|"))
    return text + "\nLook at each size with render_frame(comp=...)."


FILM_INCLUDES = ("ss_presets.jsx", "ss_shapes.jsx", "ss_behaviors.jsx", "ss_looks.jsx", "ss_elements.jsx", "ss_transitions.jsx", "ss_text.jsx", "ss_film.jsx")


def t_build_film(film, formats=None, regions=None, full=False, check=True, dry_run=False, slice=6):
    """Film as data (tools/film.py + tools/ss_film.jsx): lint the film JSON, then build or update one comp per format x
    region. Only elements whose resolved data changed are rebuilt; layers added by hand stay."""
    import film as _film
    path = pathlib.Path(film)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        return f"film not found: {path}"
    try:
        spec = _film.load(path)
        variants = _film.check(spec, formats, regions)
    except (_film.FilmError, ValueError, OSError) as e:
        return f"film not readable: {e}"
    out, comps = [], []
    for f, r, plan in variants:
        name = plan["comp"]["name"]
        errs = [i for i in plan["issues"] if i[0] == "error"]
        warns = [i for i in plan["issues"] if i[0] == "warning"]
        head = f"{name} ({plan['comp']['w']}x{plan['comp']['h']}, {len(plan['elements'])} elements)"
        lines = [f"  {lvl}: {eid}: {msg}" for lvl, eid, msg in errs + warns]
        if errs:
            out.append(head + ": NOT BUILT, fix the film first\n" + "\n".join(lines))
            continue
        if dry_run:
            out.append(head + ": plan OK" + ("\n" + "\n".join(lines) if lines else ""))
            continue
        pj = js(plan)
        built, res = [], None
        try:
            res = json.loads(run_jsx(f"""app.beginUndoGroup("Motion DNA film: setup");
var r; try {{ r = SSF.setup({pj}, {js({"full": bool(full)})}); }} finally {{ app.endUndoGroup(); }}
return SSF.enc(r);""", includes=FILM_INCLUDES))
            todo, step = res["build"], max(1, int(slice))
            for i in range(0, len(todo), step):
                built += json.loads(run_jsx(f"""app.beginUndoGroup("Motion DNA film: build");
var r; try {{ r = SSF.build({pj}, {js(todo[i:i + step])}); }} finally {{ app.endUndoGroup(); }}
return SSF.enc(r);""", includes=FILM_INCLUDES, timeout=240))
            fin = json.loads(run_jsx(f"""app.beginUndoGroup("Motion DNA film: markers");
var r; try {{ r = SSF.finish({pj}); }} finally {{ app.endUndoGroup(); }}
return SSF.enc(r);""", includes=FILM_INCLUDES))
        except (RuntimeError, ValueError, KeyError) as e:   # what was built stays registered: the next build_film resumes there
            msg = str(e).strip()
            if "No answer from After Effects" in msg:
                why = ("A build job timed out; After Effects may still be finishing it. Wait, then run build_film again "
                       "(lower slice for heavy elements): finished elements are kept, nothing is built twice.")
            elif isinstance(e, RuntimeError):
                why = "Fix that element in the film and run build_film again: what is built stays."
            else:
                why = "After Effects answered something unreadable; run build_film again: what is built stays."
            out.append(f"{head}: STOPPED. Built {', '.join(built) or 'nothing'} before: {msg[:600]}\n{why}")
            continue
        verb = "created" if res["made"] else ("rebuilt in full" if res["full"] else "updated")
        txt = (f"{head}: {verb}. Built {len(built)}: {', '.join(built) or 'nothing'}. Kept {len(res['kept'])}"
               + (f". Removed {', '.join(res['removed'])}" if res["removed"] else "") + ".")
        if fin["placeholders"]:
            txt += "\n  placeholders to replace: " + ", ".join(fin["placeholders"])
        txt += "".join("\n  zone: " + w for w in fin["warnings"])
        if lines:
            txt += "\n" + "\n".join(lines)
        out.append(txt)
        comps.append(name)
    if check and comps:
        out.append(t_check_layout(comps))
    if comps:
        out.append("Look at each format with render_frame(comp=...). A review note is a data edit in the film JSON and build_film again.")
    return "\n".join(out)


MEDIA_EXT = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mxf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".psd", ".ai", ".pdf",
             ".svg", ".exr", ".webp", ".mp3", ".wav", ".aif", ".aiff", ".m4a", ".aac"}
MEDIA_TYPES = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm", "image/png": ".png", "image/jpeg": ".jpg",
               "image/gif": ".gif", "image/webp": ".webp", "image/tiff": ".tif", "image/svg+xml": ".svg", "audio/mpeg": ".mp3",
               "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/wave": ".wav", "audio/mp4": ".m4a", "audio/aac": ".aac"}
MAX_DOWNLOAD = 2 * 1024 ** 3   # 2 GB


def _sniff_ext(head):
    for sig, ext in ((b"\x89PNG", ".png"), (b"\xff\xd8\xff", ".jpg"), (b"GIF8", ".gif"), (b"ID3", ".mp3"), (b"\x1aE\xdf\xa3", ".webm")):
        if head.startswith(sig):
            return ext
    if head[4:8] == b"ftyp":
        return ".mov" if head[8:10] == b"qt" else ".mp4"
    if head[:4] == b"RIFF":
        return ".wav" if head[8:12] == b"WAVE" else ".webp" if head[8:12] == b"WEBP" else ""
    return ""


def _safe_name(s):
    import re
    import urllib.parse
    s = re.sub(r'[<>:"/\|?*\x00-\x1f%]', "_", urllib.parse.unquote(str(s))).strip(" .")
    return s[:120] or f"media_{int(time.time())}"


def _download(url, folder, name):
    """Streams url into folder (a .part file renamed when complete); returns the path. Refuses web pages and huge files."""
    import shutil
    import urllib.parse
    import urllib.request
    base = _safe_name(name or pathlib.Path(urllib.parse.urlparse(url).path).name)
    stem, ext = (base[: -len(pathlib.Path(base).suffix)], pathlib.Path(base).suffix.lower()) if pathlib.Path(base).suffix.lower() in MEDIA_EXT else (base, "")
    part = folder / f"{stem}.{int(time.time() * 1000)}.part"
    ctype = ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MotionDNA/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            ctype = r.headers.get_content_type()
            if ctype == "text/html":
                raise RuntimeError("the URL answers with a web page, not a media file (a login or an expired link?)")
            if int(r.headers.get("Content-Length") or 0) > MAX_DOWNLOAD:
                raise RuntimeError("the file is larger than 2 GB")
            got, t0 = 0, time.time()
            with open(part, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    got += len(chunk); f.write(chunk)
                    if got > MAX_DOWNLOAD or time.time() - t0 > 1800:
                        raise RuntimeError("the download is larger than 2 GB or took over 30 minutes")
    except RuntimeError:
        part.unlink(missing_ok=True); raise
    except Exception as e:   # python.org's Python on macOS has no CA certificates: curl uses the system's
        part.unlink(missing_ok=True)
        if "CERTIFICATE" not in str(e).upper() and "SSL" not in str(e).upper():
            raise
        r = subprocess.run(["curl", "-fsSL", "--max-time", "1800", "--max-filesize", str(MAX_DOWNLOAD), "-o", str(part), url], capture_output=True, text=True)
        if r.returncode != 0:
            part.unlink(missing_ok=True)
            raise RuntimeError("download failed: " + (r.stderr.strip() or str(e)))
    head = part.read_bytes()[:64]
    if head.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        part.unlink(missing_ok=True)
        raise RuntimeError("the URL answers with a web page, not a media file (a login or an expired link?)")
    ext = ext or MEDIA_TYPES.get(ctype, "") or _sniff_ext(head)
    path = folder / f"{stem}{ext}"
    if path.exists():
        path = folder / f"{stem}_{int(time.time())}{ext}"
    part.replace(path)
    return path


def t_import_media(source, comp=None, time_s=None, dest=None, name=None, fit=True, layer=True, credit=None):
    """Brings generated or local media into AE: an https URL (Krea, Flora, Figma exports…) is downloaded first.
    Every import gets its entry in the project's credits.json: what the URL or file tells (generator, ComfyUI prompt and
    model, a free pack's license) merged with `credit` (source, model, prompt, author, license, title, url, kind)."""
    src = str(source).strip()
    project = _project_folder()
    if src.lower().startswith(("http://", "https://")):
        if dest:
            folder = pathlib.Path(dest).expanduser().resolve()
        else:   # next to the open AE project, else renders/generated (git-ignored)
            folder = project / "generated"
        folder.mkdir(parents=True, exist_ok=True)
        try:
            path = _download(src, folder, name)
        except Exception as e:
            return f"download failed: {e}"
    else:
        path = pathlib.Path(src).expanduser().resolve()
        if not path.exists():
            return f"not found: {src}"
    if path.suffix.lower() == ".webp":
        return f"saved {path.as_posix()} — After Effects does not import WebP: convert it (ffmpeg -i in.webp out.png) and call import_media with the PNG"
    if not path.suffix:
        return f"saved {path.as_posix()} — its type is unknown (no extension): rename it with the right extension and call import_media with the file"
    at = "c.time" if time_s is None else str(float(time_s))
    # the comp is found first: a missing comp must not leave a stray item in the project
    body = f"""var c = {'findComp(' + js(comp) + ')' if layer else 'null'};
app.beginUndoGroup("Motion DNA import (MCP)");
try {{
var it = app.project.importFile(new ImportOptions(new File({js(path.as_posix())})));
if ({js(name)}) it.name = {js(name)};
if (!c) return "imported " + it.name + " (project panel only)";
var L = c.layers.add(it); L.startTime = {at};
if ({'true' if fit else 'false'} && it.width && it.height) {{ var s = Math.max(c.width / it.width, c.height / it.height) * 100; L.property("ADBE Transform Group").property("ADBE Scale").setValue([s, s, 100]); }}
return "imported " + it.name + " as layer " + L.index + " in " + c.name + " at " + L.startTime.toFixed(2) + " s";
}} finally {{ app.endUndoGroup(); }}"""
    res = ("saved " if src.lower().startswith("http") else "file ") + path.as_posix() + "\n" + run_jsx(COMP_JS + body, includes=())
    return res + _credit(lambda: _import_credit(src, path, credit), project)


def _import_credit(src, path, credit):
    import credits
    web = src if src.lower().startswith("http") else None
    auto = credits.classify(path, web)
    if web:
        auto["url"] = auto.get("url") or web
    kind = {".wav": "sound", ".mp3": "sound", ".aif": "sound", ".aiff": "sound", ".m4a": "sound", ".mov": "video", ".mp4": "video",
            ".webm": "video"}.get(path.suffix.lower(), "image")
    if credit is not None and not isinstance(credit, dict):
        credit = {"source": str(credit)}   # credit="Flora" means the source
    given = {k: v for k, v in dict(credit or {}).items() if k in ("source", "model", "prompt", "author", "license", "title", "url", "kind", "id") and v}
    e = {"kind": kind, **auto, **given, "file": str(path), "via": "import_media"}
    if e.get("url"):   # signed CDN links expire and carry tokens: keep the address only
        e["url"] = str(e["url"]).split("?")[0].split("#")[0]
    return e


def t_apply_spring(name=None, layers=None, comp=None, props=None):
    """Springs and named eases from react-spring and anime.js (library/springs.json) as expressions on keyed properties."""
    curves = json.loads((ROOT / "library" / "springs.json").read_text(encoding="utf-8"))["curves"]
    if not name:
        return "\n".join(f"{c['name']}: {c['kind']}, overshoot {c['overshoot_pct']} %" + (f", settles in {c['settle_s']} s" if c.get("settle_s") else "") +
                         f", closest token {c['nearest_token']['name']}" for c in curves if c.get("ae_expression"))
    hit = [c for c in curves if c["name"].lower() == name.lower()] or [c for c in curves if name.lower() in c["name"].lower()]
    if not hit or not hit[0].get("ae_expression"):
        return f"no spring or ease named {name}: call apply_spring with no name to list them"
    c = hit[0]; match = {"position": "ADBE Position", "scale": "ADBE Scale", "rotation": "ADBE Rotate Z", "opacity": "ADBE Opacity"}
    ms = [match.get(p.lower(), p) for p in (props or ["position", "scale", "rotation"])]
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), Ls = findLayers(c, {js(layers or [])}), ms = {js(ms)}, n = 0, names = [];
app.beginUndoGroup("Motion DNA spring (MCP)");
try {{ for (var i = 0; i < Ls.length; i++) for (var j = 0; j < ms.length; j++) {{
  var p = Ls[i].property("ADBE Transform Group").property(ms[j]);
  if (p && p.numKeys >= 2 && p.canSetExpression) {{ p.expression = {js(c['ae_expression'])}; n++; names.push(Ls[i].name + " " + p.name); }} }}
}} finally {{ app.endUndoGroup(); }}
return n ? {js(c['name'])} + " on " + names.join(", ") + ". The move now takes the spring's curve between keys 1 and 2: space those keys about {c.get('settle_s', 0.7)} s apart for its natural timing." : "no keyed property found (needs 2+ keys on " + ms.join(", ") + ")";""", includes=())


def t_physics(mode="fall", layers=None, comp=None, t=None, duration=3.0, gravity=1.0, bounce=0.25, stagger=0.12, circles=None, every=1):
    """Real 2D physics (matter.js) for layers, baked to Position and Rotation keyframes."""
    sys.path.insert(0, str(ROOT / "tools")); import physics_bake
    info = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), Ls = findLayers(c, {js(layers or [])}), t = {js(t)} === null ? c.time : {js(t)}, out = [c.width + "|" + c.height + "|" + c.frameRate + "|" + t];
for (var i = 0; i < Ls.length; i++) {{ var L = Ls[i], tg = L.property("ADBE Transform Group");
  if (L.threeDLayer || L.parent) throw new Error(L.name + ": physics works on 2D layers without a parent");
  var r = L.sourceRectAtTime(t, false), p = tg.property("ADBE Position").valueAtTime(t, false), a = tg.property("ADBE Anchor Point").valueAtTime(t, false), s = tg.property("ADBE Scale").valueAtTime(t, false);
  out.push([L.index, L.name.replace(/\\|/g, "/"), p[0], p[1], a[0], a[1], s[0] / 100, s[1] / 100, tg.property("ADBE Rotate Z").valueAtTime(t, false), r.left, r.top, r.width, r.height].join("|")); }}
return out.join("\\n");""", includes=())
    head, *rows = info.strip().split("\n"); W, H, fps, t0 = map(float, head.split("|"))
    ls, geo = [], {}
    for r in rows:
        idx, name, px, py, ax, ay, sx, sy, rot, left, top, rw, rh = r.split("|"); px, py, ax, ay, sx, sy, rot, left, top, rw, rh = map(float, (px, py, ax, ay, sx, sy, rot, left, top, rw, rh))
        ox, oy = (left + rw / 2 - ax) * sx, (top + rh / 2 - ay) * sy   # anchor -> centre of the visible content, in comp px
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        cx, cy = px + ox * cr - oy * sr, py + ox * sr + oy * cr
        geo[idx] = (ox, oy, name)
        ls.append({"id": idx, "cx": cx, "cy": cy, "w": rw * abs(sx), "h": rh * abs(sy), "angle_deg": rot, "circle": bool(circles and name in circles)})
    paths = physics_bake.simulate(physics_bake.spec_for(ls, {"w": W, "h": H, "fps": fps}, mode, duration, gravity, bounce, stagger))
    keys = {}
    for idx, path in paths.items():   # body centre + angle -> the layer's position (its anchor) and rotation
        ox, oy, _ = geo[idx]; ts, ps, rs = [], [], []
        for f, (x, y, ang) in enumerate(path):
            if f % max(1, int(every)) and f != len(path) - 1: continue
            c_, s_ = math.cos(ang), math.sin(ang)
            ts.append(round(t0 + f / fps, 5)); ps.append([round(x - (ox * c_ - oy * s_), 2), round(y - (ox * s_ + oy * c_), 2)]); rs.append(round(math.degrees(ang), 3))
        keys[idx] = (ts, ps, rs)
    body = "".join(f"""apply(c.layer({idx}), {json.dumps(ts)}, {json.dumps(ps)}, {json.dumps(rs)});\n""" for idx, (ts, ps, rs) in keys.items())
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), n = 0;
function apply(L, ts, ps, rs) {{ var tg = L.property("ADBE Transform Group"), P = tg.property("ADBE Position"), R = tg.property("ADBE Rotate Z");
  if (P.dimensionsSeparated) P.dimensionsSeparated = false;
  for (var k = P.numKeys; k >= 1; k--) P.removeKey(k); for (var k = R.numKeys; k >= 1; k--) R.removeKey(k);
  var p3 = []; for (var i = 0; i < ps.length; i++) p3.push([ps[i][0], ps[i][1], P.value.length > 2 ? P.value[2] : 0].slice(0, P.value.length));
  P.setValuesAtTimes(ts, p3); R.setValuesAtTimes(ts, rs); n++; }}
app.beginUndoGroup("Motion DNA physics (MCP): {mode}");
try {{ {body} }} finally {{ app.endUndoGroup(); }}
return n;""", includes=())
    return (f"physics {mode} on {res} layers from {t0:.2f} s for {duration} s (matter.js, gravity {gravity}, bounce {bounce}): Position and Rotation baked, "
            f"one key every {max(1, int(every))} frame(s); their old keys on those two properties were replaced. Look at it with render_frame, then add_sound (impacts read better with a hit).")


def t_gl_transition(name=None, outgoing=None, incoming=None, comp=None, at_s=None, duration=0.8, ease="Cruise", kind=None):
    """A gl-transitions shader as a luma matte between two layers (tools/gl_matte.py)."""
    lib = json.loads((ROOT / "library" / "gl_transitions.json").read_text(encoding="utf-8"))["transitions"]
    clean = [t for t in lib if t["kind"] in ("wipe", "soft")]
    if not name:
        pick = [t for t in clean if not kind or t["kind"] == kind]
        return f"{len(pick)} transitions (wipe = hard edge, soft = with greys):\n" + "\n".join(f"{t['name']} ({t['kind']}): {t.get('description') or ', '.join(t.get('tags') or [])}" for t in pick)
    hit = [t for t in lib if t["name"].lower() == name.lower()]
    if not hit: return f"no transition {name}: call gl_transition with no name to list them"
    if hit[0]["kind"] == "excluded": return f"{name} is not offered: {hit[0].get('why', 'excluded')}. Call gl_transition with no name to list the others."
    if hit[0]["kind"] not in ("wipe", "soft"): return f"{name} is a '{hit[0]['kind']}' shader: as a matte it would only be a dissolve. Pick a wipe or soft one (call with no name)."
    if not (outgoing and incoming): return "give outgoing and incoming (layer names)"
    sys.path.insert(0, str(ROOT / "tools")); import gl_matte
    w, h, fps, at = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), B = findLayers(c, [{js(incoming)}])[0]; return [c.width, c.height, c.frameRate, {js(at_s)} === null ? (c.time > B.inPoint ? c.time : B.inPoint) : {js(at_s)}].join("|");""", includes=()).split("|")
    mov = gl_matte.render(hit[0]["name"], int(float(w)), int(float(h)), float(fps), float(duration), ease)
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), A = findLayers(c, [{js(outgoing)}])[0], B = findLayers(c, [{js(incoming)}])[0], at = {float(at)}, d = {float(duration)};
app.beginUndoGroup("Motion DNA gl transition (MCP): {hit[0]['name']}");
try {{
  if (B.index > A.index) B.moveBefore(A);   // the incoming clip sits above the outgoing one
  if (A.outPoint < at + d) try {{ A.outPoint = at + d; }} catch (e) {{}}   // footage that ends sooner keeps its length
  B.inPoint = at;
  var it = app.project.importFile(new ImportOptions(new File({js(pathlib.Path(mov).as_posix())}))), M = c.layers.add(it);
  M.name = "GL · {hit[0]['name']} · " + B.name; M.moveBefore(B); M.startTime = at;
  M.timeRemapEnabled = true; M.outPoint = Math.max(B.outPoint, at + d);   // the last (white) frame holds for the rest of the clip
  if (typeof B.setTrackMatte === "function") {{ B.setTrackMatte(M, TrackMatteType.LUMA); M.enabled = false; }}
  else B.trackMatteType = TrackMatteType.LUMA;
}} finally {{ app.endUndoGroup(); }}
return "{hit[0]['name']} ({hit[0]['license']}, by {hit[0].get('author', '?')}) from " + A.name + " to " + B.name + " at " + at.toFixed(2) + " s over " + d + " s on " + {js(ease)} + ": luma matte layer " + M.name;""", includes=()) + \
        _credit({"id": f"gl-transitions:{hit[0]['name']}", "kind": "code", "source": "gl-transitions", "title": hit[0]["name"], "author": hit[0].get("author", ""),
                 "license": hit[0].get("license", ""), "url": "https://github.com/gl-transitions/gl-transitions", "via": "gl_transition"})


def t_add_fx(kind=None, comp=None, at_s=None, duration=None, target=None, opts=None, colors=None, brand=None):
    """Effects made with open-source web libraries (library/web_fx.json), rendered with alpha and placed in the comp."""
    lib = json.loads((ROOT / "library" / "web_fx.json").read_text(encoding="utf-8"))["fx"]
    if not kind:
        return "\n".join(f"{f['name']} ({f['lib']}, energy {f['energy'][0]}-{f['energy'][1]}): {f['use']}" for f in lib)
    fx = next((f for f in lib if kind.lower() in (f["name"], f.get("page"))), None)
    if not fx: return f"no fx {kind}: call add_fx with no kind to list them"
    sys.path.insert(0, str(ROOT / "tools")); import web_capture
    info = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), t = {js(at_s)} === null ? c.time : {js(at_s)}, box = "";
var tn = {js(target)}; if (tn) {{ var L = c.layer(tn); if (!L) throw new Error("Layer not found: " + tn);
  var r = L.sourceRectAtTime(t, false), p = L.property("ADBE Transform Group").property("ADBE Position").valueAtTime(t, false), an = L.property("ADBE Transform Group").property("ADBE Anchor Point").valueAtTime(t, false), s = L.property("ADBE Transform Group").property("ADBE Scale").valueAtTime(t, false);
  box = [p[0] + (r.left - an[0]) * s[0] / 100, p[1] + (r.top - an[1]) * s[1] / 100, r.width * s[0] / 100, r.height * s[1] / 100].join(","); }}
return [c.width, c.height, c.frameRate, t, box].join("|");""", includes=())
    w, h, fps, t, box = info.split("|"); w, h, fps, t = int(float(w)), int(float(h)), float(fps), float(t)
    o = dict(opts or {})
    if brand and not colors: colors = _brand_colors(brand)
    if colors: o["colors"] = colors
    if box:
        bx, by, bw, bh = map(float, box.split(","))
        if fx["page"] == "scribble": o.setdefault("box", [bx, by, bw, bh])
        if fx["page"] in ("sparks", "confetti") and "bursts" not in o:
            o["bursts"] = [{"t": 0, "x": (bx + bw / 2) / w * 100, "y": (by + bh / 2) / h * 100}] + ([] if kind == "sparks" else [])
    dur = float(duration or fx["dur"])
    page = fx.get("page", fx["name"]); mov = web_capture.capture(page, o, w, h, fps, dur, fx["alpha"], warmup=fx.get("warmup", 0))
    place = "L.moveToEnd();" if fx["place"] == "bottom" else ""
    blend = 'L.blendingMode = BlendingMode.ADD;' if fx.get("blend") == "add" else ""
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA fx (MCP): {fx['name']}");
try {{ var it = app.project.importFile(new ImportOptions(new File({js(pathlib.Path(mov).as_posix())}))), L = c.layers.add(it);
  L.name = "FX · {fx['name']}" + ({js(target)} ? " · " + {js(target)} : ""); L.startTime = {t}; {place} {blend}
}} finally {{ app.endUndoGroup(); }}
return L.name + " at " + {t}.toFixed(2) + " s for {dur} s ({fx['lib']}), layer " + L.index;""", includes=()) + f"\nRendered {mov}. Look at it with render_frame; add_sound gives it its sound." + \
        _credit(lambda: _fx_credit(fx, page))


def _fx_credit(fx, page):
    try:
        libs = json.loads((ROOT / "tools" / "web_fx" / "libs.json").read_text(encoding="utf-8"))["libs"]
    except (OSError, ValueError, KeyError):
        libs = []
    lib = next((x for x in libs if page in x.get("pages", [])), {})
    return {"id": f"web_fx:{fx['name']}", "kind": "code", "source": lib.get("name") or fx["lib"], "title": fx["name"],
            "license": lib.get("license", "unknown"), "url": lib.get("repo", ""), "author": (lib.get("repo", "").split("/")[3:4] or [""])[0], "via": "add_fx"}


def _blender3d():
    sys.path.insert(0, str(ROOT / "tools")); import blender3d
    return blender3d


def t_render_3d(spec=None, spec_path=None, name=None, frames=None, still=None):
    """Phase 8: a 3D scene rendered by Blender in the background (research/platforms/blender/mdna_3d.py)."""
    lib = json.loads((ROOT / "library" / "3d.json").read_text(encoding="utf-8"))
    if not spec and not spec_path:
        return ("Look-dev presets (library/3d.json):\nrigs: " + "; ".join(f"{k} ({v['use']})" for k, v in lib["rigs"].items()) +
                "\nmaterials: " + "; ".join(f"{k} ({v['use']})" for k, v in lib["materials"].items()) +
                "\ncamera moves: " + "; ".join(f"{k} ({v['use']}, ease {v.get('ease')})" for k, v in lib["camera_moves"].items()) +
                "\nanchor points: " + ", ".join(lib["anchor_points"]) + " or [x, y, z] in the object's own units (before size/scale; a GLB: the model's units). A point on the object's far side is hidden when the object turns in front of it (self_occlude, off for origin/center)." +
                "\nSpec format: the docstring of research/platforms/blender/mdna_3d.py.")
    b3 = _blender3d()
    if spec:
        slug = re.sub(r"[^a-z0-9]+", "-", (name or spec.get("name") or "shot").lower()).strip("-") or "shot"
        d = ROOT / "renders" / "3d" / slug
        d.mkdir(parents=True, exist_ok=True)
        spec = dict(spec); spec.setdefault("out", ".")
        spec_path = d / "scene.json"
        spec_path.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    r = b3.render(spec_path, frames, still)
    msg = (f"Rendered {r['frames']} frame(s) in {r['seconds']} s into {r['out']}\nanchors: {', '.join(r['anchors']) or 'none'}\n"
           f"passes: {json.dumps(r['passes'])}\nNext: import_3d dir={json.dumps(r['out'])} (footage, anchor nulls, the matched camera, mattes) "
           "and pins for the live layers.")
    sp = json.loads(pathlib.Path(spec_path).read_text(encoding="utf-8"))
    if sp.get("markers") and still is None:
        pe = b3.pin_error(r["out"])["anchors"]
        msg += "\npin error against the markers (px): " + "; ".join(f"{k} max {v['max_px']} mean {v['mean_px']}" for k, v in pe.items())
    return msg


def t_import_3d(dir, comp=None, name=None, start=0, camera=True, pins=None, shadow=None, glow=None, shadow_color=None):
    """Phase 8: a Blender 3D render into the comp with its anchors (2D and 3D nulls), matched camera and mattes; pins live layers."""
    d = pathlib.Path(dir)
    if not (d / "anchors.json").exists():
        raise RuntimeError(f"No anchors.json in {d}: render it first with render_3d")
    shot = name or d.name
    body = COMP_JS + f"""var c = findComp({js(comp)});
var R = SS3D.importRender(c, {js(d.resolve().as_posix())}, {js(dict({"name": shot, "start": float(start or 0), "camera": bool(camera)}, **{k: v for k, v in (("shadow", shadow), ("glow", glow), ("shadow_color", shadow_color)) if v is not None}))});
var out = [R.layers.length + " layers for " + {js(shot)} + " (" + R.frames + " frames at " + R.fps + " fps" + (R.camera ? ", matched camera" : "") + ")"];
var P = {js(pins or [])};
for (var i = 0; i < P.length; i++) out.push(SS3D.pin(c, P[i].layer, {js(shot)}, P[i].anchor, P[i]));
return out.join("\\n");"""
    return run_jsx(body, includes=("ss_3d.jsx",)) + ("\nPin more layers with import_3d pins (or SS3D.pin in run_jsx); each pin is an expression with an "
                                                     "\"Pin offset\" effect to drag. Look at it with render_frame.")


def t_add_model(path, comp=None, name=None, move="static", ease=None, frames=None, start=0, angle=None, amount=None, distance=6,
                height=1, azimuth=0, lens=50, target=None, scale_pct=None, env=True, camera=True, hdri=None):
    """Phase 8: a GLB in After Effects' Advanced 3D renderer with a camera rig on a token curve."""
    p = pathlib.Path(path)
    if not p.exists():
        raise RuntimeError(f"No file {p}")
    o = {"name": name or p.stem, "move": move, "start": float(start or 0), "distance": distance, "height": height, "azimuth": azimuth,
         "lens": lens, "env": bool(env), "camera": bool(camera)}
    for k, v in (("ease", ease), ("frames", frames), ("angle", angle), ("amount", amount), ("target", target), ("scale_pct", scale_pct), ("hdri", hdri)):
        if v is not None:
            o[k] = v
    if p.suffix.lower() == ".glb":
        o["center"] = _blender3d().glb_center_blender(p)   # AE centres a model on its bounding box: put its origin back
    body = COMP_JS + f"""var c = findComp({js(comp)});
var R = SS3D.model(c, {js(p.resolve().as_posix())}, {js(o)});
return R.layers.join(", ") + " · renderer " + R.renderer + " · model scale " + R.scale_pct.toFixed(3) + " %";"""
    return run_jsx(body, includes=("ss_3d.jsx",)) + "\nThe comp now uses the Advanced 3D renderer (layer motion blur is off there). Look at it with render_frame."


def t_record_screen(action="status", scene=None, comp=None, time_s=None):
    """OBS Studio through obs-websocket (tools/obs_record.py): start or stop a screen recording; stop imports it."""
    sys.path.insert(0, str(ROOT / "tools")); import obs_record
    try:
        if scene: obs_record.run("scene", scene)
        out = obs_record.run(action)
    except (ConnectionRefusedError, OSError) as e:
        return f"OBS is not reachable ({e}): open OBS Studio and enable Tools > WebSocket Server Settings (port 4455; a password goes in OBS_WS_PASSWORD)"
    if action == "stop" and out:
        return f"recording saved: {out}\n" + t_import_media(out, comp=comp, time_s=time_s, fit=True)
    return out


def t_add_character(slug="the-agent", emotion="neutral", audio=None, text="", scale=6, style=None, perform=None, comp=None, x=None, y=None, at_s=0.0):
    """A character built in After Effects from its file (tools/character_kit.py): a pixel character as one body layer
    per emotion and mouth layers, or (style vector) the same character as a live shape-layer rig that rolls, gestures and talks."""
    sys.path.insert(0, str(ROOT / "tools")); import character_kit
    return character_kit.ae(slug, emotion, audio, text, scale, style=style, perform=perform, comp=comp, x=x, y=y, at=at_s or 0.0)


def t_lipsync(audio, text="", slug="the-agent", score=True):
    """Mouth shapes over time for a voice line (Rhubarb set A-H, X at rest) from its word timings, fitted to the voice
    and scored (correlation, lag, mouth shut while loud, flutter); returns the keys and the score."""
    sys.path.insert(0, str(ROOT / "tools")); import character_kit
    a = pathlib.Path(audio).resolve(); v = character_kit.lipsync(a, text); head = ""
    if score:
        v, b, f = character_kit.fit(v, a)
        head = (f"score raw: corr {b['corr']}, lag {b['best_lag_frames']:+d} f, shut while loud {b['shut_while_loud']:.0%}, flutter {b['flutter']:.0%}"
                f" -> fitted: corr {f['corr']}, lag {f['best_lag_frames']:+d} f, shut while loud {f['shut_while_loud']:.0%}, flutter {f['flutter']:.0%}\n")
    return head + f"{len(v)} mouth keys: " + " ".join(f"{k['t']:.2f}:{k['v']}" for k in v[:40]) + (" …" if len(v) > 40 else "")


def t_zoom_chain(comp=None, scenes=4, comps=None, labels=None, colors=None, hold=0.6, dive=1.2, round=0.35, creep=0.06, ease="Cruise", name="ZOOM", at_s=0.0):
    """An infinite zoom chain built natively (tools/ss_craft.jsx SSCR.zoomChain): scenes that zoom into each other through
    live PORTAL guides, the last opening into the first so it loops."""
    o = {"scenes": scenes, "comps": comps, "labels": labels, "colors": colors, "hold": hold, "dive": dive, "round": round,
         "creep": creep, "ease": ease, "name": name, "t": at_s or 0}
    return run_jsx(COMP_JS + f"""var c = findComp({js(comp)}); app.beginUndoGroup("Motion DNA zoom chain");
try {{ var r = SSCR.zoomChain(c, {json.dumps({k: v for k, v in o.items() if v is not None})});
var n = []; for (var i = 0; i < r.scenes.length; i++) n.push(r.scenes[i].name);
return c.name + ": zoom chain of " + r.scenes.length + " scenes, loops every " + r.loop.toFixed(2) + " s. Scenes (edit them; move or scale each PORTAL guide inside to aim the dive): " + n.join(", ") + ". Camera null: " + r.camera.name + " (Depth, Roundness, Loop).";
}} finally {{ app.endUndoGroup(); }}""", includes=("ss_presets.jsx", "ss_craft.jsx")) + "\nCheck it with render_frame; a render should pass python tools/motion_qa.py <render> --loop."


def t_screen_replace(clip=None, comp=None, layer=None, corners=None, key="auto", content=None, matte=None, tolerance=12, bleed=6, reflection=30, name="SCREEN"):
    """Screen replacement inside footage: tracks the screen's four corners (tools/screen_track.py, perspective, re-found
    on the key) and pins a live comp into it, what crosses the screen kept in front (tools/ss_craft.jsx SSCR.screenPin)."""
    if layer and not clip:   # the clip is a layer already in the comp
        clip = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), L = c.layer({js(layer)}); if (!L || !L.source || !L.source.file) throw new Error("No footage layer " + {js(layer)});
return L.source.file.fsName;""", includes=())
    if not clip: return "Give clip (a video file) or layer (a footage layer in the comp)."
    src = pathlib.Path(str(clip).strip()).resolve()
    if not src.exists(): return f"No clip at {src}"
    out = ROOT / "research/mcp" / f"screen_{src.stem}.json"; out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / "tools/screen_track.py"), str(src), str(out), "--key", str(key)]
    cmd += (["--corners", ",".join(str(float(v)) for v in corners)] if corners else ["--auto"])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode or not out.exists(): return "screen_track failed: " + (r.stderr or r.stdout)[-800:]
    o = {"content": content, "matte": matte, "tolerance": tolerance, "bleed": bleed, "reflection": reflection, "name": name}
    msg = run_jsx(COMP_JS + f"""var c = findComp({js(comp)}), L = {js(layer)} ? c.layer({js(layer)}) : null, file = new File({js(src.as_posix())});
if (!L) {{ var it = null; for (var i = 1; i <= app.project.numItems; i++) {{ var q = app.project.item(i); if (q instanceof FootageItem && q.file && q.file.fsName === file.fsName) it = q; }}
  if (!it) it = app.project.importFile(new ImportOptions(file)); L = c.layers.add(it); }}
app.beginUndoGroup("Motion DNA screen replace");
try {{ var pin = SSCR.screenPin(c, L, {js(out.as_posix())}, {json.dumps({k: v for k, v in o.items() if v is not None})}), P = pin.controller.name;
return c.name + ": screen pinned on " + L.name + " (controller " + P + ": Bleed, Reflection, Feather, Brightness; corner nulls " + P + " · UL/UR/LL/LR are editable keys).";
}} finally {{ app.endUndoGroup(); }}""", includes=("ss_presets.jsx", "ss_craft.jsx"))
    return r.stdout.strip().splitlines()[-1] + "\n" + msg + "\nCheck the frames where something crosses the screen with render_frame."


def t_add_sound(cues=None, comp=None, auto=True, bed=None, gain_db=0, density="few", replace=True):
    """Sound effects made in code (tools/sound_kit.py, Tone.js) under a comp, as one audio layer 'Motion DNA sound'."""
    sys.path.insert(0, str(ROOT / "tools")); import sound_kit
    head, *rows = run_jsx(f"$.global.SOUND_COMP = {js(comp or '')}; return $.evalFile(new File({js((ROOT / 'tools' / 'sound_events.jsx').as_posix())}));",
                          includes=()).strip().split("\n")
    name, dur, fps, w, folder = head.split("|", 4)
    events = [dict(zip(("t", "kind", "value", "layer"), r.split("|", 4)[1:])) for r in rows if r.startswith("E|")]
    seen = sound_kit.cues_from_events(events, float(w), float(fps), density) if auto else []
    track = list(cues) + [c for c in seen if c["why"].startswith("marker")] if cues else seen
    if not track and not bed:
        return f"{name}: nothing on screen calls for a sound (no cuts, moves, pops, text or 'sfx:' markers). Pass cues to place them by hand."
    for c in track: c["gain"] = c.get("gain", 0) + float(gain_db or 0)
    out_dir = (pathlib.Path(folder) if folder else ROOT / "renders") / "sound"; out_dir.mkdir(parents=True, exist_ok=True)
    wav = out_dir / (_safe_name(name) + "_mdna_sound.wav")
    sound_kit.render({"duration": float(dur), "cues": track, **({"bed": bed} if bed else {})}, str(wav))
    res = run_jsx(COMP_JS + f"""var c = findComp({js(comp)});
app.beginUndoGroup("Motion DNA sound (MCP)");
try {{
  if ({'true' if replace else 'false'}) for (var i = c.numLayers; i >= 1; i--) if (c.layer(i).name === "Motion DNA sound") {{ var src = c.layer(i).source; c.layer(i).remove(); if (src && src.usedIn.length === 0) src.remove(); }}
  var it = app.project.importFile(new ImportOptions(new File({js(wav.as_posix())}))), L = c.layers.add(it);
  L.name = "Motion DNA sound"; L.startTime = 0; L.moveToEnd();
}} finally {{ app.endUndoGroup(); }}
return "layer " + L.index;""", includes=())
    lines = [f"{c['t']:.2f} s  {c['sfx']}" + (f" (take {c['take'] + 1})" if c.get("take") else "") + (f"  · {c['why']}" if c.get("why") else "") for c in track]
    cred = _credit({"kind": "sound", "file": str(wav), "source": "Motion DNA sound kit (made in code, Tone.js MIT)", "license": "own",
                    "title": wav.stem, "via": "add_sound"}, out_dir.parent)
    return (f"Motion DNA sound in {name}: {len(track)} cues" + (f" + a {bed.get('mood', 'pulse')} bed" if bed else "") + f", {res}, {wav.as_posix()}\n" + "\n".join(lines) +
            "\nTo change it, call add_sound again with cues (edit this list), or put a layer or comp marker 'sfx: hit' on a moment." + cred)


def t_credits(action="check", use="commercial", entry=None, project_dir=None, all=True):
    """credits.json of the open project: check licenses against the use (and every footage file in the AE project), print
    the end credits, list, or add an entry by hand (a VO or a track made outside Motion DNA)."""
    import credits
    folder = pathlib.Path(project_dir) if project_dir else _project_folder()
    if action == "add":
        if not entry or not (entry.get("file") or entry.get("title")):
            return "give entry {file or title, source, license, author, model, prompt, url, kind}"
        base = credits.classify(entry["file"]) if entry.get("file") else {}
        return _credit({**base, **entry, "via": "credits add", "license_by_hand": bool(entry.get("license"))}, folder).strip()
    if action == "list":
        items = credits.load(folder)["items"]
        return "\n".join(f"{e.get('license', '?'):<11} {e.get('source', '?')} · {e.get('title') or e.get('file') or e.get('id')}" for e in items) or f"no credits.json entries in {folder.as_posix()}"
    if action == "text":
        return credits.text(folder, bool(all))
    files = []
    if not project_dir:   # footage the AE project uses: catches material brought in by hand, by run_jsx or before this phase
        try:
            raw = run_jsx("""var out = []; for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i);
  if (it instanceof FootageItem && it.file && it.usedIn.length) out.push(it.file.fsName); } return out.join("\\n");""", includes=())
            files = [x for x in raw.splitlines() if x.strip()]
        except RuntimeError:
            files = []
    txt, bad = credits.report(folder, use, files, bool(all))
    return txt + ("\n\nNOT READY: fix the ✗ lines (replace the material or record its license) before delivery." if bad else "")


FLORA_JS = f'if (typeof mdna_flora_list !== "function") $.evalFile(new File({json.dumps((ROOT / "panel/host/host.jsx").as_posix())}));\n'


def t_flora_queue():
    return run_jsx(FLORA_JS + "return mdna_flora_list();", includes=())


def t_flora_mark(layers=None, prompt=None, model=None, duration=None, status=None):
    a = {k: v for k, v in {"names": layers, "prompt": prompt, "model": model, "duration": duration, "status": status}.items() if v is not None}
    return run_jsx(FLORA_JS + f"return mdna_flora_mark({js(json.dumps(a))});", includes=())


def t_run_jsx(code, timeout_s=180):
    return run_jsx(code, timeout=timeout_s)


TOOLS_DEF = [
    ("ae_status", t_ae_status, "After Effects status: version, project, active comp, selection, whether the Motion DNA panel is loaded.", {}),
    ("list_presets", t_list_presets, "List library presets (one line each: kind|name|channels|energy|use). Filter by kind (motion|text|fx|recipe), energy (soft|medium|dynamic), family (own|classic|recipe) or a text query. Pick presets from this before applying.",
     {"kind": {"type": "string"}, "energy": {"type": "string"}, "family": {"type": "string"}, "query": {"type": "string"}}),
    ("list_packs", t_list_packs, "List styles (Dynamic, Elegant, Modern, Playful, Tech, Calm Modern…) with their tags (energy range, tones, curve, transition) and which preset each layer role gets.", {}),
    ("read_brief", t_read_brief, "Call FIRST when a request is open (\"I want a video for…\", \"make something for our launch\"), before building. It reads the user's words (English or Spanish) against library/intake.json and returns: direct vs open; what the request already says (energy, assets, length); candidates of different kinds (code-rendered templates, techniques, styles, characters, kit families) with what each needs; 2-3 routes to propose; and only the questions still open (purpose, assets, length, energy, the line). Ask those questions briefly with their options, propose the routes in plain words, build the one chosen, then call again with project_dir and chose=[ids] so the next brief in that project offers something different. A precise order comes back as direct: just do it.",
     {"text": {"type": "string"}, "project_dir": {"type": "string"}, "chose": {"type": "array", "items": {"type": "string"}}}),
    ("list_tags", t_list_tags, "The tag vocabulary: every preset with roles, targets, channels, direction, energy range (1 calm … 5 explosive) and tones; the curves and techniques with theirs. Filter by role, target, tone, energy, kind. Use it to choose or combine moves for a feel.",
     {"role": {"type": "string"}, "target": {"type": "string"}, "tone": {"type": "string"}, "energy": {"type": "integer"}, "kind": {"type": "string"}}),
    ("match_reference", t_match_reference, "Compare a reference analysis (a brand or video placed in an energy range and tones, with observed moves, curves and techniques; schema in library/references/_schema.md) with the library: what already fits, how to build each observed move (preset + curve + duration), the gaps to create, and a proposed style. Pass profile_path (library/references/<slug>.json) or profile_json.",
     {"profile_path": {"type": "string"}, "profile_json": {"type": "string"}}),
    ("suggest_mix", t_suggest_mix, "Ranked move x curve x duration combinations for a layer (role: enter/exit/emphasis/loop/transition, target: title/text/shape/icon/logo/ui/media/footage/background) and a feel (tones, energy 1-5, avoid). Each line says how to apply it.",
     {"role": {"type": "string"}, "target": {"type": "string"}, "tones": {"type": "array", "items": {"type": "string"}}, "energy": {"type": "integer"},
      "avoid": {"type": "array", "items": {"type": "string"}}, "limit": {"type": "integer"}}),
    ("list_assets", t_list_assets, "List the assets on this machine: licensed packs (never in the repo) and the free CC0 packs in assets.free/ (flag cc0): SFX, music, overlays, VFX image sequences (fire, smoke, explosions) and particle textures, with category, seconds, loudness and flags. source='freesound' (or 'all') also searches Freesound online, CC0 only by default (license='by' adds CC-BY, whose credit is written for you; NonCommercial is never offered), with seconds, author and a preview link; preview=<id> saves one preview MP3 for the user to hear. Without the owner's Freesound key (kept in the OS keychain) or offline it falls back to the local packs and the Freesound sounds downloaded before.",
     {"type": {"type": "string", "description": "sfx | music | overlay | vfx | texture"}, "category": {"type": "string"}, "query": {"type": "string"}, "limit": {"type": "integer"},
      "source": {"type": "string", "enum": ["local", "freesound", "all"]}, "license": {"type": "string", "enum": ["cc0", "by"]},
      "min_s": {"type": "number"}, "max_s": {"type": "number"}, "preview": {"type": "string", "description": "a Freesound id: save its preview MP3"}}),
    ("list_resources", t_list_resources, "Catalog of outside resources Claude may use, each with its license checked: AE scripts and expression libraries, easing math, render automation, VFX footage (fire, smoke, explosions), motion graphics, textures, icons, sound effects, royalty-free music and local generators. Says whether credit is needed, whether it can live in the repo or stays local, how to get it and when to use it. Nothing here is downloaded by itself: ask the user before downloading.",
     {"category": {"type": "string", "description": "ae_script | expression_lib | easing_math | render_automation | import_export | shape_tools | audio_tools | vfx_footage | motion_graphics | textures | illustration_icons | sfx | music | generator"},
      "query": {"type": "string"}, "commercial_only": {"type": "boolean", "description": "default true"}, "no_attribution": {"type": "boolean"},
      "include_excluded": {"type": "boolean", "description": "also list what was ruled out and why"}, "limit": {"type": "integer"}}),
    ("list_layers", t_list_layers, "List the layers of a comp (default: the active comp) with type, timing and selection.", {"comp": {"type": "string"}}),
    ("apply_preset", t_apply_preset, "Apply a preset to layers (by name, or the selected layers) of a comp (default: active). A layer that already moves keeps its animation (existing=modify, default: its keyframe values stay, it gets the preset's curve and the duration factor) or loses it (existing=replace); a layer with no animation gets the preset generated. phase in|out|both. With marker_timing the layer gets 'SS in'/'SS out' markers: dragging them retimes the animation. Tuning (same as the panel's Controls): duration multiplier (0.5-2), intensity (0.25-2, scales the travel), direction (as designed | mirror horizontal | mirror vertical | mirror both), ease (token: Land, Settle, Launch, Cruise, Surge, Ramp, Whip, Flat).",
     {"preset": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"},
      "phase": {"type": "string", "enum": ["in", "out", "both"]}, "stagger_frames": {"type": "number"}, "marker_timing": {"type": "boolean"},
      "duration": {"type": "number"}, "intensity": {"type": "number"}, "direction": {"type": "string"}, "ease": {"type": "string"}, "existing": {"type": "string", "enum": ["modify", "replace"]}}, ["preset"]),
    ("solid_transition", t_solid_transition, "Flat 2D transition built from solids and masks (like Animation Composer's Flat 2D transitions): coloured pieces cover the frame at the cut and uncover it after, driven by one editable controller (Progress, Direction, Stagger, Ease In / Ease Out token curves, Color 1-3). Timing and curves are Motion DNA tokens: dur = duration token (Tick … Stage), ease_in / ease_out = curve tokens (Surge, Pop, Whip, Land…). Call with no look/type to list the named looks (filter by energy 1-5 or tone); look = a named look, or type = wipe | bars | blinds | split | interleave | stack | iris | diamond | grid (solid pieces over a cut), or zoom | spin | stretch | slide (clip to clip: the outgoing and incoming layers move themselves; both names required), iris with shape = any shape layer (a logo outline; look Shape Portal uses a default arch) is the shape portal: the incoming layer grows inside it, a thin edge line (edge px, Color 1) rides it and it owns the frame at at_s; wipe with torn = true (look Torn Paper) is a ragged, white-fibred paper sheet sliding in over 4/12 s on twos (steps = fps, 0 smooth; angle = direction) with the incoming layer printed on it, or a Color 1 sheet. Colours: a hex list, or brand = slug to use the brand's colours. at_s = the cut (default playhead); outgoing/incoming = layer names to trim at the cut.",
     {"look": {"type": "string"}, "type": {"type": "string", "enum": ["wipe", "bars", "blinds", "split", "interleave", "stack", "iris", "diamond", "grid", "dots", "fan", "liquid", "ink", "zoom", "spin", "stretch", "slide", "flash", "dip", "shake", "twirl", "slices", "glitch"]},
      "at_s": {"type": "number"}, "comp": {"type": "string"}, "colors": {"type": "array", "items": {"type": "string"}}, "brand": {"type": "string"},
      "dur": {"type": "string", "description": "duration token: Tick, Blink, Glide, Arrive, Sweep, Stage"}, "duration": {"type": "number", "description": "seconds, overrides dur"},
      "ease_in": {"type": "string", "description": "curve token while covering"}, "ease_out": {"type": "string", "description": "curve token while uncovering"},
      "count": {"type": "integer"}, "angle": {"type": "number"}, "stagger": {"type": "number"},
      "order": {"type": "string", "enum": ["index", "reverse", "center", "edges", "random", "diagonal"]},
      "cols": {"type": "integer"}, "outgoing": {"type": "string"}, "incoming": {"type": "string"}, "energy": {"type": "integer"}, "tone": {"type": "string"},
      "shape": {"type": "string", "description": "iris: the shape layer the next scene grows inside (shape portal; its fills open it)"}, "edge": {"type": "number", "description": "shape portal: edge line width (px)"}, "torn": {"type": "boolean", "description": "wipe: a torn-paper sheet instead of a flat bar"},
      "steps": {"type": "number", "description": "torn wipe: stepped motion fps (12 = on twos; 0 = smooth)"}, "position": {"type": "array", "items": {"type": "number"}}, "rot": {"type": "number"}}),
    ("list_kit", t_list_kit, "List the building blocks beyond presets, each with energy, tones, use and the call to make: element (self-sizing titles, callouts, counters, social…), shape (primitives, lines, impacts, fireworks, glitter…), move (2D/3D entrances), text (per-unit text animation, typewriter, captions), look (finishing looks), background, behavior, transition (solid and clip), gltransition (shader wipes, gl_transition), spring (react-spring / anime.js, apply_spring), physics (matter.js), webfx (web libraries: confetti, sparks, scribble, 3D…, add_fx). Filter by kind, energy 1-5, tone or a word.",
     {"kind": {"type": "string", "enum": ["element", "shape", "move", "text", "look", "background", "behavior", "transition", "gltransition", "spring", "physics", "webfx"]}, "energy": {"type": "integer"}, "tone": {"type": "string"}, "query": {"type": "string"}}),
    ("add_shape", t_add_shape, "Animated shape on its own layer, keyed with token curves (Reveal, Size, Stroke, Color 1/2 on the layer): primitives (circle, ring, square, frame, triangle, diamond, pentagon, hexagon, star, sparkle, badge, heart, shield), lines (line, wave, zigzag, arrow, curved_arrow, chevrons, brackets, spiral, infinity, brush, speed_lines), marks (cross, plus, check, dots, loader, rings) and Shape-Elements families (burst, impact with spread/mirror, pops, shape_row, fireworks, glitter, swoosh, confetti), blob (liquid shape that keeps breathing); lines draw on and, with out or hold, travel off. anim: draw | pop | spin | burst | pulse; loop keeps it moving.",
     {"kind": {"type": "string"}, "comp": {"type": "string"}, "t": {"type": "number"}, "out": {"type": "number"}, "position": {"type": "array", "items": {"type": "number"}},
      "size": {"type": "number"}, "stroke": {"type": "number"}, "style": {"type": "string", "enum": ["fill", "outline", "dotted"]}, "anim": {"type": "string", "enum": ["draw", "pop", "spin", "burst", "pulse"]}, "hold": {"type": "number", "description": "seconds on screen before it leaves (lines travel off)"},
      "ease": {"type": "string"}, "dur": {"type": "string"}, "colors": {"type": "array", "items": {"type": "string"}}, "brand": {"type": "string"}, "count": {"type": "integer"},
      "loop": {"type": "boolean"}, "spread": {"type": "number"}, "angle": {"type": "number"}, "mirror": {"type": "boolean"}, "item": {"type": "string"}}, ["kind"]),
    ("add_behavior", t_add_behavior, "Behaviours: an algorithm apart from what it draws, so one behaviour feeds many targets. Call with no behavior to list them by family with the targets where each passed the quality check. Families: fill (covers a region: bubbles = liquid metaballs that merge, blob, voronoi = cells and shards, grow = branching vines), swarm (flock, flow = noise flow-field streamlines), physics (spring = jelly box driven by the token curve, rope = verlet rope that pays out and settles), modifier (line_boil = hand-drawn tremble on 3s, on any existing layer; the Collage style applies it). target: shape (its own layer; box [x, y, w, h] or layer = a layer to wrap) | background (loops at the bottom; colors[0] = base) | mask or text (layer = the layer revealed through it) | box (element = an add_element controller such as 'EL · label 1': its box is redrawn) | transition (at_s = the cut: covers, then uncovers, like solid_transition) | layer (layers = names, for modifiers). Timing on token curves: t, out, dur, ease (ease_in / ease_out for transitions).",
     {"behavior": {"type": "string"}, "target": {"type": "string", "enum": ["shape", "background", "mask", "text", "box", "transition", "layer"]}, "comp": {"type": "string"},
      "t": {"type": "number"}, "out": {"type": "number"}, "at_s": {"type": "number"}, "layer": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}},
      "element": {"type": "string"}, "colors": {"type": "array", "items": {"type": "string"}}, "brand": {"type": "string"}, "count": {"type": "integer"},
      "seed": {"type": "integer"}, "origin": {"type": "string"}, "speed": {"type": "number"}, "size": {"type": "number"}, "stroke": {"type": "number"},
      "goo": {"type": "number"}, "dur": {"type": "string"}, "ease": {"type": "string"}, "box": {"type": "array", "items": {"type": "number"}},
      "amount": {"type": "number"}, "step": {"type": "integer"}, "ease_in": {"type": "string"}, "ease_out": {"type": "string"}, "spread": {"type": "number"}}),
    ("move", t_move, "2D/3D entrance or exit for named or selected layers on token curves (AC 3D Transitions and Scale families): flip (card turn, axis x|y), hinge (door on an edge: left|right|top|bottom, direction forward|backward), orbit (swings in round a distant pivot, origin behind|front), fly (Z, origin near|far), tumble (fly + turn), grow_edge (from an edge, one axis or uniform), squash (one-axis bounce).",
     {"move": {"type": "string", "enum": ["flip", "hinge", "orbit", "fly", "tumble", "grow_edge", "squash"]}, "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"},
      "phase": {"type": "string", "enum": ["in", "out", "both"]}, "t": {"type": "number"}, "dur": {"type": "string"}, "ease": {"type": "string"}, "axis": {"type": "string"}, "edge": {"type": "string"},
      "direction": {"type": "string"}, "origin": {"type": "string"}, "distance": {"type": "number"}, "angle": {"type": "number"}, "fade": {"type": "boolean"}, "uniform": {"type": "boolean"}}, ["move"]),
    ("animate_text", t_animate_text, "Animate named or selected text layers per unit (chars | words | lines) on token curves, overshoot per letter included (AC Text Presets): channels fade, rise, drop, slide, scale, rotate, rotate3d, skew, tracking, blur, decode, color; mode ease | flicker | wiggly; order forward | reverse | center | edges | random; mask = slide up from behind the text box. typewriter = true types the text with a blinking cursor (cps). font_swap = true (or idle, which keeps a letter swapping now and then) flicks each letter through clean display faces and settles them on the layer's font left to right with a pop (settle, stagger, step in s; fonts = PostScript names; After Effects 2025+).",
     {"layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}, "unit": {"type": "string", "enum": ["chars", "words", "lines"]},
      "channels": {"type": "array", "items": {"type": "string"}}, "mode": {"type": "string", "enum": ["ease", "flicker", "wiggly"]}, "order": {"type": "string"},
      "phase": {"type": "string", "enum": ["in", "out", "both"]}, "t": {"type": "number"}, "dur": {"type": "string"}, "ease": {"type": "string"}, "spread": {"type": "number"},
      "amount": {"type": "number"}, "color": {"type": "string"}, "mask": {"type": "boolean"}, "typewriter": {"type": "boolean"}, "cps": {"type": "number"}, "cursor": {"type": "string"},
      "font_swap": {"type": ["boolean", "string"]}, "settle": {"type": "number"}, "stagger": {"type": "number"}, "step": {"type": "number"}, "fonts": {"type": "array", "items": {"type": "string"}}}),
    ("add_look", t_add_look, "Backgrounds and finishing looks from native effects (AC Backgrounds / Overlays / Mixed): backgrounds stripes | dots | grid | gradient | liquid | topo | network (plexus: drifting points joined by lines that fade with distance) | blobs (liquid shapes breathing) | mesh (blurred colour mesh gradient) | glass (mesh behind frosted panes) | repeat (layer = a product, or text = a word: tiled in a brick repeat on a diagonal (angle, default -30) drifting on the first colour; pattern wallpaper) (at the bottom, looping); looks tritone | duotone | vignette | grain | scanlines | letterbox | dust | embers | snow (on top; for light leaks use real footage with add_asset); long_shadow and glitch on a named layer. Colours from a list or brand.",
     {"kind": {"type": "string"}, "comp": {"type": "string"}, "layer": {"type": "string"}, "t": {"type": "number"}, "dur": {"type": "number"}, "colors": {"type": "array", "items": {"type": "string"}},
      "brand": {"type": "string"}, "amount": {"type": "number"}, "length": {"type": "number"}, "angle": {"type": "number"}, "color": {"type": "string"}, "ratio": {"type": "number"},
      "speed": {"type": "number"}, "count": {"type": "integer"}, "particle_color": {"type": "string"}, "text": {"type": "string", "description": "repeat: the word to tile"}}, ["kind"]),
    ("add_captions", t_add_captions, "Captions from word timings (words [{w, s, e}] or words_path from tools/vo_words.py) or an SRT file: lines grouped by length and pauses; style highlight (spoken word in the accent) | karaoke | build (words appear as spoken) | pop | word (one word at a time); optional box and outline.",
     {"words": {"type": "array", "items": {"type": "object"}}, "words_path": {"type": "string"}, "srt_path": {"type": "string"}, "comp": {"type": "string"},
      "style": {"type": "string", "enum": ["highlight", "karaoke", "build", "pop", "word"]}, "size": {"type": "number"}, "position": {"type": "array", "items": {"type": "number"}},
      "colors": {"type": "array", "items": {"type": "string"}}, "brand": {"type": "string"}, "box": {"type": "boolean"}, "stroke": {"type": "boolean"}, "max_chars": {"type": "integer"},
      "max_words": {"type": "integer", "description": "at most this many words per caption (reels: 1-3); a caption never ends on a small word like the, a, de, la"}}),
    ("add_element", t_add_element, "Semi-finished graphic element that sizes itself to its text (like Animation Composer's titles, callouts, social and counters): label (chip), lower_third (text = name, sub = role), title (text + sub, accent rule), underline / highlight (layer = an existing text layer), callout (point = [x, y]), counter (start → value, prefix/suffix/decimals), timer (value = countdown s, 0 counts up), price_tag (text = price, sub = label), handle (@name pill), bubble, chat (typing dots then text), sticker (tilted outlined word), quote (text, sub = author), text_box (text = title, sub = body), list (items), progress / ring (value %), rating (value of 5), button (text, pressed, click time; a cursor clicks; pressed_box Box on light scenes), kinetic (items = lines), tiles (letters on 3D tiles), media (slot [w, h] + optional layer to fit), scale_title (mode push|drop), cinematic (style neon|blur|kerning), glass_card (text, sub: a smoky frosted pane that blurs what is behind it; size [w, h]), end_card (the Motion DNA logo close, as in the logo manual: the helix mark grows up its diagonal with overshoot, the arrow kicks, MOTION / DNA rise into place below it; style horizontal for the side-by-side lockup; text = wordmark, sub = tagline, size = mark height; close every Motion DNA demo with it), cursor (text = the collaborator's name: a design-tool cursor with a name tag enters from the edge, travels on arcs to each items point, clicks there with a ripple, trails when fast and leaves), selection (text = frame name, slot = [w, h] at position: a cursor drags a selection marquee open from its corner, handles pop, the tag and the live size show; sub = the size line), oversize (text: a word far too big to fit pans across while plate and type strobe through the palette every hold frames, then pulls out to the whole word on the base colour; strobe false = pan only), word_cuts (items = words: one word per beat, each centred on a new flat palette plate), bento (frame to card grid: the base plate shrinks into the hero card, tiles pop in around it, swap colours on the beat; at out the grid folds and the hero grows back to full frame; items = layers to fit in the tiles), masonry (a wall of rounded cards scrolling in columns, neighbours in opposite directions, loops), count_drop (layer = a product, or a placeholder card: it drops in, becomes two, then value copies on the beat, then the plate behind cuts through the palette). Edit devices (feed times the cuts or bars of audio_markers; lead = frames earlier): swap_fields (hold-and-swap: a full-frame field changes colour on every time while a held word stays; text = the word, or layer = a logo/icon layer to hold; fields = hex list; flash = true adds a 1-frame flash per swap, capped at 40 % on light fields; one marker per swap on the controller, move them to retime), sentence_cards (one word per shot on its own field: items = words (or text = the sentence), times = one per word, pairs = [[field, word], …] hex, italic = indexes of the serif-italic accent words, fitted to 86 % of the width, slam 112→100 % in 4 frames), logo_grid (layer = the logo; without it a 'PLACEHOLDER · logo' precomp stands in: construction guides and circles draw on with trim paths, then the logo wipes in (style pop: pops), the guides fade; extend = px past the logo, 0 = full frame; stroke; hold). outline = true draws boxes as outlines. list_kit shows them all with energy and tones. One controller per element (Reveal, Padding, Radius, Gap, Box/Accent/Text colours). Colours: [box, accent, text] hex, or brand = slug (its colours and fonts). t = in (s, default playhead), out = exit (s, optional).",
     {"kind": {"type": "string", "enum": ["label", "lower_third", "title", "underline", "highlight", "callout", "counter", "timer", "price_tag", "handle", "bubble", "sticker",
                                          "quote", "list", "progress", "button", "kinetic", "tiles", "text_box", "media", "scale_title", "cinematic", "chat", "rating", "ring", "glass_card", "end_card", "cursor", "selection",
                                          "swap_fields", "sentence_cards", "logo_grid", "oversize", "word_cuts", "bento", "masonry", "count_drop"]},
      "palette": {"type": "array", "items": {"type": "string"}, "description": "oversize / word_cuts / bento / masonry / count_drop: every colour, base first (default: colors, else all the brand's colours)"},
      "hold": {"type": "number", "description": "frames per colour or word (oversize 5, word_cuts 15, count_drop 10); logo_grid: s the finished logo holds"}, "swap": {"type": "number", "description": "bento: s between tile colour swaps (0 = never)"},
      "beat": {"type": "number", "description": "count_drop: s between copies"}, "speed": {"type": "number", "description": "masonry: px/s"}, "count": {"type": "integer", "description": "masonry: columns"},
      "ink": {"type": "string", "description": "oversize / word_cuts: type colour on the plates"}, "strobe": {"type": "boolean", "description": "oversize: false = pan without the colour strobe"},
      "items": {"type": "array", "description": "list / kinetic: strings; word_cuts: the words; bento: layer names to fit into the tiles; count_drop: a different product layer per step; cursor: click points [[x, y], …]"}, "value": {"type": "number"}, "start": {"type": "number"}, "style": {"type": "string"}, "mode": {"type": "string"},
      "outline": {"type": "boolean"}, "slot": {"type": "array", "items": {"type": "number"}}, "click": {"type": "number"}, "pressed": {"type": "string"}, "prefix": {"type": "string"},
      "suffix": {"type": "string"}, "decimals": {"type": "integer"}, "width": {"type": "number"}, "text": {"type": "string"}, "sub": {"type": "string"}, "pressed_box": {"type": "string", "enum": ["Text", "Box"]},
      "times": {"type": "array", "items": {"type": "number"}, "description": "swap_fields / sentence_cards: swap or shot times (s), e.g. the cuts of audio_markers"},
      "fields": {"type": "array", "items": {"type": "string"}, "description": "swap_fields: field colours (hex, cycled)"}, "flash": {"type": "boolean"},
      "lead": {"type": "number", "description": "frames to shift every time earlier"}, "pairs": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}, "description": "sentence_cards: [[field, word], …] hex"},
      "italic": {"type": "array", "items": {"type": "integer"}, "description": "sentence_cards: indexes of the serif-italic accent words"}, "end": {"type": "number"},
      "extend": {"type": "number"}, "stroke": {"type": "number"}, "logo": {"type": "string", "description": "end_card: a mark JSON from tools/logo_to_shape.py + tools/logo_strokes.py (default: the Motion DNA mark)"},
      "layer": {"type": "string"}, "point": {"type": "array", "items": {"type": "number"}}, "comp": {"type": "string"}, "t": {"type": "number"}, "out": {"type": "number"},
      "colors": {"type": "array", "items": {"type": "string"}}, "brand": {"type": "string"}, "size": {"type": "number"},
      "position": {"type": "array", "items": {"type": "number"}}, "padding": {"type": "array", "items": {"type": "number"}}, "radius": {"type": "number"},
      "text_preset": {"type": "string"}}, ["kind"]),
    ("keyframes", t_keyframes, "Keyframe toolkit for named or selected layers (all their animated properties), the helpers an animator uses between presets: ease (type = curve token for every segment) | copy_ease (source = layer whose easing to copy, values kept) | randomize (frames = max random shift per layer) | reverse | mirror_out (build the exit from the entrance, ending at the out point; frames = gap) | stagger (frames apart; order selection/top/bottom/random/center) | shift (frames) | to_playhead (which = start|end; at_s overrides the playhead) | sequence (end to end, frames = overlap) | distribute (selected keys evenly) | loop (type cycle/pingpong/offset/continue) | bake (expressions to keys) | stretch (factor) | copy_to (source = layer name to copy from).",
     {"action": {"type": "string", "enum": ["reverse", "mirror_out", "stagger", "shift", "to_playhead", "sequence", "distribute", "loop", "bake", "stretch", "copy_to", "ease", "copy_ease", "randomize"]},
      "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}, "frames": {"type": "number"}, "order": {"type": "string"},
      "type": {"type": "string"}, "factor": {"type": "number"}, "which": {"type": "string"}, "at_s": {"type": "number"}, "source": {"type": "string"}}, ["action"]),
    ("anchor_point", t_anchor_point, "Move the anchor point of named or selected layers to center, top, bottom, left, right or a corner (top-left, bottom-right…) of their own box, without moving them on screen (keyed positions are compensated).",
     {"where": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}}),
    ("remove_animation", t_remove_animation, "Remove what Motion DNA added to layers (keyframes, our expressions, SS in/out markers, SS text animators and effects); each property keeps its resting value.",
     {"layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}}),
    ("apply_pack", t_apply_pack, "Apply a style pack to a whole comp (or the named layers): titles, text, shapes, media and logo each get the pack's preset, staggered.",
     {"pack": {"type": "string"}, "comp": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}},
      "phase": {"type": "string", "enum": ["in", "out", "both"]}, "marker_timing": {"type": "boolean"}, "duration": {"type": "number"}, "intensity": {"type": "number"}, "existing": {"type": "string", "enum": ["modify", "replace"]}}, ["pack"]),
    ("add_asset", t_add_asset, "Place an asset by exact name from list_assets in a comp at a time (default: playhead): sfx or music (audio, gain_db), overlay (full frame, looped, blend + opacity), or vfx (a free CC0 image sequence with alpha: fire, smoke, explosion; blend default add, scale %). name 'freesound:<id>' downloads that Freesound sound into the project's folder (sound/freesound: its HQ preview as WAV, all an API key gets), refusing NonCommercial (license='cc0' also refuses CC-BY), or reuses the copy downloaded before when offline. Every placement is recorded in the project's credits.json.",
     {"name": {"type": "string"}, "type": {"type": "string", "enum": ["sfx", "music", "overlay", "vfx"]}, "time_s": {"type": "number"}, "gain_db": {"type": "number"},
      "opacity": {"type": "number"}, "blend": {"type": "string"}, "scale": {"type": "number"}, "comp": {"type": "string"},
      "license": {"type": "string", "enum": ["cc0", "by"], "description": "Freesound only: by (default) accepts CC0 and CC-BY (credited), cc0 only CC0"}}, ["name"]),
    ("apply_spring", t_apply_spring, "Springs and named eases from open-source motion libraries (react-spring 10 presets default, gentle, wobbly, stiff, slow, molasses; anime.js 4 springs by bounce and its outBack, outElastic, outBounce, outExpo, inOutCirc), applied as an expression that plays the curve between a property's first two keyframes. Use it when a brief asks for a real spring, wobble, elastic or bounce, which the token curves do not reach (they overshoot about 8 % at most). Call with no name to list them with overshoot, settle time and the closest token. props default position, scale, rotation (2+ keys each).",
     {"name": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}, "props": {"type": "array", "items": {"type": "string"}}}),
    ("physics", t_physics, "Real 2D physics for layers (matter.js, simulated then baked to Position and Rotation keyframes, so the comp needs nothing to play): mode fall (the layers fall from where they are and pile on the floor, the comp's bottom edge), drop_in (they start above the frame one after another and land in a pile), burst (they fly out from the group's centre, spinning, and fall out of frame). Each layer is a box the size of its visible content (circles: names to treat as circles). t = start (default playhead), duration s, gravity (1 = Earth-like at 1080p), bounce 0-1, stagger s between drops, every = key every N frames. Replaces the layers' Position and Rotation keys; 2D layers without a parent.",
     {"mode": {"type": "string", "enum": ["fall", "drop_in", "burst"]}, "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}, "t": {"type": "number"},
      "duration": {"type": "number"}, "gravity": {"type": "number"}, "bounce": {"type": "number"}, "stagger": {"type": "number"},
      "circles": {"type": "array", "items": {"type": "string"}}, "every": {"type": "integer"}}),
    ("gl_transition", t_gl_transition, "73 shader transitions from gl-transitions (MIT/BSD per shader) between two layers, as a luma matte rendered on this machine: wipes, irises, hearts, stars, pinwheels, blinds, checkers, noise and burn dissolves, page curls. The incoming layer is matted by the shader's mix (black = outgoing, white = incoming), timed on a token curve (ease, default Cruise) over duration s from at_s (default: the playhead, or the incoming layer's in point). Call with no name to list them (kind wipe = hard edge, soft = with greys). Shaders that warp or recolour the pictures themselves are not offered (as a matte they would be a plain dissolve).",
     {"name": {"type": "string"}, "outgoing": {"type": "string"}, "incoming": {"type": "string"}, "comp": {"type": "string"}, "at_s": {"type": "number"},
      "duration": {"type": "number"}, "ease": {"type": "string"}, "kind": {"type": "string", "enum": ["wipe", "soft"]}}),
    ("add_fx", t_add_fx, "Effects made with open-source web libraries, rendered on this machine frame by frame (with alpha) and placed in the comp: confetti cannons and particle fireworks (tsParticles; add_shape confetti / fireworks are the native, editable versions), sparks (PixiJS), scribble (paper.js hand-drawn circle/underline/cross/arrow/box around a target layer), flow field (p5.js generative lines, background), living gradient (OGL, background), helix 3d (three.js: the DNA helix in 3D, or a glTF product turntable with opts.model), drop 3d (three.js + Rapier: 3D shapes rain and pile up). target = a layer the effect aims at (scribble draws around it, sparks and confetti burst from it). opts = the page's options (see the list), colors or brand for colours. Call with no kind to list them. Renders are cached, so the same call is instant the second time.",
     {"kind": {"type": "string"}, "comp": {"type": "string"}, "at_s": {"type": "number"}, "duration": {"type": "number"}, "target": {"type": "string"},
      "opts": {"type": "object"}, "colors": {"type": "array", "items": {"type": "string"}}, "brand": {"type": "string"}}),
    ("render_3d", t_render_3d, "3D (phase 8): build and render a scene in Blender in the background (no Blender window): GLB models or primitives, a look-dev rig (studio, softbox, dramatic, flat), materials (matte, soft, gloss, metal, chrome, glass, frosted, emissive, keep), a camera rig moved on a token curve (static, push, dolly_in, dolly_out, orbit, truck, crane, reveal), objects keyed on token curves. Writes RGBA frames, depth and one matte per anchored object, and anchors: points fixed on objects (origin, center, top, bottom, front, left, right or [x,y,z]) with their screen position per frame (sub-pixel), depth, size, in-frame and occluded flags, plus the camera in After Effects space. spec = the scene (format: research/platforms/blender/mdna_3d.py; written to renders/3d/<name>/scene.json) or spec_path; frames = '1-12' to render part; still = one frame. With markers in the spec it also measures the pin error in px. Call with nothing to list the presets.",
     {"spec": {"type": "object"}, "spec_path": {"type": "string"}, "name": {"type": "string"}, "frames": {"type": "string"}, "still": {"type": "integer"}}),
    ("import_3d", t_import_3d, "3D (phase 8): bring a render_3d folder into a comp (default active, same aspect as the render): the frames, one 2D null per anchor ('<name> @<anchor>', with Depth, Radius and Visible), one 3D null per anchor and the matched camera ('<name> CAMERA', so 3D layers sit in the scene with its perspective), the object mattes ('<name> MATTE <object>'), the floor shadow ('<name> SHADOW': shadow = opacity, default 85, shadow_color) and the glow ('<name> GLOW': Add + blur, glow = opacity, default 70) when the render wrote them. pins = [{layer, anchor, dx, dy, scale (grow with the object), hide (default true: hidden when off frame or occluded), mode: '2d' | '3d' (a 3D layer that faces the camera), behind: object (passes behind it through its matte), side: 'auto' | 'left' | 'right' (turntables: the label sits on its part's side of the axis, at least clear px from it, and fades out to switch sides; axis = an anchor on the turning axis or an x in px, fade = px), soften (frames: visibility fades instead of cutting)}]: the layers stay live text/shapes, their position follows by expression with a 'Pin offset' effect to drag.",
     {"dir": {"type": "string"}, "comp": {"type": "string"}, "name": {"type": "string"}, "start": {"type": "number"}, "camera": {"type": "boolean"}, "shadow": {"type": "number"}, "glow": {"type": "number"}, "shadow_color": {"type": "string"},
      "pins": {"type": "array", "items": {"type": "object"}}}, ["dir"]),
    ("add_model", t_add_model, "3D (phase 8): place a GLB/glTF/OBJ model in the comp with After Effects' Advanced 3D renderer (AE 2024+; the comp is switched to it), an environment light lit by the same studio HDRI render_3d reflects (hdri = a file of library/3d.json hdris or a path; false = AE's default), and the library's camera rig on a token curve: move static | push | dolly_in | dolly_out | orbit (angle) | truck (amount m) | crane (amount m) | reveal, ease = a two-key token, frames, start (s), distance / height / azimuth / lens / target as in render_3d (metres; 1 m = 100 px). A GLB is placed with its own origin on the world origin (AE centres models on their bounds; this puts them back), at 1 m = 100 px, so the same rig in render_3d and here frames the model the same way. The rig is a null (orbit, truck) and its child camera (dolly, crane): two keys each, editable.",
     {"hdri": {"type": ["string", "boolean"]}, "path": {"type": "string"}, "comp": {"type": "string"}, "name": {"type": "string"}, "move": {"type": "string"}, "ease": {"type": "string"},
      "frames": {"type": "integer"}, "start": {"type": "number"}, "angle": {"type": "number"}, "amount": {"type": "number"}, "distance": {"type": "number"},
      "height": {"type": "number"}, "azimuth": {"type": "number"}, "lens": {"type": "number"}, "target": {"type": "array", "items": {"type": "number"}},
      "scale_pct": {"type": "number"}, "env": {"type": "boolean"}, "camera": {"type": "boolean"}}, ["path"]),
    ("record_screen", t_record_screen, "Record the screen with OBS Studio, only when the user asks for a recording (OBS must be open with Tools > WebSocket Server Settings enabled): action status | start | stop | scenes; scene switches the OBS scene first. stop saves the recording and imports it into the comp (default: active) at time_s, for UI demos and tutorials.",
     {"action": {"type": "string", "enum": ["status", "start", "stop", "scenes"]}, "scene": {"type": "string"}, "comp": {"type": "string"}, "time_s": {"type": "number"}}),
    ("add_character", t_add_character, "A pixel character, ready to animate, built in After Effects from its file (library/characters/<slug>/character.json; default the-agent, The Agent robot): one crisp layer per emotion (neutral, happy, excited, curious, surprised, love, sad, focused, thinking, proposing, confused, proud, blink; the one asked for is on) and one per mouth shape. Give audio (a voice line, any format) and it is lipsynced: the mouth layers are keyed from the line's word timings (Rhubarb shapes A-H, X at rest) and the voice is added. The same character is drawn as editable pixel art in Figma (motion-adn, 11 · Characters; python tools/character_kit.py figma <slug>). Builds comp CHAR__<slug>; put it in a scene with a precomp layer. The same character as a vector rig (style vector, or any call with perform) is built instead as a live, editable shape-layer rig on one controller null in comp 'CHAR__<slug> · vector' (or comp): drawn from the pixel parts, so it stays on model; move the null and it rolls on its base without skidding (hubs turn by distance / wheel radius) and leans into the move, settling at each stop; perform is a list of actions: roll {t, to, speed}, hop {t, height, name}, gesture {t, kind: a pose of the file (wave, point, cheer, think, present), hold}, mood {t, name, hold}, look {t, x, y in screen pixels}, say (from audio); its QA (slip_px, 0 means it rolls) comes back. x, y: the ground point; scale in % (100 = 4 px per sprite pixel).",
     {"slug": {"type": "string"}, "emotion": {"type": "string"}, "audio": {"type": "string"}, "text": {"type": "string"}, "scale": {"type": "number"},
      "style": {"type": "string", "enum": ["pixel", "vector"]}, "perform": {"type": "array", "items": {"type": "object"}}, "comp": {"type": "string"},
      "x": {"type": "number"}, "y": {"type": "number"}, "at_s": {"type": "number"}}),
    ("lipsync", t_lipsync, "Mouth shapes over time for a voice line, from its word timings (faster-whisper), Rhubarb set A-H and X at rest, held 2 frames or more, then fitted to the voice and scored: openness vs loudness correlation, best lag (positive = the mouth trails the sound; 0 or -1 is right), mouth shut while loud, flutter (shapes held under 2 frames). The fit shifts the keys by the lag, opens a shut mouth on loud frames and rests it on silences, and is kept only when the score improves. add_character with audio uses it; call it alone to time another rig.",
     {"audio": {"type": "string"}, "text": {"type": "string"}, "slug": {"type": "string"}, "score": {"type": "boolean"}}, ["audio"]),
    ("zoom_chain", t_zoom_chain, "An infinite zoom chain, native and editable: scenes that zoom into each other seamlessly and loop (the last opens into the first). Each scene is its own comp (placeholder scenes 'ZOOM · Scene i · <label>' unless you pass comps) holding a PORTAL guide layer: move or scale it inside the scene and the dive aims there, live. A camera null drives it (Depth keys on a token curve, Roundness: rounded portals that square off as they fill the frame, Loop). hold/dive in seconds per scene; creep keeps the camera moving during holds. Check the loop of a render with python tools/motion_qa.py --loop.",
     {"comp": {"type": "string"}, "scenes": {"type": "number"}, "comps": {"type": "array", "items": {"type": "string"}}, "labels": {"type": "array", "items": {"type": "string"}},
      "colors": {"type": "array", "items": {"type": "string"}}, "hold": {"type": "number"}, "dive": {"type": "number"}, "round": {"type": "number"},
      "creep": {"type": "number"}, "ease": {"type": "string"}, "name": {"type": "string"}, "at_s": {"type": "number"}}),
    ("screen_replace", t_screen_replace, "Screen replacement inside footage (shot or generated): tracks the screen's four corners in perspective (KLT + RANSAC homography, edges re-found on the screen colour; a hand over an edge does not move it), then pins a live comp into it, hands and heads in front (the plate keyed with Keylight inside the screen quad and laid over the content, so blurred fingers blend; or matte = a person matte file) and the glass reflection on top. Corner nulls stay editable. Give clip (a file) or layer (a footage layer in comp); corners [ulx,uly,urx,ury,llx,lly,lrx,lry] on frame 0 when the screen is not a flat green/blue (then key 'none'). content = the comp to show (default a 'PLACEHOLDER · screen' comp).",
     {"clip": {"type": "string"}, "comp": {"type": "string"}, "layer": {"type": "string"}, "corners": {"type": "array", "items": {"type": "number"}},
      "key": {"type": "string"}, "content": {"type": "string"}, "matte": {"type": "string"}, "tolerance": {"type": "number"}, "bleed": {"type": "number"},
      "reflection": {"type": "number"}, "name": {"type": "string"}}),
    ("add_sound", t_add_sound, "Sound effects for a comp, made in code with Motion DNA's sound kit (Tone.js; whoosh, swish, pop, tick, click, hit, riser, sub, chime, shimmer, type, glitch), so they are ours to ship. Default (auto): it reads the comp and gives each visible action its sound, few and exact: a cut or a large fast move whooshes, a medium move swishes, a scale-up pops, a text arriving ticks, and a layer or comp marker 'sfx: <name>' is obeyed; a cue lands one frame after its picture and a repeated sound rotates takes. Or pass cues [{t, sfx, dur, gain, pitch, pan}] (t = the moment it lands). bed {bpm, mood: pulse|tick|ambient} is only a temp bed: real music goes in with add_asset. Writes one WAV next to the project (sound/) and adds it as the layer 'Motion DNA sound', replacing the last one. Run it when the animation is final and again after any retiming; chime and shimmer read as synthetic, keep them for a single payoff.",
     {"cues": {"type": "array", "items": {"type": "object"}}, "comp": {"type": "string"}, "auto": {"type": "boolean"}, "bed": {"type": "object"},
      "gain_db": {"type": "number"}, "density": {"type": "string", "enum": ["few", "all"]}, "replace": {"type": "boolean"}}),
    ("show_in_panel", t_show_in_panel, "Select a preset in the open Motion DNA panel so the user sees its live preview.",
     {"kind": {"type": "string"}, "name": {"type": "string"}}, ["kind", "name"]),
    ("versions", t_versions, "Versions from data: the comp (default: active) is duplicated once per row and each row swaps texts, footage and colours; keyframes, effects and every other layer carry over. Language versions (a row per language; Arabic, Hebrew and other right-to-left scripts are set right to left), personalised or A/B variants, price/date/offer swaps. rows = [{key: value}] or csv_path (a header row of keys). Keys: 'Layer' or 'Layer:text' (text, style kept), 'Layer:file' (footage or image, cover-fitted into the box of the one it replaces), 'Layer:color' (#RRGGBB: a text fill, every fill of a shape, a Fill effect on anything else), 'Layer:font' (a PostScript name: a script the template's font lacks, e.g. SegoeUI-Bold for Arabic, which Inter Tight does not cover), 'Layer:hide' (true). A layer inside a precomp is 'Precomp > Layer' (the precomp is duplicated for the row, the template never changes). name = a pattern for the new comp names with {key} fields (default the row's 'name', else v1, v2…). sizes = also resize every version (as resize_comp: 9:16, 1:1, 4:5, WxH). Runs check_layout on what it made unless check=false: a longer translation can overflow its box.",
     {"rows": {"type": "array", "items": {"type": "object"}}, "csv_path": {"type": "string"}, "comp": {"type": "string"}, "name": {"type": "string"},
      "sizes": {"type": "array", "items": {"type": "string"}}, "check": {"type": "boolean"}}),
    ("animate_to_audio", t_animate_to_audio, "Keyframes from sound, so motion moves with the music or the voice: audio = an audio or video layer, layers = what moves. mode level = the property follows the loudness frame by frame (smooth 0-1 sets how slowly it falls back; every = a key every N frames), hits = a punch on each strong accent, beats = a punch on each beat of the tempo; a punch goes hard to peak and settles back to rest over decay_s. property: scale | opacity | rotation | position_x | position_y (rest/peak are offsets from where the layer is) | 'Effect name/Parameter' (rest and peak required). Defaults: scale 100 -> 115, opacity 40 -> 100, rotation 0 -> 8, position_y 0 -> -40. Replaces the property's keys. For markers instead of keys, use audio_markers.",
     {"audio": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}}, "property": {"type": "string"},
      "mode": {"type": "string", "enum": ["level", "hits", "beats"]}, "rest": {"type": "number"}, "peak": {"type": "number"}, "smooth": {"type": "number"},
      "decay_s": {"type": "number"}, "every": {"type": "number"}, "threshold_db": {"type": "number"}, "comp": {"type": "string"}}, ["audio", "layers"]),
    ("render_frame", t_render_frame, "Look at a comp: one frame (time_s; default the playhead) or several (times = [s, …]) come back as images, also saved as PNG in research/mcp. max_width caps the longest side (default 960 px; 0 = full size). analyze=true (full size) adds numbers per frame: content bounds, empty margins, flat edge bands (black bars) per side, coverage %, and the sides where content touches the frame edge (an element running off frame).",
     {"time_s": {"type": "number"}, "times": {"type": "array", "items": {"type": "number"}}, "comp": {"type": "string"}, "max_width": {"type": "number"}, "analyze": {"type": "boolean"}}),
    ("contact_sheet", t_contact_sheet, "Look at a whole animation in one image: frames (default 9, max 36) sampled evenly between start_s and end_s (default the whole comp), or at times = [s, …], in a labelled grid (time and frame on each cell, left to right, top to bottom). Use it to judge timing, easing, holds and staggers before rendering, for a fraction of the cost of separate frames.",
     {"comp": {"type": "string"}, "frames": {"type": "number"}, "start_s": {"type": "number"}, "end_s": {"type": "number"}, "times": {"type": "array", "items": {"type": "number"}},
      "cols": {"type": "number"}, "cell_width": {"type": "number"}}),
    ("compare_frame", t_compare_frame, "Compare a frame of the comp with a reference image (a design frame from Figma, a still of the video being matched, an earlier approved render): render | reference | difference side by side, black where they match, plus the mean difference in %. Use it to converge on a match.",
     {"reference": {"type": "string"}, "time_s": {"type": "number"}, "comp": {"type": "string"}, "cell_width": {"type": "number"}}, ["reference"]),
    ("pace_check", t_pace_check, "Score a render's pace and motion against real reels (library/pace_norms.json: 54 studio reels measured by MotionMaxxing X plus our 20 references): real cuts/min (flicker runs counted once), median shot, share of shots of 2 s or more, picture changes/min (cuts plus big changes inside a shot), dead holds (nothing moving for hold s), freezes (a move stopping dead for a frame), flashes and, with sound, loudness, hit lift (cuts landing on strong hits more than chance) and how motion follows the music. Rule 16 (key-word lead): words + keys measure how far each key word's picture change leads the spoken word. Each number comes with the group's median, p25-p75 and the render's percentile; profile adds our targets for the kind of piece (brand-reel, vo-explainer, calm-film). group: all | source:mmx | source:ours | category:brand identity | category:UI/SaaS | category:kinetic type | category:2D character | category:studio mix | category:mixed media | energy:1..4. Give video (a file) or comp (rendered first with render_comp, which blocks AE). strip = times to show 8 consecutive frames from. Writes pace.json, timeline.png and strips.png in _pace/<name>/ next to the video: read the timeline, then fix holds, pace or sync and check again.",
     {"video": {"type": "string"}, "comp": {"type": "string"}, "group": {"type": "string"}, "profile": {"type": "string", "enum": ["brand-reel", "vo-explainer", "calm-film"]},
      "strip": {"type": "array", "items": {"type": "number"}}, "hold": {"type": "number"}, "stopmotion": {"type": "boolean"},
      "words": {"type": "string", "description": "rule 16: runs when given with keys: the VO's word times (vo_words.py JSON)"},
      "keys": {"type": "array", "items": {"type": "string"}, "description": "rule 16: the key words whose picture should change lead[0]-lead[1] s before they are said"},
      "lead": {"type": "array", "items": {"type": "number"}, "description": "rule 16: [lo, hi] seconds, default [0.1, 0.3]"}}),
    ("mix_audio", t_mix_audio, "Mix the soundtrack from one JSON file (tools/audio_mix.py documents every key): voice-over phrases placed and levelled (fx phone for a call voice), VO peaks held near its speech level (vo_crest_db), music placed (or slid so its last hit lands on end_hit, the end-card cut), lengthened by repeating whole bars (repeat), stopped for a beat before a drop or the logo (stops), ducked under the speech (duck.db: -9 light bed, -12..-15 dense music), sound effects on their frames, then mastered to target_lufs (-14 VO film or social, -16 web, -10/-11 music-only reel) under a true-peak ceiling (-1 dBTP). Writes vo/music/sfx stems and the mix in a new out folder per round and, unless place=false, puts the stems in the comp as 'Motion DNA mix · …' layers (replacing the last ones). Reports the loudness reached and 'VO over music on speech' (aim for a median of 10 dB or more). The stems are rendered audio (ducking and stops baked in): for ducking you can edit as keyframes use audio_markers duck= instead. It replaces add_sound's and audio_markers' ducking for that comp; the raw VO and music layers it mixed are muted, not removed: mute the 'Motion DNA sound' layer if the same cues are in sfx, and do not also duck with audio_markers.",
     {"spec": {"type": "string"}, "comp": {"type": "string"}, "place": {"type": "boolean"}}, ["spec"]),
    ("render_comp", t_render_comp, "Render a comp to MP4 through AE's render queue (renders/mcp/<comp>.mp4). Blocks AE while rendering.",
     {"comp": {"type": "string"}, "wait_s": {"type": "number"}}),
    ("list_brands", t_list_brands, "List brand profiles (library/brands): custom styles that learn from every review, each with its base style, curve, tones and how many rules it has learned.", {}),
    ("get_brand", t_get_brand, "Read a brand profile before animating for that brand: identity (colours, fonts, logo), feel (energy, tones, base style, curve, transition), preferred and avoided presets, and every rule learned in its reviews, by category. Follow it.",
     {"slug": {"type": "string"}}, ["slug"]),
    ("add_brand_note", t_add_brand_note, "Save a review note as a rule in a brand profile, so the next piece for that brand starts with it. Write one instruction anyone can follow without context, plus why. category: layout | typography | motion | effects | color | audio | edit | process (left out: read from the note's words). project = the production (case slug or folder): the note also lands in its open review round.",
     {"slug": {"type": "string"}, "rule": {"type": "string"}, "category": {"type": "string"}, "why": {"type": "string"},
      "project": {"type": "string"}, "by": {"type": "string"}}, ["slug", "rule"]),
    ("apply_brand", t_apply_brand, "Animate a comp (or the named layers) in a brand's style: its base style, layer role by layer role, on the brand's own curve.",
     {"slug": {"type": "string"}, "comp": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}},
      "phase": {"type": "string", "enum": ["in", "out", "both"]}, "marker_timing": {"type": "boolean"}, "duration": {"type": "number"}, "intensity": {"type": "number"}, "existing": {"type": "string", "enum": ["modify", "replace"]}}, ["slug"]),
    ("apply_transition", t_apply_transition, "A transition between two layers: the outgoing layer plays the preset's exit while the incoming one plays its entrance, from the same cut, so they read as one move (e.g. Whip Pan: one leaves left as the other arrives from the right). Use a preset tagged 'transition' (list_tags role=transition). at_s: the cut (default: the playhead when both are visible, else the incoming layer's in point). The keys add to what the layers already have.",
     {"preset": {"type": "string"}, "outgoing": {"type": "string"}, "incoming": {"type": "string"}, "comp": {"type": "string"}, "at_s": {"type": "number"},
      "duration": {"type": "number"}, "intensity": {"type": "number"}}, ["preset", "outgoing", "incoming"]),
    ("matte", t_matte, "Cut the subject (person, product, car) out of a still or a video on this computer's GPU (InSPyReNet, no cost): a still gives a PNG with alpha (<name>_cutout.png), a video a ProRes 4444 .mov with alpha (<name>_matte.mov). import_to_comp: a comp name to add it to as a layer, fitted to the frame. Use it for text behind a subject, product cutouts, and contour strokes.",
     {"source": {"type": "string"}, "out": {"type": "string"}, "size": {"type": "string"}, "fps": {"type": "number"}, "import_to_comp": {"type": "string"}}, ["source"]),
    ("audio_markers", t_audio_markers, "Timing from sound, so cuts and keys land on it: reads the file of an audio or video layer and puts markers on it. mode beats = a steady beat grid with the tempo (every = 2 or 4 for every 2nd or 4th beat), bars = the bar starts (downbeats), drops = where the music lands at full level after a quieter stretch (plan the big moments there: generated music rarely drops where the prompt asked), hits = the strong accents, cuts = the strong hits pulled 2 frames early (the cut list for an edit locked to the music: cut on these, never after the hit), phrases = the spoken spans of a voice-over (markers with their length, and a timing table). Pick one lock per piece and say it in the pitch: grid (every shot a whole number of beats), hit (cuts on the strong hits) or phrase (cuts on the voice-over). duck = a music layer to lower duck_db (default -9) under the phrases, with a short attack and a 0.35 s release. Runs on any computer (ffmpeg + numpy).",
     {"layer": {"type": "string"}, "mode": {"type": "string", "enum": ["beats", "bars", "drops", "hits", "cuts", "phrases"]}, "comp": {"type": "string"}, "duck": {"type": "string"},
      "duck_db": {"type": "number"}, "every": {"type": "integer"}, "threshold_db": {"type": "number"}, "limit": {"type": "integer"}, "replace": {"type": "boolean"}}, ["layer"]),
    ("text_behind", t_text_behind, "Technique 'Text behind people': puts a text layer behind the person or product of a footage layer (still or video). It mattes the subject on this computer's GPU (matte), adds the cut-out above the text, parented to the subject so it follows its moves. Animate the text as usual; render a frame to check.",
     {"subject": {"type": "string"}, "text": {"type": "string"}, "comp": {"type": "string"}}, ["subject", "text"]),
    ("check_layout", t_check_layout, "Layout QA on built comps (default: the active comp), before you report a build as done: text overlapping text, text outside the 40 px safe area, text under 32 px, low contrast, graphics on faces, substituted fonts. Fix every warning or say why it stays.",
     {"comps": {"type": "array", "items": {"type": "string"}}}),
    ("resize_comp", t_resize_comp, "Social resizes of a comp (default: the active one): duplicates it once per size — 9:16 (1080x1920), 1:1 (1080x1080) and 4:5 (1080x1350) by default; also 16:9, 4:3, 2:3 or any WxH such as 1200x628 — keeping every keyframe and expression (nothing is re-keyed), and reframes it inside the size's title-safe area (9:16 stays clear of the Reels/TikTok/Shorts interface). Full-frame backgrounds (plates, solids, footage, adjustment layers) cover the new frame. mode reflow (default): layers that rest on or next to each other, or read each other by expression (kit elements and their boxes), move as a group, each group keeps its own size where it fits (never above the source size) and is placed round the frame centre, groups that would collide are stacked in reading order, so a 16:9 title stays legible in 9:16; mode fit: the whole layout scales as one block, and a text that would still rest outside the safe area gets its own fit null. Every placement is a null ('SS resize · content', 'SS resize · bg', 'SS fit · <layer>': shy guide layers) to adjust by hand. New comps are named '<comp> · 9x16' etc. Runs check_layout on each (check=false skips it); then look at each with render_frame. Layers inside precomps are not reframed. safe = title-safe insets [top, right, bottom, left] as fractions to override the default. mode boxed (the boxed social cut): instead of reframing, the finished film plays as a rounded screen with a shadow inside each size (default 9:16, 4:5, 1:1) on a branded background, with karaoke captions above it lit word by word (words = [[start, end, 'word'], …] in film time, or words_path = a words JSON), a chapter label below it (marks = [[t, 'LABEL'], …], default the comp's markers), a progress bar, inside the platform safe zones (9:16 keeps the top 14 % and bottom 20 % clear); colors = [bg, text, highlight] or brand.",
     {"comp": {"type": "string"}, "sizes": {"type": "array", "items": {"type": "string"}, "description": "9:16 | 1:1 | 4:5 | 16:9 | 4:3 | 2:3 | WxH; default 9:16, 1:1, 4:5"},
      "mode": {"type": "string", "enum": ["reflow", "fit", "boxed"]}, "safe": {"type": "array", "items": {"type": "number"}}, "suffix": {"type": "string"}, "check": {"type": "boolean"},
      "words": {"type": "array", "description": "boxed: [[start, end, \"word\"], …] or [{\"w\", \"s\", \"e\"}, …] in film time"}, "words_path": {"type": "string"},
      "marks": {"type": "array", "description": "boxed: [[t, \"LABEL\"], …] chapter marks (default: the comp's markers)"}, "colors": {"type": "array", "items": {"type": "string"}},
      "brand": {"type": "string"}, "caption_size": {"type": "number"}, "glow": {"type": "boolean"}}),
    ("build_film", t_build_film, "Film as data: build a film JSON (schema library/films/film.schema.json, example library/films/example_launch.json) into one native, editable comp per format x region ('<name> · 9x16 · EU'). The film holds the timing (VO words, music bars/beats/cuts from audio_markers, named keys: '@word', '@bar3', '@cut2-2f'), positions as fractions of the content zone (the format's safe area: 9:16 keeps clear of the platform UI), copy and legal per region ('$key', '$legal'), brand colours and fonts by role, and elements built from the kit: bg, text (text presets), element (any add_element kind), shape, transition (solid_transition looks), look, media (a PLACEHOLDER precomp when the file is missing), captions, audio, each with an optional library preset and per-format overrides. The film is linted first (missing words or copy, unknown kit names, text under 32 px or wider than the zone): an error stops that variant. On a rebuild only the elements whose data changed are rebuilt, back between the same layers; layers added by hand stay, and the comp comment keeps any note above the film's registry line (full=true rebuilds all, and is how a new element order reaches kept elements). An end_card needs the brand's own logo. Then every comp gets the content-zone check and check_layout. A review note = edit the JSON, build_film again. dry_run=true lints only.",
     {"film": {"type": "string", "description": "path to the film JSON (absolute or from the repo root)"},
      "formats": {"type": "array", "items": {"type": "string"}, "description": "subset of the film's formats (16:9, 9:16, 1:1, 4:5, WxH); default all"},
      "regions": {"type": "array", "items": {"type": "string"}, "description": "subset of the film's regions; default all"},
      "full": {"type": "boolean", "description": "rebuild every element, not only the changed ones"}, "check": {"type": "boolean"},
      "dry_run": {"type": "boolean", "description": "lint and resolve only, nothing in AE"}, "slice": {"type": "integer", "description": "elements per AE job (default 6)"}}, ["film"]),
    ("import_media", t_import_media, "Bring media into After Effects: a local file or an https URL (a Krea or Flora generation, a Figma export…), downloaded first into dest (default: a 'generated' folder next to the open .aep, else renders/generated). Imports it and, unless layer=false, adds it to the comp (default: active) at time_s (default: playhead), scaled to cover the frame (fit=false keeps 100%). Use it for every generated still, clip or audio instead of downloading by hand.",
     {"source": {"type": "string", "description": "file path or https URL"}, "comp": {"type": "string"}, "time_s": {"type": "number"},
      "dest": {"type": "string", "description": "folder to save downloads in (the project's folder, e.g. <project>/generated)"},
      "name": {"type": "string", "description": "file and item name"}, "fit": {"type": "boolean"}, "layer": {"type": "boolean"},
      "credit": {"type": "object", "description": "what the import is, for credits.json: {source (Flora, Krea, ComfyUI, ElevenLabs, a stock site…), model, prompt, author, license, title, url, kind}. Pass model and prompt for every generation; the URL or a ComfyUI PNG fills what it can"}}, ["source"]),
    ("credits", t_credits, "The project's credits.json (next to the .aep), written by every tool that brings outside material in (add_asset, Freesound, import_media, add_sound, mix_audio, gl_transition, add_fx, matte). check (default): flags what a license forbids for the use (commercial: NonCommercial is an error; NoDerivatives, ShareAlike, Sampling+, licensed packs and generated media with no model are notes; an unknown license or a CC-BY with no author is an error) and every footage file used in the AE project that has no entry; then prints the end credits. text: the end-credits block (Title, Author, Source, License; all=true also lists AI models, CC0 sources and the rest). add: record by hand something made outside these tools (entry {file or title, source, license, author, model, prompt, url, kind}). list: every entry. Run check before every delivery.",
     {"action": {"type": "string", "enum": ["check", "text", "add", "list"]}, "use": {"type": "string", "enum": ["commercial", "personal", "internal"]},
      "entry": {"type": "object"}, "project_dir": {"type": "string", "description": "a project folder other than the open .aep's"}, "all": {"type": "boolean"}}),
    ("run_jsx", t_run_jsx, "Advanced: run ExtendScript in AE with the library loaded (SSM, SSP, SSA available). The code is a function body: use `return` for the result.",
     {"code": {"type": "string"}, "timeout_s": {"type": "number"}}, ["code"]),
    ("flora_queue", t_flora_queue, "The Flora queue of the active comp: every layer marked as AI video, with its id, name, optional prompt/model notes, duration (s), status (suggested | marked | in flora | done | failed), Flora job (canvas/node), generated clip, source image file and placeholder size and timing. Only layers in this queue go to Flora.", {}),
    ("flora_mark", t_flora_mark, "Mark layers as AI video for Flora (by name, or the selected layers): sets the Flora label colour and stores the shot in the layer. Figma layers named 'AI · …' are the ones to mark (any text after it is a hint for the prompt). New layers are 'marked'. For now the marks only record which layers become AI video: nothing is sent to Flora from here. Use status 'suggested' for layers you propose yourself (the user ticks them before anything is sent).",
     {"layers": {"type": "array", "items": {"type": "string"}}, "prompt": {"type": "string"}, "model": {"type": "string"}, "duration": {"type": "number"}, "status": {"type": "string"}}),
]
TOOLS_DEF += ss_ae_ops.register(globals())   # fonts, project_tidy, project_dump, list_effects, apply_ffx, essential_graphics, job_result
TOOLS_DEF += ss_production.register(globals())   # production_status, production_set, approve_phase, prerender_check


def tool_list():
    out = []
    for t in TOOLS_DEF:
        name, _, desc, props = t[:4]
        req = t[4] if len(t) > 4 else []
        out.append({"name": name, "description": desc, "inputSchema": {"type": "object", "properties": props, "required": req}})
    return out


# ---------------------------------------------------------------- client policy
# A brand set to "Codex only" (brand.json "assistant_only": "codex") keeps Claude off its projects. While one is active
# in After Effects the panel writes bridge/policy.json (it follows the open project) and every tool refuses a client
# that is not Codex, library tools included: nothing of that client's work reaches Claude.
POLICY = BRIDGE / "policy.json"   # the clone AE polls (MDNA_BRIDGE), where the panel writes it
CLIENT = {"name": ""}   # from the initialize request: Codex says "codex-mcp-client", Claude Code "claude-code"


def policy_block():
    try:
        p = json.loads(POLICY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if p.get("assistant_only") == "codex" and not CLIENT["name"].lower().startswith("codex"):
        return (f"Client policy: the brand active in After Effects ({p.get('brand', '?')}) is Codex only, so Motion DNA is off "
                f"for {CLIENT['name'] or 'this client'}. Do not work on this project; tell the user to use Codex, or to change "
                "the brand's AI assistant setting in the Motion DNA panel (Brands > the brand > Overview).")
    return None


# ---------------------------------------------------------------- JSON-RPC over stdio
def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def handle(req):
    method, rid = req.get("method"), req.get("id")
    if method == "initialize":
        CLIENT["name"] = str((req.get("params", {}).get("clientInfo") or {}).get("name", ""))
        return {"protocolVersion": req.get("params", {}).get("protocolVersion", PROTOCOL),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "motion-dna", "version": "0.1"},
                "instructions": "Motion DNA: a motion library for After Effects that gives AI-made motion its own identity. Everything is tagged "
                                "(roles, targets, channels, direction, energy 1 calm..5 explosive, tones): use list_tags, suggest_mix and list_packs "
                                "(styles) to pick or combine a move + token curve + duration for a feel. If you bring a reference analysis (a brand or "
                                "video placed in an energy range and tones, e.g. calm + modern), run match_reference: build what fits from existing "
                                "presets and CREATE what is missing (moves, curves, transitions, techniques), tag it, render its samples and add a style "
                                "(CONTRIBUTING.md section 8). Apply with apply_preset (duration, intensity, direction, ease), apply_pack, add_asset; undo "
                                "with remove_animation; check with render_frame and, before calling a build done, check_layout; then add_sound (sound effects made in code, by default unless silence is asked for). Never save the AE project unless asked. Working for a brand or a project? Read it first with get_brand and "
                                "save every review note with add_brand_note: each brand profile learns and keeps its own rules. "
                                "A whole piece (spot, reel, explainer) keeps its state in production.json: production_status says what is open; "
                                "record a gate only after the user's OK, with their words (approve_phase); a 'Production flow' warning in a tool's "
                                "answer means a gate was skipped or a round mixes kinds of change: tell the user; prerender_check runs the "
                                "pre-render list. "
                                "EDITABLE BY DEFAULT: build what you make as native, editable After Effects layers (text, shapes, solids, "
                                "precomps, 3D layers and a camera, keyframes on the library's curves), never as one rendered MP4, unless the user "
                                "asks for a render or a piece cannot be built in AE (shader, particles, physics: render only that piece, with alpha, "
                                "and keep text and pictures live on top). A picture, logo or clip you do not have becomes a placeholder precomp named "
                                "'PLACEHOLDER · <what goes here>' at its final size (a labelled solid in the brand colours), used wherever that "
                                "picture appears, so the user swaps its content once and the whole animation updates; list the placeholders at the end. "
                                "Read CLAUDE.md in the repo for the rules."}
    if method == "tools/list":
        return {"tools": tool_list()}
    if method == "tools/call":
        p = req.get("params", {})
        fn = {t[0]: t[1] for t in TOOLS_DEF}.get(p.get("name"))
        if not fn:
            return {"content": [{"type": "text", "text": f"Unknown tool {p.get('name')}"}], "isError": True}
        blocked = policy_block()
        if blocked:
            return {"content": [{"type": "text", "text": blocked}], "isError": True}
        try:
            text = fn(**(p.get("arguments") or {}))
            note = ss_production.consult(p.get("name"), p.get("arguments"))   # warns on a skipped gate, never blocks
            if isinstance(text, dict) and "content" in text:   # a tool that answers with images (render_frame, contact_sheet…)
                if note:
                    text["content"].append({"type": "text", "text": note.strip()})
                return text
            return {"content": [{"type": "text", "text": str(text) + note}]}
        except Exception as e:  # tool errors go back to the model, not as protocol errors
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    if method == "ping":
        return {}
    if rid is None:
        return None  # notification
    raise KeyError(method)


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            res = handle(req)
            if req.get("id") is not None and res is not None:
                send({"jsonrpc": "2.0", "id": req["id"], "result": res})
        except KeyError as e:
            if req.get("id") is not None:
                send({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32601, "message": f"Method not found: {e}"}})
        except Exception as e:
            if req.get("id") is not None:
                send({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32603, "message": str(e)}})


if __name__ == "__main__":
    main()
