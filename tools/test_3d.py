"""Phase 8 (3D) tests with known answers. Blender runs in the background; After Effects checks run only with --ae.

  python tools/test_3d.py                  Blender: render the test scene (research/platforms/blender/tests/t16_anchors_3d.json),
                                           anchors against the magenta markers in the frames (< 0.1 px clean, < 1 px at
                                           occlusion edges), occlusion window, mattes, depth, camera export, GLB bounds,
                                           and the drift a bounding-box-centre anchor would have had (measured, not asserted)
  python tools/test_3d.py --ae [--bridge D:/clone/bridge]
                                           + After Effects (a temporary comp _P8_TEST, removed after): import_3d, AE's own
                                           projection of the matched camera (toComp) against the anchors, pinned dots found in
                                           rendered AE frames (< 1 px), add_model: the native orbit rig against Blender's
                                           camera and the GLB placed on its own origin. --bridge points the jobs at the
                                           folder the open AE polls (when this clone is not the one AE was set up from).
"""
import json
import math
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mcp"))
import blender3d as B3  # noqa: E402

SPEC = ROOT / "research/platforms/blender/tests/t16_anchors_3d.json"
OUT = ROOT / "research/platforms/blender/out/t16_anchors_3d"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def blender_checks():
    r = B3.render(SPEC)
    check("render: 30 RGBA frames", r["frames"] == 30 and len(list((OUT / "beauty").glob("frame_*.png"))) == 30, f"{r['seconds']} s")
    A = json.loads((OUT / "anchors.json").read_text(encoding="utf-8"))
    pe = B3.pin_error(OUT)["anchors"]
    for n in ("head_label", "antenna_tag", "head_front", "ball_tag"):
        check(f"pin {n} < 0.1 px on every frame", pe[n]["max_px"] < 0.1 and pe[n]["frames"] == 30, f"max {pe[n]['max_px']} mean {pe[n]['mean_px']}")
    check("pin chip < 1 px (it passes behind the head)", pe["chip"]["max_px"] < 1.0, f"max {pe['chip']['max_px']}, {pe['chip']['partly_hidden_frames']} frames cut by the edge")
    occ = A["anchors"]["chip"]["occluded"]
    check("chip occluded only in the middle (behind the head)", occ[0] == 0 and occ[-1] == 0 and 3 <= sum(occ) <= 8, f"{sum(occ)} frames")
    check("free anchors never occluded", all(sum(A["anchors"][n]["occluded"]) == 0 for n in ("head_label", "antenna_tag", "ball_tag")))
    # self-occlusion: a box turns 180 degrees in front of a still camera (anchors only, no render)
    B3.render(SPEC.parent / "t18_self_occlusion.json", no_render=True)
    S = json.loads((SPEC.parent.parent / "out/t18_self_occlusion/anchors.json").read_text(encoding="utf-8"))["anchors"]
    fo, bo = S["front"]["occluded"], S["back"]["occluded"]
    check("a point on the far side of its own object is hidden (box turning 180 deg)",
          fo[0] == 0 and fo[-1] == 1 and bo[0] == 1 and bo[-1] == 0, f"front {fo[0]}->{fo[-1]}, back {bo[0]}->{bo[-1]}, front hidden {sum(fo)}/31 frames")
    check("origin/center and self_occlude:false never hide behind their own object",
          sum(S["center"]["occluded"]) == 0 and sum(S["front_no_self"]["occluded"]) == 0)
    # the matte of the head covers the chip's anchor exactly when it is occluded
    from PIL import Image
    k = occ.index(1)
    m = Image.open(OUT / f"mask_Head/mask_{k + 1:04d}.png")
    x, y = A["anchors"]["chip"]["x"][k], A["anchors"]["chip"]["y"][k]
    check("head matte is white over the occluded chip anchor", m.getpixel((int(x), int(y))) > 30000, f"frame {k + 1}")
    check("depth pass written", len(list((OUT / "depth").glob("depth_*.exr"))) == 30)
    # camera export: an AE-style pinhole (position, point of interest, roll, zoom) re-projects the AE-space points onto x, y
    C, W, H = A["camera"], A["res"][0], A["res"][1]
    worst = 0
    for i in range(30):
        p, q, z = C["position"][i], C["poi"][i], C["zoom"][i]
        f = [q[j] - p[j] for j in range(3)]; fl = math.sqrt(sum(v * v for v in f)); f = [v / fl for v in f]
        r0 = [f[1] * 0 - f[2] * -1, f[2] * 0 - f[0] * 0, f[0] * -1 - f[1] * 0]; rl = math.sqrt(sum(v * v for v in r0)); r0 = [v / rl for v in r0]
        u0 = [r0[1] * f[2] - r0[2] * f[1], r0[2] * f[0] - r0[0] * f[2], r0[0] * f[1] - r0[1] * f[0]]
        for n, d in A["anchors"].items():
            w = d["world"][i]; v = [w[j] - p[j] for j in range(3)]
            dz = sum(v[j] * f[j] for j in range(3))
            sx = W / 2 + z * sum(v[j] * r0[j] for j in range(3)) / dz
            sy = H / 2 - z * sum(v[j] * u0[j] for j in range(3)) / dz
            worst = max(worst, math.hypot(sx - d["x"][i], sy - d["y"][i]))
    check("camera export re-projects the anchors (pinhole, no roll)", worst < 0.01 and max(abs(r) for r in C["roll"]) < 1e-6, f"max {worst:.5f} px")
    zoom = W * 40 / 36   # lens 40 mm, 36 mm sensor fitted to the width
    check("zoom = width x lens / sensor", abs(C["zoom"][0] - zoom) < 0.01, f"{C['zoom'][0]} vs {zoom:.3f}")
    # GLB bounds: the exported scene against the objects' known placement at frame 1
    lo, hi = B3.glb_bounds(OUT / "scene.glb")
    check("GLB bounds read (ball at x = -2.2 m on frame 1)", abs(lo[0] - (-2.45)) < 0.01, f"min x {lo[0]:.3f}")
    # the other way to anchor, measured on the same frames: a bounding-box centre recomputed each frame
    b = A["anchors"]["head_label"]
    drift = max(math.hypot(b["qa_bbox_center"][i][0] - b["qa_rest_center"][i][0], b["qa_bbox_center"][i][1] - b["qa_rest_center"][i][1]) for i in range(30))
    print(f"INFO bounding-box-centre anchor on the spinning head slides up to {drift:.2f} px at {W} px wide (ours: the point stays on the object)")
    return A


def ae_checks(A, bridge):
    import ss_motion_mcp as M
    if bridge:
        M.INBOX, M.OUTBOX = pathlib.Path(bridge) / "inbox", pathlib.Path(bridge) / "outbox"
    for _ in range(120):   # After Effects is shared: wait for another session's job to clear
        if not list(M.INBOX.glob("*.jsx")):
            break
        time.sleep(1)
    comp = "_P8_TEST"
    M.run_jsx(f'var c = app.project.items.addComp("{comp}", 960, 540, 1, 1, 30); c.bgColor = [0.16, 0.17, 0.2];'
              'var s = c.layers.addShape(); s.name = "Dot"; var v = s.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");'
              'v.addProperty("ADBE Vector Shape - Ellipse").property("ADBE Vector Ellipse Size").setValue([8, 8]);'
              'v.addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue([0, 1, 1]);'
              's.property("ADBE Transform Group").property("ADBE Anchor Point").setValue([0, 0]);'
              'var t = c.layers.addText("Agent"); t.name = "Label"; return "ok";', includes=())
    try:
        msg = M.t_import_3d(str(OUT), comp=comp, name="T16", pins=[{"layer": "Dot", "anchor": "head_label", "dx": 30},
                                                                     {"layer": "Label", "anchor": "chip", "dy": -20, "behind": "Head", "hide": False}])
        check("import_3d with pins", "pinned" in msg and "matched camera" in msg, msg.splitlines()[0])
        js = "var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === '" + comp + "') c = app.project.item(i);\n" + \
             "var A = " + json.dumps({n: {"x": d["x"], "y": d["y"]} for n, d in A["anchors"].items()}) + ", worst = 0;\n" + \
             """for (var n in A) { var P = c.layers.addNull(); P.property("ADBE Transform Group").property("ADBE Position").expression = 'thisComp.layer("T16 @' + n + ' 3D").toComp([50,50,0])';
  for (var i = 0; i < 30; i++) { var v = P.property("ADBE Transform Group").property("ADBE Position").valueAtTime(i / 30, false);
    worst = Math.max(worst, Math.sqrt(Math.pow(v[0] - A[n].x[i], 2) + Math.pow(v[1] - A[n].y[i], 2))); }
  P.remove(); }
c.layer("Label").enabled = false;
var d = new Folder(Folder.temp.fsName + "/mdna_p8"); d.create();
for (var f = 0; f < 30; f += 3) c.saveFrameToPng(f / 30, new File(d.fsName + "/f" + f + ".png"));
return worst + "|" + d.fsName;"""
        worst, d = M.run_jsx(js, includes=()).split("|")
        check("AE's projection of the matched camera = Blender's anchors", float(worst) < 0.01, f"max {float(worst):.5f} px")
        time.sleep(2)
        import numpy as np
        from PIL import Image
        errs = []
        for f in range(0, 30, 3):
            a = np.asarray(Image.open(pathlib.Path(d) / f"f{f}.png").convert("RGB")).astype(float) / 255
            w = np.clip(np.minimum(a[..., 1], a[..., 2]) - a[..., 0], 0, 1)   # the cyan AE dot
            x, y = A["anchors"]["head_label"]["x"][f] + 30, A["anchors"]["head_label"]["y"][f]
            y0, x0 = int(y), int(x); win = w[y0 - 12:y0 + 13, x0 - 12:x0 + 13]; gy, gx = np.mgrid[y0 - 12:y0 + 13, x0 - 12:x0 + 13]
            errs.append(math.hypot((gx * win).sum() / win.sum() + .5 - x, (gy * win).sum() / win.sum() + .5 - y))
        check("a pinned AE layer follows the object within 1 px (rendered frames)", max(errs) < 1.0, f"max {max(errs):.3f} px")
        # re-pinning drops what the earlier pin set (scale expression, track matte, opacity source)
        r = M.run_jsx("var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === '" + comp + "') c = app.project.item(i);\n" +
                      """SS3D.pin(c, "Label", "T16", "head_label", {scale: true});
SS3D.pin(c, "Label", "T16", "antenna_tag", {mode: "3d"});
var L = c.layer("Label"), T = L.property("ADBE Transform Group"), bad = [];
var props = [T.property("ADBE Position"), T.property("ADBE Scale"), T.property("ADBE Opacity")];
for (var i = 0; i < props.length; i++) { props[i].valueAtTime(0.5, false); if (props[i].expressionError) bad.push(props[i].name + ": " + props[i].expressionError); }
if (T.property("ADBE Scale").expression !== "") bad.push("scale expression left");
if (L.hasTrackMatte) bad.push("track matte left");
if (T.property("ADBE Opacity").expression.indexOf("antenna_tag") < 0) bad.push("opacity follows the old anchor");
return bad.length ? bad.join("; ") : "clean";""", includes=("ss_3d.jsx",))
        check("re-pinning a layer leaves no stale expression or matte", r.strip() == "clean", r.strip())
        msg = M.t_add_model(str(OUT / "scene.glb"), comp=comp, name="Scene", move="orbit", angle=50, ease="Surge", frames=29,
                            distance=6.5, height=1.4, azimuth=-20, lens=40, target=[0, 0, 0.1])
        check("add_model in Advanced 3D", "ADBE Calder" in msg, msg.splitlines()[0])
        js = "var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name === '" + comp + "') c = app.project.item(i);\n" + \
             "c.layer('T16 CAMERA').enabled = false; var A = " + json.dumps({n: {"x": d["x"], "y": d["y"], "w": d["world"]} for n, d in A["anchors"].items()}) + ", worst = 0;\n" + \
             """var N = c.layers.addNull(); N.threeDLayer = true; N.name = "_w"; var P = c.layers.addNull();
P.property("ADBE Transform Group").property("ADBE Position").expression = 'thisComp.layer("_w").toComp(thisComp.layer("_w").anchorPoint)';
for (var n in A) for (var i = 0; i < 30; i++) { N.property("ADBE Transform Group").property("ADBE Position").setValue(A[n].w[i]);
  var v = P.property("ADBE Transform Group").property("ADBE Position").valueAtTime(i / 30, false);
  worst = Math.max(worst, Math.sqrt(Math.pow(v[0] - A[n].x[i], 2) + Math.pow(v[1] - A[n].y[i], 2))); }
P.remove(); N.remove(); return worst;"""
        worst = float(M.run_jsx(js, includes=()))
        check("add_model's orbit rig (null + camera, Surge) = Blender's camera", worst < 0.01, f"max {worst:.5f} px")
    finally:
        M.run_jsx(f"""for (var i = app.project.numItems; i >= 1; i--) {{ var it = app.project.item(i);
  if (it.name === "{comp}") it.remove(); }}
for (var i = app.project.numItems; i >= 1; i--) {{ if (i > app.project.numItems) continue; var it = app.project.item(i);   // only what this test imported: files from its own render
  if (it instanceof FootageItem && it.file && it.file.fsName.replace(/\\\\/g, "/").indexOf("blender/out/t16_anchors_3d/") >= 0 && it.usedIn.length === 0) it.remove();
  else if (it instanceof FootageItem && it.file && it.file.fsName.replace(/\\\\/g, "/").indexOf("platforms/assets/hdri/") >= 0 && it.usedIn.length === 0) it.remove(); }}   // add_model's HDRI
for (var i = app.project.numItems; i >= 1; i--) {{ var it = app.project.item(i); if (it instanceof FolderItem && (it.name === "3D models" || it.name === "3D · T16") && it.numItems === 0) it.remove(); }}
return "removed";""", includes=())


if __name__ == "__main__":
    A = blender_checks()
    if "--ae" in sys.argv:
        br = sys.argv[sys.argv.index("--bridge") + 1] if "--bridge" in sys.argv else None
        ae_checks(A, br)
    bad = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed")
    sys.exit(1 if bad else 0)
