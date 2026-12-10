"""The library guide's example for the enforced production flow (Apps › "Gates that hold"): a dry-run project in a
temporary folder goes through tools/production.py, and the clip shows its real answers: a build warned because the
storyboard has no OK, the user's OK recorded with their words, the same build quiet; the checklist lines at the end are
an illustration of prerender_check's answer (a real one needs After Effects and a render).
Palette from tools/library_guide.html (:root), fonts from assets/fonts, every entrance on the Land curve over Arrive.

Usage: python tools/production_clip.py   ->  library/prompts/production-gates.webm and .jpg (640x360, like the others)
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import production as PF  # noqa: E402

W, H, FPS, S = 1280, 720, 30, 2   # drawn at 2x, encoded at 640x360
css = (HERE / "library_guide.html").read_text(encoding="utf-8")
C = {k: v for k, v in re.findall(r"--(pine|leaf|cloud|spark|mint):(#[0-9A-Fa-f]{6})", css)}
tok = json.loads((ROOT / "tokens" / "superside_motion_tokens.json").read_text(encoding="utf-8"))
LAND = next(e["bezier"] for e in tok["easings"] if e["name"] == "Land")
ARRIVE = next(d["frames"] for d in tok["durations"] if d["name"] == "Arrive")
F = lambda w, s: ImageFont.truetype(str(ROOT / "assets/fonts/static" / f"InterTight-{w}.ttf"), s * S)


def bez(t, p):
    """y of a CSS cubic-bezier at x = t (bisection on x)."""
    x1, y1, x2, y2 = p
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        x = 3 * (1 - m) ** 2 * m * x1 + 3 * (1 - m) * m ** 2 * x2 + m ** 3
        lo, hi = (m, hi) if x < t else (lo, m)
    m = (lo + hi) / 2
    return 3 * (1 - m) ** 2 * m * y1 + 3 * (1 - m) * m ** 2 * y2 + m ** 3


def script():
    """Runs the dry run and returns [(time_s, colour, text)] from the tool's own answers."""
    d = pathlib.Path(tempfile.mkdtemp())
    P = str(d / "dry_run")
    PF.init(P, "Dry run", profile="vo-explainer")
    PF.set_brief(P, length_s=30, profile="vo-explainer")
    PF.approve(P, "pitch", "Owner", "Go with the pitch")
    PF.set_lock(P, "phrase", "timing.json")
    w = PF.consult(P, "build", "apply_preset")
    warn = w[0].split(". ")[0].split(":")[0]   # "the storyboard has no recorded OK (gate)"
    rec, _ = PF.approve(P, "storyboard", "Owner", "Storyboard approved")
    quiet = PF.consult(P, "build", "apply_preset") == []
    shutil.rmtree(d, ignore_errors=True)
    lines = [(0.2, "cloud", "apply_preset  ·  Scene 02"), (0.7, "spark", "! " + warn),
             (1.9, "cloud", f"approve_phase  storyboard"), (2.3, "mint", f"by {rec['by']}: “{rec['said']}”"),
             (3.3, "cloud", "apply_preset  ·  Scene 02"), (3.6, "mint", "quiet: every gate has its OK" if quiet else "! still warned"),
             (4.6, "cloud", "prerender_check")]
    for i, (k, st) in enumerate((("qa_hidden", "PASS"), ("check_layout", "PASS"), ("frames", "LOOK"), ("blackdetect", "FAIL"))):
        lines.append((4.9 + 0.12 * i, "spark" if st == "FAIL" else "mint" if st == "PASS" else "cloud", f"{st}  {k}"))
    return lines


def frame(i, lines):
    t = i / FPS
    im = Image.new("RGB", (W, H), C["pine"])
    dr = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 60, 50, 640, 670
    dr.rounded_rectangle([x0, y0, x1, y1], 18, fill="#0E2B28", outline=C["leaf"], width=2)
    dr.text((x0 + 28, y0 + 22), "production.json  ·  Dry run", font=F("SemiBold", 13), fill=C["mint"])
    y = y0 + 70
    for at, col, txt in lines:
        for k, part in enumerate(textwrap.wrap(txt, 44) or [""]):
            p = max(0.0, min(1.0, (t - at) * FPS / ARRIVE))
            if p > 0:
                e = bez(p, LAND)
                col_rgb = tuple(int(C[col][j:j + 2], 16) for j in (1, 3, 5))
                bg = (14, 43, 40)
                c = tuple(int(bg[j] + (col_rgb[j] - bg[j]) * e) for j in range(3))
                dr.text((x0 + 28, y + (1 - e) * 14 * S), part, font=F("Medium" if col == "cloud" else "SemiBold", 12), fill=c)
            y += 17 * S
        y += 3 * S
    e = bez(max(0.0, min(1.0, t * FPS / ARRIVE)), LAND)
    dr.text((700, 270 + (1 - e) * 20 * S), "Gates that hold", font=F("Bold", 30), fill=C["spark"])
    for k, s in enumerate(("It warns when a step is skipped;", "only you approve a gate.")):
        dr.text((700, 360 + k * 24 * S), s, font=F("Medium", 16), fill=C["cloud"])
    return im


def main():
    lines = script()
    n = int(6.6 * FPS)
    tmp = pathlib.Path(tempfile.mkdtemp())
    for i in range(n):
        frame(i, lines).save(tmp / f"f{i:04d}.png")
    out = ROOT / "library" / "prompts" / "production-gates"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(tmp / "f%04d.png"), "-vf", "scale=640:360:flags=lanczos",
                    "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "40", "-pix_fmt", "yuv420p", "-an", str(out) + ".webm"], check=True)
    frame(n - 1, lines).resize((640, 360), Image.LANCZOS).save(str(out) + ".jpg", quality=88)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"wrote {out}.webm and .jpg")


if __name__ == "__main__":
    main()
