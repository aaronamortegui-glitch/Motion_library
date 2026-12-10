// Motion DNA 3D (phase 8) in After Effects: brings a Blender render made by research/platforms/blender/mdna_3d.py into
// a comp with its anchors and camera, pins live layers to 3D objects, and places GLB models in the Advanced 3D renderer
// with the library's camera moves on token curves. Everything stays editable: text keeps its own source, font and
// style; a pin is an expression with an offset you drag (effect "Pin offset"); the camera rig is a null and a camera
// with two keys on a token curve, not baked frames.
//
//   $.evalFile(".../tools/ss_3d.jsx");
//   var R = SS3D.importRender(comp, "D:/renders/3d/shot1", {name: "Shot 1", start: 0});   // footage, anchors, camera, mattes
//   SS3D.pin(comp, "Title", "Shot 1", "head_label", {dx: 0, dy: -40, scale: true, hide: true});      // 2D pin
//   SS3D.pin(comp, "Tag", "Shot 1", "antenna_tag", {mode: "3d"});   // a 3D layer in the scene: real perspective, faces the camera
//   SS3D.pin(comp, "Back text", "Shot 1", "chip", {behind: "Head"}); // passes behind the head (its matte from the render)
//   SS3D.model(comp, ".../head.glb", {name: "Head", move: "orbit", angle: 40, ease: "Surge", frames: 60});
//
// Names it makes: "<shot> frames" (footage), "<shot> @<anchor>" (2D null: position per frame + Depth, Radius, Visible),
// "<shot> @<anchor> 3D" (3D null in the matched camera's space), "<shot> CAMERA", "<shot> MATTE <object>",
// "<shot> SHADOW" (the floor's shadow + contact AO: colour o.shadow_color, opacity o.shadow) and "<shot> GLOW" (emit pass, Add +
// Gaussian Blur, opacity o.glow), when the render wrote them.
// Conventions (mdna_3d.py writes them): x, y in render pixels from the top left; world and camera in After Effects
// space (px, origin at the comp centre, Y down, 1 m = px_per_m px). AE reads a GLB at 512 px per glTF metre.
#include "ss_motion_lib.jsx"

var SS3D = (function () {
    var ROOT = File($.fileName).parent.parent.fsName.split("\\").join("/");
    if (!SSM.tokens()) SSM.load(ROOT + "/tokens/superside_motion_tokens.json");
    var LIB = SSM.readJSON(ROOT + "/library/3d.json");
    var GLB_PX_PER_M = 512;

    function T(L, m) { return L.property("ADBE Transform Group").property(m); }
    function pad(n, w) { var s = "" + n; while (s.length < w) s = "0" + s; return s; }
    function bez(name) {
        var E = SSM.tokens().easings;
        for (var i = 0; i < E.length; i++) if (E[i].name.toLowerCase() === String(name || "Cruise").toLowerCase()) return E[i].bezier;
        throw new Error("Unknown ease " + name);
    }
    function folder(name) {
        for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof FolderItem && it.name === name) return it; }
        return app.project.items.addFolder(name);
    }
    function importSeq(path, fps, fold) {
        var io = new ImportOptions(new File(path)); io.sequence = true; io.forceAlphabetical = true;
        var it = app.project.importFile(io); it.mainSource.conformFrameRate = fps; if (fold) it.parentFolder = fold;
        return it;
    }
    // per-frame keys that do not curve between frames (linear in time and in space): the pin is exact on every frame
    function keyFrames(prop, times, values) {
        prop.setValuesAtTimes(times, values);
        var spatial = prop.propertyValueType === PropertyValueType.TwoD_SPATIAL || prop.propertyValueType === PropertyValueType.ThreeD_SPATIAL;
        for (var k = 1; k <= prop.numKeys; k++) {
            if (prop.propertyValueType !== PropertyValueType.NO_VALUE && prop.isInterpolationTypeValid(KeyframeInterpolationType.LINEAR))
                prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.LINEAR, KeyframeInterpolationType.LINEAR);
            if (spatial) {
                prop.setSpatialAutoBezierAtKey(k, false); prop.setSpatialContinuousAtKey(k, false);
                var z = prop.propertyValueType === PropertyValueType.ThreeD_SPATIAL ? [0, 0, 0] : [0, 0];   // Position is 3D-spatial even on a 2D layer
                prop.setSpatialTangentsAtKey(k, z, z);
            }
        }
    }
    function addFx(L, match, name, v) {
        var p = L.property("ADBE Effect Parade").addProperty(match); p.name = name;
        p = L.property("ADBE Effect Parade").property(name);   // re-fetch: adding an effect invalidates sibling references
        if (v !== undefined) p.property(1).setValue(v);
        return p;
    }
    function hexRGB(h) { return [parseInt(h.substr(1, 2), 16) / 255, parseInt(h.substr(3, 2), 16) / 255, parseInt(h.substr(5, 2), 16) / 255]; }
    function layerOf(comp, name) { var L = comp.layer(name); if (!L) throw new Error("Layer not found: " + name); return L; }

    // ------------------------------------------------------------------ Blender render -> comp
    function importRender(comp, dir, o) {
        o = o || {};
        dir = String(dir).split("\\").join("/");
        var A = SSM.readJSON(dir + "/anchors.json"), shot = o.name || "3D";
        var W = A.res[0], H = A.res[1], k = comp.width / W;
        if (Math.abs(comp.height / H - k) > 0.005) throw new Error("The comp is " + comp.width + "x" + comp.height + " and the render " + W + "x" + H + ": render at the comp's aspect");
        if (A.still !== undefined || (A.passes && A.passes.beauty && A.passes.beauty.indexOf("####") < 0)) throw new Error("This folder holds a look-dev still (frame " + A.still + "): render the frames with render_3d before importing");
        var fps = A.fps, f0 = A.frames[0], n = A.frames[1] - f0 + 1, st = o.start || 0, fold = folder("3D · " + shot);
        // the render goes just above your plate: o.plate (a layer name), else the lowest enabled picture layer that is
        // not ours (mattes, HDRIs and lights from earlier imports sit below, disabled)
        var plate = null;
        if (o.plate) plate = comp.layer(o.plate);
        for (var pi = comp.numLayers; !plate && pi >= 1; pi--) {
            var PL = comp.layer(pi);
            if (PL.enabled && (PL instanceof AVLayer) && !/ MATTE | HDRI$| ENV$| SHADOW$| GLOW$/.test(PL.name)) plate = PL;
        }
        app.beginUndoGroup("Motion DNA 3D: import " + shot);
        try {
            var it = importSeq(dir + "/beauty/frame_" + pad(f0, 4) + ".png", fps, fold); it.name = shot + " frames";
            var L = comp.layers.add(it); L.name = shot + " frames"; L.startTime = st; L.outPoint = st + n / fps;   // only this render's frames
            T(L, "ADBE Scale").setValue([k * 100, k * 100]); T(L, "ADBE Position").setValue([comp.width / 2, comp.height / 2]);
            var times = [], i;
            for (i = 0; i < n; i++) times.push(st + i / fps);
            var made = [L.name], C = A.camera, useCam = o.camera !== false && !C.ortho && !C.lens_shift;
            // mattes first (under everything they serve), hidden: a pin with `behind` uses one as an inverted track matte
            var masks = (A.passes && A.passes.masks) || {}, mattes = {};
            for (var ob in masks) {
                var mit = importSeq(dir + "/" + masks[ob].replace("####", pad(f0, 4)), fps, fold); mit.name = shot + " MATTE " + ob;
                var M = comp.layers.add(mit); M.name = shot + " MATTE " + ob; M.startTime = st; M.outPoint = st + n / fps; M.enabled = false; M.moveToEnd();
                T(M, "ADBE Scale").setValue([k * 100, k * 100]); T(M, "ADBE Position").setValue([comp.width / 2, comp.height / 2]);
                mattes[ob] = M.name; made.push(M.name);
            }
            function ae(p) { return [(p[0] - W / 2) * k + comp.width / 2, (p[1] - H / 2) * k + comp.height / 2, p[2] * k]; }
            for (var name in A.anchors) {
                var d = A.anchors[name], N = comp.layers.addNull(); N.name = shot + " @" + name; N.label = 11;
                N.startTime = 0; N.inPoint = st; N.outPoint = st + n / fps;
                T(N, "ADBE Anchor Point").setValue([50, 50]);   // the null's centre sits on the anchor
                var pv = [], dv = [], rv = [], vv = [];   // positions centred, like the frames
                for (i = 0; i < n; i++) { pv.push([(d.x[i] - W / 2) * k + comp.width / 2, (d.y[i] - H / 2) * k + comp.height / 2]); dv.push(d.depth[i]); rv.push(d.radius[i] * k); vv.push(d.visible[i]); }
                keyFrames(T(N, "ADBE Position"), times, pv);
                keyFrames(addFx(N, "ADBE Slider Control", "Depth").property(1), times, dv);
                keyFrames(addFx(N, "ADBE Slider Control", "Radius").property(1), times, rv);
                var vis = addFx(N, "ADBE Checkbox Control", "Visible").property(1); vis.setValuesAtTimes(times, vv);
                made.push(N.name);
                if (useCam) {
                    var N3 = comp.layers.addNull(); N3.name = shot + " @" + name + " 3D"; N3.threeDLayer = true; N3.label = 11;
                    N3.inPoint = st; N3.outPoint = st + n / fps; T(N3, "ADBE Anchor Point").setValue([50, 50, 0]);
                    var wv = []; for (i = 0; i < n; i++) wv.push(ae(d.world[i]));
                    keyFrames(T(N3, "ADBE Position"), times, wv);
                    made.push(N3.name);
                }
            }
            if (useCam) {
                var cam = comp.layers.addCamera(shot + " CAMERA", [comp.width / 2, comp.height / 2]);
                cam.inPoint = st; cam.outPoint = st + n / fps;
                var cp = [], cq = [], cr = [], cz = [];
                for (i = 0; i < n; i++) { cp.push(ae(C.position[i])); cq.push(ae(C.poi[i])); cr.push(C.roll[i]); cz.push(C.zoom[i] * k); }
                keyFrames(T(cam, "ADBE Position"), times, cp);
                keyFrames(T(cam, "ADBE Anchor Point"), times, cq);   // a camera's point of interest
                keyFrames(T(cam, "ADBE Rotate Z"), times, cr);
                keyFrames(cam.property("ADBE Camera Options Group").property("ADBE Camera Zoom"), times, cz);
                made.push(cam.name);
            }
            if (plate) L.moveBefore(plate); else L.moveToEnd();
            // the floor's shadow and contact AO (white = none) as a shadow-coloured layer whose alpha is the darkness:
            // it darkens whatever sits under it (your plate, or nothing), and its colour and opacity stay editable
            if (A.passes && A.passes.shadow) {
                var sit = importSeq(dir + "/" + A.passes.shadow.replace("####", pad(f0, 4)), fps, fold); sit.name = shot + " SHADOW";
                var S = comp.layers.add(sit); S.name = shot + " SHADOW"; S.startTime = st; S.outPoint = st + n / fps;
                T(S, "ADBE Scale").setValue([k * 100, k * 100]); T(S, "ADBE Position").setValue([comp.width / 2, comp.height / 2]);
                // re-fetch the parade for each effect: adding one invalidates sibling references
                S.property("ADBE Effect Parade").addProperty("ADBE Invert");   // white = shadow
                S.property("ADBE Effect Parade").addProperty("ADBE Shift Channels").property("ADBE Shift Channels-0001").setValue(5);   // alpha from luminance
                S.property("ADBE Effect Parade").addProperty("ADBE Fill").property("ADBE Fill-0002").setValue(hexRGB(o.shadow_color || "#061815"));   // The Agent's floor shadow
                T(S, "ADBE Opacity").setValue(o.shadow === undefined ? 85 : o.shadow);
                S.moveAfter(L); made.push(S.name);
            }
            // self-lit parts (screen, eyes) on their own: an Add layer with a blur = a bloom you can tune or turn off
            if (A.passes && A.passes.emit) {
                var eit = importSeq(dir + "/" + A.passes.emit.replace("####", pad(f0, 4)), fps, fold); eit.name = shot + " GLOW";
                var G = comp.layers.add(eit); G.name = shot + " GLOW"; G.startTime = st; G.outPoint = st + n / fps;
                T(G, "ADBE Scale").setValue([k * 100, k * 100]); T(G, "ADBE Position").setValue([comp.width / 2, comp.height / 2]);
                G.blendingMode = BlendingMode.ADD; T(G, "ADBE Opacity").setValue(o.glow === undefined ? 70 : o.glow);
                var gb = G.property("ADBE Effect Parade").addProperty("ADBE Gaussian Blur 2");
                gb.property("ADBE Gaussian Blur 2-0001").setValue(comp.width / 90); gb.property("ADBE Gaussian Blur 2-0003").setValue(1);
                G.moveBefore(L); made.push(G.name);
            }
        } finally { app.endUndoGroup(); }
        return { layers: made, frames: n, fps: fps, camera: useCam, mattes: mattes };
    }

    // ------------------------------------------------------------------ pin a live layer to an anchor
    // o: dx, dy (Pin offset), scale, hide, soften (frames: a fade, not a cut), mode "3d", behind; side "auto" | "left" | "right" + axis (anchor or x) + clear (px) + fade (px): turntable labels
    // that stay outside the body on their part's side, never closer to the axis than clear, switching sides while faded out (auto;
    // a part on the axis itself, like a dome light, takes "left" or "right": auto would keep it faded). soften does not wrap a loop's seam
    function pin(comp, layerName, shot, anchor, o) {
        o = o || {};
        var L = layerOf(comp, layerName), nn = shot + " @" + anchor, N = layerOf(comp, nn);
        var ref = "thisComp.layer(" + JSON_str(nn) + ")";
        app.beginUndoGroup("Motion DNA 3D: pin " + layerName);
        try {
            var fx = L.property("ADBE Effect Parade");
            if (fx.property("Pin offset")) fx.property("Pin offset").remove();
            if (fx.property("Pin size")) fx.property("Pin size").remove();
            // a layer pinned before: drop what that pin set, so nothing points at a removed effect or an old anchor
            var sc0 = T(L, "ADBE Scale"), op0 = T(L, "ADBE Opacity");
            if (sc0.expression.indexOf("Pin size") >= 0) sc0.expression = "";
            if (op0.expression.indexOf("effect(\"Visible\")") >= 0) op0.expression = "";
            var ap0 = T(L, "ADBE Anchor Point"); if (ap0.expression.indexOf("// SS3D pin side") === 0) ap0.expression = "";   // only the one a side pin set
            try { if (L.hasTrackMatte && L.trackMatteLayer && L.trackMatteLayer.name.indexOf(" MATTE ") > 0) L.removeTrackMatte(); } catch (eTm) {}
            if (L.autoOrient === AutoOrientType.CAMERA_OR_POINT_OF_INTEREST && o.mode !== "3d") L.autoOrient = AutoOrientType.NO_AUTO_ORIENT;
            var mode3 = o.mode === "3d";
            if (mode3) {
                var n3 = layerOf(comp, nn + " 3D");
                L.threeDLayer = true;
                addFx(L, "ADBE Point3D Control", "Pin offset", [o.dx || 0, o.dy || 0, o.dz || 0]);
                T(L, "ADBE Position").expression = "var p = thisComp.layer(" + JSON_str(n3.name) + ").transform.position, o = effect(\"Pin offset\")(\"3D Point\");\n[p[0] + o[0], p[1] + o[1], p[2] + o[2]]";
                if (o.face !== false) L.autoOrient = AutoOrientType.CAMERA_OR_POINT_OF_INTEREST;   // a label that always faces the camera
            } else {
                if (L.threeDLayer) L.threeDLayer = false;
                addFx(L, "ADBE Point Control", "Pin offset", [o.dx || 0, o.dy || 0]);
                var sizeK = "1";
                if (o.scale) {   // the layer grows and shrinks with the object's size on screen, from its size at the pin time
                    var t0 = o.at === undefined ? N.inPoint : o.at;
                    addFx(L, "ADBE Slider Control", "Pin size", N.property("ADBE Effect Parade").property("Radius").property(1).valueAtTime(t0, false));
                    sizeK = ref + ".effect(\"Radius\")(\"Slider\") / Math.max(effect(\"Pin size\")(\"Slider\"), 0.001)";
                    T(L, "ADBE Scale").expression = "var k = " + sizeK + ";\n[value[0] * k, value[1] * k]";
                }
                var side = "";   // side "auto": the label sits on the side of the axis its part is on (turntables)
                if (o.side === "auto" || o.side === "left" || o.side === "right") {
                    var axis = typeof o.axis === "number" ? String(o.axis) : (o.axis ? "thisComp.layer(" + JSON_str(shot + " @" + o.axis) + ").transform.position[0]" : String(comp.width / 2));
                    side = "var ax = " + axis + ", s = " + (o.side === "auto" ? "p[0] >= ax ? 1 : -1" : (o.side === "left" ? "-1" : "1")) + ";\n";
                    // clear: never closer to the axis than this (px), so a label on a part facing the camera clears the body
                    var cl = String(o.clear || 0);
                    T(L, "ADBE Position").expression = "var p = " + ref + ".transform.position, o = effect(\"Pin offset\")(\"Point\"), k = " + sizeK + ";\n" + side +
                        "var x = p[0] + s * Math.abs(o[0]) * k;\nx = s > 0 ? Math.max(x, ax + " + cl + ") : Math.min(x, ax - " + cl + ");\n[x, p[1] + o[1] * k]";
                    if (L instanceof TextLayer)   // text grows away from its part on either side
                        T(L, "ADBE Anchor Point").expression = "// SS3D pin side\nvar p = " + ref + ".transform.position;\n" + side + "var r = sourceRectAtTime(time, false);\n[s > 0 ? r.left : r.left + r.width, r.top + r.height / 2]";
                } else {
                    T(L, "ADBE Position").expression = "var p = " + ref + ".transform.position, o = effect(\"Pin offset\")(\"Point\"), k = " + sizeK + ";\n[p[0] + o[0] * k, p[1] + o[1] * k]";
                }
            }
            if (o.hide !== false)   // hidden while the point is off frame or behind another object
                T(L, "ADBE Opacity").expression = "value * " + (o.soften ?   // soften: N frames each side, a short fade instead of a cut
                    "(function () { var v = 0, n = 0; for (var i = -" + o.soften + "; i <= " + o.soften + "; i++) { v += " + ref + ".effect(\"Visible\")(\"Checkbox\").valueAtTime(time + i * thisComp.frameDuration) ? 1 : 0; n++; } return v / n; })()"
                    : ref + ".effect(\"Visible\")(\"Checkbox\")") +
                    (side && o.side === "auto" ? " * (function () { var p = " + ref + ".transform.position; " + side.replace("\n", " ") + " return clamp(Math.abs(p[0] - ax) / " + (o.fade || 24) + ", 0, 1); })()" : "");   // switches sides while faded out
            if (o.behind) {
                var M = layerOf(comp, shot + " MATTE " + o.behind);
                L.setTrackMatte(M, TrackMatteType.LUMA_INVERTED);
            }
        } finally { app.endUndoGroup(); }
        return L.name + " pinned to " + nn + (mode3 ? " (3D, in the matched camera)" : "") + (o.behind ? ", behind " + o.behind : "");
    }
    function JSON_str(s) { return "\"" + String(s).replace(/\\/g, "\\\\").replace(/"/g, "\\\"") + "\""; }

    // ------------------------------------------------------------------ GLB in Advanced 3D with a camera move
    // The same rig as mdna_3d.py: a null at the target turns (orbit) or slides (truck); the camera is its child, keyed
    // along its own axes (dolly, crane) and aimed at the null. Blender (Z up) -> After Effects (Y down): x, -z, y.
    function model(comp, path, o) {
        o = o || {};
        var s = o.px_per_m || LIB.px_per_m, fps = comp.frameRate;
        app.beginUndoGroup("Motion DNA 3D: model " + (o.name || "GLB"));
        try {
            if (comp.renderer !== "ADBE Calder") comp.renderer = "ADBE Calder";   // Advanced 3D: model layers, environment light
            var it = app.project.importFile(new ImportOptions(new File(path))); it.parentFolder = folder("3D models");
            var L = comp.layers.add(it); L.name = o.name || it.name;
            var sc = (o.scale_pct !== undefined) ? o.scale_pct : s / GLB_PX_PER_M * 100;   // GLB metres -> px_per_m
            T(L, "ADBE Scale").setValue([sc, sc, sc]);
            // AE centres a model on its bounding box: o.center (that centre in Blender metres, Z up; tools/blender3d.py
            // glb_center_blender) moves it back, so the model's own origin sits on the world origin as in Blender
            var ce = o.center || [0, 0, 0], ksc = sc / 100 * GLB_PX_PER_M;
            T(L, "ADBE Position").setValue([comp.width / 2 + ce[0] * ksc, comp.height / 2 - ce[2] * ksc, ce[1] * ksc]);
            var made = [L.name];
            if (o.env !== false) {
                var E = comp.layers.addLight((o.name || "GLB") + " ENV", [comp.width / 2, comp.height / 2]); E.lightType = LightType.ENVIRONMENT; E.moveToEnd();
                made.push(E.name);
                // the same studio HDRI Blender reflects (library/3d.json hdris): renders and AE models match
                var hd = (o.hdri === undefined || o.hdri === true) ? LIB.hdri_default : o.hdri;
                if (hd && /\.(hdr|exr)$/i.test(hd) && !/^studio\.exr$/i.test(hd)) {   // Blender's bundled studio.exr is not in the repo
                    var hf = new File(/[\/:]/.test(hd) ? hd : ROOT + "/" + LIB.hdri_folder + "/" + hd);
                    if (hf.exists) {
                        var hit = app.project.importFile(new ImportOptions(hf)); hit.parentFolder = folder("3D models");
                        var HL = comp.layers.add(hit); HL.name = (o.name || "GLB") + " HDRI"; HL.enabled = false; HL.moveToEnd();
                        E.lightSource = HL; made.push(HL.name);
                    }
                }
            }
            if (o.camera !== false) {
                var tg = o.target || [0, 0, 0], d = o.distance || 6, h = (o.height === undefined) ? 1 : o.height, az = o.azimuth || 0;
                var R = comp.layers.addNull(); R.name = (o.name || "GLB") + " CAM RIG"; R.threeDLayer = true; R.label = 11;
                T(R, "ADBE Anchor Point").setValue([50, 50, 0]);
                var rp = [comp.width / 2 + tg[0] * s, comp.height / 2 - tg[2] * s, tg[1] * s];
                T(R, "ADBE Position").setValue(rp);
                var C = comp.layers.addCamera((o.name || "GLB") + " CAMERA", [comp.width / 2, comp.height / 2]);
                C.parent = R;
                T(C, "ADBE Position").setValue([50, 50 - h * s, -d * s]);   // rig space (the null's anchor is its 50,50 centre)
                T(C, "ADBE Anchor Point").setValue([50, 50, 0]);            // point of interest: the rig's centre
                C.property("ADBE Camera Options Group").property("ADBE Camera Zoom").setValue(comp.width * (o.lens || 50) / 36);
                var YR = T(R, "ADBE Rotate Y"); YR.setValue(-az);
                var mv = o.move || "static", pre = LIB.camera_moves[mv];
                if (!pre) throw new Error("Unknown camera move " + mv);
                var ease = bez(o.ease || pre.ease), t0 = o.start || 0, nf = o.frames || Math.max(1, Math.round((comp.duration - t0) * fps));   // never past the comp's end
                for (var bi = 0; bi < 4; bi += 2) if (ease[bi + 1] < 0 || ease[bi + 1] > 1) throw new Error("Ease " + (o.ease || pre.ease) + " overshoots: camera moves take two-key tokens (as in Blender)");
                var amt = (o.amount === undefined) ? (pre.amount || 0) : o.amount, ang = (o.angle === undefined) ? (pre.angle || 0) : o.angle;
                var CP = T(C, "ADBE Position"), base = [50, 50 - h * s, -d * s];
                if (mv === "push" || mv === "dolly_in") SSM.animateBezier(CP, t0, base, [50, 50 - h * s, -d * (1 - amt) * s], nf, ease, fps);
                else if (mv === "dolly_out") SSM.animateBezier(CP, t0, base, [50, 50 - h * s, -d * (1 + amt) * s], nf, ease, fps);
                else if (mv === "orbit") SSM.animateBezier(YR, t0, -az, -(az + ang), nf, ease, fps);
                else if (mv === "crane") SSM.animateBezier(CP, t0, base, [50, 50 - (h + amt) * s, -d * s], nf, ease, fps);
                else if (mv === "truck") {
                    var a = az * Math.PI / 180, RP = T(R, "ADBE Position");
                    SSM.animateBezier(RP, t0, rp, [rp[0] + Math.cos(a) * amt * s, rp[1], rp[2] + Math.sin(a) * amt * s], nf, ease, fps);
                } else if (mv === "reveal") {
                    SSM.animateBezier(YR, t0, -(az - ang), -az, nf, ease, fps);
                    SSM.animateBezier(CP, t0, [50, 50 - h * s, -d * (1 + amt) * s], base, nf, ease, fps);
                }
                made.push(R.name, C.name);
            }
        } finally { app.endUndoGroup(); }
        return { layers: made, renderer: comp.renderer, scale_pct: sc };
    }

    return { importRender: importRender, pin: pin, model: model, lib: LIB };
})();
