#!/usr/bin/env python3
"""Freesound search, preview and download, licensed for use: CC0 by default, CC-BY on request (its credit is written
automatically), NonCommercial and unknown licenses never offered. A downloaded sound lands in the project's folder
(<folder of the .aep>/sound/freesound/, else renders/sound/freesound/; a token gets Freesound's HQ preview, ~128 kbps,
converted to 48 kHz WAV: the original file needs a per-user OAuth2 login), gets its entry in that project's credits.json
(tools/credits.py) and in a machine-level index (library/freesound.local.json, git-ignored), so it can be listed and
placed again offline. In After Effects it goes through the usual route: MCP list_assets source="freesound" and
add_asset name="freesound:<id>".

The API key is read from the OS keychain (Windows Credential Manager / macOS Keychain) or the FREESOUND_API_KEY
environment variable, never from the repo or the chat. Without a key, or offline, everything falls back to the local
packs and the sounds downloaded before. Get a key at https://freesound.org/apiv2/apply and store it yourself:
  python tools/freesound.py key            asks for the key without showing it, saves it in the keychain
  python tools/freesound.py key --check    says whether a key is saved (never prints it)

Usage:
  python tools/freesound.py search "glass ting" [--license cc0|by] [--min 0.1] [--max 4] [--n 12] [--sort score|downloads|rating]
  python tools/freesound.py preview <id> [--play]          saves the preview MP3 (renders/freesound_previews) and plays it
  python tools/freesound.py get <id> [--folder <project folder>] [--name ting] [--license cc0|by]
  python tools/freesound.py local [query]                   sounds downloaded before (works offline)
"""
import argparse
import datetime
import getpass
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import credits  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://freesound.org/apiv2"
FIELDS = "id,name,duration,license,username,previews,avg_rating,num_downloads,url,tags"
SERVICE, ACCOUNT = "motion-dna-freesound", "api-key"
LOCAL = ROOT / "library" / "freesound.local.json"
PREVIEWS = ROOT / "renders" / "freesound_previews"
FILTER = {"cc0": 'license:"Creative Commons 0"', "by": '(license:"Creative Commons 0" OR license:"Attribution")'}
ALLOWED = {"cc0": {"CC0"}, "by": {"CC0", "CC-BY"}}
MAX_BYTES = 200 * 1024 ** 2
urlopen = urllib.request.urlopen   # tests replace this: no test ever touches the network


class NoKey(RuntimeError):
    pass


# ---------- the key: OS keychain or environment, never stored in the repo ----------

def _keyring():
    try:
        import keyring   # only if already installed: never installed by us
        return keyring
    except Exception:
        return None


def get_key():
    if os.environ.get("FREESOUND_API_KEY"):
        return os.environ["FREESOUND_API_KEY"].strip()
    kr = _keyring()
    if kr:
        for svc, acct in ((SERVICE, ACCOUNT), ("motionmaxxing-freesound", getpass.getuser())):   # also a key saved by MotionMaxxing X
            try:
                k = kr.get_password(svc, acct)
            except Exception:
                k = None
            if k:
                return k.strip()
    if sys.platform == "darwin":
        for svc in (SERVICE, "motionmaxxing-freesound"):
            r = subprocess.run(["security", "find-generic-password", "-s", svc, "-w"], capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
    return None


def set_key():
    key = getpass.getpass("Freesound API key (hidden): ").strip()
    if not key:
        return "No key entered, nothing saved."
    kr = _keyring()
    if kr:
        kr.set_password(SERVICE, ACCOUNT, key)
        return f"Saved in the {'Windows Credential Manager' if os.name == 'nt' else 'keychain'} as '{SERVICE}'."
    if sys.platform == "darwin":   # no key in argv (other processes could read it): security asks for it itself
        print("macOS asks for the key again (twice): paste it there.")
        subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", ACCOUNT, "-w"], check=True)
        return f"Saved in your login Keychain as '{SERVICE}'."
    return ("No keychain module here (the Python package 'keyring' is not installed, and Motion DNA does not install it). "
            "Set the environment variable FREESOUND_API_KEY instead, or ask whoever runs this machine to install keyring.")


# ---------- API ----------

def _get(path, params, key):
    url = API + path + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(4):   # Freesound throttles bursts (429) and has brief server errors: back off and retry
        req = urllib.request.Request(url, headers={"Authorization": "Token " + key, "User-Agent": "MotionDNA/1.0"})
        try:
            with urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise RuntimeError("Freesound rejected the API key (401): save a new one with python tools/freesound.py key") from None
            if e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"Freesound answered {e.code}") from None
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Freesound is busy ({getattr(last, 'code', '?')}): try again in a minute")


def _row(x):
    return {"id": int(x["id"]), "name": x.get("name", ""), "seconds": round(float(x.get("duration") or 0), 2),
            "license": credits.norm_license(x.get("license")), "license_url": x.get("license", ""), "author": x.get("username", ""),
            "url": x.get("url", ""), "preview": (x.get("previews") or {}).get("preview-hq-mp3", ""), "tags": (x.get("tags") or [])[:8],
            "rating": round(float(x.get("avg_rating") or 0), 1), "downloads": x.get("num_downloads", 0)}


def search(query, license="cc0", min_s=0.0, max_s=30.0, n=12, sort="score", key=None):
    """Sounds whose license allows client work: CC0 (default) or CC0 + CC-BY. NonCommercial and Sampling+ never pass."""
    if license not in FILTER:
        raise ValueError("license must be cc0 or by (NonCommercial sounds are never offered)")
    key = key or get_key()
    if not key:
        raise NoKey("no Freesound key")
    filt = f'{FILTER[license]} duration:[{float(min_s)} TO {float(max_s)}]'
    res = _get("/search/text/", {"query": query, "filter": filt, "fields": FIELDS, "page_size": max(1, min(int(n), 150)),
                                 "sort": {"score": "score", "downloads": "downloads_desc", "rating": "rating_desc"}.get(sort, "score")}, key)
    rows = [_row(x) for x in res.get("results", [])]
    return [r for r in rows if r["license"] in ALLOWED[license]], int(res.get("count", 0))   # belt and braces: re-check every license


def _local():
    try:
        return json.loads(LOCAL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def local_matches(query=""):
    """Sounds downloaded before on this machine whose file still exists (offline)."""
    q = (query or "").lower()
    out = []
    for sid, m in _local().items():
        if pathlib.Path(m.get("path", "")).exists() and (not q or q in json.dumps(m, ensure_ascii=False).lower()):
            out.append({"id": int(sid), **m})
    return out


def _fetch(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "MotionDNA/1.0"})
    part = dest.with_suffix(dest.suffix + ".part")
    got = 0
    try:
        with urlopen(req, timeout=60) as r, open(part, "wb") as f:
            if r.headers.get("Content-Type", "").startswith("text/html"):
                raise RuntimeError("the preview URL answered with a web page")
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > MAX_BYTES:
                    raise RuntimeError("the file is larger than 200 MB")
                f.write(chunk)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(dest)
    return dest


def preview(sound_id, play=False, key=None):
    """Saves the HQ preview MP3 of one sound in renders/freesound_previews and optionally plays it."""
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    dest = PREVIEWS / f"{int(sound_id)}.mp3"
    m = _local().get(str(int(sound_id)))
    if not dest.exists():
        if m and m.get("preview"):
            url = m["preview"]
        else:
            key = key or get_key()
            if not key:
                raise NoKey("no Freesound key")
            url = _row(_get(f"/sounds/{int(sound_id)}/", {"fields": FIELDS}, key))["preview"]
        _fetch(url, dest)
    if play:
        if os.name == "nt":
            os.startfile(str(dest))  # noqa: S606  the user's default player
        else:
            subprocess.Popen(["afplay" if sys.platform == "darwin" else "xdg-open", str(dest)])
    return dest


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")[:40] or "sound"


def get(sound_id, folder, name=None, license="by", kind="sfx", key=None):
    """Puts one sound in <folder>/sound/freesound (WAV when ffmpeg is here, else the MP3 preview) and records its credit
    in <folder>/credits.json. Offline it reuses the copy downloaded before. Returns (path, credit entry)."""
    sid = str(int(sound_id))
    folder = pathlib.Path(folder)
    out_dir = folder / "sound" / "freesound"
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = _local()
    m = idx.get(sid)
    allowed = ALLOWED.get(license, ALLOWED["by"])
    if m and pathlib.Path(m.get("path", "")).exists():   # offline route: the sound is already on this machine
        if credits.norm_license(m.get("license")) not in allowed:
            raise RuntimeError(f"sound {sid} is {m.get('license')}: not allowed with license='{license}'")
        src = pathlib.Path(m["path"])
        path = out_dir / src.name
        if src.resolve() != path.resolve() and not path.exists():
            shutil.copy2(src, path)
        info = m
    else:
        key = key or get_key()
        if not key:
            raise NoKey(f"no Freesound key, and sound {sid} was never downloaded on this machine")
        info = _row(_get(f"/sounds/{sid}/", {"fields": FIELDS}, key))
        info["name"] = info["name"] or sid
        if info["license"] not in allowed:
            raise RuntimeError(f"sound {sid} is {info['license']} ({info['license_url']}): not allowed for client work"
                               + ("" if info["license"] != "CC-BY" else " with license='cc0' (pass license='by' to accept it with its credit)"))
        stem = f"{_slug(name or info['name'])}_{sid}"
        mp3 = _fetch(info["preview"], out_dir / f"{stem}.mp3")
        path = mp3
        if shutil.which("ffmpeg"):
            wav = out_dir / f"{stem}.wav"
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-ar", "48000", str(wav)], capture_output=True)
            if r.returncode == 0 and wav.exists():
                mp3.unlink(missing_ok=True)
                path = wav
        idx[sid] = {k: info[k] for k in ("name", "seconds", "license", "license_url", "author", "url", "preview", "tags")}
        idx[sid].update(path=str(path.resolve()), downloaded=datetime.date.today().isoformat())
        LOCAL.parent.mkdir(parents=True, exist_ok=True)
        LOCAL.write_text(json.dumps(idx, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    entry = {"id": f"freesound:{sid}", "kind": kind, "file": str(path), "source": "Freesound", "title": info["name"], "author": info["author"],
             "license": credits.norm_license(info["license"]), "license_url": info.get("license_url", ""), "url": info["url"], "via": "freesound"}
    try:
        entry = credits.add(folder, entry)
    except Exception as ex:   # noqa: BLE001  a broken credits.json must not lose the sound: the caller reports it
        entry["credit_error"] = str(ex)
    return path, entry


def line(r):
    return (f"freesound:{r['id']}|{r['seconds']:.2f}s|{r['license']}|{r['name'][:60]} (by {r['author']})"
            + (f"|rating {r['rating']}" if r.get("rating") else "") + (f"|preview {r['preview']}" if r.get("preview") else ""))


def main():
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    ap = argparse.ArgumentParser(description="Freesound for Motion DNA (CC0 / CC-BY only)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("key"); k.add_argument("--check", action="store_true")
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--license", default="cc0", choices=list(FILTER))
    s.add_argument("--min", type=float, default=0); s.add_argument("--max", type=float, default=30); s.add_argument("--n", type=int, default=12)
    s.add_argument("--sort", default="score", choices=["score", "downloads", "rating"])
    p = sub.add_parser("preview"); p.add_argument("id", type=int); p.add_argument("--play", action="store_true")
    g = sub.add_parser("get"); g.add_argument("id", type=int); g.add_argument("--folder", default=str(ROOT / "renders"))
    g.add_argument("--name"); g.add_argument("--license", default="by", choices=list(FILTER)); g.add_argument("--kind", default="sfx")
    lo = sub.add_parser("local"); lo.add_argument("query", nargs="?", default="")
    a = ap.parse_args()
    try:
        if a.cmd == "key":
            print(("Freesound key: " + ("saved" if get_key() else "not saved")) if a.check else set_key())
        elif a.cmd == "search":
            rows, count = search(a.query, a.license, a.min, a.max, a.n, a.sort)
            print("\n".join(line(r) for r in rows) or "no match"); print(f"{count} matches on Freesound ({a.license})")
        elif a.cmd == "preview":
            print(preview(a.id, a.play))
        elif a.cmd == "get":
            path, e = get(a.id, a.folder, a.name, a.license, a.kind)
            print(f"{path} | {e['license']} | by {e.get('author')} | credit in {credits.path_of(a.folder)}")
        else:
            print("\n".join(line(r) for r in local_matches(a.query)) or "no sound downloaded yet")
    except NoKey as e:
        print(f"{e}. Save one with: python tools/freesound.py key  (get it at https://freesound.org/apiv2/apply). "
              "Meanwhile: the local packs (python tools/index_assets.py, MCP list_assets) and the sounds downloaded before (freesound.py local).")
        return 2
    except (RuntimeError, urllib.error.URLError, OSError) as e:
        print(f"Freesound: {e}"); return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
