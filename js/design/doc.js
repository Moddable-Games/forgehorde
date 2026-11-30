// The Design editor's document (server/forge/designs.py has the full schema): pages in
// points, layers bottom to top, each a box (x, y, w, h, rotate) with opacity, blend and
// effects. Helpers here are plain data: no drawing, no DOM.

export const uid = () => Math.random().toString(16).slice(2, 10);
export const clone = (o) => JSON.parse(JSON.stringify(o));

export const BLENDS = ["normal", "multiply", "screen", "overlay", "darken", "lighten", "color-dodge", "color-burn",
  "hard-light", "soft-light", "difference", "exclusion", "hue", "saturation", "color", "luminosity"];
export const BLEND_LABEL = { "color-dodge": "colour dodge", "color-burn": "colour burn", color: "colour" };
export const DEFAULT_FONT = "InstrumentSans-Regular";

// "job:<job>/<file>" -> /api/outputs/<job>/<file>; "upload:<id>" -> /api/uploads/<id>
export function urlOf(src) {
  if (src.startsWith("job:")) return "/api/outputs/" + src.slice(4).split("/").map(encodeURIComponent).join("/");
  return "/api/uploads/" + encodeURIComponent(src.slice(7));
}
export const srcOf = (job, file) => `job:${job}/${file}`;

export function blankPage(preset, presets) {
  const p = preset || presets.presets[0];
  return {
    id: uid(), name: p.name, width: p.width, height: p.height, print: !!p.print,
    bleed: p.print ? presets.bleed : 0, background: "#ffffff", layers: [],
  };
}

export function blank(preset, presets) {
  return { id: null, rev: 0, name: "Untitled design", colours: [], pages: [blankPage(preset, presets)] };
}

export function fromJson(d) {
  const doc = clone(d);
  doc.pages ||= [];
  doc.colours ||= [];
  for (const pg of doc.pages) pg.layers ||= [];
  return doc;
}

export function toJson(doc) {
  const out = clone(doc);
  delete out.updated;
  return out;
}

// Every layer of a list, groups' children included, in drawing order.
export function* walk(layers) {
  for (const l of layers || []) {
    yield l;
    if (l.type === "group") yield* walk(l.layers);
  }
}

// [list holding it, index] for a layer id.
export function locate(layers, id) {
  for (let i = 0; i < layers.length; i++) {
    if (layers[i].id === id) return [layers, i];
    if (layers[i].type === "group") {
      const got = locate(layers[i].layers || [], id);
      if (got) return got;
    }
  }
  return null;
}

export const find = (page, id) => { const got = id && locate(page.layers, id); return got ? got[0][got[1]] : null; };

// The box of a group: its children's boxes together (groups keep page coordinates).
export function groupBox(g) {
  let l = Infinity, t = Infinity, r = -Infinity, b = -Infinity;
  for (const c of walk(g.layers)) {
    if (c.type === "group") continue;
    l = Math.min(l, c.x); t = Math.min(t, c.y); r = Math.max(r, c.x + c.w); b = Math.max(b, c.y + c.h);
  }
  return l === Infinity ? { x: 0, y: 0, w: 0, h: 0 } : { x: l, y: t, w: r - l, h: b - t };
}

// Move a layer (a group moves its children).
export function shift(layer, dx, dy) {
  if (layer.type === "group") for (const c of layer.layers || []) shift(c, dx, dy);
  else { layer.x += dx; layer.y += dy; }
}

export function newLayer(type, page, extra = {}) {
  const W = page.width, H = page.height;
  const base = { id: uid(), type, name: "", hidden: false, locked: false, rotate: 0, opacity: 1, blend: "normal", effects: [] };
  if (type === "text") {
    const size = Math.round(Math.min(W, H) / 12);
    return { ...base, name: "Text", text: "Your words here", font: DEFAULT_FONT, size, fill: "#111111", align: "left",
      line: 1.2, spacing: 0, x: W * 0.1, y: H * 0.1, w: W * 0.8, h: size * 1.2, ...extra };
  }
  if (type === "shape") {
    const side = Math.min(W, H) / 3;
    return { ...base, name: extra.shape === "ellipse" ? "Ellipse" : extra.shape === "line" ? "Line" : "Rectangle",
      shape: "rect", fill: "#ff7a1a", stroke: null, stroke_width: 0, radius: 0,
      x: (W - side) / 2, y: (H - side) / 2, w: side, h: extra.shape === "line" ? 0 : side, ...extra };
  }
  if (type === "effect") {   // an ISF effect over the whole page under it (plugins/README.md)
    return { ...base, name: "Rain", plugin: "forgehorde/Rain", params: {}, time: 2, x: 0, y: 0, w: W, h: H, ...extra };
  }
  if (type === "image") return { ...base, name: "Picture", fit: "fill", flip: false, x: 0, y: 0, w: W, h: H, ...extra };
  if (type === "balloon") {   // comic lettering (js/design/balloon.js)
    const size = Math.max(8, Math.round(Math.min(W, H) / 40));
    const w = size * 14, h = extra.shape === "caption" ? size * 3.2 : size * 8;
    const x = (W - w) / 2, y = (H - h) / 2;
    return { ...base, name: extra.shape === "caption" ? "Caption" : "Balloon", shape: "speech", text: "WORDS GO HERE.",
      font: "ComicNeue-Bold", size, line: 1.15, ink: "#111111", bg: extra.shape === "caption" ? "#ffe98a" : "#ffffff",
      edge: "#111111", edge_width: Math.max(1, size / 9), tail: extra.shape === "caption" ? null : [w * 0.3, h * 1.6],
      tail_bend: 0.15, seed: Math.floor(Math.random() * 1e9), x, y, w, h, ...extra };
  }
  if (type === "panel") {   // a comic panel: a framed picture (js/design/comic.js)
    const w = W * 0.4, h = H * 0.3;
    return { ...base, name: "Panel", src: "", zoom: 1, focus: [0.5, 0.5], border: "#000000",
      border_width: Math.max(2, Math.round(Math.min(W, H) / 160)), fill: "#e8e6ee", comic: {},
      x: (W - w) / 2, y: (H - h) / 2, w, h, ...extra };
  }
  return { ...base, ...extra };
}

export const pt2mm = (v) => v * 25.4 / 72;
export const sizeLabel = (pg) => (pg.print
  ? `${Math.round(pt2mm(pg.width))} x ${Math.round(pt2mm(pg.height))} mm`
  : `${Math.round(pg.width)} x ${Math.round(pg.height)} px`);
