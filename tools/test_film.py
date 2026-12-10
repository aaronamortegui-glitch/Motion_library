"""Known-answer checks of tools/film.py (film as data), no After Effects needed: timing keys, content-zone positions,
sizes, copy and legal per region, per-format overrides, lint errors, and which elements a data edit rebuilds.
  python tools/test_film.py        (exit 1 on a failure; the MCP side is in tools/test_mcp.py: build_film)
"""
import copy
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import film  # noqa: E402

FAILS = []


def eq(name, got, want, tol=0.01):
    ok = abs(got - want) <= tol if isinstance(want, (int, float)) and isinstance(got, (int, float)) else got == want
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  ->  got {got!r}, want {want!r}"))
    if not ok:
        FAILS.append(name)


BASE = {
    "name": "T", "fps": 30, "duration": 10, "formats": ["16:9", "9:16"], "regions": ["us", "eu"],
    "timeline": {"words": [{"w": "Hello", "s": 0.5, "e": 0.9}, {"w": "world.", "s": 1.0, "e": 1.5}, {"w": "hello", "s": 3.0, "e": 3.4}],
                 "music": {"bpm": 120, "offset": 0.25}, "cuts": [2.0, 4.5], "phrases": [[0.5, 1.5], [3.0, 3.4]], "keys": {"drop": "@bar3+2f"}},
    "copy": {"*": {"title": "Hi", "price": "$0", "list": ["a", "b"]}, "us": {"legal": "US terms"}, "eu": {"legal": "EU terms", "price": "0 €"}},
    "elements": [
        {"id": "bg", "type": "bg", "color": "bg"},
        {"id": "t", "type": "text", "text": "$title", "at": [0.5, 0.0], "anchor": [0.5, 0], "size": 80, "in": "@hello#2", "out": "@drop",
         "formats": {"9:16": {"size": 100}}},
        {"id": "mark", "type": "element", "kind": "underline", "of": "t", "in": "@t.in+0.5", "out": "@t.out"},
        {"id": "p", "type": "element", "kind": "price_tag", "text": "$price", "sub": "Pay ${price} once", "at": [0.5, 0.5], "size": 56, "in": "@cut2-2f"},
        {"id": "legal", "type": "text", "text": "$legal", "size": 34, "at": [0.5, 1.0], "in": "@phrase2.end", "anim": "Words Fade Up"},
        {"id": "only", "type": "shape", "kind": "sparkle", "at": [1.0, 0.0], "size": 80, "only": ["16:9"]},
    ],
}


def plan(spec, fmt="16:9", region="us"):
    return film.resolve(spec, fmt, region)


def el(p, i):
    return next(e for e in p["elements"] if e["id"] == i)


p = plan(BASE)
eq("no lint errors on the base film", [i for i in p["issues"] if i[0] == "error"], [])
# times: 120 bpm from 0.25 s -> beats every 0.5 s, bars every 2 s: bar3 = 4.25, +2f = 4.3167
eq("@bar3+2f via a named key", el(p, "t")["out"], 4.25 + 2 / 30, 0.001)
eq("@hello#2 = the second time the word is said (case and punctuation ignored)", el(p, "t")["in"], 3.0)
eq("@t.in+0.5 = another element's in point", el(p, "mark")["in"], 3.5)
eq("@cut2-2f", el(p, "p")["in"], 4.5 - 2 / 30, 0.001)
eq("@phrase2.end", el(p, "legal")["in"], 3.4)
# positions: 16:9 zone = 10 % insets -> x 192..1728, y 108..972
eq("16:9 zone", p["comp"]["zone"], [192.0, 108.0, 1728.0, 972.0])
eq("[0.5, 0.0] in the zone (16:9)", el(p, "t")["at"], [960.0, 108.0])
p9 = plan(BASE, "9:16", "eu")
# 9:16 zone: top 12 %, right 8 %, bottom 20 %, left 8 % of 1080x1920 -> x 86.4..993.6, y 230.4..1536
eq("9:16 zone keeps clear of the platform UI", p9["comp"]["zone"], [86.4, 230.4, 993.6, 1536.0])
eq("[0.5, 1.0] = bottom of the 9:16 zone", el(p9, "legal")["at"], [540.0, 1536.0])
eq("format override (size 100 in 9:16, u = 1)", el(p9, "t")["size"], 100.0)
eq("size in u: 80 at 1080 lines stays 80 in 16:9", el(p, "t")["size"], 80.0)
eq("only: the shape is left out of 9:16", [e["id"] for e in p9["elements"] if e["id"] == "only"], [])
eq("only: the shape is in 16:9 at the zone's top right", el(p, "only")["opt"]["position"], [1728.0, 108.0])
# copy: region first, then "*"; copy is literal ("$0" stays); ${key} inside a sentence
eq("legal per region (us)", el(p, "legal")["text"], "US terms")
eq("legal per region (eu)", el(p9, "legal")["text"], "EU terms")
eq("price falls back to * and stays literal", el(p, "p")["text"], "$0")
eq("price overridden by the region", el(p9, "p")["text"], "0 €")
eq("${price} inside a sentence", el(p9, "p")["sub"], "Pay 0 € once")
eq("brand-less palette role -> Motion DNA token", el(p, "bg")["colors"], ["#0A211F"])
eq("a kit element is placed by its measured box", el(p, "p")["place"], {"at": [960.0, 540.0], "anchor": [0.5, 0.5]})

# lint: each mistake is an error on its element, the rest of the film still resolves
bad = copy.deepcopy(BASE)
bad["elements"] += [{"id": "w", "type": "text", "text": "x", "in": "@nosuchword"}, {"id": "k", "type": "element", "kind": "laser"},
                    {"id": "c", "type": "text", "text": "$nokey"}, {"id": "small", "type": "text", "text": "tiny", "size": 20},
                    {"id": "t", "type": "bg"}, {"id": "u", "type": "element", "kind": "underline", "of": "later"}]
pb = plan(bad)
errs = {i[1]: i[2] for i in pb["issues"] if i[0] == "error"}
eq("unknown word is an error", "no word 'nosuchword'" in errs.get("w", ""), True)
eq("unknown kit element is an error", "unknown element kind 'laser'" in errs.get("k", ""), True)
eq("missing copy key is an error", "no copy 'nocopy'".replace("nocopy", "nokey") in errs.get("c", ""), True)
eq("duplicate id is an error", errs.get("t"), "duplicate id")
eq("of must point to an earlier element", "not an earlier element" in errs.get("u", ""), True)
eq("text under 32 px is a warning", any(i[1] == "small" and "32 px" in i[2] for i in pb["issues"] if i[0] == "warning"), True)
eq("the good elements still resolve", len(pb["elements"]), len(p["elements"]) + 1)
nolegal = copy.deepcopy(BASE)
del nolegal["copy"]["eu"]["legal"]
eq("a region without its legal line fails check()", any(i[2] == "region eu has no legal line" for _, r, pl in film.check(nolegal) if r == "eu" for i in pl["issues"]), True)

# a data edit changes only the hashes of what it touches (and of what marks it)
ed = copy.deepcopy(BASE)
ed["copy"]["*"]["title"] = "Hello there"
pe = plan(ed)
changed = sorted(e["id"] for e in pe["elements"] if e["hash"] != el(p, e["id"])["hash"])
eq("copy edit rebuilds the text and its underline only", changed, ["mark", "t"])
ed2 = copy.deepcopy(BASE)
ed2["elements"][3]["at"] = [0.5, 0.6]
eq("a move rebuilds that element only", sorted(e["id"] for e in plan(ed2)["elements"] if e["hash"] != el(p, e["id"])["hash"]), ["p"])
eq("the comp hash ignores element edits", pe["comp"]["hash"], p["comp"]["hash"])
ed3 = copy.deepcopy(BASE)
ed3["duration"] = 12
eq("a new duration changes the comp hash (full rebuild)", plan(ed3)["comp"]["hash"] != p["comp"]["hash"], True)

# edge cases found by the independent review (2026-12-10)
def errs(spec, fmt="16:9", region="us"):
    return [i for i in plan(spec, fmt, region)["issues"] if i[0] == "error"]


def with_els(*els, **top):
    sp = copy.deepcopy(BASE)
    sp["elements"] = sp["elements"][:1] + list(els)
    sp.update(top)
    return sp


ec = with_els({"id": "end", "type": "element", "kind": "end_card", "text": "Brand"})
eq("end_card without the brand's logo is refused (our logo only closes our videos)", any("end_card needs logo" in i[2] for i in errs(ec)), True)
eq("end_card is fine in Motion DNA's own film", errs({**ec, "brand": "motion-dna"}), [])
mz = with_els({"id": "m", "type": "media", "what": "x", "size": ["1z", "1z"]})
eq("z sizes use the zone's own axis (9:16 box = the zone)", el(plan(mz, "9:16"), "m")["box"], [907.2, 1305.6])
eq("one number = a square media box", el(plan(with_els({"id": "m", "type": "media", "what": "x", "size": 300})), "m")["box"], [300.0, 300.0])
w2 = with_els({"id": "a", "type": "text", "text": "A", "in": "@covid-19"})
w2["timeline"]["words"].append({"w": "COVID-19", "s": 6.0, "e": 6.5})
eq("@covid-19 is the spoken word, not covid minus 19 s", el(plan(w2), "a")["in"], 6.0)
w3 = with_els({"id": "a", "type": "text", "text": "A", "in": "@'end'"})
w3["timeline"]["words"].append({"w": "end", "s": 7.0, "e": 7.4})
eq("@'end' quotes a spoken word", el(plan(w3), "a")["in"], 7.0)
eq("@end is still the film's end", el(plan(with_els({"id": "a", "type": "text", "text": "A", "in": "@end-1"})), "a")["in"], 9.0)
sk = with_els({"id": "s", "type": "shape", "kind": "sparkle", "only": ["9:16"]}, {"id": "a", "type": "text", "text": "A", "in": "@s.in"})
eq("@s.in on an element left out of this format says so", any("is not built before this one" in i[2] for i in errs(sk)), True)
cyc = with_els({"id": "a", "type": "text", "text": "A", "in": "@x"})
cyc["timeline"]["keys"] = {"x": "@y", "y": "@x"}
eq("a key cycle is an error, not a crash", any("refers back to itself" in i[2] for i in errs(cyc)), True)
bad = with_els({"id": "a", "type": "element", "kind": "label", "text": "A", "padding": 12}, {"id": "b", "type": "text", "text": "B", "at": 5})
eq("a malformed value names its element", sorted(i[1] for i in errs(bad)), ["b"])
eq("a scalar padding is both sides", el(plan(bad), "a")["opt"]["padding"], [12.0, 12.0])
eq("a text exit that is not a text preset is an error", any("exit" in i[2] for i in errs(with_els({"id": "a", "type": "text", "text": "A", "exit": "Nope"}))), True)
eq("in past the film's end is an error", any("outside the film" in i[2] for i in errs(with_els({"id": "a", "type": "text", "text": "A", "in": 13, "out": 14}))), True)
eq("$key with text around it is an error", any("looks like a copy key" in i[2] for i in errs(with_els({"id": "a", "type": "text", "text": "$title!"}))), True)
sf = {**copy.deepcopy(BASE), "safe": {"*": [0, 0, 0, 0]}}
eq("the film's safe '*' reaches 9:16 too", plan(sf, "9:16")["comp"]["zone"], [0.0, 0.0, 1080.0, 1920.0])
eq("safe insets come from ss_resize.jsx", film.SAFE["9:16"], [0.12, 0.08, 0.20, 0.08])
tw = el(plan(with_els({"id": "w", "type": "transition", "look": "Clean Wipe", "at": 5}, {"id": "a", "type": "text", "text": "A", "in": "@w.out"})), "w")
eq("a transition's in and out frame its cut", [tw["in"], tw["out"]], [4.0, 6.0])

# the shipped example lints clean in every format x region
ex = film.load(ROOT / "library/films/example_launch.json")
res = film.check(ex)
eq("example film: 4 formats x 2 regions", len(res), 8)
eq("example film: no errors", sum(1 for _, _, pl in res for i in pl["issues"] if i[0] == "error"), 0)
schema = json.loads((ROOT / "library/films/film.schema.json").read_text(encoding="utf-8"))
eq("schema lists every element type", sorted(schema["definitions"]["element"]["properties"]["type"]["enum"]), sorted(film.TYPES))

print(f"{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED'}")
sys.exit(1 if FAILS else 0)
