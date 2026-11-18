// Drawing on one cel, pixel by pixel, never smoothed: every operation works on the
// cel's ImageData (RGBA bytes at true size). Colour is [r, g, b, a]; a = 0 erases.

export function hexToRgba(hex) {
  const v = parseInt(hex.slice(1), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255, 255];
}

export const rgbaToHex = (r, g, b) => "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("");

export function setPixel(img, x, y, c) {
  if (x < 0 || y < 0 || x >= img.width || y >= img.height) return;
  img.data.set(c, (y * img.width + x) * 4);
}

export function getPixel(img, x, y) {
  const i = (y * img.width + x) * 4;
  return [...img.data.slice(i, i + 4)];
}

// A square brush of `size` pixels, centred (even sizes lean up and left).
export function dab(img, x, y, c, size = 1) {
  const o = Math.floor((size - 1) / 2);
  for (let dy = 0; dy < size; dy++) for (let dx = 0; dx < size; dx++) setPixel(img, x - o + dx, y - o + dy, c);
}

// Bresenham: the pixels from (x0, y0) to (x1, y1), each one exactly once.
export function line(img, x0, y0, x1, y1, c, size = 1) {
  const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
  let err = dx + dy;
  for (;;) {
    dab(img, x0, y0, c, size);
    if (x0 === x1 && y0 === y1) break;
    const e2 = 2 * err;
    if (e2 >= dy) { err += dy; x0 += sx; }
    if (e2 <= dx) { err += dx; y0 += sy; }
  }
}

export function rect(img, x0, y0, x1, y1, c, filled = false, set = setPixel) {
  const [l, r] = [Math.min(x0, x1), Math.max(x0, x1)], [t, b] = [Math.min(y0, y1), Math.max(y0, y1)];
  for (let y = t; y <= b; y++) {
    for (let x = l; x <= r; x++) {
      if (filled || y === t || y === b || x === l || x === r) set(img, x, y, c);
    }
  }
}

// Flood fill: the area of exactly the clicked colour, 4-connected (diagonals do not leak).
export function fill(img, x, y, c) {
  const { width: w, height: h, data } = img;
  const start = (y * w + x) * 4;
  const target = data.slice(start, start + 4);
  if (target.every((v, k) => v === c[k])) return;
  const same = (i) => data[i] === target[0] && data[i + 1] === target[1] && data[i + 2] === target[2] && data[i + 3] === target[3];
  const stack = [[x, y]];
  while (stack.length) {
    const [px, py] = stack.pop();
    if (px < 0 || py < 0 || px >= w || py >= h) continue;
    const i = (py * w + px) * 4;
    if (!same(i)) continue;
    data.set(c, i);
    stack.push([px + 1, py], [px - 1, py], [px, py + 1], [px, py - 1]);
  }
}

// The cel moved by (dx, dy); what leaves the edge is dropped.
export function shifted(img, dx, dy) {
  const out = new ImageData(img.width, img.height);
  for (let y = 0; y < img.height; y++) {
    const ny = y + dy;
    if (ny < 0 || ny >= img.height) continue;
    for (let x = 0; x < img.width; x++) {
      const nx = x + dx;
      if (nx < 0 || nx >= img.width) continue;
      const i = (y * img.width + x) * 4;
      out.data.set(img.data.subarray(i, i + 4), (ny * img.width + nx) * 4);
    }
  }
  return out;
}
