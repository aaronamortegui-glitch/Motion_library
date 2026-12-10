"""Extracts the centre line of each strand of the Motion DNA mark, so the exact shape can be drawn on along its own
path (the logo manual's "Stroke build": a stroke along the centre line under a matte of the piece) in code or in AE.

The mark itself is not changed: each piece of assets/brand/motion_dna_mark_parts.svg is rendered alone, thinned to a
one-pixel skeleton (OpenCV), ordered from the bottom-left end to the top-right end, smoothed, and written with the
widest half-width of the piece (the stroke that reveals it must cover it) to assets/brand/motion_dna_mark_centerlines.json.

Usage: python research/loaders/centerlines.py   (needs playwright, opencv, numpy)
"""
import json
import pathlib
import re
from collections import deque

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "assets/brand/motion_dna_mark_parts.svg"
OUT = ROOT / "assets/brand/motion_dna_mark_centerlines.json"
K = 2   # render scale


def render_parts(svg):
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    w, h = int(vb[2] * K), int(vb[3] * K)
    ids = re.findall(r'<g id="([^"]+)"', svg)
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": w, "height": h})
        for pid in ids:
            # keep only this piece, black on white
            only = re.sub(r'<g id="(?!%s")[^"]+"[\s\S]*?</g>' % re.escape(pid), "", svg)
            only = re.sub(r'fill="#[0-9A-Fa-f]{6}"', 'fill="#000"', only)
            only = re.sub(r'width="[^"]+" height="[^"]+"', f'width="{w}" height="{h}"', only, count=1)
            pg.set_content(f'<html><body style="margin:0;background:#fff">{only}</body></html>')
            png = pg.screenshot(clip={"x": 0, "y": 0, "width": w, "height": h})
            img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
            out[pid] = (img < 128).astype(np.uint8) * 255
        b.close()
    return vb, out


def thinning(mask):
    """Zhang-Suen thinning (vectorised): a 1-pixel skeleton of a binary mask."""
    img = (mask > 0).astype(np.uint8)
    while True:
        changed = False
        for step in (0, 1):
            p = np.pad(img, 1)
            P2, P3, P4, P5 = p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:], p[2:, 2:]
            P6, P7, P8, P9 = p[2:, 1:-1], p[2:, :-2], p[1:-1, :-2], p[:-2, :-2]
            nbr = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(n.astype(int) for n in nbr)
            A = sum(((nbr[i] == 0) & (nbr[(i + 1) % 8] == 1)).astype(int) for i in range(8))
            c = (P2 * P4 * P6 == 0) & (P4 * P6 * P8 == 0) if step == 0 else (P2 * P4 * P8 == 0) & (P2 * P6 * P8 == 0)
            kill = (img == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            if kill.any():
                img[kill] = 0; changed = True
        if not changed:
            return img * 255


def longest_path(skel):
    ys, xs = np.nonzero(skel)
    pts = set(zip(ys.tolist(), xs.tolist()))
    nb = lambda p: [(p[0] + dy, p[1] + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy or dx) and (p[0] + dy, p[1] + dx) in pts]
    def bfs(start):
        prev = {start: None}; q = deque([start]); last = start
        while q:
            cur = q.popleft(); last = cur
            for n in nb(cur):
                if n not in prev: prev[n] = cur; q.append(n)
        return last, prev
    a, _ = bfs(next(iter(pts)))
    b, prev = bfs(a)
    path = []; cur = b
    while cur is not None: path.append(cur); cur = prev[cur]
    return path   # (y, x) from b to a


def main():
    svg = SRC.read_text(encoding="utf-8")
    vb, masks = render_parts(svg)
    result = {"source": "assets/brand/motion_dna_mark_parts.svg", "viewBox": vb,
              "note": "Centre lines of the mark's pieces in its viewBox units, ordered bottom-left → top-right; "
                      "halfWidth is the widest half-thickness of the piece. Made by research/loaders/centerlines.py; "
                      "the mark's shape is unchanged.", "pieces": {}}
    for pid, m in masks.items():
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        ys, xs = np.nonzero(m); y0, y1, x0, x1 = ys.min() - 2, ys.max() + 3, xs.min() - 2, xs.max() + 3
        crop = m[y0:y1, x0:x1]                                   # thin only the piece's own box (much faster)
        path = longest_path(thinning(crop))
        dist = cv2.distanceTransform(crop, cv2.DIST_L2, 5)
        pts = np.array([[x + x0, y + y0] for y, x in path], float)
        # smooth and resample every ~6 px
        if len(pts) > 9:
            ker = np.ones(9) / 9
            pts = np.stack([np.convolve(np.pad(pts[:, i], 4, mode="edge"), ker, mode="valid") for i in (0, 1)], 1)
        step = max(1, len(pts) // max(8, len(pts) // 6))
        pts = pts[::step]
        if (pts[0][1] - pts[0][0]) < (pts[-1][1] - pts[-1][0]):   # start at the bottom-left end
            pts = pts[::-1]
        to_svg = lambda p: [round(p[0] / K + vb[0], 2), round(p[1] / K + vb[1], 2)]
        result["pieces"][pid] = {"points": [to_svg(p) for p in pts], "halfWidth": round(float(dist.max()) / K, 2),
                                 "length": round(float(np.sum(np.hypot(*np.diff(pts, axis=0).T))) / K, 1)}
        print(f"{pid:10} {len(pts):4} points, half width {result['pieces'][pid]['halfWidth']}, length {result['pieces'][pid]['length']}")
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print("->", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
