"""Builds proposals.html: the board of options to decide before the preview animations and the library guide change
(subject that replaces the arrow, sample text, stroke presets, style cards, the guide's index). It goes to Figma
(motion-adn › "10 · Preview proposals") through html_to_figma, so the team picks there.

Usage: python research/library_guide/proposals.py   -> research/library_guide/proposals.html (self-contained)
"""
import base64, io, json, pathlib, sys
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent.parent; sys.path.insert(0, str(HERE))
C = dict(pine="#0A211F", spark="#D8FF85", cloud="#F7F9F2", sea="#174A46", ink="#04120F", mint="#9FD8C2", coral="#FF8A6B", sky="#7FB8FF", cream="#EFE6D6", sand="#E2D6C0")


PL = HERE / "assets" / "plates"; SB = ROOT / "media/motion_dna_teaser/storyboard"; LOC = ROOT / "media/motion_dna_components/4k/locations"; TEC = ROOT / "library/techniques"


def photo(path, w=960):
    im = Image.open(path).convert("RGB"); im.thumbnail((w, w)); b = io.BytesIO(); im.save(b, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def img(name, max_side=700):
    im = Image.open(HERE / "assets" / f"{name}_cutout.png").convert("RGBA"); im.thumbnail((max_side, max_side))
    b = io.BytesIO(); im.save(b, "PNG", optimize=True); return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


# ---------------------------------------------------------------- vector subjects (token colours, no logo mark)
def floppy(line=False, w=120):
    label = (f'<text x="50" y="20" text-anchor="middle" font-family="Inter Tight" font-weight="800" font-size="8.2" fill="{C["pine"]}">MOTION</text>'
             f'<text x="50" y="29" text-anchor="middle" font-family="Inter Tight" font-weight="800" font-size="8.2" fill="{C["pine"]}">DNA</text>') if w >= 80 else ""
    if line:
        return f'''<svg width="{w}" height="{w}" viewBox="0 0 100 100" fill="none" stroke="{C['spark']}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
<path d="M8 6 H92 V94 H8 Z"/><path d="M16 10 H84 V30 H16 Z"/><circle cx="50" cy="56" r="13"/><circle cx="50" cy="56" r="5"/><path d="M46 76 h8 v14 h-8 z"/><circle cx="70" cy="50" r="2"/></svg>'''
    return f'''<svg width="{w}" height="{w}" viewBox="0 0 100 100"><rect x="6" y="5" width="88" height="90" rx="4" fill="{C['ink']}"/>
<rect x="14" y="10" width="72" height="22" rx="2" fill="{C['spark']}"/>{label}
<circle cx="50" cy="57" r="13" fill="{C['sea']}"/><circle cx="50" cy="57" r="6.5" fill="{C['cloud']}"/><circle cx="70" cy="51" r="1.8" fill="{C['sea']}"/>
<rect x="45.5" y="75" width="9" height="16" rx="4.5" fill="{C['sea']}"/></svg>'''


def computer(line=False, w=130):
    if line:
        return f'''<svg width="{w}" height="{w}" viewBox="0 0 100 100" fill="none" stroke="{C['spark']}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
<rect x="10" y="8" width="80" height="64" rx="6"/><rect x="19" y="16" width="62" height="46" rx="5"/><path d="M38 72 l-4 12 h32 l-4 -12"/><path d="M26 30 l7 6 l-7 6"/><path d="M38 44 h12"/></svg>'''
    return f'''<svg width="{w}" height="{w}" viewBox="0 0 100 100"><rect x="10" y="8" width="80" height="64" rx="7" fill="{C['cloud']}"/>
<rect x="18" y="15" width="64" height="48" rx="6" fill="{C['sea']}"/><rect x="21" y="18" width="58" height="42" rx="5" fill="{C['pine']}"/>
<path d="M28 31 l7 6 l-7 6" fill="none" stroke="{C['spark']}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="40" y="41" width="12" height="3.4" rx="1.7" fill="{C['spark']}"/><circle cx="80" cy="67" r="1.6" fill="{C['spark']}"/>
<path d="M37 72 h26 l4 14 h-34 z" fill="{C['sand']}"/></svg>'''


def robot(line=False, w=130):
    if line:
        return f'''<svg width="{w}" height="{w}" viewBox="0 0 100 100" fill="none" stroke="{C['spark']}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
<rect x="14" y="24" width="72" height="62" rx="9"/><rect x="23" y="33" width="54" height="42" rx="6"/><path d="M71 24 V8"/><circle cx="45" cy="18" r="4"/>
<path d="M33 49 l5 -5 l5 5"/><path d="M57 49 l5 -5 l5 5"/><path d="M42 60 q8 6 16 0"/></svg>'''
    return f'''<svg width="{w}" height="{w}" viewBox="0 0 100 100"><path d="M71 25 V7" stroke="{C['sand']}" stroke-width="3" stroke-linecap="round"/>
<circle cx="71" cy="7" r="3" fill="{C['coral']}"/><rect x="39" y="15" width="12" height="9" rx="3" fill="{C['coral']}"/>
<rect x="13" y="23" width="74" height="64" rx="10" fill="{C['cloud']}"/><rect x="22" y="32" width="56" height="44" rx="7" fill="{C['ink']}"/>
<g fill="none" stroke="{C['spark']}" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"><path d="M32 51 l5.5 -5.5 l5.5 5.5"/><path d="M57 51 l5.5 -5.5 l5.5 5.5"/><path d="M41 62 q9 7 18 0"/></g>
<rect x="80" y="44" width="4" height="18" rx="2" fill="{C['sand']}"/></svg>'''


def figma_svg(html):
    """<svg width=W height=H viewBox="0 0 VW VH" attrs>…</svg>  ->  viewBox 0 0 W H with <g transform=scale attrs>…</g>."""
    import re
    def fix(m):
        w, h, vw, vh, attrs, inner = float(m[1]), float(m[2]), float(m[3]), float(m[4]), m[5], m[6]
        if abs(vw - w) < .01: return m[0]
        return f'<svg width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}"><g transform="scale({w / vw:.4f})"{attrs}>{inner}</g></svg>'
    return re.sub(r'<svg width="([\d.]+)" height="([\d.]+)" viewBox="0 0 ([\d.]+) ([\d.]+)"([^>]*)>(.*?)</svg>', fix, html, flags=re.S)


def inner_svg(svg):
    """The drawing of an icon without its <svg> wrapper, to place inside another SVG (no nested <svg>)."""
    a = svg.index(">") + 1; attrs = svg[svg.index("viewBox"):a - 1].split('"', 2)[2]
    return f'<g{attrs}>{svg[a:svg.rindex("</svg>")]}</g>'


def arrow(w=110):
    return f'<svg width="{w}" height="{w * .45}" viewBox="0 0 100 45"><path d="M4 16 H64 V3 L96 22.5 L64 42 V29 H4 Z" fill="{C["spark"]}"/></svg>'


def wordmark(size=34):
    return (f'<div style="font:800 {size}px/1 \'Inter Tight\';color:{C["cloud"]};letter-spacing:-.03em;white-space:nowrap">Motion '
            f'<span style="font:italic 400 {size * 1.12}px/1 \'Instrument Serif\';color:{C["spark"]}">DNA</span></div>')


# ---------------------------------------------------------------- pieces of the board
def move_card(title, sub, subject_html, tag, rec=False, rise=False):
    """A move preview as one still: the subject at three moments of Slide Land (or Fade Up for words), earlier ones as ghosts."""
    pos = ((50, 64, .12), (50, 50, .3), (50, 36, 1)) if rise else ((25, 50, .14), (50, 50, .32), (75, 50, 1))   # % of the 16:9 frame
    ghosts = "".join(f'<div style="position:absolute;left:{x}%;top:{y}%;transform:translate(-50%,-50%);opacity:{o}">{subject_html}</div>' for x, y, o in pos)
    return f'''<div class="card{' rec' if rec else ''}"><div class="stage">{ghosts}{'' if rise else '<div class="trail"></div>'}</div>
<div class="meta"><span class="tag">{tag}</span><b>{title}</b><span>{sub}</span></div></div>'''


def section(n, title, lede, body, status="To decide"):
    st = "agreed" if status.startswith("Agreed") else "open"
    return f'''<section class="sec"><div class="kick"><span class="status {st}">{status}</span>{n}</div><h2>{title}</h2><p class="lede">{lede}</p>{body}</section>'''


STYLE_CARDS = [
    ("Calm Modern", "soft · Settle", C["cream"], C["pine"], "'Instrument Serif'", "computer", "Small travel, word by word, quiet exits."),
    ("Modern", "medium · Land", C["spark"], C["pine"], "'Inter Tight'", "floppy_v", "Clean rises and slides on the brand curves."),
    ("Elegant", "soft · Surge", C["pine"], C["cloud"], "'Instrument Serif'", "computer_thin", "Slow blurs, soft rises, generous timing."),
    ("Dynamic", "dynamic · Whip", C["ink"], C["spark"], "'Inter Tight'", "robot_head", "Slams, whips and speed ramps."),
    ("Playful", "dynamic · Pop", C["coral"], C["ink"], "'Inter Tight'", "robot_happy", "Bounces, wobbles, jack-in-the-box."),
    ("Tech", "medium · Coast", C["ink"], C["mint"], "'JetBrains Mono'", "computer_v", "Decoding text, line draws, flicker."),
    ("Editorial", "medium · Coast", C["cloud"], C["ink"], "'Instrument Serif'", "floppy_ink", "Typing, snaps on the action, rules."),
    ("Storybook", "soft · Nudge", C["cream"], C["sea"], "'Instrument Serif'", "robot_line", "Line by line, soft 3 % overshoots."),
    ("Collage", "dynamic · Cruise", C["sand"], C["ink"], "'Inter Tight'", "collage", "Cut-outs, archive, boil on 3s."),
]


def style_card(name, meta, bg, fg, font, art, line, I):
    pics = {"computer": f'<img src="{I["computer"]}" style="width:250px">', "box": f'<img src="{I["box"]}" style="height:250px">',
            "robot_head": f'<img src="{I["robot_head"]}" style="width:250px">', "robot_happy": f'<img src="{I["robot_happy"]}" style="height:255px">',
            "floppy_v": floppy(w=200), "computer_v": computer(True, 210), "robot_line": robot(True, 210).replace(C["spark"], C["sea"]),
            "computer_thin": robot(True, 220).replace(C["spark"], C["cloud"]).replace('stroke-width="3"', 'stroke-width="1.4"'),
            "floppy_ink": floppy(True, 200).replace(C["spark"], C["ink"]).replace('stroke-width="3"', 'stroke-width="2"')}
    if art == "collage":
        a = (f'<div style="position:relative;width:270px;height:250px">'
             f'<img src="{I["computer"]}" style="position:absolute;left:0;top:30px;width:170px;transform:rotate(-7deg);clip-path:polygon(2% 4%,30% 0,62% 5%,98% 1%,96% 40%,100% 78%,92% 99%,55% 95%,20% 100%,0 70%)">'
             f'<img src="{I["robot_head"]}" style="position:absolute;left:105px;top:70px;width:160px;transform:rotate(6deg)">'
             f'<div style="position:absolute;left:150px;top:22px;width:70px;height:22px;background:{C["spark"]};opacity:.85;transform:rotate(-12deg)"></div></div>')
    else:
        a = pics[art]
    title = (f'<div style="font:{"italic 400 54px" if "Serif" in font else ("500 40px" if "Mono" in font else "800 48px")}/1 {font};'
             f'color:{fg};letter-spacing:{"0" if "Serif" in font or "Mono" in font else "-.035em"}">{name}</div>')
    rule = f'<div style="height:2px;background:{fg};opacity:.25;margin:14px 0"></div>' if name in ("Editorial", "Elegant", "Calm Modern") else '<div style="height:14px"></div>'
    grid = f'background-image:linear-gradient({C["sea"]}55 1px,transparent 1px),linear-gradient(90deg,{C["sea"]}55 1px,transparent 1px);background-size:28px 28px;' if name == "Tech" else ""
    return f'''<div class="style" style="background:{bg};{grid}"><div class="st-text"><div class="st-meta" style="color:{fg}">{meta}</div>{title}{rule}
<div style="font:500 17px/1.35 'Inter Tight';color:{fg};opacity:.8;max-width:230px">{line}</div></div><div class="st-art">{a}</div></div>'''


# Full-bleed style scenes: a teaser still behind, the style's own type, pills and a card animating on top (agreed 26 Oct,
# like the tutorial 09 resizes). No shot where the box with the mark shows: catalog previews stay neutral.
SCENES = [
    ("Calm Modern", "PL:f_t05_09.png", "soft · Settle", ["calm", "friendly"], "Small travel, word by word, quiet exits.", "calm"),
    ("Modern", "LOC:studio_wide.jpg", "medium · Land", ["modern", "corporate"], "Clean rises and slides on the brand curves.", "modern"),
    ("Elegant", "LOC:conference_wide.jpg", "soft · Surge", ["elegant", "luxury"], "Slow blurs, soft rises, generous timing.", "elegant"),
    ("Dynamic", "PL:f_t09_07.png", "dynamic · Whip", ["bold", "cinematic"], "Slams, whips and speed ramps.", "dynamic"),
    ("Playful", "PL:f_t10_02.png", "dynamic · Pop", ["playful"], "Bounces, wobbles, jack-in-the-box reveals.", "playful"),
    ("Tech", "LOC:office_dana_desk.jpg", "medium · Coast", ["technical", "retro"], "Decoding text, line draws, flicker.", "tech"),
    ("Editorial", "PL:f_t06_11.png", "medium · Coast", ["editorial", "modern"], "Typing, snaps on the action, construction lines.", "editorial"),
    ("Storybook", "PL:f_t02_11.png", "soft · Nudge", ["warm", "organic"], "Line by line, soft 3 % overshoots.", "storybook"),
    ("Collage", "sb02.jpg", "dynamic · Cruise", ["retro", "handmade"], "Cut-outs, archive, boil on 3s.", "collage"),
]


def hidden(box, rect):
    """The share of box that rect covers."""
    x = max(0, min(box[0] + box[2], rect[0] + rect[2]) - max(box[0], rect[0])); y = max(0, min(box[1] + box[3], rect[1] + rect[3]) - max(box[1], rect[1]))
    return x * y / (box[2] * box[3] + 1e-9)


AREA = {"left": lambda w: [0, 0, w, 1], "right": lambda w: [1 - w, 0, w, 1], "bottom": lambda h: [0, 1 - h, 1, h]}


def frame_people(subj, col=.44, band=.42):
    """Where the text goes so nobody is covered or cut: a column on the left or right, or a band at the bottom. The
    still may grow (up to 1.5x) and slide so the people move away from it. Every option is scored by what it hides:
    a face counts most, then the upper half of a body, then the rest. Returns (side, size, scale, dx, dy, faces,
    bodies) in fractions of the frame, boxes already moved."""
    best = None
    for sc in (1, 1.12, 1.25, 1.38, 1.5):
        for k in range(0, 11):
            dx = -(sc - 1) * k / 10
            fy = min([f[1] for f in subj["faces"]] or [0]); dy = -min(sc - 1, max(0, fy * sc - .05))   # keep the heads in
            mv = lambda b: [b[0] * sc + dx, b[1] * sc + dy, b[2] * sc, b[3] * sc]
            F = [mv(f) for f in subj["faces"]]; B = [mv(x) for x in subj["bodies"]]
            if any(f[0] < 0 or f[1] < 0 or f[0] + f[2] > 1 or f[1] + f[3] > 1 for f in F): continue   # a face cut by the frame
            for side, size in (("left", col), ("right", col), ("bottom", band)):
                r = AREA[side](size)
                pen = (sum(100 * hidden(f, r) for f in F) + sum(10 * hidden([x[0], x[1], x[2], x[3] / 2], r) + hidden(x, r) for x in B)
                       + (sc - 1) * .8 + (.15 if side == "bottom" else 0))   # rather a column, rather not zoomed
                if not best or pen < best[0]: best = (pen, side, size, sc, dx, dy, F, B)
    return best[1:]


def fit(name, font, colpx):
    """The title's size so it fits its column (the width of a letter for our three faces)."""
    size = int(font.split("px")[0].split()[-1]); per = .62 if "JetBrains" in font else .64 if "Inter" in font and font.split()[0] in ("800", "900") else .56 if "Inter" in font else .42
    return font.replace(f"{size}px", f"{min(size, int(colpx / (len(name) * per)))}px")


def scene(name, bg, meta, tones, line, kind, I):
    """A style thumbnail: the still full-bleed, the people kept whole (subjects.py), and the style's own type, line,
    pills and shape in the free column beside them."""
    src = LOC / bg[4:] if bg.startswith("LOC:") else PL / bg[3:] if bg.startswith("PL:") else SB / bg
    light = kind in ("calm", "modern", "editorial", "storybook", "collage", "dynamic", "playful")
    pills = f'<span class="pill {"dark" if light else ""}">{meta}</span>' + "".join(f'<span class="pill {"dark" if light else ""}">{t}</span>' for t in tones)
    T = {"calm": ("italic 400 64px/0.95 'Instrument Serif'", C["pine"], C["cream"]),
         "modern": ("800 68px/0.95 'Inter Tight'", C["pine"], C["spark"]),
         "elegant": ("italic 400 80px/0.95 'Instrument Serif'", C["cloud"], C["pine"]),
         "dynamic": ("900 76px/0.9 'Inter Tight'", C["ink"], C["spark"]),
         "playful": ("800 64px/0.95 'Inter Tight'", C["ink"], C["coral"]),
         "tech": ("500 52px/1 'JetBrains Mono'", C["spark"], C["ink"]),
         "editorial": ("italic 400 58px/0.95 'Instrument Serif'", C["ink"], C["cloud"]),
         "storybook": ("italic 400 66px/0.95 'Instrument Serif'", C["sea"], C["cream"]),
         "collage": ("900 70px/0.9 'Inter Tight'", C["ink"], C["cloud"])}[kind]
    font, fg, paint = T
    if kind == "collage":
        return collage(name, font, fg, pills, I)
    if kind == "storybook":
        return page(name, src, font, fg, paint, line, pills)
    from subjects import subjects
    side, size, sc, dx, dy, F, B = frame_people(subjects(src))
    W, H = 561, 316   # the scene on the board

    def svgshape(x, y, w, h, d):   # a path in its own box at (x, y), all in px of the scene
        return (f'<svg class="cover" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}" style="position:absolute;left:{x:.0f}px;top:{y:.0f}px">'
                f'<path d="{d}" fill="{paint}"/></svg>')
    pct = lambda v: f"{v * 100:.1f}%"
    if side == "bottom":
        colpx = W * .46 - 34; font = fit(name, font, colpx)
        if kind in ("calm", "elegant", "storybook", "tech"):
            shape = f'<div class="cover" style="position:absolute;left:0;right:0;bottom:0;height:{pct(size + .1)};background:linear-gradient(to top,{paint} 0%,{paint}f0 {size / (size + .1) * 80:.0f}%,{paint}00)"></div>'
        elif kind in ("modern", "editorial"):
            shape = f'<div class="cover" style="position:absolute;left:0;right:0;bottom:0;height:{pct(size)};background:{paint}"></div>'
        elif kind == "dynamic":
            h = size * H; shape = svgshape(0, H - h, W, h, f"M0 {h * .22:.0f} L{W} 0 L{W} {h:.0f} L0 {h:.0f} Z")
        else:   # playful: a wave top
            h = size * H; shape = svgshape(0, H - h, W, h, f"M0 {h * .2:.0f} C{W * .3:.0f} {-h * .06:.0f} {W * .62:.0f} {h * .1:.0f} {W} 0 L{W} {h:.0f} L0 {h:.0f} Z")
        e = "left"
    else:
        colpx = size * W - 56; font = fit(name, font, colpx * (.84 if kind == "dynamic" else 1))
        e, o = ("left", "right") if side == "left" else ("right", "left")
        if kind in ("calm", "elegant", "storybook", "tech"):   # a soft wash from the edge
            shape = f'<div class="cover" style="position:absolute;top:0;bottom:0;{e}:0;width:{pct(size + .08)};background:linear-gradient(to {o},{paint} 0%,{paint}f0 {size / (size + .08) * 82:.0f}%,{paint}00)"></div>'
        elif kind in ("modern", "editorial"):   # a clean panel
            shape = f'<div class="cover" style="position:absolute;top:0;bottom:0;{e}:0;width:{pct(size)};background:{paint}"></div>'
        elif kind == "dynamic":   # a slanted slab
            w = size * W; x = 0 if side == "left" else W - w
            shape = svgshape(x, 0, w, H, f"M0 0 L{w:.0f} 0 L{w * .84:.0f} {H} L0 {H} Z" if side == "left" else f"M{w * .16:.0f} 0 L{w:.0f} 0 L{w:.0f} {H} L0 {H} Z")
        else:   # playful: a round blob from the corner
            w = size * W; x = 0 if side == "left" else W - w
            shape = svgshape(x, 0, w, H, f"M0 {H} L0 {H * .1:.0f} Q{w:.0f} {H * .1:.0f} {w:.0f} {H}Z" if side == "left" else f"M{w:.0f} {H} L{w:.0f} {H * .1:.0f} Q0 {H * .1:.0f} 0 {H}Z")
    extra = ""
    if kind == "tech":   # the grid, and a tracking frame around the first face
        extra = f'<div style="position:absolute;inset:0;background-image:linear-gradient({C["spark"]}22 1px,transparent 1px),linear-gradient(90deg,{C["spark"]}22 1px,transparent 1px);background-size:40px 40px"></div>'
        if F:
            f = F[0]; extra += f'<div style="position:absolute;left:{pct(f[0])};top:{pct(f[1])};width:{pct(f[2])};height:{pct(f[3])};border:2px solid {C["spark"]};border-radius:6px"></div>'
    if kind == "storybook":   # the robot in line art, in a corner nobody stands in
        extra = f'<div style="position:absolute;{"right" if side != "right" else "left"}:24px;top:20px">{robot(True, 64).replace(C["spark"], C["cloud"])}</div>'
    ls = "-.04em" if "Inter" in font else "0"
    title = f'<div style="font:{font};color:{fg};letter-spacing:{ls}">{name}</div>'
    body = f'<div style="font:500 16px/1.35 \'Inter Tight\';color:{fg}">{line}</div><div class="pills">{pills}</div>'
    if side == "bottom":
        txt = (f'<div class="sover" style="left:28px;right:28px;bottom:22px"><div style="display:flex;gap:22px;align-items:flex-end">'
               f'<div style="width:{colpx:.0f}px;flex:none">{title}</div><div style="flex:1;min-width:0">{body}</div></div></div>')
    else:
        colw = colpx * (.84 if kind == "dynamic" else 1)
        txt = f'<div class="sover" style="{e}:28px;width:{colw:.0f}px;bottom:24px">{title}<div style="height:10px"></div>{body}</div>'
    faces = json.dumps([[round(v, 4) for v in f] for f in F]); bodies = json.dumps([[round(v, 4) for v in x] for x in B])
    return (f'<div class="scene" data-faces="{faces}" data-bodies="{bodies}"><img class="bg" src="{photo(src)}" style="width:{pct(sc)};height:{pct(sc)};left:{pct(dx)};top:{pct(dy)}">{shape}{extra}{txt}</div>')


def page(name, src, font, fg, paint, line, pills):
    """Storybook: a cream page with the still set in it whole (an illustration on a page), the title beside it."""
    from subjects import subjects
    l, t, w = .43, .1, .53   # the still on the page, its height in the frame equals its width (both 16:9)
    sj = subjects(src); js = lambda L: json.dumps([[round(l + x * w, 4), round(t + y * w, 4), round(a * w, 4), round(b * w, 4)] for x, y, a, b in L])
    return (f'<div class="scene" style="background:{paint}" data-faces="{js(sj["faces"])}" data-bodies="{js(sj["bodies"])}">'
            f'<img src="{photo(src, 640)}" style="position:absolute;left:{l * 100:.0f}%;top:{t * 100:.0f}%;width:{w * 100:.0f}%;border-radius:14px;box-shadow:0 10px 26px {C["ink"]}33;transform:rotate(1.5deg)">'
            f'<div style="position:absolute;left:{(l + w) * 100 - 9:.0f}%;top:{(t + w) * 100 + 7:.0f}%">{robot(True, 46).replace(C["spark"], C["sea"])}</div>'
            f'<div class="sover" style="left:28px;width:{l * 560 - 50:.0f}px;bottom:26px"><div style="font:{fit(name, font, l * 560 - 50)};color:{fg}">{name}</div><div style="height:10px"></div>'
            f'<div style="font:500 16px/1.35 \'Inter Tight\';color:{fg}">{line}</div><div class="pills">{pills}</div></div></div>')


def collage(name, font, fg, pills, I):
    """Cut-outs on paper: two stills with their people whole, the robot, tape, and the title on a strip beneath."""
    from subjects import subjects
    shots = [("f_t10_02.png", .03, .04, .5, -4), ("f_t03_10.png", .53, .08, .44, 5)]   # still, left, top, width, turn
    F, B = [], []
    for f, l, t, w, _ in shots:   # a still keeps its 16:9, so its height in the frame equals its width
        sj = subjects(PL / f)
        F += [[l + x * w, t + y * w, a * w, b * w] for x, y, a, b in sj["faces"]]; B += [[l + x * w, t + y * w, a * w, b * w] for x, y, a, b in sj["bodies"]]
    imgs = "".join(f'<img src="{photo(PL / f, 520)}" style="position:absolute;left:{l * 100:.0f}%;top:{t * 100:.0f}%;width:{w * 100:.0f}%;transform:rotate({r}deg);'
                   f'clip-path:polygon(1% 2%,40% 0,99% 3%,98% 55%,100% 98%,50% 96%,0 99%,2% 50%)">' for f, l, t, w, r in shots)
    js = lambda L: json.dumps([[round(v, 4) for v in x] for x in L])
    return (f'<div class="scene" style="background:{C["sand"]}" data-faces="{js(F)}" data-bodies="{js(B)}">{imgs}'
            f'<img src="{I["robot_happy"]}" style="position:absolute;right:3%;bottom:3%;width:17%">'
            f'<div style="position:absolute;left:44%;top:1%;width:15%;height:7%;background:{C["spark"]};opacity:.9;transform:rotate(-12deg)"></div>'
            f'<div class="sover" style="left:26px;bottom:20px"><div style="font:{font.replace("70px", "54px")};color:{fg};background:{C["cloud"]};padding:4px 30px 4px 14px;display:inline-block;transform:rotate(-2deg)">{name}</div>'
            f'<div class="pills">{pills}</div></div></div>')


# Techniques: their own strong stills, one overlay system (number, title, the order to ask, steps)
TECHS = [("01", "Tracked labels", "tracked-labels.png", ["track", "label", "follow"]), ("02", "Text behind people", "text-behind-people.png", ["matte", "text", "cut-out"]),
         ("04", "HUD overlays", "hud-overlays.png", ["tracks", "chips", "float"]), ("06", "Freeze frame + kinetic type", "freeze-frame-kinetic-type.png", ["freeze", "slam", "type"]),
         ("10", "Cut on the voice", "cut-on-the-voice.png", ["whisper", "word times", "cut"]), ("05", "Speed ramps", "speed-ramps.png", ["time remap", "curve"])]


def tech(n, name, f, steps):
    ask = next((t["ask"] for t in json.loads((ROOT / "library/techniques.json").read_text(encoding="utf-8"))["techniques"] if t["name"] == name), "")
    ask = ask[:92] + ("…" if len(ask) > 92 else "")
    pl = "".join(f'<span class="pill dark">{x}</span>' for x in steps)
    return (f'<div class="scene tech"><img class="bg" src="{photo(TEC / f)}">'
            f'<div class="tnum">{n}</div><div class="band"><div style="font:800 40px/1 \'Inter Tight\';color:{C["cloud"]};letter-spacing:-.03em">{name}</div>'
            f'<div class="ask">“{ask}”</div><div class="pills">{pl}</div></div></div>')


def tech_new_styles(I):
    q = [("PL:f_t05_09.png", "Calm Modern", "italic 400 30px 'Instrument Serif'", C["cream"]), ("PL:f_t09_07.png", "Dynamic", "900 30px 'Inter Tight'", C["spark"]),
         ("LOC:office_dana_desk.jpg", "Tech", "500 26px 'JetBrains Mono'", C["spark"]), ("PL:f_t10_02.png", "Playful", "800 30px 'Inter Tight'", C["coral"])]
    cells = "".join(f'<div style="position:relative;overflow:hidden"><img src="{photo((LOC / b[4:]) if b.startswith("LOC:") else (PL / b[3:]) if b.startswith("PL:") else SB / b, 480)}" class="plate" style="width:100%;height:100%;object-fit:cover;display:block">'
                    f'<div style="position:absolute;left:8px;bottom:8px;font:{fo};color:{co};background:{C["ink"]}e6;padding:2px 10px 4px;border-radius:8px">{nm}</div></div>' for b, nm, fo, co in q)
    return (f'<div class="scene tech"><div style="position:absolute;left:0;right:0;top:0;height:316px;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:3px;background:{C["ink"]}">{cells}</div>'
            f'<div class="tnum">09</div><div class="sover" style="left:110px;top:30px"><span class="pill">new still</span></div>'
            f'<div class="band"><div style="font:800 34px/1 \'Inter Tight\';color:{C["cloud"]}">Styles</div>'
            f'<div class="ask">“Apply the Dynamic style to this spot and show me a frame.”</div><div class="pills"><span class="pill dark">9 styles</span><span class="pill dark">roles per layer</span></div></div></div>')


def tech_new_sound(I):
    bars = "".join(f'<div style="width:8px;border-radius:4px;background:{C["spark"]};height:{h}px;opacity:{o}"></div>'
                   for h, o in zip([14, 30, 60, 22, 80, 40, 18, 66, 28, 12, 48, 90, 34, 16, 56, 24], [.5, .7, 1, .6, 1, .8, .5, 1, .7, .4, .9, 1, .7, .5, .9, .6]))
    cues = "".join(f'<span class="pill dark" style="font-size:15px">{t}</span>' for t in ("0.40 s · pop · Dana laughs", "0.90 s · tick · the title", "1.60 s · hit · sfx: hit"))
    return (f'<div class="scene tech"><img class="bg" src="{photo(PL / "f_t03_10.png")}">'
            f'<div class="tnum">13</div><div class="sover" style="left:110px;top:30px"><span class="pill">new still</span></div>'
            f'<div style="position:absolute;right:24px;top:70px;display:flex;flex-direction:column;gap:8px;align-items:flex-end">{cues}</div>'
            f'<div style="position:absolute;left:30px;top:120px;display:flex;gap:5px;align-items:center;height:90px">{bars}</div>'
            f'<div class="band"><div style="font:800 34px/1 \'Inter Tight\';color:{C["cloud"]}">Sound pass</div><div class="ask">“Give this comp its sound effects.”</div>'
            f'<div class="pills"><span class="pill dark">Tone.js</span><span class="pill dark">auto from the comp</span><span class="pill dark">sfx: markers</span></div></div></div>')


def curve_card(name, bz, meta):
    """A curve in its 16:9 frame: the bezier in a square graph (time and value both 0-1, so the shape is true), and
    beside it a track where the robot head travels on that curve, with ghosts at even times (spacing = speed)."""
    x1, y1, x2, y2 = bz
    def at(t):
        return 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3, 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3
    def value_at_time(x):   # progress at time x (solve the bezier's x for t)
        lo, hi = 0.0, 1.0
        for _ in range(40):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if at(m)[0] < x else (lo, m)
        return at((lo + hi) / 2)[1]
    G, ox, oy = 200, 30, 35   # the square graph, 200 x 200; graph + track are centred in the 480 x 270 frame
    X = lambda u: ox + u * G
    vals = [at(i / 60)[1] for i in range(61)] + [y1, y2, 0, 1]
    lo, hi = min(vals), max(vals); pad = (hi - lo) * 0.06   # handles past 0 or 1 (Pop's overshoot) stay inside the square
    Y = lambda v: oy + G - (v - lo + pad) / (hi - lo + 2 * pad) * G
    pts = " ".join(f"{X(at(i / 60)[0]):.1f},{Y(at(i / 60)[1]):.1f}" for i in range(61))
    guides = "".join(f'<line x1="{ox}" y1="{Y(v):.1f}" x2="{ox + G}" y2="{Y(v):.1f}" stroke="{C["sea"]}" stroke-width="1" stroke-dasharray="3 5"/>' for v in (0, 1))
    graph = guides + (f'<rect x="{ox}" y="{oy}" width="{G}" height="{G}" rx="8" fill="none" stroke="{C["sea"]}" stroke-width="1.5"/>'
             f'<line x1="{X(0)}" y1="{Y(0)}" x2="{X(x1):.1f}" y2="{Y(y1):.1f}" stroke="{C["mint"]}" stroke-width="2"/>'
             f'<line x1="{X(1)}" y1="{Y(1)}" x2="{X(x2):.1f}" y2="{Y(y2):.1f}" stroke="{C["mint"]}" stroke-width="2"/>'
             f'<polyline points="{pts}" fill="none" stroke="{C["spark"]}" stroke-width="4" stroke-linecap="round"/>'
             f'<circle cx="{X(x1):.1f}" cy="{Y(y1):.1f}" r="6" fill="{C["mint"]}"/><circle cx="{X(x2):.1f}" cy="{Y(y2):.1f}" r="6" fill="{C["mint"]}"/>')
    tx0, tx1, ty = 268, 430, 158   # spacing chart: a dot at each of 9 even moments (close = slow, far = fast), the head at the end
    track = f'<line x1="{tx0}" y1="{ty}" x2="{tx1}" y2="{ty}" stroke="{C["sea"]}" stroke-width="2" stroke-linecap="round"/>'
    track += "".join(f'<circle cx="{tx0 + value_at_time(i / 8) * (tx1 - tx0):.1f}" cy="{ty}" r="4" fill="{C["spark"]}"/>' for i in range(9))
    track += f'<text x="{tx0}" y="{ty + 26}" font-family="Inter Tight" font-size="12" font-weight="600" fill="{C["mint"]}">spacing</text>'
    heads = f'<g transform="translate({tx0 + value_at_time(1) * (tx1 - tx0) - 30:.1f},{ty - 78}) scale(0.6)">{inner_svg(robot())}</g>'
    return (f'<div class="card"><div class="stage"><svg width="480" height="270" viewBox="0 0 480 270">{graph}{track}{heads}</svg></div>'
            f'<div class="meta"><span class="tag">curve</span><b>{name}</b><span>{meta}</span></div></div>')


INDEX = ["Start", "Moves", "Curves", "Text", "Loops", "Transitions", "Kit", "Techniques", "Styles", "Sound & engines", "Brands"]


def build():
    I = {k: img(k) for k in ("computer", "robot_head", "robot_happy", "box")}
    photo = lambda k, w: f'<img src="{I[k]}" style="width:{w}px;display:block">'
    subj = [
        ("Arrow", "Today. Shows direction, says nothing about us.", arrow(96), "now", False),
        ("Robot head · vector", "Agreed on 26 Oct: one subject for every move, so moves compare.", robot(w=92), "agreed", True),
        ("Robot head · photo", "The real robot; warmer, heavier file.", photo("robot_head", 96), "option", False),
        ("Computer · vector", "The 70s office in one shape.", computer(w=92), "option", False),
        ("Computer · photo", "Cut out from our 4K props.", photo("computer", 96), "option", False),
        ("Floppy · vector", "Second subject, if a move needs a flat card.", floppy(w=88), "alternative", False),
        ("Wordmark", "Where a word reads better than a shape.", wordmark(30), "text", False, True),
    ]
    moves = '<div class="grid">' + "".join(move_card(*s) for s in subj) + "</div>"
    text = f'''<div class="grid g3">
<div class="card"><div class="stage"><div style="font:italic 400 64px 'Instrument Serif';color:{C['cloud']}">Introducing</div></div><div class="meta"><span class="tag">now</span><b>Placeholder words</b><span>"Introducing", "Calm and premium"…</span></div></div>
<div class="card rec"><div class="stage"><div style="font:800 120px/1 'Inter Tight';color:{C['spark']};letter-spacing:-.04em">DNA</div></div><div class="meta"><span class="tag">agreed · default</span><b>DNA</b><span>Every text preset animates DNA: short, so letters, words and lines read in any move.</span></div></div>
<div class="card"><div class="stage">{wordmark(60)}</div><div class="meta"><span class="tag">agreed · longer</span><b>Motion DNA</b><span>For presets that need a phrase: word by word, typing, line masks.</span></div></div></div>'''
    strokes = '<div class="grid g3">' + "".join(
        f'<div class="card{" rec" if i == 0 else ""}"><div class="stage">{f}</div><div class="meta"><span class="tag">{t}</span><b>{n}</b><span>{d}</span></div></div>'
        for i, (f, n, d, t) in enumerate([
            (floppy(True, 180), "Floppy, line art", "Line Draw, Organic Draw and Stroke build draw our floppy.", "recommended"),
            (robot(True, 180), "Robot, line art", "The same rig in one line, for Storybook and hand-drawn moves.", "option"),
            (computer(True, 180), "Computer, line art", "For Tech and the construction lines of Editorial.", "option")])) + "</div>"
    styles = '<div class="styles">' + "".join(scene(*s, I) for s in SCENES) + "</div>"
    techs = '<div class="styles">' + "".join(tech(*t) for t in TECHS) + tech_new_styles(I) + tech_new_sound(I) + "</div>"
    toks = {e["name"]: e for e in json.loads((ROOT / "tokens/superside_motion_tokens.json").read_text(encoding="utf-8"))["easings"]}
    curves = '<div class="grid g3">' + "".join(curve_card(n, toks[n]["bezier"], toks[n]["use"]) for n in ("Land", "Pop", "Whip")) + "</div>"
    nav = "".join(f'<span class="{"on" if i == 1 else ""}">{i:02d} {n}</span>' for i, n in enumerate(INDEX))
    guide = f'''<div class="guide"><div class="gnav"><b>Motion <i>DNA</i> · Library</b><div>{nav}</div><span class="dl">Download ↓</span></div>
<div class="gbody"><div class="gside"><div class="gk">01 · Moves</div><div class="gh">49 moves, 5 energies</div>
<div class="gf">Filter · energy 1-5 · tones · direction</div><div class="gf">Search the library</div></div>
<div class="gcards">{"".join(f'<div class="gc"><div class="gp">{robot(w=104)}</div><div class="gl"><b>{n}</b><span>{e}</span></div></div>' for k, (n, e) in enumerate([("Slide Land", "medium · Land"), ("Scale Pop", "dynamic · Pop"), ("Fade Up", "calm · Settle"), ("Whip Pan", "dynamic · Whip"), ("Rotate Settle", "soft · Nudge"), ("Squash Warp", "explosive · Snap")]))}</div></div>
<div class="gfoot"><span>Land · Stage 1100 ms</span><span>Each card plays its preview, says how to ask for it, and copies the order.</span></div></div>'''
    html = f'''<!doctype html><html><head><meta charset="utf-8"><title>Preview proposals</title><style>
*{{box-sizing:border-box;margin:0}} body{{background:{C['cream']};font-family:'Inter Tight';color:{C['ink']};width:1920px}}
.board{{padding:90px 96px 120px}} .top h1{{font:800 96px/0.95 'Inter Tight';letter-spacing:-.04em}} .top h1 i{{font:italic 400 108px 'Instrument Serif';background:{C['spark']};padding:0 14px}}
.top p{{font:500 26px/1.4 'Inter Tight';max-width:1100px;margin-top:22px;opacity:.85}} .legend{{display:flex;align-items:center;gap:12px;margin-top:22px;font:500 18px 'Inter Tight';color:{C['ink']}}} .legend .status{{margin-left:10px}} .legend .status:first-child{{margin-left:0}}
.steps{{display:flex;gap:16px;margin-top:30px}} .steps span{{font:600 18px 'Inter Tight';border:2px solid {C['ink']};border-radius:999px;padding:10px 20px}}
.steps span.on{{background:{C['ink']};color:{C['spark']}}}
.sec{{margin-top:110px}} .kick{{font:700 18px 'Inter Tight';letter-spacing:.12em;text-transform:uppercase;color:{C['sea']};display:flex;align-items:center;gap:14px}}
.status{{font:700 13px 'Inter Tight';letter-spacing:.08em;padding:6px 12px;border-radius:999px}} .status.agreed{{background:{C['ink']};color:{C['spark']}}} .status.open{{background:{C['coral']};color:{C['ink']}}} .sec h2{{font:800 58px/1 'Inter Tight';letter-spacing:-.03em;margin-top:10px}}
.lede{{font:500 22px/1.45 'Inter Tight';max-width:1150px;margin:16px 0 34px;opacity:.85}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:22px}} .g3{{grid-template-columns:repeat(3,1fr)}}
.card{{background:{C['pine']};border-radius:22px;overflow:hidden;outline:0 solid {C['spark']};display:flex;flex-direction:column}} .card .meta{{flex:1}}   /* the footer fills the card, whatever its neighbours' text */ .card.rec{{outline:5px solid {C['spark']}}}
.stage{{position:relative;aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;overflow:hidden}}
.trail{{position:absolute;left:18%;right:28%;top:50%;height:2px;background:linear-gradient(90deg,transparent,{C['sea']})}}
.meta{{background:{C['cloud']};padding:18px 22px 22px;display:flex;flex-direction:column;gap:6px}} .meta b{{font:700 22px 'Inter Tight'}} .meta span{{font:500 16px/1.35 'Inter Tight';opacity:.75}}
.tag{{align-self:flex-start;font:700 12px 'Inter Tight'!important;letter-spacing:.1em;text-transform:uppercase;background:{C['ink']};color:{C['spark']};padding:5px 10px;border-radius:999px;opacity:1!important}}
.rec .tag{{background:{C['spark']};color:{C['ink']};box-shadow:inset 0 0 0 1.5px {C['ink']}}}
.styles{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}}
.scene{{position:relative;aspect-ratio:16/9;border-radius:22px;overflow:hidden;background:{C['ink']}}} .scene img.bg{{position:absolute;left:0;top:0;width:100%;height:100%;object-fit:cover}}
.sover{{position:absolute}} .pills{{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}}
.pill{{font:700 13px 'Inter Tight';letter-spacing:.06em;text-transform:uppercase;background:{C['spark']};color:{C['ink']};padding:7px 12px;border-radius:999px}}
.pill.dark{{background:{C['ink']};color:{C['spark']};border:1px solid {C['spark']}88}}
.scard{{position:absolute;right:22px;bottom:22px;width:220px;background:{C['cloud']};border-radius:14px;padding:12px 14px;font:500 13px/1.35 'Inter Tight';color:{C['ink']};box-shadow:0 10px 30px #0006}}
.scard span{{display:block;font:700 11px 'Inter Tight';letter-spacing:.1em;text-transform:uppercase;color:{C['sea']};margin-bottom:6px}}
.scene.tech{{height:466px;aspect-ratio:auto}} .tech img.bg{{height:316px}} .band{{position:absolute;left:0;right:0;bottom:0;top:316px;background:{C['ink']};padding:14px 28px}}
.band .ask{{margin-top:6px;font-size:15px}} .band .pill.dark{{text-transform:none;letter-spacing:0}} .band .pills{{margin-top:10px}} .band > div:first-child{{font-size:32px!important}}
.tnum{{position:absolute;left:22px;top:20px;font:italic 400 44px/1 'Instrument Serif';color:{C['spark']};background:{C['ink']}e6;padding:6px 14px 8px;border-radius:14px}}
.ask{{font:500 16px/1.35 'Inter Tight';color:{C['cloud']};opacity:.9;margin-top:8px;max-width:520px}} .style{{height:340px;border-radius:22px;overflow:hidden;display:flex;padding:30px 26px 30px 34px;align-items:center;justify-content:space-between;gap:10px}}
.st-meta{{font:700 13px 'Inter Tight';letter-spacing:.12em;text-transform:uppercase;opacity:.7;margin-bottom:12px}} .st-art{{display:flex;align-items:center;justify-content:center;flex:none}} .st-art img{{display:block}}
.guide{{background:{C['pine']};border-radius:28px;overflow:hidden;color:{C['cloud']}}} .gnav{{display:flex;align-items:center;gap:30px;padding:24px 34px;border-bottom:1px solid {C['sea']}}}
.gnav b{{font:800 22px 'Inter Tight';white-space:nowrap}} .gnav b i{{font:italic 400 25px 'Instrument Serif';color:{C['spark']}}} .gnav div{{display:flex;gap:22px;flex:1;flex-wrap:wrap}} .gnav div span{{font:500 15px 'Inter Tight';opacity:.6;padding-bottom:6px}}
.gnav div span.on{{opacity:1;border-bottom:2px solid {C['spark']}}} .dl{{font:700 15px 'Inter Tight';background:{C['spark']};color:{C['ink']};padding:10px 18px;border-radius:999px;white-space:nowrap}}
.gbody{{display:flex;gap:40px;padding:44px 34px}} .gside{{width:360px;flex:none}} .gk{{font:700 14px 'Inter Tight';letter-spacing:.12em;text-transform:uppercase;color:{C['mint']}}}
.gh{{font:italic 400 52px/1 'Instrument Serif';margin:12px 0 26px}} .gf{{border:1px solid {C['sea']};border-radius:12px;padding:14px 16px;font:500 16px 'Inter Tight';opacity:.75;margin-bottom:12px}}
.gcards{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;flex:1}} .gc{{position:relative;background:{C['ink']};border-radius:16px;overflow:hidden;aspect-ratio:16/9}}
.gc .gl{{position:absolute;left:0;right:0;bottom:0;padding:12px 16px 14px;background:linear-gradient(0deg,{C['ink']} 30%,{C['ink']}00)}}
.gp{{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding-bottom:36px}} .gc b{{display:block;font:700 18px 'Inter Tight'}} .gc span{{font:500 13px 'Inter Tight';color:{C['mint']}}}
.gfoot{{display:flex;justify-content:space-between;padding:18px 34px;border-top:1px solid {C['sea']};font:500 15px 'Inter Tight';opacity:.7}}
</style></head><body><div class="board">
<div class="top"><div class="kick">10 · Preview proposals · 2026-10-26</div><h1>What our previews <i>show</i></h1>
<p>Before we re-render every animation and build the downloadable library, we pick here what each preview shows. Every preview is a 16:9 frame; the green outline marks what was agreed or what we recommend.</p>
<div class="legend"><span class="status agreed">Agreed 26 Oct</span> settled in the meeting <span class="status open">To decide</span> pick one option</div>
<div class="steps"><span class="on">1 · Pick here</span><span>2 · Re-render the animations</span><span>3 · Build the library guide</span></div></div>
{section("1 · Moves · 49 presets, transitions and kit moves", "The robot head replaces the arrow", "One subject for every move, so moves compare side by side. Direction still reads from the ghost trail and from where the robot looks.", moves, "Agreed 26 Oct")}
{section("2 · Text · 11 presets", "The words we animate", "DNA by default; Motion DNA where a preset needs more than one word. Today they play placeholders (“Introducing”).", text, "Agreed 26 Oct")}
{section("3 · Strokes · Line Draw, Organic Draw, Stroke build", "What gets drawn", "Line presets draw a shape: one of ours, in line art.", strokes)}
{section("4 · Curves · 14 curves, 11 loops", "Curves you can see", "The curve in a square graph (time and value both run 0 to 1, so its shape is true) and, beside it, its spacing chart: one dot per even moment, close dots are slow, far apart are fast. Loops play the robot head on their path.", curves)}
{section("5 · Styles · 9", "Styles that look like themselves", "A full-bleed still from our tutorials and teaser, and on top the style's own type, a line and pills that animate in its curve (like the tutorial 09 resizes). Shots with the box and its mark are left out: catalog previews stay neutral.", styles, "Agreed 26 Oct · images to pick")}
{section("6 · Techniques · 13", "One system for every technique", "Each technique keeps its own still on top; below, one band with its number, title, the order to ask and its steps. Styles and Sound pass get new stills (marked).", techs)}
{section("7 · The library guide · one downloadable HTML", "One page to find everything", "Like the deck: the numbered categories on top, a filter column, horizontal cards that play their preview and copy the order. Saved on every machine when the plugin installs.", guide, "Agreed 26 Oct · layout to pick")}
</div></body></html>'''
    html = figma_svg(html)
    (HERE / "proposals.html").write_text(html, encoding="utf-8")
    print(HERE / "proposals.html", round(len(html) / 1e6, 2), "MB")


if __name__ == "__main__":
    build()
