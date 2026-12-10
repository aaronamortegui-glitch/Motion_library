#!/usr/bin/env python3
"""credits.json per project: every piece of outside material a tool brings in, with its license, checked before delivery.

Every Motion DNA tool that brings material into a project writes one entry here (MCP add_asset, import_media, add_sound,
mix_audio, gl_transition, add_fx, the Freesound route): source, title, author or model, prompt, license, URL, date.
`check` flags what the license forbids for the planned use (NonCommercial in client work, NoDerivatives, an author
missing for a CC-BY credit, an unknown license, a generated file with no model), and `text` prints the end-credits block
in the Creative Commons TASL form (Title, Author, Source, License). Works offline: no network call anywhere.

The file lives next to the After Effects project (<folder of the .aep>/credits.json); an unsaved project uses
renders/credits.json. Paths inside it are relative to that folder when they can be.

Usage:
  python tools/credits.py text  [<project folder>] [--all]          end-credits text (required credits; --all lists everything)
  python tools/credits.py check [<project folder>] [--use commercial|personal|internal] [--files a.wav b.mp4 ...]
                                exit code 1 if a license forbids the use; --files also flags footage with no entry
  python tools/credits.py list  [<project folder>]
  python tools/credits.py add   [<project folder>] --file f.wav --source ElevenLabs --license generated --model eleven_v4
                                [--author ...] [--title ...] [--prompt ...] [--url ...] [--kind vo]
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import struct
import sys
import urllib.parse
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
FREE = ROOT / "assets.free"
FILENAME = "credits.json"

# canonical license -> what it allows. credit: the credit must be shown; nc: no commercial use; nd: no changes;
# sa: changes must keep the license; terms: depends on someone's terms (an AI plan, a pack EULA) that we cannot read
LICENSES = {
    "CC0":          {"name": "CC0 1.0 (public domain)", "url": "https://creativecommons.org/publicdomain/zero/1.0/"},
    "CC-BY":        {"name": "CC BY 4.0", "credit": True, "url": "https://creativecommons.org/licenses/by/4.0/"},
    "CC-BY-SA":     {"name": "CC BY-SA 4.0", "credit": True, "sa": True, "url": "https://creativecommons.org/licenses/by-sa/4.0/"},
    "CC-BY-ND":     {"name": "CC BY-ND 4.0", "credit": True, "nd": True, "url": "https://creativecommons.org/licenses/by-nd/4.0/"},
    "CC-BY-NC":     {"name": "CC BY-NC 4.0", "credit": True, "nc": True, "url": "https://creativecommons.org/licenses/by-nc/4.0/"},
    "CC-BY-NC-SA":  {"name": "CC BY-NC-SA 4.0", "credit": True, "nc": True, "sa": True, "url": "https://creativecommons.org/licenses/by-nc-sa/4.0/"},
    "CC-BY-NC-ND":  {"name": "CC BY-NC-ND 4.0", "credit": True, "nc": True, "nd": True, "url": "https://creativecommons.org/licenses/by-nc-nd/4.0/"},
    "Sampling+":    {"name": "Sampling Plus 1.0", "credit": True, "sampling": True, "url": "https://creativecommons.org/licenses/sampling+/1.0/"},
    "NC-Sampling+": {"name": "NonCommercial Sampling Plus 1.0", "credit": True, "sampling": True, "nc": True, "url": "https://creativecommons.org/licenses/nc-sampling+/1.0/"},
    "MIT":          {"name": "MIT"}, "Apache-2.0": {"name": "Apache 2.0"}, "BSD": {"name": "BSD"}, "ISC": {"name": "ISC"},
    "OFL-1.1":      {"name": "SIL Open Font License 1.1"},
    "own":          {"name": "own work"},
    "generated":    {"name": "generated with AI (the generator's plan terms)", "terms": True},
    "single-user":  {"name": "licensed pack, single user (no credit, never redistributed)", "terms": True, "pack": True},
    "personal-only": {"name": "personal / non-commercial use only", "nc": True},
    "unknown":      {"name": "unknown"},
}


def norm_license(s):
    """Any license text or URL -> a key of LICENSES ('unknown' when it cannot tell). A restriction (NonCommercial,
    NoDerivatives, ShareAlike, personal use) is read first and always survives."""
    t = str(s or "").lower().replace("_", "-")
    for h in "\u2010\u2011\u2012\u2013\u2014\u2212\u00ad":
        t = t.replace(h, "-")
    t = " ".join(t.split())
    for a, b in (("non commercial", "noncommercial"), ("non-commercial", "noncommercial"), ("no derivatives", "noderivatives"),
                 ("no derivs", "noderivs"), ("no-deriv", "noderiv"), ("share alike", "sharealike"), ("share-alike", "sharealike")):
        t = t.replace(a, b)
    if not t:
        return "unknown"
    for k in LICENSES:
        if t == k.lower():
            return k
    nc = bool("noncommercial" in t or re.search(r"\bnc\b|by-nc|\bnc-|no commercial|not for commercial|commercial use (is )?(not|prohibited|forbidden)"
                                              r"|personal use(?!.{0,4}(and|or) commercial)|editorial use only|non-profit only", t))
    nd = bool("noderiv" in t or re.search(r"\bnd\b|-nd\b|by-nd|no (changes|modifications)", t))
    sa = bool("sharealike" in t or re.search(r"\bsa\b|-sa\b", t))
    if "sampling" in t:
        return "NC-Sampling+" if nc else "Sampling+"
    if ("publicdomain/zero" in t or "cc0" in t or "creative commons 0" in t or t in ("public domain", "pd", "zero")) and not (nc or nd or sa):
        return "CC0"
    if "attribution" in t or "creativecommons.org/licenses/by" in t or re.match(r"(cc[- ]?)?by\b", t) or t.startswith(("cc by", "cc-by")):
        return "CC-BY" + ("-NC" if nc else "") + ("-SA" if sa else "") + ("-ND" if nd and not sa else "")
    if nc:
        return "personal-only"   # before every permissive rule: a restriction always wins
    if re.search(r"\bmit\b", t): return "MIT"
    if "apache" in t: return "Apache-2.0"
    if re.search(r"\bbsd\b", t): return "BSD"
    if re.search(r"\bisc\b", t): return "ISC"
    if "ofl" in t or "open font" in t: return "OFL-1.1"
    if t in ("own work", "ours", "motion dna", "made in code"): return "own"
    if t.startswith(("generated", "ai-generated", "ai generated")): return "generated"
    if "single" in t or "eula" in t or "royalty-free" in t: return "single-user"
    return "unknown"


def now():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def path_of(folder):
    return pathlib.Path(folder) / FILENAME


def load(folder):
    p = path_of(folder)
    if not p.exists():
        return {"version": 1, "items": []}
    data = json.loads(p.read_text(encoding="utf-8-sig"))   # -sig: a file saved by Notepad starts with a BOM
    if isinstance(data, list):   # a hand-written list (MotionMaxxing's shape) is read as items
        data = {"version": 1, "items": data}
    if not isinstance(data, dict):
        raise ValueError(f"{p}: not a credits file (a JSON object or list)")
    items = data.get("items")
    if items is None:
        items = data.get("credits") or data.get("assets") or []   # other hand-written shapes
    data["items"] = [{k: (v if k not in ("file", "id", "title", "source", "license") or v is None else str(v)) for k, v in x.items()}
                     for x in ({"file": i} if isinstance(i, str) else i for i in (items if isinstance(items, list) else [])) if isinstance(x, dict)]
    data.pop("credits", None)
    return data


def save(folder, data):
    p = path_of(folder)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.part")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)   # atomic: a crash never leaves half a file
    return p


def rel(folder, f):
    if not f:
        return ""
    fp = pathlib.Path(f)
    try:
        return fp.resolve().relative_to(pathlib.Path(folder).resolve()).as_posix()
    except (ValueError, OSError):
        return fp.as_posix()


def key_of(e):
    return (str(e.get("id") or "")).lower() or (str(e.get("file") or "")).lower() or (str(e.get("source") or "") + "|" + str(e.get("title") or "")).lower()


def add(folder, entry):
    """Adds or refreshes one entry (same id, or same file) in <folder>/credits.json; returns the stored entry."""
    folder = pathlib.Path(folder)
    e = {k: v for k, v in dict(entry).items() if v not in (None, "", [], {})}
    given_by_hand = bool(e.pop("license_by_hand", False))   # credits add with an explicit license: the only thing that may relax one
    for f in ("file", "id", "title", "source"):
        if f in e:
            e[f] = str(e[f])
    if e.get("file"):
        e["file"] = rel(folder, e["file"])
    e["license"] = norm_license(e.get("license"))
    data = load(folder)
    k, olds, keep = key_of(e), [], []
    for x in data["items"]:
        if key_of(x) == k or (e.get("file") and str(x.get("file") or "").lower() == e["file"].lower()):
            olds.append(x)
        else:
            keep.append(x)
    flags = ("nc", "nd", "sa", "credit", "terms", "pack")
    weight = {"nc": 1000, "nd": 100, "sa": 100, "credit": 10, "terms": 5, "pack": 5}   # NonCommercial always ranks strictest

    def strict(x):
        L = LICENSES[norm_license(x.get("license"))]
        return sum(w for f, w in weight.items() if L.get(f))
    old = max(olds, key=strict) if olds else None   # the strictest match
    data["items"] = keep
    e["added"] = (old or {}).get("added") or now()
    if old:
        e["updated"] = now()
        ol, nl = LICENSES[norm_license(old.get("license"))], LICENSES[e["license"]]
        stricter = any(ol.get(f) and not nl.get(f) for f in flags)
        if old.get("license") not in (None, "", "unknown") and (e["license"] == "unknown" or (stricter and not given_by_hand)):
            for f in ("license", "license_url", "source", "author"):   # a later automatic guess never weakens what was recorded
                if f in old:
                    e[f] = old[f]
        for f in ("prompt", "model", "author", "title", "url"):   # a later, thinner call never erases what we knew
            if f in old and f not in e:
                e[f] = old[f]
    data["items"].append(e)
    save(folder, data)
    return e


# ---------- automatic classification of a file by where it comes from ----------

def _pack_license(p):
    """assets.free/<pack>/LICENSE.txt (written by fetch_free_assets.py) -> (pack name, license, source URL)."""
    for parent in [p] + list(p.parents):
        lic = parent / "LICENSE.txt"
        if parent.parent == FREE and lic.exists():
            lines = lic.read_text(encoding="utf-8", errors="replace").splitlines()
            get = lambda k: next((ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith(k)), "")
            return (lines[0].strip() if lines else parent.name), get("license") or "unknown", get("source")
    return None


def comfy_meta(path):
    """Prompt and model from a ComfyUI PNG (its 'prompt' text chunk holds the API graph). {} if none."""
    try:
        with open(path, "rb") as f:
            if f.read(8) != b"\x89PNG\r\n\x1a\n":
                return {}
            chunks = {}
            while True:
                head = f.read(8)
                if len(head) < 8:
                    break
                n, typ = struct.unpack(">I4s", head)
                body = f.read(n); f.read(4)
                if typ == b"tEXt" and b"\x00" in body:
                    k, v = body.split(b"\x00", 1); chunks[k.decode("latin-1")] = v.decode("latin-1", "replace")
                elif typ == b"iTXt":
                    k, rest = body.split(b"\x00", 1)
                    comp, rest = rest[0], rest[2:]
                    rest = rest.split(b"\x00", 2)[-1]
                    chunks[k.decode("latin-1")] = (zlib.decompress(rest) if comp else rest).decode("utf-8", "replace")
                elif typ == b"IEND":
                    break
        graph = json.loads(chunks.get("prompt") or "{}")
    except (OSError, ValueError, zlib.error, struct.error):
        return {}
    models, texts = [], []
    for node in graph.values() if isinstance(graph, dict) else []:
        ins = node.get("inputs", {}) if isinstance(node, dict) else {}
        for k in ("ckpt_name", "unet_name", "model_name", "lora_name"):
            if isinstance(ins.get(k), str):
                models.append(ins[k])
        if "TextEncode" in str(node.get("class_type", "")) and isinstance(ins.get("text"), str) and ins["text"].strip():
            texts.append(ins["text"].strip())
    out = {}
    if models: out["model"] = ", ".join(dict.fromkeys(models))
    if texts: out["prompt"] = max(texts, key=len)[:2000]   # the longest is the positive prompt in nearly every graph
    return out


# generator domains: a URL counts only when its host IS one of these or a subdomain (floralstock.com is not FLORA)
GENERATORS = (("flora.ai", "FLORA"), ("florafauna.ai", "FLORA"), ("krea.ai", "Krea"), ("127.0.0.1:8188", "ComfyUI"), ("localhost:8188", "ComfyUI"),
              ("elevenlabs.io", "ElevenLabs"), ("replicate.delivery", "Replicate"), ("replicate.com", "Replicate"), ("fal.media", "fal"),
              ("openai.com", "OpenAI"), ("midjourney.com", "Midjourney"), ("runwayml.com", "Runway"), ("higgsfield.ai", "Higgsfield"),
              ("minimax.io", "MiniMax"), ("hailuoai.video", "MiniMax"), ("suno.com", "Suno"), ("suno.ai", "Suno"))


def classify(path=None, url=None):
    """What we can tell about a file from where it came from, offline. Returns a partial credit entry."""
    where = (str(url or "") + " " + str(path or "")).lower().replace("\\", "/")
    p = pathlib.Path(path).resolve() if path else None
    if p is not None:
        pack = _pack_license(p) if FREE.exists() and str(p).lower().startswith(str(FREE.resolve()).lower()) else None
        if pack:
            return {"source": pack[0], "license": pack[1], "url": pack[2], "title": p.stem, "via": "free pack (assets.free)"}
        if "misterhorse" in where or "assetpacks" in where:
            return {"source": "Animation Composer asset pack", "license": "single-user", "title": p.stem}
        if "/freesound/" in where:
            return {"source": "Freesound", "license": "unknown", "title": p.stem}   # the Freesound route writes the full entry itself
    try:
        host = urllib.parse.urlparse(str(url)).netloc.lower().split("@")[-1] if url else ""
    except ValueError:
        host = ""
    local = where if p is not None else ""
    comfy_out = any(d in local for d in ("/comfyui/output/", "/comfyui/temp/"))   # ComfyUI's input/ holds the user's own images
    for needle, name in GENERATORS:
        if (host and (host == needle or host.endswith("." + needle))) or (name == "ComfyUI" and comfy_out):
            e = {"source": name, "license": "generated", "title": (p.stem if p else "")}
            if p is not None and p.suffix.lower() == ".png":
                e.update(comfy_meta(p))
            return e
    if p is not None:
        meta = comfy_meta(p) if p.suffix.lower() == ".png" else {}
        if meta:
            return {"source": "ComfyUI", "license": "generated", "title": p.stem, **meta}
        own_dirs = ("renders/gl_mattes", "renders/web_fx", "renders/sound", "tools", "library", "assets", "panel")
        try:
            r = p.relative_to(ROOT.resolve()).as_posix()
            if any(r == d or r.startswith(d + "/") for d in own_dirs):   # only what our own tools render or ship
                return {"source": "Motion DNA", "license": "own", "title": p.stem, "via": "made by a Motion DNA tool"}
        except ValueError:
            pass
    return {"source": "local file" if p is not None else "web", "license": "unknown", "title": (p.stem if p else ""), "url": url or ""}


# ---------- check and text ----------

def check(folder, use="commercial", files=None):
    """[(level, message)] with level 'error' (the license forbids the use, or we cannot tell) or 'warn' (needs a look)."""
    folder = pathlib.Path(folder)
    items = load(folder)["items"]
    out = []
    for e in items:
        lic = norm_license(e.get("license"))
        L = LICENSES[lic]
        name = e.get("title") or e.get("file") or e.get("id") or "?"
        tag = f"{name} ({e.get('source', '?')}, {lic})"
        if lic == "unknown":
            out.append(("error", f"{tag}: license unknown. Find it before delivery, or record it: credits.py add --file … --license …"))
        if L.get("nc") and use == "commercial":
            out.append(("error", f"{tag}: NonCommercial: not allowed in client or paid work. Replace it (a CC0 search) or get a license from the author."))
        if L.get("nd"):
            out.append(("warn", f"{tag}: NoDerivatives: use it whole and unchanged (no cut, no effect, no retime) or replace it."))
        if L.get("sa"):
            out.append(("warn", f"{tag}: ShareAlike: the piece that adapts it must carry the same license. Rarely acceptable for client work."))
        if L.get("sampling") and use == "commercial":
            out.append(("warn", f"{tag}: Sampling+: only transformed samples may be used commercially, never the recording as is."))
        if L.get("credit") and not e.get("author"):
            out.append(("error", f"{tag}: needs a credit but has no author."))
        if lic == "generated" and not e.get("model"):
            out.append(("warn", f"{tag}: generated, but no model is recorded: add it (the plan terms of that model decide commercial use)."))
        if lic == "generated" and not e.get("prompt") and (e.get("kind") or "") not in ("vo", "music"):
            out.append(("warn", f"{tag}: generated with no prompt recorded."))
        if lic == "single-user" and use != "internal":
            out.append(("warn", f"{tag}: licensed pack: fine in a render, but never hand over the raw file (no handoff folder, no repo)."))
        if e.get("file") and not (folder / e["file"]).exists() and not pathlib.Path(e["file"]).exists():
            out.append(("warn", f"{tag}: file not found any more ({e['file']}): remove the entry if it left the project."))
    if files:   # footage used in the AE project with no entry: the gap no tool saw
        known = set()
        for e in items:
            if e.get("file"):
                f = pathlib.Path(e["file"])
                known.add(str((f if f.is_absolute() else folder / f).resolve()).lower())
        for f in files:
            fp = pathlib.Path(f)
            if str(fp.resolve()).lower() in known:
                continue
            c = classify(fp)
            lic = norm_license(c.get("license"))
            if lic in ("own", "CC0"):
                continue   # made by our own tools, or a CC0 pack: nothing to credit or check
            out.append(("error" if lic == "unknown" or LICENSES[lic].get("nc") else "warn",
                        f"{fp.name}: in the project but not in credits.json ({c.get('source', '?')}, {lic}). Record it (credits add, or import it with import_media credit=…)."))
    return out


def text(folder, show_all=False):
    """End-credits text: the credits a license requires (TASL: Title, Author, Source, License), then, with show_all,
    everything else (CC0, generated, own) so the team can thank or disclose it."""
    items = load(folder)["items"]
    need = [e for e in items if LICENSES[norm_license(e.get("license"))].get("credit")]
    groups = {"music": "Music", "vo": "Voice", "sfx": "Sound effects", "sound": "Sound effects", "video": "Footage", "image": "Images",
              "vfx": "Visual effects", "overlay": "Visual effects", "texture": "Visual effects", "code": "Code"}
    lines = []

    def tasl(e):
        lic = norm_license(e.get("license"))
        t = f"\"{e.get('title') or pathlib.Path(e.get('file', '?')).stem}\""
        t += f" by {e['author']}" if e.get("author") else ""
        t += f" ({e['url']})" if e.get("url") else f", {e.get('source', '')}"
        return t + f", licensed under {LICENSES[lic]['name']}"
    if need:
        by = {}
        for e in need:
            by.setdefault(groups.get(e.get("kind", ""), "Other"), []).append(e)
        for g, es in by.items():
            lines.append(g)
            lines += ["  " + tasl(e) for e in es]
    else:
        lines.append("No credit is required by the licenses in this project.")
    if show_all:
        rest = [e for e in items if e not in need]
        gen = [e for e in rest if norm_license(e.get("license")) == "generated"]
        if gen:
            models = sorted({f"{e.get('source', '?')}" + (f" ({e['model']})" if e.get("model") else "") for e in gen})
            lines += ["", "Made with AI: " + ", ".join(models)]
        cc0 = sorted({e.get("source", "?") + (f" ({e['author']})" if e.get("author") else "") for e in rest if norm_license(e.get("license")) == "CC0"})
        if cc0:
            lines += ["", "Public-domain sounds and images (CC0, no credit required): " + ", ".join(cc0)]
        other = [e for e in rest if e not in gen and norm_license(e.get("license")) != "CC0"]
        if other:
            lines += ["", "Also used:"] + [f"  {e.get('title') or e.get('file')} · {e.get('source', '?')} · {LICENSES[norm_license(e.get('license'))]['name']}" for e in other]
    return "\n".join(lines)


def report(folder, use="commercial", files=None, show_all=True):
    """One block for the MCP tool: the check, then the credits text."""
    issues = check(folder, use, files)
    n = len(load(folder)["items"])
    head = f"credits.json: {n} item(s) in {path_of(folder).as_posix()}"
    errs = [m for lv, m in issues if lv == "error"]
    warns = [m for lv, m in issues if lv == "warn"]
    body = [head, f"check ({use} use): " + ("OK" if not issues else f"{len(errs)} problem(s), {len(warns)} note(s)")]
    body += ["  ✗ " + m for m in errs] + ["  ! " + m for m in warns]
    body += ["", "End credits:", text(folder, show_all)]
    return "\n".join(body), bool(errs)


def main():
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["text", "check", "list", "add"])
    ap.add_argument("folder", nargs="?", default=os.getcwd())
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--use", default="commercial", choices=["commercial", "personal", "internal"])
    ap.add_argument("--files", nargs="*")
    for f in ("file", "source", "license", "author", "title", "model", "prompt", "url", "kind", "id"):
        ap.add_argument("--" + f)
    a = ap.parse_args()
    if a.cmd == "text":
        print(text(a.folder, a.all)); return 0
    if a.cmd == "list":
        for e in load(a.folder)["items"]:
            print(f"{e.get('license', '?'):<12} {e.get('source', '?'):<22} {e.get('title') or e.get('file') or e.get('id')}")
        return 0
    if a.cmd == "add":
        base = classify(a.file) if a.file else {}
        given = {k: getattr(a, k) for k in ("file", "source", "license", "author", "title", "model", "prompt", "url", "kind", "id") if getattr(a, k)}
        e = add(a.folder, {**base, **given, "via": "credits.py add", "license_by_hand": bool(a.license)})
        print(f"recorded {e.get('title') or e.get('file')} ({e['license']}) in {path_of(a.folder)}"); return 0
    issues = check(a.folder, a.use, a.files)
    for lv, m in issues:
        print(("✗ " if lv == "error" else "! ") + m)
    print("OK" if not issues else f"{sum(1 for lv, _ in issues if lv == 'error')} problem(s)")
    return 1 if any(lv == "error" for lv, _ in issues) else 0


if __name__ == "__main__":
    sys.exit(main())
