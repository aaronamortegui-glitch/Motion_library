// Shared helpers for the "Victor's logic" satire graphics (cv_*.html). 1080x1920, reel safe area:
// text between 220 px from the top and 1500 px, 100 px from the sides. Facts come from the FDA label of
// onabotulinumtoxinA (2019) and the PREEMPT trials; every number on screen is sourced in D:\minimax\consejos_victor\GUION.md.
const { T, seg, k, clamp, lerp } = MDNA, C = T.color;
const W = 1080, H = 1920, SIDE = 110;
const RED = "#FF4F4F";

function wrap(D, s, size, weight, maxW, fam) {
  const words = s.split(" "), lines = []; let cur = "";
  for (const w of words) { const t = cur ? cur + " " + w : w; if (D.width(t, size, weight, fam) > maxW && cur) { lines.push(cur); cur = w; } else cur = t; }
  if (cur) lines.push(cur); return lines;
}
// text block that rises in line by line from t0 (Land), returns the y below the last line
function block(D, t, t0, s, x, y, size, col, weight = 700, maxW = W - 2 * SIDE, align = "left", fam = T.font.ui, lead = 1.18) {
  const lines = wrap(D, s, size, weight, maxW, fam);
  lines.forEach((ln, i) => { const p = seg(t, t0 + i * 0.08, t0 + i * 0.08 + 0.47, "Land");
    D.alpha(p, () => D.txt(ln, x, y + i * size * lead + (1 - p) * 40, size, col, weight, fam, align, -size * 0.01, "top")); });
  return y + lines.length * size * lead;
}
// typewriter of a quote (chars appear from t0 to t1)
function typed(D, t, t0, t1, s, x, y, size, col, maxW, fam = T.font.display) {
  const n = Math.round(s.length * clamp((t - t0) / (t1 - t0)));
  const lines = wrap(D, s, size, 400, maxW, fam); let left = n;   // lines from the full quote, so words never jump lines while typing
  lines.forEach((ln, i) => { const part = ln.slice(0, Math.max(0, left)); left -= ln.length + 1;
    D.txt(part, x, y + i * size * 1.12, size, col, 400, fam, "left", 0, "top"); });
  return y + lines.length * size * 1.12;
}
// rubber stamp: drops in big and rotated, lands with Pop
function stamp(D, t, t0, s, x, y, size, col, rot = -0.14) {
  if (t < t0) return; const p = seg(t, t0, t0 + 0.3, "Pop"), sc = lerp(2.2, 1, p);
  D.alpha(clamp((t - t0) / 0.12), () => D.at(x, y, sc, rot, () => {
    const w = D.width(s, size, 900) + size * 0.7, h = size * 1.25;
    D.g.lineWidth = size * 0.09; D.g.strokeStyle = col; D.rr(-w / 2, -h / 2, w, h, size * 0.12); D.g.stroke();
    D.txt(s, 0, 4, size, col, 900, T.font.ui, "center", size * 0.06); }));
}
function bg(D, t, col = C.ink) { D.bg(col); MDNA.glow(D.g, W * 0.8, H * 0.15, 900, C.sea, 0.55); }
function foot(D, t, s, t0 = 0.4) { D.alpha(seg(t, t0, t0 + 0.5), () => D.txt(s, SIDE, 1450, 26, "rgba(247,249,242,0.6)", 500, T.font.ui, "left", 0, "top")); }
