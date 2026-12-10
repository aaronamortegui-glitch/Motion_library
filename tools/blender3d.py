"""Motion DNA 3D: runs Blender in the background on a scene spec (research/platforms/blender/mdna_3d.py: look-dev presets,
camera rigs on token curves, RGBA + depth + mask passes, per-object anchors and the camera for After Effects) and
measures how exactly the anchors sit on the render.

  python tools/blender3d.py render scene.json [--frames 1-12] [--still 30]
  python tools/blender3d.py pin-error <out_dir>      with "markers" in the spec: the anchors against the magenta marker
                                                    spheres found in the rendered frames (px, per anchor and frame)
  python tools/blender3d.py pin-compare <out_dir> [width]  the same, next to a per-part bounding-box anchor (MotionMaxxing X's
                                                    way), with mean / p95 / max and the frames a label would sit on a hidden part
  python tools/blender3d.py pin-visibility <out_dir>  the Visible flag against the markers seen in the render
  python tools/blender3d.py which                   the Blender this machine uses

Blender is found from MDNA_BLENDER, the PATH, then the usual install folders (Windows Program Files, macOS
Applications, Linux /usr/bin and snap); nothing is installed. Needs Blender 5.0+ (mdna_3d.py checks and says so).
"""
import glob
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNNER = ROOT / "research/platforms/blender/mdna_3d.py"


def find_blender():
    env = os.environ.get("MDNA_BLENDER")
    if env and pathlib.Path(env).exists():
        return env
    w = shutil.which("blender")
    if w:
        return w
    pats = [r"C:\Program Files\Blender Foundation\Blender *\blender.exe",
            os.path.expanduser(r"~\AppData\Local\Programs\Blender Foundation\Blender *\blender.exe"),
            "/Applications/Blender*.app/Contents/MacOS/Blender", os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender"),
            "/usr/bin/blender", "/snap/bin/blender", "/usr/local/bin/blender"]
    found = []
    for p in pats:
        found += glob.glob(p)

    def ver(p):   # newest version first ("Blender 5.0" > "Blender 4.2")
        import re
        m = re.search(r"Blender[ -]?(\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    found.sort(key=ver, reverse=True)
    if not found:
        raise FileNotFoundError("Blender not found: install it (blender.org, 5.0 or newer) or set MDNA_BLENDER to blender.exe / Blender")
    return found[0]


def render(spec_path, frames=None, still=None, timeout=3600, no_render=False):
    """Runs the spec in a background Blender; returns the runner's summary (out, frames, seconds, anchors, passes)."""
    cmd = _cmd(spec_path, frames, still)
    if no_render:
        cmd += ["--no-render"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    lines = [ln for ln in (p.stdout or "").splitlines() if ln.startswith("MDNA3D ")]
    if p.returncode != 0 or not lines:
        tail = "\n".join(((p.stdout or "") + (p.stderr or "")).splitlines()[-25:])
        raise RuntimeError(f"Blender failed (exit {p.returncode}):\n{tail}")
    return json.loads(lines[-1][len("MDNA3D "):])


JOBS = ROOT / "renders" / "3d" / "_jobs"   # render_3d jobs started with wait=False: <job>.json + <job>.log


def _cmd(spec_path, frames=None, still=None):
    cmd = [find_blender(), "-b", "--factory-startup", "-P", str(RUNNER), "--", str(pathlib.Path(spec_path).resolve())]
    if frames:
        cmd += ["--frames", str(frames)]
    if still is not None:
        cmd += ["--still", str(int(still))]
    return cmd


def start(spec_path, frames=None, still=None):
    """Starts the render in the background and returns at once: {"job", "log"}; status(job) follows it."""
    JOBS.mkdir(parents=True, exist_ok=True)
    job = f"{time.strftime('%Y%m%d_%H%M%S')}_{pathlib.Path(spec_path).stem}"
    log = JOBS / f"{job}.log"
    kw = {}
    if sys.platform == "win32":
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    with open(log, "w", encoding="utf-8") as f:
        p = subprocess.Popen(_cmd(spec_path, frames, still), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    (JOBS / f"{job}.json").write_text(json.dumps({"job": job, "pid": p.pid, "spec": str(spec_path), "t0": time.time()}), encoding="utf-8")
    return {"job": job, "log": str(log), "pid": p.pid}


def _pid_alive(pid):
    if sys.platform == "win32":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0); return True
    except OSError:
        return False


def status(job):
    """running | done | failed, with the frames written so far (Blender prints 'Saved:' per file) and the summary."""
    meta = json.loads((JOBS / f"{job}.json").read_text(encoding="utf-8"))
    text = (JOBS / f"{job}.log").read_text(encoding="utf-8", errors="replace")
    done = [ln for ln in text.splitlines() if ln.startswith("MDNA3D ")]
    st = {"job": job, "elapsed_s": round(time.time() - meta["t0"]), "frames_written": text.count("Saved:")}
    if done:
        st.update(state="done", summary=json.loads(done[-1][len("MDNA3D "):]))
    elif _pid_alive(meta["pid"]):
        st["state"] = "running"
    else:
        st.update(state="failed", tail="\n".join(text.splitlines()[-25:]))
    return st


def glb_bounds(path):
    """World bounding box of a GLB's meshes (glTF axes: Y up), from the accessors' min/max and the node transforms.
    After Effects centres a model on this box when it imports it, so add_model shifts the layer back by its centre."""
    import math
    import struct
    data = pathlib.Path(path).read_bytes()
    if data[:4] != b"glTF":
        raise ValueError(f"{path}: not a binary glTF (.glb)")
    n = struct.unpack_from("<I", data, 12)[0]
    g = json.loads(data[20:20 + n].decode("utf-8"))

    def mat(node):
        if "matrix" in node:
            m = node["matrix"]
            return [[m[c * 4 + r] for c in range(4)] for r in range(4)]   # column-major
        t = node.get("translation", [0, 0, 0]); s = node.get("scale", [1, 1, 1]); x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
             [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
             [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        return [[R[r][0] * s[0], R[r][1] * s[1], R[r][2] * s[2], t[r]] for r in range(3)] + [[0, 0, 0, 1]]

    def mul(a, b):
        return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]
    lo, hi = [math.inf] * 3, [-math.inf] * 3

    def walk(i, M):
        node = g["nodes"][i]; M = mul(M, mat(node))
        if "mesh" in node:
            for pr in g["meshes"][node["mesh"]]["primitives"]:
                acc = g["accessors"][pr["attributes"]["POSITION"]]
                a, b = acc["min"], acc["max"]
                for cx in (a[0], b[0]):
                    for cy in (a[1], b[1]):
                        for cz in (a[2], b[2]):
                            p = [sum(M[r][k] * v for k, v in enumerate((cx, cy, cz, 1))) for r in range(3)]
                            for j in range(3):
                                lo[j] = min(lo[j], p[j]); hi[j] = max(hi[j], p[j])
        for ch in node.get("children", []):
            walk(ch, M)
    I = [[float(r == c) for c in range(4)] for r in range(4)]
    for i in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(i, I)
    return lo, hi


def glb_center_blender(path):
    """The GLB's bounding-box centre in Blender axes (Z up, metres): glTF (x, y, z) -> (x, -z, y)."""
    lo, hi = glb_bounds(path)
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]
    return [c[0], -c[2], c[1]]


def marker_centroids(png, min_px=3):
    """Centroids (x, y, px count) of the magenta marker blobs in an RGBA frame, sub-pixel, weighted by magenta and alpha."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert("RGBA")).astype(np.float32) / 255
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    w = np.clip(np.minimum(r, b) - g, 0, 1) * al   # the markers are unlit magenta; scenes keep magenta for them
    mask = w > 0.25
    from collections import deque
    seen = np.zeros_like(mask)
    H, W = mask.shape
    blobs = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        q, pts = deque([(y0, x0)]), []
        seen[y0, x0] = True
        while q:
            y, x = q.popleft(); pts.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True; q.append((yy, xx))
        if len(pts) < min_px:
            continue
        ys, xs = np.array(pts).T
        # weight over a 2 px dilation of the blob, so the anti-aliased rim counts (sub-pixel)
        y1, y2, x1, x2 = max(ys.min() - 2, 0), min(ys.max() + 3, H), max(xs.min() - 2, 0), min(xs.max() + 3, W)
        ww = w[y1:y2, x1:x2]
        gy, gx = np.mgrid[y1:y2, x1:x2]
        s = ww.sum()
        blobs.append((float((gx * ww).sum() / s + 0.5), float((gy * ww).sum() / s + 0.5), len(pts)))   # pixel centres at +0.5
    return blobs


def pin_error(out_dir):
    """Every visible anchor against the nearest marker blob in its frame: max / mean error in px, per anchor."""
    out = pathlib.Path(out_dir)
    A = json.loads((out / "anchors.json").read_text(encoding="utf-8"))
    spec = json.loads((out / "scene_used.json").read_text(encoding="utf-8"))
    rm = float(spec.get("markers") or 0)
    if not rm:
        raise ValueError("pin-error needs a render with \"markers\" in its spec")
    f0 = A["frames"][0]
    rep, partial = {}, {}
    for png in sorted((out / "beauty").glob("frame_*.png")):
        fr = int(png.stem.split("_")[-1]); k = fr - f0
        blobs = marker_centroids(png)
        for name, d in A["anchors"].items():
            if k < 0 or k >= len(d["x"]) or not d["visible"][k]:
                continue
            x, y = d["x"][k], d["y"][k]
            near = min(blobs, key=lambda b: (b[0] - x) ** 2 + (b[1] - y) ** 2) if blobs else None
            if near is None:   # a visible anchor with no marker at all is a failure: count it as off by the frame size
                rep.setdefault(name, []).append((fr, float(max(A["res"]))))
                continue
            bx, by, n = near
            # a marker cut by an occluding edge has a shifted centroid: count it apart (the anchor itself is fine)
            r_px = rm * A["camera"]["zoom"][k] / max(d["depth"][k], 1e-6)
            if n < 0.7 * 3.14159 * r_px * r_px and ((bx - x) ** 2 + (by - y) ** 2) ** 0.5 < r_px:
                partial[name] = partial.get(name, 0) + 1
                continue
            e = ((bx - x) ** 2 + (by - y) ** 2) ** 0.5
            rep.setdefault(name, []).append((fr, round(e, 3)))
    summary = {n: {"frames": len(v), "max_px": max(e for _, e in v), "mean_px": round(sum(e for _, e in v) / len(v), 3),
                   "partly_hidden_frames": partial.get(n, 0)} for n, v in rep.items()}
    return {"anchors": summary, "per_frame": rep}


def _stats(v):
    v = sorted(v)
    if not v:
        return {"frames": 0}
    p95 = v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))]
    return {"frames": len(v), "mean_px": round(sum(v) / len(v), 3), "p95_px": round(p95, 3), "max_px": round(v[-1], 3)}


def pin_compare(out_dir, deliver_width=None):
    """Our anchors against a per-part bounding-box anchor (how MotionMaxxing X anchors an object: the centre of its
    meshes' world bounding box, recomputed each frame, pinned with a fixed offset; labels never hide), both measured on
    the magenta markers of a "markers" render. The bounding-box anchor's offset is calibrated so it sits exactly on the
    marker at the first measured frame. Needs a character scene (anchors on named parts).
    deliver_width: report px at that width (a QA render at 2x with small markers keeps the marker's own bias small)."""
    out = pathlib.Path(out_dir)
    A = json.loads((out / "anchors.json").read_text(encoding="utf-8"))
    pe = pin_error(out)
    f0, rep = A["frames"][0], {}
    blobs = {int(p.stem.split("_")[-1]): marker_centroids(p) for p in sorted((out / "beauty").glob("frame_*.png"))}
    ours_all, bb_all, shown_hidden, total = [], [], 0, 0
    for name, d in A["anchors"].items():
        ours = [e for _, e in pe["per_frame"].get(name, [])]
        bb, off = [], None
        for fr, e in pe["per_frame"].get(name, []):   # the same frames ours is measured on (marker fully visible)
            k = fr - f0
            if "qa_part_bbox" not in d:
                break
            x, y = d["x"][k], d["y"][k]
            if not blobs.get(fr):   # visible anchor without a blob: pin_error already counts it at its worst
                continue
            bx, by, _ = min(blobs[fr], key=lambda b: (b[0] - x) ** 2 + (b[1] - y) ** 2)
            px, py = d["qa_part_bbox"][k]
            if off is None:
                off = (bx - px, by - py)
            bb.append(((px + off[0] - bx) ** 2 + (py + off[1] - by) ** 2) ** 0.5)
        hidden = sum(1 for k in range(len(d["x"])) if d["in_frame"][k] and d["occluded"][k])
        if deliver_width:
            k_ = deliver_width / A["res"][0]; ours = [e * k_ for e in ours]; bb = [e * k_ for e in bb]
        rep[name] = {"ours": _stats(ours), "bbox_anchor": _stats(bb), "frames_part_hidden": hidden}   # a bbox label shows there
        ours_all += ours; bb_all += bb; shown_hidden += hidden; total += len(d["x"])
    return {"anchors": rep, "all": {"ours": _stats(ours_all), "bbox_anchor": _stats(bb_all),
                                    "label_frames": total, "frames_part_hidden": shown_hidden}}


def pin_visibility(out_dir):
    """Our Visible flag against the render itself (a normal "markers" render, the object still seen): frames where the
    flag says visible but no marker shows, and frames where it says hidden but the whole marker shows."""
    out = pathlib.Path(out_dir)
    A = json.loads((out / "anchors.json").read_text(encoding="utf-8"))
    rm = float(json.loads((out / "scene_used.json").read_text(encoding="utf-8")).get("markers") or 0)
    f0, rep, tot = A["frames"][0], {}, [0, 0, 0]
    for p in sorted((out / "beauty").glob("frame_*.png")):
        fr = int(p.stem.split("_")[-1]); k = fr - f0; bl = marker_centroids(p)
        for name, d in A["anchors"].items():
            if not d["in_frame"][k]:
                continue
            r = rm * A["camera"]["zoom"][k] / max(d["depth"][k], 1e-6)
            near = [b for b in bl if ((b[0] - d["x"][k]) ** 2 + (b[1] - d["y"][k]) ** 2) ** 0.5 < r]
            full = bool(near) and near[0][2] >= 0.7 * math.pi * r * r
            e = rep.setdefault(name, {"label_frames": 0, "shown_without_marker": 0, "hidden_with_full_marker": 0})
            e["label_frames"] += 1; tot[0] += 1
            if d["visible"][k] and not near:
                e["shown_without_marker"] += 1; tot[1] += 1
            if not d["visible"][k] and full:
                e["hidden_with_full_marker"] += 1; tot[2] += 1
    return {"anchors": rep, "all": {"label_frames": tot[0], "shown_without_marker": tot[1], "hidden_with_full_marker": tot[2]}}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "which":
        print(find_blender())
    elif cmd == "render":
        import argparse
        ap = argparse.ArgumentParser(); ap.add_argument("spec"); ap.add_argument("--frames"); ap.add_argument("--still", type=int)
        o = ap.parse_args(sys.argv[2:])
        print(json.dumps(render(o.spec, o.frames, o.still), indent=1))
    elif cmd == "pin-error":
        r = pin_error(sys.argv[2])
        print(json.dumps(r["anchors"], indent=1))
    elif cmd == "pin-compare":
        print(json.dumps(pin_compare(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None), indent=1))
    elif cmd == "pin-visibility":
        print(json.dumps(pin_visibility(sys.argv[2]), indent=1))
    else:
        sys.exit(__doc__)
