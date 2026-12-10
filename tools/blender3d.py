"""Motion DNA 3D: runs Blender in the background on a scene spec (research/platforms/blender/mdna_3d.py: look-dev presets,
camera rigs on token curves, RGBA + depth + mask passes, per-object anchors and the camera for After Effects) and
measures how exactly the anchors sit on the render.

  python tools/blender3d.py render scene.json [--frames 1-12] [--still 30]
  python tools/blender3d.py pin-error <out_dir>      with "markers" in the spec: the anchors against the magenta marker
                                                    spheres found in the rendered frames (px, per anchor and frame)
  python tools/blender3d.py which                   the Blender this machine uses

Blender is found from MDNA_BLENDER, the PATH, then the usual install folders (Windows Program Files, macOS
Applications, Linux /usr/bin and snap); nothing is installed. Needs Blender 4.2+ (tested on 5.0).
"""
import glob
import json
import os
import pathlib
import shutil
import subprocess
import sys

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
        raise FileNotFoundError("Blender not found: install it (blender.org, 4.2 or newer) or set MDNA_BLENDER to blender.exe / Blender")
    return found[0]


def render(spec_path, frames=None, still=None, timeout=3600, no_render=False):
    """Runs the spec in a background Blender; returns the runner's summary (out, frames, seconds, anchors, passes)."""
    cmd = [find_blender(), "-b", "--factory-startup", "-P", str(RUNNER), "--", str(pathlib.Path(spec_path).resolve())]
    if frames:
        cmd += ["--frames", str(frames)]
    if still is not None:
        cmd += ["--still", str(int(still))]
    if no_render:
        cmd += ["--no-render"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    lines = [ln for ln in (p.stdout or "").splitlines() if ln.startswith("MDNA3D ")]
    if p.returncode != 0 or not lines:
        tail = "\n".join(((p.stdout or "") + (p.stderr or "")).splitlines()[-25:])
        raise RuntimeError(f"Blender failed (exit {p.returncode}):\n{tail}")
    return json.loads(lines[-1][len("MDNA3D "):])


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
    else:
        sys.exit(__doc__)
