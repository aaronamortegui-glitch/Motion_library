"""Tests for the enforced production flow (tools/production.py, tools/mcp/ss_production.py) and the rule 16 key-word lead
option of tools/pace_check.py, with known answers. A dry-run project goes through every phase: the warnings must fire on
each skipped gate and on a round that mixes kinds of change, and stay quiet once the user's OKs are recorded. No After
Effects needed (the AE checklist items are recorded as skipped). Works in research/_production_test (git-ignored).
Usage: python tools/test_production.py
"""
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import production as PF  # noqa: E402
import pace_check as pc  # noqa: E402

FAIL = []
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  ({str(info)[:400]})"))
    if not cond:
        FAIL.append(name)


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


TMP = ROOT / "research" / "_production_test"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True)
P = str(TMP / "dry_run")
has = lambda ws, word: any(word in w for w in ws)

# ---- start, and a build before anything was approved
PF.init(P, "Dry run", profile=None, by="test")
check("init writes production.json in preflight", PF.load(P)["phase"] == "preflight")
try:
    PF.init(P, "again"); check("init refuses an existing project", False)
except FileExistsError:
    check("init refuses an existing project", True)
w = PF.consult(P, "build", "apply_preset")
check("a build before the pitch warns: pitch, storyboard, sync lock", has(w, "pitch") and has(w, "storyboard") and has(w, "sync lock"), w)
PF.consult(P, "build", "apply_preset")
check("the same skipped state is logged once, not per call", sum(e["event"] == "skipped" for e in PF.load(P)["log"]) == 1, PF.load(P)["log"])
w = PF.consult(P, "mix", "mix_audio")
check("a mix before the pitch warns pitch and lock, not storyboard", has(w, "pitch") and has(w, "sync lock") and not has(w, "storyboard"), w)

# ---- phases: brief, a skipped pitch
check("moving to brief passes no gate", PF.set_phase(P, "brief") == [])
w = PF.set_phase(P, "storyboard")
check("jumping to storyboard warns that the pitch gate is open", len(w) == 1 and "pitch" in w[0], w)
check("the skip is remembered", "pitch" in PF.load(P)["skipped"])
PF.set_phase(P, "pitch")

# ---- approvals only with who and their words
for by, said in (("", "ok"), ("Owner", ""), ("  ", "  ")):
    try:
        PF.approve(P, "pitch", by, said); check(f"approve refuses by={by!r} said={said!r}", False)
    except ValueError:
        check(f"approve refuses by={by!r} said={said!r}", True)
try:
    PF.approve(P, "build", "Owner", "ok"); check("approve refuses a phase that is not a gate", False)
except ValueError:
    check("approve refuses a phase that is not a gate", True)
rec, w = PF.approve(P, "pitch", "Owner", "dale, me gusta el concepto")
check("a pitch approved without numbers or lock says so and records it", has(w, "length_s") and has(w, "sync lock") and rec.get("open_when_approved"), w)
check("the pitch approval moves the phase to sound", PF.load(P)["phase"] == "sound")

# ---- numbers and lock
try:
    PF.set_brief(P, profile="nope"); check("an unknown pace profile is refused", False)
except ValueError:
    check("an unknown pace profile is refused", True)
PF.set_brief(P, length_s=3, fps=30, profile="vo-explainer", cuts=[20, 80], vo=True)
PF.set_lock(P, "phrase")
w = PF.consult(P, "build", "add_element")
check("a phrase lock without a timing table still warns", has(w, "timing table") and has(w, "storyboard") and not has(w, "pitch"), w)
try:
    PF.set_lock(P, "vibes"); check("an unknown lock is refused", False)
except ValueError:
    check("an unknown lock is refused", True)
(TMP / "dry_run" / "timing.json").write_text(json.dumps([{"phrase": "hello", "t": 1.0}]), encoding="utf-8")
PF.set_lock(P, "phrase", str(TMP / "dry_run" / "timing.json"))
w = PF.consult(P, "mix", "mix_audio")
check("the mix is clear once pitch and lock are there", w == [], w)
w = PF.consult(P, "build", "add_element")
check("the build still warns only about the storyboard", len(w) == 1 and "storyboard" in w[0], w)

# ---- storyboard gate, waived elsewhere
rec, w = PF.approve(P, "storyboard", "Owner", "storyboard aprobado")
check("storyboard approved with the pitch before it raises nothing", w == [], w)
check("a build after both OKs is silent", PF.consult(P, "build", "apply_preset") == [])
Q = str(TMP / "waived")
PF.init(Q, "Waived"); PF.approve(Q, "pitch", "Owner", "ok"); PF.set_lock(Q, "none")
rec, w = PF.approve(Q, "storyboard", "Owner", "no storyboard for a 6 s bumper", waive="a 6 s bumper, one scene")
check("a waived gate counts as decided (no build warning)", PF.consult(Q, "build", "move") == [], PF.consult(Q, "build", "move"))
check("a waived gate stays visible in the status", "waived by Owner" in PF.status(Q))

# ---- a note before the review phase stays with its phase (no round, no jump to iterate)
n, w = PF.add_note(P, "S01, 2 s: the storyboard title is too long", kind="typography")
check("a storyboard-phase note opens no round and keeps the phase", PF.load(P)["phase"] != "iterate" and not PF.load(P)["rounds"]
      and PF.load(P)["phase_notes"][-1]["phase"] == PF.load(P)["phase"], PF.load(P)["phase"])

# ---- review rounds: one kind per round
for txt, k in (("S03, 12.3 s: the cursor is too slow", "motion"), ("la música está muy alta en el S02", "audio"),
               ("make the title colour darker at 4 s", "color"), ("S01, 2 s: el título se monta encima del logo", "layout"),
               ("change the font of the kicker", "typography"), ("cut S04 shorter, 1 s", "edit"),
               ("excellent, but the title should sit further left", "layout"), ("search bar: remix the colour", "color")):
    check(f"kind of '{txt}' is {k}", PF.guess_kind(txt) == k, PF.guess_kind(txt))
PF.set_phase(P, "review")
r = PF.new_round(P, "motion")
check("round 1 opens in iterate", r["n"] == 1 and PF.load(P)["phase"] == "iterate")
n, w = PF.add_note(P, "S03, 12.3 s: the cursor is too slow", by="Owner")
check("a motion note in a motion round raises nothing", w == [] and n["kind"] == "motion", w)
n, w = PF.add_note(P, "make it pop more")
check("a note without scene or second asks where", has(w, "scene and second"), w)
PF.add_note(P, "S03, 12.3 s: the cursor is too slow", by="Owner")
check("the same note twice is filed once", sum(x["text"].startswith("S03, 12.3") for x in PF.load(P)["rounds"][-1]["notes"]) == 1)
n, w = PF.add_note(P, "S02, 4 s: the title colour is too pale", by="Owner")
check("a colour note in the motion round warns", n["kind"] == "color" and has(w, "round 1 is about motion"), w)
w = PF.consult(P, "build", "apply_preset")
check("a build during a mixed round warns about the round", has(w, "mixes kinds of change"), w)
w = PF.consult(P, "mix", "mix_audio")
check("a mix is not warned about the round's kinds", not has(w, "mixes"), w)
PF.new_round(P, "color")
check("the next round closes the mixed one and clears the warning", PF.consult(P, "build", "apply_preset") == [])

# ---- rule 16 key-word lead, known answers
words = [{"w": "This", "s": 0.4, "e": 0.6}, {"w": "is", "s": 0.62, "e": 0.7}, {"w": "fast,", "s": 1.0, "e": 1.3},
         {"w": "and", "s": 1.4, "e": 1.5}, {"w": "free", "s": 2.0, "e": 2.3}, {"w": "forever", "s": 4.0, "e": 4.4}]
k = {r["key"]: r for r in pc.keyword_lead(words, ["fast", "free", "forever", "cheap"], [0.8, 2.05, 5.0])}
check("lead 0.2 s (picture first) is ok", k["fast"]["status"] == "ok" and abs(k["fast"]["lead"] - 0.2) < 1e-6, k["fast"])
check("a picture 0.05 s after its word is late", k["free"]["status"] == "late" and abs(k["free"]["lead"] + 0.05) < 1e-6, k["free"])
check("no picture change near a key word is said", k["forever"]["status"] == "no picture change near it", k["forever"])
check("a key word never spoken is said", k["cheap"]["status"] == "not spoken", k["cheap"])
k = pc.keyword_lead(words, ["fast"], [0.45])
check("a picture 0.55 s before its word is early", k[0]["status"] == "early", k)
k = pc.keyword_lead(words, ["this is"], [0.2])
check("a two-word key matches the phrase", k[0]["status"] == "ok" and k[0]["t"] == 0.4, k)
check("the lead report names what to move", "move the picture earlier" in pc.lead_report(pc.keyword_lead(words, ["free"], [2.05])))

# ---- the pre-render checklist on a known render: 3 s, cuts at 1 s and 2 s, ONE black frame at 30 fps, a tone at -20 LUFS
V = TMP / "render.mp4"
ff("-f", "lavfi", "-i", "color=0x3366cc:s=320x180:r=30:d=1", "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=0.0334",
   "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=0.9666", "-f", "lavfi", "-i", "color=0xcc6633:s=320x180:r=30:d=1",
   "-f", "lavfi", "-i", "sine=f=440:d=3:sample_rate=48000",
   "-filter_complex", "[0][1][2][3]concat=n=4:v=1[v];[4]volume=-17dB[a]", "-map", "[v]", "-map", "[a]",
   "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(V))
for name, vol in (("vo_a.wav", "-12dB"), ("vo_b.wav", "-15dB"), ("vo_c.wav", "-12.5dB")):
    ff("-f", "lavfi", "-i", "sine=f=300:d=2:sample_rate=48000", "-af", f"volume={vol}", str(TMP / name))
rec = PF.prerender(P, video=str(V), vo=[str(TMP / "vo_a.wav"), str(TMP / "vo_b.wav")])
it = {i["id"]: i for i in rec["items"]}
check("AE items without After Effects are SKIP, never PASS", all(it[i]["status"] == "skipped" for i in ("qa_hidden", "check_layout", "frames")))
check("blackdetect finds the single black frame at 30 fps (d=0.04 would miss it)", it["blackdetect"]["status"] == "fail", it["blackdetect"])
check("voice levels 3 dB apart warn", it["voice_levels"]["status"] == "warn" and "vo_b.wav" in it["voice_levels"]["summary"], it["voice_levels"])
check("the master far from -14 LUFS warns", it["master_loudness"]["status"] == "warn", it["master_loudness"])
check("pace_check ran against the brief's profile", it["pace_check"]["details"]["profile"] == "vo-explainer", it["pace_check"])
check("motion_qa ran and proposes a poster frame", "poster frame" in it["motion_qa"]["summary"], it["motion_qa"])
check("an open item leaves the checklist not ok", rec["ok"] is False)
rec2 = PF.prerender(P, video=str(V), vo=[str(TMP / "vo_a.wav"), str(TMP / "vo_c.wav")])
check("voice levels 0.5 dB apart pass", {i["id"]: i for i in rec2["items"]}["voice_levels"]["status"] == "pass", rec2["items"])
check("no video: file items SKIP with the reason", all(i["status"] == "skipped" for i in PF.prerender(Q)["items"] if i["id"] != "voice_levels"))

# key-word lead (rule 16): on by default, off for a silent piece or when turned off
check("a new production has the key-word lead on", PF.load(P)["options"]["keyword_lead"]["on"] is True)
rec3 = PF.prerender(P, video=str(V))
check("lead on without words/keys is SKIP with the reason", {i["id"]: i for i in rec3["items"]}["keyword_lead"]["status"] == "skipped")
wf = TMP / "words.json"; wf.write_text(json.dumps([{"w": "now", "s": 1.2, "e": 1.4}, {"w": "go", "s": 2.6, "e": 2.8}]), encoding="utf-8")
PF.set_lead(P, True, str(wf), "now,go")
it3 = {i["id"]: i for i in PF.prerender(P, video=str(V))["items"]}
kl = {r["key"]: r for r in it3["keyword_lead"]["details"]}
check("the cut at 1.0 s leads 'now' (1.2 s) by 0.2 s: ok", kl["now"]["status"] == "ok", kl)
check("'go' at 2.6 s with the cut at 2.0 s is early", kl["go"]["status"] == "early", kl)
PF.set_lead(P, False)
check("lead off: no keyword_lead item", "keyword_lead" not in {i["id"] for i in PF.prerender(P, video=str(V))["items"]})
PF.set_lead(P, True)
lk = PF.load(P)["brief"]["sync_lock"]
PF.set_lock(P, "none")
check("a silent piece (sync_lock none) gets no keyword_lead item", "keyword_lead" not in {i["id"] for i in PF.prerender(P, video=str(V))["items"]})
PF.set_lock(P, lk, PF.load(P)["brief"].get("timing_table"))

# ---- delivery: the review gate wants a fresh, clear checklist that really ran
w = PF.warnings(PF.load(P), "deliver")
check("delivery warns about open checklist items", has(w, "pre-render items still open"), w)
s = PF.load(P)
for i in s["checks"]["prerender"]["items"]:
    if i["status"] in ("warn", "fail"):
        PF.explain(P, i["id"], "test media: a tone, not a mix")
w = PF.warnings(PF.load(P), "deliver")
check("explained items clear the open-items warning", not has(w, "still open"), w)
check("without After Effects the checklist is not clear: SKIP is not a pass", has(w, "could not run qa_hidden, check_layout")
      and PF.load(P)["checks"]["prerender"]["ok"] is False, w)
R = str(TMP / "skips")
PF.init(R, "Nothing ran")
rec = PF.prerender(R)
def broken_ae(body, timeout=180):
    raise RuntimeError("AE busy")


rb = PF.prerender(R, video=str(V), ae=broken_ae, comp="M")
for i in rb["items"]:
    if i["status"] in ("warn", "fail"):
        PF.explain(R, i["id"], "AE was busy")
check("After Effects failing leaves qa_hidden and check_layout not run, even with every line explained",
      has(PF.warnings(PF.load(R), "deliver"), "could not run qa_hidden, check_layout"), PF.warnings(PF.load(R), "deliver"))
PF.add_note(R, "S01, 1 s: the title wraps", kind="layout")
check("after a checklist exists, a note opens a review round", PF.load(R)["rounds"] and PF.load(R)["rounds"][-1]["notes"], PF.load(R).get("phase_notes"))
check("a checklist from before the open review round is stale for delivery",
      has(PF.warnings(PF.load(R), "deliver"), "before round 1's changes"), PF.warnings(PF.load(R), "deliver"))
check("a checklist where nothing ran is not ok", rec["ok"] is False and "not clear" in PF.check_report(rec), PF.check_report(rec))


def fake_ae(body, timeout=180):   # After Effects' answers, known: one covered layer, no layout warning, two frames written
    if "QA_HIDDEN" in body:
        return "COVERED (1):\nM > Word @1.00 under plate\n\nSHORT FOOTAGE (0):\n\n\nDISABLED (0):\n\n\nOPACITY 0 (0):\n"
    if "check_layout" in body:
        return "layout QA: 2 comps, 0 warnings ()\n"
    out = []
    for t in ("0_500", "1_000"):
        f = TMP / "dry_run" / "review" / f"fake_{t}.png"; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"png"); out.append(f.as_posix())
    return "\n".join(out)


rec = PF.prerender(P, video=str(V), comp="M", comps=["M", "S1"], ae=fake_ae, vo=[str(TMP / "vo_a.wav"), str(TMP / "vo_c.wav")])
it5 = {i["id"]: i for i in rec["items"]}
check("qa_hidden's answer is read: 1 covered is a warning", it5["qa_hidden"]["status"] == "warn" and "covered 1" in it5["qa_hidden"]["summary"], it5["qa_hidden"])
check("check_layout's answer is read: 0 warnings passes", it5["check_layout"]["status"] == "pass", it5["check_layout"])
check("the frames written are listed to look at", it5["frames"]["status"] == "look" and len(it5["frames"]["details"]) == 2, it5["frames"])
check("an explanation stays on the same finding after a re-run", it5["blackdetect"].get("explained"), it5["blackdetect"])
PF.explain(P, "qa_hidden", "the word sits behind the plate on purpose")


def fake_ae2(body, timeout=180):   # same counts, another layer covered: the old explanation must not carry over
    return fake_ae(body).replace("M > Word", "M > Price") if "QA_HIDDEN" in body else fake_ae(body)


it6 = {i["id"]: i for i in PF.prerender(P, video=str(V), comp="M", ae=fake_ae2)["items"]}
check("an explanation does not carry over to a different finding with the same counts", not it6["qa_hidden"].get("explained"), it6["qa_hidden"])
bad = TMP / "not_a_video.mp4"; bad.write_text("nope")
it7 = {i["id"]: i for i in PF.prerender(P, video=str(bad))["items"]}
check("a check that crashes is recorded as a fail, the rest still recorded", it7["motion_qa"]["status"] == "fail" and "voice_levels" in it7, it7.get("motion_qa"))
PF.prerender(P, video=str(V), comp="M", ae=fake_ae)
PF.consult(P, "build", "apply_preset")
check("a build after the checklist makes it stale (same second too)", has(PF.warnings(PF.load(P), "deliver"), "older than the last build"))
rec = PF.prerender(P, video=str(V), comp="M", ae=fake_ae, vo=[str(TMP / "vo_a.wav"), str(TMP / "vo_c.wav")])
for i in PF.load(P)["checks"]["prerender"]["items"]:
    if i["status"] in ("warn", "fail") and not i.get("explained"):
        PF.explain(P, i["id"], "test media")
check("explained and complete, delivery is clear", PF.warnings(PF.load(P), "deliver") == [], PF.warnings(PF.load(P), "deliver"))
ph = PF.load(P)["phase"]
rec, w = PF.approve(P, "review", "Owner", "ready to deliver")
check("review approved clean records no open items and keeps the phase", w == [] and "open_when_approved" not in rec and PF.load(P)["phase"] == ph, w)
check("the review OK shows in the status", "gate review     OK by Owner" in PF.status(P), PF.status(P))
PF.new_round(P, "audio")
check("a new round re-opens the review gate", PF.approval(PF.load(P), "review") is None and "open for round 3" in PF.status(P), PF.status(P))
md = PF.report(P)
check("the report has gates, rounds, the checklist and the skips",
      all(x in md for x in ("| pitch | Owner |", "**Round 1 (motion)**", "*(other kind)*", "| blackdetect | fail |", "Gates skipped or waived", "- S03, ", "**Notes before the build**")), md)
check("a relative path with a slash resolves to the repo when it is not in the current folder",
      PF.resolve("media/__nope_case") == (ROOT / "media" / "__nope_case").resolve())

# ---- through the MCP server, as Claude calls it (no After Effects: mix_audio with place=false is the action)
srv = subprocess.Popen([sys.executable, str(ROOT / "tools/mcp/ss_motion_mcp.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL, text=True, encoding="utf-8", cwd=ROOT)
nid = [0]


def call(tool, args):
    nid[0] += 1
    srv.stdin.write(json.dumps({"jsonrpc": "2.0", "id": nid[0], "method": "tools/call", "params": {"name": tool, "arguments": args}}) + "\n")
    srv.stdin.flush()
    r = json.loads(srv.stdout.readline())["result"]
    return (not r.get("isError")), "".join(c["text"] for c in r["content"])


srv.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"clientInfo": {"name": "test"}}}) + "\n"); srv.stdin.flush(); srv.stdout.readline()
M = str(TMP / "mcp_case")
ok, t = call("production_set", {"project": M, "init": {"title": "MCP case", "brand": "pf-test"}, "by": "test"})
check("production_set init over MCP", ok and "phase preflight" in t, t)
ffm = TMP / "mcp_case" / "bed.wav"; ff("-f", "lavfi", "-i", "sine=f=220:d=4:sample_rate=48000", str(ffm))
(TMP / "mcp_case" / "mix.json").write_text(json.dumps({"duration": 4, "out": "mix_out", "music": {"file": "bed.wav"}}), encoding="utf-8")
ok, t = call("mix_audio", {"spec": str(TMP / "mcp_case" / "mix.json"), "place": False})
check("mix_audio with a skipped pitch gets the warning, and still mixes", ok and "Production flow" in t and "pitch" in t and "LUFS" in t, t)
ok, t = call("approve_phase", {"gate": "pitch", "by": "Owner", "said": ""})
check("approve_phase refuses empty words over MCP", not ok and "said" in t, t)
ok, t = call("approve_phase", {"gate": "pitch", "by": "Owner", "said": "ok al pitch"})
check("approve_phase records the user's words", ok and "approved: pitch by Owner" in t, t)
ok, t = call("production_set", {"timing_table": str(TMP / "dry_run" / "timing.json")})
check("a timing table alone does not name a lock", ok and "sync lock not named" in t, t)
ok, t = call("production_set", {"sync_lock": "none"})
ok, t = call("mix_audio", {"spec": str(TMP / "mcp_case" / "mix.json"), "place": False})
check("after the OK and the lock the mix is quiet", ok and "Production flow" not in t, t)
subprocess.run([sys.executable, str(ROOT / "tools/brand.py"), "new", "pf-test", "--name", "PF Test", "--dir", str(TMP / "brand")],
               capture_output=True, cwd=ROOT)
call("production_set", {"round": "new", "kind": "motion"})
ok, t = call("add_brand_note", {"slug": "pf-test", "rule": "S02, 3 s: titles enter on Land, never on Pop", "category": "motion", "by": "Owner"})
check("add_brand_note files the note in the active production's round", ok and "review round 1 (motion)" in t, t)
ok, t = call("add_brand_note", {"slug": "pf-test", "rule": "S01, 1 s: keep the logo left aligned with 1x clear space", "by": "Owner"})
check("a brand note without a category gets its kind from its words and warns about the round", ok and "(layout)" in t and "round 1 is about motion" in t, t)
ok, t = call("production_status", {})
check("production_status reads the active project", ok and "MCP case" in t and "round 1 (motion)" in t, t)
srv.stdin.close(); srv.wait(timeout=10)
subprocess.run([sys.executable, str(ROOT / "tools/brand.py"), "rm", "pf-test"], capture_output=True, cwd=ROOT)

print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED: ' + ', '.join(FAIL)}")
sys.exit(1 if FAIL else 0)
