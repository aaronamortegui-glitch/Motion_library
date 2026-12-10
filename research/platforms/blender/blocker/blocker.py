"""3D Blocker: render a clay block-out with several camera shots (cuts) from one set, as the camera and layout guide
for a video model (Seedance 2.5 / HappyWan video-to-video on Flora), plus the first frame of every shot to be restyled
into keyframes. The recipe, prompt template and tested results are in README.md next to this file.

  python research/platforms/blender/blocker/blocker.py <shotlist.json> [--out DIR]

A shot list is the set (any mdna_3d.py scene keys: res, fps, rig, background, floor, objects...) plus "shots":
  {"name": "S1 wide", "frames": [1, 24], "camera": {mdna_3d camera: target, distance, height, azimuth, lens, move...}}
Frames are global, so object keys run across the cuts and the action stays continuous. Each shot renders on its own
camera; the shots are joined with hard cuts into blocker.mp4 (24 fps by default), and shots.json records every shot's
time range in seconds and its first frame (keyframes/<shot>.png) for the per-shot prompt.
Needs Blender 5.0+ and ffmpeg on the PATH.
"""
import argparse
import copy
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import blender3d  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shotlist")
    ap.add_argument("--out")
    a = ap.parse_args()
    src = pathlib.Path(a.shotlist).resolve()
    sl = json.loads(src.read_text(encoding="utf-8"))
    out = pathlib.Path(a.out or sl.get("out") or src.with_suffix("")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    fps = sl.get("fps", 24)
    shots = sl.pop("shots")
    clips, info = [], []
    (out / "keyframes").mkdir(exist_ok=True)
    for i, sh in enumerate(shots, 1):
        f0, f1 = sh["frames"]
        spec = copy.deepcopy(sl)
        spec["fps"] = fps
        spec["frames"] = [f0, f1]
        cam = dict(sh["camera"])
        cam.setdefault("start", f0)
        cam.setdefault("frames", f1 - f0)
        spec["camera"] = cam
        sdir = out / f"shot{i:02d}"
        spec["out"] = str(sdir)
        sp = out / f"shot{i:02d}.json"
        sp.write_text(json.dumps(spec, indent=1), encoding="utf-8")
        print(f"rendering shot {i} '{sh.get('name', '')}' frames {f0}-{f1}", flush=True)
        blender3d.render(str(sp))
        frames = sorted((sdir / "beauty").glob("frame_*.png"))
        if not frames:
            sys.exit(f"shot {i}: no frames rendered in {sdir / 'beauty'}")
        clip = out / f"shot{i:02d}.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(fps), "-start_number", str(f0),
                        "-i", str(sdir / "beauty" / "frame_%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "18", str(clip)], check=True)
        clips.append(clip)
        key = out / "keyframes" / f"shot{i:02d}.png"
        shutil.copy(frames[0], key)
        info.append({"shot": i, "name": sh.get("name", f"shot {i}"), "frames": [f0, f1],
                     "seconds": [round((f0 - shots[0]["frames"][0]) / fps, 3), round((f1 - shots[0]["frames"][0] + 1) / fps, 3)],
                     "keyframe": str(key.relative_to(out)), "camera": sh["camera"], "note": sh.get("note", "")})
    lst = out / "concat.txt"
    lst.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    str(out / "blocker.mp4")], check=True)
    (out / "shots.json").write_text(json.dumps({"fps": fps, "video": "blocker.mp4", "shots": info}, indent=1),
                                    encoding="utf-8")
    print(json.dumps({"video": str(out / "blocker.mp4"), "shots": len(info)}, indent=1))


if __name__ == "__main__":
    main()
