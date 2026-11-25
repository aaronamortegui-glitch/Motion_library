"""Make a picture work as a Notion page cover, and preview how Notion will crop it.

Notion shows a cover full width at about 30% of the window height and crops the rest from the top and bottom
(centred unless someone uses Reposition). On a 1920 x 1080 screen that is a 5.9:1 strip, on a laptop about
5.3:1, on a narrow window about 4:1. The page icon also sits over the bottom-left of the strip (about 25-35 %
of the width, bottom 20 %). So everything that matters must fit in a centred horizontal band of height W/6,
with the bottom-left kept free.

fit:      crop the part that matters out of a finished picture (--crop y0,y1), scale it into the safe band,
          and outpaint the rest of the canvas with Bria Expand on fal (keeps the original pixels; about $0.04).
preview:  one sheet with the crops Notion shows at 6:1, 5:1 and 4:1, with the icon area marked. Look at it
          before setting the cover.

Usage:
  python tools/notion_cover.py fit IMAGE --crop 330,1160 --out OUT.png [--canvas 3168x1056] [--prompt "..."]
  python tools/notion_cover.py preview IMAGE [--out sheet.png]

FAL_KEY comes from the environment, or from the first .env given in --env-file.
"""
import argparse, os, sys, urllib.request
from PIL import Image, ImageDraw

BAND = 6.0          # widest strip Notion shows (W / H)
FILL = 0.85         # share of the band height the content may use
TOP_PAD = 0.05      # content starts this far below the band top, so the bottom of the band stays free


def load_key(env_file):
    if os.environ.get("FAL_KEY"):
        return
    if env_file and os.path.exists(env_file):
        for line in open(env_file, encoding="utf-8"):
            if line.startswith("FAL_KEY="):
                os.environ["FAL_KEY"] = line.split("=", 1)[1].strip().strip('"')
                return
    sys.exit("FAL_KEY not set: export it or pass --env-file")


def fit(a):
    import fal_client
    load_key(a.env_file)
    W, H = (int(v) for v in a.canvas.split("x"))
    src = Image.open(a.image).convert("RGB")
    y0, y1 = (int(v) for v in a.crop.split(","))
    strip = src.crop((0, y0, src.width, y1))
    band_h = W / BAND
    s = min(FILL * band_h / strip.height, W / strip.width)
    sw, sh = int(strip.width * s), int(strip.height * s)
    strip = strip.resize((sw, sh), Image.LANCZOS)
    x = (W - sw) // 2
    y = int((H - band_h) / 2 + TOP_PAD * band_h)
    tmp = os.path.splitext(a.out)[0] + "_strip.png"
    strip.save(tmp)
    url = fal_client.upload_file(tmp)
    r = fal_client.subscribe("fal-ai/bria/expand", arguments={
        "image_url": url, "canvas_size": [W, H], "original_image_size": [sw, sh],
        "original_image_location": [x, y], "prompt": a.prompt,
        "negative_prompt": "text, letters, logos, boxes, people, watermark"})
    urllib.request.urlretrieve(r["image"]["url"], a.out)
    print("cover:", a.out, "| fal url:", r["image"]["url"])
    a.image, a.out = a.out, os.path.splitext(a.out)[0] + "_preview.png"
    preview(a)


def preview(a):
    im = Image.open(a.image).convert("RGB")
    W, H = im.size
    rows = []
    for ratio in (6.0, 5.0, 4.0):
        h = min(H, int(W / ratio))
        top = (H - h) // 2
        c = im.crop((0, top, W, top + h)).resize((1600, int(1600 * h / W)))
        d = ImageDraw.Draw(c)
        cw, ch = c.size
        d.rectangle((int(0.27 * cw), int(0.8 * ch), int(0.33 * cw), ch), outline=(255, 60, 60), width=3)
        d.text((8, 6), f"Notion at {ratio:.0f}:1 (red = page icon)", fill=(255, 255, 255))
        rows.append(c)
    sheet = Image.new("RGB", (1600, sum(r.height for r in rows) + 20 * len(rows)), (30, 30, 30))
    yy = 0
    for r in rows:
        sheet.paste(r, (0, yy)); yy += r.height + 20
    out = a.out or os.path.splitext(a.image)[0] + "_preview.png"
    sheet.save(out)
    print("preview:", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit"); f.add_argument("image"); f.add_argument("--crop", required=True)
    f.add_argument("--out", required=True); f.add_argument("--canvas", default="3168x1056")
    f.add_argument("--prompt", default="continue the same scene: dark teal starfield above, glowing green "
                   "perspective grid floor with reflections below, glowing green DNA helix strands, film grain")
    f.add_argument("--env-file")
    p = sub.add_parser("preview"); p.add_argument("image"); p.add_argument("--out")
    a = ap.parse_args()
    fit(a) if a.cmd == "fit" else preview(a)
