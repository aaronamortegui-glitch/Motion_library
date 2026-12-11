"""BoneDry bridge (research): rigged, physically believable motion for The Agent in 3D, played back on our own build.

BoneDry (https://github.com/wrong-nebula/bonedry, MIT) is a separate engine the user installs; nothing of it is in this
repo. Find order: $MDNA_BONEDRY, D:/ai/tools/bonedry/*/.../bonedry.exe, PATH. Analysis: research/platforms/AGENT_3D_ENGINES.md.

    python tools/bonedry.py parts [--out DIR] [--height 2.2]   The Agent as rigid parts (agent_parts.glb) + rig header (agent_rig.bd)
    python tools/bonedry.py run MOTION.bd [--out motion.glb] [--parts DIR] [--preview sheet.png]
                                                             rig header + your motion lines -> an animated GLB, strict lint
    python tools/bonedry.py version

A motion file holds only the motion: the rig header defines `rig` with these joints (degrees, world axes, The Agent
faces -Y): j_yaw (body on the pedestal, Z), j_ant (antenna root, Y: side to side), j_sh_L/R (shoulders, X: negative
lifts the arm forward), j_el_L/R (elbows, X). Example:

    turn = rig | animate(name="turn", duration=0.6, fps=24, loop=false) | actuate("j_yaw", from=0, to=25, ease="cubic")
    lift = rig | animate(name="lift", duration=1.4, fps=24, loop=false) | actuate("j_yaw", from=25, to=25)
                 | actuate("j_sh_R", from=0, to=-65, ease="cubic") | actuate("j_el_R", from=0, to=-35, ease="cubic")
    clip = transition(turn, lift, duration=0.2) | secondary_chain(bones=["antenna"], halflife=0.12)

Play it in a scene: on the character object in an mdna_3d spec, "motion": "motion.glb" (and "motion_start": frame).
Each part keeps our materials and anchors ride on their own part (research/platforms/blender/mdna_3d.py).
"""
import glob
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
PARTS_SCRIPT = ROOT / "research" / "platforms" / "blender" / "agent_parts.py"
DEFAULT_PARTS = ROOT / "renders" / "3d" / "agent_parts"


def find_bonedry():
    env = os.environ.get("MDNA_BONEDRY")
    if env and pathlib.Path(env).is_file():
        return env
    hits = sorted(glob.glob("D:/ai/tools/bonedry/*/**/bonedry.exe", recursive=True))
    if hits:
        return hits[-1]
    found = shutil.which("bonedry")
    if found:
        return found
    raise FileNotFoundError("BoneDry not found: set MDNA_BONEDRY to bonedry(.exe) "
                            "(https://github.com/wrong-nebula/bonedry/releases, MIT; see research/platforms/AGENT_3D_ENGINES.md)")


def rig_header(parts_json):
    """The BoneDry rig for The Agent's rigid parts, pivots measured on the build (agent_parts.json)."""
    P = json.loads(pathlib.Path(parts_json).read_text(encoding="utf-8"))
    pv = {k: "(" + ", ".join(f"{c:.4f}" for c in v) + ")" for k, v in P["pivots"].items()}
    glb = (pathlib.Path(parts_json).parent / "agent_parts.glb").as_posix()
    L = [f'asm = load("{glb}")',
         'rig = asm | rig_from_parts(root="base", name="agent", density=900)',
         f'  | joint("j_yaw", parent="base", child="body", type="hinge", anchor={pv["yaw"]}, axis=(0,0,1), range=(-90,90))',
         f'  | joint("j_ant", parent="body", child="antenna", type="hinge", anchor={pv["antenna"]}, axis=(0,1,0), range=(-30,30))']
    for s in "LR":
        L.append(f'  | joint("j_sh_{s}", parent="body", child="upper_{s}", type="hinge", anchor={pv["shoulder_" + s]}, axis=(1,0,0), range=(-150,40))')
        L.append(f'  | joint("j_el_{s}", parent="upper_{s}", child="lower_{s}", type="hinge", anchor={pv["elbow_" + s]}, axis=(1,0,0), range=(-110,10))')
    # the arms sit against the body and the body on the pedestal by design: not collisions
    L.append('  | ' + ' | '.join(f'contact_exclude("{a}","{b}")' for a, b in
                                (("upper_L", "body"), ("lower_L", "body"), ("upper_R", "body"), ("lower_R", "body"),
                                 ("antenna", "body"), ("body", "base"), ("upper_L", "lower_L"), ("upper_R", "lower_R"))))
    return "\n".join(L) + "\n"


def parts(out=DEFAULT_PARTS, height=2.2):
    import blender3d
    out = pathlib.Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    cmd = [blender3d.find_blender(), "-b", "--factory-startup", "-P", str(PARTS_SCRIPT), "--", str(out), "--height", str(height)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    line = [ln for ln in (p.stdout or "").splitlines() if ln.startswith("MDNAPARTS ")]
    if p.returncode != 0 or not line:
        raise RuntimeError("Blender failed:\n" + "\n".join(((p.stdout or "") + (p.stderr or "")).splitlines()[-20:]))
    (out / "agent_rig.bd").write_text(rig_header(out / "agent_parts.json"), encoding="utf-8")
    return {"dir": str(out), "glb": str(out / "agent_parts.glb"), "rig": str(out / "agent_rig.bd")}


def run(motion_bd, out=None, parts_dir=DEFAULT_PARTS, preview=None, strict=True):
    """Rig header + motion -> animated GLB. Returns BoneDry's summary with its lint (warnings kept, errors raise)."""
    parts_dir = pathlib.Path(parts_dir)
    if not (parts_dir / "agent_rig.bd").exists():
        parts(parts_dir)
    motion_bd = pathlib.Path(motion_bd)
    out = pathlib.Path(out) if out else motion_bd.with_suffix(".glb")
    full = motion_bd.with_name(motion_bd.stem + ".full.bd")
    full.write_text((parts_dir / "agent_rig.bd").read_text(encoding="utf-8") + motion_bd.read_text(encoding="utf-8"), encoding="utf-8")
    cmd = [find_bonedry(), "eval", "--json"] + (["--strict"] if strict else []) + [str(full), "--out", str(out)]
    if preview:
        cmd += ["--out", str(preview)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    try:
        res = json.loads(p.stdout)
    except ValueError:
        res = {"error": ((p.stdout or "") + (p.stderr or "")).strip()[-3000:]}
    res["exit"] = p.returncode
    if p.returncode != 0:
        raise RuntimeError(f"BoneDry exit {p.returncode} (1 parse/eval, 2 strict lint, 3 I/O):\n" + json.dumps(res, indent=1)[:3000])
    res["glb"] = str(out)
    return res


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    if argv[0] == "version":
        print(subprocess.run([find_bonedry(), "--version"], capture_output=True, text=True).stdout.strip()); return 0
    if argv[0] == "parts":
        print(json.dumps(parts(opt("--out", DEFAULT_PARTS), float(opt("--height", 2.2))), indent=1)); return 0
    if argv[0] == "run":
        r = run(argv[1], opt("--out"), opt("--parts", DEFAULT_PARTS), opt("--preview"), strict="--no-strict" not in argv)
        print(json.dumps({k: r[k] for k in ("glb", "clip_name", "clip_frames", "lint", "exported") if k in r}, indent=1)); return 0
    print(__doc__); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
