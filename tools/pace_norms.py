"""Builds library/pace_norms.json: how fast real motion work cuts, moves and sounds, as medians and p25-p75 per group, so a
pitch can cite numbers and tools/pace_check.py can score a render against them.

Sources (see research/references/reel_norms/SOURCE.md): 54 studio reels measured by the MotionMaxxing X kit (MIT, numbers
only) and our own 20 references (research/style_map/catalog.json). Groups: all, each source, each reel category
(brand identity, UI/SaaS, kinetic type, 2D character, studio mix, mixed media) and our energy bands (1 calm .. 5 explosive).
Profiles are our decision rules for a kind of piece (targets, not norms): a brand reel, a VO explainer, a calm brand film.

Usage: python tools/pace_norms.py            (writes library/pace_norms.json and prints a summary)
"""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NORMS = os.path.join(ROOT, "research", "references", "reel_norms")
OUT = os.path.join(ROOT, "library", "pace_norms.json")

METRICS = {
    "real_cuts_per_min": "cuts per minute, flicker runs (cuts 1-2 frames apart) counted once",
    "real_shot_median": "median shot length in seconds, flicker runs merged",
    "shots_under_0_5": "share of shots shorter than 0.5 s",
    "shots_over_2": "share of shots of 2 s or more",
    "changes_per_min": "picture changes per minute: cuts plus big changes inside a shot (morphs, swaps, reveals)",
    "flicker_per_min": "cuts inside flicker runs per minute (strobes, glitches, flash frames)",
    "still_share": "share of frames where nothing moves",
    "hold_s_per_min": "seconds per minute inside dead holds (1.5 s or more with nothing moving)",
    "freezes_per_min": "one-frame freezes inside a move per minute (a slam landing dead, a doubled frame)",
    "hit_lift": "how much more often cuts land on strong sound hits than chance would (1 = chance, 1.5+ = hit-locked)",
    "bpm": "music tempo",
    "lufs_i": "integrated loudness (LUFS)",
    "lra": "loudness range (LU)",
    "true_peak": "true peak (dBTP)",
    "wpm": "words per minute in the soundtrack (lyrics included)",
}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def mmx_reels():
    cat = {r["name"]: r for r in csv.DictReader(open(os.path.join(NORMS, "mmx_catalogue.csv"), encoding="utf-8"))}
    mot = {r["name"]: r for r in csv.DictReader(open(os.path.join(NORMS, "mmx_motion_norms.csv"), encoding="utf-8"))}
    out = []
    for r in csv.DictReader(open(os.path.join(NORMS, "mmx_digest.csv"), encoding="utf-8")):
        dur = num(r["duration"]) or 0
        c, m = cat.get(r["name"], {}), mot.get(r["name"], {})
        out.append({
            "name": r["name"], "source": "mmx", "category": c.get("category"), "realism": num(c.get("realism")),
            "duration": dur, "real_cuts_per_min": num(r["real_cuts_per_min"]), "real_shot_median": num(r["real_shot_median"]),
            "shots_under_0_5": num(r["shots_under_0_5"]), "shots_over_2": num(r["shots_over_2"]),
            "changes_per_min": num(r["changes_per_min"]),
            "flicker_per_min": round(num(r["flicker_cuts"]) * 60 / dur, 1) if dur and num(r["flicker_cuts"]) is not None else None,
            "still_share": num(m.get("still_share")), "hold_s_per_min": num(m.get("hold_s_per_min")),
            "freezes_per_min": num(m.get("stutters_per_min")),
            "hit_lift": num(r["hit_lift"]), "bpm": num(r["bpm"]), "grid_locked": r["edit_grid_locked"] == "True",
            "lufs_i": num(r["lufs_i"]), "lra": num(r["lra"]), "true_peak": num(r["true_peak_dbtp"]), "wpm": num(c.get("wpm")),
        })
    return out


def our_reels():
    cat = json.load(open(os.path.join(ROOT, "research", "style_map", "catalog.json"), encoding="utf-8"))
    out = []
    for v in cat["videos"]:
        m, mu = v.get("metrics") or {}, v.get("music") or {}
        if not m: continue
        energy = m.get("energy_score")
        out.append({
            "name": v["id"] + " " + v.get("title", ""), "source": "ours", "category": v.get("family"),
            "energy": min(5, max(1, int(round(energy / 2)))) if energy is not None else None,   # 0-10 score -> 1..5 band (0-1 counts as calm)
            "duration": m.get("duration_s"), "real_cuts_per_min": m.get("cuts_per_min"),
            "still_share": round(1 - m["motion_pct"] / 100, 3) if m.get("motion_pct") is not None else None,
            "bpm": mu.get("bpm") if mu.get("audio") else None,
        })
    return out


def stats(vals):
    v = sorted(x for x in vals if x is not None)
    if not v: return None
    q = lambda p: v[min(len(v) - 1, max(0, int(round(p * (len(v) - 1)))))]
    return {"median": round(q(0.5), 3), "p25": round(q(0.25), 3), "p75": round(q(0.75), 3), "n": len(v)}


def group(reels):
    return {k: s for k in METRICS if (s := stats(r.get(k) for r in reels))}


PROFILES = {
    "brand-reel": {"why": "a fast brand or agency reel (studio-mix and brand-identity reels sit here)",
                   "real_cuts_per_min": [45, 75], "real_shot_median": [0.5, 0.9], "changes_per_min": [120, 190],
                   "shots_over_2": [0, 0.17], "hold_s_per_min": [0, 3], "lufs_i": [-11.5, -9.5], "true_peak": [-9, -1]},
    "vo-explainer": {"why": "a launch or explainer film led by a voice-over: cut on phrases, not beats",
                     "real_cuts_per_min": [20, 50], "real_shot_median": [0.9, 2.2], "changes_per_min": [80, 160],
                     "hold_s_per_min": [0, 4], "wpm": [100, 165], "lufs_i": [-15, -13], "true_peak": [-9, -1]},
    "calm-film": {"why": "an elegant or premium brand film (energy 1-2): long eased moves, few cuts, never a dead hold",
                  "real_cuts_per_min": [8, 30], "real_shot_median": [1.5, 5], "hold_s_per_min": [0, 6],
                  "lufs_i": [-17, -14], "true_peak": [-9, -1]},
}


def main():
    reels = mmx_reels() + our_reels()
    groups = {"all": group(reels), "source:mmx": group([r for r in reels if r["source"] == "mmx"]),
              "source:ours": group([r for r in reels if r["source"] == "ours"])}
    for c in sorted({r["category"] for r in reels if r["source"] == "mmx" and r["category"]}):
        groups["category:" + c] = group([r for r in reels if r.get("category") == c])
    for e in range(1, 6):
        sub = [r for r in reels if r.get("energy") == e]
        if sub: groups[f"energy:{e}"] = group(sub)
    data = {"about": __doc__.split("\n\n")[0], "sources": "research/references/reel_norms/SOURCE.md",
            "metrics": METRICS, "profiles": PROFILES, "groups": groups, "reels": reels}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    a = groups["all"]
    print(f"{len(reels)} reels -> {os.path.relpath(OUT, ROOT)}  ({len(groups)} groups)")
    for k in ("real_cuts_per_min", "real_shot_median", "changes_per_min", "still_share", "lufs_i"):
        s = a.get(k)
        if s: print(f"  {k:20s} median {s['median']}  (p25 {s['p25']} - p75 {s['p75']}, n {s['n']})")


if __name__ == "__main__":
    main()
