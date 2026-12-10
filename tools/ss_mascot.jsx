// SS Mascot — The Agent (or any character with a "pixel" style) as a live vector rig in After Effects: editable shape
// layers on one controller null, drawn from the SAME part list the pixel sprite is rasterized from
// (library/characters/<slug>/character.json, styles.pixel: parts, arms, screen), at styles.vector.px px per sprite pixel,
// so the vector rig, the pixel sheet and the videos can never drift apart. Behaviour studied from MotionMaxxing X (MIT,
// 2026-11-03, helpers/mmchar-lib.jsx mascot2) and rebuilt on our character system (docs/OPEN_SOURCE.md):
//   - it rolls on its pedestal: the wheel hubs turn by the distance the controller travelled divided by the wheel radius,
//     with no time-based blend, so the base never skids (SSMC.check measures it: 0 px by construction);
//   - the body leans into the move from the controller's real velocity through a damped spring, so every stop
//     overshoots and settles back upright on its own (act roll_in), the pedestal stays upright under it;
//   - the face lives only on the screen: emotion eye bitmaps, mouths, the "?" mark and the lipsync visemes are pixel
//     grids with their glow halo, switched by sliders; the eyes slide on whole pixels and blink about every 3 s (one per 3.1 s window at a seeded moment, so 1-5 s apart);
//   - the top light follows the emotion (steady, pulse, flash, off); arms take the file's poses (wave, point, cheer...).
//
// Usage: #include "ss_presets.jsx" then #include "ss_mascot.jsx"
//   var rig = SSMC.build(comp, CHAR, {x: 400, y: 900, scale: 100});              // CHAR = the parsed character.json
//   SSMC.perform(rig.root, CHAR, [{do: "roll", t: 0.3, to: 1300}, {do: "gesture", t: 2.6, kind: "wave"},
//                                 {do: "mood", t: 2.4, name: "happy"}, {do: "say", cues: [{t: 3, v: "C"}, ...]}]);
//   SSMC.check(rig.root, CHAR)  ->  {slip_px: max px the base skidded in a frame, rolled_px, moving_frames}
var SSMC = (function () {
    var VIS = { X: 0, A: 1, B: 2, C: 3, D: 4, E: 5, F: 6, G: 7, H: 8 };
    var VNAMES = ["X", "A", "B", "C", "D", "E", "F", "G", "H"];
    var MARKS = { "?": [".##.", "#..#", "..#.", ".#..", "....", ".#.."], "!": ["#", "#", "#", "#", ".", "#"] };   // as research/video_prompts/runtime/pixel_rig.js
    var KAPPA = 0.5523;

    function rgb(hex) { var h = String(hex).replace("#", ""); return [parseInt(h.substr(0, 2), 16) / 255, parseInt(h.substr(2, 2), 16) / 255, parseInt(h.substr(4, 2), 16) / 255]; }
    function T(L, n) { return L.property("ADBE Transform Group").property(n); }
    function q(s) { return '"' + String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"'; }
    function C(g) { return g.property("ADBE Vectors Group"); }
    function root(L) { return L.property("ADBE Root Vectors Group"); }
    function sub(contents, name) { var g = contents.addProperty("ADBE Vector Group"); if (name) g.name = name; return g; }
    function fillTo(g, col) { C(g).addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(rgb(col)); }
    function strokeTo(g, col, w, cap) {
        var s = C(g).addProperty("ADBE Vector Graphic - Stroke");
        s.property("ADBE Vector Stroke Color").setValue(rgb(col)); s.property("ADBE Vector Stroke Width").setValue(w);
        s.property("ADBE Vector Stroke Line Cap").setValue(cap || 2); s.property("ADBE Vector Stroke Line Join").setValue(2);
    }
    function addPath(g, sh) { C(g).addProperty("ADBE Vector Shape - Group").property("ADBE Vector Shape").setValue(sh); }
    function addRect(g, w, h, x, y) {
        var r = C(g).addProperty("ADBE Vector Shape - Rect"); r.property("ADBE Vector Rect Size").setValue([w, h]); r.property("ADBE Vector Rect Position").setValue([x, y]);
    }
    function addEll(g, w, h, x, y) {
        var e = C(g).addProperty("ADBE Vector Shape - Ellipse"); e.property("ADBE Vector Ellipse Size").setValue([w, h]); e.property("ADBE Vector Ellipse Position").setValue([x, y]);
    }
    function gxf(g) { return g.property("ADBE Vector Transform Group"); }

    // pixel-centre tests, the same as the pixel rig, so bands and clipped rows match the sprite
    function inRR(x0, y0, w, h, rt, rb, x, y) {
        if (x < x0 || x > x0 + w || y < y0 || y > y0 + h) return false;
        var top = y < y0 + h / 2, r = top ? rt : rb, cy = top ? y0 + r : y0 + h - r;
        if ((top && y >= cy) || (!top && y <= cy)) return true;
        var cx = x < x0 + r ? x0 + r : (x > x0 + w - r ? x0 + w - r : x);
        return (x - cx) * (x - cx) + (y - cy) * (y - cy) <= r * r;
    }
    function inPart(p, x, y) {
        if (p.shape === "capsule") return inRR(p.x, p.y, p.w, p.h, p.r_top, p.r_bottom, x, y);
        if (p.shape === "rrect") return inRR(p.x, p.y, p.w, p.h, p.r, p.r, x, y);
        if (p.shape === "ellipse") return Math.pow((x - p.cx) / p.rx, 2) + Math.pow((y - p.cy) / p.ry, 2) <= 1;
        return false;
    }
    function rowSpan(p, y, x0, x1) {   // the pixels of row y between x0 and x1 that lie inside part p: [first, last+1] or null
        var a = null, b = null;
        for (var x = x0; x <= x1; x++) if (inPart(p, x + 0.5, y + 0.5)) { if (a === null) a = x; b = x + 1; }
        return a === null ? null : [a, b];
    }

    // ------------------------------------------------------------------------------------------------------- build
    function build(comp, CH, o) {
        o = o || {};
        var S = CH.styles && CH.styles.pixel, V = (CH.styles && CH.styles.vector) || {};
        if (!S || !S.parts) throw new Error("SSMC.build: " + CH.slug + " has no pixel parts to draw from");
        var K = V.px || 4, CX = S.sprite.center_x, GY = S.sprite.ground_y, WR = (V.wheel_r || 2);
        var X = function (x) { return (x - CX) * K; }, Y = function (y) { return (y - GY) * K; };
        var P = {}; for (var k in CH.palette) P[k] = CH.palette[k].hex;
        var part = function (id) { for (var i = 0; i < S.parts.length; i++) if (S.parts[i].id === id) return S.parts[i]; return null; };
        var EMO = []; for (var en in CH.emotions) EMO.push(en);
        var NM = uniqueName(comp, o.name || CH.name), dur = comp.duration, made = [];

        // controller: move it and the robot rolls; sliders drive everything else
        var R = comp.layers.addNull(dur); R.name = NM; R.label = 9;
        var SL = [["Phase X", 0], ["Lean", 0], ["Roll Lean", 1], ["Squash", 0], ["Hop", 0], ["Bounce", 1], ["Emotion", 0], ["Blink", 0],
                  ["Look X", 0], ["Look Y", 0], ["Viseme", 0], ["Light", 1], ["Arm L", CH.poses.idle.L[0]], ["Elbow L", CH.poses.idle.L[1]],
                  ["Arm R", CH.poses.idle.R[0]], ["Elbow R", CH.poses.idle.R[1]]];
        for (var i = 0; i < SL.length; i++) { var sp = R.property("ADBE Effect Parade").addProperty("ADBE Slider Control"); sp.name = SL[i][0]; sp.property(1).setValue(SL[i][1]); }
        var x0 = o.x === undefined || o.x === null ? comp.width / 2 : o.x, y0 = o.y === undefined || o.y === null ? comp.height * 0.86 : o.y;
        T(R, "ADBE Position").setValue([x0, y0]);
        R.property("ADBE Effect Parade").property("Phase X").property(1).setValue(x0);
        R.property("ADBE Effect Parade").property("Emotion").property(1).setValue(Math.max(0, indexOf(EMO, o.mood || "neutral")));
        R.comment = "Motion DNA character " + CH.slug + " (vector rig): move this null and it rolls on its base; Emotion " +
            EMO.join(" ") + "; Viseme X A B C D E F G H.";
        var E = function (n) { return "thisComp.layer(" + q(NM) + ").effect(\"" + n + "\")(\"Slider\")"; };
        var HEAD = "var R = thisComp.layer(" + q(NM) + "), sc = Math.max(0.01, Math.abs(R.transform.scale[0]) / 100);\n";

        function layer(name, parent, x, y) {
            var L = comp.layers.addShape(); L.name = NM + " · " + name; L.parent = parent; T(L, "ADBE Anchor Point").setValue([0, 0]);
            T(L, "ADBE Position").setValue([x, y]); made.push(L); return L;
        }
        function nul(name, parent, x, y) { var N = comp.layers.addNull(dur); N.name = NM + " · " + name; N.parent = parent; T(N, "ADBE Position").setValue([x, y]); N.enabled = false; made.push(N); return N; }

        // a part as a vector path (sprite coordinates -> layer px)
        function rrShape(x, y, w, h, rt, rb) {
            var l = X(x), r = X(x + w), t = Y(y), b = Y(y + h), a = rt * K, c = rb * K, s = new Shape(), kA = a * KAPPA, kC = c * KAPPA;
            s.vertices = [[l + a, t], [r - a, t], [r, t + a], [r, b - c], [r - c, b], [l + c, b], [l, b - c], [l, t + a]];
            s.inTangents = [[-kA, 0], [0, 0], [0, -kA], [0, 0], [kC, 0], [0, 0], [0, kC], [0, 0]];
            s.outTangents = [[0, 0], [kA, 0], [0, 0], [0, kC], [0, 0], [-kC, 0], [0, 0], [0, -kA]];
            s.closed = true; return s;
        }
        function partShape(p) {
            if (p.shape === "capsule") return rrShape(p.x, p.y, p.w, p.h, p.r_top, p.r_bottom);
            if (p.shape === "rrect") return rrShape(p.x, p.y, p.w, p.h, p.r, p.r);
            return null;
        }
        function drawPart(contents, p, color, outline) {   // outline: a stroke under the fill (half of it shows outside)
            var g = sub(contents, p.id);
            if (p.shape === "ellipse") addEll(g, p.rx * 2 * K, p.ry * 2 * K, X(p.cx), Y(p.cy)); else addPath(g, partShape(p));
            fillTo(g, color || P[p.color]);
            if (outline) strokeTo(g, P.outline, 2 * K);
            return g;
        }
        // a cylinder lit from the top-left (pixel_rig shadeCyl): bands intersected with the part, front band first
        function cylinder(contents, p, outline) {
            var hw = p.w / 2, cx = p.x + hw, bands = [["deep", cx + 0.84 * hw, p.x + p.w, "cream_deep"], ["lo", cx + 0.5 * hw, cx + 0.84 * hw, "cream_lo"],
                ["hi", p.x, cx - 0.52 * hw, "cream_hi"]];
            if (p.r_top) bands.push(["dome", cx - 0.52 * hw, cx + 0.25 * hw, "cream_hi", p.y, p.y + p.r_top * 0.55]);
            for (var b = 0; b < bands.length; b++) {
                var B = bands[b], g = sub(contents, p.id + " · " + B[0]), y0 = B[4] === undefined ? p.y : B[4], y1 = B[5] === undefined ? p.y + p.h : B[5];
                addPath(g, partShape(p)); addRect(g, (B[2] - B[1]) * K, (y1 - y0) * K, X((B[1] + B[2]) / 2), Y((y0 + y1) / 2));
                C(g).addProperty("ADBE Vector Filter - Merge").property("ADBE Vector Merge Type").setValue(4);   // intersect
                fillTo(g, P[B[3]]);
            }
            return drawPart(contents, p, P[p.color], outline);
        }
        function rows(contents, name, p, clip, color, h) {   // hline / slots: one pixel row each, clipped to the body like the sprite
            var g = sub(contents, name), ys = [];
            if (p.shape === "hline") ys.push([p.y, p.x0, p.x1]); else for (var n = 0; n < p.n; n++) ys.push([p.y + n * p.gap, p.x, p.x + p.w - 1]);
            for (var j = 0; j < ys.length; j++) { var s = rowSpan(clip, ys[j][0], ys[j][1], ys[j][2]); if (s) addRect(g, (s[1] - s[0]) * K, (h || 1) * K, X((s[0] + s[1]) / 2), Y(ys[j][0] + 0.5)); }
            fillTo(g, color); return g;
        }

        // hierarchy: R (ground point) > Lift (hop + squash from the ground) > base; Lift > Torso (leans on the base seam)
        var LIFT = nul("lift", R, 0, 0);
        T(LIFT, "ADBE Position").expression = "[0, -" + E("Hop") + "]";
        T(LIFT, "ADBE Scale").expression = "var b = " + E("Bounce") + ", sy = (1 - " + E("Squash") + ") * (1 - " + (1 / (GY - part("body").y)).toFixed(4) +
            " * b * (0.5 + 0.5 * Math.sin(time * Math.PI * 2 / 1.8)));\n[100 / Math.sqrt(Math.max(0.2, sy)), 100 * sy]";
        var seamY = part("base_seam") ? part("base_seam").cy : part("base").y + 4;
        var TORSO = nul("torso", LIFT, 0, Y(seamY));
        // lean: the controller's velocity through a damped spring (into the move, overshoot at every stop) + the Lean slider
        T(TORSO, "ADBE Rotate Z").expression = HEAD + "var d = thisComp.frameDuration, s = 0;\n" +
            "for (var k = 0; k < 18; k++) { var u = k * d; s += R.transform.position.velocityAtTime(time - u)[0] / sc * Math.exp(-u / 0.16) * Math.cos(u * Math.PI * 2 / 0.5) * d; }\n" +
            E("Lean") + " + " + E("Roll Lean") + " * Math.max(-14, Math.min(14, s * " + (V.lean_gain || 0.45) + "))";

        // contact shadow: on the ground, smaller as it hops
        var SH = layer("shadow", R, 0, 0), sp0 = part("shadow");
        drawPart(root(SH), sp0, P.shadow, false); T(SH, "ADBE Opacity").setValue(55);
        T(SH, "ADBE Scale").expression = "var k = Math.max(0.55, 1 - " + E("Hop") + " / 260); [100 * k, 100 * k]";

        // the pedestal: shaded base, its seam, the wheel band and three hubs that turn with the distance rolled
        var BA = layer("base", LIFT, 0, 0), bc = root(BA);
        var wh = part("wheels"), hubs = V.hubs || [wh.x + 4, wh.x + wh.w / 2, wh.x + wh.w - 4], hy = wh.y + wh.h / 2;
        var ROLL = HEAD + "var X = (R.transform.position[0] - " + E("Phase X") + ") / sc;\nX / " + (WR * K) + " * 180 / Math.PI";
        for (i = hubs.length - 1; i >= 0; i--) {
            var hg = sub(bc, "hub " + (i + 1));
            var sk = sub(C(hg), "spoke"); addRect(sk, 0.6 * K, 2.2 * K, 0, 0); addRect(sk, 2.2 * K, 0.6 * K, 0, 0); fillTo(sk, P.cream_lo);
            var rim = sub(C(hg), "rim"); addEll(rim, 2.6 * K, 2.6 * K, 0, 0); fillTo(rim, P.cream_deep);
            gxf(hg).property("ADBE Vector Position").setValue([X(hubs[i]), Y(hy)]);
            gxf(hg).property("ADBE Vector Rotation").expression = ROLL;
        }
        drawPart(bc, wh, P[wh.color], true);
        if (part("base_seam")) drawPart(bc, part("base_seam"), null, false);
        cylinder(bc, part("base"), true);

        // behind the body: antenna, top light (emotion driven), collar
        var BK = layer("light", TORSO, 0, -Y(seamY)), kc = root(BK), lp = part("light"), cl = part("collar"), an = part("antenna"), at = part("antenna_tip");
        var MODES = []; for (i = 0; i < EMO.length; i++) MODES.push(CH.emotions[EMO[i]].light || "steady");
        drawPart(kc, cl, P[cl.color], true);   // the collar sits over the light, as in the sprite (layer 2 over 1)
        var on = sub(kc, "light on");
        var hi = sub(C(on), "highlight"); addEll(hi, lp.rx * 2 * K, lp.ry * 2 * K, X(lp.cx), Y(lp.cy)); addRect(hi, lp.rx * K, (lp.ry - 0.5) * K, X(lp.cx - lp.rx / 2), Y(lp.cy - 0.5 - (lp.ry - 0.5) / 2));
        C(hi).addProperty("ADBE Vector Filter - Merge").property("ADBE Vector Merge Type").setValue(4); fillTo(hi, P.red_hi);
        var rd = sub(C(on), "red"); addEll(rd, lp.rx * 2 * K, lp.ry * 2 * K, X(lp.cx), Y(lp.cy)); fillTo(rd, P.red);
        gxf(on).property("ADBE Vector Group Opacity").expression = "var M = " + MODES.toSource() + ", m = M[Math.max(0, Math.min(M.length - 1, Math.round(" + E("Emotion") + ")))], L = " + E("Light") + ";\n" +
            "var v = m === 'off' ? 0 : m === 'pulse' ? 62 + 38 * Math.sin(time * Math.PI * 2 / 1.4) : m === 'flash' ? (Math.floor(time * 6) % 2 ? 100 : 35) : 100;\nv * Math.max(0, Math.min(1, L))";
        drawPart(kc, lp, P.cream_deep, true);
        var tg = sub(kc, "antenna tip"); addEll(tg, at.rx * 2 * K, at.ry * 2 * K, X(at.cx), Y(at.cy)); fillTo(tg, P[at.color]); strokeTo(tg, P.outline, 2 * K);
        var ag = sub(kc, "antenna"), ash = new Shape(); ash.vertices = [[X(an.x0), Y(an.y0)], [X(an.x1), Y(an.y1)]]; ash.closed = false; addPath(ag, ash);
        strokeTo(ag, P[an.color], an.width * K, 2);
        var ao = sub(kc, "antenna outline"); addPath(ao, ash); strokeTo(ao, P.outline, (an.width + 2) * K, 2);

        // the body: shaded capsule, seam, vents, bezel with its rim, the glass with scanlines and a darker edge
        var BD = layer("body", TORSO, 0, -Y(seamY)), dc = root(BD), body = part("body"), gl = part("glass"), bz = part("bezel");
        var sl = sub(dc, "scanlines");
        for (var yy = gl.y + 1; yy < gl.y + gl.h - 1; yy++) if (yy % 2) { var s1 = rowSpan(gl, yy, gl.x + 1, gl.x + gl.w - 2); if (s1) addRect(sl, (s1[1] - s1[0]) * K, K, X((s1[0] + s1[1]) / 2), Y(yy + 0.5)); }
        fillTo(sl, P.glass_lo);
        var gi = sub(dc, "glass"); addPath(gi, rrShape(gl.x + 1, gl.y + 1, gl.w - 2, gl.h - 2, gl.r - 1, gl.r - 1)); fillTo(gi, P.glass);
        var ge = sub(dc, "glass edge"); addPath(ge, partShape(gl)); fillTo(ge, P.glass_lo);
        drawPart(dc, bz, P[bz.color], false);
        var rimg = sub(dc, "bezel rim"); addPath(rimg, rrShape(bz.x - 1, bz.y - 1, bz.w + 2, bz.h + 2, bz.r + 1, bz.r + 1)); fillTo(rimg, P.cream_deep);
        for (i = 0; i < S.parts.length; i++) { var pp = S.parts[i]; if (pp.shape === "slots" || pp.shape === "hline") rows(dc, pp.id, pp, body, P[pp.color]); }
        cylinder(dc, body, true);

        // the face, on the glass only: every emotion, its mouth, the "?" mark and the eight visemes as pixel grids + glow
        var SC = S.screen, FA = layer("screen", TORSO, 0, -Y(seamY)), fc = root(FA);
        function stampTo(lit, hiSet, rowsBm, cx, cy, mirror) {
            var h = rowsBm.length, w = rowsBm[0].length, xa = Math.round(cx - w / 2), ya = Math.round(cy - h / 2), first = -1;
            for (var j = 0; j < h; j++) for (var ii = 0; ii < w; ii++) {
                var ch = mirror ? rowsBm[j].charAt(w - 1 - ii) : rowsBm[j].charAt(ii);
                if (ch !== "#") continue;
                var px = xa + ii, py = ya + j; if (!inPart(gl, px + 0.5, py + 0.5)) continue;
                lit[px + "," + py] = 1; if (first < 0) first = j; if (j === first) hiSet[px + "," + py] = 1;
            }
        }
        function pixels(g, name, set, color) {   // horizontal runs of a pixel set as rects, one fill
            var pg = sub(C(g), name), byRow = {}, n = 0;
            for (var key in set) { var a = key.split(","), px = +a[0], py = +a[1]; (byRow[py] = byRow[py] || []).push(px); }
            for (var ry in byRow) {
                var xs = byRow[ry].sort(function (u, v) { return u - v; }), s0 = xs[0], prev = xs[0];
                for (var m = 1; m <= xs.length; m++) {
                    if (m < xs.length && xs[m] === prev + 1) { prev = xs[m]; continue; }
                    addRect(pg, (prev + 1 - s0) * K, K, X((s0 + prev + 1) / 2), Y(+ry + 0.5)); n++;
                    if (m < xs.length) { s0 = xs[m]; prev = xs[m]; }
                }
            }
            if (n) fillTo(pg, color); else pg.remove();
        }
        function grid(contents, name, stamps) {   // stamps: [[bitmap, cx, cy, mirror], ...] -> a group with glow, eye and highlight pixels
            var lit = {}, hiSet = {}, glow = {}, g = sub(contents, name);
            for (var s = 0; s < stamps.length; s++) stampTo(lit, hiSet, stamps[s][0], stamps[s][1], stamps[s][2], stamps[s][3]);
            var lo = {}; for (var key in lit) if (!hiSet[key]) lo[key] = 1;
            for (key in lit) {
                var a = key.split(","), px = +a[0], py = +a[1], nb = [[px - 1, py], [px + 1, py], [px, py - 1], [px, py + 1]];
                for (var b = 0; b < 4; b++) { var nk = nb[b][0] + "," + nb[b][1]; if (!lit[nk] && inPart(gl, nb[b][0] + 0.5, nb[b][1] + 0.5)) glow[nk] = 1; }
            }
            pixels(g, "highlight", hiSet, P.eye_hi); pixels(g, "lit", lo, P.eye); pixels(g, "glow", glow, P.glow);
            return g;
        }
        var face = sub(fc, "Face"), fcC = C(face);
        gxf(face).property("ADBE Vector Position").expression = "[Math.round(" + E("Look X") + ") * " + K + ", Math.round(" + E("Look Y") + ") * " + K + "]";
        var EIDX = "Math.round(" + E("Emotion") + ")", VIDX = "Math.round(" + E("Viseme") + ")";
        var BLINK = "var P = 3.1, k = Math.floor(time / P); seedRandom(k, true); var o = random(0.4, P - 0.6), dbl = random() < 0.2, x = time - k * P - o;\n" +
            "var bl = " + E("Blink") + " > 0.5 || (x >= 0 && x < 0.1) || (dbl && x >= 0.22 && x < 0.32);\n";
        var BI = indexOf(EMO, "blink");
        for (i = VNAMES.length - 1; i >= 1; i--) {   // visemes: shown while Viseme is not X (rest)
            var vb = CH.visemes[VNAMES[i]]; if (!vb) continue;
            var vg = grid(fcC, "Viseme " + VNAMES[i], [[vb, SC.mouth[0], SC.mouth[1] + 1, false]]);
            gxf(vg).property("ADBE Vector Group Opacity").expression = VIDX + " == " + i + " ? 100 : 0";
        }
        for (i = EMO.length - 1; i >= 0; i--) {
            var em = CH.emotions[EMO[i]], el = em.look || [0, 0];
            if (em.mouth === "dots") {   // thinking: three dots that fill in turn
                var dg = sub(fcC, "Mouth · " + EMO[i]);
                for (var d = 2; d >= 0; d--) {
                    var dd = sub(C(dg), "dot " + (d + 1)); addRect(dd, K, K, X(SC.mouth[0] - 2 + d * 2 + 0.5), Y(SC.mouth[1] + 1.5)); fillTo(dd, P.eye);
                    gxf(dd).property("ADBE Vector Group Opacity").expression = "Math.floor(time * 4) % 4 > " + d + " ? 100 : 0";
                }
                gxf(dg).property("ADBE Vector Group Opacity").expression = EIDX + " == " + i + " && " + VIDX + " == 0 ? 100 : 0";
            } else if (em.mouth) {
                var mg = grid(fcC, "Mouth · " + EMO[i], [[em.mouth, SC.mouth[0] + el[0], SC.mouth[1] + 1 + el[1], false]]);
                gxf(mg).property("ADBE Vector Group Opacity").expression = EIDX + " == " + i + " && " + VIDX + " == 0 ? 100 : 0";
            }
            var st = [[em.eyes, SC.eyes.L[0] + el[0], SC.eyes.L[1] + el[1], false], [em.eyes_R || em.eyes, SC.eyes.R[0] + el[0], SC.eyes.R[1] + el[1], !!em.mirror_R]];
            if (em.mark && MARKS[em.mark]) st.push([MARKS[em.mark], SC.mark ? SC.mark[0] : SC.eyes.R[0] + 5, SC.mark ? SC.mark[1] : SC.eyes.R[1] - 3, false]);
            var eg = grid(fcC, "Eyes · " + EMO[i], st);
            gxf(eg).property("ADBE Vector Group Opacity").expression = BLINK + "(bl && " + (BI >= 0) + " ? " + i + " == " + BI + " : " + EIDX + " == " + i + ") ? 100 : 0";
        }

        // arms: shoulder joint, upper arm, forearm with a two-finger claw; angles from the file (0 = down, + = out and up)
        var A = S.arms;
        function arm(side) {
            var sg = side === "R" ? 1 : -1, sh = A.shoulders[side];
            var U = layer("arm " + side, TORSO, X(sh[0]), Y(sh[1]) - Y(seamY)), uc = root(U);
            var jt = sub(uc, "joint");
            var j3 = sub(C(jt), "pin"); addEll(j3, 2.6 * K, 2.6 * K, 0, 0); fillTo(j3, P.cream_deep);
            var j2 = sub(C(jt), "cap"); addEll(j2, (A.joint_r - 1) * 2 * K, (A.joint_r - 1) * 2 * K, 0, 0); fillTo(j2, P[A.colors.joint]);
            var j1 = sub(C(jt), "ring"); addEll(j1, A.joint_r * 2 * K, A.joint_r * 2 * K, 0, 0); fillTo(j1, P.cream_deep);
            var ug = sub(uc, "upper"), ush = new Shape(); ush.vertices = [[0, 0], [0, A.upper * K]]; ush.closed = false; addPath(ug, ush);
            strokeTo(ug, P[A.colors.arm], A.width * K, 2); strokeTo(ug, P.outline, (A.width + 1) * K, 2);
            var F = layer("forearm " + side, U, 0, A.upper * K), fcn = root(F);
            var eb = sub(fcn, "elbow"); addEll(eb, 2.4 * K, 2.4 * K, 0, 0); fillTo(eb, P.cream_deep);
            for (var f = 0; f < 3; f++) {   // a three-finger claw (traits): two splayed as in the sprite, a shorter one between
                var fa = [0.6, 0, -0.6][f], fl = f === 1 ? 2.1 : 2.6, fg = sub(fcn, "claw " + (f + 1)), fsh = new Shape();
                fsh.vertices = [[0, A.fore * K], [sg * Math.sin(fa) * fl * K, (A.fore + Math.cos(fa) * fl) * K]]; fsh.closed = false; addPath(fg, fsh);
                strokeTo(fg, P[A.colors.hand], 1.4 * K, 2); strokeTo(fg, P.outline, 2.4 * K, 2);
            }
            var fo = sub(fcn, "fore"), fsh2 = new Shape(); fsh2.vertices = [[0, 0], [0, A.fore * K]]; fsh2.closed = false; addPath(fo, fsh2);
            strokeTo(fo, P[A.colors.arm], (A.width - 0.4) * K, 2); strokeTo(fo, P.outline, (A.width + 0.6) * K, 2);
            T(U, "ADBE Rotate Z").expression = (sg > 0 ? "-" : "") + E("Arm " + side);
            T(F, "ADBE Rotate Z").expression = (sg > 0 ? "-" : "") + E("Elbow " + side);
            return [U, F];
        }
        var AL = arm("L"), ARr = arm("R");

        // stacking, back to front: shadow, base, light + antenna, body, screen, forearms under upper arms (joints on top)
        var order = [ARr[0], ARr[1], AL[0], AL[1], FA, BD, BK, BA, SH];
        for (i = order.length - 1; i >= 0; i--) order[i].moveToBeginning();
        for (i = 0; i < made.length; i++) { made[i].label = 9; if (!(made[i].nullLayer)) made[i].motionBlur = true; }
        TORSO.moveToBeginning(); LIFT.moveToBeginning(); R.moveToBeginning();
        if (o.scale) T(R, "ADBE Scale").setValue([o.scale, o.scale]);
        return { root: R, name: NM, layers: made, emotions: EMO };
    }
    function indexOf(a, v) { for (var i = 0; i < a.length; i++) if (a[i] === v) return i; return -1; }
    function uniqueName(comp, base) {
        var used = function (n) { for (var i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name === n) return true; return false; };
        if (!used(base)) return base;
        for (var k = 2; ; k++) if (!used(base + " " + k)) return base + " " + k;
    }

    // ------------------------------------------------------------------------------------------------------- perform
    // actions: roll {t, to (comp x), speed (comp px/s)} ("walk" is the same), hop {t, height, len, name (emotion swapped
    // under the landing squash)}, gesture {t, kind (a pose of the file), hold}, mood {t, name, hold (s, then neutral)},
    // look {t, x, y (screen pixels)}, say {cues [{t, v}] or [[t, v]], offset}
    function perform(R, CH, actions) {
        var comp = R.containingComp, F = comp.frameDuration, keys = {};
        var EMO = []; for (var en in CH.emotions) EMO.push(en);
        function sld(n) { return R.property("ADBE Effect Parade").property(n).property(1); }
        function add(n, t, v, ease) { (keys[n] = keys[n] || []).push([Math.max(0, Math.round(t / F) * F), v, ease || "Settle"]); }
        function cur(n, t) {   // the value a slider has at t, counting keys this perform call already planned
            var arr = keys[n], best = null;
            if (arr) for (var i = 0; i < arr.length; i++) if (arr[i][0] <= t + 1e-6 && (!best || arr[i][0] >= best[0])) best = arr[i];
            return best ? best[1] : sld(n).valueAtTime(t, true);
        }
        function squash(t, amt, inE, outE) { add("Squash", t - 0.12, cur("Squash", t - 0.12)); add("Squash", t, amt, inE || "Wind-up"); add("Squash", t + 0.2, 0, outE || "Settle"); }
        var posP = T(R, "ADBE Position"), y = posP.valueAtTime(0, true)[1], rolls = [];
        var idle = CH.poses.idle;
        actions = actions.slice(0).sort(function (a, b) { return (a.t || 0) - (b.t || 0); });
        for (var i = 0; i < actions.length; i++) {
            var A = actions[i], t = A.t || 0, kind = A["do"];
            if (kind === "roll" || kind === "walk") {
                if (typeof A.to !== "number") throw new Error("perform: a roll needs to (the x it rolls to)");
                // a roll starts when the previous one has ended, from where the robot is then (keys from an earlier call count)
                var last = rolls.length ? rolls[rolls.length - 1] : null, ts = last ? Math.max(t, last[1]) : t;
                var x0 = last ? last[3] : posP.valueAtTime(ts, true)[0], dx = A.to - x0;
                if (Math.abs(dx) < 1) continue;
                var d = Math.max(0.5, Math.abs(dx) / (A.speed || 520));
                rolls.push([ts, ts + d, x0, x0 + dx]);
            } else if (kind === "hop" || kind === "react") {   // squash, a hop with stretch, land squash; the emotion swaps under the squash
                var h = A.height || 16, ln = A.len || 0.36;
                squash(t, 0.1, "Wind-up", "Pop"); add("Squash", t + 0.08, -0.06, "Pop");
                add("Hop", t, 0); add("Hop", t + ln * 0.5, h, "Pop"); add("Hop", t + ln, 0, "Launch");
                add("Squash", t + ln, 0); add("Squash", t + ln + 0.07, 0.12, "Land"); add("Squash", t + ln + 0.3, 0, "Settle");
                if (A.name) add("Emotion", t + ln + 0.07, Math.max(0, indexOf(EMO, A.name)), "hold");
            } else if (kind === "gesture") {
                var po = CH.poses[A.kind] || CH.poses.point, hd = A.hold || 1.0, sides = ["L", "R"];
                if (po.wave) sides = [po.wave.arm === "L" ? "R" : "L", po.wave.arm];
                for (var s = 0; s < 2; s++) {
                    var sd = sides[s], t2 = t + s * 2 * F;   // never twin: the second arm 2 frames late
                    var go = po[sd], back = idle[sd];
                    if (Math.abs(go[0] - cur("Arm " + sd, t2)) < 0.5 && Math.abs(go[1] - cur("Elbow " + sd, t2)) < 0.5 && !(po.wave && po.wave.arm === sd)) continue;
                    add("Arm " + sd, t2, cur("Arm " + sd, t2)); add("Arm " + sd, t2 + 0.24, go[0] + (go[0] - back[0]) * 0.06, "Pop"); add("Arm " + sd, t2 + 0.4, go[0], "Settle");
                    add("Elbow " + sd, t2, cur("Elbow " + sd, t2)); add("Elbow " + sd, t2 + 0.3, go[1], "Settle");
                    if (po.wave && po.wave.arm === sd) {
                        var n = Math.max(2, Math.floor((hd - 0.4) * po.wave.hz * 2));
                        for (var w = 0; w < n; w++) add("Elbow " + sd, t2 + 0.4 + (w + 0.5) / (po.wave.hz * 2), go[1] + (w % 2 ? -1 : 1) * po.wave.amp, "Cruise");
                        add("Elbow " + sd, t2 + 0.4 + (n + 0.5) / (po.wave.hz * 2), go[1], "Settle");
                    }
                    var te = Math.max(t2 + hd, (keys["Elbow " + sd] || [[0]])[keys["Elbow " + sd].length - 1][0] + 0.1);
                    add("Arm " + sd, te, go[0]); add("Arm " + sd, te + 0.34, back[0], "Cruise");
                    add("Elbow " + sd, te, go[1]); add("Elbow " + sd, te + 0.34, back[1], "Cruise");
                }
            } else if (kind === "mood") {   // the swap happens at the bottom of a squash, never as a cut on a still face
                var ei = Math.max(0, indexOf(EMO, A.name));
                squash(t, 0.07); add("Emotion", t, ei, "hold");
                if (A.hold) { squash(t + A.hold, 0.05); add("Emotion", t + A.hold, Math.max(0, indexOf(EMO, "neutral")), "hold"); }
            } else if (kind === "look") {   // the eyes slide on the screen (whole pixels), one pixel past, then back
                var lx = A.x || 0, ly = A.y || 0, cx = cur("Look X", t), cy = cur("Look Y", t);
                add("Look X", t, cx); add("Look X", t + 0.2, lx + (lx > cx ? 1 : lx < cx ? -1 : 0), "Nudge"); add("Look X", t + 0.3, lx, "Settle");
                add("Look Y", t, cy); add("Look Y", t + 0.2, ly + (ly > cy ? 1 : ly < cy ? -1 : 0), "Nudge"); add("Look Y", t + 0.3, ly, "Settle");
            } else if (kind === "say") {
                var cues = A.cues || [];
                for (var c = 0; c < cues.length; c++) {
                    var ct = cues[c].t !== undefined ? cues[c].t : cues[c][0], cv = cues[c].v !== undefined ? cues[c].v : cues[c][1];
                    add("Viseme", ct + (A.offset || 0), VIS[cv] || 0, "hold");
                }
            }
        }
        // position keys of the rolls, eased on Cruise; equal neighbours hold
        for (i = 0; i < rolls.length; i++) {
            var W = rolls[i];
            var k0 = posP.addKey(W[0]); posP.setValueAtKey(k0, [W[2], y]);
            var k1 = posP.addKey(W[1]); posP.setValueAtKey(k1, [W[3], y]);
        }
        for (i = 1; i < posP.numKeys; i++) {
            if (Math.abs(posP.keyValue(i)[0] - posP.keyValue(i + 1)[0]) < 0.01) posP.setInterpolationTypeAtKey(i, posP.keyInInterpolationType(i), KeyframeInterpolationType.HOLD);
            else SSM.easeSegment(posP, i, "Cruise");
        }
        for (var nm in keys) {
            var arr = keys[nm].sort(function (a, b) { return a[0] - b[0]; }), clean = [];
            for (var j = 0; j < arr.length; j++) { if (clean.length && Math.abs(clean[clean.length - 1][0] - arr[j][0]) < F / 2) clean[clean.length - 1] = arr[j]; else clean.push(arr[j]); }
            var p = sld(nm);
            if (p.numKeys === 0 && clean[0][0] > F / 2) clean.unshift([0, p.value, "hold"]);   // before the first key the slider keeps its value
            for (j = 0; j < clean.length; j++) { var kk = p.addKey(clean[j][0]); p.setValueAtKey(kk, clean[j][1]); }
            for (j = 0; j < clean.length; j++) {
                var ki = p.nearestKeyIndex(clean[j][0]);
                if (clean[j][2] === "hold") p.setInterpolationTypeAtKey(ki, KeyframeInterpolationType.HOLD, KeyframeInterpolationType.HOLD);
                else if (ki > 1) SSM.easeSegment(p, ki - 1, clean[j][2]);
            }
        }
        return rolls.length + " rolls, " + (function () { var n = 0; for (var z in keys) n += keys[z].length; return n; })() + " keys";
    }

    // ------------------------------------------------------------------------------------------------------- QA
    // QA on the evaluated rig, frame by frame: the distance the controller moved against the arc the wheel hubs turned
    // (wheel radius x angle, in comp px). Any difference is the base skidding; 0 means it rolls.
    function check(R, CH, t0, t1) {
        var comp = R.containingComp, F = comp.frameDuration, V = (CH.styles && CH.styles.vector) || {}, rad = (V.wheel_r || 2) * (V.px || 4);
        var hub = comp.layer(R.name + " · base").property("ADBE Root Vectors Group").property("hub 1").property("ADBE Vector Transform Group").property("ADBE Vector Rotation");
        var worst = 0, rolled = 0, moving = 0, px = null, pa = null;
        if (t1 === undefined) t1 = comp.duration - F;
        for (var t = t0 || 0; t <= t1 + 1e-6; t += F) {
            var x = T(R, "ADBE Position").valueAtTime(t, false)[0], s = Math.abs(T(R, "ADBE Scale").valueAtTime(t, false)[0]) / 100, a = hub.valueAtTime(t, false);
            if (px !== null) {
                var dx = x - px, arc = (a - pa) * Math.PI / 180 * rad * s;
                worst = Math.max(worst, Math.abs(dx - arc)); rolled += Math.abs(dx); if (Math.abs(dx) > 0.01) moving++;
            }
            px = x; pa = a;
        }
        var r = function (v) { return Math.round(v * 1000) / 1000; };
        return { slip_px: r(worst), rolled_px: r(rolled), moving_frames: moving };
    }

    return { build: build, perform: perform, check: check, VIS: VIS };
})();
