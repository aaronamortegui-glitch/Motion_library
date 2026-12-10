"""Pace check: scores a rendered preview's editing and motion against real reels (library/pace_norms.json).

What it measures, frame by frame on a small grey copy of the video (ffmpeg + numpy, no GPU):
  cuts        hard picture changes; cuts 1-2 frames apart form a flicker run (strobe, glitch, flash frames) and count
              once in the real cut rate, like an editor would count them
  shots       median shot length, share under 0.5 s and of 2 s or more
  changes     picture changes per minute: real cuts plus big local changes inside a shot (a swap, a reveal, a morph).
              Felt pace comes from changes, not only cuts
  holds       dead holds: nothing moves for --hold s or more (default 1.5). Our rule: every hold keeps something drifting
  freezes     a move that stops dead for 1-2 frames and goes on (a slam landing on a hold, a doubled frame, a stepped
              counter). Fine now and then, a tic at 10+/min. --stopmotion ignores them (animation on twos)
  flashes     1-3 frame jumps in brightness
  sound       if the video has audio: loudness (LUFS, LRA, true peak), how much more often cuts land on strong hits than
              chance (hit lift; 1.5+ reads as cut to the music), and how closely motion follows the music (-1..1)

Then a scorecard: each number next to the norms of a group of reels (median, p25-p75 and the render's percentile) and,
with --profile, against our targets for that kind of piece (brand-reel, vo-explainer, calm-film).
Writes <out>/pace.json and timeline.png (motion grey, loudness mint, cuts black ticks, holds peach, freezes red,
flashes yellow); --strip t1,t2 adds strips.png, 8 consecutive frames from each time, to read how a move travels.

Usage: python tools/pace_check.py <video> [--group all|category:brand identity|energy:2|...] [--profile brand-reel]
                                         [--hold 1.5] [--stopmotion] [--strip 2.5,7] [--out dir] [--json]
"""
import argparse
import json
import os
import re
import subprocess
import sys

try:
    import numpy as np
except ImportError:
    sys.exit("needs numpy, Pillow and scipy: python -m pip install numpy pillow scipy")
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import audio_markers as AM   # noqa: E402  (onset detection shared with the audio_markers tool)

ROOT = os.path.dirname(HERE)
W, H = 160, 96         # 96 rows so the 4x4 tile grid divides evenly
APPROX = {"still_share", "freezes_per_min", "changes_per_min", "hold_s_per_min", "hit_lift"}
# the reels were measured by other detectors (MotionMaxxing's, tools/style_research/metrics.py): for these the band is a
# rough guide, not a verdict. Cuts, shot lengths and loudness compare directly.
STILL = 0.12        # mean abs change (0-255) below which a frame counts as still: an h264 repeat reads 0.01-0.03, a slow drift 0.3+


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,r_frame_rate:format=duration",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout); fps, audio = 30.0, False
    for s in j.get("streams", []):
        if s["codec_type"] == "video":
            a, b = s["r_frame_rate"].split("/"); fps = float(a) / float(b or 1)
        if s["codec_type"] == "audio": audio = True
    return fps, audio, float(j.get("format", {}).get("duration") or 0)


def grey_frames(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={W}:{H}", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)


def runs(mask):
    """[(start, end_exclusive)] of True runs."""
    out, s = [], None
    for i, m in enumerate(mask):
        if m and s is None: s = i
        if not m and s is not None: out.append((s, i)); s = None
    if s is not None: out.append((s, len(mask)))
    return out


def picture(f, fps, hold_s, stopmotion):
    n = len(f)
    d = np.zeros(n); h = np.zeros(n); tmax = np.zeros(n)
    hist = np.stack([np.histogram(x, bins=32, range=(0, 256))[0] / x.size for x in f])
    luma = f.mean(axis=(1, 2))
    for i in range(1, n):
        diff = np.abs(f[i] - f[i - 1])
        d[i] = diff.mean(); h[i] = 0.5 * np.abs(hist[i] - hist[i - 1]).sum()
        tmax[i] = diff.reshape(4, H // 4, 4, W // 4).mean(axis=(1, 3)).max()
    med = float(np.median(d[1:])) if n > 1 else 0.0
    # cuts: a histogram jump, or a change several times the usual that stands above both neighbours
    cuts = [i for i in range(1, n) if h[i] > 0.35 or
            (d[i] > max(14.0, 6 * med) and d[i] > 2.2 * max(d[i - 1], d[i + 1] if i + 1 < n else 0))]
    cuts = [c for k, c in enumerate(cuts) if k == 0 or c - cuts[k - 1] > 1 or h[c] > 0.35]
    groups, real = [], []
    for c in cuts:
        if groups and c - groups[-1][-1] <= 2: groups[-1].append(c)
        else: groups.append([c])
    real = [g[0] for g in groups]
    flicker = sum(len(g) for g in groups if len(g) > 1)
    bounds = [0] + real + [n]
    shots = np.diff(bounds) / fps
    shots = shots[shots > 0]
    # changes inside a shot: a local peak of the busiest tile, well above its usual level, away from a cut
    tmed = float(np.median(tmax[1:])) if n > 1 else 0.0
    near = set(j for c in cuts for j in range(c - 2, c + 3))
    local = []
    for i in range(1, n):
        if i in near or tmax[i] < max(20.0, 3 * tmed): continue
        if tmax[i] < tmax[max(1, i - 3):i + 4].max(): continue
        if local and i - local[-1] < 0.2 * fps: continue
        local.append(i)
    still = d < STILL; still[0] = False
    holds = [(a, b) for a, b in runs(still) if (b - a) / fps >= hold_s]
    freezes = [] if stopmotion else [(a, b) for a, b in runs(still) if b - a <= 2 and a > 2 and b < n - 2
                                     and min(d[a - 1], d[b]) > max(0.25, 5 * d[a:b].max()) and a not in near]
    flashes = []
    for i in range(1, n - 1):
        if abs(luma[i] - luma[i - 1]) > 40 and any(abs(luma[min(n - 1, i + k)] - luma[i - 1]) < 15 for k in (1, 2, 3)):
            if not flashes or i - flashes[-1] > 3: flashes.append(i)
    mins = n / fps / 60 if n else 1
    return {
        "frames": n, "fps": round(fps, 3), "duration": round(n / fps, 2),
        "cuts": len(cuts), "real_cuts": len(real), "real_cuts_per_min": round(len(real) / mins, 1),
        "flicker_per_min": round(flicker / mins, 1),
        "real_shot_median": round(float(np.median(shots)), 2) if len(shots) else None,
        "shots_under_0_5": round(float((shots < 0.5).mean()), 2) if len(shots) else None,
        "shots_over_2": round(float((shots >= 2).mean()), 2) if len(shots) else None,
        "changes_per_min": round((len(real) + len(local)) / mins, 1),
        "still_share": round(float(still[1:].mean()), 3) if n > 1 else None,
        "hold_s_per_min": round(sum(b - a for a, b in holds) / fps / mins, 1),
        "freezes_per_min": round(len(freezes) / mins, 1),
        "holds": [[round(a / fps, 2), round(b / fps, 2)] for a, b in holds],
        "freezes": [round(a / fps, 2) for a, _ in freezes],
        "flashes": [round(i / fps, 2) for i in flashes],
        "cut_times": [round(c / fps, 3) for c in real],
        "change_times": [round(i / fps, 3) for i in local],
        "_d": d, "_cuts": cuts, "_real": real,
    }


def loudness(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    s = r.stderr[r.stderr.rfind("Summary:"):]
    get = lambda k: (lambda m: float(m.group(1)) if m else None)(re.search(k + r":\s+(-?[\d.]+|-inf)", s))
    return {"lufs_i": get("I"), "lra": get("LRA"), "true_peak": get("Peak")}


def sound(path, pic, fps):
    y = AM.load(path)
    if not len(y) or float(np.abs(y).max()) < 1e-4: return {}
    out = loudness(path)
    n = pic["frames"]; hop = AM.SR / fps
    rms = np.array([np.sqrt(np.mean(y[int(i * hop):int((i + 1) * hop)] ** 2) + 1e-12) if int(i * hop) < len(y) else 1e-6
                    for i in range(n)])   # frames past the end of a shorter audio track count as silence
    db = 20 * np.log10(rms / rms.max())
    k = max(1, int(fps / 2)); sm = lambda x: np.convolve(x, np.ones(k) / k, mode="same")
    mot = sm(pic["_d"]); lou = sm(np.maximum(db, -60))
    if mot.std() > 0 and lou.std() > 0: out["motion_music_corr"] = round(float(np.corrcoef(mot, lou)[0, 1]), 2)
    hits = AM.hits(y, limit=400)
    out["hits_per_s"] = round(len(hits) / max(pic["duration"], 0.1), 2)
    if hits and pic["real_cuts"]:
        win = lambda t: any(-1 / fps <= h - t <= 3 / fps for h in hits)   # a cut up to 3 frames before its hit, or 1 after
        on = sum(1 for t in pic["cut_times"] if win(t)) / pic["real_cuts"]
        chance = min(1.0, len(hits) * (4 / fps) / max(pic["duration"], 0.1))
        out["hit_lift"] = round(on / chance, 2) if chance else None
        out["cuts_on_hits"] = round(on, 2)
    out["_db"] = db
    return out


def percentile(val, vals):
    v = [x for x in vals if x is not None]
    if val is None or not v: return None
    return round(100 * sum(1 for x in v if x < val) / len(v))


def scorecard(res, group, profile, hold=1.5):
    norms = json.load(open(os.path.join(ROOT, "library", "pace_norms.json"), encoding="utf-8"))
    g = norms["groups"].get(group)
    if g is None: raise ValueError(f"unknown group '{group}'. Groups: {', '.join(norms['groups'])}")
    reels = [r for r in norms["reels"] if group == "all" or
             (group.startswith("source:") and r["source"] == group[7:]) or
             (group.startswith("category:") and r.get("category") == group[9:]) or
             (group.startswith("energy:") and str(r.get("energy")) == group[7:])]
    prof = norms["profiles"].get(profile) if profile else None
    if profile and prof is None: raise ValueError(f"unknown profile '{profile}'. Profiles: {', '.join(norms['profiles'])}")
    rows = []
    for k in ("real_cuts_per_min", "real_shot_median", "shots_over_2", "changes_per_min", "flicker_per_min", "still_share",
              "hold_s_per_min", "freezes_per_min", "hit_lift", "lufs_i", "lra", "true_peak"):
        val = res.get(k)
        if val is None: continue
        s = g.get(k); row = {"metric": k, "value": val}
        if s:
            row.update(median=s["median"], p25=s["p25"], p75=s["p75"], pct=percentile(val, [r.get(k) for r in reels]))
            row["vs_norm"] = "low" if val < s["p25"] else "high" if val > s["p75"] else "in range"
            if k in APPROX or (k == "hold_s_per_min" and hold != 1.5): row["vs_norm"] += " (rough guide: measured another way)"
        if prof and k in prof:
            lo, hi = prof[k]; row["target"] = [lo, hi]
            row["vs_target"] = "low" if val < lo else "high" if val > hi else "ok"
        rows.append(row)
    for k in (prof or {}):
        if res.get(k) is None:   # e.g. wpm: count the words with tools/vo_words.py
            rows.append({"metric": k, "value": None, "target": prof[k], "vs_target": "not measured here"})
    return {"group": group, "profile": profile, "rows": rows}


def timeline(pic, snd, path):
    n = pic["frames"]; fps = pic["fps"]; Wd, Hd = 1600, 240
    img = Image.new("RGB", (Wd, Hd), (250, 249, 246)); dr = ImageDraw.Draw(img)
    x = lambda i: int(i / max(n - 1, 1) * (Wd - 1))
    for a, b in pic["holds"]: dr.rectangle([x(a * fps), 20, x(b * fps), Hd - 30], fill=(255, 218, 190))
    d = pic["_d"]; top = max(float(np.percentile(d, 99)), 1e-3)
    for i in range(n):
        v = min(1.0, d[i] / top); dr.line([x(i), Hd - 30, x(i), Hd - 30 - int(v * (Hd - 60))], fill=(150, 150, 150))
    if snd.get("_db") is not None:
        db = np.maximum(snd["_db"], -60); pts = [(x(i), int(20 + (-db[i] / 60) * (Hd - 60))) for i in range(0, n, max(1, n // 800))]
        if len(pts) > 1: dr.line(pts, fill=(46, 196, 140), width=2)
    for c in pic["_real"]: dr.line([x(c), 4, x(c), 18], fill=(20, 20, 20), width=2)
    for t in pic["freezes"]: dr.line([x(t * fps), 20, x(t * fps), Hd - 30], fill=(220, 40, 40), width=2)
    for t in pic["flashes"]: dr.rectangle([x(t * fps) - 2, 20, x(t * fps) + 2, 30], fill=(240, 200, 0))
    step = 5 if pic["duration"] > 20 else 1
    for s in range(0, int(pic["duration"]) + 1, step):
        dr.line([x(s * fps), Hd - 30, x(s * fps), Hd - 24], fill=(60, 60, 60)); dr.text((x(s * fps) + 2, Hd - 22), f"{s}s", fill=(60, 60, 60))
    img.save(path)


def strips(video, times, path):
    rows = []
    for t in times:
        out = path + f".{t}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", video, "-frames:v", "1",
                        "-vf", "scale=240:-2,tile=8x1", out], check=True)
        im = Image.open(out).convert("RGB"); os.remove(out)
        lab = Image.new("RGB", (im.width, im.height + 18), (250, 249, 246)); lab.paste(im, (0, 18))
        ImageDraw.Draw(lab).text((4, 3), f"{t}s, 8 consecutive frames", fill=(20, 20, 20)); rows.append(lab)
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), (250, 249, 246))
    y = 0
    for r in rows: sheet.paste(r, (0, y)); y += r.height
    sheet.save(path)


def _norm(w):
    return re.sub(r"[^\w%$€£]+", "", str(w).lower())


def keyword_lead(words, keys, pictures, lo=0.1, hi=0.3, before=1.0, after=0.6):
    """Rule 16 option (off by default): for each spoken key word, how long before the word its picture changed.
    words: [{w, s, e}] (vo_words.py); keys: words or phrases; pictures: times of cuts and picture changes (s).
    lead = word start - picture time: positive means the picture came first. Each key gets the picture change nearest
    the middle of lo..hi within `before` s before and `after` s after the word; ok when lo <= lead <= hi."""
    toks = [_norm(x.get("w", "")) for x in words]
    mid = (lo + hi) / 2
    out = []
    for k in keys:
        kt = [_norm(t) for t in str(k).split() if _norm(t)]
        if not kt:
            continue
        hits = [i for i in range(len(toks) - len(kt) + 1) if toks[i:i + len(kt)] == kt]
        if not hits:
            out.append({"key": k, "t": None, "status": "not spoken", "lead": None, "picture": None}); continue
        for i in hits:
            s = float(words[i]["s"])
            cand = [p for p in pictures if -after <= s - p <= before]
            if not cand:
                out.append({"key": k, "t": round(s, 3), "status": "no picture change near it", "lead": None, "picture": None}); continue
            p = min(cand, key=lambda x: abs((s - x) - mid))
            lead = round(s - p, 3)
            st = "ok" if lo - 1e-6 <= lead <= hi + 1e-6 else ("late" if lead < lo else "early")
            out.append({"key": k, "t": round(s, 3), "picture": round(p, 3), "lead": lead, "status": st})
    return out


def lead_report(rows, lo=0.1, hi=0.3):
    if not rows: return "key-word lead: no keys"
    ok = sum(r["status"] == "ok" for r in rows)
    L = [f"key-word lead (picture {lo}-{hi} s before the word): {ok}/{len(rows)} ok"]
    for r in rows:
        if r["status"] == "ok": continue
        if r["lead"] is None: L.append(f"  {r['key']!r} at {r['t']}s: {r['status']}")
        else: L.append(f"  {r['key']!r} at {r['t']}s: picture at {r['picture']}s, lead {r['lead']} s ({r['status']}: "
                       + ("move the picture earlier" if r["status"] == "late" else "move the picture later") + ")")
    return "\n".join(L)


def check(video, group="all", profile=None, hold=1.5, stopmotion=False, strip=(), out=None):
    fps, has_audio, _ = probe(video)
    pic = picture(grey_frames(video), fps, hold, stopmotion)
    snd = sound(video, pic, fps) if has_audio else {}
    res = {k: v for k, v in {**pic, **snd}.items() if not k.startswith("_")}
    res["video"] = os.path.abspath(video)
    res["scorecard"] = scorecard(res, group, profile, hold)
    out = out or os.path.join(os.path.dirname(os.path.abspath(video)), "_pace", os.path.splitext(os.path.basename(video))[0])
    os.makedirs(out, exist_ok=True)
    timeline(pic, snd, os.path.join(out, "timeline.png")); res["timeline"] = os.path.join(out, "timeline.png")
    if strip: strips(video, strip, os.path.join(out, "strips.png")); res["strips"] = os.path.join(out, "strips.png")
    with open(os.path.join(out, "pace.json"), "w", encoding="utf-8") as f: json.dump(res, f, indent=1)
    return res


def report(res):
    sc = res["scorecard"]; L = [f"{os.path.basename(res['video'])}: {res['duration']} s @ {res['fps']} fps, "
                                f"{res['real_cuts']} real cuts ({res['cuts']} with flicker)"]
    L.append(f"scorecard vs {sc['group']}" + (f", targets of profile {sc['profile']}" if sc["profile"] else "") + ":")
    for r in sc["rows"]:
        s = f"  {r['metric']:18s} {r['value']!s:>7}"
        if "median" in r: s += f"   norm {r['median']} ({r['p25']}-{r['p75']}), pct {r['pct']}, {r['vs_norm']}"
        if "target" in r: s += f"   target {r['target'][0]}-{r['target'][1]}: {r['vs_target']}"
        L.append(s)
    if res["holds"]: L.append("  dead holds at " + ", ".join(f"{a}-{b}s" for a, b in res["holds"]) + ": something must keep moving")
    if res["freezes"]: L.append("  freezes at " + ", ".join(f"{t}s" for t in res["freezes"][:12]) + (" …" if len(res["freezes"]) > 12 else ""))
    fz = res["freezes"]
    if len(fz) >= 4:
        gaps = [g for g in (round((b - a) * res.get("fps", 30)) for a, b in zip(fz, fz[1:])) if g <= 10]   # within a shot
        if len(gaps) >= 3 and sum(g in (4, 5, 6) for g in gaps) >= 0.6 * len(gaps):
            L.append("  the repeats come every ~5 frames: footage at 24/25 fps in a 30 fps comp (pulldown judder)."
                     " Match the comp to the footage, or use Frame Blending / Pixel Motion on those layers")
    if res.get("motion_music_corr") is not None: L.append(f"  motion follows music: {res['motion_music_corr']} (-1..1)")
    L.append(f"  timeline: {res['timeline']}" + (f"\n  strips: {res['strips']}" if res.get("strips") else ""))
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("video"); ap.add_argument("--group", default="all"); ap.add_argument("--profile")
    ap.add_argument("--hold", type=float, default=1.5); ap.add_argument("--stopmotion", action="store_true")
    ap.add_argument("--strip", default=""); ap.add_argument("--out"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--words", help="rule 16 option: vo_words.py JSON of the VO")
    ap.add_argument("--keys", help="rule 16 option: key words, comma separated (the check runs only with --words and --keys)")
    ap.add_argument("--lead", default="0.1,0.3", help="rule 16 option: lo,hi seconds the picture leads its key word")
    a = ap.parse_args()
    res = check(a.video, a.group, a.profile, a.hold, a.stopmotion, [float(t) for t in a.strip.split(",") if t.strip()], a.out)
    txt = json.dumps(res, indent=1) if a.json else report(res)
    if a.words and a.keys:
        lo, hi = [float(x) for x in a.lead.split(",")]
        rows = keyword_lead(json.load(open(a.words, encoding="utf-8")), [k.strip() for k in a.keys.split(",") if k.strip()],
                            res["cut_times"] + res["change_times"], lo, hi)
        res["keyword_lead"] = rows
        txt = json.dumps(res, indent=1) if a.json else txt + "\n" + lead_report(rows, lo, hi)
    print(txt)


if __name__ == "__main__":
    main()
