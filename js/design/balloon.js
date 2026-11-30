// Comic lettering shapes for the "balloon" layer: the browser copy of
// server/forge/design_balloon.py. Both must give the same numbers (same random numbers,
// same order of calls), so a balloon looks the same in the editor and in every export.
// The outline is a list of overlapping closed SVG paths; the renderer strokes each at twice
// the edge width, then fills each on top, so only the outer edge shows.

export const SHAPES = [["speech", "Speech"], ["whisper", "Whisper (dashed)"], ["thought", "Thought"],
  ["shout", "Shout"], ["radio", "Radio / intercom (jagged)"], ["caption", "Caption box"]];
const K = 0.5522847498;
const INNER = { speech: 0.74, whisper: 0.74, thought: 0.62, shout: 0.6, radio: 0.7 };

// mulberry32, as design_balloon.rng
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1) >>> 0;
    t = (((t + (Math.imul(t ^ (t >>> 7), t | 61) >>> 0)) >>> 0) ^ t) >>> 0;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Two decimals, a tie rounded away from zero (as design_balloon.f: toFixed and Python differ on ties).
const f = (v) => {
  const n = Math.floor(Math.abs(v) * 100 + 0.5);
  return `${v < 0 && n ? "-" : ""}${Math.floor(n / 100)}.${String(n % 100).padStart(2, "0")}`;
};

function ellipse(cx, cy, rx, ry) {
  const kx = rx * K, ky = ry * K;
  return `M${f(cx + rx)} ${f(cy)}`
    + `C${f(cx + rx)} ${f(cy + ky)} ${f(cx + kx)} ${f(cy + ry)} ${f(cx)} ${f(cy + ry)}`
    + `C${f(cx - kx)} ${f(cy + ry)} ${f(cx - rx)} ${f(cy + ky)} ${f(cx - rx)} ${f(cy)}`
    + `C${f(cx - rx)} ${f(cy - ky)} ${f(cx - kx)} ${f(cy - ry)} ${f(cx)} ${f(cy - ry)}`
    + `C${f(cx + kx)} ${f(cy - ry)} ${f(cx + rx)} ${f(cy - ky)} ${f(cx + rx)} ${f(cy)}Z`;
}

const polygon = (points) => "M" + points.map(([x, y]) => `${f(x)} ${f(y)}`).join("L") + "Z";
const perimeter = (rx, ry) => Math.PI * (3 * (rx + ry) - Math.sqrt((3 * rx + ry) * (rx + 3 * ry)));

// Linked balloons: "parts" [{text, x, y, w, h}], each another lobe of the same shape joined
// to the one before by a neck, all one outline (design_balloon.py has the same code).
export const MAX_PARTS = 6;
const TOKEN = /[MCLQZ]|-?[0-9]+(?:\.[0-9]+)?/g;

export function shift(d, dx, dy) {
  let out = "", nums = 0, lastNum = false;
  for (const tok of d.match(TOKEN) || []) {
    if (/[A-Z]/.test(tok)) { out += tok; lastNum = false; continue; }
    const v = parseFloat(tok) + (nums % 2 === 0 ? dx : dy);
    nums++;
    out += (lastNum ? " " : "") + f(v);
    lastNum = true;
  }
  return out;
}

export function partLayer(layer, i) {
  const p = layer.parts[i];
  return { ...layer, text: p.text || "", w: +p.w || 1, h: +p.h || 1, tail: null, parts: null, seed: (+(layer.seed ?? 1)) + 7919 * (i + 1) };
}

function neck([ax, ay], [bx, by], width) {
  const length = Math.hypot(bx - ax, by - ay) || 1;
  const nx = -(by - ay) / length * width / 2, ny = (bx - ax) / length * width / 2;
  return polygon([[ax + nx, ay + ny], [bx + nx, by + ny], [bx - nx, by - ny], [ax - nx, ay - ny]]);
}

export function outline(layer) {
  const parts = (layer.parts || []).slice(0, MAX_PARTS);
  const w = Math.max(+layer.w || 0, 1), h = Math.max(+layer.h || 0, 1);
  if (layer.shape === "caption" && parts.length) return captionChain(w, h, parts);
  const pieces = lobe(layer);
  let before = [[w / 2, h / 2], Math.min(w, h)];
  parts.forEach((p, i) => {
    const sub = partLayer(layer, i);
    const px = +p.x || 0, py = +p.y || 0, pw = Math.max(sub.w, 1), ph = Math.max(sub.h, 1);
    const centre = [px + pw / 2, py + ph / 2];
    if (layer.shape !== "caption") pieces.push(neck(before[0], centre, Math.min(before[1], Math.min(pw, ph)) * 0.3));
    for (const d of lobe(sub)) pieces.push(shift(d, px, py));
    before = [centre, Math.min(pw, ph)];
  });
  return pieces;
}

// Linked caption boxes stacked edge to edge with the same left side and width: one rectangle.
function captionChain(w, h, parts) {
  const rects = [[0, 0, w, h]];
  for (const p of parts) {
    const x = +p.x || 0, y = +p.y || 0, pw = Math.max(+p.w || 1, 1), ph = Math.max(+p.h || 1, 1);
    const r = rects[rects.length - 1];
    if (Math.abs(x - r[0]) < 0.01 && Math.abs(pw - r[2]) < 0.01 && r[1] <= y && y <= r[1] + r[3] + 0.01) r[3] = Math.max(r[3], y + ph - r[1]);
    else rects.push([x, y, pw, ph]);
  }
  return rects.map(([x, y, rw, rh]) => polygon([[x, y], [x + rw, y], [x + rw, y + rh], [x, y + rh]]));
}

function lobe(layer) {
  const w = Math.max(+layer.w || 0, 1), h = Math.max(+layer.h || 0, 1);
  const shape = layer.shape || "speech";
  const r = rng(layer.seed ?? 1);
  const cx = w / 2, cy = h / 2, rx = w / 2, ry = h / 2, side = Math.min(w, h);
  const pieces = [];
  const tail = layer.tail;

  if (shape === "caption") return [polygon([[0, 0], [w, 0], [w, h], [0, h]])];

  if (shape === "thought") {
    pieces.push(ellipse(cx, cy, rx * 0.86, ry * 0.86));
    const n = Math.max(8, Math.round(perimeter(rx, ry) / (side * 0.34)));
    for (let i = 0; i < n; i++) {
      const a = 2 * Math.PI * i / n + (r() - 0.5) * 0.25;
      const br = perimeter(rx, ry) / n * (0.6 + r() * 0.15);
      pieces.push(ellipse(cx + rx * 0.82 * Math.cos(a), cy + ry * 0.82 * Math.sin(a), br, br));
    }
    if (tail) {
      const [tx, ty] = tail.map(Number);
      const a = Math.atan2((ty - cy) / ry, (tx - cx) / rx);
      const ex = cx + rx * Math.cos(a), ey = cy + ry * Math.sin(a);
      if (Math.hypot(tx - cx, ty - cy) > Math.hypot(ex - cx, ey - cy)) {
        for (const [t, s] of [[0.3, 0.09], [0.62, 0.065], [0.9, 0.045]]) {
          pieces.push(ellipse(ex + (tx - ex) * t, ey + (ty - ey) * t, side * s, side * s));
        }
      }
    }
    return pieces;
  }

  if (shape === "shout" || shape === "radio") {
    const n = Math.max(10, Math.round(perimeter(rx, ry) / (side * (shape === "shout" ? 0.2 : 0.09))));
    const points = [];
    for (let i = 0; i < 2 * n; i++) {
      let a = Math.PI * i / n, k;
      if (shape === "shout") {
        a += (r() - 0.5) * (Math.PI / n) * 0.6;
        k = i % 2 === 0 ? 0.98 + r() * 0.12 : 0.8;
      } else {
        k = i % 2 === 0 ? 1.0 : 0.9;
      }
      points.push([cx + rx * k * Math.cos(a), cy + ry * k * Math.sin(a)]);
    }
    pieces.push(polygon(points));
  } else {
    pieces.push(ellipse(cx, cy, rx, ry));
  }

  if (tail) {
    const [tx, ty] = tail.map(Number);
    const a = Math.atan2((ty - cy) / ry, (tx - cx) / rx);
    const ex = cx + rx * Math.cos(a), ey = cy + ry * Math.sin(a);
    if (Math.hypot(tx - cx, ty - cy) > Math.hypot(ex - cx, ey - cy) + 2) {
      const spread = 0.22;
      const b1 = [cx + rx * 0.75 * Math.cos(a - spread), cy + ry * 0.75 * Math.sin(a - spread)];
      const b2 = [cx + rx * 0.75 * Math.cos(a + spread), cy + ry * 0.75 * Math.sin(a + spread)];
      const bend = +(layer.tail_bend ?? 0.15);
      const mx = (b1[0] + b2[0]) / 2, my = (b1[1] + b2[1]) / 2;
      const length = Math.hypot(tx - mx, ty - my);
      const nx = -(ty - my) / length, ny = (tx - mx) / length;
      const c1 = [b1[0] + (tx - b1[0]) * 0.55 + nx * length * bend, b1[1] + (ty - b1[1]) * 0.55 + ny * length * bend];
      const c2 = [b2[0] + (tx - b2[0]) * 0.55 + nx * length * bend, b2[1] + (ty - b2[1]) * 0.55 + ny * length * bend];
      pieces.push(`M${f(b1[0])} ${f(b1[1])}Q${f(c1[0])} ${f(c1[1])} ${f(tx)} ${f(ty)}`
        + `Q${f(c2[0])} ${f(c2[1])} ${f(b2[0])} ${f(b2[1])}Z`);
    }
  }
  return pieces;
}

// [x, y, w, h] of the area the words may use.
export function inner(layer) {
  const w = +layer.w || 0, h = +layer.h || 0;
  const shape = layer.shape || "speech";
  if (shape === "caption") {
    const pad = (+layer.size || 12) * 0.4 + +(layer.edge_width ?? 1.5);
    return [pad, pad, Math.max(w - 2 * pad, 1), Math.max(h - 2 * pad, 1)];
  }
  const k = INNER[shape] ?? 0.74;
  return [w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k];
}

// The text layer drawn inside the balloon.
export function words(layer) {
  const [x, y, w, h] = inner(layer);
  return { type: "text", text: layer.text || "", font: layer.font, size: layer.size ?? 12, line: layer.line ?? 1.15,
    spacing: layer.spacing || 0, fill: layer.ink || "#111111", align: layer.align || "centre", x, y, w, h };
}

// The text layers of the balloon and of each linked part, in the balloon's frame.
export function allWords(layer) {
  const out = [words(layer)];
  (layer.parts || []).slice(0, MAX_PARTS).forEach((p, i) => {
    const t = words(partLayer(layer, i));
    out.push({ ...t, x: t.x + (+p.x || 0), y: t.y + (+p.y || 0) });
  });
  return out;
}
