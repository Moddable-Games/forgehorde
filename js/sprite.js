// Sprite editor (Edit section, #sprite[/<id>|/import]): our own pixel editor for
// game sprites, made to order: layers, frames with their own times, named tags, onion
// skin and playback; selections (rectangle, lasso, magic wand) with cut, copy, paste and
// moving; flips, turns, resizing, scaling and cropping; ellipses, filled shapes, mirror
// drawing, dithering and shading; palette files and colour replacing. Sprites are saved
// on the server (/api/sprites) so a person in the page and an agent with a key edit the
// same sprite. Each save carries the revision it started from; the page checks every few
// seconds and reloads changes saved elsewhere (or warns, if it has unsaved work).
// "Save to Gallery" keeps an animated GIF and the sheet as a finished job.
import { el, get, send } from "./api.js";
import * as D from "./sprite/doc.js";
import * as P from "./sprite/draw.js";
import * as E from "./sprite/edit.js";
import * as GIF from "./sprite/gif.js";
import { zip } from "./zip.js";
import * as FX from "./sprite/effects.js";
import * as MOTION from "./sprite/motion.js";

const TOOLS = [
  ["pencil", "Pencil", "B"], ["eraser", "Eraser", "E"], ["fill", "Fill", "G"], ["picker", "Picker", "I"],
  ["line", "Line", "L"], ["rect", "Rectangle", "R"], ["ellipse", "Ellipse", "O"], ["shade", "Shade", "H"],
  ["select", "Select", "S"], ["lasso", "Lasso", "Q"], ["wand", "Magic wand", "W"], ["move", "Move", "M"],
];
const PAINTS = new Set(["pencil", "eraser", "line", "rect", "ellipse", "shade", "fill"]);
const IMPORT_KEY = "forge-sprite-import";   // the Gallery leaves {url, name} here
const POLL_MS = 4000;

let s = null;   // the editor's state while the page is open
let gen = 0;    // bumped per render: a load that finishes after the page moved on is dropped

export async function render(view, [sid]) {
  const mine = ++gen;
  s = {
    doc: null, frame: 0, layer: null, tool: "pencil", colour: "#ff8a3d", size: 1, zoom: 12,
    grid: true, onion: true, dirty: false, undo: [], redo: [], playing: null, stroke: null, ui: {},
    sel: null, clipboard: null, brush: "square", filled: false, mirrorX: false, mirrorY: false,
    dither: false, darker: true, everywhere: false, tag: "",
  };
  view.append(layout());
  try {
    if (sid === "import") await importFromGallery(mine);
    else if (sid) await open(sid, mine);
    else await openLatestOrBlank(mine);
  } catch (e) {
    if (mine !== gen) return;
    note(e.message, true);
    setDoc(D.blank());
  }
  const poll = setInterval(checkServer, POLL_MS);
  const keys = (e) => onKey(e);
  const pasted = (e) => onPaste(e);
  const unload = (e) => { if (s.dirty) { e.preventDefault(); e.returnValue = ""; } };
  document.addEventListener("keydown", keys);
  document.addEventListener("paste", pasted);
  window.addEventListener("beforeunload", unload);
  return () => {
    clearInterval(poll);
    stop();
    s.ui.effects?.dispose();
    document.removeEventListener("paste", pasted);
    document.removeEventListener("keydown", keys);
    window.removeEventListener("beforeunload", unload);
  };
}

// ---- documents: open, save, follow the server -----------------------------------

async function open(sid, mine = gen) {
  const doc = await D.fromJson(await get(`/api/sprites/${sid}`));
  if (mine === gen) setDoc(doc);
}

async function openLatestOrBlank(mine) {
  const list = await get("/api/sprites");
  if (mine !== gen) return;
  if (list.length) {
    await open(list[0].id, mine);
    if (mine === gen) history.replaceState(null, "", `#sprite/${list[0].id}`);
  } else setDoc(D.blank());
}

async function importFromGallery(mine) {
  let pick = null;
  try { pick = JSON.parse(sessionStorage.getItem(IMPORT_KEY) || "null"); } catch { /* storage off */ }
  if (!pick) return openLatestOrBlank(mine);
  sessionStorage.removeItem(IMPORT_KEY);
  await importPicture(pick.url, pick.name, mine);
}

async function importPicture(url, name, mine = gen) {
  note("Reading the picture...");
  const { doc, factor } = await D.fromPicture(url, name);
  if (mine !== gen) return;
  setDoc(doc);
  s.dirty = true;
  note(`Imported at ${doc.width} x ${doc.height}: ${factor.toFixed(1)} source pixels per art pixel. Not saved yet.`);
  drawAll();
}

function setDoc(doc, keepPlace = false) {
  const frame = keepPlace ? Math.min(s.frame, doc.frames.length - 1) : 0;
  const layer = keepPlace && doc.layers.some((l) => l.id === s.layer) ? s.layer : doc.layers[doc.layers.length - 1].id;
  Object.assign(s, { doc, frame, layer, dirty: false, warned: false, undo: [], redo: [], sel: null });
  if (!doc.tags) doc.tags = [];
  if (s.tag && !doc.tags.some((t) => t.name === s.tag)) s.tag = "";
  if (!keepPlace) s.zoom = fitZoom();
  drawAll();
  // the stage has its final size only after this frame's layout: fit again then
  if (!keepPlace) requestAnimationFrame(() => { s.zoom = fitZoom(); drawStage(); });
}

async function save(asCopy = false) {
  const body = D.toJson(s.doc);
  if (asCopy) { delete body.id; body.name = `${s.doc.name} (copy)`; }
  try {
    const saved = await send("PUT", "/api/sprites", { sprite: body, base_rev: asCopy ? null : s.doc.rev });
    Object.assign(s.doc, { id: saved.id, rev: saved.rev, name: saved.name, by: saved.by });
    s.dirty = false;
    history.replaceState(null, "", `#sprite/${saved.id}`);
    note(`Saved (revision ${saved.rev}).`);
    refreshList();
    drawHead();
  } catch (e) {
    if (/changed since you opened it/.test(e.message)) conflict();
    else note(e.message, true);
  }
}

function conflict() {
  note("Someone else saved this sprite after you opened it.", true,
    el("button.small", { type: "button", onclick: () => open(s.doc.id).then(() => note("Reloaded their version.")) }, "Load theirs (drops your changes)"),
    el("button.small", { type: "button", onclick: () => save(true) }, "Save yours as a copy"));
}

// Another editor (a person, or an agent through the API) saved: follow it, or warn.
async function checkServer() {
  if (!s.doc?.id || s.stroke || document.hidden) return;
  const list = await get("/api/sprites").catch(() => null);
  const mine = list?.find((x) => x.id === s.doc.id);
  if (!mine || mine.rev <= s.doc.rev) return;
  if (s.dirty) {
    if (!s.warned) conflict();
    s.warned = true;
    return;
  }
  setDoc(await D.fromJson(await get(`/api/sprites/${s.doc.id}`)), true);
  note(`Updated: ${mine.by} saved revision ${mine.rev}.`);
}

// ---- layout ------------------------------------------------------------------------
// bar (sprite, name, import, export, save) / tools and their options | stage |
// colours, selection, transform, layers / timeline (playback, tags, frames)

function layout() {
  const u = s.ui;
  const btn = (label, onclick, title) => el("button.small", { type: "button", onclick, title }, label);
  const check = (key, label, title, after) => el("label.sprite-check", { title },
    el("input", { type: "checkbox", checked: !!s[key], onchange: (e) => { s[key] = e.target.checked; after?.(); } }), label);
  u.list = el("select", { "aria-label": "Open a sprite", onchange: (e) => pickSprite(e.target.value) });
  u.name = el("input.sprite-name", { "aria-label": "Sprite name", oninput: (e) => { s.doc.name = e.target.value; touch(); } });
  u.status = el("span.sprite-status", { role: "status" });
  u.file = el("input", { type: "file", accept: "image/*", hidden: true, onchange: onFile });
  u.sheetFile = el("input", { type: "file", accept: "image/*", hidden: true, onchange: onSheetFile });
  u.paletteFile = el("input", { type: "file", accept: ".gpl,.hex,.txt", hidden: true, onchange: onPaletteFile });
  u.tools = el("div.sprite-tools", { role: "toolbar", "aria-label": "Tools" });
  u.view = el("canvas.sprite-canvas");
  u.stage = el("div.sprite-stage", { onwheel: onWheel }, el("div.sprite-checker", {}, u.view));
  u.colour = el("input", { type: "color", "aria-label": "Colour", oninput: (e) => (s.colour = e.target.value) });
  u.palette = el("div.sprite-palette");
  u.layers = el("ol.sprite-layers");
  u.opacity = el("input", { type: "range", min: 0, max: 100, "aria-label": "Layer opacity", oninput: onOpacity });
  u.frames = el("ol.sprite-frames");
  u.fps = el("input", { type: "number", min: 1, max: 30, "aria-label": "Frames per second", onchange: (e) => { s.doc.fps = +e.target.value || 8; touch(); } });
  u.ms = el("input", { type: "number", min: 10, max: 10000, step: 10, placeholder: "fps", "aria-label": "This frame's time in milliseconds",
    title: "How long this frame shows, in milliseconds (empty: from the frames per second)", onchange: onFrameMs });
  u.tags = el("select", { "aria-label": "Tag to play", onchange: (e) => { s.tag = e.target.value; drawTimeline(); } });
  u.play = el("button.small", { type: "button", onclick: () => (s.playing ? stop() : play()) }, "Play");
  u.info = el("span.sprite-info");
  for (const [id, label, key] of TOOLS) {
    u.tools.append(el("button.sprite-tool", { type: "button", "data-tool": id, title: `${label} (${key})`, onclick: () => pickTool(id) },
      el("span", {}, label), el("kbd", {}, key)));
  }
  u.size = el("input", { type: "number", min: 1, max: 16, value: 1, "aria-label": "Brush size", onchange: (e) => (s.size = Math.max(1, +e.target.value || 1)) });
  u.tools.append(el("div.sprite-options", {},
    el("label.sprite-size", {}, "Size", u.size),
    el("label.sprite-size", {}, "Brush", el("select", { "aria-label": "Brush shape", onchange: (e) => (s.brush = e.target.value) },
      el("option", { value: "square" }, "Square"), el("option", { value: "round" }, "Round"))),
    check("filled", "Filled shapes", "Rectangles and ellipses filled"),
    check("mirrorX", "Mirror left-right", "Drawing repeats mirrored across the middle"),
    check("mirrorY", "Mirror up-down", "Drawing repeats mirrored across the middle"),
    check("dither", "Dither", "Draw only every other pixel, as a checkerboard"),
    el("label.sprite-size", { title: "What the Shade tool does" }, "Shade", el("select", { "aria-label": "Shade", onchange: (e) => (s.darker = e.target.value === "darker") },
      el("option", { value: "darker" }, "Darker"), el("option", { value: "lighter" }, "Lighter"))),
    check("everywhere", "Wand: everywhere", "The magic wand takes that colour everywhere, not only the touching area")));

  // pixelfx effects (plugins/pixelfx): rendered in a sandboxed frame, placed here
  u.effects = FX.panel({
    doc: () => s.doc,
    frame: () => s.frame,
    structural: (fn) => structural(() => { const id = fn(); if (id) s.layer = id; }),
    setDoc: (doc, message) => { history.replaceState(null, "", "#sprite"); setDoc(doc); s.dirty = true; note(message); },
    note,
  });
  // move or fade the current layer across frames (js/sprite/motion.js)
  u.motion = MOTION.panel({ doc: () => s.doc, frame: () => s.frame, layer: () => s.layer, structural, note });
  bindStage();
  return el("div.sprite", {},
    el("div.sprite-bar", {}, u.list, u.name,
      btn("New", newSprite),
      btn("Import picture", () => u.file.click(), "A picture at its own pixel size (pixel art drawn by a model is shrunk back to its pixels)"), u.file,
      btn("Import sheet", () => u.sheetFile.click(), "A sprite sheet cut into frames"), u.sheetFile,
      el("select", { "aria-label": "Download", onchange: (e) => { download(e.target.value); e.target.value = ""; } },
        el("option", { value: "" }, "Download..."), el("option", { value: "gif" }, "Animated GIF"),
        el("option", { value: "gif4" }, "Animated GIF, 4x size"), el("option", { value: "webp" }, "Animated WebP"),
        el("option", { value: "webp4" }, "Animated WebP, 4x size"), el("option", { value: "zip" }, "Frames (ZIP of PNGs)"),
        el("option", { value: "sheet" }, "Sheet PNG"),
        el("option", { value: "frame" }, "This frame PNG"), el("option", { value: "palette" }, "Palette (.gpl)")),
      el("button.small", { type: "button", onclick: saveToGallery, title: "Keep the animation (GIF), the sheet, and the Sprite sheet tool's set (one row per tag, manifest.json, a GIF per tag) in the Gallery" }, "Save to Gallery"),
      el("button.small.primary", { type: "button", onclick: () => save() }, "Save"), u.status),
    el("div.sprite-main", {},
      u.tools,
      u.stage,
      el("aside.sprite-side", {},
        el("section", {}, el("h3", {}, "Colour"), el("div.sprite-colour", {}, u.colour,
          btn("Add to palette", addColour)), u.palette,
          el("div.sprite-row", {}, btn("Import", () => u.paletteFile.click(), "A palette file: GIMP .gpl, Lospec .hex"), u.paletteFile,
            btn("Replace colour", replaceColourAsk, "Every pixel of the current colour becomes another"))),
        el("section", {}, el("h3", {}, "Selection"),
          el("div.sprite-row", {}, btn("All", selectAll, "Select all (Cmd-A)"), btn("None", deselect, "Deselect (Esc)"),
            btn("Copy", () => copy(false), "Cmd-C"), btn("Cut", () => copy(true), "Cmd-X"), btn("Paste", paste, "Cmd-V"),
            btn("Clear", clearSelection, "Delete"), btn("Crop to it", cropToSelection, "The sprite cut down to the selection"))),
        el("section", {}, el("h3", {}, "Transform"),
          el("p.sprite-hint", {}, "The selection, or the whole layer in this frame:"),
          el("div.sprite-row", {}, btn("Flip left-right", () => transformCel("flipH")), btn("Flip up-down", () => transformCel("flipV")),
            btn("Turn right", () => transformCel("right")), btn("Turn left", () => transformCel("left"))),
          el("p.sprite-hint", {}, "The whole sprite, every frame:"),
          el("div.sprite-row", {}, btn("Resize canvas", resizeAsk), btn("Scale", scaleAsk), btn("Trim edges", trim, "Cut away empty rows and columns round everything"),
            btn("Turn sprite right", () => turnSprite(false)))),
        el("section", {}, el("h3", {}, "Layers"), u.layers,
          el("label.sprite-opacity", {}, "Opacity", u.opacity),
          el("div.sprite-row", {},
            btn("Add", addLayer), btn("Up", () => moveLayer(1)), btn("Down", () => moveLayer(-1)),
            el("button.small.danger", { type: "button", onclick: deleteLayer }, "Delete"))),
        u.motion, u.effects)),
    el("div.sprite-timeline", {},
      el("div.sprite-row", {}, u.play, el("label.sprite-fps", {}, "fps", u.fps),
        el("label.sprite-fps", {}, "Play", u.tags),
        btn("Tag frames", addTagAsk, "Name a run of frames (walk, idle) to play or export on its own"),
        btn("Delete tag", deleteTag),
        el("label.sprite-fps", {}, "Frame ms", u.ms),
        btn("Add frame", () => addFrame(false)), btn("Duplicate", () => addFrame(true)),
        btn("Earlier", () => moveFrame(-1)), btn("Later", () => moveFrame(1)),
        el("button.small.danger", { type: "button", onclick: deleteFrame }, "Delete"),
        check("onion", "Onion skin", null, () => drawStage()),
        check("grid", "Grid", null, () => drawStage()),
        u.info),
      u.frames));
}
function note(text, bad = false, ...actions) {
  s.ui.status.className = "sprite-status" + (bad ? " bad" : "");
  s.ui.status.replaceChildren(text, ...actions);
}

function touch() {
  s.dirty = true;
  s.ui.status.className = "sprite-status";
  s.ui.status.textContent = "Unsaved changes";
}

async function refreshList() {
  const list = await get("/api/sprites").catch(() => []);
  const current = s.doc?.id || "";
  s.ui.list.replaceChildren(
    el("option", { value: "" , disabled: true, selected: !current }, current ? "Open a sprite" : "Not saved yet"),
    ...list.map((x) => el("option", { value: x.id, selected: x.id === current }, `${x.name} (${x.width} x ${x.height}, ${x.frames} fr)`)));
}

async function pickSprite(id) {
  if (s.dirty && !s.ui.list.dataset.confirm) {
    s.ui.list.dataset.confirm = "1";
    note("Unsaved changes: choose again to drop them and open the other sprite.", true);
    refreshList();
    return;
  }
  delete s.ui.list.dataset.confirm;
  location.hash = `#sprite/${id}`;
}

// ---- drawing the page ------------------------------------------------------------

const frameOf = () => s.doc.frames[s.frame];
const celOf = () => frameOf().cels[s.layer];
const layerOf = () => s.doc.layers.find((l) => l.id === s.layer);


function fitZoom() {
  const box = s.ui.stage.getBoundingClientRect();
  const room = Math.min((box.width || 800) - 48, (box.height || 560) - 48);
  return Math.max(1, Math.min(32, Math.floor(room / Math.max(s.doc.width, s.doc.height))));
}

function drawAll() {
  drawHead();
  drawTools();
  drawStage();
  drawPalette();
  drawLayers();
  drawTimeline();
}

function drawHead() {
  s.ui.name.value = s.doc.name;
  s.ui.fps.value = s.doc.fps;
  s.ui.colour.value = s.colour;
  refreshList();
}

function drawTools() {
  s.ui.tools.querySelectorAll("[data-tool]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === s.tool)));
}

// The stage: the checker (CSS) under the frame, the frame before it faint (onion skin),
// then the frame itself, the grid, and the selection's edge, all enlarged by whole pixels.
function drawStage(frameIndex = s.frame) {
  const { doc, zoom } = s, c = s.ui.view;
  const w = doc.width * zoom, h = doc.height * zoom;
  if (c.width !== w || c.height !== h) Object.assign(c, { width: w, height: h });
  const g = c.getContext("2d");
  g.imageSmoothingEnabled = false;
  g.clearRect(0, 0, w, h);
  if (s.onion && !s.playing && frameIndex > 0) {
    g.globalAlpha = 0.28;
    g.drawImage(D.flatten(doc, doc.frames[frameIndex - 1]), 0, 0, w, h);
    g.globalAlpha = 1;
  }
  g.drawImage(D.flatten(doc, doc.frames[frameIndex]), 0, 0, w, h);
  if (s.grid && zoom >= 8 && !s.playing) {
    g.strokeStyle = getComputedStyle(c).getPropertyValue("--line-strong").trim() || "#4a4f5b";   // the theme's rule colour
    g.globalAlpha = 0.55;
    g.lineWidth = 1;
    g.beginPath();
    for (let x = 0; x <= doc.width; x++) { g.moveTo(x * zoom + 0.5, 0); g.lineTo(x * zoom + 0.5, h); }
    for (let y = 0; y <= doc.height; y++) { g.moveTo(0, y * zoom + 0.5); g.lineTo(w, y * zoom + 0.5); }
    g.stroke();
    g.globalAlpha = 1;
  }
  if (!s.playing) drawSelection(g);
  const sel = s.sel && E.bounds(s.sel, doc.width, doc.height);
  s.ui.info.textContent = `${doc.width} x ${doc.height} px, frame ${frameIndex + 1} of ${doc.frames.length}, zoom ${zoom}x`
    + (sel ? `, selection ${sel.w} x ${sel.h} at ${sel.x}, ${sel.y}` : "");
}

// Marching ants (white under black dashes, readable on any colour) and a lasso being drawn.
function drawSelection(g) {
  const z = s.zoom, lines = [];
  if (s.sel) for (const [x0, y0, x1, y1] of E.outline(s.sel, s.doc.width, s.doc.height)) lines.push([x0 * z, y0 * z, x1 * z, y1 * z]);
  const lasso = s.stroke?.lasso;
  if (lasso) for (let i = 1; i < lasso.length; i++) lines.push([(lasso[i - 1][0] + 0.5) * z, (lasso[i - 1][1] + 0.5) * z, (lasso[i][0] + 0.5) * z, (lasso[i][1] + 0.5) * z]);
  if (!lines.length) return;
  const path = () => { g.beginPath(); for (const [a, b, c, d] of lines) { g.moveTo(a + 0.5, b + 0.5); g.lineTo(c + 0.5, d + 0.5); } };
  g.lineWidth = 1;
  g.setLineDash([]); g.strokeStyle = "#ffffff"; path(); g.stroke();
  g.setLineDash([4, 4]); g.strokeStyle = "#000000"; path(); g.stroke();
  g.setLineDash([]);
}

function drawPalette() {
  s.ui.palette.replaceChildren(...s.doc.palette.map((hex, i) =>
    el("button.sprite-swatch" + (hex === s.colour ? ".on" : ""), {
      type: "button", title: `${hex} (Alt-click removes)`, "aria-label": hex, "data-colour": hex,
      onclick: (e) => {
        if (e.altKey) { s.doc.palette.splice(i, 1); touch(); }
        else { s.colour = hex; s.ui.colour.value = hex; if (s.tool === "eraser") pickTool("pencil"); }
        drawPalette();
      },
    })));
  s.ui.palette.querySelectorAll(".sprite-swatch").forEach((b) => b.style.setProperty("--swatch", b.dataset.colour));
}

function drawLayers() {
  s.ui.motion?.refresh?.();   // its list of moves is per layer
  const rows = [...s.doc.layers].reverse().map((l) => {
    const name = el("span.sprite-layer-name", { ondblclick: () => renameLayer(l, name) }, l.name);
    return el("li" + (l.id === s.layer ? ".on" : ""), { onclick: () => { s.layer = l.id; drawLayers(); } },
      el("button.small.ghost.sprite-eye", {
        type: "button", "aria-pressed": String(l.visible), title: l.visible ? "Hide" : "Show",
        onclick: (e) => { e.stopPropagation(); l.visible = !l.visible; touch(); drawLayers(); drawStage(); drawTimeline(); },
      }, l.visible ? "Shown" : "Hidden"), name);
  });
  s.ui.layers.replaceChildren(...rows);
  s.ui.opacity.value = Math.round(layerOf().opacity * 100);
}

function renameLayer(l, span) {
  const input = el("input.sprite-layer-input", { value: l.name, "aria-label": "Layer name" });
  const done = () => { l.name = input.value.trim() || l.name; touch(); drawLayers(); };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") done(); if (e.key === "Escape") drawLayers(); e.stopPropagation(); });
  input.addEventListener("blur", done);
  span.replaceWith(input);
  input.focus();
  input.select();
}

const tagOf = (i) => (s.doc.tags || []).find((t) => i >= t.from && i <= t.to);

function drawTimeline() {
  const tags = s.doc.tags || [];
  s.ui.tags.replaceChildren(el("option", { value: "" }, "All frames"),
    ...tags.map((t) => el("option", { value: t.name, selected: t.name === s.tag }, `${t.name} (${t.from + 1}-${t.to + 1})`)));
  s.ui.tags.value = s.tag;
  const f = frameOf();
  if (document.activeElement !== s.ui.ms) s.ui.ms.value = f.ms || "";
  s.ui.frames.replaceChildren(...s.doc.frames.map((fr, i) => {
    const thumb = D.flatten(s.doc, fr);
    thumb.className = "sprite-thumb";
    const tag = tagOf(i);
    return el("li" + (i === s.frame ? ".on" : "") + (tag ? ".tagged" : ""), { onclick: () => goFrame(i),
      title: `Frame ${i + 1}, ${D.frameMs(s.doc, fr)} ms${tag ? `, tag ${tag.name}` : ""}` },
    thumb, el("span", {}, tag && tag.from === i ? `${i + 1} ${tag.name}` : String(i + 1)));
  }));
  // the strip scrolls on its own: keep the current frame in view (playback, arrow keys, new frames)
  s.ui.frames.children[s.frame]?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

function goFrame(i) {
  s.frame = (i + s.doc.frames.length) % s.doc.frames.length;
  drawStage();
  drawTimeline();
}

// ---- tools on the stage ------------------------------------------------------------

function pickTool(id) {
  s.tool = id;
  drawTools();
}

function cell(e) {
  const r = s.ui.view.getBoundingClientRect();
  return [Math.floor((e.clientX - r.left) / s.zoom), Math.floor((e.clientY - r.top) / s.zoom)];
}

function bindStage() {
  const c = s.ui.view;
  c.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || s.playing) return;
    c.setPointerCapture(e.pointerId);
    begin(cell(e), e);
  });
  c.addEventListener("pointermove", (e) => { if (s.stroke) extend(cell(e)); });
  const end = () => { if (s.stroke) commit(); };
  c.addEventListener("pointerup", end);
  c.addEventListener("pointercancel", end);
}

const paint = () => (s.tool === "eraser" ? [0, 0, 0, 0] : P.hexToRgba(s.colour));
const copyImage = (img) => new ImageData(new Uint8ClampedArray(img.data), img.width, img.height);
const celImage = () => D.ctx(celOf()).getImageData(0, 0, s.doc.width, s.doc.height);

// One pixel, repeated in the mirrors, skipped off the dither pattern.
function dot(img, x, y, c) {
  const pts = [[x, y]];
  if (s.mirrorX) pts.push([s.doc.width - 1 - x, y]);
  if (s.mirrorY) pts.push(...pts.map(([px, py]) => [px, s.doc.height - 1 - py]));
  for (const [px, py] of pts) if (!s.dither || (px + py) % 2 === 0) P.setPixel(img, px, py, c);
}

// The brush's pixels round (x, y): a square or a round dab of `size`.
function brush(x, y, fn) {
  const n = s.size, o = Math.floor((n - 1) / 2), mid = (n - 1) / 2, r = n / 2 - 0.25;
  for (let dy = 0; dy < n; dy++) for (let dx = 0; dx < n; dx++) {
    if (s.brush === "round" && n > 2 && (dx - mid) ** 2 + (dy - mid) ** 2 > r * r) continue;
    fn(x - o + dx, y - o + dy);
  }
}

function walk(x0, y0, x1, y1, fn) {   // Bresenham, each pixel once
  const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
  let err = dx + dy;
  for (;;) {
    fn(x0, y0);
    if (x0 === x1 && y0 === y1) break;
    const e2 = 2 * err;
    if (e2 >= dy) { err += dy; x0 += sx; }
    if (e2 <= dx) { err += dx; y0 += sy; }
  }
}

function stroke(img, x, y, c) { brush(x, y, (px, py) => dot(img, px, py, c)); }

function shadeAt(st, x, y) {
  brush(x, y, (px, py) => {
    const pts = [[px, py]];
    if (s.mirrorX) pts.push([s.doc.width - 1 - px, py]);
    if (s.mirrorY) pts.push(...pts.map(([a, b]) => [a, s.doc.height - 1 - b]));
    for (const [a, b] of pts) {
      const k = b * s.doc.width + a;
      if (st.shaded.has(k)) continue;   // once per stroke, however often the brush passes
      st.shaded.add(k);
      E.shade(st.work, a, b, s.darker);
    }
  });
}

function shiftMask(m, dx, dy) {
  const { width: w, height: h } = s.doc, out = E.emptyMask(w, h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (!m[y * w + x]) continue;
    const nx = x + dx, ny = y + dy;
    if (nx >= 0 && ny >= 0 && nx < w && ny < h) out[ny * w + nx] = 1;
  }
  return out;
}

function begin([x, y], e) {
  const how = e.shiftKey ? "add" : e.altKey ? "subtract" : null;
  if (s.tool === "select" || s.tool === "lasso") {
    s.stroke = { kind: s.tool, start: [x, y], last: [x, y], how, base: s.sel, lasso: s.tool === "lasso" ? [[x, y]] : null };
    return;
  }
  if (s.tool === "wand") {
    const m = E.wandMask(celImage(), x, y, s.everywhere);
    s.sel = E.combine(s.sel, m, how);
    if (!E.any(s.sel)) s.sel = null;
    drawStage();
    return;
  }
  if (s.tool === "picker") {
    const px = D.ctx(D.flatten(s.doc, frameOf())).getImageData(x, y, 1, 1).data;
    if (px[3]) { s.colour = P.rgbaToHex(px[0], px[1], px[2]); s.ui.colour.value = s.colour; drawPalette(); }
    return;
  }
  if (!layerOf().visible) { note("This layer is hidden: show it to draw on it.", true); return; }
  const before = celImage();
  const work = copyImage(before);
  const st = s.stroke = { before, work, start: [x, y], last: [x, y], shaded: new Set() };
  if (s.tool === "pencil" || s.tool === "eraser") {
    if (e.shiftKey && s.lastPoint) walk(...s.lastPoint, x, y, (px, py) => stroke(work, px, py, paint()));   // Shift: straight on from the last point
    else stroke(work, x, y, paint());
  } else if (s.tool === "shade") {
    shadeAt(st, x, y);
  } else if (s.tool === "fill") {
    if (x >= 0 && y >= 0 && x < s.doc.width && y < s.doc.height) P.fill(work, x, y, paint());
  } else if (s.tool === "move" && s.sel) {
    st.piece = E.cut(before, s.sel);
    st.base = copyImage(before);
    E.clear(st.base, s.sel);
    st.mask = s.sel;
  }
  finish(st);
}

function extend([x, y]) {
  const st = s.stroke;
  if (st.kind === "select") {
    st.last = [x, y];
    s.sel = E.combine(st.base, E.rectMask(s.doc.width, s.doc.height, ...st.start, x, y), st.how);
    drawStage();
    return;
  }
  if (st.kind === "lasso") {
    const [lx, ly] = st.lasso[st.lasso.length - 1];
    if (lx !== x || ly !== y) st.lasso.push([x, y]);
    st.last = [x, y];
    drawStage();
    return;
  }
  if (s.tool === "pencil" || s.tool === "eraser") {
    walk(...st.last, x, y, (px, py) => stroke(st.work, px, py, paint()));
  } else if (s.tool === "shade") {
    walk(...st.last, x, y, (px, py) => shadeAt(st, px, py));
  } else if (s.tool === "line" || s.tool === "rect" || s.tool === "ellipse") {
    st.work = copyImage(st.before);
    const c = paint();
    if (s.tool === "line") walk(...st.start, x, y, (px, py) => stroke(st.work, px, py, c));
    else if (s.tool === "rect") P.rect(st.work, ...st.start, x, y, c, s.filled, dot);
    else E.ellipse(st.work, ...st.start, x, y, c, s.filled, dot);
  } else if (s.tool === "move") {
    const dx = x - st.start[0], dy = y - st.start[1];
    if (st.piece) {
      st.work = copyImage(st.base);
      E.stamp(st.work, st.piece.pixels, st.piece.x + dx, st.piece.y + dy);
      s.sel = shiftMask(st.mask, dx, dy);
    } else st.work = P.shifted(st.before, dx, dy);
  }
  st.last = [x, y];
  finish(st);
}

// Paint stays inside the selection; then the cel shows the stroke so far.
function finish(st) {
  if (s.sel && PAINTS.has(s.tool)) E.keepInside(st.work, st.before, s.sel);
  show(st.work);
}

function show(img) {
  D.ctx(celOf()).putImageData(img, 0, 0);
  drawStage();
}

function commit() {
  const st = s.stroke;
  s.stroke = null;
  if (st.kind === "select") {
    if (st.start[0] === st.last[0] && st.start[1] === st.last[1] && !st.how) s.sel = null;   // a click clears
    if (s.sel && !E.any(s.sel)) s.sel = null;
    drawStage();
    return;
  }
  if (st.kind === "lasso") {
    s.sel = st.lasso.length > 2 ? E.combine(st.base, E.polygonMask(s.doc.width, s.doc.height, st.lasso), st.how) : (st.how ? st.base : null);
    if (s.sel && !E.any(s.sel)) s.sel = null;
    drawStage();
    return;
  }
  s.lastPoint = st.last;
  const after = celImage();
  if (after.data.every((v, i) => v === st.before.data[i])) return;
  pushUndo({ frame: s.frame, layer: s.layer, before: st.before, after });
  touch();
  drawTimeline();
}

// ---- undo: a cel's pixels, or (for changes to layers, frames and size) the whole sprite

function pushUndo(step) {
  s.undo.push(step);
  if (s.undo.length > 100) s.undo.shift();
  s.redo = [];
}

function undoRedo(from, to, key) {
  const step = from.pop();
  if (!step) return;
  if (step.kind === "doc") {
    D.restore(s.doc, step[key]);
    s.frame = Math.min(s.frame, s.doc.frames.length - 1);
    if (!s.doc.layers.some((l) => l.id === s.layer)) s.layer = s.doc.layers[s.doc.layers.length - 1].id;
    s.sel = null;
    to.push(step);
    touch();
    drawAll();
    return;
  }
  const cel = s.doc.frames[step.frame]?.cels[step.layer];
  if (!cel || cel.width !== step[key].width || cel.height !== step[key].height) return;   // gone or resized since
  D.ctx(cel).putImageData(step[key], 0, 0);
  to.push(step);
  s.frame = step.frame;
  s.layer = step.layer;
  touch();
  drawStage(); drawLayers(); drawTimeline();
}

// A change to the sprite's structure (layers, frames, size, tags, palette) as one undo step.
function structural(fn) {
  const before = D.snapshot(s.doc);
  const result = fn();
  if (result === false) return;
  pushUndo({ kind: "doc", before, after: D.snapshot(s.doc) });
  touch();
  drawAll();
}

// A change to the current cel's pixels as one undo step.
function celEdit(fn) {
  const before = celImage(), work = copyImage(before);
  if (fn(work) === false) return;
  D.ctx(celOf()).putImageData(work, 0, 0);
  pushUndo({ frame: s.frame, layer: s.layer, before, after: celImage() });
  touch();
  drawStage();
  drawTimeline();
}

// Every cel of every frame through fn(ImageData) -> ImageData of the new size.
function everyCel(w, h, fn) {
  for (const f of s.doc.frames) for (const l of s.doc.layers) {
    const src = f.cels[l.id];
    const out = fn(D.ctx(src).getImageData(0, 0, src.width, src.height));
    const c = D.canvas(w, h);
    D.ctx(c).putImageData(out, 0, 0);
    f.cels[l.id] = c;
  }
  s.doc.width = w;
  s.doc.height = h;
  s.sel = null;
}

// ---- selection actions ------------------------------------------------------------------

function selectAll() {
  s.sel = E.rectMask(s.doc.width, s.doc.height, 0, 0, s.doc.width - 1, s.doc.height - 1);
  drawStage();
}

function deselect() {
  s.sel = null;
  drawStage();
}

function needSelection() {
  if (s.sel) return true;
  note("Select something first (Select, Lasso or Magic wand).", true);
  return false;
}

async function copy(andClear) {
  if (!needSelection()) return;
  const piece = E.cut(celImage(), s.sel);
  if (!piece) return;
  s.clipboard = piece;
  if (andClear) celEdit((img) => E.clear(img, s.sel));
  try {   // also onto the system clipboard, for other programs
    const c = D.canvas(piece.pixels.width, piece.pixels.height);
    D.ctx(c).putImageData(piece.pixels, 0, 0);
    const blob = await new Promise((ok) => c.toBlob(ok, "image/png"));
    await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
  } catch { /* the editor's own clipboard still has it */ }
  note(`${andClear ? "Cut" : "Copied"} ${piece.pixels.width} x ${piece.pixels.height} px.`);
}

// The clipboard onto the current layer where it came from, selected, with the Move tool ready.
function paste() {
  const piece = s.clipboard;
  if (!piece) { note("Nothing copied yet.", true); return; }
  const x = Math.min(piece.x, Math.max(0, s.doc.width - piece.pixels.width));
  const y = Math.min(piece.y, Math.max(0, s.doc.height - piece.pixels.height));
  celEdit((img) => E.stamp(img, piece.pixels, x, y));
  s.sel = E.pieceMask(s.doc.width, s.doc.height, piece.pixels, x, y);
  if (!E.any(s.sel)) s.sel = null;
  pickTool("move");
  drawStage();
  note("Pasted: drag it with the Move tool.");
}

// A picture pasted from another program (Cmd-V with an image on the system clipboard).
async function onPaste(e) {
  if (e.target.closest?.("input, textarea")) return;
  const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (!file) { if (s.clipboard) { e.preventDefault(); paste(); } return; }
  e.preventDefault();
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((ok, fail) => { const i = new Image(); i.onload = () => ok(i); i.onerror = fail; i.src = url; });
    const w = Math.min(512, img.naturalWidth), h = Math.min(512, img.naturalHeight);
    const c = D.canvas(w, h);
    D.ctx(c).drawImage(img, 0, 0);
    s.clipboard = { pixels: D.ctx(c).getImageData(0, 0, w, h), x: 0, y: 0 };
    paste();
  } catch { note("Could not read the pasted picture.", true); }
  finally { URL.revokeObjectURL(url); }
}

function clearSelection() {
  if (!needSelection()) return;
  celEdit((img) => E.clear(img, s.sel));
}

function cropToSelection() {
  if (!needSelection()) return;
  const b = E.bounds(s.sel, s.doc.width, s.doc.height);
  structural(() => everyCel(b.w, b.h, (img) => E.reframe(img, b.w, b.h, -b.x, -b.y)));
  note(`Cropped to ${b.w} x ${b.h}.`);
}

// ---- transforms --------------------------------------------------------------------------

const TURN = { flipH: (i) => E.flip(i, true), flipV: (i) => E.flip(i, false), right: (i) => E.rotate(i, false), left: (i) => E.rotate(i, true) };

// The selection (or, with none, the layer in this frame) flipped or turned in place.
function transformCel(kind) {
  const f = TURN[kind];
  if (s.sel) {
    const sel = s.sel;
    let placed = null;
    celEdit((img) => {
      const piece = E.cut(img, sel);
      if (!piece) return false;
      E.clear(img, sel);
      const out = f(piece.pixels);
      const x = piece.x + Math.floor((piece.pixels.width - out.width) / 2), y = piece.y + Math.floor((piece.pixels.height - out.height) / 2);
      E.stamp(img, out, x, y);
      placed = E.pieceMask(s.doc.width, s.doc.height, out, x, y);
    });
    if (placed) s.sel = E.any(placed) ? placed : null;
    drawStage();
    return;
  }
  celEdit((img) => {
    const out = f(img);
    const fitted = out.width === img.width ? out
      : E.reframe(out, img.width, img.height, Math.floor((img.width - out.width) / 2), Math.floor((img.height - out.height) / 2));
    img.data.set(fitted.data);
  });
}

function turnSprite(left) {
  const w = s.doc.height, h = s.doc.width;
  structural(() => everyCel(w, h, (img) => E.rotate(img, left)));
}

const ANCHORS = [["top-left", "Top left"], ["top", "Top"], ["centre", "Centre"], ["bottom", "Bottom (feet stay put)"], ["bottom-left", "Bottom left"]];

function resizeAsk() {
  const w = el("input", { type: "number", min: 1, max: 512, value: s.doc.width, "aria-label": "Width" });
  const h = el("input", { type: "number", min: 1, max: 512, value: s.doc.height, "aria-label": "Height" });
  const at = el("select", { "aria-label": "Keep the art at" }, ANCHORS.map(([v, label]) => el("option", { value: v }, label)));
  at.value = "bottom";
  note("Canvas:", false, w, "x", h, "art at", at, el("button.small", { type: "button", onclick: () => {
    const nw = clampSide(w.value), nh = clampSide(h.value);
    const dx = at.value.includes("left") ? 0 : Math.floor((nw - s.doc.width) / 2);
    const dy = at.value.startsWith("top") ? 0 : at.value.startsWith("bottom") ? nh - s.doc.height : Math.floor((nh - s.doc.height) / 2);
    structural(() => everyCel(nw, nh, (img) => E.reframe(img, nw, nh, dx, dy)));
    note(`Canvas now ${nw} x ${nh}.`);
  } }, "Resize"));
}

function scaleAsk() {
  const pct = el("input", { type: "number", min: 10, max: 800, step: 10, value: 200, "aria-label": "Scale in percent" });
  note("Scale every frame (nearest pixel) to", false, pct, "%", el("button.small", { type: "button", onclick: () => {
    const k = (+pct.value || 100) / 100;
    const nw = clampSide(Math.round(s.doc.width * k)), nh = clampSide(Math.round(s.doc.height * k));
    structural(() => everyCel(nw, nh, (img) => E.scale(img, nw, nh)));
    s.zoom = fitZoom();
    drawStage();
    note(`Scaled to ${nw} x ${nh}.`);
  } }, "Scale"));
}

const clampSide = (v) => Math.max(1, Math.min(512, Math.round(+v) || 1));

function trim() {
  const imgs = s.doc.frames.flatMap((f) => s.doc.layers.map((l) => D.ctx(f.cels[l.id]).getImageData(0, 0, s.doc.width, s.doc.height)));
  const b = E.contentBounds(imgs);
  if (!b) { note("The sprite is empty.", true); return; }
  if (b.w === s.doc.width && b.h === s.doc.height) { note("Nothing to trim."); return; }
  structural(() => everyCel(b.w, b.h, (img) => E.reframe(img, b.w, b.h, -b.x, -b.y)));
  note(`Trimmed to ${b.w} x ${b.h}.`);
}

// ---- layers and frames -------------------------------------------------------------------

function addLayer() {
  structural(() => {
    const l = { id: D.newId("l"), name: `Layer ${s.doc.layers.length + 1}`, visible: true, opacity: 1 };
    const at = s.doc.layers.findIndex((x) => x.id === s.layer) + 1;   // just above the current one
    s.doc.layers.splice(at, 0, l);
    for (const f of s.doc.frames) f.cels[l.id] = D.canvas(s.doc.width, s.doc.height);
    s.layer = l.id;
  });
}

function moveLayer(dir) {
  const ls = s.doc.layers, i = ls.findIndex((x) => x.id === s.layer), j = i + dir;
  if (j < 0 || j >= ls.length) return;
  structural(() => { [ls[i], ls[j]] = [ls[j], ls[i]]; });
}

function deleteLayer() {
  if (s.doc.layers.length === 1) { note("A sprite keeps at least one layer.", true); return; }
  structural(() => {
    const i = s.doc.layers.findIndex((x) => x.id === s.layer);
    const [gone] = s.doc.layers.splice(i, 1);
    for (const f of s.doc.frames) delete f.cels[gone.id];
    s.layer = s.doc.layers[Math.max(0, i - 1)].id;
  });
}

function onOpacity(e) {
  layerOf().opacity = +e.target.value / 100;
  touch(); drawStage(); drawTimeline();
}

// Tags follow their frames when frames come and go.
function shiftTags(from, by) {
  for (const t of s.doc.tags) {
    if (t.from >= from) t.from += by;
    if (t.to >= from) t.to += by;
  }
  s.doc.tags = s.doc.tags.filter((t) => t.to >= t.from && t.from >= 0);
}

function addFrame(copy) {
  structural(() => {
    const cels = {};
    for (const l of s.doc.layers) {
      cels[l.id] = D.canvas(s.doc.width, s.doc.height);
      if (copy) D.ctx(cels[l.id]).drawImage(frameOf().cels[l.id], 0, 0);
    }
    const f = { cels };
    if (copy && frameOf().ms) f.ms = frameOf().ms;
    s.doc.frames.splice(s.frame + 1, 0, f);
    shiftTags(s.frame + 1, 1);
    s.frame += 1;
  });
}

function moveFrame(dir) {
  const fs = s.doc.frames, j = s.frame + dir;
  if (j < 0 || j >= fs.length) return;
  structural(() => { [fs[s.frame], fs[j]] = [fs[j], fs[s.frame]]; s.frame = j; });
}

function deleteFrame() {
  if (s.doc.frames.length === 1) { note("A sprite keeps at least one frame.", true); return; }
  structural(() => {
    s.doc.frames.splice(s.frame, 1);
    for (const t of s.doc.tags) { if (t.to >= s.frame) t.to--; if (t.from > s.frame) t.from--; }
    s.doc.tags = s.doc.tags.filter((t) => t.to >= t.from);
    s.frame = Math.min(s.frame, s.doc.frames.length - 1);
  });
}

function onFrameMs(e) {
  const v = Math.round(+e.target.value);
  structural(() => {
    if (!e.target.value || !v) delete frameOf().ms;
    else frameOf().ms = Math.max(10, Math.min(10000, v));
  });
}

function addTagAsk() {
  const n = s.doc.frames.length;
  const name = el("input", { "aria-label": "Tag name", placeholder: "walk", maxlength: 40 });
  const from = el("input", { type: "number", min: 1, max: n, value: s.frame + 1, "aria-label": "First frame" });
  const to = el("input", { type: "number", min: 1, max: n, value: n, "aria-label": "Last frame" });
  note("Tag", false, name, "frames", from, "to", to, el("button.small", { type: "button", onclick: () => {
    const label = name.value.trim().slice(0, 40);
    if (!label) { name.focus(); return; }
    const a = Math.max(1, Math.min(n, +from.value || 1)) - 1, b = Math.max(1, Math.min(n, +to.value || n)) - 1;
    structural(() => {
      s.doc.tags = s.doc.tags.filter((t) => t.name !== label).concat([{ name: label, from: Math.min(a, b), to: Math.max(a, b) }])
        .sort((x, y) => x.from - y.from);
      s.tag = label;
    });
    note(`Tagged frames ${Math.min(a, b) + 1} to ${Math.max(a, b) + 1} as ${label}.`);
  } }, "Tag"));
  name.focus();
}

function deleteTag() {
  if (!s.tag) { note("Pick a tag in Play first.", true); return; }
  structural(() => { s.doc.tags = s.doc.tags.filter((t) => t.name !== s.tag); s.tag = ""; });
}

// ---- colours ---------------------------------------------------------------------------------

function addColour() {
  if (!s.doc.palette.includes(s.colour)) { s.doc.palette.push(s.colour); touch(); }
  drawPalette();
}

async function onPaletteFile(e) {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const colours = E.readPalette(await file.text());
  if (!colours.length) { note("No colours found in that file.", true); return; }
  structural(() => { s.doc.palette = colours; });
  note(`Palette: ${colours.length} colours from ${file.name}.`);
}

function replaceColourAsk() {
  const to = el("input", { type: "color", value: s.colour, "aria-label": "New colour" });
  const where = el("select", { "aria-label": "Where" }, el("option", { value: "layer" }, "this layer, every frame"),
    el("option", { value: "all" }, "every layer and frame"));
  const swatch = el("span.sprite-swatch-inline", { title: s.colour });
  swatch.style.setProperty("--swatch", s.colour);
  const from = P.hexToRgba(s.colour);
  note("Replace", false, swatch, `${s.colour} with`, to, "in", where, el("button.small", { type: "button", onclick: () => {
    const target = P.hexToRgba(to.value);
    let n = 0;
    structural(() => {
      for (const f of s.doc.frames) for (const l of s.doc.layers) {
        if (where.value === "layer" && l.id !== s.layer) continue;
        const g = D.ctx(f.cels[l.id]), img = g.getImageData(0, 0, s.doc.width, s.doc.height);
        const k = E.replaceColour(img, from, target);
        if (k) { g.putImageData(img, 0, 0); n += k; }
      }
      const i = s.doc.palette.indexOf(s.colour);
      if (i >= 0) s.doc.palette[i] = to.value;
      if (!n && i < 0) return false;
    });
    s.colour = to.value;
    s.ui.colour.value = to.value;
    drawPalette();
    note(`Replaced ${n} pixels.`);
  } }, "Replace"));
}

// ---- playback, zoom, keys --------------------------------------------------------

function playRange() {
  const t = s.doc.tags.find((x) => x.name === s.tag);
  return t ? [t.from, t.to] : [0, s.doc.frames.length - 1];
}

function play() {
  const [a, b] = playRange();
  if (b <= a) { note("Add a second frame to play an animation."); return; }
  let i = s.frame >= a && s.frame <= b ? s.frame : a;
  const next = () => {
    drawStage(i);
    const wait = D.frameMs(s.doc, s.doc.frames[i]);
    i = i >= b ? a : i + 1;
    s.playing = setTimeout(next, wait);
  };
  s.playing = setTimeout(next, 0);
  s.ui.play.textContent = "Stop";
}

function stop() {
  if (!s?.playing) return;
  clearTimeout(s.playing);
  s.playing = null;
  s.ui.play.textContent = "Play";
  drawStage();
}

function zoomBy(dir) {
  s.zoom = Math.max(1, Math.min(48, s.zoom + dir * (s.zoom >= 8 ? 2 : 1)));
  drawStage();
}

function onWheel(e) {
  if (!e.ctrlKey && !e.metaKey && !e.altKey) return;   // plain wheel scrolls the stage
  e.preventDefault();
  zoomBy(e.deltaY < 0 ? 1 : -1);
}

function onKey(e) {
  if (e.target.closest?.("input, select, textarea")) return;
  const mod = e.metaKey || e.ctrlKey;
  const k = e.key.toLowerCase();
  if (mod && k === "s") { e.preventDefault(); save(); return; }
  if (mod && k === "z") { e.preventDefault(); e.shiftKey ? undoRedo(s.redo, s.undo, "after") : undoRedo(s.undo, s.redo, "before"); return; }
  if (mod && k === "y") { e.preventDefault(); undoRedo(s.redo, s.undo, "after"); return; }
  if (mod && k === "a") { e.preventDefault(); selectAll(); return; }
  if (mod && k === "d") { e.preventDefault(); deselect(); return; }
  if (mod && k === "c") { if (s.sel) { e.preventDefault(); copy(false); } return; }
  if (mod && k === "x") { if (s.sel) { e.preventDefault(); copy(true); } return; }
  if (mod) return;   // Cmd-V arrives as a paste event (onPaste)
  if (k === "escape") { deselect(); return; }
  if ((k === "delete" || k === "backspace") && s.sel) { e.preventDefault(); clearSelection(); return; }
  if (e.altKey) return;
  const tool = TOOLS.find(([, , key]) => key.toLowerCase() === k);
  if (tool) { pickTool(tool[0]); return; }
  if (k === "[" || k === "]") { s.size = Math.max(1, Math.min(16, s.size + (k === "]" ? 1 : -1))); s.ui.size.value = s.size; return; }
  if (k === "," || k === ".") { goFrame(s.frame + (k === "." ? 1 : -1)); return; }
  if (k === "+" || k === "=" || k === "-") { zoomBy(k === "-" ? -1 : 1); return; }
  if (k === " ") { e.preventDefault(); s.playing ? stop() : play(); }
}

// ---- new, import, export ---------------------------------------------------------

function newSprite() {
  const w = el("input", { type: "number", min: 1, max: 512, value: 32, "aria-label": "Width" });
  const h = el("input", { type: "number", min: 1, max: 512, value: 32, "aria-label": "Height" });
  const make = () => {
    const doc = D.blank(clampSide(w.value || 32), clampSide(h.value || 32));
    history.replaceState(null, "", "#sprite");
    setDoc(doc);
    s.dirty = true;
    note("New sprite. Not saved yet.");
  };
  note("Size in pixels:", false, w, "x", h, el("button.small", { type: "button", onclick: make }, "Make it"));
}

async function onFile(e) {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const url = URL.createObjectURL(file);
  try { await importPicture(url, file.name.replace(/\.[^.]+$/, "")); } catch (err) { note(err.message, true); }
  finally { URL.revokeObjectURL(url); }
}

// A sheet: ask how many columns and rows, then cut it into frames.
function onSheetFile(e) {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const cols = el("input", { type: "number", min: 1, max: 64, value: 4, "aria-label": "Columns" });
  const rows = el("input", { type: "number", min: 1, max: 64, value: 1, "aria-label": "Rows" });
  note(`${file.name}: frames in`, false, cols, "columns,", rows, "rows", el("button.small", { type: "button", onclick: async () => {
    const url = URL.createObjectURL(file);
    try {
      const doc = await D.fromSheet(url, file.name.replace(/\.[^.]+$/, ""), Math.max(1, +cols.value || 1), Math.max(1, +rows.value || 1));
      history.replaceState(null, "", "#sprite");
      setDoc(doc);
      s.dirty = true;
      note(`Imported ${doc.frames.length} frames of ${doc.width} x ${doc.height}. Not saved yet.`);
    } catch (err) { note(err.message, true); }
    finally { URL.revokeObjectURL(url); }
  } }, "Cut into frames"));
}

const fileStem = () => (s.doc.name || "sprite").replace(/[^\w-]+/g, "-");

function saveBlob(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

// The frames to export (the tag being played, else all) as an animated GIF.
function gifBlob(scale = 1, all = false) {
  const [a, b] = all ? [0, s.doc.frames.length - 1] : playRange();
  const frames = s.doc.frames.slice(a, b + 1);
  return GIF.encode(frames.map((f) => D.ctx(D.flatten(s.doc, f)).getImageData(0, 0, s.doc.width, s.doc.height)),
    frames.map((f) => D.frameMs(s.doc, f)), scale);
}

// The frames to export (the tag being played, else all) as PNGs in a ZIP, with frames.json
// listing each file and its length in ms (the server's animated WebP reads the same ZIP).
async function framesZip(scale = 1) {
  const [a, b] = playRange();
  const frames = s.doc.frames.slice(a, b + 1);
  const files = [], listed = [];
  for (const [i, f] of frames.entries()) {
    const blob = await new Promise((ok) => D.flatten(s.doc, f).toBlob(ok, "image/png"));
    const name = `frame-${String(a + i + 1).padStart(3, "0")}.png`;
    files.push({ name, data: new Uint8Array(await blob.arrayBuffer()) });
    listed.push({ file: name, ms: D.frameMs(s.doc, f) });
  }
  const spec = { name: s.doc.name, width: s.doc.width, height: s.doc.height, scale, tag: s.tag || null, frames: listed };
  files.push({ name: "frames.json", data: new TextEncoder().encode(JSON.stringify(spec, null, 1)) });
  return zip(files);
}

// Lossless animated WebP, made on the server from the frames ZIP (browsers cannot encode one).
async function webpBlob(scale) {
  const r = await fetch("/api/sprites/webp", { method: "POST", credentials: "same-origin", body: await framesZip(scale) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `no WebP (${r.status})`);
  return r.blob();
}

async function download(kind) {
  const stem = fileStem() + (s.tag ? `-${s.tag.replace(/[^\w-]+/g, "-")}` : "");
  try {
    if (kind === "zip") saveBlob(await framesZip(), `${stem}-frames.zip`);
    else if (kind === "webp" || kind === "webp4") saveBlob(await webpBlob(kind === "webp4" ? 4 : 1), `${stem}${kind === "webp4" ? "-4x" : ""}.webp`);
  } catch (err) { note(err.message, true); }
  if (kind === "gif" || kind === "gif4") saveBlob(gifBlob(kind === "gif4" ? 4 : 1), `${stem}${kind === "gif4" ? "-4x" : ""}.gif`);
  else if (kind === "sheet") D.sheet(s.doc).toBlob((b) => saveBlob(b, `${fileStem()}-sheet.png`));
  else if (kind === "frame") D.flatten(s.doc, frameOf()).toBlob((b) => saveBlob(b, `${fileStem()}-frame-${s.frame + 1}.png`));
  else if (kind === "palette") saveBlob(new Blob([E.writeGpl(s.doc.name, s.doc.palette)], { type: "text/plain" }), `${fileStem()}.gpl`);
}

// Saved first, then the animation (or the single frame) and the sheet kept in the Gallery.
async function saveToGallery() {
  if (s.dirty || !s.doc.id) await save();
  if (s.dirty || !s.doc.id) return;
  try {
    const one = s.doc.frames.length === 1;
    const body = one ? await new Promise((ok) => D.flatten(s.doc, s.doc.frames[0]).toBlob(ok, "image/png")) : gifBlob(1, true);
    const r = await fetch(`/api/sprites/${s.doc.id}/render`, { method: "POST", credentials: "same-origin", body });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `not saved (${r.status})`);
    const done = await r.json();
    note(`In the Gallery (collection Sprites): ${done.files.join(" and ")}.`, false,
      el("a", { href: `#gallery/Sprites/${done.job}` }, "Open in Gallery"));
  } catch (e) {
    note(e.message, true);
  }
}

// For the Gallery's "Open in Sprite editor": remember the picture, then open the editor.
export function openPicture(url, name) {
  try { sessionStorage.setItem(IMPORT_KEY, JSON.stringify({ url, name })); } catch { /* storage off */ }
  location.hash = "#sprite/import";
}
