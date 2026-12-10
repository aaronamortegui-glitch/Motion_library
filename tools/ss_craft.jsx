// SS Craft — multi-layer builds that need a rig rather than one layer: the infinite zoom chain and the tracked screen
// replacement. Behaviour studied from MotionMaxxing X (MIT, 2026-11-03, helpers/mmcraft-lib.jsx zoomChain and
// mm3d-lib.jsx screenReplace) and rebuilt on our own terms (docs/OPEN_SOURCE.md):
//   zoomChain: every portal is a guide layer INSIDE its scene comp, read live by expression (move or scale it there and the
//              whole chain follows), the last scene opens into the first so the chain loops, portals can be rounded and open
//              into the full frame as the camera passes through, and the camera never parks (creep between dives).
//   screenPin: a perspective corner pin on four tracked corner nulls (tools/screen_track.py), a live content comp, a native
//              occluder matte (key on the screen colour, or a person matte file), the glass reflection kept on top.
//
// Usage: #include "ss_presets.jsx"  then  #include "ss_craft.jsx"
//   SSCR.zoomChain(comp, {scenes: 4, labels: ["Idea", "Sketch", "Build", "Ship"], hold: 0.6, dive: 1.2, round: 0.5});
//   SSCR.screenPin(comp, footageLayer, "D:/.../track.json", {matte: "key", content: "My UI comp"});
var SSCR = (function () {
    var DEF = ["#0A211F", "#174A46", "#2E8B80", "#9FD9C4", "#D8FF85", "#F7F9F2"];
    var FONTS = ["InterTight-SemiBold", "InterTight-Bold", "Arial-BoldMT"];

    function rgb(hex) {
        var h = String(hex).replace("#", "");
        return [parseInt(h.substr(0, 2), 16) / 255, parseInt(h.substr(2, 2), 16) / 255, parseInt(h.substr(4, 2), 16) / 255];
    }
    function lum(hex) { var c = rgb(hex); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }
    function font(list) {
        var bad = {};
        try { var m = app.fonts.missingOrSubstitutedFonts; for (var j = 0; j < m.length; j++) bad[m[j].postScriptName] = true; } catch (e0) {}
        for (var i = 0; i < list.length; i++) {
            var ok = false;
            try { ok = app.fonts.getFontsByPostScriptName(list[i]).length > 0; } catch (e) { ok = true; }
            if (ok && !bad[list[i]]) return list[i];
        }
        return "ArialMT";
    }
    function q(s) { return '"' + String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"'; }
    function T(L, n) { return L.property("ADBE Transform Group").property(n); }
    function findComp(name) {
        for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name === name) return it; }
        return null;
    }
    function folder(name) {
        for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof FolderItem && it.name === name) return it; }
        return app.project.items.addFolder(name);
    }
    function uniqueComp(base) {
        if (!findComp(base)) return base;
        for (var n = 2; ; n++) if (!findComp(base + " " + n)) return base + " " + n;
    }
    function slider(L, name, v) { var p = L.property("ADBE Effect Parade").addProperty("ADBE Slider Control"); p.name = name; p.property(1).setValue(v); return p; }
    function checkbox(L, name, v) { var p = L.property("ADBE Effect Parade").addProperty("ADBE Checkbox Control"); p.name = name; p.property(1).setValue(v ? 1 : 0); return p; }
    function colorCtl(L, name, hex) { var p = L.property("ADBE Effect Parade").addProperty("ADBE Color Control"); p.name = name; p.property(1).setValue(rgb(hex)); return p; }
    function shapeLayer(comp, name) {
        var S = comp.layers.addShape(); S.name = name;
        T(S, "ADBE Anchor Point").setValue([0, 0]); T(S, "ADBE Position").setValue([0, 0]);
        return S;
    }
    function rectGroup(S, w, h, x, y, round, fill, stroke, sw) {
        var g = S.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group"), v = g.property("ADBE Vectors Group");
        var r = v.addProperty("ADBE Vector Shape - Rect");
        r.property("ADBE Vector Rect Size").setValue([w, h]); r.property("ADBE Vector Rect Position").setValue([x, y]);
        r.property("ADBE Vector Rect Roundness").setValue(round || 0);
        if (stroke) { var s = v.addProperty("ADBE Vector Graphic - Stroke"); s.property("ADBE Vector Stroke Color").setValue(rgb(stroke)); s.property("ADBE Vector Stroke Width").setValue(sw || 4); }
        if (fill) v.addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(rgb(fill));
        return g;
    }
    function addText(comp, str, size, col, x, y) {
        var L = comp.layers.addText(str), p = L.property("ADBE Text Properties").property("ADBE Text Document"), d = p.value;
        d.resetCharStyle(); d.font = font(FONTS); d.fontSize = size; d.applyFill = true; d.fillColor = rgb(col); d.applyStroke = false;
        d.tracking = -20; d.justification = ParagraphJustification.LEFT_JUSTIFY; p.setValue(d);
        var r = L.sourceRectAtTime(0, false);
        T(L, "ADBE Position").setValue([x - r.left - r.width / 2, y - r.top - r.height / 2]);
        return L;
    }
    // a key with an explicit speed on both sides (units per second) and token influences: continuous velocity across segments
    function keyAt(p, t, v, sIn, sOut, infIn, infOut) {
        var k = p.addKey(t); p.setValueAtKey(k, v);
        p.setInterpolationTypeAtKey(k, KeyframeInterpolationType.BEZIER, KeyframeInterpolationType.BEZIER);
        p.setTemporalEaseAtKey(k, [new KeyframeEase(sIn, infIn)], [new KeyframeEase(sOut, infOut)]);
        return k;
    }

    // ------------------------------------------------------------------------------------------------ infinite zoom chain
    // Scenes are comps the size of the chain comp. Each one holds a guide layer "PORTAL" (a frame-sized rectangle scaled
    // down: its position is where the next scene appears, its scale how big). The chain comp holds four copies of every
    // scene (depth 0 fills the frame, depth 1 sits in its portal, depth 2 and 3 in the portals' portals), each visible only when
    // the camera's Depth puts that scene at that depth; Depth k + f zooms about the fixed point of portal k, so at f = 1
    // the portal fills the frame exactly and the swap to the next depth is invisible. Depth wraps at the number of scenes:
    // the last portal shows the first scene and the loop closes.
    // o: scenes (number of placeholder scenes, default 4) or comps (names of existing scene comps, in order), labels,
    //    colors (list), portals ([[x, y, scale %] per scene], default alternating), round (0..1, portal corner roundness;
    //    the corners square off as the portal fills the frame), hold (s on each scene, the camera creeps), dive (s per zoom),
    //    creep (depth gained during a hold, default 0.06), ease (token for the dive, default Cruise), name, t (start, s).
    function zoomChain(comp, o) {
        o = o || {};
        var W = comp.width, H = comp.height, fps = 1 / comp.frameDuration, cols = o.colors && o.colors.length ? o.colors : DEF;
        var scenes = [], i, n;
        var base = o.name || "ZOOM";
        var hold = Math.max(0, o.hold === undefined ? 0.6 : o.hold), dive = Math.max(0.1, o.dive === undefined ? 1.2 : o.dive);
        var creep = hold > 0 ? (o.creep === undefined ? 0.06 : o.creep) : 0;   // no hold: no creep key (it would replace the scene's key)
        var nWant = o.comps && o.comps.length ? o.comps.length : Math.max(2, o.scenes || 4);
        var t0 = o.t || 0, loopDur = nWant * (hold + dive);
        if (comp.duration < t0 + loopDur - 0.0001) comp.duration = t0 + loopDur;   // before the scenes are made, so they are as long
        var fold = folder(base + " · scenes");
        if (o.comps && o.comps.length) {
            for (i = 0; i < o.comps.length; i++) {
                var sc = findComp(o.comps[i]); if (!sc) throw new Error("zoomChain: no comp named " + o.comps[i]);
                if (sc.width !== W || sc.height !== H) throw new Error("zoomChain: scene " + sc.name + " is " + sc.width + "x" + sc.height + ", the chain is " + W + "x" + H + " (scenes must match it)");
                stretch(sc, comp.duration);
                scenes.push(sc);
            }
        } else {
            n = nWant;
            for (i = 0; i < n; i++) scenes.push(placeholderScene(base, i, n, W, H, fps, comp.duration, cols, o, fold));
        }
        n = scenes.length;
        if (n < 2) throw new Error("zoomChain: at least 2 scenes");
        for (i = 0; i < n; i++) ensurePortal(scenes[i], i, o);

        // the camera: one null, Depth keyed (a dive per scene, a slow creep between dives), Roundness for the portals
        var cam = comp.layers.addNull(comp.duration); cam.name = uniqueLayer(comp, base + " · Camera"); cam.enabled = false; cam.label = 11;
        slider(cam, "Depth", 0);
        slider(cam, "Roundness", Math.round((o.round === undefined ? 0.35 : o.round) * 100));
        checkbox(cam, "Loop", o.loop !== false);
        var D = cam.property("ADBE Effect Parade").property("Depth").property(1);
        var tok = SSM.ease(o.ease || "Cruise"), crawl = hold > 0 ? creep / hold : 0;
        var infOut = Math.max(0.1, Math.min(100, (tok.out && tok.out.influence) || 60)), infIn = Math.max(0.1, Math.min(100, (tok["in"] && tok["in"].influence) || 60));
        for (i = 0; i <= n; i++) {
            var ts = t0 + i * (hold + dive);
            keyAt(D, ts, i, crawl, crawl, 33, 33);
            if (i < n) keyAt(D, ts + hold, i + creep, crawl, crawl, 33, infOut);
        }
        for (i = 1; i <= D.numKeys; i++) {   // dive ends: arrive at the creep speed, with the token's landing influence
            if (Math.abs(D.keyValue(i) - Math.round(D.keyValue(i))) < 1e-6 && i > 1)
                D.setTemporalEaseAtKey(i, [new KeyframeEase(crawl, infIn)], D.keyOutTemporalEase(i));
        }
        if (o.loop !== false) {   // keep zooming past the last key: the next loop is the same keys shifted by n
            D.expression = "var L = value, k = thisProperty, t1 = k.key(k.numKeys).time, t0 = k.key(1).time, P = t1 - t0;\n" +
                "if (effect(\"Loop\")(\"Checkbox\") == 1 && time > t1) { var c = Math.floor((time - t0) / P); L = k.valueAtTime(time - c * P) + c * " + n + "; }\nL";
        }

        // four copies of every scene, deepest on top
        var names = [];
        for (i = 0; i < n; i++) names.push(q(scenes[i].name));
        var CAM = "thisComp.layer(" + q(cam.name) + ")";
        var HEAD = "var S = [" + names.join(", ") + "], N = S.length, cx = " + (W / 2) + ", cy = " + (H / 2) + ";\n" +
            // which scene fills the frame is decided once per frame (motion-blur subframes inside one frame keep it), the
            // zoom itself stays continuous: f may pass 1 slightly inside the shutter, the maths holds
            "var Dp = " + CAM + ".effect(\"Depth\")(\"Slider\"), Lr = Dp, Lq = Dp.valueAtTime(Math.floor(time / thisComp.frameDuration + 1e-4) * thisComp.frameDuration);\n" +
            "var kq = Math.floor(Lq + 1e-6), L = Lr - kq + (((kq % N) + N) % N), k = ((kq % N) + N) % N, f = L - k;\n" +
            "function P(i) { var Ly = comp(S[i]).layer(\"PORTAL\"); return [Ly.transform.position[0], Ly.transform.position[1], Math.max(0.01, Math.min(0.95, Ly.transform.scale[0] / 100))]; }\n";
        var made = [];
        for (var d = 0; d <= 3; d++) {   // each add lands on top: depth 0 first, so deeper scenes cover their portals
            for (i = 0; i < n; i++) {
                var L = comp.layers.add(scenes[i]);
                L.name = base + " · depth " + d + " · " + scenes[i].name;
                L.collapseTransformation = true; L.motionBlur = true;
                L.startTime = 0; L.inPoint = t0; L.outPoint = comp.duration;
                var J = "var j = " + i + ", Dd = " + d + ";\n";
                var MAP = "var x = cx, y = cy, R = 1;\nfor (var m = Dd - 1; m >= 0; m--) { var p = P((k + m) % N); x = p[0] + p[2] * (x - cx); y = p[1] + p[2] * (y - cy); R *= p[2]; }\n" +
                    "var pk = P(k), Xx = (pk[0] - pk[2] * cx) / (1 - pk[2]), Xy = (pk[1] - pk[2] * cy) / (1 - pk[2]), s = Math.pow(1 / pk[2], f);\n";
                T(L, "ADBE Position").expression = HEAD + J + MAP + "[Xx + s * (x - Xx), Xy + s * (y - Xy)]";
                T(L, "ADBE Scale").expression = HEAD + J + MAP + "[s * R * 100, s * R * 100]";
                T(L, "ADBE Opacity").expression = HEAD + J + "((((j - k - Dd) % N) + N) % N == 0) ? 100 : 0";
                if (d > 0) {   // the portal's shape: rounded at depth 1 and 2, squaring off into the full frame as depth 1 arrives
                    var mk = L.property("ADBE Mask Parade").addProperty("ADBE Mask Atom"); mk.name = "Portal";
                    mk.property("ADBE Mask Shape").expression = HEAD + J +
                        "var rr = " + CAM + ".effect(\"Roundness\")(\"Slider\") / 100 * Math.min(" + W + ", " + H + ") / 2 * (Dd == 1 ? Math.pow(Math.max(0, 1 - f), 2) : 1);\n" +
                        "var w = " + W + ", h = " + H + ", r = Math.max(0, Math.min(rr, Math.min(w, h) / 2)), c = r * 0.5523;\n" +
                        "if (r < 0.5) createPath([[0, 0], [w, 0], [w, h], [0, h]], [], [], true); else\n" +
                        "createPath([[r, 0], [w - r, 0], [w, r], [w, h - r], [w - r, h], [r, h], [0, h - r], [0, r]],\n" +
                        " [[-c, 0], [0, 0], [0, -c], [0, 0], [c, 0], [0, 0], [0, c], [0, 0]],\n" +
                        " [[0, 0], [c, 0], [0, 0], [0, c], [0, 0], [-c, 0], [0, 0], [0, -c]], true)";
                }
                L.comment = "Motion DNA zoom chain: " + base + " (depth " + d + ")";
                made.push(L);
            }
        }
        cam.moveToBeginning();
        comp.motionBlur = true;
        return { camera: cam, layers: made, scenes: scenes, loop: loopDur };
    }
    function uniqueLayer(comp, base) {
        var used = function (nm) { for (var i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name === nm) return true; return false; };
        if (!used(base)) return base;
        for (var n = 2; ; n++) if (!used(base + " " + n)) return base + " " + n;
    }
    function defaultPortal(i, W, H) {   // alternate the dive path so it never reads as one straight push
        var spots = [[0.66, 0.56], [0.36, 0.44], [0.6, 0.38], [0.4, 0.6], [0.64, 0.46], [0.34, 0.52]];
        var sp = spots[i % spots.length];
        return [Math.round(W * sp[0]), Math.round(H * sp[1]), 30];
    }
    // the guide layer read by the chain: a frame-sized rectangle (guide layers never render in the parent)
    function stretch(sc, dur) {   // a scene comp shorter than the chain: lengthen it and the layers that ran to its end
        if (sc.duration >= dur - 0.0001) return;
        var old = sc.duration; sc.duration = dur;
        for (var k = 1; k <= sc.numLayers; k++) { var L = sc.layer(k); if (L.outPoint >= old - sc.frameDuration / 2) try { L.outPoint = dur; } catch (e) {} }
    }
    function ensurePortal(sc, i, o) {
        var L = null;
        try { L = sc.layer("PORTAL"); } catch (e) {}
        if (L) return L;
        var W = sc.width, H = sc.height, pp = (o.portals && o.portals[i]) || defaultPortal(i, W, H);
        L = sc.layers.addShape(); L.name = "PORTAL"; L.guideLayer = true; L.label = 2;
        T(L, "ADBE Anchor Point").setValue([0, 0]);
        rectGroup(L, W, H, 0, 0, 0, null, "#FF3DA5", 6);
        T(L, "ADBE Position").setValue([pp[0], pp[1]]); T(L, "ADBE Scale").setValue([pp[2], pp[2]]);
        L.comment = "Where the next scene of the zoom chain appears: move and scale this guide (keep the scale uniform).";
        L.moveToBeginning();
        return L;
    }
    // a placeholder scene: a background in the palette, a label, a frame drawn around the portal (part of the scene, so
    // the next scene reads as a window in it), and the PORTAL guide; replace its content, keep PORTAL
    function placeholderScene(base, i, n, W, H, fps, dur, cols, o, fold) {
        var nm = uniqueComp(base + " · Scene " + (i + 1) + (o.labels && o.labels[i] ? " · " + o.labels[i] : ""));
        var c = app.project.items.addComp(nm, W, H, 1, Math.max(dur, 10), fps); c.parentFolder = fold;
        var bg = cols[i % cols.length], ink = lum(bg) > 0.5 ? cols[0] : "#F7F9F2", acc = cols[(i + 2) % cols.length];
        if (lum(acc) > 0.5 === lum(bg) > 0.5) acc = lum(bg) > 0.5 ? cols[0] : "#D8FF85";
        var S = c.layers.addSolid(rgb(bg), "PLACEHOLDER · scene " + (i + 1) + " background", W, H, 1);
        var pp = (o.portals && o.portals[i]) || defaultPortal(i, W, H), pw = W * pp[2] / 100, ph = H * pp[2] / 100;
        // a soft shadow and a frame around the portal: the window the camera dives through
        var fr = shapeLayer(c, "Portal frame");
        rectGroup(fr, pw + 28, ph + 28, pp[0] + 10, pp[1] + 14, 22, null, null).property("ADBE Vectors Group").addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue([0, 0, 0]);
        fr.property("ADBE Root Vectors Group").property(1).property("ADBE Vector Transform Group").property("ADBE Vector Group Opacity").setValue(22);
        rectGroup(fr, pw + 20, ph + 20, pp[0], pp[1], 18, acc, null);
        var label = (o.labels && o.labels[i]) || ("Scene " + (i + 1));
        var tx = addText(c, label, Math.round(H * 0.11), ink, 0, 0);
        var r = tx.sourceRectAtTime(0, false);   // the label sits on the side away from the portal
        var lx = pp[0] > W / 2 ? W * 0.07 : W * 0.93 - r.width, ly = pp[1] > H / 2 ? H * 0.2 : H * 0.8;
        T(tx, "ADBE Position").setValue([lx - r.left, ly - r.top - r.height / 2]);
        tx.name = "Label";
        var sub = addText(c, (i + 1) + " / " + n, Math.round(H * 0.035), ink, 0, 0); sub.name = "Counter";
        var r2 = sub.sourceRectAtTime(0, false);
        T(sub, "ADBE Position").setValue([lx - r2.left, ly + r.height * 0.75 - r2.top]);
        T(sub, "ADBE Opacity").setValue(70);
        c.comment = "Motion DNA zoom chain scene: replace the placeholder content, keep the PORTAL guide (move or scale it to move the window).";
        return c;
    }

    // ------------------------------------------------------------------------------------------------ screen replacement
    // trackPath: JSON from tools/screen_track.py: {fps, size, frames, corners: [[UL, UR, LL, LR] per frame], key: [r, g, b] 0..1
    //            (the screen colour, when it was keyed), start (s, where frame 0 of the clip sits in its footage; default 0)}.
    // o: content (name of a comp to show on the screen; default a "PLACEHOLDER · screen" comp at the screen's aspect),
    //    matte "key" (occluders = whatever is not the screen colour inside the quad) | "none" | a file path (a person matte
    //    video or PNG with alpha: what it covers stays in front), clipBlack / clipWhite (Keylight, 35 / 90), tolerance
    //    (the hue key used when Keylight is missing, %), bleed (px the pin grows under the
    //    bezel), reflection (0-100, the plate's highlights kept over the content), name.
    function screenPin(comp, foot, trackPath, o) {
        o = o || {};
        var f = new File(trackPath); if (!f.exists) throw new Error("screenPin: no track file " + trackPath);
        f.encoding = "UTF-8"; f.open("r"); var TR = eval("(" + f.read() + ")"); f.close();
        var base = o.name || "SCREEN", fpsT = TR.fps || (1 / comp.frameDuration), C = TR.corners;
        var sx = 1, sy = 1;
        var t0 = foot.startTime + (TR.start || 0);
        // the controller: Bleed, Reflection, Feather, and the four corner nulls (keyed per frame, editable, offsettable)
        var ctl = comp.layers.addNull(comp.duration); ctl.name = uniqueLayer(comp, base + " · Pin"); ctl.enabled = false; ctl.label = 11;
        slider(ctl, "Bleed", o.bleed === undefined ? 6 : o.bleed);   // wide enough for the screen colour a compressed clip smears past the edge: the key decides that band
        slider(ctl, "Reflection", o.reflection === undefined ? 30 : o.reflection);
        slider(ctl, "Feather", o.feather === undefined ? 1 : o.feather);
        slider(ctl, "Brightness", o.brightness === undefined ? 100 : o.brightness);
        var cn = ["UL", "UR", "LL", "LR"], nulls = [];
        for (var c = 0; c < 4; c++) {
            var N = comp.layers.addNull(comp.duration); N.name = ctl.name + " · " + cn[c]; N.label = 11; N.enabled = false;
            var times = [], vals = [];
            N.parent = foot;   // the track is in footage pixels = the plate layer's own space: scaled or moved plates stay right
            for (var k = 0; k < C.length; k++) { times.push(t0 + k / fpsT); vals.push([C[k][c][0], C[k][c][1]]); }
            T(N, "ADBE Position").setValuesAtTimes(times, vals);
            for (var kk = 1; kk <= T(N, "ADBE Position").numKeys; kk++) T(N, "ADBE Position").setInterpolationTypeAtKey(kk, KeyframeInterpolationType.LINEAR);
            nulls.push(N);
        }
        // every edge pushed out by Bleed, at right angles (mitred corners), so the content covers the screen's soft border
        // all round: grown from the centre along the diagonals, the middle of a long edge moved only ~60 % of Bleed and a
        // one-pixel line of the old screen showed along it (2026-12-10)
        var CORN = "var P = " + q(ctl.name) + ", n = [\"UL\", \"UR\", \"LL\", \"LR\"], c = [];\n" +
            "for (var i = 0; i < 4; i++) c.push(thisComp.layer(P + \" · \" + n[i]).toComp([0, 0, 0]));\n" +
            "var mx = (c[0][0] + c[1][0] + c[2][0] + c[3][0]) / 4, my = (c[0][1] + c[1][1] + c[2][1] + c[3][1]) / 4, b = thisComp.layer(P).effect(\"Bleed\")(\"Slider\");\n" +
            "var NB = [[2, 1], [0, 3], [3, 0], [1, 2]];   // each corner's neighbours round the quad UL-UR-LR-LL\n" +
            "function nrm(a, e) { var x = e[1] - a[1], y = a[0] - e[0], l = Math.max(1e-6, Math.sqrt(x * x + y * y)); x /= l; y /= l;\n" +
            " if (x * ((a[0] + e[0]) / 2 - mx) + y * ((a[1] + e[1]) / 2 - my) < 0) { x = -x; y = -y; } return [x, y]; }\n" +
            "function g(i) { var v = c[i], n1 = nrm(c[NB[i][0]], v), n2 = nrm(v, c[NB[i][1]]), d = Math.max(0.2, 1 + n1[0] * n2[0] + n1[1] * n2[1]);\n" +
            " return [v[0] + b * (n1[0] + n2[0]) / d, v[1] + b * (n1[1] + n2[1]) / d]; }\n";
        // the content: a live comp (placeholder by default) the size of the screen's aspect
        var w0 = dist(C[0][0], C[0][1]) * sx, h0 = dist(C[0][0], C[0][2]) * sy;
        var cw = 1600, ch = Math.round(1600 * Math.max(0.2, h0 / Math.max(1, w0)));
        var content = o.content ? findComp(o.content) : null;
        if (o.content && !content) throw new Error("screenPin: no comp named " + o.content);
        if (!content) content = screenPlaceholder(cw, ch, comp, o);
        var S = comp.layers.add(content); S.name = base + " · content"; S.motionBlur = true;
        T(S, "ADBE Anchor Point").setValue([0, 0]); T(S, "ADBE Position").setValue([0, 0]); S.moveBefore(foot);
        var cp = S.property("ADBE Effect Parade").addProperty("ADBE Corner Pin");
        var idx = [1, 2, 3, 4];
        for (c = 0; c < 4; c++) cp.property(idx[c]).expression = CORN + "g(" + c + ")";
        var lv = S.property("ADBE Effect Parade").addProperty("ADBE Brightness & Contrast 2");
        lv.property(1).expression = "thisComp.layer(" + q(ctl.name) + ").effect(\"Brightness\")(\"Slider\") - 100";
        S.inPoint = Math.max(0, t0); S.outPoint = Math.min(comp.duration, t0 + C.length / fpsT);
        var out = { controller: ctl, content: S, corners: nulls };
        // occluders. With the key: the plate itself, keyed and despilled, laid OVER the content and the glass, so what is
        // not the screen (a hand, a head) stays in front and its soft, motion-blurred edges blend with the new content (as an
        // inverted matte they showed the old screen's green between the fingers, 2026-12-10). With a matte file: a matte
        // layer the content and the glass read as an inverted alpha matte (AE 2023+: one matte serves several layers).
        var QUAD = CORN + "var a = [g(0), g(1), g(3), g(2)], o2 = [];\nfor (var i = 0; i < 4; i++) o2.push(fromComp(a[i]));\ncreatePath(o2, [], [], true)";
        var mode = o.matte || (TR.key ? "key" : "none"), M = null;
        if (mode === "key" && !TR.key) throw new Error("screenPin: matte \"key\" needs a keyed track (screen_track.py found no flat screen colour); use matte \"none\" or a matte file");
        if (mode === "key") {
            M = comp.layers.add(foot.source); M.name = base + " · in front"; M.startTime = foot.startTime; copyTransform(foot, M);
            // the screen colour goes transparent with Keylight (bundled with AE): a pixel where a motion-blurred finger mixes
            // with the screen becomes partly transparent and loses the screen's colour, so the edge blends with the new
            // content (a hue key left those mixes opaque: a yellow-green rim round the fingers, 2026-12-10). Clip Black 35
            // drops the glass's faint streak (the glass layer redraws it); the screen's shading keys out with it.
            var fxp = M.property("ADBE Effect Parade"), kl = null;
            try { kl = fxp.addProperty("Keylight 906"); } catch (eK) { kl = null; }
            if (kl) {
                kl.property("Keylight 906-0004").setValue(TR.key);   // Screen Colour
                kl.property("Keylight 906-0012").setValue(o.clipBlack === undefined ? 35 : o.clipBlack);
                kl.property("Keylight 906-0013").setValue(o.clipWhite === undefined ? 90 : o.clipWhite);
            } else {   // no Keylight: a hue key (tolerance and softness in %), a 1 px choke and a spill suppressor
                var kc = fxp.addProperty("ADBE Linear Color Key2");
                kc.property("ADBE Linear Color Key2-0003").setValue(TR.key);
                kc.property("ADBE Linear Color Key2-0004").setValue(2);   // match colors: hue
                kc.property("ADBE Linear Color Key2-0005").setValue(o.tolerance === undefined ? 12 : o.tolerance);
                kc.property("ADBE Linear Color Key2-0006").setValue(o.softness === undefined ? 6 : o.softness);
                M.property("ADBE Effect Parade").addProperty("ADBE Simple Choker").property("ADBE Simple Choker-0002").setValue(1);
                var sp = M.property("ADBE Effect Parade").addProperty("ADBE Spill Suppressor");
                sp.property("ADBE Spill Suppressor-0001").setValue(TR.key); sp.property("ADBE Spill Suppressor-0003").setValue(100);
            }
            M.property("ADBE Mask Parade").addProperty("ADBE Mask Atom");   // only inside the screen (refetched: refs die on rename)
            var mk = M.property("ADBE Mask Parade").property(1); mk.name = "Screen quad"; mk = M.property("ADBE Mask Parade").property(1);
            // QUAD already grows by Bleed; 2 px more (in the plate's own pixels): inside that band the key decides, so a hand
            // crossing the edge has no seam and the bezel stays the plate's
            mk.property("ADBE Mask Shape").expression = QUAD;
            mk.property("ADBE Mask Offset").expression = "var s = Math.abs(transform.scale[0]) / 100; 2 / Math.max(0.01, s)";
            // outside the quad it stays transparent: the plate below shows the same pixels
        } else if (mode !== "none") {
            var mf = new File(mode); if (!mf.exists) throw new Error("screenPin: no matte file " + mode);
            var mi = app.project.importFile(new ImportOptions(mf));
            M = comp.layers.add(mi); M.name = base + " · occluders"; M.startTime = foot.startTime; copyTransform(foot, M);
        }
        // the glass: the plate's own highlights over the content (Screen blend; levels keep only the bright parts)
        var G = comp.layers.add(foot.source); G.name = base + " · glass"; G.startTime = foot.startTime; copyTransform(foot, G);
        G.property("ADBE Effect Parade").addProperty("ADBE Tint");   // grey: the glass reflects light, not the screen's colour
        // input black just above the screen's own brightness, so only what is brighter than the screen (the reflection) stays
        var lum = TR.key ? 0.2126 * TR.key[0] + 0.7152 * TR.key[1] + 0.0722 * TR.key[2] : 0.5;
        var lev = G.property("ADBE Effect Parade").addProperty("ADBE Easy Levels2");
        lev.property("ADBE Easy Levels2-0003").setValue(Math.min(0.92, lum + 0.05));   // input black
        G.blendingMode = BlendingMode.SCREEN;
        T(G, "ADBE Opacity").expression = "thisComp.layer(" + q(ctl.name) + ").effect(\"Reflection\")(\"Slider\")";
        G.property("ADBE Mask Parade").addProperty("ADBE Mask Atom");
        var gm = G.property("ADBE Mask Parade").property(1); gm.name = "Screen quad"; gm = G.property("ADBE Mask Parade").property(1);
        gm.property("ADBE Mask Shape").expression = QUAD;
        gm.property("ADBE Mask Feather").expression = "var v = thisComp.layer(" + q(ctl.name) + ").effect(\"Feather\")(\"Slider\"); [v, v]";
        G.inPoint = S.inPoint; G.outPoint = S.outPoint;
        // stack, top to bottom: controller, corner nulls, [keyed plate in front], glass, content, [matte file], plate
        if (M) { M.moveBefore(foot); M.inPoint = S.inPoint; M.outPoint = S.outPoint; }
        S.moveBefore(M || foot); G.moveBefore(S);
        if (M && mode === "key") { M.moveBefore(G); out.front = M; }
        else if (M) { setMatte(S, M, TrackMatteType.ALPHA_INVERTED, true); setMatte(G, M, TrackMatteType.ALPHA_INVERTED, false); out.matte = M; }
        out.glass = G;
        for (c = 3; c >= 0; c--) nulls[c].moveToBeginning();
        ctl.moveToBeginning();
        S.comment = "Motion DNA screen replacement: content corner-pinned to " + ctl.name + " · UL/UR/LL/LR (tracked, editable)";
        return out;
    }
    function dist(a, b) { var dx = a[0] - b[0], dy = a[1] - b[1]; return Math.sqrt(dx * dx + dy * dy); }
    function copyTransform(a, b) {   // b sits exactly over a: same parent, same 3D switch, the same transform (live)
        try { b.threeDLayer = a.threeDLayer; } catch (e3) {}
        try { if (a.parent) b.parent = a.parent; } catch (eP) {}
        var ps = ["ADBE Anchor Point", "ADBE Position", "ADBE Scale", "ADBE Rotate Z", "ADBE Opacity"];
        for (var i = 0; i < ps.length; i++) { var p = T(a, ps[i]); if (p.numKeys === 0 && !p.expressionEnabled) T(b, ps[i]).setValue(p.value); else T(b, ps[i]).expression = "thisComp.layer(" + q(a.name) + ").transform." + ["anchorPoint", "position", "scale", "rotation", "opacity"][i]; }
        if (ps[4]) T(b, "ADBE Opacity").setValue(100);
        b.inPoint = a.inPoint; b.outPoint = a.outPoint;
        try { if (a.timeRemapEnabled) { b.timeRemapEnabled = true; b.property("ADBE Time Remapping").expression = "thisComp.layer(" + q(a.name) + ").timeRemap"; } } catch (e) {}
    }
    function setMatte(layer, matte, type, first) {
        try { layer.setTrackMatte(matte, type); }   // AE 2023+: any layer can be the matte
        catch (e) {   // older AE: the matte must sit right above; the second layer gets its own copy of it
            var m = first ? matte : matte.duplicate();
            m.moveBefore(layer); layer.trackMatteType = type;
        }
    }
    function screenPlaceholder(w, h, comp, o) {
        var nm = "PLACEHOLDER \u00B7 screen", ex = findComp(nm);
        if (ex) return ex;
        var cols = (o.colors && o.colors.length) ? o.colors : DEF;
        var P = app.project.items.addComp(nm, w, h, 1, Math.max(comp.duration, 10), 1 / comp.frameDuration);
        P.layers.addSolid(rgb(cols[0]), "Replace me: screen", w, h, 1);
        var bar = shapeLayer(P, "UI · bars");
        for (var i = 0; i < 4; i++) rectGroup(bar, w * (0.3 + 0.12 * ((i * 7) % 4)), h * 0.07, w * 0.08 + w * (0.3 + 0.12 * ((i * 7) % 4)) / 2, h * (0.42 + i * 0.12), h * 0.035, i === 0 ? cols[4 % cols.length] : cols[3 % cols.length], null);
        var tx = addText(P, "SCREEN", Math.round(h * 0.16), cols[5 % cols.length], 0, 0); tx.name = "Label";
        var r = tx.sourceRectAtTime(0, false);
        T(tx, "ADBE Position").setValue([w * 0.08 - r.left, h * 0.24 - r.top - r.height / 2]);
        // a moving cursor-dot so the pin reads as live content when previewed
        var dot = shapeLayer(P, "UI · pulse"); var g = dot.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group");
        var el = g.property("ADBE Vectors Group").addProperty("ADBE Vector Shape - Ellipse"); el.property("ADBE Vector Ellipse Size").setValue([h * 0.1, h * 0.1]);
        g.property("ADBE Vectors Group").addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(rgb(cols[4 % cols.length]));
        T(dot, "ADBE Position").expression = "[" + (w * 0.82) + " + Math.sin(time * 2) * " + (w * 0.06) + ", " + (h * 0.25) + " + Math.cos(time * 2) * " + (h * 0.05) + "]";
        return P;
    }

    return { zoomChain: zoomChain, screenPin: screenPin };
})();
