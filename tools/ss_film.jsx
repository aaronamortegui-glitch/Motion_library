// SS Film — the After Effects runtime of "film as data" (tools/film.py compiles the film JSON into a plan per format and
// region; this file builds that plan into native, editable layers with the kit: SSE elements, SSS shapes, SST
// transitions, SSL looks, SSTX captions, SSP presets, and PLACEHOLDER precomps for media we do not have).
//
// The comp keeps a registry in its comment (element id -> plan hash + layer ids), so a rebuild only removes and rebuilds
// the elements whose resolved data changed: the rest of the comp, and every layer a designer added by hand, stays.
// A rebuilt element goes back between the layers it sat between; a new one goes above the nearest earlier element (the
// plan is back to front). Reordering elements in the JSON moves kept ones only with full = true.
//
// Usage (the MCP tool build_film does this in slices, to stay under the bridge's time limit):
//   #include "ss_presets.jsx" ... "ss_elements.jsx", "ss_transitions.jsx", "ss_text.jsx", then this file
//   var s = SSF.setup(plan, {full: false});      // creates or opens the comp, removes stale elements: {build: [ids], kept, removed}
//   SSF.build(plan, ["hook", "name"]);           // builds those elements (plan order), registers their layers
//   SSF.finish(plan);                            // markers, content-zone check of every text: warnings
var SSF = (function () {
    var TAG = "Motion DNA film v1";

    function rgb(hex) { var h = String(hex).replace("#", ""); return [parseInt(h.substr(0, 2), 16) / 255, parseInt(h.substr(2, 2), 16) / 255, parseInt(h.substr(4, 2), 16) / 255]; }
    function tr(L, p) { return L.property("ADBE Transform Group").property(p); }
    function enc(v) {   // ExtendScript has no JSON: enough for the registry (strings, numbers, arrays, plain objects)
        if (v === null || v === undefined) return "null";
        if (typeof v === "number") return isFinite(v) ? String(v) : "null";
        if (typeof v === "boolean") return String(v);
        if (typeof v === "string") return '"' + v.replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\n/g, "\\n").replace(/\r/g, "\\r").replace(/[\u0000-\u001f\u2028\u2029]/g, function (ch) { return "\\u" + ("000" + ch.charCodeAt(0).toString(16)).slice(-4); }) + '"';
        if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(enc(v[i])); return "[" + a.join(",") + "]"; }
        var o = []; for (var k in v) if (v.hasOwnProperty(k)) o.push(enc(k) + ":" + enc(v[k])); return "{" + o.join(",") + "}";
    }
    function findComp(name) { for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name === name) return it; } return null; }
    function folder(name) {
        for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof FolderItem && it.name === name) return it; }
        return app.project.items.addFolder(name);
    }
    // The registry is the last line of the comp comment, after the tag; whatever a designer wrote above it stays.
    function registry(c) {
        var s = c.comment || "", at = s.lastIndexOf(TAG + "\n");
        if (at < 0) return { film: "", hash: "", els: {}, mk: [], slot: {} };
        var r = null;
        try { r = eval("(" + s.substr(at + TAG.length + 1) + ")"); } catch (e) { r = null; }
        if (!r || typeof r !== "object" || !r.els)   // never guess: an empty registry would build every element twice
            throw new Error("the film registry in the comment of '" + c.name + "' is damaged (the line after '" + TAG + "'): undo the comment edit, or delete the comp and build again");
        r.mk = r.mk || []; r.slot = r.slot || {};
        return r;
    }
    function save(c, R) {
        var s = c.comment || "", at = s.lastIndexOf(TAG + "\n"), head = at < 0 ? s : s.substr(0, at);
        if (head && head.charAt(head.length - 1) !== "\n") head += "\n";
        c.comment = head + TAG + "\n" + enc(R);
    }
    function byId(c, id) {
        try { var L = app.project.layerByID(id); if (L && L.containingComp === c) return L; } catch (e) {}
        for (var i = 1; i <= c.numLayers; i++) if (c.layer(i).id === id) return c.layer(i);
        return null;
    }
    function layersOf(c, entry) { var out = []; for (var i = 0; entry && i < entry.l.length; i++) { var L = byId(c, entry.l[i]); if (L) out.push(L); } return out; }
    function removeEntry(c, entry) {
        var ls = layersOf(c, entry), solids = [], comps = [];
        for (var i = 0; i < ls.length; i++) {
            var src = ls[i].source;
            try { if (src && src.mainSource instanceof SolidSource) solids.push(src); } catch (e) {}
            if (src instanceof CompItem && src.name.indexOf(c.name + " \u00B7 ") === 0) comps.push(src);   // a kit precomp made for this comp (end card mark)
            try { ls[i].locked = false; ls[i].remove(); } catch (e2) {}
        }
        for (var k = 0; k < comps.length; k++) try {   // no orphan precomps (and their solids) after rebuilds
            if (comps[k].usedIn.length) continue;
            for (var q = 1; q <= comps[k].numLayers; q++) try { var s2 = comps[k].layer(q).source; if (s2 && s2.mainSource instanceof SolidSource) solids.push(s2); } catch (e5) {}
            comps[k].remove();
        } catch (e4) {}
        for (var j = 0; j < solids.length; j++) try { if (solids[j].usedIn.length === 0) solids[j].remove(); } catch (e3) {}   // no orphan solids after rebuilds
        return ls.length;
    }
    // Where an element sits in the stack: the layers right below and right above it that are not its own. A rebuild goes
    // back between them, so a layer a designer put above or below it keeps covering it or being covered.
    function slotOf(c, entry) {
        var ls = layersOf(c, entry), own = {}, top = 1e9, bot = 0, i;
        if (!ls.length) return null;
        for (i = 0; i < ls.length; i++) { own[ls[i].id] = true; if (ls[i].index < top) top = ls[i].index; if (ls[i].index > bot) bot = ls[i].index; }
        var below = 0, above = 0;
        for (i = bot + 1; i <= c.numLayers && !below; i++) if (!own[c.layer(i).id]) below = c.layer(i).id;
        for (i = top - 1; i >= 1 && !above; i--) if (!own[c.layer(i).id]) above = c.layer(i).id;
        return { below: below, above: above };
    }
    var FONT_OK = {};
    function font(ps, fallback) {   // the font AE can really draw (installed and not substituted), else the fallback
        var bad = {};
        try { var m = app.fonts.missingOrSubstitutedFonts; for (var j = 0; j < m.length; j++) bad[m[j].postScriptName] = true; } catch (e0) {}
        var list = [ps, fallback, "ArialMT"];
        for (var i = 0; i < list.length; i++) {
            if (!list[i]) continue;
            if (FONT_OK[list[i]] === undefined) { try { FONT_OK[list[i]] = app.fonts.getFontsByPostScriptName(list[i]).length > 0; } catch (e) { FONT_OK[list[i]] = true; } }
            if (FONT_OK[list[i]] && !bad[list[i]]) return list[i];
        }
        return "ArialMT";
    }

    // ------------------------------------------------------------------ setup: the comp and what must be rebuilt
    function setup(plan, o) {
        o = o || {};
        var P = plan.comp, c = findComp(P.name), made = false;
        if (!c) { c = app.project.items.addComp(P.name, P.w, P.h, 1, P.duration, P.fps); c.parentFolder = folder("Motion DNA films"); made = true; }
        var R = registry(c), removed = [], kept = [], build = [], want = {};
        var full = o.full || R.hash !== P.hash;
        if (R.hash !== P.hash) { c.width = P.w; c.height = P.h; c.frameRate = P.fps; c.duration = P.duration; }
        for (var i = 0; i < plan.elements.length; i++) want[plan.elements[i].id] = plan.elements[i].hash;
        var go = [], id, g;
        R.slot = {};
        for (id in R.els) if (R.els.hasOwnProperty(id)) {
            var alive = layersOf(c, R.els[id]).length > 0;
            if (full || want[id] !== R.els[id].h || !alive) go.push(id);
        }
        for (g = 0; g < go.length; g++) if (!full && want[go[g]] !== undefined) { var sl = slotOf(c, R.els[go[g]]); if (sl) R.slot[go[g]] = sl; }   // before anything moves
        for (g = 0; g < go.length; g++) { removeEntry(c, R.els[go[g]]); delete R.els[go[g]]; if (want[go[g]] === undefined) removed.push(go[g]); }
        for (var k = 0; k < plan.elements.length; k++) { var e = plan.elements[k]; if (R.els[e.id]) kept.push(e.id); else build.push(e.id); }
        R.film = plan.film; R.hash = P.hash; save(c, R);
        return { comp: c.name, made: made, full: full, build: build, kept: kept, removed: removed };
    }

    // ------------------------------------------------------------------ builders: one per element type
    function wrapLines(L, text, width) {   // greedy line breaks measured by AE: the text block stays inside `width`
        var p = L.property("ADBE Text Properties").property("ADBE Text Document"), words = String(text).split(/ +/), lines = [], cur = "";
        function w(s) { var d = p.value; d.text = s; p.setValue(d); return L.sourceRectAtTime(0, false).width; }
        for (var i = 0; i < words.length; i++) {
            var tryS = cur ? cur + " " + words[i] : words[i];
            if (cur && w(tryS) > width) { lines.push(cur); cur = words[i]; } else cur = tryS;
        }
        if (cur) lines.push(cur);
        var d = p.value; d.text = lines.join("\r"); p.setValue(d);
        return lines.length;
    }
    function placeAt(L, at, anchor, t) {   // the anchor point at a fraction of the text's own box, then the box at `at`
        var r = L.sourceRectAtTime(t || 0, false), ax = anchor ? anchor[0] : 0.5, ay = anchor ? anchor[1] : 0.5;
        tr(L, "ADBE Anchor Point").setValue([r.left + r.width * ax, r.top + r.height * ay]);
        tr(L, "ADBE Position").setValue(at);
    }
    function life(L, e) { L.inPoint = e["in"]; L.outPoint = e.out; }
    function elOpts(e, c) {
        var o = {}, k;
        for (k in e.opt) if (e.opt.hasOwnProperty(k)) o[k] = e.opt[k];
        o.t = e["in"];
        if (e.out < c.duration - c.frameDuration / 2) o.out = Math.max(e["in"] + 0.1, e.out - SSM.seconds("Arrive") - 0.05);   // the element's exit ends at its out
        return o;
    }
    var B = {};
    B.bg = function (c, e) {
        var S = c.layers.addSolid(rgb(e.colors[0]), e.id, c.width, c.height, 1, c.duration);
        if (e.colors.length > 1) {
            var fx = S.property("ADBE Effect Parade").addProperty("ADBE Ramp");
            fx.property("ADBE Ramp-0001").setValue([c.width / 2, 0]); fx.property("ADBE Ramp-0002").setValue(rgb(e.colors[0]));
            fx.property("ADBE Ramp-0003").setValue([c.width / 2, c.height]); fx.property("ADBE Ramp-0004").setValue(rgb(e.colors[1]));
        }
        life(S, e); return S;
    };
    B.text = function (c, e) {
        var L = c.layers.addText(e.text), p = L.property("ADBE Text Properties").property("ADBE Text Document"), d = p.value;
        d.resetCharStyle(); d.resetParagraphStyle();
        d.font = font(e.font, "InterTight-Bold"); d.fontSize = e.size; d.applyFill = true; d.fillColor = rgb(e.color); d.applyStroke = false;
        d.tracking = e.tracking || 0;
        if (e.leading) { d.autoLeading = false; d.leading = e.leading; }
        d.justification = ParagraphJustification.CENTER_JUSTIFY;   // explicit ifs: chained ternaries misbehave in ExtendScript
        if (e.align === "left") d.justification = ParagraphJustification.LEFT_JUSTIFY;
        if (e.align === "right") d.justification = ParagraphJustification.RIGHT_JUSTIFY;
        p.setValue(d);
        if (e.width) wrapLines(L, e.text, e.width);
        L.name = e.id;
        placeAt(L, e.at, e.anchor);
        life(L, e);
        if (e.anim && e.anim !== "none") {
            if (typeof e.anim === "string") SSP.applyText(L, e.anim, e.exit === true ? "both" : "in", e["in"]);
            else { var ao = {}; for (var k in e.anim) if (e.anim.hasOwnProperty(k)) ao[k] = e.anim[k]; ao.t = e["in"]; SSTX.animate(L, ao); }
        }
        if (typeof e.exit === "string") SSP.applyText(L, e.exit, "out");
        return L;
    };
    function ofLayer(c, R, id) {   // the main layer of the element `of` points to (underline, highlight, logo grid)
        var en = R.els[id]; if (!en) throw new Error("of: " + id + " is not built");
        var L = byId(c, en.m); if (!L) throw new Error("of: " + id + " has no main layer");
        for (var i = 1; i <= c.numLayers; i++) if (c.layer(i) !== L && c.layer(i).name === L.name)   // the kit finds its target by name
            throw new Error("of: two layers are named '" + L.name + "': rename the other one, so " + id + " is the one marked");
        return L.name;
    }
    B.element = function (c, e, R) {
        var o = elOpts(e, c), x = e.text, s = e.sub;
        switch (e.kind) {
            case "label": return SSE.label(c, x, o);
            case "lower_third": return SSE.lowerThird(c, x, s, o);
            case "title": return SSE.title(c, x, s, o);
            case "underline": return SSE.underline(c, ofLayer(c, R, e.of), o);
            case "highlight": return SSE.highlight(c, ofLayer(c, R, e.of), o);
            case "callout": return SSE.callout(c, x, e.point, o);
            case "counter": return SSE.counter(c, o.start || 0, o.value === undefined ? 100 : o.value, o);
            case "timer": return SSE.timer(c, o.value || 0, o);
            case "price_tag": return SSE.priceTag(c, x, s, o);
            case "handle": return SSE.handle(c, x, o);
            case "bubble": return SSE.bubble(c, x, o);
            case "sticker": return SSE.sticker(c, x, o);
            case "quote": return SSE.quote(c, x, s, o);
            case "list": return SSE.list(c, e.items || [], o);
            case "progress": return SSE.progress(c, o.value === undefined ? 70 : o.value, o);
            case "button": return SSE.button(c, x, o.pressed, o);
            case "kinetic": return SSE.kinetic(c, e.items || [], o);
            case "tiles": return SSE.tiles(c, x, o);
            case "text_box": return SSE.textbox(c, x, s, o);
            case "media": return SSE.media(c, x, o);
            case "scale_title": return SSE.scaleTitle(c, x, s, o);
            case "cinematic": return SSE.cinematic(c, x, o);
            case "chat": return SSE.chat(c, x, o);
            case "rating": return SSE.rating(c, o.value === undefined ? 5 : o.value, o);
            case "ring": return SSE.ring(c, o.value === undefined ? 70 : o.value, o);
            case "cursor": return SSE.cursor(c, x || "Dana", o);
            case "selection": return SSE.selection(c, x || "Frame 1", o);
            case "end_card": o.text = x || ""; if (s) o.tagline = s; return SSE.endCard(c, o);
            case "swap_fields": if (x) o.text = x; return SSE.swapFields(c, e.times || [], o);
            case "sentence_cards": return SSE.sentenceCards(c, e.items || [], e.times || [], o);
            case "logo_grid": return SSE.logoGrid(c, ofLayer(c, R, e.of), o);
        }
        throw new Error("element kind not in the film runtime: " + e.kind);
    };
    B.shape = function (c, e) {
        var o = {}, k; for (k in e.opt) if (e.opt.hasOwnProperty(k)) o[k] = e.opt[k];
        o.t = e["in"]; if (e.out < c.duration - c.frameDuration / 2) o.out = e.out;
        var L = SSS.add(c, e.kind, o); L.inPoint = e["in"]; L.outPoint = e.out; return L;
    };
    B.transition = function (c, e) { return e.look ? SST.recipe(c, e.look, e.at, e.opt) : SST.add(c, e.kind, e.at, e.opt); };
    B.look = function (c, e) {
        var o = {}, k; for (k in e.opt) if (e.opt.hasOwnProperty(k)) o[k] = e.opt[k];
        o.t = e["in"];
        if (e.background) return SSL.background(c, e.kind, o);
        if (o.dur === undefined && e.out < c.duration) o.dur = e.out - e["in"];
        return SSL.look(c, e.kind, o);
    };
    function importOnce(path) {
        var f = new File(path);
        for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof FootageItem && it.file && it.file.fsName === f.fsName) return it; }
        var item = app.project.importFile(new ImportOptions(f)); item.parentFolder = folder("Motion DNA films"); return item;
    }
    // One placeholder per picture, shared by every format: square, with a label small enough to survive the crop of any
    // box it covers (16:9, 9:16 ...). Replace its content once and every format updates.
    function placeholder(c, e) {
        var nm = "PLACEHOLDER \u00B7 " + e.what, had = false;
        for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name === nm) had = true; }
        var side = Math.round(Math.max(e.box[0], e.box[1])), L = SSE.placeholder(c, e.what, [side, side], { colors: e.colors });
        if (!had) {
            var P = L.source; P.parentFolder = folder("Motion DNA films");
            for (var j = 1; j <= P.numLayers; j++) if (P.layer(j) instanceof TextLayer) {
                var T = P.layer(j), tp = T.property("ADBE Text Properties").property("ADBE Text Document"), d = tp.value, r = T.sourceRectAtTime(0, false);
                if (r.width > side * 0.42) { d.fontSize = Math.max(24, d.fontSize * side * 0.42 / r.width); tp.setValue(d); r = T.sourceRectAtTime(0, false); }
                tr(T, "ADBE Position").setValue([side / 2 - r.left - r.width / 2, side / 2 - r.top - r.height / 2]);
            }
        }
        return L;
    }
    B.media = function (c, e) {
        var L;
        if (e.src) L = c.layers.add(importOnce(e.src));
        else L = placeholder(c, e);
        L.name = e.id;
        var w = L.source.width, h = L.source.height, f = e.fit === "contain" ? Math.min(e.box[0] / w, e.box[1] / h) : Math.max(e.box[0] / w, e.box[1] / h);
        tr(L, "ADBE Anchor Point").setValue([w / 2, h / 2]); tr(L, "ADBE Scale").setValue([f * 100, f * 100]); tr(L, "ADBE Position").setValue(e.at);
        if (e.fit !== "contain" && (w * f > e.box[0] + 1 || h * f > e.box[1] + 1)) {   // cover crops to the box with a mask, so the frame is the box
            var m = L.property("ADBE Mask Parade").addProperty("ADBE Mask Atom"), sh = new Shape(), bw = e.box[0] / f, bh = e.box[1] / f, x0 = (w - bw) / 2, y0 = (h - bh) / 2;
            sh.vertices = [[x0, y0], [x0 + bw, y0], [x0 + bw, y0 + bh], [x0, y0 + bh]]; sh.closed = true;
            m.property("ADBE Mask Shape").setValue(sh); m.name = "Box";
        }
        life(L, e); return L;
    };
    B.captions = function (c, e) { return SSTX.captions(c, e.words, e.opt); };
    B.audio = function (c, e) {
        var L = c.layers.add(importOnce(e.src)); L.name = e.id; L.startTime = e["in"];
        if (e.out < c.duration) L.outPoint = e.out;
        if (e.gain_db) L.property("ADBE Audio Group").property("ADBE Audio Levels").setValue([e.gain_db, e.gain_db]);
        return L;
    };
    function applyPreset(L, e) {
        var ph = e.preset_phase || "in";
        if (e.preset_kind === "text") SSP.applyText(L, e.preset, ph, e["in"]);
        else if (e.preset_kind === "fx") SSP.applyFx(L, e.preset);
        else if (e.preset_kind === "recipe") SSP.applyRecipe(L, e.preset, ph);
        else SSP.apply(L, e.preset, ph, e["in"]);
    }

    function affine(L, t) {   // 2D layer-to-comp transform at t, parents included
        var a = tr(L, "ADBE Anchor Point").valueAtTime(t, false), sc = tr(L, "ADBE Scale").valueAtTime(t, false), p = tr(L, "ADBE Position").valueAtTime(t, false);
        var rz = 0; try { rz = tr(L, "ADBE Rotate Z").valueAtTime(t, false) * Math.PI / 180; } catch (e) {}
        var cs = Math.cos(rz), sn = Math.sin(rz), m = [cs * sc[0] / 100, sn * sc[0] / 100, -sn * sc[1] / 100, cs * sc[1] / 100, 0, 0];
        m[4] = p[0] - (m[0] * a[0] + m[2] * a[1]); m[5] = p[1] - (m[1] * a[0] + m[3] * a[1]);
        if (!L.parent) return m;
        var P = affine(L.parent, t);
        return [P[0] * m[0] + P[2] * m[1], P[1] * m[0] + P[3] * m[1], P[0] * m[2] + P[2] * m[3], P[1] * m[2] + P[3] * m[3], P[0] * m[4] + P[2] * m[5] + P[4], P[1] * m[4] + P[3] * m[5] + P[5]];
    }
    function restTime(L) { return Math.min(L.inPoint + 1.5, (L.inPoint + L.outPoint) / 2); }   // entrances done, exit not begun
    function boxOf(L, t) {   // comp-space [x0, y0, x1, y1] of a layer's content at t, or null
        var r; try { r = L.sourceRectAtTime(t, false); } catch (e) { return null; }
        if (!r || r.width < 1 || r.height < 1) return null;
        var m = affine(L, t), xs = [], ys = [], cn = [[r.left, r.top], [r.left + r.width, r.top], [r.left, r.top + r.height], [r.left + r.width, r.top + r.height]];
        for (var k = 0; k < 4; k++) { xs.push(m[0] * cn[k][0] + m[2] * cn[k][1] + m[4]); ys.push(m[1] * cn[k][0] + m[3] * cn[k][1] + m[5]); }
        return [Math.min.apply(null, xs), Math.min.apply(null, ys), Math.max.apply(null, xs), Math.max.apply(null, ys)];
    }
    function unionBox(layers, t) {
        var b = null;
        for (var i = 0; i < layers.length; i++) {
            var L = layers[i];
            if (!L.enabled || L.nullLayer || L.adjustmentLayer || !(L instanceof TextLayer || L instanceof ShapeLayer)) continue;
            var x = boxOf(L, t); if (!x) continue;
            b = b ? [Math.min(b[0], x[0]), Math.min(b[1], x[1]), Math.max(b[2], x[2]), Math.max(b[3], x[3])] : x;
        }
        return b;
    }
    // Kit elements anchor in different ways (a label by its centre, a lower third by its left edge): measure what was
    // built and move it so the point `anchor` of its box sits on `at`, the same rule for every piece. Layers placed by
    // expression (boxes that hug their text, comp-space shapes at [0, 0]) follow the layers they measure.
    function align(fresh, e) {
        var t = restTime(fresh[0]), b = unionBox(fresh, t);
        if (!b) return null;
        var an = e.place.anchor || [0.5, 0.5], d = [e.place.at[0] - (b[0] + (b[2] - b[0]) * an[0]), e.place.at[1] - (b[1] + (b[3] - b[1]) * an[1])];
        if (Math.abs(d[0]) < 1 && Math.abs(d[1]) < 1) return [0, 0];
        for (var i = 0; i < fresh.length; i++) {
            var L = fresh[i], P = tr(L, "ADBE Position");
            if (L.parent || L.nullLayer || P.expressionEnabled && P.expression !== "") continue;
            if (P.dimensionsSeparated) continue;
            var v = P.value;
            if (L instanceof ShapeLayer && Math.abs(v[0]) < 0.01 && Math.abs(v[1]) < 0.01) continue;   // drawn in comp space by expression
            if (P.numKeys) { for (var k = 1; k <= P.numKeys; k++) { var kv = P.keyValue(k); kv[0] += d[0]; kv[1] += d[1]; P.setValueAtKey(k, kv); } }
            else { v[0] += d[0]; v[1] += d[1]; P.setValue(v); }
        }
        return d;
    }

    // ------------------------------------------------------------------ build: some elements, each back in its place
    function build(plan, ids) {
        var c = findComp(plan.comp.name); if (!c) throw new Error("film comp missing: run setup first");
        var R = registry(c), order = [], want = {}, i, done = [];
        for (i = 0; i < plan.elements.length; i++) order.push(plan.elements[i].id);
        for (i = 0; i < ids.length; i++) want[ids[i]] = true;
        for (i = 0; i < plan.elements.length; i++) {
            var e = plan.elements[i];
            if (!want[e.id]) continue;
            var before = {}, j;
            for (j = 1; j <= c.numLayers; j++) before[c.layer(j).id] = true;
            var made = null, fresh = [], main = null;
            try {
                made = B[e.type](c, e, R);
                for (j = 1; j <= c.numLayers; j++) if (!before[c.layer(j).id]) fresh.push(c.layer(j));   // top to bottom
                if (!fresh.length) throw new Error("the builder made no layer");
                main = (made && made.id !== undefined && made.containingComp === c) ? made : fresh[0];
                if (e.type === "element") for (j = 0; j < fresh.length; j++) if (fresh[j] instanceof TextLayer) { main = fresh[j]; break; }
                if (e.place) align(fresh, e);
                if (e.preset) applyPreset(main, e);
            } catch (err) {   // no half-built element left behind: an unregistered layer would be duplicated by the next build
                for (j = c.numLayers; j >= 1; j--) if (!before[c.layer(j).id]) try { c.layer(j).remove(); } catch (e4) {}
                throw new Error(e.id + " (" + e.type + (e.kind ? " " + e.kind : "") + "): " + err.toString() + (err.line ? " (line " + err.line + ")" : ""));
            }
            // back in its place: between the layers it sat between before (a rebuild), else right above the nearest earlier
            // element that is in the comp, else at the bottom
            var anchor = null, sl = R.slot[e.id], nb = sl && sl.below ? byId(c, sl.below) : null, na = sl && sl.above ? byId(c, sl.above) : null;
            if (sl && (nb || na || (!sl.below && !sl.above))) {
                if (nb) for (j = 0; j < fresh.length; j++) fresh[j].moveBefore(nb);
                else if (na) for (j = fresh.length - 1; j >= 0; j--) fresh[j].moveAfter(na);
                else for (j = fresh.length - 1; j >= 0; j--) fresh[j].moveToBeginning();
                anchor = "done";
            }
            for (j = i - 1; j >= 0 && !anchor; j--) {
                var prev = R.els[order[j]], top = null;
                if (!prev) continue;
                var pl = layersOf(c, prev);
                for (var q = 0; q < pl.length; q++) if (!top || pl[q].index < top.index) top = pl[q];
                anchor = top;
            }
            if (anchor !== "done") for (j = 0; j < fresh.length; j++) { if (anchor) fresh[j].moveBefore(anchor); else fresh[j].moveToEnd(); }
            delete R.slot[e.id];
            var lids = []; for (j = 0; j < fresh.length; j++) lids.push(fresh[j].id);
            R.els[e.id] = { h: e.hash, l: lids, m: main.id, t: e.type };
            done.push(e.id + " (" + fresh.length + " layer" + (fresh.length > 1 ? "s" : "") + ")");
            save(c, R);   // saved per element: a slice that fails half-way keeps what it built
        }
        return done;
    }

    // ------------------------------------------------------------------ finish: markers and the content-zone check
    function finish(plan) {
        var c = findComp(plan.comp.name), R = registry(c), mk = c.markerProperty, i, warn = [], Z = plan.comp.zone, holders = {};
        for (i = mk.numKeys; i >= 1; i--) {   // our markers from the last build go; the designer's stay
            for (var q = 0; q < R.mk.length; q++) if (Math.abs(mk.keyTime(i) - R.mk[q][0]) < 0.001 && mk.keyValue(i).comment === R.mk[q][1]) { mk.removeKey(i); break; }
        }
        for (i = 0; i < plan.markers.length; i++) mk.setValueAtTime(plan.markers[i][0], new MarkerValue(plan.markers[i][1]));
        R.mk = plan.markers; save(c, R);
        for (i = 0; i < plan.elements.length; i++) {
            var e = plan.elements[i], en = R.els[e.id];
            if (!en) { warn.push(e.id + ": not built"); continue; }
            var ls = layersOf(c, en);
            for (var j = 0; j < ls.length; j++) {
                var L = ls[j];
                if (L.source && /^PLACEHOLDER · /.test(L.source.name)) holders[L.source.name] = true;
                if (!(L instanceof TextLayer) || e.type === "transition" || !L.enabled) continue;
                var t = restTime(L);
                if (tr(L, "ADBE Opacity").valueAtTime(t, false) < 1) continue;
                var b = boxOf(L, t); if (!b) continue;
                var over = Math.max(Z[0] - b[0], Z[1] - b[1], b[2] - Z[2], b[3] - Z[3]);
                if (over > 2) {
                    var side = [];
                    if (Z[0] - b[0] > 2) side.push("left"); if (Z[1] - b[1] > 2) side.push("top"); if (b[2] - Z[2] > 2) side.push("right"); if (b[3] - Z[3] > 2) side.push("bottom");
                    warn.push(e.id + ": '" + L.name + "' leaves the content zone by " + Math.round(over) + " px (" + side.join(", ") + ") at " + t.toFixed(2) + " s");
                }
            }
        }
        var ph = []; for (var h in holders) if (holders.hasOwnProperty(h)) ph.push(h);
        return { warnings: warn, placeholders: ph };
    }
    return { setup: setup, build: build, finish: finish, registry: registry, enc: enc };
})();
