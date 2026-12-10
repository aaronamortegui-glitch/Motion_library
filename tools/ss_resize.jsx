// SS Resize — duplicates a comp into social sizes (9:16, 1:1, 4:5 or any w×h) and reframes it, keeping every keyframe.
// Nothing is re-keyed: the duplicate's top-level layers are parented to two rig nulls whose transform does the reframing.
//   · background layers (full-frame plates, solids, footage, adjustment layers) go on "SS resize · bg": cover-fit, centred
//   · everything else goes on "SS resize · content" and is fitted into the new comp's title-safe area (where it sits is
//     sampled over the whole comp at rest, so entrances from off-screen do not count; see Modes)
// Move or scale the rig nulls afterwards to adjust the framing by hand. Cameras and lights are left alone; layers inside
// precomps are not touched (a full-frame precomp is a background: it is cover-fitted as a whole).
//
// Modes: reflow (default) — layers that rest on or next to each other form a group; each group keeps its own size where
//        it fits (never above the source size) and gets its own "SS fit · <layer>" null that places it in the title-safe area
//        (a 16:9 title stays legible in 9:16); groups that would overlap are stacked in reading order; fit — the whole layout is scaled as one block into the title-safe area, and a
//        text that would still rest outside it gets its own fit null.
// Usage: #include "ss_presets.jsx" then #include "ss_resize.jsx" (boxed captions: also #include "ss_text.jsx")
//        SSRZ.resize(comp, ["9:16", "1:1", "4:5", "1200x628"], {})  ->  [{comp, name, w, h, scale, bg, content, texts, fixed}]
// Options: mode (reflow | fit), safe (title-safe insets as fractions [top, right, bottom, left]; default per size, see SAFE),
//          suffix (name part after the size)
var SSRZ = (function () {
    var PRESETS = { "9:16": [1080, 1920], "1:1": [1080, 1080], "4:5": [1080, 1350], "16:9": [1920, 1080], "4:3": [1440, 1080], "2:3": [1080, 1620] };
    // title-safe insets [top, right, bottom, left] as fractions of the frame. 9:16 keeps clear of the Reels / TikTok /
    // Shorts interface (caption and buttons at the bottom, account bar on top); the rest use the classic 10 % title safe.
    var SAFE = { "9:16": [0.12, 0.08, 0.20, 0.08], "4:5": [0.08, 0.08, 0.10, 0.08], "default": [0.10, 0.10, 0.10, 0.10] };
    var STEP = 0.25, BG_COVER = 0.85;

    function T(L) { return L.property("ADBE Transform Group"); }
    function v(L, p, t) { var q = T(L).property(p); return q ? q.valueAtTime(t, false) : null; }
    function parse(s) {
        s = String(s).replace(/\s/g, "").toLowerCase();
        if (PRESETS[s]) return { key: s, w: PRESETS[s][0], h: PRESETS[s][1] };
        var m = /^(\d+)[x×*](\d+)$/.exec(s);
        if (m) return { key: m[1] + "x" + m[2], w: parseInt(m[1], 10), h: parseInt(m[2], 10) };
        throw new Error("Unknown size " + s + ": use 9:16, 1:1, 4:5, 16:9, 4:3, 2:3 or WxH (e.g. 1200x628)");
    }
    // 2D affine of a layer at t (anchor, scale, Z rotation, position; parents included): [a, b, c, d, e, f]
    function mat(L, t) {
        var a = v(L, "ADBE Anchor Point", t), s = v(L, "ADBE Scale", t), p = v(L, "ADBE Position", t), r = (v(L, "ADBE Rotate Z", t) || 0) * Math.PI / 180;
        var sx = s[0] / 100, sy = s[1] / 100, cs = Math.cos(r), sn = Math.sin(r);
        var m = [cs * sx, sn * sx, -sn * sy, cs * sy, 0, 0];
        m[4] = p[0] - (m[0] * a[0] + m[2] * a[1]); m[5] = p[1] - (m[1] * a[0] + m[3] * a[1]);
        if (L.parent) { var P = mat(L.parent, t); m = [P[0] * m[0] + P[2] * m[1], P[1] * m[0] + P[3] * m[1], P[0] * m[2] + P[2] * m[3], P[1] * m[2] + P[3] * m[3],
                                                        P[0] * m[4] + P[2] * m[5] + P[4], P[1] * m[4] + P[3] * m[5] + P[5]]; }
        return m;
    }
    function box(L, t) {   // comp-space bounding box of the layer's content at t, or null
        var r;
        if (L.adjustmentLayer) return null;   // its source is the whole frame: it goes where the layers it serves go
        if (L.nullLayer || !L.enabled) return null;   // controllers and hidden layers take no room on screen
        try { r = L.sourceRectAtTime(t, false); } catch (e) { return null; }
        if (!r || r.width < 1 || r.height < 1) return null;
        var m = mat(L, t), xs = [], ys = [], cs = [[r.left, r.top], [r.left + r.width, r.top], [r.left, r.top + r.height], [r.left + r.width, r.top + r.height]];
        for (var i = 0; i < 4; i++) { xs.push(m[0] * cs[i][0] + m[2] * cs[i][1] + m[4]); ys.push(m[1] * cs[i][0] + m[3] * cs[i][1] + m[5]); }
        return [Math.min.apply(null, xs), Math.min.apply(null, ys), Math.max.apply(null, xs), Math.max.apply(null, ys)];
    }
    function clip(b, W, H) { var c = [Math.max(0, b[0]), Math.max(0, b[1]), Math.min(W, b[2]), Math.min(H, b[3])]; return c[2] > c[0] && c[3] > c[1] ? c : null; }
    function union(a, b) { return a ? [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])] : b.slice(); }
    function visible(L, t) {
        if (t < L.inPoint || t >= L.outPoint) return false;
        var op = v(L, "ADBE Opacity", t); return op === null || op >= 20;
    }
    function settle(L) {   // the text has come in: its last key before the exit (as check_layout judges it)
        var ks = SSP.animatedProps(L), s = L.inPoint;
        for (var q = 0; q < ks.length; q++) for (var k = 1; k <= ks[q].numKeys; k++) { var kt = ks[q].keyTime(k); if (kt < L.outPoint - 1) s = Math.max(s, kt); }
        return s;
    }
    function family(comp, L) {   // the layer and every layer parented under it
        var out = [L];
        for (var k = 1; k <= comp.numLayers; k++) if (comp.layer(k).parent && comp.layer(k).parent.index === L.index) out = out.concat(family(comp, comp.layer(k)));
        return out;
    }
    function restBox(comp, L) {   // where the layer and its children rest once they have come in (null if they never show)
        var fam = family(comp, L), t0 = 0, b = null, any = null, f, t, x;
        for (f = 0; f < fam.length; f++) t0 = Math.max(t0, settle(fam[f]));
        for (f = 0; f < fam.length; f++) for (t = Math.max(0, fam[f].inPoint); t < Math.min(comp.duration, fam[f].outPoint); t += STEP) {
            if (!visible(fam[f], t)) continue;
            x = box(fam[f], t); if (!x) continue;
            any = union(any, x); if (t >= t0) b = union(b, x);
        }
        return b || any;
    }
    // Layers built by expressions (kit elements: a box drawn round its text, a subtitle placed under its title) read other
    // layers by name and write comp-space geometry with toComp(), assuming they have no parent. They move as one group, and
    // once parented their toComp() results are taken back into the parent's space, so they keep hugging their text.
    function eachExpr(g, fn) {
        for (var k = 1; k <= g.numProperties; k++) {
            var q = g.property(k);
            if (q.propertyType === PropertyType.PROPERTY) { if (q.canSetExpression && q.expressionEnabled && q.expression) fn(q); }
            else eachExpr(q, fn);
        }
    }
    function refsOf(L) {
        var out = [];
        eachExpr(L, function (q) { var m, re = /layer\(\s*"([^"]+)"\s*\)/g; while ((m = re.exec(q.expression))) out.push(m[1]); });
        return out;
    }
    var TC_MARK = "// SS resize: toComp results in the parent's space\n";
    function retarget(L) {   // L.toComp(p[, t]) -> the same point in L's parent space (what an unparented layer reads as comp space)
        var n = 0;
        eachExpr(L, function (q) {
            var e = q.expression;
            if (e.indexOf("toComp(") < 0 || e.indexOf(TC_MARK) === 0) return;
            e = e.replace(/([A-Za-z_$][\w$]*(?:\([^()]*\))?)\.toComp\(/g, "__ssTc($1, ").replace(/(^|[^.\w$])toComp\(/g, "$1__ssTc(thisLayer, ");
            q.expression = TC_MARK + "function __ssTc(L, p, t) { var v = t === undefined ? L.toComp(p) : L.toComp(p, t); return thisLayer.hasParent ? thisLayer.parent.fromComp(v) : v; }\n" + e;
            n++;
        });
        return n;
    }
    function skip(L) { return L instanceof CameraLayer || L instanceof LightLayer || (!L.hasVideo && L.hasAudio); }
    function isBackground(L, W, H) {
        if (L.adjustmentLayer) {   // a masked adjustment layer is a piece of the design (a glass pane), not the whole frame
            var mk = L.property("ADBE Mask Parade"); return !mk || mk.numProperties === 0;
        }
        if (L instanceof TextLayer || L.nullLayer) return false;
        for (var t = L.inPoint; t < L.outPoint; t += Math.max(STEP, (L.outPoint - L.inPoint) / 8)) {
            var b = box(L, t), c = b && clip(b, W, H);
            if (c && (c[2] - c[0]) * (c[3] - c[1]) >= BG_COVER * W * H) return true;
        }
        return false;
    }
    function rig(c, name) {   // an identity parent first (no keyframe compensation), the reframing comes after
        var N = c.layers.addNull(); N.name = name; N.guideLayer = true; N.shy = true;
        T(N).property("ADBE Anchor Point").setValue([0, 0]); T(N).property("ADBE Position").setValue([0, 0]);
        return N;
    }
    function parentTo(L, N) { var lk = L.locked; L.locked = false; L.parent = N; L.locked = lk; }
    function uniqueName(base) {
        var n = base, k = 2, taken = {};
        for (var i = 1; i <= app.project.numItems; i++) taken[app.project.item(i).name] = 1;
        while (taken[n]) n = base + " " + (k++);
        return n;
    }

    function one(src, size, o) {
        var W = src.width, H = src.height, nw = size.w, nh = size.h;
        var ins = o.safe || SAFE[size.key] || SAFE["default"];
        var safe = [ins[3] * nw, ins[0] * nh, nw - ins[1] * nw, nh - ins[2] * nh];   // x0, y0, x1, y1
        var c = src.duplicate(); c.name = uniqueName(src.name + " · " + size.key.replace(":", "x") + (o.suffix ? " " + o.suffix : ""));
        // measure on the duplicate before anything moves: background or content, and where the content sits
        var tops = [], bgs = [], content = null;
        for (var i = 1; i <= c.numLayers; i++) {
            var L = c.layer(i);
            if (L.parent || skip(L)) continue;
            if (isBackground(L, W, H)) { bgs.push(L); continue; }
            tops.push(L);
        }
        for (var j = 0; j < tops.length; j++) collectBoxes(c, tops[j]);
        function collectBoxes(comp, L) {   // the layer and its children (parented layers move with it)
            for (var t = Math.max(0, L.inPoint); t < Math.min(comp.duration, L.outPoint); t += STEP) {
                if (!visible(L, t)) continue;
                var b = box(L, t), cb = b && clip(b, W, H); if (cb) content = union(content, cb);
            }
            for (var k = 1; k <= comp.numLayers; k++) if (comp.layer(k).parent && comp.layer(k).parent.index === L.index) collectBoxes(comp, comp.layer(k));
        }
        if (!content) content = [0, 0, W, H];
        var bw = content[2] - content[0], bh = content[3] - content[1], sw = safe[2] - safe[0], sh = safe[3] - safe[1];
        var s = Math.min(sw / bw, sh / bh, Math.max(nw / W, nh / H)), cover = Math.max(nw / W, nh / H);
        var cx = (content[0] + content[2]) / 2, cy = (content[1] + content[3]) / 2, tx = (safe[0] + safe[2]) / 2, ty = (safe[1] + safe[3]) / 2;
        var R = rig(c, "SS resize · content"), B = bgs.length ? rig(c, "SS resize · bg") : null;
        for (var g = 0; g < bgs.length; g++) parentTo(bgs[g], B);
        var mode = o.mode === "fit" ? "fit" : "reflow", fixed = [], fits = [], groups = [];
        if (mode === "reflow") {
            // every top-level layer (with its children) rests somewhere; layers that rest on or next to each other move as one group
            var items = [], loose = [], pad = 0.015 * Math.max(W, H);
            for (var q = 0; q < tops.length; q++) { var rb = restBox(c, tops[q]); if (rb) items.push({ Ls: [tops[q]], b: rb }); else loose.push(tops[q]); }
            var linkOf = function (L) {   // names this layer (or a child of it) reads, and its own name
                var fam = family(c, L), names = {}; for (var f = 0; f < fam.length; f++) { names[fam[f].name] = 1; var r = refsOf(fam[f]); for (var x = 0; x < r.length; x++) names[r[x]] = 1; }
                return names;
            };
            var linked = function (a, b) {   // one reads the other, or both read the same layer (an element's controller)
                for (var x = 0; x < a.Ls.length; x++) for (var y = 0; y < b.Ls.length; y++) {
                    var na = linkOf(a.Ls[x]), nb = linkOf(b.Ls[y]);
                    for (var k in na) if (na.hasOwnProperty(k) && nb[k]) return true;
                }
                return false;
            };
            for (var lz = loose.length - 1; lz >= 0; lz--) for (var li = 0; li < items.length; li++) if (linked(items[li], { Ls: [loose[lz]] })) { items[li].Ls.push(loose[lz]); loose.splice(lz, 1); break; }
            for (var lm = true; lm;) {
                lm = false;
                for (var j1 = 0; j1 < items.length && !lm; j1++) for (var j2 = j1 + 1; j2 < items.length && !lm; j2++) if (linked(items[j1], items[j2])) {
                    items[j1] = { Ls: items[j1].Ls.concat(items[j2].Ls), b: union(items[j1].b, items[j2].b) }; items.splice(j2, 1); lm = true;
                }
            }
            for (var merged = true; merged;) {
                merged = false;
                for (var i1 = 0; i1 < items.length && !merged; i1++) for (var i2 = i1 + 1; i2 < items.length && !merged; i2++) {
                    var A = items[i1].b, Bb = items[i2].b;
                    if (A[0] - pad < Bb[2] && Bb[0] - pad < A[2] && A[1] - pad < Bb[3] && Bb[1] - pad < A[3]) {
                        items[i1] = { Ls: items[i1].Ls.concat(items[i2].Ls), b: union(A, Bb) }; items.splice(i2, 1); merged = true;
                    }
                }
            }
            // each group keeps its own size where it fits (never above the source size); its place is mapped, then clamped into the safe area
            // places are mapped round the frame centre (a centred title stays centred), spread to fill the safe area
            var ex = 2 * Math.max(W / 2 - content[0], content[2] - W / 2), ey = 2 * Math.max(H / 2 - content[1], content[3] - H / 2);
            var kmax = Math.max(s, Math.min(1, Math.max(nw / W, nh / H))), ax = Math.min(1, sw / ex), ay = Math.min(sh / ey, Math.max(nw / W, nh / H, 1));
            var place = function (it) {
                var w = (it.b[2] - it.b[0]) * it.k, h = (it.b[3] - it.b[1]) * it.k;
                var x = tx + ((it.b[0] + it.b[2]) / 2 - W / 2) * ax, y = ty + ((it.b[1] + it.b[3]) / 2 - H / 2) * ay;
                x = Math.max(safe[0] + w / 2, Math.min(safe[2] - w / 2, x)); y = Math.max(safe[1] + h / 2, Math.min(safe[3] - h / 2, y));
                it.p = [x, y]; it.nb = [x - w / 2, y - h / 2, x + w / 2, y + h / 2];
            };
            for (var m1 = 0; m1 < items.length; m1++) { var ib = items[m1].b; items[m1].k = Math.min(kmax, sw / (ib[2] - ib[0]), sh / (ib[3] - ib[1])); place(items[m1]); }
            // groups that now overlap are stacked in reading order (top to bottom, then left to right) with a clear gap;
            // only when the stack is taller than the safe area does every group shrink (never below the uniform fit)
            var gap = 0.035 * nh, order = items.slice();
            order.sort(function (p, q) { var d = ((p.b[1] + p.b[3]) - (q.b[1] + q.b[3])) / 2; return Math.abs(d) > 8 ? d : p.b[0] - q.b[0]; });
            for (var pass = 0; pass < 12; pass++) {
                for (var u = 0; u < order.length; u++) {
                    for (var w2 = 0; w2 < u; w2++) {
                        var P1 = order[w2].nb, P2 = order[u].nb;
                        if (P1[0] < P2[2] + gap && P2[0] < P1[2] + gap && P2[1] < P1[3] + gap) {   // under (or on) an earlier group
                            var dy = P1[3] + gap - P2[1]; order[u].p[1] += dy; order[u].nb[1] += dy; order[u].nb[3] += dy;
                        }
                    }
                }
                var top = 1e9, bot = -1e9; for (var v = 0; v < order.length; v++) { top = Math.min(top, order[v].nb[1]); bot = Math.max(bot, order[v].nb[3]); }
                if (bot - top <= sh + 0.5) {   // it fits: bring an overflow back inside the safe area
                    var sh2 = (safe[1] + safe[3]) / 2 - (top + bot) / 2;   // the stack sits centred in the safe area (no empty half in 9:16)
                    for (var v2 = 0; v2 < order.length; v2++) { order[v2].p[1] += sh2; order[v2].nb[1] += sh2; order[v2].nb[3] += sh2; }
                    break;
                }
                var f2 = Math.max(0.5, sh / (bot - top));
                for (var v3 = 0; v3 < order.length; v3++) { order[v3].k = Math.max(s, order[v3].k * f2); place(order[v3]); }
            }
            for (var n1 = 0; n1 < items.length; n1++) {
                var label = items[n1].Ls[0].name + (items[n1].Ls.length > 1 ? " +" + (items[n1].Ls.length - 1) : "");
                var G = rig(c, "SS fit · " + label);
                parentTo(G, R); for (var n2 = 0; n2 < items[n1].Ls.length; n2++) parentTo(items[n1].Ls[n2], G);
                fits.push([G, [(items[n1].b[0] + items[n1].b[2]) / 2, (items[n1].b[1] + items[n1].b[3]) / 2], items[n1].p, items[n1].k]);
                groups.push(label + " x" + items[n1].k.toFixed(2));
            }
            if (loose.length) {   // layers that never show (nulls, controllers) follow the uniform fit
                var Pz = rig(c, "SS fit · other"); parentTo(Pz, R); for (var n3 = 0; n3 < loose.length; n3++) parentTo(loose[n3], Pz);
                fits.push([Pz, [cx, cy], [tx, ty], s]);
            }
        } else {
            for (var a = 0; a < tops.length; a++) parentTo(tops[a], R);
            // a text that would rest outside the title-safe area gets its own fit null between it and the content rig
            for (var x = 0; x < tops.length; x++) {
                if (!(tops[x] instanceof TextLayer)) continue;
                var tb = restBox(c, tops[x]); if (!tb) continue;
                var nb = [(tb[0] - cx) * s + tx, (tb[1] - cy) * s + ty, (tb[2] - cx) * s + tx, (tb[3] - cy) * s + ty];
                if (nb[0] >= safe[0] - 0.5 && nb[1] >= safe[1] - 0.5 && nb[2] <= safe[2] + 0.5 && nb[3] <= safe[3] + 0.5) continue;
                var f = Math.min(1, sw / (nb[2] - nb[0]), sh / (nb[3] - nb[1])), hw = (nb[2] - nb[0]) * f / 2, hh = (nb[3] - nb[1]) * f / 2;
                var gx = Math.max(safe[0] + hw, Math.min(safe[2] - hw, (nb[0] + nb[2]) / 2)), gy = Math.max(safe[1] + hh, Math.min(safe[3] - hh, (nb[1] + nb[3]) / 2));
                var F = rig(c, "SS fit · " + tops[x].name);
                parentTo(F, R); parentTo(tops[x], F);
                // in the rig's (source) space: scale f round the text's centre, landing where the clamp put it
                fits.push([F, [(tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2], [(gx - tx) / s + cx, (gy - ty) / s + cy], f]);
                fixed.push(tops[x].name);
            }
        }
        var rt = 0; for (var r1 = 0; r1 < tops.length; r1++) rt += retarget(tops[r1]); for (var r2 = 0; r2 < bgs.length; r2++) rt += retarget(bgs[r2]);
        c.width = nw; c.height = nh;
        if (mode === "fit") { T(R).property("ADBE Anchor Point").setValue([cx, cy]); T(R).property("ADBE Position").setValue([tx, ty]); T(R).property("ADBE Scale").setValue([s * 100, s * 100]); }
        else { T(R).property("ADBE Anchor Point").setValue([nw / 2, nh / 2]); T(R).property("ADBE Position").setValue([nw / 2, nh / 2]); }   // identity: scale it to adjust everything
        if (B) { T(B).property("ADBE Anchor Point").setValue([W / 2, H / 2]); T(B).property("ADBE Position").setValue([nw / 2, nh / 2]); T(B).property("ADBE Scale").setValue([cover * 100, cover * 100]); }
        for (var y = 0; y < fits.length; y++) { var tf = T(fits[y][0]); tf.property("ADBE Anchor Point").setValue(fits[y][1]); tf.property("ADBE Position").setValue(fits[y][2]); tf.property("ADBE Scale").setValue([fits[y][3] * 100, fits[y][3] * 100]); }
        for (var z = 0; z < fits.length; z++) fits[z][0].moveToBeginning();
        R.moveToBeginning(); if (B) B.moveToBeginning();
        c.comment = (c.comment ? c.comment + "\n" : "") + "SS resize: " + src.name + " " + W + "x" + H + " -> " + nw + "x" + nh + ", " + mode + ", content x" + s.toFixed(3) + ", bg cover x" + cover.toFixed(3);
        return { comp: c, name: c.name, w: nw, h: nh, mode: mode, scale: s, cover: cover, bg: bgs.length, content: tops.length, groups: groups, fixed: fixed, safe: safe };
    }

    // ---------------------------------------------------------------- boxed social cut
    // A finished film plays as a rounded "screen" (shadow, live comp) inside a branded 9:16 / 4:5 / 1:1 comp: karaoke
    // captions above it (lit word by word from word times), a chapter label below it (from marks or the film's comp
    // markers), a progress bar, inside the platform safe zones (9:16 keeps the top 14 % and bottom 20 % clear, other
    // sizes 6 %). Caption and info zones are reserved first, the screen fills what is left. One controller null
    // ("SC · boxed") holds BG, Text, Highlight, Radius. Options: words ([[start, end, "word"], ...] in film time), marks
    // ([[t, "LABEL"], ...]), colors [bg, text, highlight], fonts {title, text}, captionSize, safeTop, safeBottom, glow.
    function hex(h) { h = String(h).replace("#", ""); return [parseInt(h.substr(0, 2), 16) / 255, parseInt(h.substr(2, 2), 16) / 255, parseInt(h.substr(4, 2), 16) / 255]; }
    function bfont(list) {
        var bad = {}; try { var m = app.fonts.missingOrSubstitutedFonts; for (var j = 0; j < m.length; j++) bad[m[j].postScriptName] = 1; } catch (e) {}
        for (var i = 0; i < list.length; i++) { var ok = false; try { ok = app.fonts.getFontsByPostScriptName(list[i]).length > 0; } catch (e2) {} if (ok && !bad[list[i]]) return list[i]; }
        return "ArialMT";
    }
    function ctl(L, type, name, v) { var fx = L.property("ADBE Effect Parade").addProperty(type); fx.name = name; if (v !== undefined) fx.property(1).setValue(v); return fx; }
    function roundRect(w, h, r) {   // a rounded rectangle Shape in layer pixels (top-left 0,0)
        var k = r * 0.5523, s = new Shape();
        s.vertices = [[r, 0], [w - r, 0], [w, r], [w, h - r], [w - r, h], [r, h], [0, h - r], [0, r]];
        s.inTangents = [[-k, 0], [0, 0], [0, -k], [0, 0], [k, 0], [0, 0], [0, k], [0, 0]];
        s.outTangents = [[0, 0], [k, 0], [0, 0], [0, k], [0, 0], [-k, 0], [0, 0], [0, -k]];
        s.closed = true; return s;
    }
    function textLayer(c, str, fontPS, size, just) {
        var L = c.layers.addText(str), p = L.property("ADBE Text Properties").property("ADBE Text Document"), d = p.value;
        d.resetCharStyle(); d.font = fontPS; d.fontSize = size; d.applyFill = true; d.fillColor = [1, 1, 1]; d.applyStroke = false;
        d.justification = just || ParagraphJustification.CENTER_JUSTIFY; d.leading = Math.round(size * 1.18); p.setValue(d);
        return L;
    }
    function colorAnimator(L, name, colorExpr, amountExpr) {
        var A = L.property("ADBE Text Properties").property("ADBE Text Animators").addProperty("ADBE Text Animator"); A.name = name;
        A.property("ADBE Text Animator Properties").addProperty("ADBE Text Fill Color");
        A = L.property("ADBE Text Properties").property("ADBE Text Animators").property(name);
        A.property("ADBE Text Animator Properties").property("ADBE Text Fill Color").expression = colorExpr;
        if (amountExpr) {
            var sel = A.property("ADBE Text Selectors").addProperty("ADBE Text Expressible Selector");
            sel = A.property("ADBE Text Selectors").property(1);
            try { sel.property("ADBE Text Range Type2").setValue(3); } catch (e) {}   // based on words
            sel.property("ADBE Text Expressible Amount").expression = amountExpr;
        } else A.property("ADBE Text Selectors").addProperty("ADBE Text Selector");
    }
    function boxedOne(src, sz, o) {
        var W = sz.w, H = sz.h, tall = H / W > 1.3, fps = src.frameRate;
        var c = app.project.items.addComp(uniqueName(src.name + " \u00B7 " + sz.key + " boxed"), W, H, 1, src.duration, fps);
        c.parentFolder = src.parentFolder;
        var cols = o.colors || [], fo = o.fonts || {};
        var K = c.layers.addNull(); K.name = "SC \u00B7 boxed"; K.enabled = false; K.label = 11;
        ctl(K, "ADBE Color Control", "BG", hex(cols[0] || "#0A211F")); ctl(K, "ADBE Color Control", "Text", hex(cols[1] || "#F7F9F2"));
        ctl(K, "ADBE Color Control", "Highlight", hex(cols[2] || "#D8FF85"));
        var KN = 'thisComp.layer("SC \u00B7 boxed")';
        var top = H * (o.safeTop === undefined ? (tall ? 0.14 : 0.06) : o.safeTop), bot = H * (1 - (o.safeBottom === undefined ? (tall ? 0.20 : 0.06) : o.safeBottom));
        var side = W * 0.06, capSize = o.captionSize || Math.round(W * (tall ? 0.058 : 0.046)), lines = tall ? 2 : 1;
        var hasWords = o.words && o.words.length;
        var capZone = hasWords ? Math.round(capSize * 1.18 * lines + capSize * 0.7) : 0, infoZone = Math.round(capSize * 1.9);
        var aw = W - 2 * side, ah = bot - top - capZone - infoZone, s = Math.min(aw / src.width, ah / src.height);
        var sw = src.width * s, sh = src.height * s, cy = top + capZone + ah / 2, sx0 = W / 2 - sw / 2, sy0 = cy - sh / 2, sy1 = cy + sh / 2;
        var radius = o.radius || Math.round(Math.min(sw, sh) * 0.045);
        ctl(K, "ADBE Slider Control", "Radius", radius);
        var BG = c.layers.addSolid([1, 1, 1], "BG", W, H, 1, c.duration);
        BG.property("ADBE Effect Parade").addProperty("ADBE Fill").property("ADBE Fill-0002").expression = KN + '.effect("BG")("Color")';
        var layers = [BG];
        if (o.glow !== false) {   // a soft glow of the highlight colour behind the screen (a radial ramp in Add mode, never a blurred shape)
            var G = c.layers.addSolid([0, 0, 0], "Glow", W, H, 1, c.duration), rp = G.property("ADBE Effect Parade").addProperty("ADBE Ramp");
            rp = G.property("ADBE Effect Parade").property(1);
            rp.property(1).setValue([W / 2, cy]); rp.property(3).setValue([W / 2, cy + Math.max(sw, sh) * 0.9]); rp.property(5).setValue(2);
            rp.property(2).expression = KN + '.effect("Highlight")("Color")'; rp.property(4).setValue([0, 0, 0]);
            G.blendingMode = BlendingMode.ADD; G.property("ADBE Transform Group").property("ADBE Opacity").setValue(16);
            G.moveBefore(BG); layers.push(G);
        }
        // the screen: the film itself (live), cover-fitted, rounded, with a shadow
        var S = c.layers.add(src); S.name = "Screen \u00B7 " + src.name;
        S.property("ADBE Transform Group").property("ADBE Scale").setValue([s * 100, s * 100]); S.property("ADBE Transform Group").property("ADBE Position").setValue([W / 2, cy]);
        var m = S.property("ADBE Mask Parade").addProperty("ADBE Mask Atom");
        m.property("ADBE Mask Shape").expression = 'var r = ' + KN + '.effect("Radius")("Slider") / ' + s.toFixed(6) + ', w = ' + src.width + ', h = ' + src.height + ', k = r * 0.5523;\n' +
            'createPath([[r, 0], [w - r, 0], [w, r], [w, h - r], [w - r, h], [r, h], [0, h - r], [0, r]],\n' +
            '  [[-k, 0], [0, 0], [0, -k], [0, 0], [k, 0], [0, 0], [0, k], [0, 0]], [[0, 0], [k, 0], [0, 0], [0, k], [0, 0], [-k, 0], [0, 0], [0, -k]], true);';
        var ds = S.property("ADBE Effect Parade").addProperty("ADBE Drop Shadow");
        ds.property("ADBE Drop Shadow-0002").setValue(115); ds.property("ADBE Drop Shadow-0003").setValue(180);
        ds.property("ADBE Drop Shadow-0004").setValue(Math.round(18 / s)); ds.property("ADBE Drop Shadow-0005").setValue(Math.round(60 / s));
        layers.push(S);
        // karaoke captions above the screen: the shared caption builder (SSTX.captions, tools/ss_text.jsx), lit word by
        // word, two lines in tall frames before shrinking, growing upward from just above the screen
        var capFont = bfont([].concat(fo.title || [], ["InterTight-Bold", "Arial-BoldMT"])), nCap = 0;
        if (hasWords) {
            if (typeof SSTX === "undefined") throw new Error("boxed captions need tools/ss_text.jsx (#include it before ss_resize.jsx)");
            var ws = [];
            for (var i = 0; i < o.words.length; i++) { var w = o.words[i]; if (w && w.length >= 3) ws.push({ s: Number(w[0]), e: Number(w[1]), w: String(w[2]) }); }
            var made = SSTX.captions(c, ws, { style: "karaoke", size: capSize, font: capFont, position: [W / 2, sy0 - capSize * 0.45], width: aw,
                lines: lines, anchor: "bottom", punct: true, pause: 0.45, maxWords: 6, maxChars: 99, lead: 0.12, enter: true, layers: true,
                colorExpr: { text: KN + '.effect("Text")("Color")', accent: KN + '.effect("Highlight")("Color")' } });
            for (var mc = 0; mc < made.length; mc++) { made[mc].name = made[mc].name.replace(/^CAP · /, "Caption "); layers.push(made[mc]); }
            nCap = made.length;
        }
        // chapter label from marks (or the film's comp markers) under the screen, with a small bump on each change
        var marks = o.marks || [];
        if (!marks.length) for (var mi = 1; mi <= src.markerProperty.numKeys; mi++) marks.push([src.markerProperty.keyTime(mi), src.markerProperty.keyValue(mi).comment || ("Part " + mi)]);
        if (marks.length) {
            var mm = []; for (var q = 0; q < marks.length; q++) mm.push("[" + Number(marks[q][0]).toFixed(3) + ", " + '"' + String(marks[q][1]).toUpperCase().replace(/[\\"]/g, "") + '"' + "]");
            var CH = textLayer(c, String(marks[0][1]).toUpperCase(), bfont([].concat(fo.text || [], ["InterTight-SemiBold", "InterTight-Bold", "Arial-BoldMT"])), Math.max(32, Math.round(capSize * 0.5)), ParagraphJustification.LEFT_JUSTIFY);
            CH.name = "Chapter";
            var td = CH.property("ADBE Text Properties").property("ADBE Text Document"), d2 = td.value; d2.tracking = 90; td.setValue(d2);
            var MK = 'var m = [' + mm.join(", ") + '], k = 0; for (var i = 0; i < m.length; i++) if (time >= m[i][0]) k = i;\n';
            td.expression = MK + 'm[k][1];';
            colorAnimator(CH, "Base", KN + '.effect("Highlight")("Color")', null);
            var CT = CH.property("ADBE Transform Group");
            CT.property("ADBE Anchor Point").expression = 'var r = sourceRectAtTime(time, false); [r.left, r.top + r.height / 2];';
            CT.property("ADBE Position").setValue([sx0, sy1 + infoZone * 0.4]);
            CT.property("ADBE Scale").expression = MK + 'var d = time - m[k][0], b = d >= 0 && d < 0.3 ? 10 * Math.sin(d / 0.3 * Math.PI) : 0; [100 + b, 100 + b];';
            layers.push(CH);
        }
        // progress bar: a track and the played part, under the screen
        var B = c.layers.addShape(); B.name = "Progress";
        B.property("ADBE Transform Group").property("ADBE Anchor Point").setValue([0, 0]); B.property("ADBE Transform Group").property("ADBE Position").setValue([0, 0]);
        var bh = Math.max(4, Math.round(capSize * 0.12)), by = sy1 + infoZone * 0.82;
        var parts = [["track", 'var w = ' + sw.toFixed(1) + '; [w, ' + bh + '];', 'var w = ' + sw.toFixed(1) + '; [' + sx0.toFixed(1) + ' + w / 2, ' + by.toFixed(1) + '];', "Text", 25],
                     ["played", 'var w = ' + sw.toFixed(1) + ' * Math.min(time / thisComp.duration, 1); [w, ' + bh + '];', 'var w = ' + sw.toFixed(1) + ' * Math.min(time / thisComp.duration, 1); [' + sx0.toFixed(1) + ' + w / 2, ' + by.toFixed(1) + '];', "Highlight", 100]];
        for (var pi = 0; pi < parts.length; pi++) {
            var g = B.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group"); g.name = parts[pi][0];
            var rc = g.property("ADBE Vectors Group").addProperty("ADBE Vector Shape - Rect");
            rc.property("ADBE Vector Rect Size").expression = parts[pi][1]; rc.property("ADBE Vector Rect Position").expression = parts[pi][2]; rc.property("ADBE Vector Rect Roundness").setValue(bh);
            var fl = g.property("ADBE Vectors Group").addProperty("ADBE Vector Graphic - Fill");
            fl.property("ADBE Vector Fill Color").expression = KN + '.effect("' + parts[pi][3] + '")("Color")'; fl.property("ADBE Vector Fill Opacity").setValue(parts[pi][4]);
        }
        layers.push(B);
        BG.moveToEnd(); K.moveToBeginning();
        return { comp: c, name: c.name, w: W, h: H, screen: [Math.round(sw), Math.round(sh)], captions: nCap, chapters: marks.length, safe: [Math.round(top), Math.round(bot)] };
    }

    return {
        PRESETS: PRESETS, SAFE: SAFE,
        boxed: function (src, sizes, o) {
            o = o || {};
            if (!(src instanceof CompItem)) throw new Error("Not a comp");
            var list = sizes && sizes.length ? sizes : ["9:16", "4:5", "1:1"], out = [];
            for (var i = 0; i < list.length; i++) out.push(boxedOne(src, parse(list[i]), o));
            return out;
        },
        describeBoxed: function (r) {
            return r.name + " (" + r.w + "x" + r.h + ", boxed): screen " + r.screen[0] + "x" + r.screen[1] + ", " + r.captions + " caption phrase(s), " +
                r.chapters + " chapter mark(s), safe zone y " + r.safe[0] + "-" + r.safe[1];
        },
        resize: function (src, sizes, o) {
            o = o || {};
            if (!(src instanceof CompItem)) throw new Error("Not a comp");
            var list = sizes && sizes.length ? sizes : ["9:16", "1:1", "4:5"], out = [];
            for (var i = 0; i < list.length; i++) out.push(one(src, parse(list[i]), o));
            return out;
        },
        describe: function (r) {
            return r.name + " (" + r.w + "x" + r.h + ", " + r.mode + "): title safe [" + Math.round(r.safe[0]) + "," + Math.round(r.safe[1]) + " - " +
                Math.round(r.safe[2]) + "," + Math.round(r.safe[3]) + "], " + r.content + " layer(s) " +
                (r.mode === "reflow" ? "in " + r.groups.length + " group(s): " + r.groups.join(", ") : "scaled x" + r.scale.toFixed(2) + (r.fixed.length ? ", fitted text: " + r.fixed.join(", ") : "")) +
                "; " + r.bg + " background(s) cover-fitted x" + r.cover.toFixed(2);
        }
    };
})();
