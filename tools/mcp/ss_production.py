"""Production flow tools for the Motion DNA MCP server (state and checks in tools/production.py).

The active project is set by any of these tools (or MDNA_PROJECT in the environment) and lives in this server process
only, so parallel sessions never share it. While one is active, the build, mix and render tools consult it: their answer
gets a "Production flow" paragraph when a gate was skipped or a review round mixes kinds of change. Nothing is blocked,
and no tool approves a gate: approve_phase needs who approved and their words.
"""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import production as PF  # noqa: E402

ACTIVE = {"project": os.environ.get("MDNA_PROJECT") or None}
NS = {}
# which tool calls count as which action (run_jsx is left out: it reads as often as it builds)
ACTIONS = {
    "build": {"apply_preset", "apply_pack", "apply_brand", "add_element", "add_shape", "move", "animate_text", "add_look",
              "add_captions", "add_behavior", "solid_transition", "apply_transition", "gl_transition", "add_fx", "text_behind",
              "physics", "apply_spring", "add_character", "resize_comp", "keyframes", "add_asset", "add_sound", "matte",
              "apply_ffx", "import_media", "lipsync", "anchor_point", "remove_animation", "essential_graphics"},
    "mix": {"mix_audio"},
    "render": {"render_comp"},
}


def action_of(tool, args):
    a = args or {}
    if tool == "pace_check" and not a.get("video"):
        return "render"   # pace_check without a video renders the comp first
    if tool == "fonts" and a.get("action") == "replace":
        return "build"
    if tool == "audio_markers" and a.get("duck"):
        return "mix"      # ducking the music under the voice is mixing
    if tool == "essential_graphics" and a.get("action") in (None, "list"):
        return None
    return next((k for k, names in ACTIONS.items() if tool in names), None)


def _use(project):
    if project:
        ACTIVE["project"] = project
    if not ACTIVE["project"]:
        raise ValueError("no production project: pass project (a folder with production.json, or a case slug under media/)")
    return ACTIVE["project"]


def consult(tool, args=None):
    """Called after a tool ran. Returns a paragraph to append, or ''. Never raises, never blocks."""
    act = action_of(tool, args)
    p = ACTIVE["project"]
    if not act or not p:
        return ""
    try:
        if not PF.exists(p):
            return ""
        w = PF.consult(p, act, tool)
    except Exception as e:  # the flow file must never break a build
        return f"\n\nProduction flow: could not read {p} ({e})."
    if not w:
        return ""
    return "\n\nProduction flow (" + str(p) + "), warning only, nothing was blocked:\n" + "\n".join("! " + x for x in w)


def note_hook(slug, rule, category, project, by):
    """add_brand_note: also files the note in the open review round of that production (by project, or the active one
    when it is for the same brand). Returns a paragraph to append."""
    try:   # the brand rule is saved already: the flow file must never turn that into an error
        p = project if project and PF.exists(project) else None
        if not p and ACTIVE["project"] and PF.exists(ACTIVE["project"]):
            s = PF.load(ACTIVE["project"])
            if (project and project == s["project"]) or (not project and s.get("brand") == slug):
                p = ACTIVE["project"]
        if not p:
            return ""
        n, w = PF.add_note(p, rule, category, by=by, brand_rule={"brand": slug})
        s = PF.load(p)
        where = f"review round {s['rounds'][-1]['n']}" if n.get("phase") is None and s.get("rounds") else f"the {s['phase']} notes"
        txt = f"\nFiled in {s['title']}, {where} ({n['kind'] or 'kind not set'})."
        return txt + ("\n" + "\n".join("! " + x for x in w) if w else "")
    except Exception as e:
        return f"\nProduction flow: the note is saved in the brand but not in the production ({e})."


def t_production_status(project=None):
    p = _use(project)
    return PF.status(p)


def t_production_set(project=None, init=None, phase=None, numbers=None, sync_lock=None, timing_table=None, round=None, kind=None,
                     note=None, scene=None, t=None, by="", explain=None, keyword_lead=None, mix=None):
    p = _use(project)
    out = []
    if init is not None:
        i = init if isinstance(init, dict) else {"title": str(init)}
        PF.init(p, i.get("title", ""), i.get("brand"), i.get("profile"), by)
        out.append(f"started {PF.resolve(p).as_posix()}/production.json")
    if numbers:
        PF.set_brief(p, **{k: v for k, v in numbers.items()})
        out.append("brief numbers saved")
    if sync_lock:
        PF.set_lock(p, sync_lock, timing_table)
        out.append("sync lock saved")
    elif timing_table:   # the table alone: the lock is named in the pitch, never assumed
        PF.set_table(p, timing_table)
        out.append("timing table saved (sync lock unchanged)")
    if mix:
        with PF.Lock(p):
            s = PF.load(p); s.setdefault("audio", {})["mix"] = PF.absolute(mix); PF.save(p, s)
        out.append(f"VO lines for the level check: {mix}")
    if phase:
        out += ["! " + w for w in PF.set_phase(p, phase, by)]
    if round:
        r = PF.new_round(p, kind)
        out.append(f"review round {r['n']} open ({r['kind'] or 'kind set by its first note'})")
    if note:
        n, w = PF.add_note(p, note, kind, scene, t, by)
        out.append(f"note filed as {n['kind']}")
        out += ["! " + x for x in w]
    if explain:
        for item, why in explain.items():
            PF.explain(p, item, why)
            out.append(f"{item} explained")
    if keyword_lead is not None:
        k = keyword_lead if isinstance(keyword_lead, dict) else {"on": bool(keyword_lead)}
        PF.set_lead(p, k.get("on", True), k.get("words"), k.get("keys"), k.get("lo"), k.get("hi"))
        out.append("key-word lead check " + ("on" if k.get("on", True) else "off"))
    return "\n".join(out + ["", PF.status(p)])


def t_approve_phase(gate, by, said, project=None, waive=None):
    p = _use(project)
    rec, w = PF.approve(p, gate, by, said, waive)
    head = f"{'waived' if waive else 'approved'}: {gate} by {rec['by']} at {rec['at']}"
    return head + ("\nOpen when approved (recorded with it):\n" + "\n".join("! " + x for x in w) if w else "") + "\n\n" + PF.status(p)


def t_prerender_check(project=None, comp=None, comps=None, video=None, vo=None, frames=None, loop=False, profile=None, render=False):
    p = _use(project)
    run_jsx = NS["run_jsx"]
    ae = (lambda body, timeout=180: run_jsx(body, timeout=timeout, includes=())) if comp else None
    rend = None
    if render:
        def rend(c):
            r = NS["t_render_comp"](c)
            return r[len("Rendered "):] if r.startswith("Rendered ") else None
    rec = PF.prerender(p, video, comp, comps, vo, frames, loop, profile, ae, rend)
    return PF.check_report(rec) + "\nLook at every frame and the timeline before calling it done; explain each open line " \
                                  "(production_set(explain={id: why})) or fix it and run this again."


def register(ns):
    NS.update({k: ns[k] for k in ("run_jsx", "t_render_comp")})
    proj = {"type": "string", "description": "a folder holding production.json, or a case slug (media/<slug>); remembered for this session"}
    return [
        ("production_status", t_production_status, "Where a piece stands in the production flow (production.json): phase, each gate (pitch, storyboard, review) with who approved it, when and their words, the brief's numbers, the sync lock, the review round and its kind, the last pre-render checklist, and what is still skipped before the next build, mix, render or delivery. Calling it makes the project active: from then on the build, mix and render tools warn (never block) when a gate was skipped.",
         {"project": proj}),
        ("production_set", t_production_set, "Update the production state (never an approval: that is approve_phase). init={title, brand, profile} starts production.json (profile: a pace profile of library/pace_norms.json); phase = preflight|brief|pitch|sound|storyboard|assets|build|mix|review|iterate (warns when it passes an open gate); numbers = the brief's numbers {length_s, fps, formats, profile, cuts:[lo,hi], shot_median:[lo,hi], changes:[lo,hi], wpm:[lo,hi], vo, lufs, device, copy_approved}; sync_lock grid|hit|phrase|none with timing_table (a file: phrase/beat → time); mix = the mix.json whose VO lines the level check reads; round='new' with kind (layout|typography|motion|effects|color|audio|edit|process) opens the next review round: one kind per round; note (+ kind, scene, t) files a review note in it and warns when it is another kind (brand notes: add_brand_note with project=…); explain = {check id: why} for a pre-render line that stays; keyword_lead = {on, words, keys, lo, hi}: rule 16 check (the picture of a key word changes 0.1-0.3 s before it is said), on by default; give words + keys, or on=false.",
         {"project": proj, "init": {"type": "object"}, "phase": {"type": "string", "enum": PF.PHASES}, "numbers": {"type": "object"},
          "sync_lock": {"type": "string", "enum": PF.LOCKS}, "timing_table": {"type": "string"}, "mix": {"type": "string"},
          "round": {"type": "string", "enum": ["new"]}, "kind": {"type": "string", "enum": PF.KINDS}, "note": {"type": "string"},
          "scene": {"type": "string"}, "t": {"type": "number"}, "by": {"type": "string"}, "explain": {"type": "object"},
          "keyword_lead": {"type": "object"}}),
        ("approve_phase", t_approve_phase, "Record the USER's approval of a gate (pitch, storyboard, review), only after they said OK in the conversation: by = who approved, said = their words, quoted. Never call it on your own judgement. waive = their reason when they choose to skip a gate (recorded as waived, not approved). Approving with items still open records them with the approval and lists them.",
         {"project": proj, "gate": {"type": "string", "enum": PF.GATES}, "by": {"type": "string"}, "said": {"type": "string"},
          "waive": {"type": "string"}}, ["gate", "by", "said"]),
        ("prerender_check", t_prerender_check, "CLAUDE.md's 'Before every render' list as one command, recorded in production.json: qa_hidden and check_layout on comp (and comps: the scene comps), key-beat frames saved to <project>/review/round_<n>/ (comp markers, scene starts and the frame before each cut, or frames=[s…]) to look at, then on the render (video, or render=true to render comp): motion_qa (pops, frozen holds, loop seam with loop=true), pace_check against the brief's profile and numbers, master loudness and true peak, blackdetect (one frame counts); voice_levels on vo (a mix.json or the line files, within 1.5 LU); and the key-word lead when that option is on. Items it cannot run are SKIP, never PASS.",
         {"project": proj, "comp": {"type": "string"}, "comps": {"type": "array", "items": {"type": "string"}}, "video": {"type": "string"},
          "vo": {"type": "string", "description": "a mix.json, or one VO file (several: production_set(mix=…))"},
          "frames": {"type": "array", "items": {"type": "number"}}, "loop": {"type": "boolean"}, "profile": {"type": "string"},
          "render": {"type": "boolean"}}),
    ]
