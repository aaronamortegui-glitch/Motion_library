"""Project-level After Effects operations for the Motion DNA MCP server (tools/mcp/ss_motion_mcp.py).

Ideas taken from KumoAE (kumoproductions/mcp-aftereffects v0.3.2, MIT) and the MotionMaxxing MCP (MIT, merged from
Dakkshin and TheLlamainator after-effects-mcp), rebuilt on our file bridge; nothing of theirs is installed or copied
(credits in docs/OPEN_SOURCE.md). Kept in its own file so the main server stays readable:
  frame analysis (render_frame analyze=true), fonts, project_tidy, project_dump, list_effects, apply_ffx,
  essential_graphics, job_result (a run_jsx answer that arrived after its timeout).
Every tool that changes the project runs inside one undo group, so Edit > Undo takes all of it back. Nothing here saves,
closes or opens a project.

ss_motion_mcp.py calls register(globals()) and appends the returned tool definitions to TOOLS_DEF.
"""
import json
import pathlib
import re
import time

NS = {}   # run_jsx, js, COMP_JS, ROOT, INBOX, OUTBOX from the main server


def _run(body, timeout=180):
    try:
        return NS["run_jsx"](body, timeout=timeout, includes=())
    except RuntimeError as e:   # "ERROR line 12 in <temporary job>\nError: <message>" -> the message alone
        m = re.match(r"ERROR line \S+ in \S+\s+(?:Error: )?(.*)", str(e), re.S)
        if m:
            raise RuntimeError(m.group(1).strip()) from None
        raise


def _js(v):
    return json.dumps(v)


# ExtendScript has no JSON: a small writer (strings, numbers, booleans, null, arrays, plain objects)
JSON_JS = r"""
function J(v) {
    if (v === null || v === undefined) return "null";
    var t = typeof v;
    if (t === "number") return isFinite(v) ? String(Math.round(v * 10000) / 10000) : "null";
    if (t === "boolean") return v ? "true" : "false";
    if (t === "string") return '"' + v.replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\r/g, "\\r").replace(/\n/g, "\\n").replace(/\t/g, "\\t").replace(/[\x00-\x1f]/g, " ") + '"';
    if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(J(v[i])); return "[" + a.join(",") + "]"; }
    var o = []; for (var k in v) if (v.hasOwnProperty(k)) o.push(J(k) + ":" + J(v[k])); return "{" + o.join(",") + "}";
}
"""

UNDO_JS = """
function undoable(label, fn) {   // one undo group per call: Edit > Undo takes the whole change back
    app.beginUndoGroup("Motion DNA: " + label);
    try { return fn(); } finally { app.endUndoGroup(); }
}
"""

WALK_JS = r"""
function layerType(L) {
    if (L instanceof TextLayer) return "text"; if (L instanceof ShapeLayer) return "shape"; if (L instanceof CameraLayer) return "camera";
    if (L instanceof LightLayer) return "light"; if (L.nullLayer) return "null"; if (L.adjustmentLayer) return "adjustment";
    if (L.source instanceof CompItem) return "precomp";
    if (L.source && L.source.mainSource instanceof SolidSource) return "solid";
    if (L.source && L.source.hasAudio && !L.source.hasVideo) return "audio";
    return "footage";
}
function compsIn(scope) {   // scope: a comp name (with the comps nested in it) or null = every comp of the project
    var out = [], seen = {};
    function add(c) { if (seen[c.id]) return; seen[c.id] = 1; out.push(c);
        for (var i = 1; i <= c.numLayers; i++) { var s = c.layer(i).source; if (s instanceof CompItem) add(s); } }
    if (scope) { var f = null; for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name === scope) { f = it; break; } }
        if (!f) throw new Error("Comp not found: " + scope); add(f); }
    else for (var j = 1; j <= app.project.numItems; j++) if (app.project.item(j) instanceof CompItem) add(app.project.item(j));
    return out;
}
"""


# ---------------------------------------------------------------- frame analysis (render_frame analyze=true)
def analyze_png(path, bg=None, comp_size=None):
    """Numbers for one frame: content bounds, empty margins and flat edge bands (black bars) per side, coverage, and the
    sides where content touches the frame edge (an element running off frame). Content = opaque pixels when the PNG
    has transparency, else pixels that differ from the background colour (bg as 0-1 or 0-255 RGB, else the corners)."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return "analysis skipped: needs Pillow and numpy in the Python that runs the MCP (pip install pillow numpy)"
    im = Image.open(path).convert("RGBA")
    a = np.asarray(im).astype(np.int16)
    h, w = a.shape[:2]
    rgb, alpha = a[:, :, :3], a[:, :, 3]
    transparent = (alpha < 250).mean() > 0.001
    ref_bg = None
    if transparent:
        content = alpha > 8
        basis = "alpha"
    else:
        if bg is None:
            corners = np.concatenate([rgb[:4, :4].reshape(-1, 3), rgb[:4, -4:].reshape(-1, 3), rgb[-4:, :4].reshape(-1, 3), rgb[-4:, -4:].reshape(-1, 3)])
            ref = np.median(corners, axis=0)
            basis = "corner colour"
        else:
            ref = np.array([c * 255 if max(bg) <= 1 else c for c in bg][:3])
            basis = "comp background"
        ref_bg = ref
        content = np.abs(rgb - ref).max(axis=2) > 12
    k = (comp_size[0] / w) if comp_size else 1.0   # report in comp pixels when the PNG was scaled
    cov = content.mean() * 100
    lines = [f"analysis ({basis}): coverage {cov:.1f}% of the frame" if cov >= 1 else f"analysis ({basis}): coverage {cov:.2f}% of the frame"]
    if not content.any():
        return lines[0] + " · EMPTY FRAME: nothing visible"
    ys, xs = np.where(content.any(axis=1))[0], np.where(content.any(axis=0))[0]
    x0, x1, y0, y1 = xs[0], xs[-1] + 1, ys[0], ys[-1] + 1
    lines.append(f"content bounds x {x0 * k:.0f}-{x1 * k:.0f}, y {y0 * k:.0f}-{y1 * k:.0f} ({(x1 - x0) * k:.0f}x{(y1 - y0) * k:.0f})")
    margins = {"top": y0, "bottom": h - y1, "left": x0, "right": w - x1}
    lines.append("empty margins " + ", ".join(f"{s} {v * k:.0f}px ({v / (h if s in ('top', 'bottom') else w) * 100:.1f}%)" for s, v in margins.items()))

    def band(side):   # rows/columns from the edge that are one flat colour (a bar), whatever the content mask says
        seq = {"top": range(h), "bottom": range(h - 1, -1, -1), "left": range(w), "right": range(w - 1, -1, -1)}[side]
        n, colour = 0, None
        for i in seq:
            px = rgb[i] if side in ("top", "bottom") else rgb[:, i]
            op = alpha[i] if side in ("top", "bottom") else alpha[:, i]
            if (op < 250).mean() > 0.5:
                break   # transparent: an empty margin, not a bar
            if np.ptp(px, axis=0).max() > 10:
                break
            c = px.mean(axis=0)
            if colour is None:
                colour = c
            elif np.abs(c - colour).max() > 6:
                break
            n += 1
            if n > (h if side in ("top", "bottom") else w) * 0.45:
                break
        return n, colour

    bars, touches = [], []
    for side in ("top", "bottom", "left", "right"):
        n, colour = band(side)
        size = h if side in ("top", "bottom") else w
        if n >= max(2, size * 0.005) and n < size * 0.45:
            hexc = "#%02x%02x%02x" % tuple(int(round(v)) for v in colour)
            kind = "BLACK BAR" if colour.max() < 20 else "flat band"
            if ref_bg is not None and np.abs(colour - ref_bg).max() <= 12:
                kind = None   # the background itself (black included): already reported as an empty margin
            if kind:
                bars.append(f"{kind} {side} {n * k:.0f}px ({n / size * 100:.1f}%) {hexc}")
        edge = {"top": content[0], "bottom": content[-1], "left": content[:, 0], "right": content[:, -1]}[side]
        if 0.002 < edge.mean() < 0.6:   # a full-width plate covers the whole edge: only part of an edge is an element cut off
            touches.append(f"{side} ({edge.mean() * 100:.0f}% of the edge)")
    lines.append("edge bands: " + ("; ".join(bars) if bars else "none"))
    if touches:
        lines.append("content touches the frame edge at " + ", ".join(touches) + ": an element may run off frame (check_layout names the layer)")
    return " · ".join(lines)


# ---------------------------------------------------------------- late results
def _job_state(jid):
    """ready | failed | lost | running, from the files the bridge and run_jsx leave (a timed-out job is kept only when AE
    had started it: its first line writes <jid>.started; run_jsx marks it <jid>.late)."""
    INBOX, OUTBOX = NS["INBOX"], NS["OUTBOX"]
    if (OUTBOX / f"{jid}.txt").exists():
        return "ready"
    if (INBOX / f"{jid}.failed").exists():
        return "failed"   # the bridge ran it but could not write its answer (scripts may not write files)
    try:
        alive = NS["ae_running"]()
    except Exception:
        alive = True
    return "running" if alive else "lost"


STATE_TEXT = {"ready": "ANSWER READY", "running": "still running in AE", "failed": "ran, but its answer could not be written",
              "lost": "lost: After Effects closed before it answered"}


def _forget(jid):
    OUTBOX, TOOLS = NS["OUTBOX"], NS["ROOT"] / "tools"
    for f in (OUTBOX / f"{jid}.late", OUTBOX / f"{jid}.started", TOOLS / f"_mcp_{jid}.jsx", NS["INBOX"] / f"{jid}.failed"):
        f.unlink(missing_ok=True)


def t_job_result(job_id=None, cancel=False):
    OUTBOX = NS["OUTBOX"]
    if not job_id:   # the jobs that timed out while AE was running them
        pend = []
        for f in sorted(OUTBOX.glob("*_mcp.late")):
            if time.time() - f.stat().st_mtime > 3 * 86400:   # the bridge keeps answers 3 days
                _forget(f.stem)
            else:
                pend.append(f)
        if not pend:
            return "No job is waiting: no run_jsx call timed out while After Effects was running it."
        out = [f"{f.stem} · timed out {f.read_text(encoding='utf-8', errors='replace').strip()} · {STATE_TEXT[_job_state(f.stem)]}" for f in pend]
        return "Jobs that timed out while AE ran them (read one with job_result(job_id)):\n" + "\n".join(out)
    jid = job_id.strip().removesuffix(".txt").removesuffix(".jsx").removesuffix(".late")
    if not re.fullmatch(r"\d+_mcp", jid):
        raise ValueError(f"'{job_id}' is not a job_id: it looks like 1796867361758563200_mcp (the timeout error names it)")
    res = OUTBOX / f"{jid}.txt"
    state = _job_state(jid)
    if state == "ready":
        text = res.read_text(encoding="utf-8", errors="replace")
        _forget(jid)
        status, _, rest = text.partition("\n")
        return ("answer (late): " if status.startswith("OK") else "the job failed: " + status + "\n") + rest.strip()
    if not (OUTBOX / f"{jid}.late").exists():
        return f"No job {jid}: its answer was already read, it never started (the timeout took it off the queue), or it is older than 3 days."
    if state in ("lost", "failed") or cancel:
        _forget(jid)
        if cancel and state == "running":
            return f"{jid} forgotten: After Effects may still finish it (a running script cannot be stopped), but its answer will not be read."
        return (f"{jid} will never answer: " + ("After Effects closed before it finished. Check what it changed, then run it again if needed."
                if state == "lost" else "AE ran it but could not write the answer: tick Preferences > Scripting & Expressions > "
                "Allow Scripts to Write Files and Access Network, then run it again."))
    return f"{jid} is still running in After Effects (no answer yet). Call again later; cancel=true forgets it."


# ---------------------------------------------------------------- fonts
FONT_JS = r"""
function fontInstalled(ps) {
    try { var f = app.fonts.getFontsByPostScriptName(ps); return f && f.length > 0 && !f[0].isSubstitute; } catch (e) { return null; }
}
function docFonts(doc) {   // every font in a text document (per-character runs when AE exposes them)
    var out = {}; out[doc.font] = 1;
    try { var n = doc.text.length; if (n > 1 && doc.characterRange) for (var i = 0; i < n; i++) out[doc.characterRange(i, i + 1).font] = 1; } catch (e) {}
    return out;
}
function swapDoc(doc, from, to) {   // returns [doc, characters changed]; leaves runs in other fonts alone
    var n = doc.text.length, changed = 0, ranged = false;
    try {
        if (doc.characterRange && n > 0) {
            ranged = true;
            var i = 0;
            while (i < n) { var j = i; var isF = doc.characterRange(i, i + 1).font === from;
                while (j < n && (doc.characterRange(j, j + 1).font === from) === isF) j++;
                if (isF) { doc.characterRange(i, j).font = to; changed += j - i; } i = j; }
        }
    } catch (e) { ranged = false; changed = 0; }
    if (!ranged && doc.font === from) { doc.font = to; changed = Math.max(n, 1); }
    return [doc, changed];
}
"""


def t_fonts(action="list", from_font=None, to_font=None, comp=None):
    """list: every font used by text layers (in comp and its precomps, or the whole project) with the layers using it,
    and which are missing or substituted. replace: from_font -> to_font everywhere in that scope, keyframes included."""
    if action == "list":
        return _run(JSON_JS + WALK_JS + FONT_JS + f"""var used = {{}}, comps = compsIn({_js(comp)}), nText = 0;
for (var c = 0; c < comps.length; c++) for (var i = 1; i <= comps[c].numLayers; i++) {{ var L = comps[c].layer(i); if (!(L instanceof TextLayer)) continue; nText++;
  var st = L.property("ADBE Text Properties").property("ADBE Text Document"), docs = [];
  if (st.numKeys) for (var k = 1; k <= st.numKeys; k++) docs.push(st.keyValue(k)); else docs.push(st.value);
  for (var d = 0; d < docs.length; d++) {{ var fs = docFonts(docs[d]); for (var f in fs) {{ if (!used[f]) used[f] = {{}}; used[f][comps[c].name + " > " + L.name] = 1; }} }} }}
var miss = {{}}; try {{ var m = app.fonts.missingOrSubstitutedFonts; for (var q = 0; q < m.length; q++) miss[m[q].postScriptName] = 1; }} catch (e) {{}}
var lines = [], nMiss = 0;
for (var f in used) {{ var inst = fontInstalled(f), ls = []; for (var l in used[f]) ls.push(l);
  var bad = miss[f] || inst === false; if (bad) nMiss++;
  lines.push((bad ? "MISSING " : "ok      ") + f + " · " + ls.length + " layer(s): " + ls.slice(0, 6).join("; ") + (ls.length > 6 ? "; …" : "")); }}
for (var f2 in miss) if (!used[f2]) {{ lines.push("MISSING " + f2 + " · substituted somewhere in the project (not in a text layer of this scope)"); nMiss++; }}
lines.sort();
return nText + " text layer(s) in " + comps.length + " comp(s) · " + lines.length + " font(s), " + nMiss + " missing or substituted" + (nMiss ? " (replace them with fonts(action='replace', from_font, to_font))" : "") + "\\n" + lines.join("\\n");""")
    if action != "replace":
        raise ValueError("action must be list or replace")
    if not from_font or not to_font:
        raise ValueError("replace needs from_font and to_font (PostScript names, e.g. InterTight-Bold; fonts(action='list') shows them)")
    return _run(UNDO_JS + WALK_JS + FONT_JS + f"""var from = {_js(from_font)}, to = {_js(to_font)};
if (fontInstalled(to) === false) {{
  var hint = ""; try {{ var fam = to.split("-")[0], all = app.fonts.allFonts, s = [];
    for (var g = 0; g < all.length && s.length < 8; g++) for (var h = 0; h < all[g].length; h++) if (all[g][h].postScriptName.toLowerCase().indexOf(fam.toLowerCase()) === 0) s.push(all[g][h].postScriptName);
    if (s.length) hint = " Installed fonts like it: " + s.join(", ") + "."; }} catch (e) {{}}
  throw new Error("Font " + to + " is not installed: nothing changed." + hint); }}
return undoable("replace font", function () {{
  var comps = compsIn({_js(comp)}), rep = [], chars = 0;
  for (var c = 0; c < comps.length; c++) for (var i = 1; i <= comps[c].numLayers; i++) {{ var L = comps[c].layer(i); if (!(L instanceof TextLayer)) continue;
    var st = L.property("ADBE Text Properties").property("ADBE Text Document"), n = 0, keys = 0;
    if (st.numKeys) {{ for (var k = 1; k <= st.numKeys; k++) {{ var r = swapDoc(st.keyValue(k), from, to); if (r[1]) {{ st.setValueAtKey(k, r[0]); n += r[1]; keys++; }} }} }}
    else {{ var r2 = swapDoc(st.value, from, to); if (r2[1]) {{ st.setValue(r2[0]); n += r2[1]; }} }}
    if (n) {{ chars += n; rep.push(comps[c].name + " > " + L.name + " (" + n + " character(s)" + (keys ? ", " + keys + " keyframe(s)" : "") + ")"); }} }}
  if (!rep.length) return "No text uses " + from + " in " + comps.length + " comp(s): nothing changed.";
  return "Replaced " + from + " with " + to + " in " + rep.length + " layer(s), " + chars + " character(s) (one undo step):\\n" + rep.join("\\n");
}});""")


# ---------------------------------------------------------------- project tidy
def t_project_tidy(apply=False, empty_folders=False):
    """Report (default) or do: remove unused footage, consolidate duplicate footage, remove empty folders. One undo step."""
    return _run(UNDO_JS + f"""var P = app.project;
function count() {{ var n = {{items: P.numItems, footage: 0, unused: 0, folders: 0, empty: 0, dup: 0, sol: 0}}, byFile = {{}}, bySolid = {{}};
  for (var i = 1; i <= P.numItems; i++) {{ var it = P.item(i);
    if (it instanceof FootageItem) {{ n.footage++; if (!it.usedIn.length) n.unused++;
      if (it.file) {{ var key = it.file.fsName.toLowerCase(); if (byFile[key]) n.dup++; else byFile[key] = 1; }}
      else if (it.mainSource instanceof SolidSource) {{ var sk = it.width + "x" + it.height + "|" + it.mainSource.color.join(","); if (bySolid[sk]) n.sol++; else bySolid[sk] = 1; }} }}
    if (it instanceof FolderItem) {{ n.folders++; if (!it.numItems) n.empty++; }} }}
  return n; }}
function line(n) {{ return "items " + n.items + " · footage " + n.footage + " (unused " + n.unused + ", same file imported twice " + n.dup + ", identical solids " + n.sol + ") · folders " + n.folders + " (empty " + n.empty + ")"; }}
var a = count(), desc = line(a);
if (!{_js(bool(apply))}) {{
  var ex = [], ef = []; for (var i = 1; i <= P.numItems; i++) {{ var it = P.item(i);
    if (it instanceof FootageItem && !it.usedIn.length && ex.length < 15) ex.push(it.name); if (it instanceof FolderItem && !it.numItems && ef.length < 15) ef.push(it.name); }}
  return "Dry run (nothing changed): " + desc + (ex.length ? "\\nunused: " + ex.join(", ") + (a.unused > ex.length ? ", …" : "") : "") +
    (ef.length ? "\\nempty folders: " + ef.join(", ") + ({_js(bool(empty_folders))} ? "" : " (kept: pass empty_folders=true to remove them)") : "") +
    "\\nCall project_tidy(apply=true) to remove unused footage, merge duplicates" + ({_js(bool(empty_folders))} ? " and remove empty folders" : "") + " (one undo step; the project is not saved).";
}}
return undoable("tidy project", function () {{
  var merged = P.consolidateFootage(), removed = P.removeUnusedFootage(), folders = 0;
  if ({_js(bool(empty_folders))}) {{ var again = true; while (again) {{ again = false;
    for (var i = P.numItems; i >= 1; i--) {{ var it = P.item(i); if (it instanceof FolderItem && !it.numItems) {{ it.remove(); folders++; again = true; }} }} }} }}
  var b = count();
  return "Tidied (one undo step, project not saved): merged " + merged + " duplicate footage item(s), removed " + removed + " unused footage item(s)" +
    ({_js(bool(empty_folders))} ? " and " + folders + " empty folder(s)" : "") + "\\nbefore: " + desc + "\\nafter:  " + line(b);
}});""")


# ---------------------------------------------------------------- project dump
DUMP_JS = r"""
function propsOf(group, path, acc, depth) {   // animated properties (keyframe counts) and expressions (with their errors)
    if (depth > 12) return;
    for (var i = 1; i <= group.numProperties; i++) {
        var p; try { p = group.property(i); } catch (e) { continue; }
        if (!p) continue;
        var here = path ? path + "/" + p.name : p.name;
        if (p.propertyType === PropertyType.PROPERTY) {
            var e = null;
            try { if (p.canSetExpression && p.expression !== "") e = {path: here, enabled: p.expressionEnabled, error: p.expressionError || "", code: p.expression.length > 400 ? p.expression.substr(0, 400) + "…" : p.expression}; } catch (x) {}
            if (e) acc.expr.push(e);
            try { if (p.numKeys > 0) acc.keys.push({path: here, keys: p.numKeys}); } catch (x2) {}
        } else propsOf(p, here, acc, depth + 1);
    }
}
function dumpLayer(L) {
    var o = {index: L.index, name: L.name, type: layerType(L), in_s: L.inPoint, out_s: L.outPoint, start_s: L.startTime, enabled: L.enabled,
             parent: L.parent ? L.parent.name : null, threeD: !!L.threeDLayer, blend: String(L.blendingMode), source: L.source ? L.source.name : null};
    try { o.matte = L.hasTrackMatte ? (L.trackMatteLayer ? L.trackMatteLayer.name : String(L.trackMatteType)) : null; } catch (e) {}
    var fx = L.property("ADBE Effect Parade"); o.effects = [];
    if (fx) for (var i = 1; i <= fx.numProperties; i++) o.effects.push({name: fx.property(i).name, matchName: fx.property(i).matchName, enabled: fx.property(i).enabled});
    var mk = L.property("ADBE Mask Parade"); o.masks = mk ? mk.numProperties : 0;
    if (L instanceof TextLayer) { try { var d = L.property("ADBE Text Properties").property("ADBE Text Document").value; o.text = d.text.length > 200 ? d.text.substr(0, 200) + "…" : d.text; o.font = d.font; } catch (e) {} }
    var acc = {keys: [], expr: []}; propsOf(L, "", acc, 0);
    o.keyframes = acc.keys; o.expressions = acc.expr;
    o.expression_errors = 0; for (var j = 0; j < acc.expr.length; j++) if (acc.expr[j].error) o.expression_errors++;
    return o;
}
"""


def t_project_dump(comp=None, path=None, compare_to=None):
    """Write the project's structure as JSON for a handoff or a diff; compare_to = an earlier dump to diff against."""
    root = NS["ROOT"]
    out = pathlib.Path(path) if path else root / "research" / "mcp" / f"dump_{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    res = _run(JSON_JS + WALK_JS + DUMP_JS + f"""var P = app.project, comps = compsIn({_js(comp)}), D = {{project: P.file ? P.file.fsName : null, saved: !P.dirty,
  ae: app.version, written: new Date().toString(), scope: {_js(comp)}, comps: [], footage: [], folders: []}};
for (var c = 0; c < comps.length; c++) {{ var C = comps[c], co = {{name: C.name, id: C.id, width: C.width, height: C.height, fps: C.frameRate, duration_s: C.duration,
    bg: C.bgColor, work_area: [C.workAreaStart, C.workAreaStart + C.workAreaDuration], folder: C.parentFolder ? C.parentFolder.name : null, layers: []}};
  for (var i = 1; i <= C.numLayers; i++) co.layers.push(dumpLayer(C.layer(i)));
  D.comps.push(co); }}
if (!{_js(comp)}) for (var i = 1; i <= P.numItems; i++) {{ var it = P.item(i);
  if (it instanceof FootageItem) D.footage.push({{name: it.name, file: it.file ? it.file.fsName : null, missing: !!it.footageMissing, used_in: it.usedIn.length,
      solid: it.mainSource instanceof SolidSource, size: [it.width, it.height], duration_s: it.duration, folder: it.parentFolder ? it.parentFolder.name : null}});
  if (it instanceof FolderItem) D.folders.push({{name: it.name, items: it.numItems}}); }}
var f = new File({_js(tmp.as_posix())}); f.encoding = "UTF-8"; f.open("w"); f.write(J(D)); f.close();
return "ok";""", timeout=600)
    if res != "ok":
        raise RuntimeError(res)
    tmp.replace(out)
    d = json.loads(out.read_text(encoding="utf-8"))
    layers = sum(len(c["layers"]) for c in d["comps"])
    keys = sum(k["keys"] for c in d["comps"] for L in c["layers"] for k in L["keyframes"])
    exprs = [(c["name"], L["name"], e) for c in d["comps"] for L in c["layers"] for e in L["expressions"]]
    errs = [x for x in exprs if x[2]["error"]]
    fx = sum(len(L["effects"]) for c in d["comps"] for L in c["layers"])
    missing = [f["name"] for f in d["footage"] if f["missing"]]
    lines = [f"Wrote {out}", f"{len(d['comps'])} comp(s), {layers} layer(s), {fx} effect(s), {keys} keyframe(s), {len(exprs)} expression(s), "
             f"{len(errs)} with errors" + (f", {len(d['footage'])} footage item(s) ({len(missing)} missing)" if not comp else "")]
    for c, L, e in errs[:20]:
        lines.append(f"EXPRESSION ERROR {c} > {L} > {e['path']}: {e['error'][:160]}")
    if missing:
        lines.append("MISSING FOOTAGE: " + ", ".join(missing[:20]))
    if compare_to:
        lines.append(_diff_dumps(json.loads(pathlib.Path(compare_to).read_text(encoding="utf-8")), d))
    return "\n".join(lines)


def _diff_dumps(a, b):
    """What changed between two project_dump files: comps and layers added or removed, timing, effects, keyframes, expressions."""
    def index(d):
        return {c["name"]: c for c in d["comps"]}
    ca, cb = index(a), index(b)
    out = []
    for n in sorted(set(cb) - set(ca)):
        out.append(f"+ comp {n}")
    for n in sorted(set(ca) - set(cb)):
        out.append(f"- comp {n}")
    for n in sorted(set(ca) & set(cb)):
        A, B = ca[n], cb[n]
        for k in ("width", "height", "fps", "duration_s"):
            if A[k] != B[k]:
                out.append(f"~ {n}: {k} {A[k]} -> {B[k]}")
        la, lb = {L["name"]: L for L in A["layers"]}, {L["name"]: L for L in B["layers"]}
        for L in sorted(set(lb) - set(la)):
            out.append(f"+ {n} > {L}")
        for L in sorted(set(la) - set(lb)):
            out.append(f"- {n} > {L}")
        for L in sorted(set(la) & set(lb)):
            x, y, ch = la[L], lb[L], []
            for k in ("index", "in_s", "out_s", "enabled", "parent", "text", "font", "source"):
                if x.get(k) != y.get(k):
                    ch.append(f"{k} {x.get(k)!r} -> {y.get(k)!r}")
            if [e["matchName"] for e in x["effects"]] != [e["matchName"] for e in y["effects"]]:
                ch.append("effects " + ", ".join(e["name"] for e in x["effects"]) + " -> " + ", ".join(e["name"] for e in y["effects"]))
            kx, ky = {k["path"]: k["keys"] for k in x["keyframes"]}, {k["path"]: k["keys"] for k in y["keyframes"]}
            for p in sorted(set(kx) | set(ky)):
                if kx.get(p) != ky.get(p):
                    ch.append(f"keys {p} {kx.get(p, 0)} -> {ky.get(p, 0)}")
            ex, ey = {e["path"]: e for e in x["expressions"]}, {e["path"]: e for e in y["expressions"]}
            for p in sorted(set(ex) | set(ey)):
                if (ex.get(p) or {}).get("code") != (ey.get(p) or {}).get("code"):
                    ch.append(f"expression {p} " + ("added" if p not in ex else "removed" if p not in ey else "changed"))
                elif p in ey and ey[p]["error"] and not ex[p]["error"]:
                    ch.append(f"expression {p} now fails: {ey[p]['error'][:100]}")
            if ch:
                out.append(f"~ {n} > {L}: " + "; ".join(ch))
    return "diff vs earlier dump: " + (f"{len(out)} change(s)\n" + "\n".join(out[:200]) if out else "no change")


# ---------------------------------------------------------------- effects and .ffx presets
def _ffx_dirs():
    import os
    import glob
    dirs = []
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files") + r"\Adobe", "/Applications"):
        dirs += sorted(glob.glob(os.path.join(base, "Adobe After Effects 20*", "Support Files", "Presets"))) + \
                sorted(glob.glob(os.path.join(base, "Adobe After Effects 20*", "Presets")))
    docs = pathlib.Path.home() / "Documents" / "Adobe"
    dirs += sorted(str(p) for p in docs.glob("After Effects 20*/User Presets"))
    return [pathlib.Path(d) for d in dirs if pathlib.Path(d).is_dir()]


def t_list_effects(query=None, kind="effects", limit=200):
    """kind effects: the effects installed in this AE (display name | matchName | category); kind ffx: .ffx preset files on disk."""
    if kind == "ffx":
        q = (query or "").lower()
        found = []
        for d in _ffx_dirs():
            for f in d.rglob("*.ffx"):
                if not q or q in str(f.relative_to(d)).lower():
                    found.append(f"{f.stem} | {f}")
        found.sort()
        return f"{len(found)} .ffx preset(s)" + (f" matching '{query}'" if query else "") + " in " + ", ".join(str(d) for d in _ffx_dirs()) + \
            "\n" + "\n".join(found[:limit]) + (f"\n… {len(found) - limit} more (narrow with query)" if len(found) > limit else "")
    if kind != "effects":
        raise ValueError("kind must be effects or ffx")
    return _run(f"""var q = {_js((query or "").lower())}, E = app.effects, o = [];
for (var i = 0; i < E.length; i++) {{ var e = E[i], line = e.displayName + " | " + e.matchName + " | " + e.category;
  if (!q || line.toLowerCase().indexOf(q) >= 0) o.push(line); }}
o.sort(); var n = o.length;
return n + " effect(s) installed" + (q ? " matching '" + q + "'" : "") + " (display name | matchName | category; add by matchName, it does not change with AE's language)\\n" + o.slice(0, {int(limit)}).join("\\n") + (n > {int(limit)} ? "\\n… " + (n - {int(limit)}) + " more (narrow with query)" : "");""")


def t_apply_ffx(preset, layers=None, comp=None):
    """Apply a .ffx animation preset (a path, or a name found in AE's Presets / User Presets) to layers. One undo step."""
    p = pathlib.Path(preset)
    if not p.is_file():
        hits = [f for d in _ffx_dirs() for f in d.rglob("*.ffx") if f.stem.lower() == preset.lower().removesuffix(".ffx")]
        if not hits:
            near = [f.stem for d in _ffx_dirs() for f in d.rglob("*.ffx") if preset.lower() in f.stem.lower()][:10]
            raise FileNotFoundError(f"No .ffx file or preset named '{preset}'." + (f" Close: {', '.join(near)}." if near else "") +
                                    " list_effects(kind='ffx', query=…) lists them.")
        p = hits[0]
    if p.suffix.lower() != ".ffx":
        raise ValueError(f"{p} is not an .ffx preset")
    return _run(NS["COMP_JS"] + UNDO_JS + f"""var c = findComp({_js(comp)}), Ls = findLayers(c, {_js(layers or [])}), f = new File({_js(p.as_posix())});
if (!f.exists) throw new Error("Preset file not found: " + f.fsName);
function keys(g, d) {{ var n = 0; for (var i = 1; i <= g.numProperties; i++) {{ var q; try {{ q = g.property(i); }} catch (e) {{ continue; }}
  if (q.propertyType === PropertyType.PROPERTY) {{ try {{ n += q.numKeys; }} catch (e2) {{}} }} else if (d < 12) n += keys(q, d + 1); }} return n; }}
var sel = []; for (var s = 0; s < c.selectedLayers.length; s++) sel.push(c.selectedLayers[s]);
var prev = app.project.activeItem, shown = prev !== c;
if (shown) c.openInViewer();   // applyPreset acts on the selected layers of the comp in the viewer: show this comp while it runs
return undoable("apply " + f.displayName, function () {{
  var o = [];
  for (var i = 0; i < Ls.length; i++) {{ var L = Ls[i], fx = L.property("ADBE Effect Parade"), before = fx ? fx.numProperties : 0, k0 = keys(L, 0);
    for (var u = 1; u <= c.numLayers; u++) c.layer(u).selected = false;
    L.selected = true;   // applyPreset acts on the comp's selected layers: select this one alone
    L.applyPreset(f);
    fx = L.property("ADBE Effect Parade");   // a reference taken before the preset may be stale now
    var after = fx ? fx.numProperties : 0, names = [], k1 = keys(L, 0);
    for (var k = before + 1; k <= after; k++) names.push(fx.property(k).name);
    if (!names.length && k1 === k0) {{ o.push(L.name + ": WARNING no effect or keyframe added (a text preset on a non-text layer? a preset that only sets values?): look at it with render_frame"); continue; }}
    o.push(L.name + ": " + (names.length ? "+ effects " + names.join(", ") : "no new effect") + (k1 !== k0 ? ", keyframes " + k0 + " -> " + k1 : "")); }}
  for (var u2 = 1; u2 <= c.numLayers; u2++) c.layer(u2).selected = false;
  for (var s2 = 0; s2 < sel.length; s2++) try {{ sel[s2].selected = true; }} catch (e) {{}}
  if (shown && prev instanceof CompItem) try {{ prev.openInViewer(); }} catch (e) {{}}
  return {_js(p.name)} + " on " + Ls.length + " layer(s), one undo step\\n" + o.join("\\n");
}});""")


# ---------------------------------------------------------------- Essential Graphics and MOGRT
PROP_JS = r"""
function propByPath(L, path) {   // "Source Text", "Transform/Position", "Effects/Fill/Color", "Contents/Rect 1/Fill 1/Color"
    var parts = path.split("/"), p = L;
    var alias = {"effects": "ADBE Effect Parade", "transform": "ADBE Transform Group", "contents": "ADBE Root Vectors Group", "text": "ADBE Text Properties", "masks": "ADBE Mask Parade"};
    for (var i = 0; i < parts.length; i++) {
        var nm = parts[i], q = null;
        if (nm === "Source Text" && L instanceof TextLayer && i === 0) { p = L.property("ADBE Text Properties").property("ADBE Text Document"); continue; }
        try { q = p.property(nm); } catch (e) {}
        if (!q && alias[nm.toLowerCase()]) try { q = p.property(alias[nm.toLowerCase()]); } catch (e) {}
        if (!q && i === 0) try { q = L.property("ADBE Transform Group").property(nm); } catch (e) {}
        if (!q) throw new Error("Property not found on " + L.name + ": '" + nm + "' in '" + path + "'");
        p = q;
    }
    if (p.propertyType !== PropertyType.PROPERTY) throw new Error(path + " on " + L.name + " is a group, not a property");
    return p;
}
function egpList(c) {
    var o = []; try { for (var i = 1; i <= c.motionGraphicsTemplateControllerCount; i++) o.push(i + ". " + c.getMotionGraphicsTemplateControllerName(i)); } catch (e) { return ["(this After Effects cannot read the panel's controls)"]; }
    return o;
}
"""


def t_essential_graphics(action="list", comp=None, props=None, template_name=None, path=None, overwrite=False):
    """list | add (props = [{layer, property, name}]) | export (a .mogrt; the project must be saved first)."""
    if action == "list":
        return _run(NS["COMP_JS"] + PROP_JS + f"""var c = findComp({_js(comp)}), l = egpList(c);
return c.name + " · template name: " + (c.motionGraphicsTemplateName || "(none)") + " · " + l.length + " control(s)" + (l.length ? "\\n" + l.join("\\n") : "");""")
    if action == "add":
        if not props:
            raise ValueError("add needs props = [{layer, property, name}], e.g. {layer: 'Title', property: 'Source Text', name: 'Headline'}")
        return _run(NS["COMP_JS"] + UNDO_JS + PROP_JS + f"""var c = findComp({_js(comp)}), P = {_js(props)}, tn = {_js(template_name)};
var todo = [];   // check everything first: nothing is added if one property is wrong
for (var i = 0; i < P.length; i++) {{ var L = c.layer(P[i].layer); if (!L) throw new Error("Layer not found: " + P[i].layer);
  var p = propByPath(L, P[i].property || "Source Text");
  if (!p.canAddToMotionGraphicsTemplate(c)) throw new Error(L.name + " > " + (P[i].property || "Source Text") + " cannot go in the Essential Graphics panel (only values, colours, checkboxes, sliders, points, angles, source text, dropdowns and footage do)");
  todo.push([p, P[i].name || (L.name + " " + p.name)]); }}
return undoable("Essential Graphics", function () {{
  if (tn) c.motionGraphicsTemplateName = tn; else if (!c.motionGraphicsTemplateName) c.motionGraphicsTemplateName = c.name;
  var o = []; for (var k = 0; k < todo.length; k++) {{ var ok = todo[k][0].addToMotionGraphicsTemplateAs(c, todo[k][1]); o.push((ok ? "+ " : "FAILED ") + todo[k][1]); }}
  return "Essential Graphics of " + c.name + " (template '" + c.motionGraphicsTemplateName + "', one undo step):\\n" + o.join("\\n") + "\\nnow: " + egpList(c).join(" · ");
}});""")
    if action != "export":
        raise ValueError("action must be list, add or export")
    dest = pathlib.Path(path) if path else NS["ROOT"] / "renders" / "mogrt"
    folder = dest if dest.suffix.lower() != ".mogrt" else dest.parent
    folder.mkdir(parents=True, exist_ok=True)
    before = {f: f.stat().st_mtime for f in folder.rglob("*.mogrt")}
    res = _run(NS["COMP_JS"] + PROP_JS + f"""var c = findComp({_js(comp)}), P = app.project;
if (!P.file) throw new Error("Save the project first: After Effects only exports a MOGRT from a saved project and would otherwise wait on a save dialog that blocks the bridge. Motion DNA never saves for you.");
if (P.dirty) throw new Error("The project has unsaved changes: After Effects would ask to save before exporting and that dialog blocks the bridge. Save it yourself (File > Save), then call again.");
if (!egpList(c).length) throw new Error(c.name + " has no Essential Graphics controls: add some with essential_graphics(action='add') first.");
var ok = c.exportAsMotionGraphicsTemplate({_js(bool(overwrite))}, {_js(folder.as_posix())});
if (!ok) throw new Error("After Effects refused the export" + ({_js(bool(overwrite))} ? "" : " (a file with that name may exist: overwrite=true)"));
return c.motionGraphicsTemplateName || c.name;""", timeout=600)
    for _ in range(120):   # AE writes "<template>.mogrt" inside the folder it is given (premiere-beta lesson 12)
        new = [f for f in folder.rglob("*.mogrt") if before.get(f) != f.stat().st_mtime]
        if new:
            return f"Exported '{res}' -> {new[0]} (Premiere: motion-dna-premiere add_mogrt; its sliders stop at 100, so keep controls 0-100)"
        time.sleep(0.5)
    return f"After Effects accepted the export of '{res}' but no new .mogrt appeared in {folder} yet: look there in a moment."


# ---------------------------------------------------------------- registration
def register(ns):
    NS.update({k: ns[k] for k in ("run_jsx", "js", "COMP_JS", "ROOT", "INBOX", "OUTBOX", "ae_running")})
    return [
        ("job_result", t_job_result, "Read the answer of a run_jsx (or any tool) call that timed out while After Effects was running it: the timeout error names the job_id. A job AE had not started yet is taken off the queue at the timeout instead (nothing changed, safe to retry), so a change is never applied twice. With no job_id, lists the jobs still out and whether each answer is ready, still running or lost (AE closed). cancel=true forgets one.",
         {"job_id": {"type": "string"}, "cancel": {"type": "boolean"}}),
        ("fonts", t_fonts, "Fonts of the text layers. action list (default): every font used in comp and the comps nested in it (default: the whole project), the layers using each and which are MISSING or substituted. action replace: from_font -> to_font (PostScript names, e.g. InterTight-Bold) in every text layer of that scope, Source Text keyframes and per-character runs included (runs in other fonts are left alone); refuses a font that is not installed; reports every layer and character count changed; one undo step.",
         {"action": {"type": "string", "enum": ["list", "replace"]}, "from_font": {"type": "string"}, "to_font": {"type": "string"}, "comp": {"type": "string"}}),
        ("project_tidy", t_project_tidy, "Tidy the project: unused footage, duplicate footage (the same file imported twice, identical solids) and empty folders. Default is a dry run with the counts and names; apply=true merges duplicates (Consolidate All Footage) and removes unused footage (Remove Unused Footage) in one undo step; empty folders go only with empty_folders=true (project setup creates empty bins on purpose) and reports before/after counts. Never saves the project.",
         {"apply": {"type": "boolean"}, "empty_folders": {"type": "boolean"}}),
        ("project_dump", t_project_dump, "Write the project's structure as JSON (research/mcp/dump_<time>.json, or path) for a handoff or a diff: comps (size, fps, duration, work area), layers (type, timing, parent, matte, blend, source, text and font), effects with matchNames, mask counts, keyframe counts per animated property, expressions with their errors, footage with missing flags. comp = only that comp and the comps nested in it. compare_to = an earlier dump: also lists what changed (comps/layers added or removed, timing, effects, keyframes, expressions that now fail). Reads only.",
         {"comp": {"type": "string"}, "path": {"type": "string"}, "compare_to": {"type": "string"}}),
        ("list_effects", t_list_effects, "kind effects (default): every effect installed in this After Effects as display name | matchName | category (add effects by matchName: it does not change with AE's language). kind ffx: the .ffx animation presets on disk (AE's Presets folder and Documents/Adobe/After Effects 20xx/User Presets). query filters both.",
         {"query": {"type": "string"}, "kind": {"type": "string", "enum": ["effects", "ffx"]}, "limit": {"type": "integer"}}),
        ("apply_ffx", t_apply_ffx, "Apply an .ffx animation preset to layers (by name, or the selected layers) of a comp (default: active): preset = a file path or a preset name found by list_effects(kind='ffx'). Reports the effects each layer gained; one undo step.",
         {"preset": {"type": "string"}, "layers": {"type": "array", "items": {"type": "string"}}, "comp": {"type": "string"}}, ["preset"]),
        ("essential_graphics", t_essential_graphics, "Essential Graphics and MOGRT export. action list: the comp's template name and controls. action add: props = [{layer, property, name}] where property is a path such as 'Source Text', 'Transform/Position', 'Effects/Fill/Color' or 'Effects/Slider Control/Slider' (every property is checked before any is added; one undo step); template_name names the template. action export: writes <template>.mogrt into path (a folder, default renders/mogrt) for Premiere (motion-dna-premiere add_mogrt); AE exports only from a saved project with no unsaved changes, so it refuses otherwise (Motion DNA never saves for you). Premiere caps sliders at 100: keep slider controls 0-100 and scale inside the expression.",
         {"action": {"type": "string", "enum": ["list", "add", "export"]}, "comp": {"type": "string"},
          "props": {"type": "array", "items": {"type": "object", "properties": {"layer": {"type": "string"}, "property": {"type": "string"}, "name": {"type": "string"}}, "required": ["layer"]}},
          "template_name": {"type": "string"}, "path": {"type": "string"}, "overwrite": {"type": "boolean"}}),
    ]
