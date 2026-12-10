"""Production flow, enforced: one state file per piece (production.json) with its phase, the approvals at each gate
(who, when, their words), the brief's numbers, the sync lock, the review rounds and the pre-render checklist results.
The build, mix and render tools consult it and WARN (never block, never approve for anyone) when a gate was skipped or
a review round mixes kinds of change. The phases are the skill's (.claude/skills/motion-dna/SKILL.md, "A whole piece").

  python tools/production.py init <project> --title "…" [--brand slug] [--profile vo-explainer]
  python tools/production.py status <project>
  python tools/production.py phase <project> <phase>                 (preflight brief pitch sound storyboard assets build mix review iterate)
  python tools/production.py brief <project> --length 30 --fps 30 --profile vo-explainer --cuts 20,40 --wpm 130,160 [--vo] [--copy-approved]
  python tools/production.py lock <project> phrase [--table media/<case>/timing.json]   (grid | hit | phrase | none)
  python tools/production.py approve <project> pitch --by "Name" --said "the user's words"   [--waive "why"]
  python tools/production.py round <project> [--kind motion]           (opens the next review round)
  python tools/production.py note <project> "S03, 12.3 s: the cursor is too slow" --kind motion [--brand slug --why …]
  python tools/production.py check <project> --video renders/x.mp4 [--vo mix.json | a.wav b.wav] [--loop] [--ae --comp NAME]
  python tools/production.py explain <project> <check id> "why it stays"
  python tools/production.py lead <project> on|off [--words vo_words.json --keys "fast,free"]   (rule 16 key-word lead, on by default; off for a piece without voice)
  python tools/production.py report <project> [--write]                (markdown for the case study / HANDOFF.md)

<project> is a folder (holding production.json) or a case slug (media/<slug>). MCP: production_status, production_set,
approve_phase, prerender_check; add_brand_note(project=…) also files the note in the open round.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

FILE = "production.json"
PHASES = ["preflight", "brief", "pitch", "sound", "storyboard", "assets", "build", "mix", "review", "iterate"]
GATES = ["pitch", "storyboard", "review"]            # the user's OK is needed to pass these
LOCKS = ["grid", "hit", "phrase", "none"]             # none: a silent piece (said in the pitch)
KINDS = ["layout", "typography", "motion", "effects", "color", "audio", "edit", "process"]   # = brand rule categories
# words that say which kind of change a note asks for (English and Spanish); the first kind with a hit wins
KIND_WORDS = {   # each alternative starts at a word boundary (stems may run on: "lent" is lento/lenta, never excellent)
    "audio": r"\b(music|m[uú]sica|voice|voz|vo|sfx|sound|sonido|loud|volum|duck|mix\b|mezcla|lufs)",
    "typography": r"\b(font|fuente|tipograf|typeface|kerning|tracking|bold|negrita|serif|letter|letra|size of the (title|text))",
    "color": r"\b(colou?r|hex\b|darker|lighter|brighter|oscur|claro|clara|saturat|tint|palette|paleta)|#[0-9a-f]{3,6}\b",
    "effects": r"\b(glow|blur|shadow|sombra|grain\b|grano|noise|desenfoq|brillo)",
    "edit": r"\b(cut\b|cuts\b|corte|shot|plano|scene order|orden|pace\b|ritmo|longer|shorter|m[aá]s largo|m[aá]s corto|trim|hold\b)",
    "motion": r"\b(eas(e|es|ing)\b|curve|curva|slow|fast\b|faster|lent[oa]|r[aá]pid|bounce|overshoot|anticipat|move|mueve|movim|spring|travel|arc\b|arcs\b)",
    "layout": r"\b(align|alinea|margin|margen|overlap|encima|position|posici|left\b|right\b|izquier|derech|cent(er|re|ro)|safe area|grid\b)",
}
REQUIRED = ("qa_hidden", "check_layout", "motion_qa", "blackdetect")   # a checklist without these did not check the render
NEEDS = {   # what each kind of action expects before it runs: (requirement, message when it is missing)
    "build": ["pitch", "storyboard", "lock"],
    "mix": ["pitch", "lock"],
    "render": ["pitch", "storyboard", "lock"],
    "deliver": ["pitch", "storyboard", "checks"],
}


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


# ---------------------------------------------------------------- state file
def resolve(project):
    """A folder with production.json, a path to the file itself, or a case slug under media/."""
    p = pathlib.Path(str(project))
    if p.name == FILE:
        return p.parent
    if p.is_absolute():
        return p
    if "/" in str(project) or "\\" in str(project) or p.exists():
        # relative: the current folder if it is there, else the repo (the MCP server runs from the client's folder)
        return (pathlib.Path.cwd() / p).resolve() if (pathlib.Path.cwd() / p).exists() else (ROOT / p).resolve()
    return ROOT / "media" / str(project)


def absolute(f):
    """A file named in the state is stored absolute, so a later read does not depend on the current folder."""
    if not f:
        return f
    p = pathlib.Path(str(f))
    if p.is_absolute():
        return str(p)
    return str((pathlib.Path.cwd() / p).resolve() if (pathlib.Path.cwd() / p).exists() else (ROOT / p).resolve())


def exists(project):
    return project is not None and (resolve(project) / FILE).exists()


class Lock:
    """One writer at a time on a production (two sessions, or a build tool and an approval). Re-entrant per process."""
    held = {}

    def __init__(self, project):
        self.f = resolve(project) / (FILE + ".lock")

    def __enter__(self):
        k = str(self.f)
        if Lock.held.get(k):
            Lock.held[k] += 1
            return self
        self.f.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(200):
            try:
                os.close(os.open(self.f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)); break
            except FileExistsError:
                try:
                    if time.time() - self.f.stat().st_mtime > 5:   # a writer that died (a write takes milliseconds)
                        grave = self.f.with_name(f"{self.f.name}.{os.getpid()}.{time.time_ns()}.stale")
                        os.replace(self.f, grave)   # only one waiter can move it; check it is still the stale one
                        if time.time() - grave.stat().st_mtime > 5:
                            grave.unlink(missing_ok=True)
                        elif not self.f.exists():   # a fresh lock was moved by mistake: put it back
                            os.replace(grave, self.f)
                        else:
                            grave.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
        else:   # never write over another writer, never remove its lock
            raise TimeoutError(f"{self.f.parent.as_posix()}/production.json is being written by another session: try again")
        Lock.held[k] = 1
        return self

    def __exit__(self, *a):
        k = str(self.f)
        Lock.held[k] -= 1
        if not Lock.held[k]:
            del Lock.held[k]
            self.f.unlink(missing_ok=True)


def locked(fn):
    def run(project, *a, **k):
        with Lock(project):
            return fn(project, *a, **k)
    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


def load(project):
    f = resolve(project) / FILE
    if not f.exists():
        raise FileNotFoundError(f"No production.json in {f.parent.as_posix()}: start it with production_set(project, init=…) "
                                f"or `python tools/production.py init {project} --title …`")
    return json.loads(f.read_text(encoding="utf-8"))


def save(project, s):
    d = resolve(project)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / (FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(s, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, d / FILE)
    return s


def log(s, event, detail=""):
    s.setdefault("log", []).append({"at": now(), "event": event, "detail": detail})


@locked
def init(project, title="", brand=None, profile=None, by=""):
    d = resolve(project)
    if (d / FILE).exists():
        raise FileExistsError(f"{(d / FILE).as_posix()} exists already: read it with status")
    s = {"schema": 1, "project": d.name, "title": title or d.name, "brand": brand, "created": now(), "by": by,
         "phase": "preflight", "phases": {}, "approvals": [], "skipped": [],
         "brief": {"numbers": {"profile": profile} if profile else {}, "sync_lock": None, "timing_table": None},
         "rounds": [], "checks": {}, "options": {"keyword_lead": {"on": True, "lo": 0.1, "hi": 0.3, "words": None, "keys": []}},
         "log": []}
    s["phases"]["preflight"] = {"entered": now()}
    log(s, "init", f"by {by}" if by else "")
    return save(project, s)


# ---------------------------------------------------------------- gates
def approval(s, gate):
    """The latest approval of a gate (an approval of a later round replaces an earlier one)."""
    a = [x for x in s.get("approvals", []) if x["gate"] == gate]
    if gate == "review":   # a review OK holds for its round only: a new round of changes needs a new OK
        a = [x for x in a if x.get("round", 0) >= len(s.get("rounds", []))]
    return a[-1] if a else None


def missing(s, need):
    """None when the requirement holds, else the warning to show."""
    if need in GATES:
        if approval(s, need):
            return None
        return (f"the {need} has no recorded OK (gate). Show it to the user and record their words with "
                f"approve_phase(gate='{need}', by=…, said=…), or waive it the same way with their reason")
    if need == "lock":
        b = s["brief"]
        if not b.get("sync_lock"):
            return "no sync lock named (grid, hit, phrase, or none for a silent piece): production_set(sync_lock=…) after the sound phase"
        if b["sync_lock"] != "none" and not b.get("timing_table"):
            return f"the {b['sync_lock']} lock has no timing table (phrase/beat → time): production_set(timing_table=<file>)"
        return None
    if need == "checks":
        c = s.get("checks", {}).get("prerender")
        if not c:
            return "the pre-render checklist never ran: prerender_check(project, comp, video)"
        if s.get("last_build_ts", 0) > c.get("ts", 0):
            return f"the pre-render checklist ({c['at']}) is older than the last build change ({s['last_build']}): run it again"
        if c.get("round", 0) != len(s.get("rounds", [])):
            return f"the pre-render checklist ran in review round {c.get('round', 0)}, before round {len(s['rounds'])}'s changes: run it again"
        out = []
        open_ = [i for i in c["items"] if i["status"] in ("fail", "warn") and not i.get("explained")]
        if open_:
            out.append("pre-render items still open: " + ", ".join(f"{i['id']} ({i['status']})" for i in open_) +
                       ": fix them, or explain each with production_set(explain={id: why})")
        sk = not_run(c["items"])
        if sk:
            out.append("the pre-render checklist could not run " + ", ".join(sk) + " (SKIP is not a pass): run it with comp and video")
        return "; ".join(out) or None
    raise KeyError(need)


def not_run(items):
    """Required checks that are skipped or absent (After Effects failed before adding them): none of them passed."""
    ran = {i["id"] for i in items if i["status"] != "skipped"}
    return [r for r in REQUIRED if r not in ran]


def round_problem(s):
    r = s["rounds"][-1] if s.get("rounds") else None
    if not r or r.get("closed"):
        return None
    kinds = sorted({n["kind"] for n in r["notes"] if n.get("kind")} | ({r["kind"]} if r.get("kind") else set()))
    if len(kinds) > 1:
        return (f"review round {r['n']} mixes kinds of change ({', '.join(kinds)}): one kind per round. Do "
                f"{r.get('kind') or kinds[0]} now and move the rest to the next round (production_set(round='new', kind=…))")
    return None


def warnings(s, action):
    """What is skipped before `action` (build | mix | render | deliver). Words only: nothing is ever blocked."""
    out = [m for m in (missing(s, n) for n in NEEDS[action]) if m]
    rp = round_problem(s)
    if rp and action in ("build", "render", "deliver"):
        out.append(rp)
    return out


@locked
def consult(project, action, tool=""):
    """Called by the build, mix and render tools. Returns the warnings, logs a skipped gate once per state, never blocks."""
    s = load(project)
    w = warnings(s, action)
    if action == "build":
        s["last_build"], s["last_build_ts"] = now(), time.time()
    if w:
        key = action + "|" + "|".join(w)
        if s.get("_last_warned", {}).get(action) != key:
            log(s, "skipped", f"{tool or action} ran with: " + "; ".join(w))
            s.setdefault("_last_warned", {})[action] = key
    save(project, s)
    return w


@locked
def set_phase(project, phase, by=""):
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {', '.join(PHASES)}")
    s = load(project)
    i = PHASES.index(phase)
    skipped = [g for g in GATES if PHASES.index(g) < i and not approval(s, g)]
    moved = s["phase"] != phase
    if moved:
        s["phases"].setdefault(s["phase"], {})["left"] = now()
        s["phases"].setdefault(phase, {})["entered"] = now()
        s["phase"] = phase
        log(s, "phase", phase + (f" by {by}" if by else ""))
    w = [f"moved to {phase} with the {g} gate still open (no OK recorded)" for g in skipped]
    if moved and w:
        log(s, "skipped", "; ".join(w))
        s["skipped"] = sorted(set(s.get("skipped", [])) | set(skipped))
    save(project, s)
    return w


@locked
def approve(project, gate, by, said, waive=None):
    """Records the user's OK (or their reason to skip a gate). It needs who and their words: Claude never approves."""
    if gate not in GATES:
        raise ValueError(f"gate must be one of {', '.join(GATES)}")
    if not (by or "").strip() or not (said or "").strip():
        raise ValueError("an approval needs by (who) and said (their words, quoted): only the user approves a gate")
    s = load(project)
    w = [f"the {g} gate before it has no OK" for g in GATES[:GATES.index(gate)] if not approval(s, g)]
    if gate == "pitch":
        n = s["brief"]["numbers"]
        lacks = [k for k in ("length_s", "profile") if not n.get(k)]
        if not s["brief"].get("sync_lock"):
            lacks.append("sync lock")
        if lacks:
            w.append("the pitch is approved without its numbers: " + ", ".join(lacks))
    if gate == "review":
        m = missing(s, "checks")
        if m:
            w.append(m)
        rp = round_problem(s)
        if rp:
            w.append(rp)
    rec = {"gate": gate, "by": by.strip(), "at": now(), "said": said.strip(), "round": len(s.get("rounds", []))}
    if waive:
        rec["waived"] = waive
    if w:
        rec["open_when_approved"] = w
    s["approvals"].append(rec)
    log(s, "waived" if waive else "approved", f"{gate} by {by}")
    if gate == "review":
        log(s, "deliverable", f"round {rec['round']} approved for delivery")
    elif not waive and PHASES.index(s["phase"]) <= PHASES.index(gate):
        nxt = PHASES[PHASES.index(gate) + 1]
        s["phases"].setdefault(s["phase"], {})["left"] = now()
        s["phases"].setdefault(nxt, {})["entered"] = now()
        s["phase"] = nxt
    save(project, s)
    return rec, w


@locked
def set_brief(project, **numbers):
    s = load(project)
    n = s["brief"]["numbers"]
    for k, v in numbers.items():
        if v is not None:
            n[k] = v
    if numbers.get("profile"):
        norms = json.loads((ROOT / "library" / "pace_norms.json").read_text(encoding="utf-8"))
        if numbers["profile"] not in norms["profiles"]:
            raise ValueError(f"unknown pace profile {numbers['profile']}: {', '.join(norms['profiles'])}")
    log(s, "brief", ", ".join(f"{k}={v}" for k, v in numbers.items() if v is not None))
    return save(project, s)


@locked
def set_table(project, table):
    """The timing table alone: the lock itself is named in the pitch, never assumed."""
    s = load(project)
    s["brief"]["timing_table"] = absolute(table)
    log(s, "timing table", str(table))
    return save(project, s)


@locked
def set_lock(project, lock, table=None):
    if lock not in LOCKS:
        raise ValueError(f"sync lock must be one of {', '.join(LOCKS)}")
    s = load(project)
    s["brief"]["sync_lock"] = lock
    if table:
        s["brief"]["timing_table"] = absolute(table)
    log(s, "lock", lock + (f" ({table})" if table else ""))
    return save(project, s)


# ---------------------------------------------------------------- review rounds
def guess_kind(text):
    t = text.lower()
    for k, rx in KIND_WORDS.items():
        if re.search(rx, t):
            return k
    return None


@locked
def new_round(project, kind=None):
    if kind and kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    s = load(project)
    if s["rounds"] and not s["rounds"][-1].get("closed"):
        s["rounds"][-1]["closed"] = now()
    r = {"n": len(s["rounds"]) + 1, "kind": kind, "opened": now(), "closed": None, "notes": []}
    s["rounds"].append(r)
    if s["phase"] == "review":   # a round during the build keeps its phase
        s["phases"].setdefault(s["phase"], {})["left"] = now()
        s["phases"].setdefault("iterate", {})["entered"] = now()
        s["phase"] = "iterate"
    log(s, "round", f"{r['n']} ({kind or 'kind set by its first note'})")
    save(project, s)
    return r


@locked
def add_note(project, text, kind=None, scene=None, t=None, by="", brand_rule=None):
    """Files a review note in the open round (opens round 1 if none). Returns (note, warnings)."""
    s = load(project)
    k = kind if kind in KINDS else guess_kind(text)
    open_round = bool(s.get("rounds")) and not s["rounds"][-1].get("closed")
    if PHASES.index(s["phase"]) < PHASES.index("build") and not s.get("checks", {}).get("prerender") and not open_round:
        # a pitch or storyboard note: kept with its phase, no round yet (from the build on, notes are review rounds)
        n = {"at": now(), "text": text, "kind": k, "scene": scene, "t": t, "by": by, "phase": s["phase"]}
        if brand_rule:
            n["brand_rule"] = brand_rule
        if not any(x["text"].strip().lower() == text.strip().lower() and x["phase"] == s["phase"] for x in s.setdefault("phase_notes", [])):
            s["phase_notes"].append(n)
            log(s, "note", f"{s['phase']} · {k} · {text[:80]}")
            save(project, s)
        return n, []
    if not s["rounds"] or s["rounds"][-1].get("closed"):
        new_round(project)
        s = load(project)
    r = s["rounds"][-1]
    for x in r["notes"]:   # the same note twice (a retry) is filed once
        if x["text"].strip().lower() == text.strip().lower():
            return x, []
    w = []
    if not k:
        w.append("could not tell the kind of change: say it (layout, typography, motion, effects, color, audio, edit, process)")
    if not r.get("kind") and k:
        r["kind"] = k
    n = {"at": now(), "text": text, "kind": k, "scene": scene, "t": t, "by": by}
    if brand_rule:
        n["brand_rule"] = brand_rule
    if not (scene or t is not None or re.search(r"\b[sS]\d+\b|\d+(\.\d+)?\s*s\b", text)):
        w.append("a note works by scene and second (\"S03, 12.3 s, …\"): ask where it happens")
    if k and r.get("kind") and k != r["kind"]:
        n["other_kind"] = True
        w.append(f"round {r['n']} is about {r['kind']}; this note is {k}: keep it for the next round, or say why both go together")
    r["notes"].append(n)
    log(s, "note", f"round {r['n']} · {k} · {text[:80]}")
    save(project, s)
    return n, w


@locked
def explain(project, item, why):
    s = load(project)
    c = s.get("checks", {}).get("prerender")
    if not c:
        raise ValueError("no pre-render checklist recorded yet")
    for i in c["items"]:
        if i["id"] == item:
            i["explained"] = why
            log(s, "explained", f"{item}: {why}")
            save(project, s)
            return i
    raise KeyError(f"no check {item}: {', '.join(i['id'] for i in c['items'])}")


def lead_option(s):
    """Rule 16 key-word lead (adopted 2026-12-10): on unless turned off; older files without the option count as on."""
    return s.get("options", {}).get("keyword_lead") or {"on": True, "lo": 0.1, "hi": 0.3, "words": None, "keys": []}


@locked
def set_lead(project, on, words=None, keys=None, lo=None, hi=None):
    s = load(project)
    o = s["options"].setdefault("keyword_lead", lead_option(s))
    o["on"] = bool(on)
    if words:
        o["words"] = absolute(words)
    if keys:
        o["keys"] = [k.strip() for k in (keys.split(",") if isinstance(keys, str) else keys) if k.strip()]
    if lo is not None:
        o["lo"] = float(lo)
    if hi is not None:
        o["hi"] = float(hi)
    log(s, "option", f"keyword_lead {'on' if on else 'off'}")
    return save(project, s)


# ---------------------------------------------------------------- the pre-render checklist (CLAUDE.md, one command)
def _ff(args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def lufs(path, start=None, end=None):
    pre = (["-ss", str(start)] if start is not None else []) + (["-to", str(end)] if end is not None else [])
    r = _ff(pre + ["-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    s = r.stderr[r.stderr.rfind("Summary:"):]
    get = lambda k: (lambda m: (None if m.group(1) == "-inf" else float(m.group(1))) if m else None)(re.search(k + r":\s+(-?[\d.]+|-inf)", s))
    return {"lufs_i": get("I"), "true_peak": get("Peak")}


def vo_segments(vo):
    """VO lines to level: a mix.json (its vo entries, from..to) or a list of audio files."""
    if not vo:
        return []
    if isinstance(vo, (str, pathlib.Path)) and str(vo).endswith(".json"):
        spec = json.loads(pathlib.Path(vo).read_text(encoding="utf-8"))
        base = pathlib.Path(vo).resolve().parent
        return [(str((base / v["file"]).resolve()), v.get("from"), v.get("to"), float(v.get("db", 0))) for v in spec.get("vo", []) if v.get("file")]
    files = [vo] if isinstance(vo, (str, pathlib.Path)) else vo
    return [(str(f), None, None, 0.0) for f in files]


def check_voice(vo, tol=1.5):
    seg = vo_segments(vo)
    if not seg:
        return {"status": "skipped", "summary": "no VO lines given (vo= a mix.json or the line files): nothing to level"}
    rows = []
    for f, a, b, g in seg:   # the mix's own gain per line counts: the check reads what the mix plays
        m = lufs(f, a, b)
        rows.append({"file": f, "from": a, "to": b, "db": g, "lufs_i": None if m["lufs_i"] is None else round(m["lufs_i"] + g, 2)})
    vals = [r["lufs_i"] for r in rows if r["lufs_i"] is not None]
    if len(vals) < len(rows):
        return {"status": "fail", "summary": f"{len(rows) - len(vals)} VO line(s) read silent", "details": rows}
    spread = round(max(vals) - min(vals), 2)
    lo = min(rows, key=lambda r: r["lufs_i"])
    return {"status": "pass" if spread <= tol else "warn", "details": rows,
            "summary": f"{len(rows)} VO lines, spread {spread} LU (≤ {tol})" +
                       ("" if spread <= tol else f": the quietest is {pathlib.Path(lo['file']).name} at {lo['lufs_i']} LUFS")}


def check_master(video, target=-14.0, ceiling=-1.0):
    m = lufs(video)
    if m["lufs_i"] is None:
        return {"status": "skipped", "summary": "the render has no sound (or it is silent)"}
    off = round(m["lufs_i"] - target, 1)
    tp = m["true_peak"]
    bad = abs(off) > 1.0 or (tp is not None and tp > ceiling)
    return {"status": "warn" if bad else "pass", "details": m,
            "summary": f"master {m['lufs_i']} LUFS (target {target}, {off:+} LU), true peak {tp} dBTP (ceiling {ceiling})"}


def fps_of(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                        "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    a, _, b = (r.stdout.strip() or "30/1").partition("/")
    return float(a) / float(b or 1)


def check_black(video):
    # CLAUDE.md says d=0.04: at 30 fps one frame is 0.033 s and slips under it, so the window is held under one frame
    d = round(min(0.04, 0.9 / fps_of(video)), 4)
    r = _ff(["-i", str(video), "-vf", f"blackdetect=d={d}:pix_th=0.10", "-an", "-f", "null", "-"])
    spans = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]
    if not spans:
        return {"status": "pass", "summary": f"no black frames (blackdetect d={d})"}
    return {"status": "fail", "details": spans,
            "summary": "black at " + ", ".join(f"{a:.2f}-{b:.2f}s" for a, b in spans[:8]) + (" …" if len(spans) > 8 else "") +
                       " (a fade to black on purpose: explain it)"}


def check_motion(video, loop=False):
    import motion_qa
    r = motion_qa.analyse(video, loop)
    if "error" in r:
        return {"status": "fail", "summary": r["error"]}
    prob = [f"jump {j['t']}s" for j in r["jumps"]] + [f"frozen {h['from']}-{h['to']}s" for h in r["holds"]]
    if r["seam"] and not r["seam"]["ok"]:
        prob.append(f"loop seam {r['seam']['ratio']}x a step")
    return {"status": "warn" if prob else "pass", "details": {k: r[k] for k in ("jumps", "holds", "seam", "poster")},
            "summary": ("; ".join(prob[:8]) if prob else "no one-frame pops, no frozen hold over 3 s" + (", the loop closes" if loop else "")) +
                       f"; poster frame {r['poster']['t']} s"}


def check_pace(video, s, profile=None):
    import pace_check as pc
    n = s["brief"]["numbers"]
    prof = profile or n.get("profile")
    o = lead_option(s)
    res = pc.check(str(video), "all", prof)
    bad = [f"{r['metric']} {r['value']} ({r['vs_target']}, target {r['target'][0]}-{r['target'][1]})"
           for r in res["scorecard"]["rows"] if r.get("vs_target") in ("low", "high")]
    rng = {"real_cuts_per_min": "cuts", "real_shot_median": "shot_median", "changes_per_min": "changes"}
    for metric, key in rng.items():   # the brief's own ranges, when it set them
        if isinstance(n.get(key), list) and res.get(metric) is not None:
            lo, hi = n[key]
            if not lo <= res[metric] <= hi:
                bad.append(f"{metric} {res[metric]} outside the brief's {lo}-{hi}")
    if n.get("length_s") and abs(res["duration"] - float(n["length_s"])) > 0.5:
        bad.append(f"runs {res['duration']} s, the brief says {n['length_s']} s")
    if res["holds"]:
        bad.append("dead holds at " + ", ".join(f"{a}-{b}s" for a, b in res["holds"]))
    out = {"status": "warn" if bad else "pass", "details": {"timeline": res["timeline"], "profile": prof,
                                                           "rows": res["scorecard"]["rows"]},
           "summary": ("; ".join(bad) if bad else f"pace in range{' of ' + prof if prof else ''}") + f" · timeline {res['timeline']}"}
    lead = None
    if o.get("on") and s["brief"].get("sync_lock") != "none":   # a silent piece has no key words to lead
        if not (o.get("words") and o.get("keys")):
            lead = {"status": "skipped", "summary": "key-word lead (rule 16) has no words file or keys yet: production_set(keyword_lead={words, keys}), or sync_lock='none' for a piece without voice"}
        else:
            words = json.loads(pathlib.Path(o["words"]).read_text(encoding="utf-8"))
            if isinstance(words, dict):
                words = words.get("words", words.get("segments", []))
            words = [{"w": x.get("w", x.get("word", x.get("text", ""))), "s": x.get("s", x.get("start", 0))} if isinstance(x, dict)
                     else {"w": x[2], "s": x[0]} for x in words]
            k = pc.keyword_lead(words, o["keys"], res["cut_times"] + res.get("change_times", []), o.get("lo", 0.1), o.get("hi", 0.3))
            off = [x for x in k if x["status"] != "ok"]
            lead = {"status": "warn" if off else "pass", "details": k,
                    "summary": pc.lead_report(k, o.get("lo", 0.1), o.get("hi", 0.3)).replace("\n", "; ")}
    return out, lead


def ae_items(ae, comp, comps=None, frames=None, out_dir=None):
    """qa_hidden, check_layout and the key-beat frames, through a run_jsx-like callable ae(body, timeout) -> text."""
    js = json.dumps
    items = []
    t = ae(f'$.evalFile(new File(SS_ROOT + "/tools/qa_hidden.jsx")); return QA_HIDDEN({js(comp)});', 300)
    if t.startswith("no comp "):
        return [{"id": "qa_hidden", "status": "fail", "summary": t}]
    counts = {k: int(v) for k, v in re.findall(r"^(COVERED|SHORT FOOTAGE|DISABLED|OPACITY 0) \((\d+)\)", t, re.M)}
    n = sum(counts.values())
    items.append({"id": "qa_hidden", "status": "warn" if n else "pass", "details": t,
                  "summary": ", ".join(f"{k.lower()} {v}" for k, v in counts.items()) + (": explain each line" if n else "")})
    names = comps or [comp]
    t = ae(f"$.global.QA_COMPS = {js(names)}; QA_COMPS = {js(names)}; return String($.evalFile(new File(SS_ROOT + \"/tools/check_layout.jsx\")));", 300)
    m = re.search(r"(\d+) warnings", t)
    w = int(m.group(1)) if m else -1
    items.append({"id": "check_layout", "status": "pass" if w == 0 else "warn", "details": t,
                  "summary": t.splitlines()[0] if t else "no answer"})
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        body = f"""var c = null; for (var i = 1; i <= app.project.numItems; i++) {{ var it = app.project.item(i); if (it instanceof CompItem && it.name === {js(comp)}) c = it; }}
if (!c) return "no comp";
var T = {js(frames or [])}, f = c.frameDuration;
if (!T.length) {{
  var mk = c.markerProperty; for (var k = 1; k <= mk.numKeys; k++) T.push(mk.keyTime(k));
  for (var j = 1; j <= c.numLayers; j++) {{ var L = c.layer(j); if (!(L.source instanceof CompItem)) continue;
    T.push(Math.max(0, L.inPoint) + 0.5); if (L.outPoint < c.duration) T.push(L.outPoint - f); }}
  if (!T.length) for (var s = 0.5; s < c.duration; s += 2) T.push(s);
}}
var seen = {{}}, out = []; T.sort(function (a, b) {{ return a - b; }});
for (var q = 0; q < T.length && out.length < 24; q++) {{ var tt = Math.min(c.duration - f, Math.max(0, Math.round(T[q] / f) * f));
  var key = tt.toFixed(3); if (seen[key]) continue; seen[key] = 1;
  var p = {js(out_dir.as_posix())} + "/frame_" + key.replace(".", "_") + ".png"; c.saveFrameToPng(tt, new File(p)); out.push(p); }}
return out.join("\\n");"""
        paths = [p for p in ae(body, 300).splitlines() if p.strip()]
        if paths == ["no comp"]:
            paths = []
        for _ in range(240):
            if all(pathlib.Path(p).exists() and pathlib.Path(p).stat().st_size > 0 for p in paths):
                break
            time.sleep(0.25)
        items.append({"id": "frames", "status": "look" if paths else "fail", "details": paths,
                      "summary": f"{len(paths)} key-beat frames in {out_dir.as_posix()}: open and look at each (supers, UI blocks, "
                                 "callouts, overlays crossing a cut)" if paths else "no frames written"})
    return items


def prerender(project, video=None, comp=None, comps=None, vo=None, frames=None, loop=False, profile=None, ae=None,
              render=None, target_lufs=None):
    """Runs CLAUDE.md's 'Before every render' list as one command and records every result in production.json.
    ae: run_jsx-like callable for the After Effects items (left out: they are recorded as skipped, not as passed).
    render: callable(comp) -> video path, used when no video is given."""
    s = load(project)
    d = resolve(project)
    rnd = len(s.get("rounds", []))
    video = absolute(video) if video else video
    if vo:
        vo = absolute(vo) if isinstance(vo, (str, pathlib.Path)) else [absolute(v) for v in vo]
    items = []
    if ae and comp:
        try:
            items += ae_items(ae, comp, comps, frames, d / "review" / f"round_{rnd}")
        except Exception as e:   # AE busy or closed: say so, the file items still run
            items.append({"id": "after_effects", "status": "fail", "summary": f"After Effects items did not run: {e}"})
    else:
        for i in ("qa_hidden", "check_layout", "frames"):
            items.append({"id": i, "status": "skipped", "summary": "needs After Effects (MCP prerender_check, or --ae --comp)"})
    if not video and render and comp:
        video = render(comp)
    def safe(i, fn, *a):   # one check that crashes is recorded as a fail; the others still run and are recorded
        try:
            return {"id": i, **fn(*a)}
        except Exception as e:
            return {"id": i, "status": "fail", "summary": f"the check crashed: {e}"}
    if video and pathlib.Path(video).exists():
        video = str(pathlib.Path(video).resolve())
        items.append(safe("motion_qa", check_motion, video, loop))
        try:
            pace, lead = check_pace(video, s, profile)
            items.append({"id": "pace_check", **pace})
            if lead:
                items.append({"id": "keyword_lead", **lead})
        except Exception as e:
            items.append({"id": "pace_check", "status": "fail", "summary": f"the check crashed: {e}"})
        items.append(safe("master_loudness", check_master, video, target_lufs or s["brief"]["numbers"].get("lufs", -14.0)))
        items.append(safe("blackdetect", check_black, video))
    else:
        for i in ("motion_qa", "pace_check", "master_loudness", "blackdetect"):
            items.append({"id": i, "status": "skipped", "summary": "no render to read (video=…)" + (f": {video} not found" if video else "")})
    items.append(safe("voice_levels", check_voice, vo or s.get("audio", {}).get("mix")))
    for i in items:   # what an explanation is tied to: the finding itself, not only its counts
        i["key"] = hashlib.sha1(json.dumps([i.get("summary"), i.get("details")], sort_keys=True, default=str).encode()).hexdigest()[:12]
    with Lock(project):
        return _record(project, items, comp, video, rnd)


def _record(project, items, comp, video, rnd):
    s = load(project)   # the checks took a while: re-read before writing
    old = {i["id"]: i for i in (s.get("checks", {}).get("prerender") or {}).get("items", [])}
    for i in items:   # an explanation stays while the finding has not changed
        o = old.get(i["id"])
        if o and o.get("explained") and o.get("key") == i.get("key"):
            i["explained"] = o["explained"]
    ran = [i for i in items if i["status"] != "skipped"]
    rec = {"at": now(), "ts": time.time(), "comp": comp, "video": str(video) if video else None, "round": rnd, "items": items,
           "ok": bool(ran) and not not_run(items)
                 and all(i["status"] in ("pass", "look") or i.get("explained") for i in ran)}
    s.setdefault("checks", {})["prerender"] = rec
    hist = s["checks"].setdefault("history", [])
    hist.append({"at": rec["at"], "round": rnd, "ok": rec["ok"], "open": [i["id"] for i in items if i["status"] in ("fail", "warn") and not i.get("explained")]})
    s["checks"]["history"] = hist[-20:]
    log(s, "prerender", ("ok" if rec["ok"] else "open: " + ", ".join(hist[-1]["open"])))
    save(project, s)
    return rec


def check_report(rec):
    mark = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "skipped": "SKIP", "look": "LOOK"}
    L = [f"pre-render checklist {rec['at']} · round {rec['round']} · " + ("all clear" if rec["ok"] else "not clear: items open or not run")]
    for i in rec["items"]:
        L.append(f"  {mark.get(i['status'], i['status']):4s} {i['id']:15s} {i['summary']}" + (f"  [explained: {i['explained']}]" if i.get("explained") else ""))
    return "\n".join(L)


# ---------------------------------------------------------------- status and report
def status(project):
    s = load(project)
    L = [f"{s['title']} · phase {s['phase']} · {resolve(project).as_posix()}/{FILE}"]
    if s.get("brand"):
        L.append(f"brand {s['brand']}: read it (get_brand) and file each review note with add_brand_note(project={s['project']!r})")
    for g in GATES:
        a = approval(s, g)
        if g == "review" and not a and any(x["gate"] == "review" for x in s["approvals"]):
            L.append(f"  gate review     open for round {len(s['rounds'])} (an earlier round was approved)"); continue
        L.append(f"  gate {g:10s} " + (f"{'waived' if a.get('waived') else 'OK'} by {a['by']} {a['at']}: \"{a['said'][:70]}\"" +
                                       (f" (reason: {a['waived']})" if a.get("waived") else "") if a else "open"))
    b = s["brief"]
    n = b["numbers"]
    L.append("  numbers  " + (", ".join(f"{k} {v}" for k, v in n.items()) or "none yet (pitch with numbers: length_s, profile, cuts, wpm…)"))
    L.append(f"  sync lock {b.get('sync_lock') or 'not named'}" + (f" · timing table {b['timing_table']}" if b.get("timing_table") else ""))
    if s.get("phase_notes"):
        L.append(f"  notes before the build: {len(s['phase_notes'])} (" + ", ".join(sorted({n['phase'] for n in s['phase_notes']})) + ")")
    if s.get("rounds"):
        r = s["rounds"][-1]
        L.append(f"  round {r['n']} ({r.get('kind') or 'kind not set'}{', closed' if r.get('closed') else ''}): {len(r['notes'])} notes")
    c = s.get("checks", {}).get("prerender")
    L.append("  pre-render " + (f"{c['at']}: {'all clear' if c['ok'] else 'items open'}" if c else "never run"))
    if not lead_option(s).get("on"):
        L.append("  key-word lead check (rule 16) turned off")
    nxt = {"preflight": "build", "brief": "build", "pitch": "build", "sound": "build", "storyboard": "build", "assets": "build",
           "build": "build", "mix": "mix", "review": "deliver", "iterate": "render"}[s["phase"]]
    w = warnings(s, nxt)
    if w:
        L.append(f"before the next {nxt}:")
        L += [f"  ! {x}" for x in w]
    sk = [e for e in s.get("log", []) if e["event"] == "skipped"]
    if sk:
        L.append(f"skipped so far: {len(sk)} time(s), last {sk[-1]['at']}: {sk[-1]['detail'][:160]}")
    return "\n".join(L)


def report(project):
    """Markdown for the case study (docs/case-studies) and HANDOFF.md: the record of how the piece was made."""
    s = load(project)
    L = [f"## Production record: {s['title']}", "", "| Gate | By | When | Their words |", "|---|---|---|---|"]
    for a in s["approvals"]:
        cell = lambda x: str(x).replace("|", "/").replace("\n", " ")
        L.append(f"| {a['gate']}{' (waived: ' + cell(a['waived']) + ')' if a.get('waived') else ''} | {cell(a['by'])} | {a['at']} | {cell(a['said'])} |")
    n = s["brief"]["numbers"]
    L += ["", "**Numbers:** " + (", ".join(f"{k} {v}" for k, v in n.items()) or "none") +
          f" · **sync lock:** {s['brief'].get('sync_lock') or '-'}", ""]
    if s.get("phase_notes"):
        L.append("**Notes before the build**")
        L += [f"- {x['phase']}: {x['text']}" for x in s["phase_notes"]]
        L.append("")
    for r in s.get("rounds", []):
        L.append(f"**Round {r['n']} ({r.get('kind') or '-'})**")
        sc = lambda v: (v if str(v).upper().startswith("S") else "S" + str(v)) + ", "
        L += [f"- {sc(x['scene']) if x.get('scene') else ''}{(str(x['t']) + ' s, ') if x.get('t') is not None else ''}{x['text']}"
              + (" *(other kind)*" if x.get("other_kind") else "") for x in r["notes"]]
        L.append("")
    c = s.get("checks", {}).get("prerender")
    if c:
        L += ["**Pre-render checklist** (" + c["at"] + ")", "", "| Check | Result | Note |", "|---|---|---|"]
        L += [f"| {i['id']} | {i['status']} | {i['summary'].replace('|', '/')}{' (explained: ' + i['explained'] + ')' if i.get('explained') else ''} |" for i in c["items"]]
    sk = [e for e in s.get("log", []) if e["event"] in ("skipped", "waived")]
    if sk:
        L += ["", "**Gates skipped or waived:**"] + [f"- {e['at']}: {e['detail']}" for e in sk]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- CLI
def _ae_via_bridge():
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import ss_motion_mcp as M   # the MCP server's bridge (one AE, one inbox)
    return lambda body, timeout=180: M.run_jsx(body, timeout=timeout, includes=())


def main():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("init"); a.add_argument("project"); a.add_argument("--title", default=""); a.add_argument("--brand")
    a.add_argument("--profile"); a.add_argument("--by", default="")
    a = sp.add_parser("status"); a.add_argument("project")
    a = sp.add_parser("phase"); a.add_argument("project"); a.add_argument("phase"); a.add_argument("--by", default="")
    a = sp.add_parser("brief"); a.add_argument("project")
    for k in ("length", "fps", "lufs"):
        a.add_argument("--" + k, type=float)
    for k in ("cuts", "shot-median", "changes", "wpm"):
        a.add_argument("--" + k, help="lo,hi")
    a.add_argument("--profile"); a.add_argument("--formats"); a.add_argument("--device"); a.add_argument("--vo", action="store_true")
    a.add_argument("--copy-approved", action="store_true")
    a = sp.add_parser("lock"); a.add_argument("project"); a.add_argument("lock"); a.add_argument("--table")
    a = sp.add_parser("approve"); a.add_argument("project"); a.add_argument("gate"); a.add_argument("--by", required=True)
    a.add_argument("--said", required=True); a.add_argument("--waive")
    a = sp.add_parser("round"); a.add_argument("project"); a.add_argument("--kind")
    a = sp.add_parser("note"); a.add_argument("project"); a.add_argument("text"); a.add_argument("--kind"); a.add_argument("--scene")
    a.add_argument("--t", type=float); a.add_argument("--by", default=""); a.add_argument("--brand"); a.add_argument("--why", default="")
    a = sp.add_parser("check"); a.add_argument("project"); a.add_argument("--video"); a.add_argument("--vo", nargs="*")
    a.add_argument("--loop", action="store_true"); a.add_argument("--profile"); a.add_argument("--ae", action="store_true")
    a.add_argument("--comp"); a.add_argument("--comps", nargs="*"); a.add_argument("--frames", help="t1,t2,…")
    a = sp.add_parser("explain"); a.add_argument("project"); a.add_argument("item"); a.add_argument("why")
    a = sp.add_parser("lead"); a.add_argument("project"); a.add_argument("state", choices=["on", "off"]); a.add_argument("--words")
    a.add_argument("--keys"); a.add_argument("--lo", type=float); a.add_argument("--hi", type=float)
    a = sp.add_parser("report"); a.add_argument("project"); a.add_argument("--write", action="store_true")
    o = ap.parse_args()
    rng = lambda v: [float(x) for x in v.split(",")] if v else None
    P = o.project
    if o.cmd == "init":
        init(P, o.title, o.brand, o.profile, o.by); print(status(P))
    elif o.cmd == "status":
        print(status(P))
    elif o.cmd == "phase":
        for w in set_phase(P, o.phase, o.by): print("WARN " + w)
        print(status(P))
    elif o.cmd == "brief":
        set_brief(P, length_s=o.length, fps=o.fps, lufs=o.lufs, cuts=rng(o.cuts), shot_median=rng(o.shot_median),
                  changes=rng(o.changes), wpm=rng(o.wpm), profile=o.profile, formats=o.formats.split(",") if o.formats else None,
                  device=o.device, vo=True if o.vo else None, copy_approved=True if o.copy_approved else None)
        print(status(P))
    elif o.cmd == "lock":
        set_lock(P, o.lock, o.table); print(status(P))
    elif o.cmd == "approve":
        rec, w = approve(P, o.gate, o.by, o.said, o.waive)
        for x in w: print("WARN " + x)
        print(f"recorded: {rec['gate']} by {rec['by']} at {rec['at']}")
    elif o.cmd == "round":
        r = new_round(P, o.kind); print(f"round {r['n']} open ({r['kind'] or 'kind set by its first note'})")
    elif o.cmd == "note":
        rule = None
        if o.brand:
            import brand as B
            r = B.note(o.brand, o.text, o.kind or guess_kind(o.text) or "process", o.why, load(P)["project"], o.by)
            rule = {"brand": o.brand, "id": r["id"]}
        n, w = add_note(P, o.text, o.kind, o.scene, o.t, o.by, rule)
        for x in w: print("WARN " + x)
        print(f"note filed as {n['kind']}" + (f", brand rule {rule['id']}" if rule else ""))
    elif o.cmd == "check":
        fr = [float(x) for x in o.frames.split(",")] if o.frames else None
        vo = o.vo[0] if o.vo and len(o.vo) == 1 and o.vo[0].endswith(".json") else o.vo
        rec = prerender(P, o.video, o.comp, o.comps, vo, fr, o.loop, o.profile, _ae_via_bridge() if o.ae else None)
        print(check_report(rec))
        sys.exit(0 if rec["ok"] else 1)
    elif o.cmd == "explain":
        explain(P, o.item, o.why); print(status(P))
    elif o.cmd == "lead":
        set_lead(P, o.state == "on", o.words, o.keys, o.lo, o.hi); print(status(P))
    elif o.cmd == "report":
        md = report(P)
        if o.write:
            f = resolve(P) / "PRODUCTION.md"; f.write_text(md, encoding="utf-8", newline="\n"); print(f"wrote {f.as_posix()}")
        else:
            print(md)


if __name__ == "__main__":
    main()
