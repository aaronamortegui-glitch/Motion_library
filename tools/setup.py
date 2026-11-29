"""Install, update or uninstall Motion DNA on this machine (Windows or macOS): everything a designer or Claude needs.

  python tools/setup.py               # install: panel + library + fonts + local asset previews + checks
  python tools/setup.py --update      # update: git pull (never over local changes), clean what is old, install the new
  python tools/setup.py --uninstall   # remove the panel loaders, the MCP registration and the fonts it installed
  add --mcp-user to register the MCP server for Claude Code in every folder (claude mcp add -s user motion-dna)
  add --ae-watchdog (Windows) to start the After Effects watchdog at sign-in: it closes AE's safe dialogs and flags a frozen AE

Install / update:
  1. Cleans what an older version left: the pre-rename panel loader ("SS Motion.jsx"), loaders of other clones or old
     paths, loose copies of the panel script, the old MCP name (ss-motion), stale bridge jobs, previews of assets that
     no longer exist.
  2. Installs File > Scripts > Motion DNA (opens the panel) and a Startup script (starts the Claude bridge when AE
     opens) in every AE version found, and removes the old Window > Motion DNA.jsx entry. The panel reads the library
     straight from THIS clone, so the whole library comes with it. Loading the panel also starts the Claude bridge.
  3. Installs the fonts in assets/fonts (OFL) for the current user, and links the CEP panel (panel/, Window >
     Extensions > Motion DNA) into the user's CEP extensions folder so it also runs from this clone.
  4. If Animation Composer asset packs are installed, indexes them and builds their previews (local only, never in git).
  5. Checks the library files and the tools Claude uses, and prints the steps only the user can do in After Effects.
  6. Links the repo's Claude skills (motion-dna, video-templates, motion-deck) into ~/.claude/skills, so Claude knows Motion DNA
     in every folder; an update brings the new skills with it, --uninstall removes the links.
  7. Sound kit (MCP add_sound): makes sure Python has Playwright, which renders the sounds in the installed Chrome or
     Edge. Last, like 6: a problem here is a note, never a stop.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAC = sys.platform == "darwin"
OK, WARN = "  ok   ", "  !!   "
OLD_LOADERS = ["SS Motion.jsx", "ss_panel.jsx", "SS_Motion.jsx"]   # names older versions or manual copies used
LOADER = "Motion DNA.jsx"


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def git(*a):
    return run(["git", "-C", str(ROOT), *a])


def head():
    r = git("rev-parse", "--short", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else "?"


def scripts_dirs():
    """The per-user Scripts folder of every After Effects version on this machine: File > Scripts > Motion DNA.jsx (opens
    the panel) and Startup/Motion DNA.jsx (starts the Claude bridge when AE opens) live there."""
    if MAC:
        base = pathlib.Path.home() / "Library/Preferences/Adobe/After Effects"
        return [d / "Scripts" for d in base.glob("*") if d.is_dir() and d.name[:1].isdigit()]
    base = pathlib.Path(os.environ.get("APPDATA", "")) / "Adobe/After Effects"
    return [d / "Scripts" for d in base.glob("*") if d.is_dir() and re.match(r"^\d+(\.\d+)?$", d.name)]


def panel_dirs():
    """(folder, needs admin) for every 'ScriptUI Panels' folder: where older versions put Window > Motion DNA.jsx, a
    dockable entry that opened a second, empty window. Only cleaned now, never installed into."""
    out = [(d / "ScriptUI Panels", False) for d in scripts_dirs()]
    if MAC:
        out += [(d / "Scripts/ScriptUI Panels", True) for d in pathlib.Path("/Applications").glob("Adobe After Effects 20*")]
    else:
        out += [(d / "Support Files/Scripts/ScriptUI Panels", True) for d in pathlib.Path("C:/Program Files/Adobe").glob("Adobe After Effects*")]
    return out


def ae_installs():
    """{year: app folder} for every After Effects installed (2025, 2026, 2027... side by side). Never a fixed version."""
    root = pathlib.Path("/Applications") if MAC else pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Adobe"
    out = {}
    for d in root.glob("Adobe After Effects 20*"):
        m = re.fullmatch(r"Adobe After Effects (20\d\d)(\.app)?", d.name)
        exe = d / ("Contents/MacOS" if MAC else "Support Files/AfterFX.exe")
        if m and (exe.exists() or MAC):
            out[int(m.group(1))] = d
    return dict(sorted(out.items()))


def ae_user_versions(year):
    """The per-user version folders (27.0, 27.1...) of the After Effects of that year: AE makes them on its first start."""
    major = str(year - 2000)
    return [d.parent for d in scripts_dirs() if d.parent.name.split(".")[0] == major]


def ae_versions_report():
    """One line per installed After Effects: whether File > Scripts / Startup point to this clone. A version never
    started has no user folder yet, so nothing can be installed in it until it opens once."""
    here = str(ROOT).replace("\\", "/").lower()
    found = ae_installs()
    if not found:
        print(WARN + "no After Effects found" + (" in /Applications" if MAC else " in Program Files/Adobe"))
        return False
    good = True
    for year, app in found.items():
        vers = ae_user_versions(year)
        if not vers:
            good = False
            print(WARN + f"After Effects {year}: never opened yet. Open it once, close it, then run setup again")
            continue
        ready = [v.name for v in vers if (loader_root(v / "Scripts" / LOADER) or "").replace("\\", "/").lower() == here]
        ok = bool(ready)
        good &= ok
        print((OK if ok else WARN) + f"After Effects {year} ({', '.join(v.name for v in vers)}): " +
              ("Motion DNA ready" if ok else "loaders missing: run setup again") +
              (" · its own preferences: tick Allow Scripts to Write Files and Access Network in it too" if year >= 2027 else ""))
    return good


def loader_root(f):
    try:
        m = re.search(r'var SS_ROOT = "([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))
        return m.group(1) if m else None
    except OSError:
        return None


def ae_running():
    try:
        if MAC:
            return run(["pgrep", "-f", "Adobe After Effects"]).returncode == 0
        return "afterfx" in run(["tasklist", "/FI", "IMAGENAME eq AfterFX.exe"]).stdout.lower()
    except OSError:
        return False


def clean_old():
    print("1. Clean what an older version left")
    sys.path.insert(0, str(ROOT / "tools"))
    from check_previews import missing
    miss = missing()
    print((OK if not miss else WARN) + ("every preset, style and technique has its preview" if not miss else
          f"{len(miss)} previews missing (the panel shows a placeholder): python tools/check_previews.py"))
    here = str(ROOT).replace("\\", "/").lower()
    found = 0
    for d, admin in panel_dirs():
        if not d.exists():
            continue
        for name in OLD_LOADERS + [LOADER]:
            f = d / name
            if not f.exists():
                continue
            txt = f.read_text(encoding="utf-8", errors="replace")
            ours = name == LOADER or "SS_ROOT" in txt or "SS Motion" in txt or "Motion DNA" in txt
            if not ours:
                continue
            root = (loader_root(f) or "").replace("\\", "/").lower()
            found += 1   # the Window-menu entry is gone for good: it opened a second window next to the panel
            try:
                f.unlink()
                print(OK + f"removed {f}" + (f" (pointed to {root})" if root and root != here else ""))
            except OSError:
                print(WARN + f"cannot remove {f} (needs admin). Delete it by hand, or AE may load an old panel.")
    for d in scripts_dirs():   # File > Scripts and Startup loaders of another clone or path
        for f in (d / LOADER, d / "Startup" / LOADER):
            root = (loader_root(f) or "").replace("\\", "/").lower() if f.exists() else ""
            if f.exists() and root and root != here:
                f.unlink(); found += 1; print(OK + f"removed {f} (pointed to {root})")
    if not found:
        print("      no old panel loaders")
    # the MCP server's old name
    if claude_cli():
        lst = run([claude_cli(), "mcp", "list"]).stdout
        if re.search(r"^ss-motion\b", lst, re.M):
            for scope in ("user", "local", "project"):
                run([claude_cli(), "mcp", "remove", "ss-motion", "-s", scope])
            print(OK + "removed the old MCP registration 'ss-motion' (now 'motion-dna')")
    # stale bridge jobs (a job left in the inbox would run when AE starts). Only with AE closed: while AE runs the marker
    # means "bridge active", and deleting it makes the next MCP call start the bridge again, which toggles it off.
    if ae_running():
        print("      After Effects is open: bridge files left as they are")
    else:
        n = 0
        for f in list((ROOT / "bridge/inbox").glob("*.jsx")) + [ROOT / "bridge/outbox/_bridge_started.txt"]:
            if f.exists():
                f.unlink(); n += 1
        if n:
            print(OK + f"cleared {n} stale bridge file(s)")
    # previews of assets no longer in the local index
    cache, idx = ROOT / "library/assets_cache", ROOT / "library/assets.local.json"
    if cache.exists() and idx.exists():
        import json
        keep = {re.sub(r"[^a-z0-9]+", "-", a["name"].lower()).strip("-") for a in json.load(open(idx, encoding="utf-8"))["assets"]}
        gone = [p for p in cache.glob("*/*.png") if p.stem not in keep]
        for p in gone:
            p.unlink()
        if gone:
            print(OK + f"removed {len(gone)} previews of assets that are gone")
    return True


# Versioned files that the test tools rewrite every time they run (reports and sample images; not research/tests/fixtures, which are
# inputs). Running the tests must not stop an update, so these are restored from git before the pull, and only these.
GENERATED = ("research/tests/layout_report.json", "research/tests/library_report.json", "research/tests/mcp_report.json", "research/tests/library-mosaic.png")


def generated_output(path):
    p = path.replace("\\", "/")
    return p in GENERATED or (p.startswith("research/tests/TEST_") and p.endswith(".png") and "/" not in p[len("research/tests/"):])


def commits_behind():
    """How many commits the remote has that this clone lacks; None when it cannot tell (offline, no upstream)."""
    if git("fetch", "--quiet").returncode != 0:
        return None
    r = git("rev-list", "--count", "HEAD..@{u}")
    if r.returncode != 0:   # a working branch with no upstream: compare with the remote's main line instead
        r = git("rev-list", "--count", "HEAD..origin/HEAD")
        if r.returncode != 0:
            r = git("rev-list", "--count", "HEAD..origin/main")
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None


def update():
    print("0. Update the repo")
    if not (ROOT / ".git").exists():
        print(WARN + "not a git clone: download the new version and run this again"); return False
    dirty = [l for l in git("status", "--porcelain", "--untracked-files=no").stdout.splitlines() if l.strip()]
    outputs = [l[3:].strip().strip('"') for l in dirty if generated_output(l[3:].strip().strip('"'))]
    mine = [l for l in dirty if l[3:].strip().strip('"') not in outputs]
    if mine:   # the person's own work: nothing is touched, not even the test outputs
        behind = commits_behind()
        if behind == 0:   # nothing to pull, so nothing is at risk: reinstall from the files on disk, the changes stay as they are
            print(WARN + f"{len(mine)} local change(s) to tracked files and nothing new to pull: reinstalling the panel from your current files (your changes are kept):")
            for l in mine[:8]:
                print("        " + l)
            return True
        print(WARN + f"{len(mine)} local change(s) to tracked files; not pulling over them" + (f" ({behind} new commit(s) are waiting)" if behind else "") + ". Commit or stash them, then run --update again:")
        for l in mine[:8]:
            print("        " + l)
        return False
    if outputs:
        r = git("checkout", "HEAD", "--", *outputs)
        if r.returncode != 0:
            print(WARN + "could not restore the test outputs (" + (r.stderr.strip() or r.stdout.strip())[:200] + "); not pulling"); return False
        print(OK + f"restored {len(outputs)} test output file(s) the tests had rewritten (they are regenerated when the tests run)")
    before = head()
    r = git("pull", "--ff-only")
    if r.returncode != 0:
        print(WARN + "git pull failed: " + (r.stderr.strip() or r.stdout.strip())[:300]); return False
    after = head()
    print(OK + (f"updated {before} → {after}" if before != after else f"already up to date ({after})"))
    if before != after:
        log = git("log", "--oneline", f"{before}..{after}").stdout.strip().splitlines()
        for l in log[:10]:
            print("        " + l)
        if git("diff", "--quiet", before, after, "--", "tools/setup.py").returncode != 0:   # the rest must run the new installer
            print("      setup.py changed: running the new version\n")
            args = [a for a in sys.argv[1:] if a != "--update"]
            sys.exit(subprocess.call([sys.executable, str(ROOT / "tools/setup.py")] + args))
    return True


def panel():
    print("2. After Effects entry points (File > Scripts > Motion DNA, Startup bridge)")
    r = run(["bash", str(ROOT / "tools/install_panel.sh")]) if MAC else \
        run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools/install_panel.ps1")])
    for line in (r.stdout + r.stderr).splitlines():
        if line.strip():
            print("      " + line.strip())
    return r.returncode == 0


CEP_ID = "com.motiondna.panel"


def cep_dir():
    if MAC:
        return pathlib.Path.home() / "Library/Application Support/Adobe/CEP/extensions"
    return pathlib.Path(os.environ.get("APPDATA", "")) / "Adobe/CEP/extensions"


def cep_debug_versions():
    """CSXS versions with PlayerDebugMode=1 (unsigned extensions only load with it)."""
    on = []
    for v in range(9, 14):
        if MAC:
            r = run(["defaults", "read", f"com.adobe.CSXS.{v}", "PlayerDebugMode"])
            if r.stdout.strip() == "1":
                on.append(v)
        else:
            r = run(["reg", "query", rf"HKCU\Software\Adobe\CSXS.{v}", "/v", "PlayerDebugMode"])
            if r.returncode == 0 and re.search(r"PlayerDebugMode\s+REG_SZ\s+1", r.stdout):
                on.append(v)
    return on


SIGNER_URL = "https://raw.githubusercontent.com/Adobe-CEP/CEP-Resources/master/ZXPSignCMD/4.1.3/" + \
    ("macOS/ZXPSignCmd" if MAC else "x64/ZXPSignCmd.exe")   # Adobe's official signing tool (CEP-Resources)
CACHE = ROOT / "tools/.cache"   # git-ignored: the signer, this machine's self-signed certificate, the built .zxp


def is_junction(path):
    """os.path.isjunction exists only from Python 3.12 (macOS ships 3.9): read the reparse-point flag instead."""
    if hasattr(os.path, "isjunction"):
        return os.path.isjunction(path)
    if MAC:
        return False
    try:
        return bool(os.lstat(path).st_file_attributes & 0x400) and not os.path.islink(path)   # FILE_ATTRIBUTE_REPARSE_POINT
    except (OSError, AttributeError):
        return False


def remove_ext(path):
    """Removes the installed panel: a link (junction / symlink) only loses the link, never the files it points to."""
    if not (path.exists() or path.is_symlink()):
        return
    if path.is_symlink():
        os.unlink(path)
    elif is_junction(path):
        os.rmdir(path)
    else:
        shutil.rmtree(path)


def signer():
    exe = CACHE / ("ZXPSignCmd" if MAC else "ZXPSignCmd.exe")
    if not exe.exists():
        import urllib.request
        CACHE.mkdir(parents=True, exist_ok=True)
        print(f"      downloading Adobe's ZXPSignCmd (once) from {SIGNER_URL}")
        part = exe.with_name(exe.name + ".part")   # a cut download never stays cached as the signer
        try:
            urllib.request.urlretrieve(SIGNER_URL, part)
        except Exception:   # python.org's Python on macOS has no CA certificates until "Install Certificates.command"
            r = run(["curl", "-fsSL", "-o", str(part), SIGNER_URL])
            if r.returncode != 0:
                part.unlink(missing_ok=True)
                raise RuntimeError("could not download ZXPSignCmd: " + (r.stderr.strip() or "curl failed"))
        part.replace(exe)
        if MAC:
            exe.chmod(0o755)
    return exe


def sign_panel():
    """Builds a signed .zxp of panel/ with a self-signed certificate made on this machine. Returns the .zxp path."""
    import secrets
    exe = signer()
    cert, pw_file = CACHE / "motiondna_selfsigned.p12", CACHE / "motiondna_selfsigned.txt"
    if not cert.exists():
        pw_file.write_text(secrets.token_urlsafe(18), encoding="utf-8")
        r = run([str(exe), "-selfSignedCert", "US", "NA", "Motion DNA", "Motion DNA panel",
                 pw_file.read_text(encoding="utf-8").strip(), str(cert), "-validityDays", "3650"])
        if not cert.exists():
            raise RuntimeError("could not create the certificate: " + (r.stdout + r.stderr).strip())
    stage = CACHE / "zxp" / CEP_ID
    if stage.exists():
        shutil.rmtree(stage)
    shutil.copytree(ROOT / "panel", stage, ignore=shutil.ignore_patterns(".debug", ".DS_Store", "__MACOSX"))
    (stage / ".root").write_text(str(ROOT).replace("\\", "/"), encoding="utf-8")   # the panel reads the library from this clone
    zxp = CACHE / "MotionDNA.zxp"
    zxp.unlink(missing_ok=True)
    r = run([str(exe), "-sign", str(stage), str(zxp), str(cert), pw_file.read_text(encoding="utf-8").strip()])
    v = run([str(exe), "-verify", str(zxp)])
    if not zxp.exists() or v.returncode != 0:
        raise RuntimeError("signing failed: " + (r.stdout + r.stderr + v.stdout + v.stderr).strip())
    return zxp


def cep(remove=False, dev=False):
    """Installs the CEP panel (Window > Extensions > Motion DNA) in the user's CEP extensions folder.
    Default: a signed copy (self-signed .zxp made on this machine, unpacked there), which After Effects loads without
    developer mode; --update signs it again. --dev: a link to panel/ instead (edits show with F5), which needs Adobe's
    developer mode: setup asks, and only the person at the terminal can say yes (never Claude or a script)."""
    target = cep_dir() / CEP_ID
    if remove:
        try:
            remove_ext(target); print(OK + f"removed {target}")
        except OSError as e:
            print(WARN + f"cannot remove {target}: {e}")
        return True
    print("3b. CEP panel (Window > Extensions > Motion DNA)" + (" · developer link" if dev else " · signed"))
    (ROOT / "panel/.root").write_text(str(ROOT).replace("\\", "/"), encoding="utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not dev:
        try:
            zxp = sign_panel()
        except Exception as e:   # no network, blocked download...: fall back to the developer link
            print(WARN + f"could not sign the panel ({e}); installing the developer link instead")
            if MAC and ("Bad CPU" in str(e) or getattr(e, "errno", None) == 86):   # ZXPSignCmd is Intel-only
                print("      Apple Silicon: install Rosetta (softwareupdate --install-rosetta), then run setup again for the signed panel")
            return cep(dev=True)
        import zipfile
        fresh, old = target.with_name(target.name + ".new"), target.with_name(target.name + ".old")
        try:   # extract next to it, then swap: a failure never leaves After Effects without a panel
            for d in (fresh, old):
                remove_ext(d)
            with zipfile.ZipFile(zxp) as z:
                z.extractall(fresh)
            if target.exists() or target.is_symlink():
                if target.is_symlink() or is_junction(target):
                    remove_ext(target)
                else:
                    target.rename(old)
            fresh.rename(target)
            remove_ext(old)
        except OSError as e:
            if old.exists() and not target.exists():
                old.rename(target)
            print(WARN + f"could not replace the panel in {target} ({e}): close After Effects and run setup again")
            return False
        print(OK + f"signed panel installed in {target} (no developer mode needed; restart After Effects)")
        return True
    linked = False
    if target.exists() or target.is_symlink():
        try:
            linked = (target.is_symlink() or is_junction(target)) and target.resolve() == (ROOT / "panel").resolve()
        except OSError:
            linked = False
        if not linked:
            remove_ext(target)
    if not linked:
        r = run(["ln", "-s", str(ROOT / "panel"), str(target)]) if MAC else run(["cmd", "/c", "mklink", "/J", str(target), str(ROOT / "panel")])
        if r.returncode != 0:
            print(WARN + f"could not link {target}: {(r.stdout + r.stderr).strip()}"); return False
    print(OK + f"linked {target} -> {ROOT / 'panel'}")
    if not cep_debug_versions():
        cmd = ["defaults", "write", "com.adobe.CSXS.12", "PlayerDebugMode", "1"] if MAC else \
              ["reg", "add", r"HKCU\Software\Adobe\CSXS.12", "/v", "PlayerDebugMode", "/t", "REG_SZ", "/d", "1", "/f"]
        print(WARN + "the developer link needs Adobe's developer mode (it lets After Effects load unsigned panels).")
        ans = ""
        if sys.stdin.isatty():   # only a person at the terminal can say yes; Claude and scripts never set it
            ans = input("        Turn it on now for this user? [y/N] ").strip().lower()
        if ans in ("y", "yes", "s", "si", "sí"):
            r = run(cmd)
            print((OK + "developer mode on (restart After Effects)") if r.returncode == 0 else (WARN + (r.stdout + r.stderr).strip()))
        else:
            print("        Left off. To turn it on yourself: " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    return True


def font_files():
    return [f for f in (ROOT / "assets/fonts").iterdir() if f.suffix.lower() in (".ttf", ".otf")]


def fonts(remove=False):
    print(("Remove fonts" if remove else "3. Fonts (assets/fonts, OFL)"))
    files = font_files()
    if not remove:
        pointers = [f for f in files if f.read_bytes()[:40].startswith(b"version https://git-lfs")]
        if pointers:
            print(WARN + f"{len(pointers)} font file(s) are Git LFS pointers, not fonts: install Git LFS "
                  "(https://git-lfs.com), then run  git lfs install && git lfs pull  and this setup again")
            files = [f for f in files if f not in pointers]
            if not files:
                return False
    if MAC:
        dst = pathlib.Path.home() / "Library/Fonts"
        dst.mkdir(parents=True, exist_ok=True)
        for f in files:
            if remove:
                (dst / f.name).unlink(missing_ok=True)
            else:
                shutil.copy2(f, dst / f.name)   # overwrite: an update brings the new font files
        print(OK + f"{len(files)} fonts {'removed from' if remove else 'in'} {dst}")
        return True
    import ctypes
    import winreg   # per-user install: no admin needed
    dst = pathlib.Path(os.environ["LOCALAPPDATA"]) / "Microsoft/Windows/Fonts"
    dst.mkdir(parents=True, exist_ok=True)
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts")
    existing = {}   # registry value name -> file, so one font file is never registered twice under two names
    i = 0
    while True:
        try:
            n, v, _ = winreg.EnumValue(key, i); existing[n] = str(v); i += 1
        except OSError:
            break
    gdi = ctypes.windll.gdi32
    loaded = 0
    for f in files:
        target = dst / f.name
        ours = f.stem.replace("[wght]", "") + " (TrueType)"
        names = [n for n, v in existing.items() if pathlib.Path(v).name.lower() == f.name.lower()]
        if remove:
            for n in names or [ours]:
                try:
                    winreg.DeleteValue(key, n)
                except OSError:
                    pass
            gdi.RemoveFontResourceW(str(target))
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass   # in use: Windows removes it after a restart
            continue
        try:
            shutil.copy2(f, target)
        except OSError:
            pass   # the font is in use (AE open): the registered copy stays until AE closes
        # Duplicate registrations of the same file (e.g. "Inter Tight" by hand + "InterTight" by an older setup.py) made
        # Windows skip the font at the next logon, and After Effects fell back to Times. Keep exactly one value per file.
        keep = names[0] if names else ours
        for n in names[1:]:
            try:
                winreg.DeleteValue(key, n)
            except OSError:
                pass
        winreg.SetValueEx(key, keep, 0, winreg.REG_SZ, str(target))
        loaded += 1 if gdi.AddFontResourceW(str(target)) > 0 else 0   # usable now, without logging off
    winreg.CloseKey(key)
    if not remove:
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 0x0002, 2000, None)   # WM_FONTCHANGE to every app
    print((OK if remove or loaded == len(files) else WARN) +
          (f"{len(files)} fonts removed" if remove else f"{loaded}/{len(files)} fonts installed and loaded for this user (restart After Effects to see them)"))
    # Some After Effects installs only read C:\Windows\Fonts and draw per-user fonts as Times (see LEARNINGS)
    system = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    missing = [f.name for f in files if not (system / f.name).exists()]
    if not remove and missing:
        print(WARN + "If After Effects draws these fonts as Times, install them for all users: right-click each file in "
              f"{ROOT / 'assets/fonts'} > Install for all users (needs admin), then restart After Effects.")
    return remove or loaded == len(files)


def assets():
    print("4. Local asset packs (Animation Composer, licensed: indexed on this machine only)")
    packs = pathlib.Path.home() / "Library/Application Support/MisterHorse/ProductManager/AssetPacks" if MAC else \
        pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "MisterHorse/ProductManager/AssetPacks"
    packs = pathlib.Path(os.environ.get("SS_ASSET_PACKS", packs))
    if not packs.exists():
        print("      none found (optional: the Assets tab stays empty)")
        return True
    r1 = run([sys.executable, str(ROOT / "tools/index_assets.py")])
    r2 = run([sys.executable, str(ROOT / "tools/asset_previews.py")])
    print(OK + (r1.stdout.strip().splitlines() or ["indexed"])[-1][:160])
    print(OK + (r2.stdout.strip().splitlines() or ["previews"])[-1][:160])
    return r1.returncode == 0


def checks():
    print("5. Library and tools")
    good = True
    for rel, what in [("library/library.json", "presets"), ("library/tags.json", "tags"), ("library/packs.json", "styles"),
                      ("library/techniques.json", "techniques"), ("library/preview_curves.json", "panel previews"),
                      ("library/thumbs_sm", "panel thumbnails"), ("library/INDEX.txt", "LLM index"), (".mcp.json", "MCP server for Claude Code")]:
        ok = (ROOT / rel).exists()
        good &= ok
        print((OK if ok else WARN) + f"{what}: {rel}")
    for tool, why in [("ffmpeg", "previews, GIFs, renders"), ("git", "updates (python tools/setup.py --update)")]:
        ok = shutil.which(tool) is not None
        print((OK if ok else WARN) + f"{tool} ({why})" + ("" if ok else " not found: install it for the full pipeline"))
    here = str(ROOT).replace("\\", "/").lower()
    live = [f for d in scripts_dirs() for f in (d / LOADER, d / "Startup" / LOADER) if f.exists()]
    wrong = [f for f in live if (loader_root(f) or "").replace("\\", "/").lower() != here]
    print((OK if live and not wrong else WARN) + f"File > Scripts and Startup loaders pointing to this clone: {len(live) - len(wrong)}/{len(live)}")
    legacy = [d / LOADER for d, _ in panel_dirs() if (d / LOADER).exists()]
    if legacy:
        print(WARN + "an old Window > Motion DNA.jsx is still there (needs admin to remove): " + ", ".join(map(str, legacy)))
    good &= ae_versions_report()
    print(OK + f"version {head()}")
    return good and not wrong


def sound():
    """The sound kit (tools/sound_kit.py) renders Tone.js in a browser through Playwright: the package is small, and the
    browser is the installed Chrome or Edge, so nothing big is downloaded."""
    print("Sound kit (add_sound: sound effects made in code)")
    try:
        import playwright  # noqa: F401
    except ImportError:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--quiet", "playwright"], capture_output=True, text=True)
        if r.returncode:
            print(WARN + "could not install Playwright (" + (r.stderr.strip().splitlines() or ["pip failed"])[-1] + "): run  " + sys.executable + " -m pip install playwright")
            return False
    browsers = [shutil.which(b) for b in ("chrome", "google-chrome", "msedge")] + [p for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app", "/Applications/Microsoft Edge.app") if os.path.exists(p)]
    if not any(browsers):
        print(WARN + "no Chrome or Edge found: install Chrome, or run  " + sys.executable + " -m playwright install chromium")
        return False
    print(OK + "Playwright and a browser for the sound kit")
    return True


def claude_cli():
    """Claude Code's command: on PATH, else the native installer's ~/.local/bin (often not on PATH on Windows), else the
    newest copy the desktop app keeps (AppData/Local/Claude-Data/claude_*/claude-code/<ver>/<hash>, or the Store
    build's Packages folder). The panel's Agent looks in the same places (panel/js/agent.js findClaude)."""
    found = shutil.which("claude")
    if found:
        return found
    exe = "claude.exe" if os.name == "nt" else "claude"
    native = pathlib.Path.home() / ".local" / "bin" / exe
    if native.exists():
        return str(native)
    local = pathlib.Path(os.environ.get("LOCALAPPDATA", pathlib.Path.home() / "AppData" / "Local"))
    roaming = pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home() / "AppData" / "Roaming"))
    bases = [roaming / "Claude" / "claude-code", pathlib.Path.home() / "Library" / "Application Support" / "Claude" / "claude-code"]
    bases += [d / "claude-code" for d in (local / "Claude-Data").glob("claude_*")]
    bases += [d / "LocalCache" / "Roaming" / "Claude" / "claude-code" for d in (local / "Packages").glob("Claude_*")]
    ver = lambda s: tuple(int(x) if x.isdigit() else 0 for x in s.split("."))
    cands = [(ver(v.name), e) for b in bases if b.is_dir() for v in b.iterdir() if v.is_dir() for e in v.glob("*/" + exe)]
    return str(max(cands)[1]) if cands else None


def mcp_user(remove=False):
    print("MCP server for Claude Code in every folder")
    if not claude_cli():
        print(WARN + "Claude Code CLI not found; inside this repo .mcp.json already registers motion-dna")
        return not remove
    run([claude_cli(), "mcp", "remove", "motion-dna", "-s", "user"])   # re-register so the path is this clone's
    if remove:
        print(OK + "removed motion-dna (user scope)"); return True
    r = run([claude_cli(), "mcp", "add", "-s", "user", "motion-dna", "--", sys.executable, str(ROOT / "tools/mcp/ss_motion_mcp.py")])
    print((OK if r.returncode == 0 else WARN) + (r.stdout.strip() or r.stderr.strip() or "registered"))
    return r.returncode == 0


def mcp_local(remove=False):
    """.mcp.json starts the server with `python`, which macOS does not have and Windows may resolve to the Store stub:
    register it for this folder (local scope, which wins over .mcp.json) with this Python's absolute path."""
    py_file = ROOT / "panel/.python"   # the panel's Agent starts the MCP server with the same Python (git-ignored)
    if remove:
        py_file.unlink(missing_ok=True)
    else:
        py_file.write_text(sys.executable.replace("\\", "/"), encoding="utf-8")
    if not claude_cli():
        print(WARN + "Claude Code CLI not found: in Claude Code, run  claude mcp add -s local motion-dna -- "
              f"{sys.executable} tools/mcp/ss_motion_mcp.py  in this folder")
        return not remove
    run([claude_cli(), "mcp", "remove", "motion-dna", "-s", "local"], cwd=ROOT)
    if remove:
        return True
    r = run([claude_cli(), "mcp", "add", "-s", "local", "motion-dna", "--", sys.executable, str(ROOT / "tools/mcp/ss_motion_mcp.py")], cwd=ROOT)
    print((OK if r.returncode == 0 else WARN) + f"MCP server for Claude Code in this folder, with {sys.executable}")
    return r.returncode == 0


SKILLS = ["motion-dna", "video-templates", "motion-deck"]   # the repo's Claude skills (.claude/skills/<name>)


def skills_dir():
    return pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or pathlib.Path.home() / ".claude") / "skills"


def is_link(p):
    return p.is_symlink() or is_junction(p)


def skills(remove=False):
    """Installs the repo's Claude skills for the user (~/.claude/skills/<name>), so Claude knows Motion DNA in any
    folder, not only inside this clone. Each one is a link to the clone (a junction on Windows, which needs no admin),
    so an update brings the new skill with it. A real folder of the user's own with the same name is never touched.
    The skill may run outside the repo, so REPO_ROOT.txt next to its SKILL.md names this clone (git-ignored)."""
    print("Claude skills for every folder (" + ", ".join(SKILLS) + ")")
    base = skills_dir(); ok = True
    for name in SKILLS:
        src, dst = ROOT / ".claude" / "skills" / name, base / name
        if is_link(dst):   # ours from this or another clone, or a stale link: only links that point to a Motion DNA clone are ours
            try:
                target = pathlib.Path(os.path.realpath(dst))
                ours = (target.parent.parent.parent / "tools" / "setup.py").exists() or not target.exists()
            except OSError:
                ours = True
            if ours:
                remove_ext(dst)
        if remove:
            (src / "REPO_ROOT.txt").unlink(missing_ok=True)
            print(OK + f"removed {dst}" if not dst.exists() else WARN + f"{dst} is not a link to Motion DNA: left as is")
            continue
        if not src.exists():
            continue
        (src / "REPO_ROOT.txt").write_text(str(ROOT).replace("\\", "/") + "\n", encoding="utf-8")
        if dst.exists():
            print(WARN + f"{dst} is a folder of your own: left as is (rename it to get Motion DNA's {name} skill)"); ok = False
            continue
        base.mkdir(parents=True, exist_ok=True)
        if MAC:
            os.symlink(src, dst, target_is_directory=True); r_ok = True
        else:
            r_ok = run(["cmd", "/c", "mklink", "/J", str(dst), str(src)]).returncode == 0
        print((OK if r_ok else WARN) + (f"{name} -> {dst}" if r_ok else f"could not link {dst}"))
        ok = ok and r_ok
    return ok


def ae_watchdog(remove=False):
    """Windows only, opt-in (--ae-watchdog): starts tools/ae_dialogs.ps1 -Watch at sign-in, so After Effects' safe
    dialogs (Crash Repair, an old auto-save recovery, script alerts) are closed and a frozen AE is flagged even when
    AE is opened without Claude. A .cmd in the user's Startup folder; --uninstall removes it."""
    if MAC:
        return True
    startup = pathlib.Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    f = startup / "Motion DNA AE watchdog.cmd"
    if remove:
        if f.exists():
            f.unlink(); print(OK + f"removed {f}")
        return True
    print("3c. After Effects watchdog at sign-in")
    script = str(ROOT / "tools/ae_dialogs.ps1")
    f.write_text("@echo off\r\nrem Motion DNA (tools/setup.py --ae-watchdog): closes After Effects' safe dialogs, flags a frozen AE.\r\n"
                 f'start "" /min powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{script}" -Watch\r\n',
                 encoding="utf-8", newline="")
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", script, "-Watch"],
                     creationflags=0x08000000 | 0x00000200)   # start it now too (one copy per user)
    print(OK + f"watchdog starts at sign-in ({f}) and is running now; log: bridge/ae_watchdog.log")
    return True


def uninstall():
    print(f"Motion DNA uninstall · {ROOT}\n")
    for d in [x for x, _ in panel_dirs()] + scripts_dirs() + [x / "Startup" for x in scripts_dirs()]:
        for name in OLD_LOADERS + [LOADER]:
            f = d / name
            if f.exists() and ("SS_ROOT" in f.read_text(encoding="utf-8", errors="replace")):
                try:
                    f.unlink(); print(OK + f"removed {f}")
                except OSError:
                    print(WARN + f"cannot remove {f} (needs admin)")
    mcp_user(remove=True)
    mcp_local(remove=True)
    try:
        skills(remove=True)
    except Exception as e:
        print(WARN + f"Claude skill links not removed ({e})")
    fonts(remove=True)
    cep(remove=True)
    ae_watchdog(remove=True)
    print("\nThe repo folder itself is untouched; delete it by hand if you want. Restart After Effects.")


def guide():
    """The library guide (library/guide.html): every move, curve, style, technique and kit piece with its preview."""
    r = run([sys.executable, str(ROOT / "tools/build_library_guide.py")])
    page = ROOT / "library" / "guide.html"
    if r.returncode == 0 and page.exists():
        print(OK + f"library guide: {page} (open it in a browser)")
    else:
        print(WARN + "library guide not built: python tools/build_library_guide.py")


def main():
    for s in (sys.stdout, sys.stderr):   # a Windows console (cp1252) must not crash on a tool's output
        try: s.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    if "--uninstall" in sys.argv:
        return uninstall()
    upd = "--update" in sys.argv
    print(f"Motion DNA {'update' if upd else 'setup'} · repo {ROOT} · {'macOS' if MAC else 'Windows'}\n")
    results = []
    if upd:
        ok = update()
        if not ok:
            print("\nUpdate stopped: nothing was changed.")
            print("Easiest fix: open Claude Code in this folder and say:")
            print('  "Update Motion DNA from the repo. Keep my local changes (stash them, don\'t delete them), then tell me the version."')
            sys.exit(1)
        results.append(ok)
    results += [clean_old(), panel(), fonts(), cep(dev="--dev" in sys.argv), assets(), checks(), mcp_local()]
    if "--mcp-user" in sys.argv:
        results.append(mcp_user())
    if "--ae-watchdog" in sys.argv:
        results.append(ae_watchdog())
    try:   # last, and never in the way: the panel and After Effects are already installed; a problem here is only a note
        skills()
    except Exception as e:
        print(WARN + f"Claude skills not linked ({e}); the panel and After Effects are not affected")
    try:   # same: optional, and never in the way
        sound()
    except Exception as e:
        print(WARN + f"sound kit not checked ({e}); everything else is installed")
    try:   # the downloadable library: built from this clone's data, so it always matches the version installed
        guide()
    except Exception as e:
        print(WARN + f"library guide not built ({e}); everything else is installed")
    print("\nLast steps in After Effects (only you can do these):")
    print("  - Restart After Effects, then open Window > Extensions > Motion DNA and dock it: it comes back every time")
    print("    After Effects starts (File > Scripts > Motion DNA opens it too).")
    pref = "Settings" if MAC else "Edit > Preferences"
    print(f"  - {pref} > Scripting & Expressions > tick 'Allow Scripts to Write Files and Access Network' (once in")
    print("    every After Effects version: a new version, like 2027, starts with it off).")
    print("  - After Effects 2027 opens on a Home screen that blocks scripts: open or create a project before asking Claude.")
    print("  - Claude: in the panel, Project > Connect > Connect Claude (one sign-in). The MCP dot in its header turns green.")
    print("  - Or skip the panel: Claude Code knows Motion DNA in any folder now (the motion-dna skill). Ask it for a")
    print("    video in your own words; to let it drive After Effects from any folder, run setup again with --mcp-user.")
    print("\nDone." if all(results) else "\nDone, with warnings above.")


if __name__ == "__main__":
    main()
