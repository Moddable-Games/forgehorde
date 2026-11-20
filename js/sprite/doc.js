// Sprite documents in the page: the server's JSON (server/forge/sprites.py) turned
// into one canvas per cel, and back. Layers are listed bottom to top; a frame holds
// one cel per layer. Everything is at true pixel size; the editor zooms on screen.

let counter = 0;
export const newId = (prefix) => `${prefix}${Date.now().toString(36)}${(counter++).toString(36)}`;

export function canvas(w, h) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

export const ctx = (c) => c.getContext("2d", { willReadFrequently: true });

// A blank sprite: one layer, one frame, a small starting palette.
export function blank(width = 32, height = 32, name = "Untitled sprite") {
  const layer = { id: newId("l"), name: "Layer 1", visible: true, opacity: 1 };
  return {
    id: null, rev: 0, name, width, height, fps: 8,
    palette: ["#000000", "#ffffff", "#ff8a3d", "#8ab8d8", "#72d394", "#f2c14e", "#ff7468", "#6b5b95"],
    layers: [layer],
    frames: [{ cels: { [layer.id]: canvas(width, height) } }],
    tags: [],   // named frame ranges: {name, from, to} (frame indexes, both included)
    moves: [],  // layer moves (js/sprite/motion.js): settings plus the cels before, to change them later
  };
}

function loadImage(src) {
  return new Promise((ok, fail) => {
    const img = new Image();
    img.onload = () => ok(img);
    img.onerror = () => fail(new Error("could not read a picture"));
    img.src = src;
  });
}

// Server JSON -> document with canvases.
export async function fromJson(d) {
  const frames = [];
  for (const f of d.frames) {
    const cels = {};
    for (const l of d.layers) {
      const c = canvas(d.width, d.height);
      if (f.cels?.[l.id]) ctx(c).drawImage(await loadImage(f.cels[l.id]), 0, 0);
      cels[l.id] = c;
    }
    frames.push(f.ms ? { cels, ms: f.ms } : { cels });
  }
  return { tags: [], moves: [], ...d, frames, sheet: undefined };
}

// A cel is saved only when it has a solid pixel, so empty cels cost nothing.
function used(c) {
  const px = ctx(c).getImageData(0, 0, c.width, c.height).data;
  for (let i = 3; i < px.length; i += 4) if (px[i]) return true;
  return false;
}

// Document -> server JSON, with the flattened sheet (all frames in one row).
export function toJson(doc) {
  const frames = doc.frames.map((f) => ({
    cels: Object.fromEntries(doc.layers.filter((l) => used(f.cels[l.id])).map((l) => [l.id, f.cels[l.id].toDataURL("image/png")])),
    ...(f.ms ? { ms: f.ms } : {}),
  }));
  return {
    id: doc.id || undefined, name: doc.name, width: doc.width, height: doc.height, fps: doc.fps,
    palette: doc.palette, layers: doc.layers, frames, tags: doc.tags || [], moves: doc.moves || [],
    sheet: sheet(doc).toDataURL("image/png"),
  };
}

// One frame with its visible layers composited, at true size.
export function flatten(doc, frame, into = canvas(doc.width, doc.height)) {
  const g = ctx(into);
  g.clearRect(0, 0, into.width, into.height);
  for (const l of doc.layers) {
    if (!l.visible) continue;
    g.globalAlpha = l.opacity;
    g.drawImage(frame.cels[l.id], 0, 0);
  }
  g.globalAlpha = 1;
  return into;
}

export function sheet(doc) {
  const out = canvas(doc.width * doc.frames.length, doc.height);
  doc.frames.forEach((f, i) => ctx(out).drawImage(flatten(doc, f), i * doc.width, 0));
  return out;
}

// ---- importing a picture (a Gallery output or a file) --------------------------
// Pictures from image models are pixel art drawn several screen pixels per art pixel.
// The same steps as the Sprite sheet tool (tools/sprite-sheet/sprite.py): the art's own
// pixel size from where colours change (autocorrelation of the edge profile), a plain
// background keyed out by the border's colour, then each new pixel the most common
// colour among the source pixels it covers.

export function pixelSize(data, w, h, lo = 3, hi = 32) {
  const found = [];
  for (const axis of [0, 1]) {   // 0: changes along x (profile per column), 1: along y
    const n = axis === 0 ? w - 1 : h - 1;
    const profile = new Float64Array(n);
    for (let y = 0; y < h - (axis === 1); y++) {
      for (let x = 0; x < w - (axis === 0); x++) {
        const a = (y * w + x) * 4, b = axis === 0 ? a + 4 : a + w * 4;
        if (data[a + 3] < 128 || data[b + 3] < 128) continue;
        const d = Math.abs(data[a] - data[b]) + Math.abs(data[a + 1] - data[b + 1]) + Math.abs(data[a + 2] - data[b + 2]);
        if (d > 40) profile[axis === 0 ? x : y] += 1;
      }
    }
    const mean = profile.reduce((s, v) => s + v, 0) / n;
    for (let i = 0; i < n; i++) profile[i] -= mean;
    const ac = (lag) => { let s = 0; for (let i = 0; i + lag < n; i++) s += profile[i] * profile[i + lag]; return s; };
    const zero = ac(0);
    if (!zero) continue;
    let best = lo, bestV = -Infinity;
    for (let lag = lo; lag <= Math.min(hi, n - 1); lag++) {
      const v = ac(lag) / zero;
      if (v > bestV) [best, bestV] = [lag, v];
    }
    if (bestV > 0.15) found.push(best);
  }
  return found.length ? found.reduce((s, v) => s + v, 0) / found.length : null;
}

function keyOut(data, w, h, tolerance = 70) {
  const border = [];
  const push = (x, y) => { const i = (y * w + x) * 4; if (data[i + 3] > 250) border.push([data[i], data[i + 1], data[i + 2]]); };
  for (let x = 0; x < w; x++) { push(x, 0); push(x, h - 1); }
  for (let y = 0; y < h; y++) { push(0, y); push(w - 1, y); }
  if (border.length < (w + h)) return;   // the picture already has transparency
  const med = [0, 1, 2].map((k) => border.map((c) => c[k]).sort((a, b) => a - b)[border.length >> 1]);
  for (let i = 0; i < data.length; i += 4) {
    const d = Math.hypot(data[i] - med[0], data[i + 1] - med[1], data[i + 2] - med[2]);
    if (d <= tolerance) data[i + 3] = 0;
  }
}

// A picture into a one-layer sprite at its own pixel size (or `factor` source px per pixel),
// trimmed to what is left once the background is keyed out.
export async function fromPicture(src, name, { factor = null, key = true, maxSide = 256 } = {}) {
  const img = await loadImage(src);
  const w = img.naturalWidth, h = img.naturalHeight;
  const g = ctx(canvas(w, h));
  g.drawImage(img, 0, 0);
  const data = g.getImageData(0, 0, w, h).data;
  if (key) keyOut(data, w, h);
  let f = factor || pixelSize(data, w, h) || 1;
  f = Math.max(f, Math.max(w, h) / maxSide);   // never past the editor's size limit
  const ow = Math.max(1, Math.round(w / f)), oh = Math.max(1, Math.round(h / f));
  const out = canvas(ow, oh);
  const og = ctx(out);
  const outData = og.createImageData(ow, oh);
  const tallies = new Map();
  for (let y = 0; y < h; y++) {
    const oy = Math.min(oh - 1, Math.floor((y * oh) / h));
    for (let x = 0; x < w; x++) {
      const ox = Math.min(ow - 1, Math.floor((x * ow) / w));
      const i = (y * w + x) * 4, cell = oy * ow + ox;
      // colours quantised to 4 bits a channel for the vote; transparent counts as its own colour
      const key = data[i + 3] < 128 ? -1 : ((data[i] >> 4) << 8) | ((data[i + 1] >> 4) << 4) | (data[i + 2] >> 4);
      let t = tallies.get(cell);
      if (!t) tallies.set(cell, (t = new Map()));
      const e = t.get(key) || { n: 0, r: 0, g: 0, b: 0 };
      e.n++; e.r += data[i]; e.g += data[i + 1]; e.b += data[i + 2];
      t.set(key, e);
    }
  }
  for (const [cell, t] of tallies) {
    let best = null, bestKey = 0;
    for (const [k, e] of t) if (!best || e.n > best.n) [best, bestKey] = [e, k];
    if (bestKey === -1) continue;
    const o = cell * 4;
    outData.data.set([best.r / best.n, best.g / best.n, best.b / best.n, 255], o);
  }
  og.putImageData(outData, 0, 0);
  // trimmed to the figure, with a pixel of room round it
  let [x0, y0, x1, y1] = [ow, oh, -1, -1];
  for (let y = 0; y < oh; y++) for (let x = 0; x < ow; x++) {
    if (outData.data[(y * ow + x) * 4 + 3]) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  }
  if (x1 < 0) throw new Error("nothing left after removing the background");
  x0 = Math.max(0, x0 - 1); y0 = Math.max(0, y0 - 1); x1 = Math.min(ow - 1, x1 + 1); y1 = Math.min(oh - 1, y1 + 1);
  const doc = blank(x1 - x0 + 1, y1 - y0 + 1, name);
  ctx(doc.frames[0].cels[doc.layers[0].id]).drawImage(out, -x0, -y0);
  doc.palette = topColours(outData.data, 16);
  return { doc, factor: f };
}

// The most used colours of a picture, for a starting palette.
export function topColours(data, count) {
  const n = new Map();
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 128) continue;
    const k = ((data[i] >> 3) << 10) | ((data[i + 1] >> 3) << 5) | (data[i + 2] >> 3);
    n.set(k, (n.get(k) || 0) + 1);
  }
  const hex = (v) => (v * 8 + 4).toString(16).padStart(2, "0");
  return [...n.entries()].sort((a, b) => b[1] - a[1]).slice(0, count)
    .map(([k]) => `#${hex(k >> 10)}${hex((k >> 5) & 31)}${hex(k & 31)}`);
}

// How long a frame shows: its own time, else the sprite's frame rate.
export const frameMs = (doc, f) => f.ms || Math.round(1000 / (doc.fps || 8));

// A copy of the whole document (canvases copied), for undoing changes to its structure.
export function snapshot(doc) {
  return {
    width: doc.width, height: doc.height, fps: doc.fps, palette: [...doc.palette],
    layers: doc.layers.map((l) => ({ ...l })), tags: (doc.tags || []).map((t) => ({ ...t })),
    moves: (doc.moves || []).map((m) => ({ ...m, before: { ...m.before }, after: { ...m.after } })),
    frames: doc.frames.map((f) => ({ ...(f.ms ? { ms: f.ms } : {}),
      cels: Object.fromEntries(Object.entries(f.cels).map(([k, c]) => [k, copyCanvas(c)])) })),
  };
}

export function restore(doc, snap) {
  Object.assign(doc, snapshot(snap));
}

function copyCanvas(c) {
  const out = canvas(c.width, c.height);
  ctx(out).drawImage(c, 0, 0);
  return out;
}

// A sprite sheet cut into frames: `cols` x `rows` cells, read left to right, top to
// bottom; cells with nothing in them are left out.
export async function fromSheet(src, name, cols, rows) {
  const img = await loadImage(src);
  const w = Math.floor(img.naturalWidth / cols), h = Math.floor(img.naturalHeight / rows);
  if (w < 1 || h < 1 || w > 512 || h > 512) throw new Error(`a frame would be ${w} x ${h} px: frames are 1 to 512 px a side`);
  const doc = blank(w, h, name);
  const lid = doc.layers[0].id;
  doc.frames = [];
  const all = ctx(canvas(img.naturalWidth, img.naturalHeight));
  all.drawImage(img, 0, 0);
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const cell = all.getImageData(c * w, r * h, w, h);
    if (!cell.data.some((v, i) => i % 4 === 3 && v)) continue;
    const cv = canvas(w, h);
    ctx(cv).putImageData(cell, 0, 0);
    doc.frames.push({ cels: { [lid]: cv } });
    if (doc.frames.length === 128) break;
  }
  if (!doc.frames.length) throw new Error("every cell of the sheet is empty");
  doc.palette = topColours(all.getImageData(0, 0, img.naturalWidth, img.naturalHeight).data, 16);
  return doc;
}
