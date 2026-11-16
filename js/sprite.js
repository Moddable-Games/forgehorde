// Sprite editor (Studio section, #sprite[/<id>|/import]): our own pixel editor for
// game sprites, made to order: layers, frames, onion skin and playback, saved on the
// server (/api/sprites) so a person in the page and an agent with a key edit the same
// sprite. Each save carries the revision it started from; the page checks every few
// seconds and reloads changes saved elsewhere (or warns, if it has unsaved work).
// Tweening between frames is the next step (roadmap 7).
import { el, get, send } from "./api.js";
import * as D from "./sprite/doc.js";
import * as P from "./sprite/draw.js";

const TOOLS = [
  ["pencil", "Pencil", "B"], ["eraser", "Eraser", "E"], ["fill", "Fill", "G"], ["picker", "Picker", "I"],
  ["line", "Line", "L"], ["rect", "Rectangle", "R"], ["move", "Move layer", "M"],
];
const IMPORT_KEY = "forge-sprite-import";   // the Gallery leaves {url, name} here
const POLL_MS = 4000;

let s = null;   // the editor's state while the page is open
let gen = 0;    // bumped per render: a load that finishes after the page moved on is dropped

export async function render(view, [sid]) {
  const mine = ++gen;
  s = {
    doc: null, frame: 0, layer: null, tool: "pencil", colour: "#ff8a3d", size: 1, zoom: 12,
    grid: true, onion: true, dirty: false, undo: [], redo: [], playing: null, stroke: null, ui: {},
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
  const unload = (e) => { if (s.dirty) { e.preventDefault(); e.returnValue = ""; } };
  document.addEventListener("keydown", keys);
  window.addEventListener("beforeunload", unload);
  return () => {
    clearInterval(poll);
    stop();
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
  Object.assign(s, { doc, frame, layer, dirty: false, warned: false, undo: [], redo: [] });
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
// bar (sprite, name, save) / tools | stage | colours and layers / timeline

function layout() {
  const u = s.ui;
  u.list = el("select", { "aria-label": "Open a sprite", onchange: (e) => pickSprite(e.target.value) });
  u.name = el("input.sprite-name", { "aria-label": "Sprite name", oninput: (e) => { s.doc.name = e.target.value; touch(); } });
  u.status = el("span.sprite-status", { role: "status" });
  u.file = el("input", { type: "file", accept: "image/*", hidden: true, onchange: onFile });
  u.tools = el("div.sprite-tools", { role: "toolbar", "aria-label": "Tools" });
  u.view = el("canvas.sprite-canvas");
  u.stage = el("div.sprite-stage", { onwheel: onWheel }, el("div.sprite-checker", {}, u.view));
  u.colour = el("input", { type: "color", "aria-label": "Colour", oninput: (e) => (s.colour = e.target.value) });
  u.palette = el("div.sprite-palette");
  u.layers = el("ol.sprite-layers");
  u.opacity = el("input", { type: "range", min: 0, max: 100, "aria-label": "Layer opacity", oninput: onOpacity });
  u.frames = el("ol.sprite-frames");
  u.fps = el("input", { type: "number", min: 1, max: 30, "aria-label": "Frames per second", onchange: (e) => { s.doc.fps = +e.target.value || 8; touch(); } });
  u.play = el("button.small", { type: "button", onclick: () => (s.playing ? stop() : play()) }, "Play");
  u.info = el("span.sprite-info");
  for (const [id, label, key] of TOOLS) {
    u.tools.append(el("button.sprite-tool", { type: "button", "data-tool": id, title: `${label} (${key})`, onclick: () => pickTool(id) },
      el("span", {}, label), el("kbd", {}, key)));
  }
  u.size = el("input", { type: "number", min: 1, max: 16, value: 1, "aria-label": "Brush size", onchange: (e) => (s.size = Math.max(1, +e.target.value || 1)) });
  u.tools.append(el("label.sprite-size", {}, "Size", u.size));

  bindStage();
  return el("div.sprite", {},
    el("div.sprite-bar", {}, u.list, u.name,
      el("button.small", { type: "button", onclick: newSprite }, "New"),
      el("button.small", { type: "button", onclick: () => u.file.click() }, "Import picture"), u.file,
      el("button.small", { type: "button", onclick: exportSheet }, "Export sheet PNG"),
      el("button.small.primary", { type: "button", onclick: () => save() }, "Save"), u.status),
    el("div.sprite-main", {},
      u.tools,
      u.stage,
      el("aside.sprite-side", {},
        el("section", {}, el("h3", {}, "Colour"), el("div.sprite-colour", {}, u.colour,
          el("button.small", { type: "button", onclick: addColour }, "Add to palette")), u.palette),
        el("section", {}, el("h3", {}, "Layers"), u.layers,
          el("label.sprite-opacity", {}, "Opacity", u.opacity),
          el("div.sprite-row", {},
            el("button.small", { type: "button", onclick: addLayer }, "Add"),
            el("button.small", { type: "button", onclick: () => moveLayer(1) }, "Up"),
            el("button.small", { type: "button", onclick: () => moveLayer(-1) }, "Down"),
            el("button.small.danger", { type: "button", onclick: deleteLayer }, "Delete"))))),
    el("div.sprite-timeline", {},
      el("div.sprite-row", {}, u.play, el("label.sprite-fps", {}, "fps", u.fps),
        el("button.small", { type: "button", onclick: () => addFrame(false) }, "Add frame"),
        el("button.small", { type: "button", onclick: () => addFrame(true) }, "Duplicate"),
        el("button.small", { type: "button", onclick: () => moveFrame(-1) }, "Earlier"),
        el("button.small", { type: "button", onclick: () => moveFrame(1) }, "Later"),
        el("button.small.danger", { type: "button", onclick: deleteFrame }, "Delete"),
        el("label.sprite-check", {}, el("input", { type: "checkbox", checked: true, onchange: (e) => { s.onion = e.target.checked; drawStage(); } }), "Onion skin"),
        el("label.sprite-check", {}, el("input", { type: "checkbox", checked: true, onchange: (e) => { s.grid = e.target.checked; drawStage(); } }), "Grid"),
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
// then the frame itself, then the grid, all enlarged by whole pixels.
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
  s.ui.info.textContent = `${doc.width} x ${doc.height} px, frame ${frameIndex + 1} of ${doc.frames.length}, zoom ${zoom}x`;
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

function drawTimeline() {
  s.ui.frames.replaceChildren(...s.doc.frames.map((f, i) => {
    const thumb = D.flatten(s.doc, f);
    thumb.className = "sprite-thumb";
    return el("li" + (i === s.frame ? ".on" : ""), { onclick: () => goFrame(i), title: `Frame ${i + 1}` }, thumb, el("span", {}, String(i + 1)));
  }));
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

function begin([x, y], e) {
  if (!layerOf().visible) { note("This layer is hidden: show it to draw on it.", true); return; }
  const g = D.ctx(celOf());
  const before = g.getImageData(0, 0, s.doc.width, s.doc.height);
  if (s.tool === "picker") {
    const px = D.ctx(D.flatten(s.doc, frameOf())).getImageData(x, y, 1, 1).data;
    if (px[3]) { s.colour = P.rgbaToHex(px[0], px[1], px[2]); s.ui.colour.value = s.colour; drawPalette(); }
    return;
  }
  const work = new ImageData(new Uint8ClampedArray(before.data), before.width, before.height);
  s.stroke = { before, work, start: [x, y], last: [x, y] };
  if (s.tool === "pencil" || s.tool === "eraser") {
    if (e.shiftKey && s.lastPoint) P.line(work, ...s.lastPoint, x, y, paint(), s.size);   // Shift: straight on from the last point
    else P.dab(work, x, y, paint(), s.size);
  } else if (s.tool === "fill") {
    if (x >= 0 && y >= 0 && x < s.doc.width && y < s.doc.height) P.fill(work, x, y, paint());
  }
  show(work);
}

function extend([x, y]) {
  const st = s.stroke;
  if (s.tool === "pencil" || s.tool === "eraser") {
    P.line(st.work, ...st.last, x, y, paint(), s.size);
  } else if (s.tool === "line" || s.tool === "rect") {
    st.work = new ImageData(new Uint8ClampedArray(st.before.data), st.before.width, st.before.height);
    if (s.tool === "line") P.line(st.work, ...st.start, x, y, paint(), s.size);
    else P.rect(st.work, ...st.start, x, y, paint());
  } else if (s.tool === "move") {
    st.work = P.shifted(st.before, x - st.start[0], y - st.start[1]);
  }
  st.last = [x, y];
  show(st.work);
}

function show(img) {
  D.ctx(celOf()).putImageData(img, 0, 0);
  drawStage();
}

function commit() {
  const st = s.stroke;
  s.stroke = null;
  s.lastPoint = st.last;
  const after = D.ctx(celOf()).getImageData(0, 0, s.doc.width, s.doc.height);
  if (after.data.every((v, i) => v === st.before.data[i])) return;
  s.undo.push({ frame: s.frame, layer: s.layer, before: st.before, after });
  if (s.undo.length > 100) s.undo.shift();
  s.redo = [];
  touch();
  drawTimeline();
}

function undoRedo(from, to, key) {
  const step = from.pop();
  if (!step) return;
  const cel = s.doc.frames[step.frame]?.cels[step.layer];
  if (!cel) return;   // the frame or layer has gone since
  D.ctx(cel).putImageData(step[key], 0, 0);
  to.push(step);
  s.frame = step.frame;
  s.layer = step.layer;
  touch();
  drawStage(); drawLayers(); drawTimeline();
}

// ---- layers, frames, colours -------------------------------------------------------

function addLayer() {
  const l = { id: D.newId("l"), name: `Layer ${s.doc.layers.length + 1}`, visible: true, opacity: 1 };
  const at = s.doc.layers.findIndex((x) => x.id === s.layer) + 1;   // just above the current one
  s.doc.layers.splice(at, 0, l);
  for (const f of s.doc.frames) f.cels[l.id] = D.canvas(s.doc.width, s.doc.height);
  s.layer = l.id;
  touch(); drawLayers();
}

function moveLayer(dir) {
  const ls = s.doc.layers, i = ls.findIndex((x) => x.id === s.layer), j = i + dir;
  if (j < 0 || j >= ls.length) return;
  [ls[i], ls[j]] = [ls[j], ls[i]];
  touch(); drawLayers(); drawStage(); drawTimeline();
}

function deleteLayer() {
  if (s.doc.layers.length === 1) { note("A sprite keeps at least one layer.", true); return; }
  const i = s.doc.layers.findIndex((x) => x.id === s.layer);
  const [gone] = s.doc.layers.splice(i, 1);
  for (const f of s.doc.frames) delete f.cels[gone.id];
  s.layer = s.doc.layers[Math.max(0, i - 1)].id;
  touch(); drawLayers(); drawStage(); drawTimeline();
}

function onOpacity(e) {
  layerOf().opacity = +e.target.value / 100;
  touch(); drawStage(); drawTimeline();
}

function addFrame(copy) {
  const cels = {};
  for (const l of s.doc.layers) {
    cels[l.id] = D.canvas(s.doc.width, s.doc.height);
    if (copy) D.ctx(cels[l.id]).drawImage(frameOf().cels[l.id], 0, 0);
  }
  s.doc.frames.splice(s.frame + 1, 0, { cels });
  touch();
  goFrame(s.frame + 1);
}

function moveFrame(dir) {
  const fs = s.doc.frames, j = s.frame + dir;
  if (j < 0 || j >= fs.length) return;
  [fs[s.frame], fs[j]] = [fs[j], fs[s.frame]];
  touch();
  goFrame(j);
}

function deleteFrame() {
  if (s.doc.frames.length === 1) { note("A sprite keeps at least one frame.", true); return; }
  s.doc.frames.splice(s.frame, 1);
  touch();
  goFrame(Math.min(s.frame, s.doc.frames.length - 1));
}

function addColour() {
  if (!s.doc.palette.includes(s.colour)) { s.doc.palette.push(s.colour); touch(); }
  drawPalette();
}

// ---- playback, zoom, keys --------------------------------------------------------

function play() {
  if (s.doc.frames.length < 2) { note("Add a second frame to play an animation."); return; }
  let i = s.frame;
  s.playing = setInterval(() => { i = (i + 1) % s.doc.frames.length; drawStage(i); }, 1000 / s.doc.fps);
  s.ui.play.textContent = "Stop";
}

function stop() {
  if (!s?.playing) return;
  clearInterval(s.playing);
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
  if (mod || e.altKey) return;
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
    const doc = D.blank(Math.min(512, Math.max(1, +w.value || 32)), Math.min(512, Math.max(1, +h.value || 32)));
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

function exportSheet() {
  D.sheet(s.doc).toBlob((blob) => {
    const a = el("a", { href: URL.createObjectURL(blob), download: `${(s.doc.name || "sprite").replace(/[^\w-]+/g, "-")}-sheet.png` });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });
}

// For the Gallery's "Open in Sprite editor": remember the picture, then open the editor.
export function openPicture(url, name) {
  try { sessionStorage.setItem(IMPORT_KEY, JSON.stringify({ url, name })); } catch { /* storage off */ }
  location.hash = "#sprite/import";
}
