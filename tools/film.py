"""Film as data: one JSON per film, compiled per format and region into a build plan that tools/ss_film.jsx turns into
native, editable After Effects layers (our kit pieces, presets and transitions). A review note becomes a data edit and
a rebuild; only the elements whose resolved data changed are rebuilt, the rest of the comp (and anything a designer
added by hand) stays.

The film (schema: library/films/film.schema.json, example: library/films/example_launch.json):
  name, fps, duration, formats ["16:9", "9:16", "1:1", "4:5" or "WxH"], regions ["us", "eu"], brand (a brand slug),
  palette {role: brand colour name or #hex}, fonts {role: brand font role or PostScript name}, safe {format: [t, r, b, l]},
  timeline {words: [{w, s, e}] | "vo_words.json", music: "track.wav" | {bpm, offset} | {beats, bars}, cuts: [...],
            phrases: [...], keys {name: time}},
  copy {"*": {key: text}, "<region>": {key: text, legal: "..."}},
  markers [[time, "LABEL"]], elements [{id, type, in, out, ...}] built in order, back to front.

Values:
  time      12.3 | "@key" | "@word" | "@word#2" (2nd time it is said) | "@word.end" | "@bar3" | "@beat12" | "@cut4" |
            "@phrase2" | "@phrase2.end" | "@<element id>.in" / ".out" | "@end"; each may end in +0.2 / -0.1 (s) or +3f / -2f
  position  [x, y] as fractions of the content zone (the safe area of the format: platform UI kept clear), or per axis
            "0.5w" / "0.5h" (of the frame), "40u" (px x u, u = min(W, H) / 1080), "12px"; a list sums its parts:
            [["0.5", "-40u"], 0.8]
  size      a number = px x u (so 1080-based sizes keep their weight in every format), or "0.1w", "0.1h", "64px"
  colour    a palette role ("accent"), a brand colour name ("spark") or "#hex"
  font      a role (title, text, accent, ui, display) from the brand or the film's fonts, or a PostScript name
  text      literal, "$key" (copy for the region, falling back to "*"), "$legal", or "Only ${price} today"
Per element: "formats": {"9:16": {...override...}}, "only": ["16:9"], "skip": true, "notes": ["review note kept with the
data"]. Element types: bg, text, element (a kit element: add_element kinds), shape, transition, look, media (a file, or a
PLACEHOLDER precomp when it is missing), captions, audio.

Usage:
  python tools/film.py check <film.json>                          # lint every format x region (exit 1 on errors)
  python tools/film.py plan <film.json> --format 9:16 [--region eu]   # the resolved build plan (JSON)
  python tools/film.py times <film.json>                          # every timing key the film can use
"""
import argparse
import copy as _copy
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIB = ROOT / "library"

FORMATS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350)}
# content zone = title-safe insets [top, right, bottom, left] as fractions of the frame, the same numbers as
# tools/ss_resize.jsx: 9:16 keeps clear of the Reels / TikTok / Shorts interface (account bar on top, caption and
# buttons at the bottom); the rest keep the classic 10 % title safe.


def _safe_from_resize():
    """The title-safe insets [top, right, bottom, left] of tools/ss_resize.jsx: one table for resizes and films."""
    m = re.search(r"var SAFE = (\{[^\n]*\});", (ROOT / "tools/ss_resize.jsx").read_text(encoding="utf-8"))
    d = json.loads(m.group(1))
    d["*"] = d.pop("default")
    return d


SAFE = _safe_from_resize()
TYPES = ("bg", "text", "element", "shape", "transition", "look", "media", "captions", "audio")
MIN_TEXT_PX = 32          # tools/check_layout.jsx rule 3
DEFAULT_PALETTE = {"bg": "#0A211F", "ink": "#F7F9F2", "accent": "#D8FF85", "alt": "#174A46"}   # Motion DNA tokens
DEFAULT_FONTS = {"title": "InterTight-Bold", "text": "InterTight-Regular", "ui": "InterTight-SemiBold",
                 "accent": "InstrumentSerif-Italic", "display": "InstrumentSerif-Regular"}
FONT_ROLES = set(DEFAULT_FONTS)
COMMON = {"id", "type", "in", "out", "formats", "only", "skip", "notes", "preset", "preset_phase", "exit"}


class FilmError(Exception):
    pass


# ---------------------------------------------------------------- library lookups (no After Effects needed)
def _json(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def kit_names():
    items = _json(LIB / "kit.json")["items"]
    out = {}
    for i in items:
        out.setdefault(i["kind"], set()).add(i["name"])
    out["transition"] = {t["name"] for t in _json(LIB / "transitions.json")["transitions"]}
    out["transition_type"] = {"wipe", "bars", "blinds", "split", "interleave", "stack", "iris", "diamond", "grid", "dots",
                              "fan", "liquid", "ink", "behavior"}
    return out


def preset_kinds():
    kinds = {p["name"]: p["kind"] for p in _json(LIB / "library.json")["presets"]}
    rec = _json(LIB / "recipes.json")
    for r in (rec.get("recipes", rec) if isinstance(rec, dict) else rec):
        kinds[r["id"]] = "recipe"
    return kinds


def brand_profile(slug):
    if not slug:
        return {}
    sys.path.insert(0, str(ROOT / "tools"))
    import brand as _brand  # noqa: E402
    try:
        return _brand.load(slug)
    except SystemExit as e:   # brand.load exits on a missing brand: here it is a lint error, not a shutdown
        raise FilmError(str(e))


# ---------------------------------------------------------------- loading and timelines
def load(path):
    p = pathlib.Path(path).resolve()
    spec = _json(p)
    spec["__base"] = str(p.parent)
    return spec


def _rel(spec, v):
    p = pathlib.Path(v)
    return p if p.is_absolute() else pathlib.Path(spec.get("__base", ".")) / p


def _words(spec, v):
    if isinstance(v, str):
        v = _json(_rel(spec, v))
    out = []
    for w in v or []:
        if isinstance(w, dict):
            out.append([float(w.get("s", w.get("start"))), float(w.get("e", w.get("end", w.get("s")))), str(w.get("w", w.get("word", "")))])
        else:
            out.append([float(w[0]), float(w[1]), str(w[2])])
    return out


def timeline(spec):
    """Every timing source of the film in seconds: words, beats, bars, cuts, phrases and named keys."""
    tl = spec.get("timeline") or {}
    if isinstance(tl, str):
        tl = _json(_rel(spec, tl))
    out = {"words": _words(spec, tl.get("words")), "beats": [], "bars": [], "cuts": [], "phrases": [], "keys": dict(tl.get("keys") or {}), "bpm": None}
    m = tl.get("music")
    if isinstance(m, str):   # a track: measured by tools/audio_markers.py (ffmpeg + numpy)
        sys.path.insert(0, str(ROOT / "tools"))
        import audio_markers as am  # noqa: E402
        y = am.load(_rel(spec, m))
        out["bpm"], out["beats"] = am.beats(y)
        _, out["bars"] = am.bars(y)
        out["cuts"] = am.cuts(y, float(spec.get("fps", 30)))
    elif isinstance(m, dict):
        if m.get("bpm") and not m.get("beats"):   # a grid from the tempo: no audio needed
            bpm, off, per = float(m["bpm"]), float(m.get("offset", 0)), int(m.get("beats_per_bar", 4))
            dur = float(spec.get("duration", 30))
            n = int((dur - off) * bpm / 60) + 1
            out["beats"] = [round(off + i * 60 / bpm, 4) for i in range(max(n, 0))]
            out["bars"] = out["beats"][::per]
            out["bpm"] = bpm
        else:
            out["beats"] = [float(x) for x in m.get("beats", [])]
            out["bars"] = [float(x) for x in m.get("bars", [])] or out["beats"][::int(m.get("beats_per_bar", 4))]
            out["bpm"] = m.get("bpm")
    for k in ("cuts", "phrases"):
        if tl.get(k) is not None:
            out[k] = tl[k] if not isinstance(tl[k], str) else _json(_rel(spec, tl[k]))
    out["cuts"] = [float(c[0] if isinstance(c, (list, tuple)) else c) for c in out["cuts"]]
    out["phrases"] = [[float(p[0]), float(p[1])] for p in out["phrases"]]
    return out


def _norm(w):
    return re.sub(r"[^\w'-]", "", str(w)).lower()


# ---------------------------------------------------------------- resolution
class Ctx:
    def __init__(self, spec, fmt, region, tl, brand):
        self.spec, self.fmt, self.region, self.tl, self.brand = spec, fmt, region, tl, brand
        if fmt in FORMATS:
            self.W, self.H = FORMATS[fmt]
        else:
            m = re.match(r"^(\d+)x(\d+)$", str(fmt))
            if not m:
                raise FilmError(f"unknown format {fmt!r}: use 16:9, 9:16, 1:1, 4:5 or WxH")
            self.W, self.H = int(m.group(1)), int(m.group(2))
        self.u = min(self.W, self.H) / 1080.0
        ins = (spec.get("safe") or {}).get(fmt) or (spec.get("safe") or {}).get("*") or SAFE.get(fmt) or SAFE["*"]
        self.zone = [ins[3] * self.W, ins[0] * self.H, self.W - ins[1] * self.W, self.H - ins[2] * self.H]   # x0, y0, x1, y1
        self.fps = float(spec.get("fps", 30))
        self.dur = float(spec.get("duration", 10))
        self.issues = []          # [level, element id, message]
        self.el_times = {}        # id -> [in, out] (resolved so far)
        ident = (brand.get("identity") or {}) if brand else {}
        self.colors = {k.lower(): v for k, v in (ident.get("colors") or {}).items()}
        self.bfonts = dict(ident.get("fonts") or {})
        self.palette = dict(DEFAULT_PALETTE)
        if self.colors:   # a brand's own colours by order: first = dark base, then accent, then light
            vals = [v for v in (ident.get("colors") or {}).values() if str(v).startswith("#")]
            for role, i in (("bg", 0), ("accent", 1), ("ink", 2), ("alt", 3)):
                if len(vals) > i:
                    self.palette[role] = vals[i]
        for role, v in (spec.get("palette") or {}).items():
            self.palette[role] = v
        self.fonts = dict(DEFAULT_FONTS)
        for role in ("title", "text", "ui", "accent"):
            if self.bfonts.get(role):
                self.fonts[role] = self.bfonts[role]
        for role, v in (spec.get("fonts") or {}).items():
            self.fonts[role] = v

    def warn(self, eid, msg):
        self.issues.append(["warning", eid, msg])

    def error(self, eid, msg):
        self.issues.append(["error", eid, msg])

    # ---- time
    def word(self, w, n, end=False):
        k = 0
        for s, e, txt in self.tl["words"]:
            if _norm(txt) == _norm(w):
                k += 1
                if k == n:
                    return e if end else s
        raise FilmError(f"no word '{w}'" + (f" (#{n})" if n > 1 else "") + " in the timeline words")

    def T(self, v, eid=None, _seen=()):
        if v is None or isinstance(v, (int, float)):
            return None if v is None else float(v)
        s = str(v).strip()
        mq = re.match(r"""^@(["'])(.+)\1(?:\s*([+-])\s*([\d.]+)\s*(f|s)?)?$""", s)
        if mq:   # @"end", @'covid-19': a spoken word, taken literally
            off = float(mq.group(4)) / (self.fps if mq.group(5) == "f" else 1.0) * (1 if mq.group(3) == "+" else -1) if mq.group(3) else 0.0
            return round(self.word(mq.group(2), 1) + off, 4)
        if s.startswith("@") and (s[1:] in self.tl["keys"] or any(_norm(w[2]) == _norm(s[1:]) for w in self.tl["words"])):
            m = re.match(r"^@(.+)$", s)   # a whole key or word wins over an offset reading (@covid-19 is the word)
        else:
            m = re.match(r"^@(.+?)(?:\s*([+-])\s*([\d.]+)\s*(f|s)?)?$", s)
        if not m:
            try:
                return float(s)
            except ValueError:
                raise FilmError(f"bad time {v!r}")
        name, off = m.group(1), 0.0
        if m.lastindex and m.lastindex >= 2 and m.group(2):
            off = float(m.group(3)) / (self.fps if m.group(4) == "f" else 1.0) * (1 if m.group(2) == "+" else -1)
        tl = self.tl
        lists = {"bar": tl["bars"], "beat": tl["beats"], "cut": tl["cuts"]}
        mm = re.match(r"^(bar|beat|cut)(\d+)$", name)
        if name == "end":
            base = self.dur
        elif name in tl["keys"]:
            if name in _seen:
                raise FilmError(f"timeline key {name!r} refers back to itself ({' -> '.join(_seen + (name,))})")
            base = self.T(tl["keys"][name], eid, _seen + (name,))
        elif mm:
            arr, i = lists[mm.group(1)], int(mm.group(2))
            if not 1 <= i <= len(arr):
                raise FilmError(f"{name}: the timeline has {len(arr)} {mm.group(1)}s (counted from 1)")
            base = arr[i - 1]
        elif re.match(r"^phrase(\d+)(\.end)?$", name):
            mp = re.match(r"^phrase(\d+)(\.end)?$", name)
            i, arr = int(mp.group(1)), tl["phrases"]
            if not 1 <= i <= len(arr):
                raise FilmError(f"{name}: the timeline has {len(arr)} phrases (counted from 1)")
            base = arr[i - 1][1 if mp.group(2) else 0]
        elif re.match(r"^[\w-]+\.(in|out)$", name):
            ref, side = name.rsplit(".", 1)
            if ref not in self.el_times:
                ids = {str(e.get("id")) for e in (self.spec.get("elements") or []) if isinstance(e, dict)}
                raise FilmError(f"@{name}: element {ref!r} " + ("is not built before this one in " + self.fmt + " (listed later, skipped or left out by only)"
                                                              if ref in ids else "does not exist"))
            base = self.el_times[ref][0 if side == "in" else 1]
        else:
            mw = re.match(r"^(.+?)(?:#(\d+))?(\.end)?$", name)
            base = self.word(mw.group(1), int(mw.group(2) or 1), bool(mw.group(3)))
        return round(base + off, 4)

    def times(self, v, t0, t1):
        """A list of times, or "@bars" / "@beats" / "@cuts" / "@words" / "@phrases" inside the element's life."""
        if isinstance(v, str) and v.lstrip("@") in ("bars", "beats", "cuts", "words", "phrases"):
            k = v.lstrip("@")
            src = [w[0] for w in self.tl["words"]] if k == "words" else [p[0] for p in self.tl["phrases"]] if k == "phrases" else self.tl[k]
            return [t for t in src if t0 - 1e-6 <= t < t1 - 1e-6]
        return [self.T(x) for x in (v or [])]

    # ---- space
    def L(self, v, axis, pos=True):
        """One coordinate (pos) or a length. Positions: a bare number = fraction of the content zone."""
        if isinstance(v, list):   # a sum: the first part as given, the rest as lengths (bare numbers = px x u)
            parts = [self.L(v[0], axis, pos)] + [self.L(x, axis, False) for x in v[1:]]
            return sum(parts)
        if isinstance(v, (int, float)):
            if pos:
                z0, z1 = (self.zone[0], self.zone[2]) if axis == 0 else (self.zone[1], self.zone[3])
                return z0 + (z1 - z0) * float(v)
            return float(v) * self.u
        s = str(v).strip()
        m = re.match(r"^([+-]?[\d.]+)\s*(w|h|u|px|z)?$", s)
        if not m:
            raise FilmError(f"bad position or size {v!r}")
        n, suf = float(m.group(1)), m.group(2)
        if suf == "w":
            return self.W * n
        if suf == "h":
            return self.H * n
        if suf == "px":
            return n
        if suf == "z" or (suf is None and pos):
            z0, z1 = (self.zone[0], self.zone[2]) if axis == 0 else (self.zone[1], self.zone[3])
            return (z0 + (z1 - z0) * n) if pos else (z1 - z0) * n
        return n * self.u

    def P(self, v):
        if v is None:
            return None
        if not isinstance(v, (list, tuple)) or len(v) != 2:
            raise FilmError(f"a position is [x, y], got {v!r}")
        return [round(self.L(v[0], 0), 2), round(self.L(v[1], 1), 2)]

    def S(self, v, axis=0):
        return None if v is None else round(self.L(v, axis, pos=False), 2)

    # ---- look
    def C(self, v, eid=None):
        if v is None:
            return None
        s = str(v)
        if s.startswith("#"):
            if not re.match(r"^#[0-9a-fA-F]{6}$", s):
                raise FilmError(f"bad colour {v!r}")
            if self.brand and s.upper() not in {str(x).upper() for x in self.colors.values()} and s.upper() not in {str(x).upper() for x in self.palette.values()}:
                self.warn(eid, f"colour {s} is not in the brand: use a palette role or a brand colour name, so a brand switch is a reload")
            return s.upper()
        if s in self.palette:
            return self.C(self.palette[s], eid) if not str(self.palette[s]).startswith("#") else str(self.palette[s]).upper()
        if s.lower() in self.colors:
            return str(self.colors[s.lower()]).upper()
        raise FilmError(f"unknown colour {v!r} (roles: {', '.join(self.palette)}; brand: {', '.join(self.colors) or 'none'})")

    def F(self, v):
        if v is None:
            return None
        if v in self.fonts:
            return self.fonts[v]
        if v in self.bfonts:
            return self.bfonts[v]
        if "-" in str(v):
            return str(v)
        raise FilmError(f"unknown font {v!r}: a role ({', '.join(sorted(self.fonts))}) or a PostScript name")

    # ---- copy
    def copy_for(self, key):
        cp = self.spec.get("copy") or {}
        for scope in (self.region, "*"):
            d = cp.get(scope) if scope else None
            if d is None:
                continue
            cur, ok = d, True
            for part in key.split("."):
                if isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
                    cur = cur[int(part)]
                elif isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    ok = False
                    break
            if ok:
                return cur
        raise FilmError(f"no copy '{key}' for region {self.region or '*'}")

    def X(self, v):
        if v is None:
            return None
        if isinstance(v, list):
            return [self.X(x) for x in v]
        s = str(v)
        if s == "$legal":
            return self.copy_for("legal")
        m = re.match(r"^\$([A-Za-z_][\w.]*)$", s)
        if m:   # copy is literal: a price of "$0" stays "$0"
            return self.copy_for(m.group(1))
        if re.search(r"\$[A-Za-z_]", re.sub(r"\$\{[^}]*\}", "", s)):
            raise FilmError(f"{s!r} looks like a copy key with more text around it: write ${{key}} inside a sentence, or $key alone")
        return re.sub(r"\$\{([A-Za-z_][\w.]*)\}", lambda mm: str(self.copy_for(mm.group(1))), s)


def spec_brand(cx):
    return str(cx.spec.get("brand") or "")


def _box(cx, size):
    """A media box: [w, h] (each a length, z units by its own axis) or one number for a square; default the content zone."""
    if size is None:
        return [round(cx.zone[2] - cx.zone[0], 2), round(cx.zone[3] - cx.zone[1], 2)]
    if not isinstance(size, list):
        size = [size, size]
    if len(size) != 2:
        raise FilmError(f"a media size is [w, h], got {size!r}")
    return [cx.S(size[0], 0), cx.S(size[1], 1)]


def _merge_format(el, fmt):
    """The element as built in one format: its "formats": {"9:16": {...}} block merged over it."""
    el = _copy.deepcopy(el)
    over = el.pop("formats", None) or {}
    if isinstance(over, dict) and isinstance(over.get(fmt), dict):
        el.update(over[fmt])
    return el


ELEMENT_ARGS = {"text", "sub", "items", "value", "start", "pressed", "point", "of", "times", "fields", "flash", "lead", "pairs",
                "italic", "end", "extend", "stroke", "hold", "style", "mode", "outline", "padding", "radius", "prefix", "suffix",
                "decimals", "width", "text_preset", "kind", "at", "size", "colors", "box", "logo", "slot", "click", "align", "anchor"}


def resolve_element(cx, el, names, pkinds):
    eid = el.get("id")
    t = el.get("type")
    r = {"id": eid, "type": t}
    t_in = cx.T(el.get("in", 0), eid)
    t_out = cx.T(el["out"], eid) if el.get("out") is not None else cx.dur
    if t_out <= t_in:
        raise FilmError(f"out ({t_out}) is not after in ({t_in})")
    if t_in < 0 or t_in >= cx.dur:
        raise FilmError(f"in {t_in} s is outside the film (0-{cx.dur} s)")
    r["in"], r["out"] = round(t_in, 4), round(min(t_out, cx.dur), 4)
    cx.el_times[eid] = [r["in"], r["out"]]
    if el.get("preset"):
        k = pkinds.get(el["preset"])
        if not k:
            raise FilmError(f"unknown preset {el['preset']!r} (list_presets)")
        r["preset"], r["preset_kind"], r["preset_phase"] = el["preset"], k, el.get("preset_phase", "in" if el.get("out") is None else "both")
    if t == "bg":
        cols = el.get("colors") or [el.get("color", "bg")]
        r["colors"] = [cx.C(c, eid) for c in cols]
    elif t == "text":
        txt = cx.X(el.get("text"))
        if txt is None or txt == "":
            raise FilmError("text needs text")
        r.update(text=str(txt), font=cx.F(el.get("font", "title")), size=cx.S(el.get("size", 72)), color=cx.C(el.get("color", "ink"), eid),
                 at=cx.P(el.get("at", [0.5, 0.5])), anchor=el.get("anchor", [0.5, 0.5]), align=el.get("align", "center"),
                 width=cx.S(el["width"]) if el.get("width") is not None else None, tracking=el.get("tracking", 0),
                 leading=cx.S(el["leading"]) if el.get("leading") else None, anim=el.get("anim", "Chars Rise"), exit=el.get("exit"))
        if r["anim"] not in (None, "none") and isinstance(r["anim"], str) and pkinds.get(r["anim"]) != "text":
            raise FilmError(f"anim {r['anim']!r} is not a text preset (Chars Rise, Words Fade Up, ...) - or give an animate_text dict")
        if isinstance(r["exit"], str) and pkinds.get(r["exit"]) != "text":
            raise FilmError(f"exit {r['exit']!r} is not a text preset (or true: the anim's own exit)")
        if r["size"] < MIN_TEXT_PX:
            cx.warn(eid, f"text is {r['size']:.0f} px in {cx.fmt}: below the {MIN_TEXT_PX} px floor (check_layout rule 3)")
        if r["width"] is None:   # a rough fit check: average glyph ~0.55 em
            longest = max((len(x) for x in r["text"].split("\n")), default=0)
            est = longest * r["size"] * 0.55
            zw = cx.zone[2] - cx.zone[0]
            if est > zw * 1.02:
                cx.warn(eid, f"one line of ~{est:.0f} px is wider than the {cx.fmt} content zone ({zw:.0f} px): set width (wraps) or size per format")
    elif t == "element":
        kind = el.get("kind")
        if kind not in names.get("element", set()):
            raise FilmError(f"unknown element kind {kind!r} ({', '.join(sorted(names.get('element', [])))})")
        if kind in ("glass_card", "social_box"):
            raise FilmError(f"{kind} is not a film element yet (glass_card: a look; social_box: resize_comp mode boxed)")
        o = {k: v for k, v in el.items() if k not in COMMON and k not in ("kind",)}
        unknown = [k for k in o if k not in ELEMENT_ARGS]
        if unknown:
            cx.warn(eid, f"ignored keys: {', '.join(unknown)}")
        r["kind"] = kind
        r["text"] = cx.X(el.get("text"))
        r["sub"] = cx.X(el.get("sub"))
        r["items"] = cx.X(el.get("items"))
        if kind == "kinetic" and isinstance(r["items"], str):
            r["items"] = [r["items"]]
        r["of"] = el.get("of")
        if kind in ("underline", "highlight", "logo_grid") and not el.get("of"):
            raise FilmError(f"{kind} needs of: the id of the element it marks")
        if el.get("of") and el["of"] not in cx.el_times:
            raise FilmError(f"of: {el['of']!r} is not an earlier element")
        opt = {}
        for k in ("value", "start", "pressed", "fields", "flash", "lead", "pairs", "italic", "end", "extend", "stroke", "hold", "style",
                  "mode", "outline", "radius", "prefix", "suffix", "decimals", "slot", "click"):
            if el.get(k) is not None:
                opt[k] = el[k]
        if el.get("padding") is not None:
            pd = el["padding"] if isinstance(el["padding"], list) else [el["padding"], el["padding"]]
            opt["padding"] = [cx.S(x, i % 2) for i, x in enumerate(pd)]
        if el.get("width") is not None:
            opt["width"] = cx.S(el["width"])
        if el.get("text_preset"):
            opt["textPreset"] = el["text_preset"]
        if el.get("point") is not None:
            r["point"] = cx.P(el["point"])
        elif kind == "callout":
            raise FilmError("callout needs point")
        if el.get("at") is not None:
            opt["position"] = cx.P(el["at"])
            if el.get("align", True) and kind not in ("sentence_cards", "swap_fields", "end_card", "underline", "highlight", "logo_grid"):
                r["place"] = {"at": opt["position"], "anchor": el.get("anchor", [0.5, 0.5])}   # the runtime moves the built box here
        if el.get("size") is not None:
            opt["size"] = cx.S(el["size"])
            if opt["size"] < MIN_TEXT_PX and kind not in ("ring", "progress"):
                cx.warn(eid, f"type is {opt['size']:.0f} px in {cx.fmt}: below the {MIN_TEXT_PX} px floor")
        cols = el.get("colors") or {}
        if isinstance(cols, list):
            cols = dict(zip(("box", "accent", "text"), cols))
        opt["colors"] = {k: cx.C(cols.get(k, d), eid) for k, d in (("box", "bg"), ("accent", "accent"), ("text", "ink"))}
        opt["fonts"] = {"title": [cx.fonts["title"]], "text": [cx.fonts["text"]], "display": [cx.fonts.get("accent") or cx.fonts["display"]]}
        if el.get("logo"):
            lp = _rel(cx.spec, el["logo"])
            if not lp.exists():
                raise FilmError(f"logo {el['logo']} not found (a mark JSON made by tools/logo_to_shape.py)")
            opt["logo"] = str(lp.as_posix())
        if kind == "end_card" and spec_brand(cx) != "motion-dna" and (not el.get("logo") or not r["text"]):
            raise FilmError("end_card needs logo (the brand's mark JSON, tools/logo_to_shape.py) and text: Motion DNA's own logo "
                            "closes only Motion DNA's videos. No logo yet? Use a media element with what = \"logo\" (a placeholder)")
        if el.get("times") is not None:
            r["times"] = cx.times(el["times"], r["in"], r["out"])
            if not r["times"] and kind in ("swap_fields", "sentence_cards"):
                cx.warn(eid, "times resolved to nothing in the element's life")
        if kind == "sentence_cards" and not r["items"]:
            r["items"] = str(r["text"] or "").split()
        r["opt"] = opt
    elif t == "shape":
        kind = el.get("kind")
        if kind not in names.get("shape", set()):
            raise FilmError(f"unknown shape {kind!r}")
        opt = {k: el[k] for k in ("style", "anim", "ease", "dur", "count", "loop", "spread", "angle", "mirror", "item", "hold") if el.get(k) is not None}
        opt["position"] = cx.P(el.get("at", [0.5, 0.5]))
        if el.get("size") is not None:
            opt["size"] = cx.S(el["size"])
        if el.get("stroke") is not None:
            opt["stroke"] = cx.S(el["stroke"])
        opt["colors"] = [cx.C(c, eid) for c in (el.get("colors") or ["accent", "ink"])]
        r.update(kind=kind, opt=opt)
    elif t == "transition":
        look, typ = el.get("look"), el.get("kind")
        if look and look not in names["transition"]:
            raise FilmError(f"unknown transition look {look!r} (solid_transition lists them)")
        if not look and typ not in names["transition_type"]:
            raise FilmError("a transition needs look (a named look) or kind (wipe, bars, iris, ...)")
        at = cx.T(el.get("at", el.get("in", 0)), eid)
        opt = {k: el[k] for k in ("dur", "duration", "ease_in", "ease_out", "count", "angle", "stagger", "order", "cols", "shape", "edge", "steps") if el.get(k) is not None}
        opt["colors"] = [cx.C(c, eid) for c in (el.get("colors") or ["bg", "accent", "ink"])]
        r.update(look=look, kind=typ, at=round(at, 4), opt=opt)
        r["in"], r["out"] = round(max(0.0, at - 1.0), 4), round(min(cx.dur, at + 1.0), 4)   # around the cut; the layers keep their own timing
        cx.el_times[eid] = [r["in"], r["out"]]
    elif t == "look":
        kind = el.get("kind")
        if kind not in names.get("look", set()) | names.get("background", set()):
            raise FilmError(f"unknown look {kind!r}")
        if kind in ("long_shadow", "glitch"):
            raise FilmError(f"{kind} works on one layer: give the text element a preset instead, or use add_look after the build")
        opt = {k: el[k] for k in ("amount", "ratio", "speed", "count", "dur") if el.get(k) is not None}
        if el.get("colors"):
            opt["colors"] = [cx.C(c, eid) for c in el["colors"]]
        r.update(kind=kind, background=kind in names.get("background", set()), opt=opt)
    elif t == "media":
        what = cx.X(el.get("what") or el.get("id"))
        src = el.get("src")
        path = _rel(cx.spec, src) if src else None
        r.update(what=str(what), at=cx.P(el.get("at", [0.5, 0.5])),
                 box=_box(cx, el.get("size")),
                 fit=el.get("fit", "cover"), src=str(path.as_posix()) if path and path.exists() else None,
                 colors={"box": cx.C("bg", eid), "accent": cx.C("accent", eid)})
        if src and not r["src"]:
            cx.warn(eid, f"media {src} not found: a PLACEHOLDER · {what} precomp stands in")
        elif not src:
            cx.warn(eid, f"no media yet: PLACEHOLDER · {what}")
    elif t == "captions":
        ws = cx.tl["words"]
        if not ws:
            raise FilmError("captions need timeline words")
        r["words"] = [{"w": w[2], "s": w[0], "e": w[1]} for w in ws if r["in"] - 1e-6 <= w[0] < r["out"]]
        opt = {k: el[k] for k in ("style", "box", "stroke", "max_chars", "max_words") if el.get(k) is not None}
        if "max_chars" in opt:
            opt["maxChars"] = opt.pop("max_chars")
        if "max_words" in opt:
            opt["maxWords"] = opt.pop("max_words")
        opt["position"] = cx.P(el.get("at", [0.5, 0.92]))
        opt["size"] = cx.S(el.get("size", 54))
        cols = el.get("colors") or {}
        opt["colors"] = {"text": cx.C(cols.get("text", "ink"), eid), "accent": cx.C(cols.get("accent", "accent"), eid), "box": cx.C(cols.get("box", "bg"), eid)}
        r["opt"] = opt
    elif t == "audio":
        src = el.get("src")
        path = _rel(cx.spec, src) if src else None
        if not path or not path.exists():
            raise FilmError(f"audio {src} not found")
        r.update(src=str(path.as_posix()), gain_db=float(el.get("gain_db", 0)), role=el.get("role", "sfx"))
    else:
        raise FilmError(f"unknown type {t!r} ({', '.join(TYPES)})")
    return r


def _hash(obj):
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:10]


def resolve(spec, fmt, region=None, tl=None, brand=None, names=None, pkinds=None):
    """The build plan for one format and region: every value in pixels, seconds, hex and PostScript names."""
    tl = tl if tl is not None else timeline(spec)
    brand = brand if brand is not None else brand_profile(spec.get("brand"))
    names = names or kit_names()
    pkinds = pkinds or preset_kinds()
    cx = Ctx(spec, fmt, region, tl, brand)
    name = spec.get("name", "FILM")
    tag = fmt.replace(":", "x")
    comp = {"name": f"{name} · {tag}" + (f" · {region.upper()}" if region else ""), "w": cx.W, "h": cx.H, "fps": cx.fps,
            "duration": cx.dur, "zone": [round(z, 2) for z in cx.zone], "u": round(cx.u, 4)}
    els, ids, deps = [], set(), {}
    for i, el in enumerate(spec.get("elements") or []):
        eid = el.get("id")
        if not eid or not re.match(r"^[\w-]+$", str(eid)):
            cx.error(f"#{i}", "every element needs an id (letters, digits, _ or -)")
            continue
        if eid in ids:
            cx.error(eid, "duplicate id")
            continue
        ids.add(eid)
        e = _merge_format(el, fmt)
        if e.get("skip") or (e.get("only") and fmt not in e["only"]):
            continue
        try:
            r = resolve_element(cx, e, names, pkinds)
        except FilmError as ex:
            cx.error(eid, str(ex))
            continue
        except (TypeError, ValueError, KeyError, IndexError, AttributeError) as ex:   # a malformed value: say which element
            cx.error(eid, f"malformed value ({type(ex).__name__}: {ex})")
            continue
        # an element that marks another is rebuilt with it: its hash carries the other's
        d = [r["of"]] if r.get("of") else []
        r["hash"] = _hash({k: v for k, v in r.items() if k != "hash"} | {"_deps": [deps.get(x) for x in d]})
        deps[eid] = r["hash"]
        els.append(r)
    marks = []
    for m in spec.get("markers") or []:
        try:
            marks.append([cx.T(m[0]), str(m[1])])
        except (FilmError, TypeError, IndexError) as ex:
            cx.error("markers", str(ex))
    comp["hash"] = _hash({k: comp[k] for k in ("w", "h", "fps", "duration")})
    return {"film": name, "format": fmt, "region": region, "comp": comp, "elements": els, "markers": marks,
            "issues": cx.issues}


def variants(spec, formats=None, regions=None):
    fs = formats or spec.get("formats") or ["16:9"]
    rs = regions if regions is not None else (spec.get("regions") or [None])
    return [(f, r) for f in fs for r in rs]


def check(spec, formats=None, regions=None):
    """Lints every format x region (no After Effects): [(format, region, plan)]."""
    tl, brand, names, pk = timeline(spec), None, kit_names(), preset_kinds()
    issues = []
    try:
        brand = brand_profile(spec.get("brand"))
    except FilmError as e:
        issues.append(["error", "brand", str(e)])
        brand = {}
    out = []
    for f, r in variants(spec, formats, regions):
        p = resolve(spec, f, r, tl, brand, names, pk)
        p["issues"] = issues + p["issues"]
        out.append((f, r, p))
    copy_keys = set()
    for scope, d in (spec.get("copy") or {}).items():
        if isinstance(d, dict):
            copy_keys |= {(scope, k) for k in d}
    for r in (spec.get("regions") or []):   # each region says its own legal line
        if "$legal" in json.dumps(spec.get("elements") or []) and (r, "legal") not in copy_keys and ("*", "legal") not in copy_keys:
            for f, rr, p in out:
                if rr == r:
                    p["issues"].append(["error", "copy", f"region {r} has no legal line"])
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("cmd", choices=["check", "plan", "times"])
    a.add_argument("film")
    a.add_argument("--format")
    a.add_argument("--region")
    x = a.parse_args()
    spec = load(x.film)
    if x.cmd == "times":
        tl = timeline(spec)
        print(json.dumps({"words": [f"{w[0]:.2f} {w[2]}" for w in tl["words"]], "bars": tl["bars"], "beats": len(tl["beats"]),
                          "cuts": tl["cuts"], "phrases": tl["phrases"], "keys": tl["keys"], "bpm": tl["bpm"]}, indent=1))
        return
    if x.cmd == "plan":
        p = resolve(spec, x.format or (spec.get("formats") or ["16:9"])[0], x.region or ((spec.get("regions") or [None])[0]))
        print(json.dumps(p, indent=1, ensure_ascii=False))
        sys.exit(1 if any(i[0] == "error" for i in p["issues"]) else 0)
    bad = 0
    for f, r, p in check(spec, [x.format] if x.format else None, [x.region] if x.region else None):
        errs = [i for i in p["issues"] if i[0] == "error"]
        bad += len(errs)
        print(f"{p['comp']['name']}: {len(p['elements'])} elements, {len(errs)} errors, {len(p['issues']) - len(errs)} warnings")
        for lvl, eid, msg in p["issues"]:
            print(f"  {lvl}: {eid}: {msg}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
