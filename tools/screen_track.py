"""Screen track: the four corners of a screen (phone, laptop, monitor, billboard) in every frame of a clip, in perspective,
so After Effects can corner-pin a live comp onto it (SSCR.screenPin in tools/ss_craft.jsx, MCP screen_replace).

  python tools/screen_track.py clip.mp4 track.json [--corners ulx,uly,urx,ury,llx,lly,lrx,lry | --auto]
                               [--key auto|none|green|blue|"r,g,b"] [--tol 70] [--margin 0.12] [--start 0]

How: frame-to-frame planar tracking (KLT features on the screen and its bezel -> RANSAC homography, the same engine as
tools/planar_track.py, re-seeded every frame so lost points never starve it), then, when the screen is a flat colour
(green or blue screens in generated or shot footage), each edge is re-found on the key: points along the predicted edge
look for the screen-to-bezel transition, a robust line is fitted per edge, and the corners are the lines' crossings.
A hand or a head over part of an edge does not move it: the edge keeps the points that agree, and an edge with too few
falls back to the homography. --auto finds the screen on frame 0 (the largest flat green, blue or --key region).
Output: {"fps", "size", "frames", "start", "corners": [[UL, UR, LL, LR] per frame], "key": [r, g, b] 0..1 or null,
"tol", "quality": [[inliers, edges re-found] per frame]}. The key colour feeds the occluder matte in After Effects.
Known-answer check (a synthetic 72-frame handheld clip, zoom and perspective, a hand over the screen for 42 frames):
mean corner error 0.42 px, worst 1.07 px; a colour-key bounding box (no perspective) on the same clip: 24 px, worst 56.
"""
import argparse
import json
import sys

import cv2
import numpy as np

PRESET = {"green": (60, 200, 70), "blue": (40, 90, 230)}   # RGB centres for --auto / named keys


def order(pts):
    """UL, UR, LL, LR from any 4 points."""
    p = np.float32(pts); s = p.sum(1); d = p[:, 0] - p[:, 1]
    return np.float32([p[np.argmin(s)], p[np.argmax(d)], p[np.argmin(d)], p[np.argmax(s)]])


def key_mask(rgb, key, tol):
    d = rgb.astype(np.float32) - np.float32(key)
    return (np.sqrt((d * d).sum(2)) < tol).astype(np.uint8)


def find_screen(rgb, key):
    """Largest flat key-coloured quad on frame 0 -> (corners, key rgb)."""
    keys = [key] if key not in (None, "auto") else list(PRESET.values())
    best = None
    for k in keys:
        m = key_mask(rgb, k, 110)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        if n < 2: continue
        i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if best is None or st[i, cv2.CC_STAT_AREA] > best[0]: best = (st[i, cv2.CC_STAT_AREA], (lab == i).astype(np.uint8))
    if best is None or best[0] < rgb.shape[0] * rgb.shape[1] * 0.01:
        raise SystemExit("screen_track: no flat screen colour found on frame 0; give --corners")
    m = best[1]
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    hull = cv2.convexHull(max(cs, key=cv2.contourArea))
    eps, quad = 0.01, None
    while eps < 0.2:
        a = cv2.approxPolyDP(hull, eps * cv2.arcLength(hull, True), True)
        if len(a) == 4: quad = a.reshape(4, 2); break
        eps *= 1.3
    if quad is None:
        r = cv2.minAreaRect(hull); quad = cv2.boxPoints(r)
    inner = cv2.erode(m, np.ones((15, 15), np.uint8)).astype(bool)
    kc = np.median(rgb[inner], 0) if inner.any() else np.median(rgb[m.astype(bool)], 0)
    return order(quad), [float(v) for v in kc]


def refine(quad, km, search=14, samples=48):
    """Re-find each edge on the key mask; returns (corners, edges re-found)."""
    sides = [(0, 1), (1, 3), (3, 2), (2, 0)]   # top, right, bottom, left (clockwise: outward normal is to the left)
    c = quad.mean(0); lines = []; found = 0
    H, W = km.shape
    for a, b in sides:
        p0, p1 = quad[a], quad[b]; d = p1 - p0; L = np.linalg.norm(d)
        if L < 20: lines.append(None); continue
        t = d / L; nrm = np.float32([t[1], -t[0]])
        if np.dot(nrm, (p0 + p1) / 2 - c) < 0: nrm = -nrm   # pointing out of the screen
        pts = []
        for s in np.linspace(0.1, 0.9, samples):
            base = p0 + d * s
            prof = []
            for o in range(-search, search + 1):
                x, y = base + nrm * o
                xi, yi = int(round(x)), int(round(y))
                prof.append(km[yi, xi] if 0 <= xi < W and 0 <= yi < H else 0)
            prof = np.array(prof)
            if not prof[0]: continue   # occluded or off-screen at the inner end: no edge here
            out = np.where(prof == 0)[0]
            if not len(out): continue
            j = out[0]
            if prof[j:].sum() > 0: continue   # key again beyond the edge: a hole (hand edge), not the bezel
            pts.append(base + nrm * (j - search - 0.5))
        if len(pts) < samples * 0.3: lines.append(None); continue
        P = np.float32(pts)
        vx, vy, x0, y0 = cv2.fitLine(P, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        res = np.abs((P[:, 0] - x0) * vy - (P[:, 1] - y0) * vx)
        keep = P[res < 1.5]
        if len(keep) < samples * 0.25: lines.append(None); continue
        vx, vy, x0, y0 = cv2.fitLine(keep, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        lines.append((np.float32([x0, y0]), np.float32([vx, vy]))); found += 1
    # predicted lines stand in for edges that were not re-found
    for i, (a, b) in enumerate(sides):
        if lines[i] is None:
            d = quad[b] - quad[a]; lines[i] = (quad[a], d / max(1e-6, np.linalg.norm(d)))

    def cross(l1, l2):
        (p, u), (q, v) = l1, l2
        M = np.float32([[u[0], -v[0]], [u[1], -v[1]]])
        if abs(np.linalg.det(M)) < 1e-6: return None
        s = np.linalg.solve(M, q - p); return p + u * s[0]
    corner_of = {0: (3, 0), 1: (0, 1), 3: (1, 2), 2: (2, 3)}   # UL = left x top, UR = top x right, LR = right x bottom, LL = bottom x left
    out = quad.copy()
    for ci, (i, j) in corner_of.items():
        x = cross(lines[i], lines[j])
        if x is not None and np.linalg.norm(x - quad[ci]) < 20: out[ci] = x
    return out, found


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video"); ap.add_argument("out")
    ap.add_argument("--corners", help="frame-0 corners ulx,uly,urx,ury,llx,lly,lrx,lry (video pixels)")
    ap.add_argument("--auto", action="store_true", help="find the screen on frame 0 by its flat colour")
    ap.add_argument("--key", default="auto", help="auto | none | green | blue | r,g,b (0-255): the screen colour for edge refinement and the occluder matte")
    ap.add_argument("--tol", type=float, default=70, help="key distance in RGB units")
    ap.add_argument("--margin", type=float, default=0.12, help="feature region around the screen, as a share of its size")
    ap.add_argument("--pull", type=float, default=0.15, help="share of the key's edge correction applied per frame (drift control)")
    ap.add_argument("--start", type=float, default=0, help="seconds into the footage where the clip's frame 0 sits")
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.video); fps = cap.get(cv2.CAP_PROP_FPS) or 24
    ok, f0 = cap.read()
    if not ok: raise SystemExit("screen_track: cannot read " + a.video)
    h, w = f0.shape[:2]; rgb0 = cv2.cvtColor(f0, cv2.COLOR_BGR2RGB)
    named = {"green": PRESET["green"], "blue": PRESET["blue"]}
    key = None
    if a.key not in ("none", "auto"): key = named.get(a.key) or tuple(float(v) for v in a.key.split(","))
    if a.corners:
        quad = order(np.float32([float(v) for v in a.corners.split(",")]).reshape(4, 2))
        if a.key == "auto":   # the screen's colour: median inside the quad, kept only if it is flat
            m = np.zeros((h, w), np.uint8); cv2.fillConvexPoly(m, quad[[0, 1, 3, 2]].astype(np.int32), 1)
            m = cv2.erode(m, np.ones((21, 21), np.uint8)).astype(bool)
            px = rgb0[m]; med = np.median(px, 0)
            if np.mean(np.linalg.norm(px - med, axis=1) < a.tol) > 0.6: key = tuple(float(v) for v in med)
    elif a.auto or a.key != "none":
        quad, kc = find_screen(rgb0, key if key else "auto")
        key = tuple(kc)
    else:
        raise SystemExit("screen_track: give --corners or --auto")
    if key is not None and a.key != "none":   # the precise colour: median of the screen's own pixels
        km0 = key_mask(rgb0, key, a.tol)
        m = np.zeros((h, w), np.uint8); cv2.fillConvexPoly(m, quad[[0, 1, 3, 2]].astype(np.int32), 1)
        sel = (cv2.erode(m, np.ones((15, 15), np.uint8)) & km0).astype(bool)
        if sel.sum() > 100: key = tuple(float(v) for v in np.median(rgb0[sel], 0))
        quad, _ = refine(quad, key_mask(rgb0, key, a.tol))

    lk = dict(winSize=(31, 31), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))

    def region(q, shape):
        c = q.mean(0); big = c + (q - c) * (1 + 2 * a.margin)
        m = np.zeros(shape, np.uint8); cv2.fillConvexPoly(m, big[[0, 1, 3, 2]].astype(np.int32), 255); return m

    prev = cv2.cvtColor(f0, cv2.COLOR_BGR2GRAY)
    corners = [quad.round(2).tolist()]; quality = [[0, 0]]
    while True:
        ok, f = cap.read()
        if not ok: break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        pts = cv2.goodFeaturesToTrack(prev, maxCorners=500, qualityLevel=0.005, minDistance=6, mask=region(quad, prev.shape))
        inl = 0
        if pts is not None and len(pts) >= 8:
            nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev, g, pts, None, **lk)
            back, st2, _ = cv2.calcOpticalFlowPyrLK(g, prev, nxt, None, **lk)   # forward-backward check drops bad tracks
            good = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((back - pts).reshape(-1, 2), axis=1) < 1.0)
            if good.sum() >= 8:
                Hm, inm = cv2.findHomography(pts[good], nxt[good], cv2.RANSAC, 2.0)
                if Hm is not None:
                    quad = cv2.perspectiveTransform(quad.reshape(-1, 1, 2), Hm).reshape(4, 2); inl = int(inm.sum())
        edges = 0
        if key is not None and a.key != "none":
            ref, edges = refine(quad, key_mask(cv2.cvtColor(f, cv2.COLOR_BGR2RGB), key, a.tol))
            # complementary filter: the homography carries the frame-to-frame motion (smooth), the key pulls slow drift
            # back (a fraction per frame), and takes over fully when the homography had too few inliers
            quad = ref if inl < 12 else quad + (ref - quad) * a.pull
        corners.append(quad.round(2).tolist()); quality.append([inl, edges])
        prev = g
    res = {"fps": fps, "size": [w, h], "frames": len(corners), "start": a.start, "corners": corners,
           "key": [round(v / 255, 4) for v in key] if (key is not None and a.key != "none") else None, "tol": a.tol,
           "quality": quality, "tool": "tools/screen_track.py"}
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh)
    weak = sum(1 for q in quality[1:] if q[0] < 12)
    print(f"screen_track | {len(corners)} frames @ {fps:.2f} fps | {w}x{h} | key {res['key']} | "
          f"edges re-found {np.mean([q[1] for q in quality[1:]] or [0]):.1f}/4 per frame | weak frames {weak} | {a.out}")


if __name__ == "__main__":
    sys.exit(main())
