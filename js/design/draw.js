// Drawing a design with CanvasKit (Skia in the browser), the same engine the server's
// exports use (server/forge/design_render.py): this file is that one's copy, so what is
// seen while editing is what PNG, PDF and print hold. Change both together.
//
// Fonts and pictures load once and are kept; every frame's Skia objects are freed.
import { urlOf } from "./doc.js";
import * as B from "./balloon.js";
import * as ISF from "../fx/isf.js";
import { effectKey } from "./effect-key.js";

let CK = null;
let loading = null;
export const ck = () => CK;   // the loaded CanvasKit (null until canvasKit() resolves)

export function canvasKit() {
  if (CK) return Promise.resolve(CK);
  loading ||= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/js/vendor/canvaskit/canvaskit.js";
    script.onload = () => window.CanvasKitInit({ locateFile: (f) => `/js/vendor/canvaskit/${f}` })
      .then((ck) => { CK = ck; resolve(ck); }, reject);
    script.onerror = () => reject(new Error("CanvasKit did not load"));
    document.head.append(script);
  });
  return loading;
}

// ---- fonts and pictures -------------------------------------------------------------

const faces = new Map();      // PostScript name -> Typeface (or a promise while loading)
const images = new Map();     // src -> CanvasKit Image (or a promise)
let onLoaded = () => {};
export const whenLoaded = (fn) => { onLoaded = fn; };

function typeface(ps) {
  const got = faces.get(ps);
  if (got && !(got instanceof Promise)) return got;
  if (!got) {
    faces.set(ps, fetch(`/api/fonts/${encodeURIComponent(ps)}/file`, { credentials: "same-origin" })
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(`font ${ps}`))))
      .then((buf) => { faces.set(ps, CK.Typeface.MakeTypefaceFromData(buf) || null); onLoaded(); })
      .catch(() => { faces.set(ps, null); onLoaded(); }));
  }
  return undefined;   // not yet
}

export function picture(src) {
  const got = images.get(src);
  if (got && !(got instanceof Promise)) return got;
  if (!got) {
    images.set(src, fetch(urlOf(src), { credentials: "same-origin" })
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(src))))
      .then((buf) => { images.set(src, CK.MakeImageFromEncoded(buf) || null); clearEffects(); onLoaded(); })
      .catch(() => { images.set(src, null); onLoaded(); }));
  }
  return undefined;
}

// ---- colours and fills ------------------------------------------------------------------

export function colour(c, alpha = 1) {
  const h = c.replace("#", "");
  const a = h.length === 8 ? parseInt(h.slice(6, 8), 16) : 255;
  return CK.Color(parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16), Math.round(a * alpha) / 255);
}

function fillPaint(fill, w, h, trash, alpha = 1) {
  if (fill == null) return null;
  const p = new CK.Paint();
  trash.push(p);
  p.setAntiAlias(true);
  if (typeof fill === "string") { p.setColor(colour(fill, alpha)); return p; }
  const cols = fill.stops.map(([, c]) => colour(c, alpha));
  const pos = fill.stops.map(([s]) => +s);
  let shader;
  if (fill.type === "radial") {
    shader = CK.Shader.MakeRadialGradient([w / 2, h / 2], Math.max(w, h) / 2 || 1, cols, pos, CK.TileMode.Clamp);
  } else {
    const a = (fill.angle || 0) * Math.PI / 180;
    const half = (Math.abs(w * Math.cos(a)) + Math.abs(h * Math.sin(a))) / 2;
    const dx = Math.cos(a) * half, dy = Math.sin(a) * half;
    shader = CK.Shader.MakeLinearGradient([w / 2 - dx, h / 2 - dy], [w / 2 + dx, h / 2 + dy], cols, pos, CK.TileMode.Clamp);
  }
  trash.push(shader);
  p.setShader(shader);
  return p;
}

function shadowFilters(effects, trash) {
  const out = [];
  for (const e of effects || []) {
    if (e.type !== "shadow" && e.type !== "glow") continue;
    const sigma = Math.max(+(e.size ?? 8), 0) / 2;
    const [dx, dy] = e.type === "shadow" ? [+(e.x || 0), +(e.y || 0)] : [0, 0];
    const col = colour(e.colour || (e.type === "shadow" ? "#000000" : "#ffffff"), +(e.opacity ?? 1));
    const f = CK.ImageFilter.MakeDropShadowOnly(dx, dy, sigma, sigma, col, null);
    trash.push(f);
    out.push(f);
  }
  return out;
}

function blurFilter(effects, trash) {
  const sigma = (effects || []).filter((e) => e.type === "blur").reduce((n, e) => n + Math.max(+(e.size ?? 8), 0) / 2, 0);
  if (!sigma) return null;
  const f = CK.ImageFilter.MakeBlur(sigma, sigma, CK.TileMode.Decal, null);
  trash.push(f);
  return f;
}

export const effectReach = (effects) => Math.max(0, ...(effects || []).map((e) =>
  (+(e.size ?? 8)) * 1.5 + Math.abs(+(e.x || 0)) + Math.abs(+(e.y || 0))));

// ---- text (design_render.text_lines: greedy breaks at spaces, no kerning) -------------

// null while the font is still loading; a font that is not on this machine is drawn in
// Instrument Sans, as the server does.
export function makeFont(ps, size, trash) {
  const own = typeface(ps);
  if (own === undefined) return null;
  const face = own || typeface("InstrumentSans-Regular");
  if (!face) return null;
  const f = new CK.Font(face, +size);
  f.setLinearMetrics(true);
  f.setSubpixel(true);
  f.setHinting(CK.FontHinting.None);
  trash?.push(f);
  return f;
}

function advances(font, s, spacing) {
  const glyphs = font.getGlyphIDs(s);
  const widths = font.getGlyphWidths(glyphs);
  const xs = [];
  let x = 0;
  for (const w of widths) { xs.push(x); x += w + spacing; }
  return { glyphs, xs, width: widths.length ? x - spacing : 0 };
}

export function textLines(layer, font) {
  const spacing = +(layer.spacing || 0);
  const width = +(layer.w || 0);
  const out = [];
  for (const para of String(layer.text ?? "").split("\n")) {
    let line = "";
    for (const word of para.split(" ")) {
      const cand = line ? `${line} ${word}` : word;
      if (line && width > 0 && advances(font, cand, spacing).width > width + 0.01) { out.push(line); line = word; }
      else line = cand;
    }
    out.push(line);
  }
  return { lines: out.map((s) => ({ s, ...advances(font, s, spacing) })), lh: (+layer.size || 24) * (+(layer.line ?? 1.2)) };
}

// The height a text layer's words take (the editor keeps layer.h at this), or null while
// its font loads.
export function textHeight(layer) {
  const trash = [];
  const font = makeFont(layer.font || "InstrumentSans-Regular", layer.size || 24, trash);
  if (!font) return null;
  const { lines, lh } = textLines(layer, font);
  trash.forEach((o) => o.delete());
  return lines.length * lh;
}

function drawText(c, layer, trash) {
  const font = makeFont(layer.font || "InstrumentSans-Regular", layer.size || 24, trash);
  if (!font) return;
  const { lines, lh } = textLines(layer, font);
  const m = font.getMetrics();
  const w = +(layer.w || 0);
  const paint = fillPaint(layer.fill ?? "#000000", w, lines.length * lh, trash);
  if (!paint) return;
  let outline = null;
  if (layer.stroke && +layer.stroke_width > 0) {   // under the fill (sound effects); design_render._draw_text
    outline = new CK.Paint(); trash.push(outline);
    outline.setAntiAlias(true); outline.setStyle(CK.PaintStyle.Stroke); outline.setStrokeWidth(2 * layer.stroke_width);
    outline.setStrokeJoin(CK.StrokeJoin.Round); outline.setColor(colour(layer.stroke));
  }
  lines.forEach((ln, k) => {
    if (!ln.s) return;
    const x0 = layer.align === "centre" ? (w - ln.width) / 2 : layer.align === "right" ? w - ln.width : 0;
    const base = k * lh + (lh - (m.descent - m.ascent)) / 2 - m.ascent;
    const pos = new Float32Array(ln.glyphs.length * 2);
    ln.xs.forEach((x, i) => { pos[2 * i] = x0 + x; pos[2 * i + 1] = base; });
    if (outline) c.drawGlyphs(ln.glyphs, pos, 0, 0, font, outline);
    c.drawGlyphs(ln.glyphs, pos, 0, 0, font, paint);
  });
}

// ---- pictures ----------------------------------------------------------------------------

export function imageRects(iw, ih, w, h, fit) {
  if (fit === "cover") {
    const k = Math.max(w / iw, h / ih), sw = w / k, sh = h / k;
    return [[(iw - sw) / 2, (ih - sh) / 2, (iw + sw) / 2, (ih + sh) / 2], [0, 0, w, h]];
  }
  if (fit === "contain") {
    const k = Math.min(w / iw, h / ih), dw = iw * k, dh = ih * k;
    return [[0, 0, iw, ih], [(w - dw) / 2, (h - dh) / 2, (w + dw) / 2, (h + dh) / 2]];
  }
  return [[0, 0, iw, ih], [0, 0, w, h]];
}

// A comic panel: the picture covers the box, zoomed about the point of the picture at focus,
// kept inside the picture (design_render.panel_rects).
export function panelRects(iw, ih, w, h, zoom = 1, focus = [0.5, 0.5]) {
  const k = Math.max(w / iw, h / ih) * Math.max(1, +zoom || 1), sw = w / k, sh = h / k;
  const sx = Math.min(Math.max(focus[0] * iw - sw / 2, 0), iw - sw);
  const sy = Math.min(Math.max(focus[1] * ih - sh / 2, 0), ih - sh);
  return [[sx, sy, sx + sw, sy + sh], [0, 0, w, h]];
}

// A comic balloon or caption (balloon.js): pieces stroked at twice the edge width, filled on
// top, then the words, vertically centred in the inner area (design_render._draw_balloon).
function drawBalloon(c, layer, trash) {
  const pieces = B.outline(layer).map((d) => CK.Path.MakeFromSVGString(d)).filter(Boolean);
  trash.push(...pieces);
  const ew = +(layer.edge_width ?? 1.5), edge = layer.edge === undefined ? "#111111" : layer.edge;
  if (edge && ew > 0) {
    const p = new CK.Paint(); trash.push(p);
    p.setAntiAlias(true); p.setStyle(CK.PaintStyle.Stroke); p.setStrokeWidth(2 * ew);
    p.setStrokeJoin(CK.StrokeJoin.Round); p.setColor(colour(edge));
    if (layer.shape === "whisper") { const fx = CK.PathEffect.MakeDash([ew * 4, ew * 3], 0); trash.push(fx); p.setPathEffect(fx); }
    for (const pc of pieces) c.drawPath(pc, p);
  }
  const fill = fillPaint(layer.bg ?? "#ffffff", +layer.w || 0, +layer.h || 0, trash);
  if (fill) for (const pc of pieces) c.drawPath(pc, fill);
  for (const t of B.allWords(layer)) {   // its own words, then each linked part's
    const font = makeFont(t.font || "InstrumentSans-Regular", t.size, trash);
    if (!font) return;
    const { lines, lh } = textLines(t, font);
    c.save();
    c.translate(t.x, t.y + Math.max(0, (t.h - lines.length * lh) / 2));
    drawText(c, t, trash);
    c.restore();
  }
}

function drawPanel(c, layer, trash) {
  const w = +layer.w, h = +layer.h;
  if (layer.fill) {
    const p = new CK.Paint(); trash.push(p);
    p.setColor(colour(layer.fill));
    c.drawRect([0, 0, w, h], p);
  }
  if (layer.src) {
    const img = picture(layer.src);
    if (img) {
      const [src, dst] = panelRects(img.width(), img.height(), w, h, layer.zoom ?? 1, layer.focus || [0.5, 0.5]);
      const p = new CK.Paint(); trash.push(p);
      p.setAntiAlias(true);
      c.save();
      c.clipRect([0, 0, w, h], CK.ClipOp.Intersect, true);
      c.drawImageRectCubic(img, src, dst, 1 / 3, 1 / 3, p);
      c.restore();
    } else {
      const p = new CK.Paint(); trash.push(p);
      p.setColor(CK.Color(128, 128, 128, img === null ? 0.5 : 0.15));
      c.drawRect([0, 0, w, h], p);
    }
  }
  const bw = +(layer.border_width ?? 4), border = layer.border === undefined ? "#000000" : layer.border;
  if (border && bw > 0) {
    const p = new CK.Paint(); trash.push(p);
    p.setAntiAlias(true);
    p.setStyle(CK.PaintStyle.Stroke);
    p.setStrokeWidth(bw);
    p.setColor(colour(border));
    c.drawRect([bw / 2, bw / 2, w - bw / 2, h - bw / 2], p);
  }
}

function drawImage(c, layer, trash) {
  const img = picture(layer.src);
  const w = +layer.w, h = +layer.h;
  if (!img) {                      // loading or missing: a quiet placeholder
    const p = new CK.Paint(); trash.push(p);
    p.setColor(CK.Color(128, 128, 128, img === null ? 0.5 : 0.15));
    c.drawRect([0, 0, w, h], p);
    return;
  }
  const [src, dst] = imageRects(img.width(), img.height(), w, h, layer.fit || "fill");
  if (layer.flip) { c.translate(w, 0); c.scale(-1, 1); }
  const p = new CK.Paint(); trash.push(p);
  p.setAntiAlias(true);
  c.drawImageRectCubic(img, src, dst, 1 / 3, 1 / 3, p);
}

// ---- shapes and traced vectors ---------------------------------------------------------------

function drawShape(c, layer, trash) {
  const w = +layer.w, h = +layer.h;
  const kind = layer.shape || "rect";
  let fill = fillPaint(layer.fill ?? null, w, h, trash);
  let stroke = null;
  const strokePaint = (col, width) => {
    const p = new CK.Paint(); trash.push(p);
    p.setAntiAlias(true); p.setColor(colour(col)); p.setStyle(CK.PaintStyle.Stroke); p.setStrokeWidth(width);
    return p;
  };
  if (layer.stroke && +layer.stroke_width > 0) stroke = strokePaint(layer.stroke, +layer.stroke_width);
  let draw;
  if (kind === "path") {
    const path = CK.Path.MakeFromSVGString(layer.d || "");
    if (!path) return;
    trash.push(path);
    const [vw, vh] = layer.view || [w, h];
    c.scale(w / (vw || 1), h / (vh || 1));
    draw = (p) => c.drawPath(path, p);
  } else if (kind === "ellipse") draw = (p) => c.drawOval([0, 0, w, h], p);
  else if (kind === "line") {
    draw = (p) => c.drawLine(0, 0, w, h, p);
    fill = null;
    stroke ||= strokePaint(typeof layer.fill === "string" ? layer.fill : "#000000", 2);
  } else {
    const r = Math.min(+(layer.radius || 0), w / 2, h / 2);
    draw = (p) => c.drawRRect(CK.RRectXY([0, 0, w, h], r, r), p);
  }
  if (fill) draw(fill);
  if (stroke) draw(stroke);
}

function drawVector(c, layer, trash) {
  const w = +layer.w, h = +layer.h;
  const [vw, vh] = layer.view || [w, h];
  c.scale(w / (vw || 1), h / (vh || 1));
  for (const p of layer.paths || []) {
    const paint = fillPaint(p.fill ?? null, vw, vh, trash);
    const path = paint && CK.Path.MakeFromSVGString(p.d || "");
    if (!path) continue;
    trash.push(path);
    c.drawPath(path, paint);
  }
}

const DRAW = { text: drawText, image: drawImage, shape: drawShape, vector: drawVector, effect: () => {}, panel: drawPanel, balloon: drawBalloon };

// ---- layers and pages ------------------------------------------------------------------------

const BLEND = { normal: "SrcOver", multiply: "Multiply", screen: "Screen", overlay: "Overlay", darken: "Darken",
  lighten: "Lighten", "color-dodge": "ColorDodge", "color-burn": "ColorBurn", "hard-light": "HardLight",
  "soft-light": "SoftLight", difference: "Difference", exclusion: "Exclusion", hue: "Hue", saturation: "Saturation",
  color: "Color", luminosity: "Luminosity" };

function groupPaint(layer, trash) {
  const opacity = +(layer.opacity ?? 1), blend = layer.blend || "normal";
  if (opacity >= 1 && blend === "normal") return null;
  const p = new CK.Paint(); trash.push(p);
  p.setAlphaf(opacity);
  p.setBlendMode(CK.BlendMode[BLEND[blend]]);
  return p;
}

function filterPaint(f, trash) {
  const p = new CK.Paint(); trash.push(p);
  p.setImageFilter(f);
  return p;
}

export function drawLayer(c, layer, trash) {
  if (layer.hidden) return;
  const effects = layer.effects || [];
  const group = groupPaint(layer, trash);
  if (layer.type === "group") {
    if (group) c.saveLayer(group);
    for (const f of shadowFilters(effects, trash)) {
      c.saveLayer(filterPaint(f, trash));
      for (const child of layer.layers || []) drawLayer(c, child, trash);
      c.restore();
    }
    const blur = blurFilter(effects, trash);
    if (blur) c.saveLayer(filterPaint(blur, trash));
    for (const child of layer.layers || []) drawLayer(c, child, trash);
    if (blur) c.restore();
    if (group) c.restore();
    return;
  }
  const w = +(layer.w || 0), h = +(layer.h || 0);
  const reach = effectReach(effects);
  const pad = reach + (layer.type === "text" ? +(layer.size || 24) : 0);
  const hh = layer.type === "text" ? Math.max(h, textHeight(layer) ?? h) : h;
  const bounds = [-pad, -pad, w + pad, hh + pad];
  c.save();
  c.translate(+(layer.x || 0) + w / 2, +(layer.y || 0) + h / 2);
  c.rotate(+(layer.rotate || 0), 0, 0);
  c.translate(-w / 2, -h / 2);
  if (group) c.saveLayer(group);
  for (const f of shadowFilters(effects, trash)) {
    c.saveLayer(filterPaint(f, trash), bounds);
    DRAW[layer.type](c, layer, trash);
    c.restore();
  }
  const blur = blurFilter(effects, trash);
  if (blur) c.saveLayer(filterPaint(blur, trash), bounds);
  DRAW[layer.type](c, layer, trash);
  if (blur) c.restore();
  if (group) c.restore();
  c.restore();
}

// The page with its trim's top left at the canvas origin; the background reaches `bleed`
// points past the trim on every side.
export function drawPage(c, page, bleed = 0) {
  const trash = [];
  const w = +page.width, h = +page.height;
  if (page.background) {
    c.save();
    c.translate(-bleed, -bleed);
    c.drawRect([0, 0, w + 2 * bleed, h + 2 * bleed], fillPaint(page.background, w + 2 * bleed, h + 2 * bleed, trash));
    c.restore();
  }
  (page.layers || []).forEach((layer, i) => {
    if (layer.type === "effect") drawEffect(c, page, i, layer, trash);
    else drawLayer(c, layer, trash);
  });
  for (const o of trash) o.delete();
}

// ---- ISF effect layers (plugins/README.md) -------------------------------------------------
// An effect layer filters the whole page under it: that part of the page is drawn off
// screen, passed through the effect (js/fx/isf.js, WebGL) and drawn back over the page.
// Kept per layer until anything under it changes. Exports cannot run WebGL, so the editor
// saves the result as the layer's "baked" picture (bakeEffects), which the server draws.

const fxCache = new Map();   // layer id -> { key, img }
ISF.whenReady(() => { clearEffects(); onLoaded(); });

export function clearEffects() {
  for (const { img } of fxCache.values()) img?.delete();
  fxCache.clear();
}

export { effectKey };   // shared with the server's bake page (js/bake.js), in ./effect-key.js

// The page under layer `index` with the effect applied, as RGBA pixels at `scale` pixels
// per point: { width, height, pixels } or null while the effect (or a picture) loads.
export function effectPixels(page, index, scale) {
  const l = page.layers[index];
  if (!ISF.info(l.plugin)) { ISF.catalogue().then(() => onLoaded()).catch(() => {}); return null; }
  const W = Math.max(1, Math.round(+page.width * scale)), H = Math.max(1, Math.round(+page.height * scale));
  const surface = CK.MakeSurface(W, H);
  if (!surface) return null;
  const c = surface.getCanvas();
  c.clear(CK.TRANSPARENT);
  c.scale(scale, scale);
  drawPage(c, { ...page, layers: page.layers.slice(0, index) });
  const snap = surface.makeImageSnapshot();
  const pixels = snap.readPixels(0, 0, { width: W, height: H, colorType: CK.ColorType.RGBA_8888,
    alphaType: CK.AlphaType.Unpremul, colorSpace: CK.ColorSpace.SRGB });
  snap.delete(); surface.delete();
  if (!pixels) return null;
  const under = document.createElement("canvas");
  under.width = W; under.height = H;
  under.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(pixels.buffer, pixels.byteOffset, pixels.length), W, H), 0, 0);
  const out = ISF.apply(l.plugin, l.params, under, +l.time || 0, W, H);
  if (!out) return null;
  const read = document.createElement("canvas");   // WebGL pixels back as plain RGBA, top row first
  read.width = W; read.height = H;
  const g = read.getContext("2d");
  g.drawImage(out, 0, 0);
  return { width: W, height: H, pixels: g.getImageData(0, 0, W, H).data, canvas: read };
}

function drawEffect(c, page, index, l, trash) {
  if (l.hidden) return;
  const key = effectKey(page, index);
  let got = fxCache.get(l.id);
  if (!got || got.key !== key) {
    const scale = Math.min(2, 2400 / Math.max(+page.width, +page.height));
    const fx = effectPixels(page, index, scale);
    if (fx) {
      got?.img?.delete();
      const img = CK.MakeImage({ width: fx.width, height: fx.height, colorType: CK.ColorType.RGBA_8888,
        alphaType: CK.AlphaType.Unpremul, colorSpace: CK.ColorSpace.SRGB }, fx.pixels, fx.width * 4);
      got = { key, img };
      fxCache.set(l.id, got);
    }
  }
  let img = got?.key === key ? got.img : null;
  if (!img && l.baked) img = picture(l.baked);   // not ready here yet: the last saved picture
  if (!img) return;
  const p = new CK.Paint(); trash.push(p);
  p.setAlphaf(Math.min(1, +(l.opacity ?? 1)));
  c.drawImageRectCubic(img, [0, 0, img.width(), img.height()], [0, 0, +page.width, +page.height], 1 / 3, 1 / 3, p);
}
