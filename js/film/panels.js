// Comic panels and caption bands in the Video editor: layouts, the panel's box and corners
// under the pointer, and the colours of a band. The drawing itself is engine.js drawClip.

const SMALLEST = 24;   // px: a panel is never dragged smaller than this

// Equal parts of the frame, `gutter` px round the edge and between them.
function grid(doc, cols, rows, gutter) {
  const w = (doc.width - gutter * (cols + 1)) / cols, h = (doc.height - gutter * (rows + 1)) / rows;
  const out = [];
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    out.push({ x: Math.round(gutter + c * (w + gutter)), y: Math.round(gutter + r * (h + gutter)), w: Math.round(w), h: Math.round(h) });
  }
  return out;
}

// name -> its places: [label, box]
export function layouts(doc, gutter) {
  const named = (labels, boxes) => labels.map((l, i) => [l, boxes[i]]);
  return {
    "Whole frame": named(["Whole frame"], grid(doc, 1, 1, gutter)),
    Halves: [...named(["Left half", "Right half"], grid(doc, 2, 1, gutter)), ...named(["Top half", "Bottom half"], grid(doc, 1, 2, gutter))],
    Thirds: named(["Left third", "Middle third", "Right third"], grid(doc, 3, 1, gutter)),
    Quarters: named(["Top left", "Top right", "Bottom left", "Bottom right"], grid(doc, 2, 2, gutter)),
    "Five strips": named(["Strip 1", "Strip 2", "Strip 3", "Strip 4", "Strip 5"], grid(doc, 5, 1, gutter)),
  };
}

export const corners = (p) => [[p.x, p.y], [p.x + p.w, p.y], [p.x + p.w, p.y + p.h], [p.x, p.y + p.h]];

// What of panel p is under (x, y), within `reach` px: {corner: 0-3}, {edge: true} or null.
export function grabAt(p, x, y, reach) {
  const corner = corners(p).findIndex(([a, b]) => Math.abs(a - x) <= reach && Math.abs(b - y) <= reach);
  if (corner >= 0) return { corner };
  const within = x >= p.x - reach && x <= p.x + p.w + reach && y >= p.y - reach && y <= p.y + p.h + reach;
  const deep = x > p.x + reach && x < p.x + p.w - reach && y > p.y + reach && y < p.y + p.h - reach;
  return within && !deep ? { edge: true } : null;
}

// Panel `was` after its corner (or, by its edge, the whole box) is dragged by dx, dy.
export function dragged(was, grab, dx, dy) {
  if (grab.edge) return { x: Math.round(was.x + dx), y: Math.round(was.y + dy), w: was.w, h: was.h };
  const left = grab.corner === 0 || grab.corner === 3, top = grab.corner < 2;
  const w = Math.max(SMALLEST, was.w + (left ? -dx : dx)), h = Math.max(SMALLEST, was.h + (top ? -dy : dy));
  return { x: Math.round(left ? was.x + was.w - w : was.x), y: Math.round(top ? was.y + was.h - h : was.y), w: Math.round(w), h: Math.round(h) };
}

// How big a popping panel is `local` seconds into its clip: it grows a little past its size and
// settles over `pop` seconds, and shrinks away faster at the end.
export function popScale(local, length, pop) {
  if (!pop) return 1;
  const into = local / pop, left = (length - local) / (pop * 0.6);
  if (into < 1) { const u = Math.max(0, into) - 1; return Math.max(0, 1 + 2.7 * u ** 3 + 1.7 * u ** 2); }
  return left < 1 ? 1 - (1 - Math.max(0, left)) ** 2 : 1;
}

// Words that pop in past their size, hold, and snap out: movement for a clip, kept where it is.
export function popMove(clip) {
  const at = { x: clip.from.x, y: clip.from.y, rotate: clip.from.rotate }, size = clip.from.scale || 1;
  const step = Math.min(0.12, clip.length / 6), r = (v) => Math.round(v * 1000) / 1000;
  const point = (scale, opacity) => ({ ...at, scale: r(size * scale), opacity });
  return {
    from: point(0.3, 0), ease: "out",
    path: [{ t: r(step), ...point(1.15, 1), ease: "in-out" }, { t: r(step * 2), ...point(1, 1), ease: "linear" },
      { t: r(clip.length - step), ...point(1, 1), ease: "in" }],
    to: point(0.3, 0),
  };
}

// A band's colour is stored as rgba(); the colour picker takes #rrggbb and the strength apart.
export function bandColour(css) {
  const m = /^rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)(?:[\s,/]+([\d.]+))?\s*\)$/.exec(css || "rgba(0,0,0,0.72)");
  if (!m) return { hex: /^#[0-9a-f]{6}$/i.test(css) ? css : "#000000", strength: 1 };
  return { hex: "#" + m.slice(1, 4).map((v) => (+v).toString(16).padStart(2, "0")).join(""), strength: m[4] === undefined ? 1 : +m[4] };
}

export function toRgba(hex, strength) {
  const v = parseInt(hex.slice(1), 16);
  return `rgba(${v >> 16},${(v >> 8) & 255},${v & 255},${Math.min(1, Math.max(0, strength))})`;
}
