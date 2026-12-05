// Shape tween for the Sprite editor (Motion, "Shape tween"): one cel's shape turns into
// another's over the frames between, the way Flash tweened shapes, kept as pixel art.
//
// Each shape becomes a signed distance field (negative inside, exact Euclidean distances),
// and an in-between frame is where the two fields, mixed by the eased time, are below zero.
// The shapes travel as they turn: each field is shifted so the shape's centre of mass moves
// in a straight line from A's to B's, so two shapes far apart slide into each other instead
// of one shrinking away while the other grows. Every pixel takes the colour of the nearest
// pixel of A until halfway, of B after, so no new colours appear and edges stay crisp.
// At e = 0 the result is exactly A, at e = 1 exactly B.
import * as D from "./doc.js";

const FAR = 1e9;

// One-dimensional squared distance transform (Felzenszwalb and Huttenlocher), keeping for each
// cell the index of the feature it is nearest to: f in, d and at out, n cells.
function edt1(f, n, d, at, v, z) {
  let k = 0;
  v[0] = 0; z[0] = -Infinity; z[1] = Infinity;
  for (let q = 1; q < n; q++) {
    if (f[q] >= FAR) continue;
    if (f[v[0]] >= FAR) { v[0] = q; continue; }   // first real feature replaces an empty start
    let s;
    while (true) {
      const r = v[k];
      s = ((f[q] + q * q) - (f[r] + r * r)) / (2 * q - 2 * r);
      if (s <= z[k] && k > 0) k--; else break;
    }
    k++; v[k] = q; z[k] = s; z[k + 1] = Infinity;
  }
  if (f[v[0]] >= FAR) { for (let q = 0; q < n; q++) { d[q] = FAR; at[q] = -1; } return; }
  k = 0;
  for (let q = 0; q < n; q++) {
    while (z[k + 1] < q) k++;
    d[q] = (q - v[k]) * (q - v[k]) + f[v[k]];
    at[q] = v[k];
  }
}

// Squared distance from every pixel to the nearest pixel where `on` is true, and that pixel's index.
function nearest(on, w, h) {
  const n = Math.max(w, h);
  const f = new Float64Array(n), d = new Float64Array(n), at = new Int32Array(n), v = new Int32Array(n), z = new Float64Array(n + 1);
  const col = new Float64Array(w * h), row = new Int32Array(w * h);   // after the column pass: distance and the feature's row
  for (let x = 0; x < w; x++) {
    for (let y = 0; y < h; y++) f[y] = on[y * w + x] ? 0 : FAR;
    edt1(f, h, d, at, v, z);
    for (let y = 0; y < h; y++) { col[y * w + x] = d[y]; row[y * w + x] = at[y]; }
  }
  const dist = new Float64Array(w * h), idx = new Int32Array(w * h);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) f[x] = col[y * w + x];
    edt1(f, w, d, at, v, z);
    for (let x = 0; x < w; x++) {
      const fx = at[x];
      dist[y * w + x] = d[x];
      idx[y * w + x] = fx < 0 ? -1 : row[y * w + fx] * w + fx;
    }
  }
  return { dist, idx };
}

// A cel read once: its pixels, its signed field, the nearest solid pixel and its centre of mass.
function read(cel) {
  const w = cel.width, h = cel.height;
  const px = D.ctx(cel).getImageData(0, 0, w, h).data;
  const inside = new Uint8Array(w * h), outside = new Uint8Array(w * h);
  let cx = 0, cy = 0, count = 0;
  for (let i = 0; i < w * h; i++) {
    if (px[i * 4 + 3] > 0) { inside[i] = 1; cx += i % w; cy += (i / w) | 0; count++; } else outside[i] = 1;
  }
  const toIn = nearest(inside, w, h), toOut = nearest(outside, w, h);
  const field = new Float64Array(w * h);
  for (let i = 0; i < w * h; i++) {
    field[i] = inside[i] ? -(Math.sqrt(toOut.dist[i]) - 0.5) : Math.sqrt(toIn.dist[i]) - 0.5;
  }
  return { w, h, px, field, near: toIn.idx, count, cx: count ? cx / count : w / 2, cy: count ? cy / count : h / 2 };
}

// The field at (x, y), with the shape shifted by (ox, oy): beyond the cel counts as outside by
// the cel's whole size, so the mix there is decided by the other shape.
function sample(s, x, y, ox, oy) {
  const sx = x - ox, sy = y - oy;
  if (sx < 0 || sy < 0 || sx >= s.w || sy >= s.h) return s.w + s.h;
  return s.field[sy * s.w + sx];
}

// The colour of the solid pixel nearest (x, y) in a shifted shape, as [r, g, b, a].
function colour(s, x, y, ox, oy) {
  const sx = Math.min(s.w - 1, Math.max(0, x - ox)), sy = Math.min(s.h - 1, Math.max(0, y - oy));
  const i = s.near[sy * s.w + sx];
  return i < 0 ? null : [s.px[i * 4], s.px[i * 4 + 1], s.px[i * 4 + 2], s.px[i * 4 + 3]];
}

// tweener(a, b) -> (e) -> a canvas the size of a with the shape e of the way from a to b.
export function tweener(a, b) {
  const A = read(a), B = read(b);
  return (e) => {
    const out = D.canvas(A.w, A.h);
    if (e <= 0 || !B.count) { D.ctx(out).drawImage(a, 0, 0); return out; }
    if (e >= 1 || !A.count) { D.ctx(out).drawImage(b, 0, 0); return out; }
    // where the centre of mass is now, and how far each shape is shifted to sit there
    const mx = A.cx + (B.cx - A.cx) * e, my = A.cy + (B.cy - A.cy) * e;
    const ax = Math.round(mx - A.cx), ay = Math.round(my - A.cy), bx = Math.round(mx - B.cx), by = Math.round(my - B.cy);
    const g = D.ctx(out), img = g.createImageData(A.w, A.h), o = img.data;
    // colours from A until halfway, then from B (the other shape when one has none near)
    const [first, fx, fy, second, sx, sy] = e < 0.5 ? [A, ax, ay, B, bx, by] : [B, bx, by, A, ax, ay];
    for (let y = 0; y < A.h; y++) {
      for (let x = 0; x < A.w; x++) {
        if (sample(A, x, y, ax, ay) * (1 - e) + sample(B, x, y, bx, by) * e >= 0) continue;
        const c = colour(first, x, y, fx, fy) || colour(second, x, y, sx, sy);
        if (!c) continue;
        const i = (y * A.w + x) * 4;
        o[i] = c[0]; o[i + 1] = c[1]; o[i + 2] = c[2]; o[i + 3] = c[3];
      }
    }
    g.putImageData(img, 0, 0);
    return out;
  };
}
