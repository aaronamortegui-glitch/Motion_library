"""Tests for tools/credits.py, tools/freesound.py and the MCP routes that write credits.json (add_asset, Freesound,
import_media, credits). No network: Freesound is mocked; no After Effects: run_jsx is mocked.
Usage: python tools/test_credits.py
"""
import io
import json
import os
import pathlib
import sys
import tempfile
import urllib.error
import urllib.parse
import zlib
import struct

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "mcp"))
import credits  # noqa: E402
import freesound  # noqa: E402

FAIL = []
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  ({info})"))
    if not cond:
        FAIL.append(name)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="mdna_credits_"))

# ---------- license names (Freesound URLs and free text) ----------
known = {
    "http://creativecommons.org/publicdomain/zero/1.0/": "CC0",
    "https://creativecommons.org/licenses/by/4.0/": "CC-BY",
    "http://creativecommons.org/licenses/by-nc/3.0/": "CC-BY-NC",
    "http://creativecommons.org/licenses/sampling+/1.0/": "Sampling+",
    "Creative Commons 0": "CC0", "Attribution": "CC-BY", "Attribution NonCommercial": "CC-BY-NC",
    "CC BY-NC-SA 4.0": "CC-BY-NC-SA", "CC BY-ND 4.0": "CC-BY-ND", "CC0 1.0": "CC0", "MIT": "MIT", "Apache-2.0": "Apache-2.0",
    "": "unknown", "who knows": "unknown", "generated": "generated", "single-user": "single-user",
}
bad = {k: (credits.norm_license(k), v) for k, v in known.items() if credits.norm_license(k) != v}
check("license names normalise to known answers", not bad, bad)

# ---------- add, dedupe, keep what we knew ----------
P = TMP / "proj"; P.mkdir()
(P / "a.wav").write_bytes(b"RIFF")
credits.add(P, {"id": "x:1", "file": str(P / "a.wav"), "source": "Krea", "license": "generated", "model": "flux", "prompt": "a red fox"})
credits.add(P, {"id": "x:1", "file": str(P / "a.wav"), "source": "Krea", "license": "generated", "model": "flux"})   # a thinner second call
items = credits.load(P)["items"]
check("same id twice is one entry", len(items) == 1, items)
check("a later call keeps the prompt", items[0].get("prompt") == "a red fox", items[0])
check("paths are stored relative to the project", items[0]["file"] == "a.wav", items[0]["file"])
check("no temp file left behind", not list(P.glob("*.part")))

# ---------- check: licence conflicts, gaps, use ----------
C = TMP / "check"; C.mkdir()
credits.add(C, {"id": "fs:1", "source": "Freesound", "title": "Loop", "author": "someone", "license": "http://creativecommons.org/licenses/by-nc/4.0/"})
credits.add(C, {"id": "fs:2", "source": "Freesound", "title": "Boom", "license": "CC-BY"})   # no author
credits.add(C, {"id": "w:3", "source": "web", "title": "Pic", "license": ""})
credits.add(C, {"id": "g:4", "source": "Flora", "title": "Shot", "license": "generated"})
iss = credits.check(C, "commercial")
errs = [m for lv, m in iss if lv == "error"]
check("NonCommercial in commercial use is an error", any("Loop" in m and "NonCommercial" in m for m in errs), errs)
check("CC-BY with no author is an error", any("Boom" in m and "author" in m for m in errs), errs)
check("unknown license is an error", any("Pic" in m and "unknown" in m for m in errs), errs)
check("generated with no model is a note", any(lv == "warn" and "Shot" in m and "model" in m for lv, m in iss), iss)
check("NonCommercial is fine for personal use", not any("NonCommercial" in m for lv, m in credits.check(C, "personal")))
stray = C / "stray.mp4"; stray.write_bytes(b"x")
own = HERE / "credits.py"   # a file inside the repo counts as Motion DNA's own work
gaps = [m for lv, m in credits.check(C, "commercial", [str(stray), str(own)])]
check("footage with no entry is flagged", any("stray.mp4" in m for m in gaps), gaps)
check("our own files are not flagged", not any(m.startswith("credits.py:") for m in gaps), gaps)

# ---------- text: TASL lines ----------
T = TMP / "text"; T.mkdir()
credits.add(T, {"id": "freesound:9", "kind": "sfx", "source": "Freesound", "title": "Glass Ting", "author": "Jane",
                "license": "https://creativecommons.org/licenses/by/4.0/", "url": "https://freesound.org/s/9/"})
credits.add(T, {"id": "c0", "kind": "sfx", "source": "Kenney audio", "title": "click", "license": "CC0"})
credits.add(T, {"id": "g", "kind": "video", "source": "Krea", "model": "seedance-2", "title": "hero", "license": "generated", "prompt": "p"})
t = credits.text(T)
check("end credits name title, author, link and license", '"Glass Ting" by Jane (https://freesound.org/s/9/), licensed under CC BY 4.0' in t, t)
check("CC0 is not in the required credits", "click" not in t, t)
ta = credits.text(T, True)
check("--all lists the AI models and CC0 sources", "Made with AI: Krea (seedance-2)" in ta and "Kenney audio" in ta, ta)
check("a project with nothing to credit says so", "No credit is required" in credits.text(P))

# ---------- classify: free pack, generators, ComfyUI PNG ----------
old_free = credits.FREE
credits.FREE = TMP / "assets.free"
(credits.FREE / "kenney-audio" / "sub").mkdir(parents=True)
(credits.FREE / "kenney-audio" / "LICENSE.txt").write_text("Kenney audio\nLicense: CC0 1.0\nSource: https://kenney.nl/assets\n", encoding="utf-8")
w = credits.FREE / "kenney-audio" / "sub" / "click.wav"; w.write_bytes(b"RIFF")
c = credits.classify(w)
check("a free pack file reads its LICENSE.txt", c["source"] == "Kenney audio" and credits.norm_license(c["license"]) == "CC0" and "kenney.nl" in c["url"], c)
check("a Flora URL is generated by Flora", credits.classify(TMP / "x.mp4", "https://cdn.flora.ai/u/abc.mp4")["source"] == "FLORA")
check("a local file of unknown origin is unknown", credits.classify(stray)["license"] == "unknown")


def png(chunks):
    def ch(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", ihdr) + b"".join(ch(t, b) for t, b in chunks) + ch(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + ch(b"IEND", b"")


graph = {"4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "flux1-dev.safetensors"}},
         "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "a neon fox in the rain, cinematic"}},
         "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry"}}}
p1 = TMP / "ComfyUI_00001_.png"; p1.write_bytes(png([(b"tEXt", b"prompt\x00" + json.dumps(graph).encode())]))
m = credits.classify(p1)
check("a ComfyUI PNG gives model and prompt", m["source"] == "ComfyUI" and m.get("model") == "flux1-dev.safetensors" and m.get("prompt", "").startswith("a neon fox"), m)
p2 = TMP / "z.png"; p2.write_bytes(png([(b"iTXt", b"prompt\x00\x01\x00\x00\x00" + zlib.compress(json.dumps(graph).encode()))]))
check("compressed iTXt metadata is read too", credits.comfy_meta(p2).get("model") == "flux1-dev.safetensors", credits.comfy_meta(p2))
check("a PNG without metadata gives nothing", credits.comfy_meta(TMP / "nope.png") == {})

# ---------- Freesound with a mocked network ----------
class Resp(io.BytesIO):
    def __init__(self, body, ctype="application/json"):
        super().__init__(body if isinstance(body, bytes) else json.dumps(body).encode())
        self.headers = {"Content-Type": ctype}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


SOUNDS = {
    1: {"id": 1, "name": "Glass Ting", "duration": 1.2, "license": "http://creativecommons.org/publicdomain/zero/1.0/", "username": "ann",
        "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/1-hq.mp3"}, "url": "https://freesound.org/people/ann/sounds/1/", "tags": ["glass"]},
    2: {"id": 2, "name": "Loop NC", "duration": 4, "license": "http://creativecommons.org/licenses/by-nc/4.0/", "username": "bob",
        "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/2-hq.mp3"}, "url": "https://freesound.org/people/bob/sounds/2/"},
    3: {"id": 3, "name": "Whoosh BY", "duration": 0.8, "license": "https://creativecommons.org/licenses/by/4.0/", "username": "cy",
        "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/3-hq.mp3"}, "url": "https://freesound.org/people/cy/sounds/3/"},
}
calls = []
script = []   # optional queued failures


def fake_urlopen(req, timeout=0):
    url = req.full_url if hasattr(req, "full_url") else req
    calls.append(url)
    if script:
        e = script.pop(0)
        raise e
    if "/search/text/" in url:
        return Resp({"count": 3, "results": [SOUNDS[1], SOUNDS[2], SOUNDS[3]]})
    if "/sounds/" in url and "freesound.org/apiv2" in url:
        sid = int(url.split("/sounds/")[1].split("/")[0])
        return Resp(SOUNDS[sid])
    if url.endswith("-hq.mp3"):
        return Resp(b"ID3\x03fake mp3 bytes", "audio/mpeg")
    raise urllib.error.URLError("unexpected " + url)


freesound.urlopen = fake_urlopen
freesound.time.sleep = lambda s: None
freesound.LOCAL = TMP / "freesound.local.json"
freesound.PREVIEWS = TMP / "previews"
freesound.shutil.which = lambda n: None   # no ffmpeg: the MP3 preview is kept
os.environ.pop("FREESOUND_API_KEY", None)

rows, count = freesound.search("glass", "cc0", key="K")
check("CC0 search drops a NonCommercial (and CC-BY) sound that slipped through", [r["id"] for r in rows] == [1], rows)
check("the search asks Freesound for CC0 only", 'license:"Creative Commons 0"' in urllib.parse.unquote_plus(calls[-1]), calls[-1])
rows, _ = freesound.search("glass", "by", key="K")
check("license=by adds CC-BY, never NonCommercial", sorted(r["id"] for r in rows) == [1, 3], rows)
try:
    freesound.search("x", "any", key="K"); ok = False
except ValueError:
    ok = True
check("license 'any' (NonCommercial) is refused", ok)

FP = TMP / "fsproj"
path, e = freesound.get(3, FP, key="K")
check("get saves into <project>/sound/freesound", path.parent == FP / "sound" / "freesound" and path.exists(), path)
check("get writes the CC-BY credit with its author", e["license"] == "CC-BY" and e["author"] == "cy" and e["id"] == "freesound:3", e)
check("the credit is in the project's credits.json", any(x.get("id") == "freesound:3" for x in credits.load(FP)["items"]))
check("the machine index remembers it", "3" in json.loads(freesound.LOCAL.read_text(encoding="utf-8")))
for sid, lic, label in ((2, "by", "NonCommercial"), (3, "cc0", "CC-BY with license=cc0")):
    try:
        freesound.get(sid, TMP / "refused", license=lic, key="K"); ok = False
    except RuntimeError as ex:
        ok = "not allowed" in str(ex)
    check(f"get refuses {label}", ok)
script[:] = [urllib.error.HTTPError("u", 401, "no", {}, None)]
try:
    freesound.search("x", key="BAD"); ok = False
except RuntimeError as ex:
    ok = "401" in str(ex)
check("a rejected key says so (401)", ok)
script[:] = [urllib.error.HTTPError("u", 429, "slow", {}, None), urllib.error.HTTPError("u", 503, "down", {}, None)]
rows, _ = freesound.search("glass", key="K")
check("429 and 503 are retried", len(rows) == 1, rows)

# no key: search refuses with NoKey, a sound downloaded before still works offline
freesound.get_key = lambda: None
try:
    freesound.search("glass"); ok = False
except freesound.NoKey:
    ok = True
check("no key: search raises NoKey (caller falls back)", ok)
freesound.urlopen = lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("offline"))
path2, e2 = freesound.get(3, TMP / "other_proj")
check("offline + no key: a sound downloaded before is reused", path2.exists() and e2["author"] == "cy", (path2, e2))
check("offline local listing finds it", [r["id"] for r in freesound.local_matches("whoosh")] == [3])
try:
    freesound.get(1, TMP / "x"); ok = False
except freesound.NoKey:
    ok = True
check("offline + no key + never downloaded: NoKey, not a crash", ok)

# ---------- MCP routes, After Effects mocked ----------
import ss_motion_mcp as M  # noqa: E402

AEP = TMP / "aep_project"; AEP.mkdir()
FOOT = [str(stray)]
jsx = []


def fake_run_jsx(body, timeout=180, includes=()):
    jsx.append(body)
    if "app.project.file ? app.project.file.parent.fsName" in body:
        return str(AEP)
    if "it.usedIn.length" in body:
        return "\n".join(FOOT)
    return "added layer"


M.run_jsx = fake_run_jsx
res = M.t_list_assets(query="whoosh", source="freesound")
check("list_assets freesound without key falls back to local packs", "No Freesound key" in res and "Local packs:" in res, res[:300])
check("…and still lists the sound downloaded before", "freesound:3" in res, res[:400])
res = M.t_add_asset("freesound:3", time_s=1.0)
check("add_asset freesound:<id> places it offline from the local copy", "added layer" in res and "credit required" in res, res)
check("…and writes the project's credits.json", any(x.get("id") == "freesound:3" for x in credits.load(AEP)["items"]))
check("…the placement is in an undo group with the gain", any("Motion DNA Freesound" in b and "ADBE Audio Levels" in b for b in jsx))
res = M.t_add_asset("freesound:1")
check("add_asset of an unknown id without key explains, never crashes", "python tools/freesound.py key" in res, res)
res = M.t_add_asset("Swoosh Wood 01_Variant Main")   # a licensed pack sound (no index line here)
check("a licensed pack asset is credited as single-user", "single-user" in res, res)
res = M.t_import_media(str(p1), credit={"source": "ComfyUI"})
e = next(x for x in credits.load(AEP)["items"] if x.get("via") == "import_media")
check("import_media of a ComfyUI PNG records its model and prompt", e.get("model") == "flux1-dev.safetensors" and "neon fox" in e.get("prompt", ""), e)
M._download = lambda url, folder, name: (folder.mkdir(parents=True, exist_ok=True), (folder / "gen.mp4").write_bytes(b"x"), folder / "gen.mp4")[2]
res = M.t_import_media("https://cdn.krea.ai/out/gen.mp4?token=SECRET", credit={"model": "seedance-2-5", "prompt": "a hero shot"})
e = next(x for x in credits.load(AEP)["items"] if x.get("file", "").endswith("gen.mp4"))
check("import_media of a Krea URL records Krea, model and prompt", e["source"] == "Krea" and e["model"] == "seedance-2-5" and e["license"] == "generated", e)
check("a signed URL's token is never stored", "SECRET" not in json.dumps(credits.load(AEP)), e.get("url"))
res = M.t_credits("check")
check("credits check flags footage used in AE with no entry", "stray.mp4" in res and "NOT READY" in res, res)
res = M.t_credits("add", entry={"file": str(stray), "source": "client footage", "license": "own", "title": "client b-roll"})
res = M.t_credits("check")
check("once recorded, the stray file is no longer flagged", "stray.mp4" not in res, res)
check("credits text lists the CC-BY Freesound sound", '"Whoosh BY" by cy' in M.t_credits("text"))
names = [t["name"] for t in M.tool_list()]
check("credits is an MCP tool", "credits" in names)

# ---------- regressions from the independent review ----------
check("NC Sampling+ keeps its NonCommercial", credits.norm_license("http://creativecommons.org/licenses/nc-sampling+/1.0/") == "NC-Sampling+"
      and credits.LICENSES["NC-Sampling+"].get("nc"))
check("a URL with /byte… is not CC-BY", credits.norm_license("https://example.com/byte-pack") == "unknown")
R = credits.ROOT
check("a download in renders/generated is not 'own'", credits.classify(R / "renders" / "generated" / "x.mp4")["license"] == "unknown")
check("client media under media/ is not 'own'", credits.classify(R / "media" / "case" / "vo" / "line1.wav")["license"] == "unknown")
check("our gl matte renders are 'own'", credits.classify(R / "renders" / "gl_mattes" / "a.mov")["license"] == "own")
K = TMP / "keep"; K.mkdir(); (K / "loop.wav").write_bytes(b"x")
credits.add(K, {"file": str(K / "loop.wav"), "source": "a label", "license": "CC-BY-NC", "author": "z", "via": "credits add"})
credits.add(K, {"file": str(K / "loop.wav"), "source": "local file", "license": "unknown", "via": "import_media"})
it = credits.load(K)["items"]
check("a later automatic guess never weakens a recorded NonCommercial", len(it) == 1 and it[0]["license"] == "CC-BY-NC" and it[0]["source"] == "a label", it)
credits.add(K, {"file": str(K / "loop.wav"), "source": "a label", "license": "CC0", "via": "credits add", "license_by_hand": True})
check("a license given by hand can relax it", credits.load(K)["items"][0]["license"] == "CC0")
res = M.t_import_media(str(p1), credit="Flora")
check("credit as a plain string does not break import_media", "added layer" in res and "not updated" not in res, res)
M.t_import_media("https://cdn.krea.ai/out/gen.mp4", credit={"url": "https://cdn.krea.ai/out/gen.mp4?sig=TOKEN2"})
check("a token in a URL passed by hand is stripped too", "TOKEN2" not in json.dumps(credits.load(AEP)))
(AEP / "credits.json").write_text("{broken", encoding="utf-8")
res = M.t_add_asset("freesound:3")
check("a corrupt credits.json does not stop a Freesound placement", "added layer" in res and "not updated" in res, res)
res = M.t_import_media(str(p1))
check("a corrupt credits.json does not stop import_media", "added layer" in res and "not updated" in res, res)
(AEP / "credits.json").unlink()
check("preview with a bad id says so", "takes a Freesound id" in M.t_list_assets(preview="abc"))

for txt, want in (("Attribution Non Commercial", "CC-BY-NC"), ("Attribution No Derivatives", "CC-BY-ND"), ("Attribution Share Alike", "CC-BY-SA"),
                  ("single use, non-commercial", "personal-only"), ("Royalty-free (personal use only)", "personal-only")):
    check(f"'{txt}' keeps its restriction", credits.norm_license(txt) == want, credits.norm_license(txt))
check("a folder named like a generator is not a generation", credits.classify(TMP / "kreativ" / "stock.mp4")["license"] == "unknown")
check("ComfyUI's input folder is the user's, not generated", credits.classify(pathlib.Path("D:/ComfyUI/input/me.jpg"))["license"] == "unknown")
F2 = TMP / "fsgap"; F2.mkdir(); g = F2 / "sound" / "freesound" / "x_5.wav"; g.parent.mkdir(parents=True); g.write_bytes(b"x")
lv = [lv for lv, m in credits.check(F2, "commercial", [str(g)])]
check("an unrecorded Freesound file is an error, not a crash", lv == ["error"], lv)
D2 = TMP / "two"; D2.mkdir(); (D2 / "s.wav").write_bytes(b"x")
credits.add(D2, {"id": "a:1", "source": "s", "title": "t", "license": "CC0"})
credits.add(D2, {"file": str(D2 / "s.wav"), "source": "label", "license": "CC-BY-NC", "author": "z"})
credits.add(D2, {"id": "a:1", "file": str(D2 / "s.wav"), "source": "local file", "license": "unknown"})
it = credits.load(D2)["items"]
check("a refresh matching two entries keeps the strictest (NC)", len(it) == 1 and it[0]["license"] == "CC-BY-NC", it)
credits.add(AEP, {"file": str(stray), "source": "stock site", "license": "CC-BY-NC", "author": "q", "via": "credits add"})
d = M._derived_credit(stray, TMP / "stray_matte.mov", "matte")
check("a matte inherits its source's NonCommercial", d["license"] == "CC-BY-NC", d)

for txt in ("Attribution, personal use only", "CC BY, no commercial use", "CC BY 4.0 - not for commercial use", "royalty-free, personal use",
            "Attribution Non\u2011Commercial", "CC BY-NC 4.0, sampling allowed"):
    check(f"'{txt}' is NonCommercial", credits.LICENSES[credits.norm_license(txt)].get("nc"), credits.norm_license(txt))
check("'free for personal and commercial use' is not read as NonCommercial", not credits.LICENSES[credits.norm_license("free for personal and commercial use")].get("nc"))
check("floralstock.com is not FLORA", credits.classify(TMP / "a.jpg", "https://www.floralstock.com/a.jpg")["license"] == "unknown")
check("a malformed URL does not raise", credits.classify(TMP / "a.png", "http://[::1")["license"] == "unknown")
for raw, n in (('\ufeff[{"title": "x", "license": "CC BY-NC"}]', 1), ('{"credits": [{"title": "x", "license": "CC BY-NC"}]}', 1),
               ('["a.wav"]', 1), ('{"items": null}', 0), ('[{"file": 5, "id": 7, "license": "CC0"}]', 1)):
    H = pathlib.Path(tempfile.mkdtemp(dir=TMP)); (H / "credits.json").write_text(raw, encoding="utf-8")
    try:
        ok = len(credits.load(H)["items"]) == n and credits.check(H) is not None and credits.add(H, {"title": "y", "license": "CC0"})
    except Exception as ex:   # noqa: BLE001
        ok = False
    check(f"hand-written credits.json {raw[:28]!r} loads, checks and adds", ok)
N = TMP / "nd_nc"; N.mkdir(); (N / "x.wav").write_bytes(b"0")
(N / "credits.json").write_text(json.dumps([{"file": "x.wav", "license": "CC-BY-ND", "author": "a"}, {"file": "x.wav", "license": "CC-BY-NC", "author": "a"}]), encoding="utf-8")
credits.add(N, {"file": str(N / "x.wav"), "license": "CC-BY", "author": "a", "via": "import_media"})
check("NonCommercial outranks NoDerivatives on a refresh", credits.load(N)["items"][0]["license"] == "CC-BY-NC")

credits.FREE = old_free
print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED'}  (temp: {TMP})")
sys.exit(1 if FAIL else 0)
