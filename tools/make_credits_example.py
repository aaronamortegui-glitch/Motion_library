"""Renders the library guide's example for credits (library/prompts/credits.webm + .jpg): a sample project's real
`credits check` output (tools/credits.py) typed in line by line, in the style of the other prompt previews (640x360).
The sample entries are fictional (no real person or brand); the check and the end-credits text are computed, not drawn.
Usage: python tools/make_credits_example.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import credits  # noqa: E402

W, H, FPS = 640, 360, 15
BG, INK, DIM, PILL, BAD, OK = (9, 34, 36), (236, 240, 232), (140, 160, 156), (215, 245, 140), (255, 140, 120), (150, 220, 160)
FONT = ROOT / "assets/fonts/static"


def sample(folder):
    credits.add(folder, {"id": "freesound:101", "kind": "sfx", "source": "Freesound", "title": "Glass Ting", "author": "lumen_audio",
                         "license": "https://creativecommons.org/licenses/by/4.0/", "url": "https://freesound.org/s/101/"})
    credits.add(folder, {"id": "freesound:202", "kind": "music", "source": "Freesound", "title": "Night Loop", "author": "deltawave",
                         "license": "http://creativecommons.org/licenses/by-nc/4.0/", "url": "https://freesound.org/s/202/"})
    credits.add(folder, {"id": "pack:click", "kind": "sfx", "source": "Kenney audio", "title": "click", "license": "CC0"})
    credits.add(folder, {"id": "krea:hero", "kind": "video", "source": "Krea", "model": "seedance-2-5", "title": "hero shot",
                         "prompt": "a paper plane over a city at dawn", "license": "generated"})


def lines(folder):
    issues = credits.check(folder, "commercial")
    out = [("$ credits check  (commercial use)", DIM)]
    out += [("✗ " + m.split(":")[0] + ": NonCommercial, not for client work", BAD) for lv, m in issues if lv == "error"]
    data = credits.load(folder)   # the fix: the NonCommercial loop is swapped for a CC0 one from a Freesound search
    data["items"] = [e for e in data["items"] if e.get("id") != "freesound:202"]
    credits.save(folder, data)
    credits.add(folder, {"id": "freesound:303", "kind": "music", "source": "Freesound", "title": "Dusk Pulse", "author": "orbit_tones", "license": "CC0"})
    left = [m for lv, m in credits.check(folder, "commercial") if lv == "error"]
    out += [("→ add_asset freesound:303  (CC0 loop)  · check " + ("OK" if not left else "still failing"), OK if not left else BAD)]
    out += [("", INK), ("End credits", PILL)] + [(x.strip(), INK) for x in credits.text(folder).splitlines() if x.strip()]
    return out


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="mdna_credex_"))
    sample(tmp)
    rows = lines(tmp)
    f_pill = ImageFont.truetype(str(FONT / "InterTight-Bold.ttf"), 17)
    f_txt = ImageFont.truetype(str(FONT / "InterTight-Medium.ttf"), 14)
    frames = tmp / "f"; frames.mkdir()
    n_type = sum(len(t) for t, _ in rows)
    total = int(FPS * 1.0) + n_type // 6 + FPS * 3   # type ~90 chars/s, then hold 3 s
    for i in range(total):
        im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
        label = "CREDITS · credits check"
        tw = d.textlength(label, font=f_pill)
        d.rounded_rectangle((16, 16, 16 + tw + 28, 46), 15, fill=PILL); d.text((30, 20), label, font=f_pill, fill=BG)
        budget = max(0, (i - FPS) * 6); y = 72
        for t, col in rows:
            if budget <= 0:
                break
            show = t[:budget]; budget -= max(1, len(t))
            d.text((28, y), show, font=f_txt, fill=col); y += 21
        im.save(frames / f"{i:04d}.png")
    out = ROOT / "library/prompts/credits.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames / "%04d.png"), "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "40",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    shutil.copy(frames / f"{total - 1:04d}.png", tmp / "last.png")
    Image.open(tmp / "last.png").save(ROOT / "library/prompts/credits.jpg", quality=86)
    shutil.rmtree(tmp, ignore_errors=True)
    print(out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
