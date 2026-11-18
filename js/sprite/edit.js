// The Sprite editor's pixel operations beyond plain drawing: selections (a mask of the
// cel's pixels), what a selection does (lift, clear, copy), transforms (flip, rotate,
// resize, scale, crop), ellipses, shading and palette files. Everything works on
// ImageData at true size; masks are Uint8Array(width * height), 1 = selected.

// ---- selections ---------------------------------------------------------------------

export const emptyMask = (w, h) => new Uint8Array(w * h);

export function rectMask(w, h, x0, y0, x1, y1) {
  const m = emptyMask(w, h);
  const [l, r] = [Math.max(0, Math.min(x0, x1)), Math.min(w - 1, Math.max(x0, x1))];
  const [t, b] = [Math.max(0, Math.min(y0, y1)), Math.min(h - 1, Math.max(y0, y1))];
  for (let y = t; y <= b; y++) m.fill(1, y * w + l, y * w + r + 1);
  return m;
}

// A lasso: the pixels whose centres lie inside the drawn outline (even-odd rule).
export function polygonMask(w, h, points) {
  const m = emptyMask(w, h);
  if (points.length < 3) return m;
  for (let y = 0; y < h; y++) {
    const cy = y + 0.5, xs = [];
    for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
      const [xi, yi] = points[i], [xj, yj] = points[j];
      if ((yi + 0.5 > cy) !== (yj + 0.5 > cy)) xs.push(xi + 0.5 + ((cy - yi - 0.5) * (xj - xi)) / (yj - yi));
    }
    xs.sort((a, b) => a - b);
    for (let k = 0; k + 1 < xs.length; k += 2) {
      for (let x = Math.max(0, Math.ceil(xs[k] - 0.5)); x < Math.min(w, Math.ceil(xs[k + 1] - 0.5)); x++) m[y * w + x] = 1;
    }
  }
  for (const [x, y] of points) if (x >= 0 && y >= 0 && x < w && y < h) m[y * w + x] = 1;   // the outline itself
  return m;
}

// Magic wand: the area of the clicked colour (4-connected), or every pixel of it with `global`.
export function wandMask(img, x, y, global = false, tolerance = 0) {
  const { width: w, height: h, data } = img, m = emptyMask(w, h);
  if (x < 0 || y < 0 || x >= w || y >= h) return m;
  const s = (y * w + x) * 4, t = data.slice(s, s + 4);
  const like = (i) => (t[3] === 0 && data[i + 3] === 0)
    || (Math.abs(data[i] - t[0]) + Math.abs(data[i + 1] - t[1]) + Math.abs(data[i + 2] - t[2]) + Math.abs(data[i + 3] - t[3]) <= tolerance);
  if (global) {
    for (let p = 0; p < w * h; p++) if (like(p * 4)) m[p] = 1;
    return m;
  }
  const stack = [[x, y]];
  while (stack.length) {
    const [px, py] = stack.pop();
    if (px < 0 || py < 0 || px >= w || py >= h) continue;
    const p = py * w + px;
    if (m[p] || !like(p * 4)) continue;
    m[p] = 1;
    stack.push([px + 1, py], [px - 1, py], [px, py + 1], [px, py - 1]);
  }
  return m;
}

export function combine(a, b, how) {   // "add" (shift), "subtract" (alt), else b
  if (!a || !how) return b;
  const out = new Uint8Array(a);
  for (let i = 0; i < b.length; i++) if (b[i]) out[i] = how === "add" ? 1 : 0;
  return out;
}

export function bounds(m, w, h) {
  let [x0, y0, x1, y1] = [w, h, -1, -1];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (m[y * w + x]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  }
  return x1 < 0 ? null : { x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1 };
}

export const any = (m) => !!m && m.some((v) => v);

// The selected pixels as their own picture (bounds-sized), the rest transparent.
export function cut(img, m) {
  const b = bounds(m, img.width, img.height);
  if (!b) return null;
  const out = new ImageData(b.w, b.h);
  for (let y = 0; y < b.h; y++) for (let x = 0; x < b.w; x++) {
    const p = (y + b.y) * img.width + x + b.x;
    if (m[p]) out.data.set(img.data.subarray(p * 4, p * 4 + 4), (y * b.w + x) * 4);
  }
  return { pixels: out, x: b.x, y: b.y };
}

export function clear(img, m) {
  for (let p = 0; p < m.length; p++) if (m[p]) img.data.fill(0, p * 4, p * 4 + 4);
}

// `piece` drawn onto `img` at (x, y): its solid pixels replace what is under them.
export function stamp(img, piece, x, y) {
  for (let py = 0; py < piece.height; py++) for (let px = 0; px < piece.width; px++) {
    const tx = x + px, ty = y + py;
    if (tx < 0 || ty < 0 || tx >= img.width || ty >= img.height) continue;
    const i = (py * piece.width + px) * 4;
    if (piece.data[i + 3]) img.data.set(piece.data.subarray(i, i + 4), (ty * img.width + tx) * 4);
  }
}

// The mask of a piece's solid pixels placed at (x, y).
export function pieceMask(w, h, piece, x, y) {
  const m = emptyMask(w, h);
  for (let py = 0; py < piece.height; py++) for (let px = 0; px < piece.width; px++) {
    const tx = x + px, ty = y + py;
    if (tx >= 0 && ty >= 0 && tx < w && ty < h && piece.data[(py * piece.width + px) * 4 + 3]) m[ty * w + tx] = 1;
  }
  return m;
}

// Drawing kept inside the selection: pixels outside it go back to `before`.
export function keepInside(work, before, m) {
  for (let p = 0; p < m.length; p++) if (!m[p]) work.data.set(before.data.subarray(p * 4, p * 4 + 4), p * 4);
}

// The selection's edge as unit segments (for marching ants): [x0, y0, x1, y1] in pixels.
export function outline(m, w, h) {
  const seg = [], at = (x, y) => x >= 0 && y >= 0 && x < w && y < h && m[y * w + x];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (!m[y * w + x]) continue;
    if (!at(x, y - 1)) seg.push([x, y, x + 1, y]);
    if (!at(x, y + 1)) seg.push([x, y + 1, x + 1, y + 1]);
    if (!at(x - 1, y)) seg.push([x, y, x, y + 1]);
    if (!at(x + 1, y)) seg.push([x + 1, y, x + 1, y + 1]);
  }
  return seg;
}

// ---- transforms -----------------------------------------------------------------------

export function flip(img, horizontal) {
  const { width: w, height: h } = img, out = new ImageData(w, h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const sx = horizontal ? w - 1 - x : x, sy = horizontal ? y : h - 1 - y;
    out.data.set(img.data.subarray((sy * w + sx) * 4, (sy * w + sx) * 4 + 4), (y * w + x) * 4);
  }
  return out;
}

// A quarter turn (clockwise unless `left`): the result is h x w.
export function rotate(img, left = false) {
  const { width: w, height: h } = img, out = new ImageData(h, w);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const nx = left ? y : h - 1 - y, ny = left ? w - 1 - x : x;
    out.data.set(img.data.subarray((y * w + x) * 4, (y * w + x) * 4 + 4), (ny * h + nx) * 4);
  }
  return out;
}

// Nearest-neighbour scale to w x h (pixel art stays hard-edged).
export function scale(img, w, h) {
  const out = new ImageData(w, h);
  for (let y = 0; y < h; y++) {
    const sy = Math.min(img.height - 1, Math.floor((y * img.height) / h));
    for (let x = 0; x < w; x++) {
      const sx = Math.min(img.width - 1, Math.floor((x * img.width) / w));
      out.data.set(img.data.subarray((sy * img.width + sx) * 4, (sy * img.width + sx) * 4 + 4), (y * w + x) * 4);
    }
  }
  return out;
}

// The picture moved onto a w x h canvas at (dx, dy) (resize canvas, crop).
export function reframe(img, w, h, dx, dy) {
  const out = new ImageData(w, h);
  stampAll(out, img, dx, dy);
  return out;
}

function stampAll(out, img, dx, dy) {
  for (let y = 0; y < img.height; y++) {
    const ty = y + dy;
    if (ty < 0 || ty >= out.height) continue;
    for (let x = 0; x < img.width; x++) {
      const tx = x + dx;
      if (tx < 0 || tx >= out.width) continue;
      out.data.set(img.data.subarray((y * img.width + x) * 4, (y * img.width + x) * 4 + 4), (ty * out.width + tx) * 4);
    }
  }
}

// The box round every solid pixel of several pictures (trim), or null when all are empty.
export function contentBounds(imgs) {
  let [x0, y0, x1, y1] = [Infinity, Infinity, -1, -1];
  for (const img of imgs) for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++) {
    if (img.data[(y * img.width + x) * 4 + 3]) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  }
  return x1 < 0 ? null : { x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1 };
}

// ---- shapes and shading -----------------------------------------------------------------

// The ellipse inside the box (x0, y0)-(x1, y1), outline or filled, pixel by pixel.
export function ellipse(img, x0, y0, x1, y1, c, filled, set) {
  const [l, r] = [Math.min(x0, x1), Math.max(x0, x1)], [t, b] = [Math.min(y0, y1), Math.max(y0, y1)];
  const cx = (l + r) / 2, cy = (t + b) / 2, rx = (r - l) / 2 + 0.5, ry = (b - t) / 2 + 0.5;
  const inside = (x, y) => ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1;
  for (let y = t; y <= b; y++) for (let x = l; x <= r; x++) {
    if (!inside(x, y)) continue;
    if (filled || !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y - 1) || !inside(x, y + 1)) set(img, x, y, c);
  }
}

// One pixel a step lighter or darker (towards white or black), alpha kept.
export function shade(img, x, y, darker, amount = 0.12) {
  if (x < 0 || y < 0 || x >= img.width || y >= img.height) return;
  const i = (y * img.width + x) * 4;
  if (!img.data[i + 3]) return;
  for (let k = 0; k < 3; k++) {
    const v = img.data[i + k];
    img.data[i + k] = darker ? Math.round(v * (1 - amount)) : Math.round(v + (255 - v) * amount);
  }
}

export function replaceColour(img, from, to) {
  let n = 0;
  for (let i = 0; i < img.data.length; i += 4) {
    if (img.data[i + 3] && img.data[i] === from[0] && img.data[i + 1] === from[1] && img.data[i + 2] === from[2]) {
      img.data[i] = to[0]; img.data[i + 1] = to[1]; img.data[i + 2] = to[2];
      n++;
    }
  }
  return n;
}

// ---- palette files ---------------------------------------------------------------------

// GIMP .gpl, Lospec .hex (one rrggbb a line), or any text of #rrggbb colours.
export function readPalette(text) {
  const out = [];
  const add = (r, g, b) => { const hex = "#" + [r, g, b].map((v) => (+v).toString(16).padStart(2, "0")).join(""); if (!out.includes(hex)) out.push(hex); };
  if (/^GIMP Palette/i.test(text.trim())) {
    for (const line of text.split(/\r?\n/)) {
      const m = line.match(/^\s*(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})/);
      if (m) add(m[1], m[2], m[3]);
    }
  } else {
    for (const m of text.matchAll(/#?\b([0-9a-fA-F]{6})\b/g)) {
      const v = parseInt(m[1], 16);
      add((v >> 16) & 255, (v >> 8) & 255, v & 255);
    }
  }
  return out.slice(0, 256);
}

export function writeGpl(name, palette) {
  return [`GIMP Palette`, `Name: ${name}`, `Columns: 8`, `#`,
    ...palette.map((hex) => {
      const v = parseInt(hex.slice(1), 16);
      return `${String((v >> 16) & 255).padStart(3)} ${String((v >> 8) & 255).padStart(3)} ${String(v & 255).padStart(3)}\t${hex}`;
    })].join("\n") + "\n";
}
