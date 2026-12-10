"""Known-answer test of tools/screen_track.py: a synthetic handheld clip (a device with a flat green screen on a textured
wall, drift, rotation, push-in and a perspective tilt; a hand over the screen for 42 of 72 frames; a specular streak on
the glass) whose true screen corners are known, tracked with --auto. Passes when the mean corner error is under 1 px and
the worst under 2 px (measured 2026-12-10: 0.42 / 1.07 px; a colour-key bounding box on the same clip, printed as the baseline: 24 / 56 px). The hand is drawn antialiased with motion blur, so the key sees soft, mixed edges as in real footage.
Usage: python tools/test_screen_track.py   (CPU only, ~10 s)
"""
import json
import pathlib
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent


def hand(f, poses, brand=False):
    """Composites an open hand (palm, four fingers of different lengths, a thumb, nails, knuckle creases, side shading,
    a sleeve) over frame f, antialiased (drawn 4x larger, then reduced). poses: [(x, y, tilt deg)] averaged for motion blur.
    Colours stay off green so the key never takes the hand."""
    H, W = f.shape[:2]
    S = 4
    acc_c = np.zeros((H, W, 3), np.float32); acc_a = np.zeros((H, W), np.float32)
    skin = np.array([118, 158, 214], np.float32)          # BGR
    sleeve = np.array([179, 214, 230] if brand else [92, 88, 84], np.float32)
    for hx, hy, tilt in poses:
        x0, y0 = int(hx - 260), int(hy - 300)
        bw, bh = 520, 820
        m = np.zeros((bh * S, bw * S), np.uint8); sl = np.zeros_like(m); dark = np.zeros_like(m); nail = np.zeros_like(m)
        R = cv2.getRotationMatrix2D((0, 0), -tilt, 1.0)
        def P(x, y):   # hand space (wrist centre at 0, 0, fingers up) -> 4x box pixels
            v = R @ np.array([x, y, 1.0])
            return (int(round((hx - x0 + v[0]) * S)), int(round((hy + 120 - y0 + v[1]) * S)))
        def cap(mask, a, b, r, val=255):
            cv2.line(mask, P(*a), P(*b), val, int(2 * r * S), cv2.LINE_AA)
            cv2.circle(mask, P(*a), int(r * S), val, -1, cv2.LINE_AA); cv2.circle(mask, P(*b), int(r * S), val, -1, cv2.LINE_AA)
        # palm: a rounded block, wider at the knuckles
        th = np.linspace(0, 2 * np.pi, 72)   # a superellipse, wider at the knuckles than at the wrist
        px = np.sign(np.cos(th)) * np.abs(np.cos(th)) ** 0.6 * (80 + 6 * np.sin(th)); py = -84 + np.sign(np.sin(th)) * np.abs(np.sin(th)) ** 0.7 * 86
        cv2.fillPoly(m, [np.array([P(a, b) for a, b in zip(px, py)], np.int32)], 255, cv2.LINE_AA)
        # fingers: index, middle, ring, little (gaps between them show the scene)
        fingers = [(-60, -160, -8, 118, 19), (-20, -168, -2, 136, 20), (20, -166, 4, 126, 19), (58, -152, 11, 98, 16)]
        for bx, by, ang, ln, r in fingers:
            a = np.deg2rad(ang); tip = (bx + np.sin(a) * ln, by - np.cos(a) * ln)
            cap(m, (bx, by), tip, r)
            nx, ny = bx + np.sin(a) * (ln - 12), by - np.cos(a) * (ln - 12)
            cv2.ellipse(nail, P(nx, ny), (int(r * 0.55 * S), int(r * 0.8 * S)), -ang - tilt, 0, 360, 255, -1, cv2.LINE_AA)
            for t in (0.42, 0.72):   # knuckle creases
                cx, cy = bx + np.sin(a) * ln * t, by - np.cos(a) * ln * t
                cv2.ellipse(dark, P(cx, cy), (int(r * 0.7 * S), int(3 * S)), -ang - tilt, 200, 340, 255, int(1.6 * S), cv2.LINE_AA)
        # gaps between the fingers' roots
        for g in (-40, 0, 40):
            cv2.line(m, P(g, -190), P(g * 1.05, -150), 0, int(3 * S), cv2.LINE_AA)
        cap(m, (-72, -40), (-150, -120), 24)   # thumb, out to the side
        cv2.ellipse(nail, P(-142, -112), (int(11 * S), int(15 * S)), 45 - tilt, 0, 360, 255, -1, cv2.LINE_AA)
        cv2.ellipse(dark, P(-20, -60), (int(55 * S), int(70 * S)), -tilt, 150, 230, 255, int(2 * S), cv2.LINE_AA)   # palm line
        cap(m, (0, 10), (0, 160), 58)   # wrist and forearm
        cap(sl, (0, 120), (0, 600), 90)   # the sleeve
        m = cv2.resize(m, (bw, bh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        sl = cv2.resize(sl, (bw, bh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        dark = cv2.resize(dark, (bw, bh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        nail = cv2.resize(nail, (bw, bh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        # shading: lighter on the side the light comes from, darker toward the little finger and the edges
        xs = np.linspace(-1, 1, bw)[None, :, None]
        edge = cv2.GaussianBlur(m, (0, 0), 6)[..., None]
        col = skin[None, None, :] * (1.04 - 0.14 * xs) * (0.82 + 0.18 * np.clip(edge * 1.6, 0, 1))
        col = col * (1 - 0.25 * dark[..., None]) + (np.array([200, 205, 236], np.float32) - col) * 0.45 * nail[..., None]
        scol = sleeve[None, None, :] * (1.0 - 0.12 * xs) * np.ones((bh, bw, 1), np.float32)
        a = np.maximum(m, sl); c = np.where(sl[..., None] > 0.01, scol * sl[..., None] + col * (1 - sl[..., None]), col)
        # paste the box into the frame (clipped)
        fx0, fy0, fx1, fy1 = max(0, x0), max(0, y0), min(W, x0 + bw), min(H, y0 + bh)
        if fx1 <= fx0 or fy1 <= fy0:
            continue
        bx0, by0 = fx0 - x0, fy0 - y0
        aa = a[by0:by0 + fy1 - fy0, bx0:bx0 + fx1 - fx0]
        acc_a[fy0:fy1, fx0:fx1] += aa
        acc_c[fy0:fy1, fx0:fx1] += c[by0:by0 + fy1 - fy0, bx0:bx0 + fx1 - fx0] * aa[..., None]
    n = float(len(poses))
    A = (acc_a / n)[..., None]
    C = acc_c / np.maximum(acc_a[..., None], 1e-6)
    out = f.astype(np.float32) * (1 - A) + C * A
    return np.clip(out, 0, 255).astype(np.uint8)


def make(out, brand=False):
    """Writes out/clip.mp4 and returns the true corners per frame. brand=True draws the wall in Motion DNA's colours
    (pine and sea texture, cream and cloud dots, no greens that compete with the key): the demo clip; the test keeps
    the default colours."""
    W, H, N, FPS = 1280, 720, 72, 24
    rng = np.random.default_rng(7)
    # the world: 1600x1000 wall texture, a device, a screen
    WW, WH = 1600, 1000
    wall = (rng.random((WH // 8, WW // 8, 3)) * 255).astype(np.uint8)
    wall = cv2.resize(wall, (WW, WH), interpolation=cv2.INTER_CUBIC)
    wall = cv2.GaussianBlur(wall, (0, 0), 3)
    if brand:   # BGR: a pine-to-sea texture, dots in cream, cloud and sea
        g = wall.mean(axis=2, keepdims=True) / 255.0
        wall = (np.array([31, 33, 10]) * (1 - g) + np.array([110, 84, 25]) * g).astype(np.uint8)
        dots = [(179, 214, 230), (242, 249, 247), (128, 139, 46), (110, 84, 25)]
    else:
        wall = (wall * 0.55 + np.array([60, 70, 80]) * 0.45).astype(np.uint8)
    for i in range(140):   # posters, dots: trackable detail
        x, y = rng.integers(0, WW), rng.integers(0, WH)
        col = tuple(int(v) for v in rng.integers(0, 255, 3))
        if brand:
            col = dots[i % len(dots)]
        cv2.circle(wall, (int(x), int(y)), int(rng.integers(4, 16)), col, -1)
    scr = np.float32([[510, 290], [1090, 290], [510, 710], [1090, 710]])   # the screen
    cv2.rectangle(wall, (470, 250), (1130, 750), (28, 28, 30), -1)
    for i in range(30):   # bezel screws and texture
        cv2.circle(wall, (int(480 + i * 22), 745), 2, (90, 90, 95), -1)
        cv2.circle(wall, (int(480 + i * 22), 255), 2, (90, 90, 95), -1)
    for i in range(20):
        cv2.circle(wall, (475, int(270 + i * 24)), 2, (90, 90, 95), -1); cv2.circle(wall, (1125, int(270 + i * 24)), 2, (90, 90, 95), -1)
    cv2.rectangle(wall, (510, 290), (1090, 710), (70, 200, 60), -1)   # BGR flat green
    gy = np.linspace(0, 1, 421)[:, None, None]
    wall[290:711, 510:1091] = np.clip(wall[290:711, 510:1091] * (0.92 + 0.12 * gy), 0, 255).astype(np.uint8)

    def cam(t):   # homography world -> frame: handheld drift, slight rotation, push in, perspective tilt
        s = 0.95 + 0.12 * t
        a = np.deg2rad(4 * np.sin(t * 5.5))
        tx = 640 - s * 800 + 40 * np.sin(t * 3.1)
        ty = 360 - s * 500 + 25 * np.cos(t * 4.3)
        A = np.array([[s * np.cos(a), -s * np.sin(a), 0], [s * np.sin(a), s * np.cos(a), 0], [0, 0, 1]])
        P = np.array([[1, 0, 0], [0, 1, 0], [0.00012 * np.sin(t * 2), 0.00008 * t, 1]])
        Tm = np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1]])
        C = np.array([[1, 0, -800], [0, 1, -500], [0, 0, 1]]); Ci = np.array([[1, 0, 800], [0, 1, 500], [0, 0, 1]])
        return Tm @ Ci @ P @ C @ A

    vw = cv2.VideoWriter(str(out / "clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    truth = []
    for k in range(N):
        t = k / N
        Hm = cam(t)
        f = cv2.warpPerspective(wall, Hm, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        c = cv2.perspectiveTransform(scr.reshape(-1, 1, 2), Hm).reshape(4, 2)
        truth.append(c.round(2).tolist())
        # specular streak on the glass (stays on the screen plane)
        streak = np.zeros((H, W), np.uint8)
        poly = cv2.perspectiveTransform(np.float32([[700, 290], [800, 290], [620, 710], [520, 710]]).reshape(-1, 1, 2), Hm).astype(np.int32)
        cv2.fillPoly(streak, [poly], 60); f = cv2.add(f, cv2.merge([streak, streak, streak]))
        # a hand (skin ellipse + fingers) crossing the lower right of the screen, frames 18-60, in front of everything
        if 18 <= k <= 60:
            def pos(kk):
                u = (kk - 18) / 42
                return 1250 - 700 * u, 560 - 110 * np.sin(u * np.pi), -20 + 8 * np.sin(u * np.pi)
            f = hand(f, [pos(k + d) for d in (-0.25, -0.125, 0, 0.125, 0.25)], brand)   # a 180-degree shutter: motion blur
        f = cv2.GaussianBlur(f, (0, 0), 0.6)
        vw.write(f)
    vw.release()

    return truth


def bbox_baseline(clip, truth):
    """The corners a colour-key bounding box gives (the screen's hue, its streak closed, the largest blob): what a
    tracker without perspective or occlusion handling reports. Per-corner error in px, frames x 4."""
    cap = cv2.VideoCapture(str(clip)); errs = []
    for k in range(len(truth)):
        ok, f = cap.read()
        if not ok:
            break
        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        m = cv2.inRange(hsv, (45, 60, 60), (75, 255, 255))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        x0, y0, w, h = st[i, :4]
        box = np.float32([[x0, y0], [x0 + w, y0], [x0, y0 + h], [x0 + w, y0 + h]])
        errs.append(np.linalg.norm(box - truth[k], axis=1))
    return np.array(errs)


def main():
    out = pathlib.Path(tempfile.mkdtemp())
    truth = np.float32(make(out))
    r = subprocess.run([sys.executable, str(ROOT / "tools/screen_track.py"), str(out / "clip.mp4"), str(out / "track.json"), "--auto"], capture_output=True, text=True)
    if r.returncode: print(r.stderr[-800:]); sys.exit(1)
    got = np.float32(json.loads((out / "track.json").read_text(encoding="utf-8"))["corners"])
    err = np.linalg.norm(got - truth, axis=2)
    ok = err.mean() < 1.0 and err.max() < 2.0
    print(f"{'OK ' if ok else 'FAIL'} screen_track: mean corner error {err.mean():.2f} px, worst {err.max():.2f} px over {len(truth)} frames (limits 1 / 2 px)")
    be = bbox_baseline(out / "clip.mp4", truth)
    print(f"     baseline, a bounding box of the screen colour (no perspective): {be.mean():.1f} px mean, worst {be.max():.1f} px")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
