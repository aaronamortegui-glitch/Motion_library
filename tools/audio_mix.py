"""Audio mix from one JSON file: voice-over placed and levelled phrase by phrase, music ducked under it, sound effects on
their frames, then mastered to a loudness target with a true-peak ceiling. Writes the three stems and the mix (the stems
already carry the master gain, so stem layers in After Effects sum to the mix) and prints what it measured.

mix.json (paths relative to the file; every key but one source is optional):
{
  "duration": 30,                       # seconds (default: the end of the last sound)
  "out": "mix_v01",                     # a folder that already holds a mix moves on to _v02, _v03… (AE keeps imported stems open)
  "target_lufs": -14,                   # -14 VO film or social, -16 web, -23 broadcast, -10/-11 a music-only reel
  "ceiling_dbtp": -1,
  "vo": [ {"file": "vo/take_a.wav", "at": 1.0, "from": 0, "to": 3.2, "db": 0, "fx": "phone"} ],
        # one entry per phrase: the part from..to of file lands at 'at'; fx "phone" = a phone-line voice (300-3400 Hz)
  "vo_crest_db": 11,                    # VO peaks held to its speech level + this, so peaks stop driving the master limiter
  "music": {"file": "music/track.wav", "at": 0, "from": 0, "db": 0,
            "end_hit": 29.4,            # or: slide the music so its last strong hit lands here (the end-card cut)
            "repeat": [8, 12, 1],       # repeat bars 8..11 once more (whole bars, never a time stretch; bar 0 is the
                                        # first downbeat after 'from': read them with audio_markers mode bars)
            "stops": [[14.6, 0.4]],     # silence the music (6 ms fades) at t for len s: a stop before a drop or the logo
            "fade_out": 1.5},
  "duck": {"db": -12, "attack": 0.08, "release": 0.35},   # music under speech: -9 light bed, -12..-15 dense music
  "sfx": [ {"t": 2.0, "file": "sfx/click.wav", "db": -6, "pan": 0} ],
  "sfx_dirs": ["sfx", "../../sound"]    # where a bare name ("click") is looked up, as name.wav / .mp3
}

Report: integrated LUFS, loudness range, true peak and "VO over music on speech" (median / p10, in dB). Aim for a
median of 10 dB or more; under 7 dB the words get lost.

Usage: python tools/audio_mix.py <mix.json> [--json]
"""
import json
import os
import re
import subprocess
import sys

try:
    import numpy as np
except ImportError:
    sys.exit("needs numpy, Pillow and scipy: python -m pip install numpy pillow scipy")
from scipy.signal import resample_poly

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import audio_markers as AM   # noqa: E402

SR = 48000


def load(path, fx=None):
    af = ["-af", "highpass=f=300,lowpass=f=3400,acompressor=threshold=0.2:ratio=4"] if fx == "phone" else []
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", *af, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def save(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", path], input=pcm, check=True)


def db2a(db): return 10 ** (db / 20)


def fades(x, ms=6):
    n = min(len(x) // 2, int(SR * ms / 1000))
    if n:
        r = np.linspace(0, 1, n)[:, None]; x[:n] *= r; x[-n:] *= r[::-1]
    return x


def place(track, clip, at):
    a = int(round(at * SR))
    if a < 0: clip, a = clip[-a:], 0
    b = min(len(track), a + len(clip))
    if b > a: track[a:b] += clip[:b - a]


def env(x, win=0.01):
    """Peak envelope per window, as a per-sample curve."""
    h = max(1, int(SR * win)); n = len(x) // h + 1
    pad = np.zeros((n * h, 2)); pad[:len(x)] = np.abs(x)
    e = pad.reshape(n, h, 2).max(axis=(1, 2))
    return np.repeat(e, h)[:len(x)]


def limiter(x, ceiling, look=0.005, release=0.06):
    """Look-ahead peak limiter: the gain is down before the peak arrives and comes back over release s."""
    e = env(x, 0.001)
    need = np.minimum(1.0, ceiling / np.maximum(e, 1e-9))
    k = int(SR * look)
    if k: need = _ahead_min(need, k)
    g = np.empty_like(need); cur = 1.0; rel = np.exp(-1 / (SR * release))
    for i in range(0, len(need), 64):   # per 64 samples: fast enough in numpy, smooth enough to hear
        blk = need[i:i + 64].min()
        cur = blk if blk < cur else cur * rel + (1 - rel) * min(1.0, blk)
        g[i:i + 64] = cur
    return x * g[:, None]


def _ahead_min(a, k):
    """Minimum over the next k samples (so the limiter acts before the peak)."""
    from scipy.ndimage import minimum_filter1d
    return minimum_filter1d(a, size=2 * k + 1, origin=-k, mode="nearest")


def true_peak(x):
    up = resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.abs(up).max() + 1e-12)


def ebur128(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    s = r.stderr[r.stderr.rfind("Summary:"):]
    get = lambda k: (lambda m: float(m.group(1)) if m else None)(re.search(k + r":\s+(-?[\d.]+)", s))
    return {"lufs_i": get("I"), "lra": get("LRA"), "true_peak": get("Peak")}


def speech_spans(vo, gap=0.6):
    e = env(vo, 0.02); thr = e.max() * db2a(-40)
    spans = AM._runs(e > thr)
    out = []
    for a, b in spans:
        if out and (a - out[-1][1]) / SR < gap: out[-1][1] = b
        else: out.append([a, b])
    return [(a, b) for a, b in out if (b - a) / SR > 0.12]


def music_source(m, base):
    """The music as it will play (from, whole-bar repeats) and where it starts (at, or slid to end_hit)."""
    src = load(os.path.join(base, m["file"]))
    src = src[int(m.get("from", 0) * SR):]
    if m.get("repeat"):
        i, j, times = (m["repeat"] + [1])[:3]
        _, bars = AM.bars(_mono22(src))
        bars = [int(t * SR) for t in bars]
        if len(bars) > j:
            a, b = bars[i], bars[j]; seg = src[a:b]
            x = min(int(0.01 * SR), len(seg)); r = np.linspace(0, 1, x)[:, None]
            nxt = src[b:b + x]; nxt = np.concatenate([nxt, np.zeros((x - len(nxt), 2))])
            parts = [src[:b]]
            for _ in range(int(times)):   # 10 ms crossfade from what would have followed into the repeated bar: no drift
                s = seg.copy(); s[:x] = s[:x] * r + nxt * (1 - r); parts.append(s)
            parts.append(src[b:]); src = np.concatenate(parts)
    at = float(m.get("at", 0))
    if m.get("end_hit") is not None:
        hits = AM.hits(_mono22(src), limit=400)
        if hits: at = float(m["end_hit"]) - hits[-1]
    return src, at


def music_track(m, src, at, n):
    tr = np.zeros((n, 2)); place(tr, src * db2a(m.get("db", 0)), at)
    for t, ln in m.get("stops", []):
        a, b = int(t * SR), int((t + ln) * SR); f = int(0.006 * SR)
        if a < n:
            tr[max(0, a - f):a] *= np.linspace(1, 0, a - max(0, a - f))[:, None]
            tr[a:b] = 0
            if b < n: tr[b:b + f] *= np.linspace(0, 1, len(tr[b:b + f]))[:, None]
    if m.get("fade_out"):
        f = min(n, int(m["fade_out"] * SR)); tr[n - f:] *= np.linspace(1, 0, len(tr[n - f:]))[:, None]
    return tr


def _mono22(x):
    return resample_poly(x.mean(axis=1), 22050, SR).astype(np.float32)


def next_out(path):
    """A new folder per round: After Effects keeps imported stems open (they cannot be overwritten) and caches them, so a
    folder that already holds a mix moves on to _v02, _v03… and the report says which one was written."""
    if not os.path.exists(os.path.join(path, "mix.wav")): return path
    m = re.match(r"(.*?)(?:_v(\d+))?$", path); stem, v = m.group(1), int(m.group(2) or 1)
    while os.path.exists(os.path.join(f"{stem}_v{v:02d}", "mix.wav")): v += 1
    return f"{stem}_v{v:02d}"


def resolve(name, base, dirs):
    if os.path.isabs(name) or os.path.exists(os.path.join(base, name)): return os.path.join(base, name)
    for d in dirs:
        for ext in ("", ".wav", ".mp3", ".aif", ".flac"):
            p = os.path.join(base, d, name + ext)
            if os.path.exists(p): return p
    raise ValueError(f"sound not found: {name} (looked in {', '.join(dirs)})")


def mix(spec_path):
    spec = json.load(open(spec_path, encoding="utf-8")); base = os.path.dirname(os.path.abspath(spec_path))
    vo_clips = []
    for v in spec.get("vo", []):
        x = load(os.path.join(base, v["file"]), v.get("fx"))
        a, b = int(v.get("from", 0) * SR), int(v["to"] * SR) if v.get("to") is not None else len(x)
        vo_clips.append((fades(x[a:b].copy(), 8) * db2a(v.get("db", 0)), float(v.get("at", 0))))
    sfx = []
    for e in spec.get("sfx", []):
        x = load(resolve(e.get("file") or e["name"], base, spec.get("sfx_dirs", ["sfx"]))) * db2a(e.get("db", 0))
        p = float(e.get("pan", 0)); x = x * np.array([min(1, 1 - p), min(1, 1 + p)])
        sfx.append((x, float(e["t"])))
    msrc, music_at = music_source(spec["music"], base) if spec.get("music") else (None, None)
    ends = [at + len(c) / SR for c, at in vo_clips + sfx] + ([music_at + len(msrc) / SR] if msrc is not None else [])
    dur = float(spec.get("duration") or (max(ends) + 0.5 if ends else 10)); n = int(dur * SR)

    vo = np.zeros((n, 2))
    for c, at in vo_clips: place(vo, c, at)
    if vo.any() and spec.get("vo_crest_db") is not None:
        speech = np.abs(vo).mean(axis=1); level = np.sqrt(np.mean(speech[speech > speech.max() * 0.05] ** 2))
        vo = limiter(vo, level * db2a(float(spec["vo_crest_db"])))
    music = music_track(spec["music"], msrc, music_at, n) if msrc is not None else np.zeros((n, 2))
    spans = speech_spans(vo) if vo.any() else []
    if spans and spec.get("music"):
        d = spec.get("duck", {}); low = db2a(d.get("db", -12)); att, rel = d.get("attack", 0.08), d.get("release", 0.35)
        g = np.ones(n)
        for a, b in spans:
            a0 = max(0, a - int(att * SR)); b1 = min(n, b + int(rel * SR))
            g[a0:a] = np.minimum(g[a0:a], np.linspace(1, low, a - a0)); g[a:b] = low
            g[b:b1] = np.minimum(g[b:b1], np.linspace(low, 1, b1 - b))
        music *= g[:, None]
    fx = np.zeros((n, 2))
    for c, at in sfx: place(fx, c, at)

    out = next_out(os.path.join(base, spec.get("out", "mix_v01"))); os.makedirs(out, exist_ok=True)
    target, ceil = float(spec.get("target_lufs", -14)), db2a(float(spec.get("ceiling_dbtp", -1)) - 0.3)
    tmp = os.path.join(out, "_premaster.wav")
    tp_ceiling = float(spec.get("ceiling_dbtp", -1)) - 0.1
    for _ in range(8):   # measure, gain to the target, limit the peaks, measure again: the limiter costs a little loudness
        total = vo + music + fx
        save(tmp, total * 0.5); m0 = ebur128(tmp)
        if m0["lufs_i"] is None: break
        miss = target - (m0["lufs_i"] + 20 * np.log10(2))
        if abs(miss) < 0.2: break
        gain = db2a(miss); vo, music, fx = vo * gain, music * gain, fx * gain
        total = vo + music + fx
        lim = limiter(total, ceil)
        # the limiter's gain, shared by the stems so they still sum to the mix
        peak = np.abs(total).max(axis=1)
        ratio = np.divide(np.abs(lim).max(axis=1), peak, out=np.ones(n), where=peak > 1e-9)
        vo, music, fx = vo * ratio[:, None], music * ratio[:, None], fx * ratio[:, None]
        over = true_peak(vo + music + fx) - tp_ceiling   # inter-sample peaks the sample limiter missed
        if over > 0: g = db2a(-over); vo, music, fx = vo * g, music * g, fx * g
    if os.path.exists(tmp): os.remove(tmp)
    total = vo + music + fx
    for name, x in (("vo", vo), ("music", music), ("sfx", fx), ("mix", total)):
        if name == "mix" or x.any(): save(os.path.join(out, name + ".wav"), x)
    rep = {"out": out, "duration": round(dur, 2), **ebur128(os.path.join(out, "mix.wav")),
           "true_peak_4x": round(true_peak(total), 2), "music_at": music_at, "vo_phrases": len(spans), "target_lufs": target}
    if spans and spec.get("music"):
        w = int(0.4 * SR); diffs = []
        speech_rms = np.sqrt(np.mean(np.concatenate([vo[a:b] for a, b in spans]) ** 2))   # windows of real speech, not the pauses
        for a, b in spans:
            for i in range(a, b - w, w):
                v = np.sqrt(np.mean(vo[i:i + w] ** 2)); mu = np.sqrt(np.mean(music[i:i + w] ** 2))
                if v > speech_rms * db2a(-20): diffs.append(20 * np.log10(v / max(mu, 1e-7)))
        if diffs: rep["vo_over_music"] = {"median": round(float(np.median(diffs)), 1), "p10": round(float(np.percentile(diffs, 10)), 1)}
    json.dump(rep, open(os.path.join(out, "mix_report.json"), "w"), indent=1)
    return rep


def report(r):
    s = (f"mix -> {r['out']}\n  {r['duration']} s, integrated {r['lufs_i']} LUFS, range {r['lra']} LU, true peak {r['true_peak']} dBTP"
         f" (4x: {r['true_peak_4x']})")
    if r.get("vo_over_music"):
        v = r["vo_over_music"]; s += f"\n  VO over music on speech: median {v['median']} dB, p10 {v['p10']} dB"
        if v["median"] < 10: s += "  <- under 10 dB: duck the music more (duck.db) or lift the VO"
    if r.get("lufs_i") is not None and r["lufs_i"] < r.get("target_lufs", -14) - 0.7:
        s += (f"\n  {r['target_lufs']} LUFS not reached under the true-peak ceiling: the peaks are too far above the body"
              " (dense hits or a lone transient). Lower the hits (sfx db), add vo_crest_db, or accept the quieter master")
    if r.get("music_at") is not None: s += f"\n  music starts at {round(r['music_at'], 3)} s"
    return s


if __name__ == "__main__":
    res = mix(sys.argv[1])
    print(json.dumps(res, indent=1) if "--json" in sys.argv else report(res))
