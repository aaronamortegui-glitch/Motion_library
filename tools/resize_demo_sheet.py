"""Composes the renders of one comp and its resizes (made by the MCP tool resize_comp) side by side on a pine stage,
deck style: each format in a rounded tile with its ratio on a spark pill (Inter Tight), all playing in sync.
Writes an MP4 and a WebM at the output size, a poster JPG and, if asked, a GIF. Used for the resize_comp example in
the library guide (library/prompts/resize.*) and the README (docs/examples/resize_comp.gif), and the same way for
`versions` (library/prompts/versions.*, --labels EN ES AR) and `animate_to_audio` (library/prompts/audio_drive.*).
  python tools/resize_demo_sheet.py SOURCE_16x9.mp4 V_9x16.mp4 V_1x1.mp4 V_4x5.mp4 --out library/prompts/resize
        [--size 640x360] [--fps 30] [--poster 4.5] [--formats webm jpg]
        [--gif docs/examples/resize_comp.gif --gif-width 640 --gif-fps 12 --gif-colors 32]
        [--eyebrow resize_comp] [--title "One comp,"] [--accent "every feed."]   (deck-style header; --title "" drops it)
  The repo files were made with: --formats webm jpg --gif docs/examples/resize_comp.gif --gif-fps 10 --gif-colors 24
  Labels follow the order of the videos (default 16:9 9:16 1:1 4:5; change with --labels). Needs ffmpeg and Pillow.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONT = ROOT / "assets/fonts/static/InterTight-SemiBold.ttf"
SERIF = ROOT / "assets/fonts/InstrumentSerif-Italic.ttf"
PINE, SPARK, CLOUD, SEA = "#0A211F", "#D8FF85", "#F7F9F2", "#174A46"
W, H = 1920, 1080          # stage; scaled to --size at the end
SS = 2                     # supersampling for the drawn layers (clean rounded corners)
TILE_H, GAP, RADIUS = 410, 36, 18
PILL_H, PILL_GAP, PILL_FONT = 64, 22, 36
EYEBROW, TITLE, HEAD_GAP = 34, 76, 96      # header sizes and the space between header and pills


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    s = d["streams"][0]
    return s["width"], s["height"], float(d["format"]["duration"])


def layout(sizes, header):
    """Every tile at the same height, the row centred, the header above it, the whole group centred on the stage;
    returns (x, y, w, h) per tile."""
    ws = [int(round(TILE_H * w / h / 2)) * 2 for w, h in sizes]
    x = (W - sum(ws) - GAP * (len(ws) - 1)) // 2
    head = (EYEBROW + 18 + TITLE + HEAD_GAP) if header else 0
    y = (H - head - PILL_H - PILL_GAP - TILE_H) // 2 + head + PILL_H + PILL_GAP
    tiles = []
    for w in ws:
        tiles.append((x, y, w, TILE_H))
        x += w + GAP
    return tiles


def draw_layers(tiles, labels, eyebrow, title, accent, tmp):
    """Background (stage) and foreground (pine outside the rounded tiles, a sea border, the spark pills, the header:
    a spark eyebrow and an Inter Tight title whose last words are the Instrument Serif Italic accent)."""
    bg = Image.new("RGB", (W, H), PINE)
    bg.save(tmp / "bg.png")
    fg = Image.new("RGBA", (W * SS, H * SS), PINE)
    d = ImageDraw.Draw(fg)
    font = ImageFont.truetype(str(FONT), PILL_FONT * SS)
    for (x, y, w, h), label in zip(tiles, labels):
        box = [x * SS, y * SS, (x + w) * SS - 1, (y + h) * SS - 1]
        d.rounded_rectangle(box, RADIUS * SS, fill=(0, 0, 0, 0), outline=SEA, width=3 * SS)
        tw = d.textlength(label, font=font)
        pw = tw + 2 * 26 * SS
        px, py = x * SS, (y - PILL_GAP - PILL_H) * SS
        d.rounded_rectangle([px, py, px + pw, py + PILL_H * SS], PILL_H * SS // 2, fill=SPARK)
        d.text((px + pw / 2, py + PILL_H * SS / 2), label, font=font, fill=PINE, anchor="mm")
    if eyebrow or title:
        x0 = tiles[0][0] * SS
        ty = (tiles[0][1] - PILL_GAP - PILL_H - HEAD_GAP) * SS       # title baseline
        if eyebrow:
            d.text((x0, ty - (TITLE + 18) * SS), eyebrow, font=ImageFont.truetype(str(FONT), EYEBROW * SS),
                   fill=SPARK, anchor="ls")
        f_t = ImageFont.truetype(str(FONT), TITLE * SS)
        f_a = ImageFont.truetype(str(SERIF), int(TITLE * 1.12) * SS)
        d.text((x0, ty), title, font=f_t, fill=CLOUD, anchor="ls")
        if accent:
            d.text((x0 + d.textlength(title + " ", font=f_t), ty), accent, font=f_a, fill=CLOUD, anchor="ls")
    fg.resize((W, H), Image.LANCZOS).save(tmp / "fg.png")


def run(cmd):
    print(" ".join(map(str, cmd[:6])), "...")
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("videos", nargs="+", help="renders, source first")
    ap.add_argument("--labels", nargs="+", default=["16:9", "9:16", "1:1", "4:5"])
    ap.add_argument("--eyebrow", default="resize_comp")
    ap.add_argument("--title", default="One comp,", help="header title ('' for no header)")
    ap.add_argument("--accent", default="every feed.", help="the title's last words, in Instrument Serif Italic")
    ap.add_argument("--out", required=True, help="output path without extension (writes .mp4, .webm, .jpg)")
    ap.add_argument("--size", default="640x360")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--poster", type=float, default=None, help="poster time in s (default: 75%% of the length)")
    ap.add_argument("--gif", default=None)
    ap.add_argument("--gif-width", type=int, default=640)
    ap.add_argument("--gif-fps", type=int, default=12)
    ap.add_argument("--gif-colors", type=int, default=32)
    ap.add_argument("--formats", nargs="+", default=["mp4", "webm", "jpg"], help="which of mp4 webm jpg to write")
    a = ap.parse_args()
    if len(a.labels) < len(a.videos):
        sys.exit("one label per video")
    info = [probe(v) for v in a.videos]
    dur = min(i[2] for i in info)
    tiles = layout([(i[0], i[1]) for i in info], bool(a.title or a.eyebrow))
    ow, oh = map(int, a.size.lower().split("x"))
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        draw_layers(tiles, a.labels, a.eyebrow, a.title, a.accent, tmp)
        n = len(a.videos)
        cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(tmp / "bg.png")]
        for v in a.videos:
            cmd += ["-i", str(v)]
        cmd += ["-loop", "1", "-i", str(tmp / "fg.png")]
        f, last = [], "0:v"
        for k, (x, y, w, h) in enumerate(tiles):
            f.append(f"[{k + 1}:v]fps={a.fps},scale={w}:{h}:flags=lanczos,setsar=1[t{k}]")
            f.append(f"[{last}][t{k}]overlay={x}:{y}:shortest=1[s{k}]")
            last = f"s{k}"
        f.append(f"[{last}][{n + 1}:v]overlay=0:0:shortest=1,fps={a.fps},format=rgb24[stage]")
        master = tmp / "master.mkv"
        run(cmd + ["-filter_complex", ";".join(f), "-map", "[stage]", "-t", f"{dur:.3f}",
                   "-c:v", "ffv1", str(master)])
        scale = f"scale={ow}:{oh}:flags=lanczos"
        if "mp4" in a.formats:
            run(["ffmpeg", "-y", "-v", "error", "-i", str(master), "-vf", scale + ",format=yuv420p", "-c:v", "libx264",
                 "-crf", "20", "-preset", "slow", "-movflags", "+faststart", "-an", str(out.with_suffix(".mp4"))])
        if "webm" in a.formats:
            run(["ffmpeg", "-y", "-v", "error", "-i", str(master), "-vf", scale + ",format=yuv420p", "-c:v", "libvpx-vp9",
                 "-b:v", "0", "-crf", "36", "-row-mt", "1", "-an", str(out.with_suffix(".webm"))])
        pt = a.poster if a.poster is not None else dur * 0.75
        if "jpg" in a.formats:
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{pt:.3f}", "-i", str(master), "-frames:v", "1", "-vf", scale,
                 "-q:v", "3", str(out.with_suffix(".jpg"))])
        if a.gif:
            gh = int(round(a.gif_width * H / W / 2)) * 2
            # the render's grain and the grid's soft edges change every pixel a little every frame, which keeps
            # the GIF from reusing frames: a temporal denoise and an undithered small palette keep it near 500 KB
            g = (f"fps={a.gif_fps},scale={a.gif_width}:{gh}:flags=lanczos,hqdn3d=4:4:6:6,split[a][b];"
                 f"[a]palettegen=max_colors={a.gif_colors}:stats_mode=full[p];"
                 "[b][p]paletteuse=dither=none:diff_mode=rectangle")
            pathlib.Path(a.gif).parent.mkdir(parents=True, exist_ok=True)
            run(["ffmpeg", "-y", "-v", "error", "-i", str(master), "-filter_complex", g, str(a.gif)])
    for p in [out.with_suffix("." + e) for e in a.formats] + ([pathlib.Path(a.gif)] if a.gif else []):
        print(f"{p}  {p.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
