"""Design QA for the HTML pages we make (proposals, the library guide): the rules a designer checks by eye, measured.

  1 contrast   every text vs the WORST part of what is behind it (5th/95th percentile, not the average), WCAG AA
               (4.5, or 3 for 24 px+ / bold 18.6 px+); a text that runs off its panel onto a photo fails here
  2 covered    no text is covered by another box (a card, a pill, a chip) that sits above it
  3 escapes    no text runs outside its card or its panel, and nothing is clipped by its own box
  4 align      texts and blocks stacked in one group share their left edge (±2 px)
  5 visible    every pill, chip and card stands out from what is behind it (luminance ratio ≥ 1.25 at its edge)
  6 centred    a preview's subject sits at the centre of its 16:9 frame (±3 px)
  7 footer     a card's footer reaches the card's bottom (no strip when neighbours' text is longer)
  8 size       a picture subject (icon, cut-out) fills at least 35 % of its preview's height (or 22 % of its width)
  9 people     in a scene with data-faces / data-bodies (subjects.py): no face is cut by the frame or touched by text
               or a .cover shape; the upper half of a body (head, shoulders, hands) is at most 10 % hidden, the whole
               body at most 40 %
 10 overlap    no text touches a picture (icon, cut-out, inset still) or another text in its card; the full-bleed
               background (img.bg, or img.plate for a cell of a grid) and the text's own panel are what it sits on
Faint ghosts (opacity < 0.5, the earlier moments of a move) are left out on purpose.

Usage: python research/library_guide/design_qa.py page.html      (exit 1 when something fails)
Groups: elements with class .sover / .meta / .band are groups for rule 4; .scard .pill .tnum .tag are boxes for 2 and 5.
"""
import io, re, sys, pathlib
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "tools"))
from sound_kit import browser
from playwright.sync_api import sync_playwright

COLLECT = r"""() => {
 const R = el => { const b = el.getBoundingClientRect(); return [b.left + scrollX, b.top + scrollY, b.width, b.height]; };
 const op = el => { let o = 1; for (let e = el; e && e !== document.body; e = e.parentElement) o *= +getComputedStyle(e).opacity; return o; };
 const texts = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
 while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim()) continue; const el = n.parentElement; const r = document.createRange(); r.selectNodeContents(n);
   const cs = getComputedStyle(el); const rects = [...r.getClientRects()].filter(b => b.width > 2 && b.height > 2).map(b => [b.left + scrollX, b.top + scrollY, b.width, b.height]);
   if (!rects.length) continue;
   const card = el.closest('.card,.scene,.style,.gc,.guide'), panel = el.closest('.sover,.band,.meta,.scard,.pill,.tag,.gc,.gnav,.gside');
   texts.push({ t: n.textContent.trim().slice(0, 36), rects, c: (el instanceof SVGElement && cs.fill && cs.fill.startsWith('rgb')) ? cs.fill : cs.color, fs: parseFloat(cs.fontSize), fw: +cs.fontWeight, op: op(el),
     card: card ? R(card) : null, panel: panel ? R(panel) : null, boxId: el.closest('.scard,.pill,.tnum,.tag') ? R(el.closest('.scard,.pill,.tnum,.tag')).join() : '' }); }
 const boxes = [...document.querySelectorAll('.scard,.pill,.tnum,.tag')].filter(b => op(b) > .5).map(b => { const cs = getComputedStyle(b); const bw = parseFloat(cs.borderTopWidth) || 0; const sh = (cs.boxShadow.match(/rgba?\([^)]*\)/) || [''])[0];
   return { r: R(b), bg: cs.backgroundColor, border: bw >= 1 ? cs.borderTopColor : (cs.boxShadow !== 'none' && /inset/.test(cs.boxShadow) ? sh : ''), name: b.className + ' ' + b.textContent.trim().slice(0, 20) }; });
 const groups = [...document.querySelectorAll('.sover,.meta,.band')].map(g => ({ name: g.textContent.trim().slice(0, 24),
   lefts: [...g.children].filter(c => getComputedStyle(c).position !== 'absolute' && c.getBoundingClientRect().width > 0).map(c => { const r = document.createRange(); r.selectNodeContents(c); const rs = [...r.getClientRects()]; return Math.min(...rs.map(b => b.left), c.getBoundingClientRect().left); }) }));
 const stages = [...document.querySelectorAll('.stage')].map(st => { const s = st.getBoundingClientRect(); let L = 1e9, Rr = -1e9, T = 1e9, B = -1e9;
   for (const c of st.querySelectorAll(':scope > *')) { if (c.classList.contains('trail')) continue; const b = c.getBoundingClientRect(); L = Math.min(L, b.left); Rr = Math.max(Rr, b.right); T = Math.min(T, b.top); B = Math.max(B, b.bottom); }
   return { dx: (L + Rr) / 2 - (s.left + s.width / 2), dy: (T + B) / 2 - (s.top + s.height / 2), y: s.top + scrollY }; });
 const clipped = [...document.querySelectorAll('.card *, .scene *, .guide *')].filter(e => e.children.length === 0 && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible').map(e => e.textContent.trim().slice(0, 30));
 const small = [...document.querySelectorAll('.stage, .gp')].map(st => { const f = st.getBoundingClientRect(); const pics = [...st.querySelectorAll(':scope > svg, :scope > img, :scope > div > svg, :scope > div > img')];
   if (!pics.length) return null; const h = Math.max(...pics.map(e => e.getBoundingClientRect().height)), w = Math.max(...pics.map(e => e.getBoundingClientRect().width));
   return [h / f.height, f.top + scrollY, w / f.width]; }).filter(x => x && x[0] < .35 && x[2] < .22);   // a long thin subject (an arrow) passes on width
 const strips = [...document.querySelectorAll('.card')].map(c => { const m = c.querySelector('.meta'); return m ? [c.getBoundingClientRect().bottom - m.getBoundingClientRect().bottom, (m.textContent || '').trim().slice(0, 24), c.getBoundingClientRect().top + scrollY] : [0]; }).filter(x => x[0] > 1);
 const people = [...document.querySelectorAll('.scene[data-faces]')].map(sc => { const s = sc.getBoundingClientRect();
   const box = f => [s.left + f[0] * s.width, s.top + f[1] * s.height, f[2] * s.width, f[3] * s.height];
   const hide = [...sc.querySelectorAll('.cover')].map(e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; });
   for (const e of sc.querySelectorAll('.sover *')) { if (e.children.length) continue; const r = document.createRange(); r.selectNodeContents(e);
     for (const b of r.getClientRects()) hide.push([b.left, b.top, b.width, b.height]); for (const b of [e.getBoundingClientRect()]) if (e.classList.contains('pill')) hide.push([b.left, b.top, b.width, b.height]); }
   return { name: (sc.querySelector('.sover') || sc).textContent.trim().slice(0, 16), y: s.top + scrollY, frame: [s.left, s.top, s.width, s.height],
     faces: JSON.parse(sc.dataset.faces).map(box), bodies: JSON.parse(sc.dataset.bodies).map(box), hide }; });
 const overlap = [];
 for (const card of document.querySelectorAll('.scene, .card, .gc')) {
   const pics = [...card.querySelectorAll('img:not(.bg):not(.plate), svg:not(.cover)')].filter(e => !e.closest('svg') || e.tagName === 'svg').filter(e => !e.parentElement.closest('svg')).filter(e => op(e) >= .5);
   const words = []; const w = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
   while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim() || n.parentElement.closest('svg') || op(n.parentElement) < .5) continue; const r = document.createRange(); r.selectNodeContents(n);
     for (const b of r.getClientRects()) if (b.width > 2) words.push({ t: n.textContent.trim().slice(0, 24), b, el: n.parentElement }); }
   for (const a of words) {
     for (const p of pics) { const b = p.getBoundingClientRect(); if (p.contains(a.el)) continue;
       const x = Math.min(a.b.right, b.right) - Math.max(a.b.left, b.left), y = Math.min(a.b.bottom, b.bottom) - Math.max(a.b.top, b.top);
       if (x > 2 && y > 2) overlap.push([a.t, 'a picture', a.b.top + scrollY]); }
     for (const c of words) { if (c === a || c.el === a.el) continue;
       const x = Math.min(a.b.right, c.b.right) - Math.max(a.b.left, c.b.left), y = Math.min(a.b.bottom, c.b.bottom) - Math.max(a.b.top, c.b.top);
       if (x > 6 && y > 4) overlap.push([a.t, 'text: ' + c.t, a.b.top + scrollY]); } } }
 return { texts, boxes, groups, stages, clipped, strips, small, people, overlap }; }"""


def lum(c):
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4); return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def rgb(s):
    m = [float(v) for v in re.findall(r'[\d.]+', s)]; return np.array(m[:3]) / 255, (m[3] if len(m) > 3 else 1)


def inter(a, b):
    return max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def qa(url):
    with sync_playwright() as p:
        br = browser(p); pg = br.new_page(viewport={"width": 1920, "height": 1080}); pg.goto(url); pg.wait_for_timeout(1500)
        d = pg.evaluate(COLLECT)
        pg.add_style_tag(content="*{color:transparent!important;text-shadow:none!important} svg text{fill:transparent!important}")
        bgtext = np.asarray(Image.open(io.BytesIO(pg.screenshot(full_page=True))).convert("RGB")).astype(float) / 255
        pg.add_style_tag(content=".scard,.pill,.tnum,.tag{visibility:hidden!important}")
        bgbox = np.asarray(Image.open(io.BytesIO(pg.screenshot(full_page=True))).convert("RGB")).astype(float) / 255
        br.close()
    out = []
    for t in d["texts"]:
        if t["op"] < 0.5: continue   # ghosts
        col, a = rgb(t["c"]); a *= t["op"]; big = t["fs"] >= 24 or (t["fs"] >= 18.6 and t["fw"] >= 700); need = 3 if big else 4.5
        for (x, y, w, h) in t["rects"]:
            reg = bgtext[int(y):int(y + h), int(x):int(x + w)].reshape(-1, 3)
            if not len(reg): continue
            L = lum(reg); worst = 1e9
            for q in ((10, 50, 90) if big else (5, 50, 95)):   # the dark, typical and light parts behind the text
                bgc = reg[np.argsort(L)[min(len(L) - 1, int(len(L) * q / 100))]]; eff = col * a + bgc * (1 - a)
                Lt, Lb = lum(eff[None])[0], lum(bgc[None])[0]; worst = min(worst, (max(Lt, Lb) + .05) / (min(Lt, Lb) + .05))
            if worst < need: out.append(("1 contrast", f"{worst:.2f} < {need}", t["t"], int(y)))
            for b in d["boxes"]:   # 2: a box above a text it does not contain
                if b["r"] and ",".join(map(str, b["r"])) != t["boxId"] and inter((x, y, w, h), b["r"]) > 0.15 * w * h:
                    out.append(("2 covered", b["name"][:28], t["t"], int(y)))
            for k, box in (("card", t["card"]), ("panel", t["panel"])):   # 3: inside its card and its panel
                slack = 0.2 * h if k == "panel" else 1   # a line-height under 1 lets glyph boxes poke out of their block
                if box and (x < box[0] - 1 or x + w > box[0] + box[2] + 1 or y < box[1] - slack or y + h > box[1] + box[3] + slack):
                    out.append(("3 escapes", k, t["t"], int(y)))
    for g in d["groups"]:   # 4
        if len(g["lefts"]) > 1 and max(g["lefts"]) - min(g["lefts"]) > 2:
            out.append(("4 align", f"left edges differ by {max(g['lefts']) - min(g['lefts']):.0f} px", g["name"], 0))
    for b in d["boxes"]:   # 5: the box against the ring just outside it (its fill, or its border when it has one)
        if b["name"].startswith("tnum"): continue   # a backing for a number whose own contrast rule 1 checks
        x, y, w, h = map(int, b["r"]); col, a = rgb(b["bg"])
        if a < 0.05: continue
        ring = np.concatenate([bgbox[max(0, y - 4):y, x:x + w].reshape(-1, 3), bgbox[y + h:y + h + 4, x:x + w].reshape(-1, 3),
                               bgbox[y:y + h, max(0, x - 4):x].reshape(-1, 3), bgbox[y:y + h, x + w:x + w + 4].reshape(-1, 3)])
        if not len(ring): continue
        Lb, Lr = lum((col * a + np.median(ring, 0) * (1 - a))[None])[0], np.median(lum(ring))
        r = (max(Lb, Lr) + .05) / (min(Lb, Lr) + .05)
        if r < 1.25 and b["border"]:
            bc, ba = rgb(b["border"]); Lc = lum((bc * ba + np.median(ring, 0) * (1 - ba))[None])[0]; r = max(r, (max(Lc, Lr) + .05) / (min(Lc, Lr) + .05))
        if r < 1.25: out.append(("5 visible", f"{r:.2f} against its background", b["name"][:28], y))
    for s in d["stages"]:   # 6
        if abs(s["dx"]) > 3 or abs(s["dy"]) > 3: out.append(("6 centred", f"off by {s['dx']:.0f}, {s['dy']:.0f} px", "preview", int(s["y"])))
    for c in d["clipped"]: out.append(("3 escapes", "clipped by its own box", c, 0))
    for r, y, _ in d["small"]: out.append(("8 size", f"subject is {r * 100:.0f} % of its frame's height", "preview", int(y)))
    for sc in d["people"]:   # 9
        fx, fy, fw, fh = sc["frame"]
        for f in sc["faces"]:
            if f[0] < fx - 1 or f[1] < fy - 1 or f[0] + f[2] > fx + fw + 1 or f[1] + f[3] > fy + fh + 1: out.append(("9 people", "a face is cut by the frame", sc["name"], int(sc["y"])))
            elif any(inter(f, h) > .02 * f[2] * f[3] for h in sc["hide"]): out.append(("9 people", "a face is covered", sc["name"], int(sc["y"])))
        for bd in sc["bodies"]:
            for part, lim in (([bd[0], bd[1], bd[2], bd[3] / 2], .10), (bd, .40)):
                vis = [max(part[0], fx), max(part[1], fy)]; vis += [min(part[0] + part[2], fx + fw) - vis[0], min(part[1] + part[3], fy + fh) - vis[1]]
                if vis[2] <= 0 or vis[3] <= 0: continue
                m = np.zeros((int(vis[3]) + 1, int(vis[2]) + 1), bool)   # the union of what hides it
                for h in sc["hide"]:
                    x0, y0 = int(max(h[0], vis[0]) - vis[0]), int(max(h[1], vis[1]) - vis[1]); x1, y1 = int(min(h[0] + h[2], vis[0] + vis[2]) - vis[0]), int(min(h[1] + h[3], vis[1] + vis[3]) - vis[1])
                    if x1 > x0 and y1 > y0: m[y0:y1, x0:x1] = True
                if m.mean() > lim: out.append(("9 people", f"{'upper body' if lim < .2 else 'a body'} {m.mean() * 100:.0f} % hidden", sc["name"], int(sc["y"])))
    for name, what, y in d["overlap"]: out.append(("10 overlap", what[:34], name, int(y)))   # 10
    for g, name, y in d["strips"]: out.append(("7 footer", f"{g:.0f} px strip under the footer", name, int(y)))
    seen, uniq = set(), []
    for o in out:
        if (o[0], o[2]) not in seen: seen.add((o[0], o[2])); uniq.append(o)
    return uniq


if __name__ == "__main__":
    src = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else pathlib.Path(__file__).with_name("proposals.html")
    res = qa("file:///" + str(src).replace("\\", "/").replace(" ", "%20"))
    for r in sorted(res, key=lambda r: (r[0], r[3])): print(f"{r[0]:<11} {r[1]:<34} {r[2]!r} @ y={r[3]}")
    print(f"{len(res)} problem(s)"); sys.exit(1 if res else 0)
