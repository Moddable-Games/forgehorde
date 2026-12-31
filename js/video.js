// Video editor (Edit section, #video[/<id>|/import]): our own editor for cutting the
// pictures, videos and sounds the tools make into a film. Visual tracks hold pictures,
// videos and titles that move, scale and fade over each clip (a parallax scene comes in
// as one track per depth layer, still editable); audio tracks hold sounds. Films are
// saved on the server (/api/films) like sprites and songs, so a person here and an
// agent with a key work on the same film; each save carries the revision it started
// from, and the page follows saves made elsewhere. A render is recorded in the browser
// and kept in the Gallery (WebM and MP4), so a film feeds other tools in turn.
import { el, get, send } from "./api.js";
import * as D from "./film/doc.js";
import * as P from "./film/draw.js";
import { Engine } from "./film/engine.js";
import * as ISF from "./fx/isf.js";
import * as FX from "./fx/controls.js";
import * as K from "./fx/keys.js";
import * as X from "./film/export.js";
import * as F from "./film/frames.js";
import * as Loud from "./audio/loudness.js";
import * as Panels from "./film/panels.js";
import * as M from "./fx/mods.js";
import { toolButton } from "./use-tool.js";

const IMPORT_KEY = "forge-video-import";   // the Gallery leaves {src, kind, name} here
const POLL_MS = 4000;
const SNAP_PX = 8;
const SIZES = [["1280x720", "1280 x 720 (16:9)"], ["1920x1080", "1920 x 1080 (16:9)"],
  ["720x1280", "720 x 1280 (9:16)"], ["1080x1080", "1080 x 1080 (square)"], ["1344x768", "1344 x 768 (parallax scenes)"]];
const GIFS = [["0", "None"], ["480", "480 px wide"], ["640", "640 px wide"], ["800", "800 px wide"], ["1080", "1080 px wide"]];   // up to 30 s
const FONTS = [["Inter, system-ui, sans-serif", "Sans"], ["'Bebas Neue', Impact, 'Arial Narrow', sans-serif", "Condensed"],
  ["Georgia, 'Times New Roman', serif", "Serif"], ["'JetBrains Mono', ui-monospace, monospace", "Mono"]];
// Movement presets: what the clip does over its length (x, y in frame pixels from centre).
const MOVES = {
  still: () => [{}, {}],
  "push in": () => [{ scale: 1 }, { scale: 1.12 }],
  "pull out": () => [{ scale: 1.12 }, { scale: 1 }],
  "pan left": (d) => [{ x: d.width * 0.05, scale: 1.12 }, { x: -d.width * 0.05, scale: 1.12 }],
  "pan right": (d) => [{ x: -d.width * 0.05, scale: 1.12 }, { x: d.width * 0.05, scale: 1.12 }],
  rise: (d) => [{ y: d.height * 0.06 }, { y: 0 }],
};

let s = null;   // the editor's state while the page is open
let gen = 0;    // bumped per render: a load that finishes after the page moved on is dropped
const engine = new Engine();   // kept across visits: decoded media stays cached

export async function render(view, [fid]) {
  const mine = ++gen;
  s = {
    doc: D.blank(), engine, x0: 0, zoom: 60, time: 0, track: null, clip: null,
    dirty: false, warned: false, undo: [], redo: [], drag: null, raf: 0, boxes: [],
    snapLine: null, recording: false, gallery: [], filter: "all", ui: {}, c: null,
  };
  view.append(layout());
  s.c = P.colours(view);
  engine.onChange = () => schedule();
  ISF.whenReady(() => schedule());   // an effect finished compiling: draw it
  ISF.catalogue().then(() => { if (s) drawInspector(); }).catch(() => {});
  const sizer = new ResizeObserver(() => sizeTimeline());
  sizer.observe(s.ui.timeBox);
  try {
    if (fid === "import") await importFromGallery(mine);
    else if (fid) await open(fid, mine);
    else await openLatestOrBlank(mine);
  } catch (e) {
    if (mine !== gen) return;
    note(e.message, true);
    setDoc(D.blank());
  }
  loadBin(mine);
  const poll = setInterval(checkServer, POLL_MS);
  const keys = (e) => onKey(e);
  const unload = (e) => { if (s.dirty) { e.preventDefault(); e.returnValue = ""; } };
  document.addEventListener("keydown", keys);
  window.addEventListener("beforeunload", unload);
  return () => {
    clearInterval(poll);
    sizer.disconnect();
    stop();
    engine.onChange = null;
    document.removeEventListener("keydown", keys);
    window.removeEventListener("beforeunload", unload);
  };
}

// ---- documents: open, save, follow the server -----------------------------------

async function open(fid, mine = gen) {
  const doc = D.fromJson(await get(`/api/films/${fid}`));
  if (mine === gen) { setDoc(doc); refreshList(); }
}

async function openLatestOrBlank(mine) {
  const list = await get("/api/films");
  if (mine !== gen) return;
  if (list.length) {
    await open(list[0].id, mine);
    if (mine === gen) history.replaceState(null, "", `#video/${list[0].id}`);
  } else setDoc(D.blank());
  refreshList();
}

async function importFromGallery(mine) {
  let pick = null;
  try { pick = JSON.parse(sessionStorage.getItem(IMPORT_KEY) || "null"); } catch { /* storage off */ }
  if (!pick) return openLatestOrBlank(mine);
  sessionStorage.removeItem(IMPORT_KEY);
  const doc = D.blank();
  doc.name = pick.name || "Untitled film";
  setDoc(doc);
  refreshList();
  await addMedia(pick.src, pick.kind, pick.name);
}

function setDoc(doc, keepPlace = false) {
  stop();
  const track = keepPlace && doc.tracks.some((t) => t.id === s.track) ? s.track : doc.tracks[0]?.id || null;
  const clip = keepPlace && doc.tracks.some((t) => t.clips.some((c) => c.id === s.clip)) ? s.clip : null;
  Object.assign(s, { doc, track, clip, dirty: false, warned: false });
  if (!keepPlace) Object.assign(s, { undo: [], redo: [], x0: 0, time: 0 });
  engine.loadAll(doc, (err) => note(err.message, true));
  sizePreview();
  drawHead();
  drawTracks();
  drawInspector();
}

async function save(asCopy = false) {
  const body = D.toJson(s.doc);
  if (asCopy) { delete body.id; body.name = `${s.doc.name} (copy)`; }
  try {
    const saved = await send("PUT", "/api/films", { film: body, base_rev: asCopy ? null : s.doc.rev });
    Object.assign(s.doc, { id: saved.id, rev: saved.rev, name: saved.name, by: saved.by });
    s.dirty = false;
    history.replaceState(null, "", `#video/${saved.id}`);
    note(`Saved (revision ${saved.rev}).`);
    refreshList();
    drawHead();
    return true;
  } catch (e) {
    if (/changed since you opened it/.test(e.message)) conflict();
    else note(e.message, true);
    return false;
  }
}

function conflict() {
  note("Someone else saved this film after you opened it.", true,
    el("button.small", { type: "button", onclick: () => open(s.doc.id).then(() => note("Reloaded their version.")) }, "Load theirs (drops your changes)"),
    el("button.small", { type: "button", onclick: () => save(true) }, "Save yours as a copy"));
}

// Another editor (a person, or an agent through the API) saved: follow it, or warn.
async function checkServer() {
  if (!s.doc?.id || s.drag || s.recording || document.hidden) return;
  const list = await get("/api/films").catch(() => null);
  const mine = list?.find((x) => x.id === s.doc.id);
  if (!mine || mine.rev <= s.doc.rev) return;
  if (s.dirty) {
    if (!s.warned) conflict();
    s.warned = true;
    return;
  }
  // their change comes in as one step: Undo takes it back (and Save keeps that)
  const before = JSON.stringify(D.toJson(s.doc));
  setDoc(D.fromJson(await get(`/api/films/${s.doc.id}`)), true);
  s.undo.push(before);
  s.redo = [];
  note(`Updated: ${mine.by} saved revision ${mine.rev}. Undo (Cmd-Z) takes their change back.`);
}

async function refreshList() {
  const list = await get("/api/films").catch(() => []);
  s.ui.list.replaceChildren(el("option", { value: "" }, list.length ? "Open a film..." : "No saved films yet"),
    ...list.map((x) => el("option", { value: x.id, selected: x.id === s.doc.id }, `${x.name} (${D.clock(x.length || 0)})`)));
}

async function pickFilm(id) {
  if (!id || id === s.doc.id) return;
  if (s.dirty) {
    note("Unsaved changes.", true,
      el("button.small", { type: "button", onclick: () => { s.dirty = false; pickFilm(id); } }, "Open anyway (drops them)"));
    s.ui.list.value = s.doc.id || "";
    return;
  }
  await open(id);
  history.replaceState(null, "", `#video/${id}`);
}

function newFilm() {
  setDoc(D.blank());
  history.replaceState(null, "", "#video");
  refreshList();
  note("New film. Add pictures, videos or sounds from the media on the left.");
}

// ---- layout ------------------------------------------------------------------------
// bar / media | preview | inspector / timeline tools / track heads | timeline

function layout() {
  const u = s.ui;
  u.list = el("select", { "aria-label": "Open a film", onchange: (e) => pickFilm(e.target.value) });
  u.name = el("input.video-name", { "aria-label": "Film name", oninput: (e) => { s.doc.name = e.target.value; touch(); } });
  u.size = el("select", { "aria-label": "Frame size", onchange: (e) => change(() => {
    const [w, h] = e.target.value.split("x").map(Number);
    s.doc.width = w; s.doc.height = h; sizePreview(); }) },
  SIZES.map(([v, label]) => el("option", { value: v }, label)));
  u.fps = el("input", { type: "number", min: 1, max: 60, "aria-label": "Frames per second",
    onchange: (e) => change(() => { s.doc.fps = Math.min(60, Math.max(1, Math.round(+e.target.value) || 30)); }) });
  u.length = el("input", { type: "number", min: 0.1, max: 3600, step: 0.1, "aria-label": "Length in seconds",
    onchange: (e) => change(() => { s.doc.length = Math.min(3600, Math.max(0.1, +e.target.value || 10)); }) });
  u.play = el("button.small.primary", { type: "button", onclick: togglePlay, title: "Play or stop (space)" }, "Play");
  u.time = el("span.video-time", { "aria-live": "off" });
  u.status = el("span.video-status", { role: "status" });
  u.preview = el("canvas.video-preview");
  u.previewBox = el("div.video-preview-box", {}, u.preview);
  u.inspector = el("aside.video-inspector", { "aria-label": "Inspector" });
  u.search = el("input", { type: "search", placeholder: "Search media", "aria-label": "Search media", oninput: drawBin });
  u.kinds = el("select", { "aria-label": "Kind of media", onchange: (e) => { s.filter = e.target.value; drawBin(); } },
    [["all", "All"], ["image", "Pictures"], ["video", "Videos"], ["audio", "Sounds"], ["scene", "Parallax scenes"]]
      .map(([v, label]) => el("option", { value: v }, label)));
  u.bin = el("div.video-bin-list");
  u.heads = el("div.video-heads");
  u.timeline = el("canvas.video-timeline");
  u.timeBox = el("div.video-time-box", {}, u.timeline);
  u.zoom = el("input", { type: "range", min: 8, max: 400, value: s.zoom, "aria-label": "Timeline zoom",
    oninput: (e) => { zoomAround(+e.target.value, s.time); } });
  bindPreview();
  bindTimeline();
  return el("div.video", {},
    el("div.video-bar", {}, u.list, u.name,
      el("label.video-field", {}, "Frame", u.size), el("label.video-field", {}, "fps", u.fps),
      el("label.video-field", {}, "Seconds", u.length),
      u.play,
      el("button.small", { type: "button", onclick: () => seek(0), title: "Back to the start (Home)" }, "To start"),
      u.time,
      el("button.small", { type: "button", onclick: newFilm }, "New"),
      el("button.small", { type: "button", onclick: renderToGallery, title: "Render the film (frame by frame, faster than playing it) and keep it in the Gallery as MP4 and WebM" }, "Render to Gallery"),
      el("button.small", { type: "button", onclick: () => frames([s.time]), title: "Keep the frame at the play head in the Gallery as a PNG" }, "Grab frame"),
      el("button.small", { type: "button", onclick: () => frames(null), title: "Twelve frames spread over the film in one picture, with their times, kept in the Gallery (with each frame)" }, "Contact sheet"),
      el("button.small.primary", { type: "button", onclick: () => save() }, "Save"), u.status),
    el("div.video-main", {},
      el("section.video-bin", { "aria-label": "Media" },
        el("div.video-bin-head", {}, u.search, u.kinds), u.bin),
      u.previewBox,
      u.inspector),
    el("div.video-tools", { role: "toolbar", "aria-label": "Timeline" },
      el("button.small", { type: "button", onclick: addText, title: "A title at the play head" }, "Add text"),
      el("button.small", { type: "button", onclick: addEffect, title: "An effect (weather, glitch...) over everything below it, at the play head" }, "Add effect"),
      el("button.small", { type: "button", onclick: addTransition, title: "A transition across the cut at the play head (it spans a second either side)" }, "Add transition"),
      el("button.small", { type: "button", onclick: split, title: "Cut the chosen clip at the play head (S)" }, "Split"),
      el("button.small", { type: "button", onclick: deleteClip, title: "Delete the chosen clip (Delete)" }, "Delete clip"),
      el("button.small", { type: "button", onclick: () => change(() => { s.track = D.addTrack(s.doc, "visual", "Visual").id; }) }, "Add visual track"),
      el("button.small", { type: "button", onclick: () => change(() => { s.track = D.addTrack(s.doc, "audio", "Sound").id; }) }, "Add audio track"),
      el("button.small", { type: "button", onclick: () => change(() => { s.doc.length = Math.max(0.1, Math.round(D.endOf(s.doc) * 100) / 100); }), title: "Length to the end of the last clip" }, "Fit length"),
      el("label.video-zoom", {}, "Zoom", u.zoom)),
    el("div.video-lanes", {},
      el("div.video-heads-col", {}, el("div.video-ruler-gap"), u.heads),
      u.timeBox));
}

function note(text, bad = false, ...actions) {
  s.ui.status.className = "video-status" + (bad ? " bad" : "");
  s.ui.status.replaceChildren(text, ...actions);
}

function touch() {
  s.dirty = true;
  s.ui.status.className = "video-status";
  s.ui.status.textContent = "Unsaved changes";
}

// Every edit goes through here: one undo step, then redraw.
function change(fn, rebuild = true) {
  remember();
  fn();
  touch();
  drawHead();
  if (rebuild) drawTracks(); else schedule();
  drawInspector();
}

function remember() {
  s.undo.push(JSON.stringify(D.toJson(s.doc)));
  if (s.undo.length > 100) s.undo.shift();
  s.redo = [];
}

function undo(back = true) {
  const from = back ? s.undo : s.redo, to = back ? s.redo : s.undo;
  if (!from.length) return;
  to.push(JSON.stringify(D.toJson(s.doc)));
  const keep = { id: s.doc.id, rev: s.doc.rev, by: s.doc.by };
  s.doc = Object.assign(D.fromJson(JSON.parse(from.pop())), keep);
  if (!findClip(s.clip)) s.clip = null;
  touch();
  sizePreview();
  drawHead();
  drawTracks();
  drawInspector();
}

function drawHead() {
  const u = s.ui, d = s.doc;
  if (document.activeElement !== u.name) u.name.value = d.name;
  if (document.activeElement !== u.fps) u.fps.value = d.fps;
  if (document.activeElement !== u.length) u.length.value = d.length;
  const size = `${d.width}x${d.height}`;
  if (![...u.size.options].some((o) => o.value === size)) u.size.append(el("option", { value: size }, `${d.width} x ${d.height}`));
  u.size.value = size;
}

function drawTracks() {
  s.ui.heads.replaceChildren(...s.doc.tracks.map(trackHead));
  sizeTimeline();
}

function trackHead(t) {
  const on = s.track === t.id;
  const key = t.kind === "visual" ? "hidden" : "mute";
  return el("div.video-head" + (on ? ".on" : ""), { "data-kind": t.kind, onclick: (e) => {
    if (e.target.closest("button, input")) return;
    s.track = t.id; drawTracks(); } },
    el("span.video-kind", { title: t.kind === "visual" ? "Visual track" : "Audio track" }, t.kind === "visual" ? "V" : "A"),
    el("input.video-track-name", { value: t.name, "aria-label": "Track name",
      onchange: (e) => change(() => { t.name = e.target.value.slice(0, 60) || t.name; }) }),
    el("div.video-head-buttons", {},
    el("button.small.video-toggle", { type: "button", "aria-pressed": String(!!t[key]), title: key === "hidden" ? "Hide" : "Mute",
      onclick: () => change(() => { t[key] = !t[key]; }) }, key === "hidden" ? "Hide" : "Mute"),
    el("button.small", { type: "button", title: "Move up (in front)", onclick: () => moveTrack(t, -1) }, "Up"),
    el("button.small", { type: "button", title: "Move down (behind)", onclick: () => moveTrack(t, 1) }, "Down"),
    el("button.small.danger", { type: "button", title: "Delete this track and its clips", onclick: () => change(() => {
      s.doc.tracks.splice(s.doc.tracks.indexOf(t), 1);
      if (s.track === t.id) s.track = s.doc.tracks[0]?.id || null;
      if (!findClip(s.clip)) s.clip = null; }) }, "Delete")));
}

function moveTrack(t, by) {
  const i = s.doc.tracks.indexOf(t), j = i + by;
  if (j < 0 || j >= s.doc.tracks.length) return;
  change(() => { s.doc.tracks.splice(i, 1); s.doc.tracks.splice(j, 0, t); });
}

function findClip(id) {
  for (const t of s.doc.tracks) for (const c of t.clips) if (c.id === id) return [t, c];
  return null;
}

const selected = () => findClip(s.clip)?.[1] || null;
const selectedTrack = () => s.doc.tracks.find((t) => t.id === s.track) || null;

function choose(track, clip) {
  s.track = track?.id ?? s.track;
  s.clip = clip?.id ?? null;
  drawTracks();
  drawInspector();
}

// ---- canvases ----------------------------------------------------------------------

function sizePreview() {
  const c = s.ui.preview;
  c.width = s.doc.width;
  c.height = s.doc.height;
  s.ui.previewBox.style.setProperty("--ratio", `${s.doc.width} / ${s.doc.height}`);
  schedule();
}

function sizeTimeline() {
  const dpr = window.devicePixelRatio || 1, box = s.ui.timeBox, c = s.ui.timeline;
  const w = Math.max(100, box.clientWidth), h = P.RULER + Math.max(1, s.doc.tracks.length) * P.LANE;
  c.style.width = `${w}px`;
  c.style.height = `${h}px`;
  c.width = Math.round(w * dpr);
  c.height = Math.round(h * dpr);
  c.dpr = dpr;
  schedule();
}

// One redraw per animation frame, however many changes asked for it.
function schedule() {
  if (s.raf) return;
  s.raf = requestAnimationFrame(() => { s.raf = 0; drawAll(); });
}

function drawAll() {
  if (!s) return;
  drawFrame();
  const c = selected();
  if (!engine.play && c && K.keyed(c) && s.inspectorAt !== s.time) drawInspector();   // its controls show the values at the play head
  P.timeline(s.ui.timeline, s, s.c);
  s.ui.time.textContent = `${D.clock(s.time)} / ${D.clock(s.doc.length)}`;
}

function drawFrame() {
  const g = s.ui.preview.getContext("2d");
  s.boxes = [];
  engine.draw(g, s.doc, s.time, s.boxes);
  const box = s.boxes.find((b) => b.clip.id === s.clip);
  if (box && !engine.play) {   // the chosen clip's outline (preview only, never recorded)
    const lw = Math.max(2, s.doc.width / 400);
    g.save();
    g.strokeStyle = s.c.accent;
    g.lineWidth = lw;
    g.setLineDash([lw * 4, lw * 3]);
    g.strokeRect(box.x, box.y, box.w, box.h);
    if (box.clip.panel) {   // its corners, to drag
      g.fillStyle = s.c.accent;
      for (const [x, y] of Panels.corners(box.clip.panel)) g.fillRect(x - lw * 3, y - lw * 3, lw * 6, lw * 6);
    }
    g.restore();
  }
}

const PANEL_REACH = 9;   // screen px round a panel's edge and corners that take hold of it

// The chosen clip's panel edge or corner under the pointer, or null.
function panelGrab(x, y) {
  const c = selected();
  if (!c?.panel || !D.covers(c, s.time)) return null;
  const r = s.ui.preview.getBoundingClientRect();
  return Panels.grabAt(c.panel, x, y, PANEL_REACH / Math.min(r.width / s.doc.width, r.height / s.doc.height));
}

// ---- playback ----------------------------------------------------------------------

function togglePlay() {
  if (engine.play) stop(); else play();
}

function play() {
  if (s.recording) return;
  if (s.time >= s.doc.length - 0.01) s.time = 0;
  engine.start(s.doc, s.time);
  s.ui.play.textContent = "Stop";
  const tick = () => {
    if (!engine.play || !s) return;
    const t = engine.now();
    if (t >= s.doc.length) { s.time = s.doc.length; stop(); return; }
    s.time = t;
    follow();
    drawAll();
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function stop() {
  engine.stop();
  if (s?.ui.play) s.ui.play.textContent = "Play";
  schedule();
}

function seek(t) {
  const playing = !!engine.play;
  stop();
  s.time = Math.min(Math.max(0, t), s.doc.length);
  follow();
  if (playing) play(); else schedule();
}

// Keep the play head in view on the timeline.
function follow() {
  const w = s.ui.timeBox.clientWidth, x = P.xOf(s, s.time);
  if (x > w - 40 || x < 0) s.x0 = Math.max(0, s.time - 40 / s.zoom);
}

function zoomAround(zoom, t) {
  const x = P.xOf(s, t);
  s.zoom = Math.min(400, Math.max(8, zoom));
  s.x0 = Math.max(0, t - x / s.zoom);
  s.ui.zoom.value = s.zoom;
  schedule();
}

// ---- the preview: click a clip in the picture to choose it, drag to move it ---------

function framePoint(e) {   // the canvas is letterboxed in its box (object-fit: contain)
  const r = s.ui.preview.getBoundingClientRect(), W = s.doc.width, H = s.doc.height;
  const k = Math.min(r.width / W, r.height / H);
  const left = r.left + (r.width - W * k) / 2, top = r.top + (r.height - H * k) / 2;
  return [(e.clientX - left) / k, (e.clientY - top) / k];
}

function bindPreview() {
  const c = s.ui.preview;
  c.addEventListener("pointerdown", (e) => {
    if (engine.play || s.recording) return;
    const [x, y] = framePoint(e);
    const grab = panelGrab(x, y);
    if (grab) {
      const clip = selected();
      remember();
      s.drag = { kind: "panel", x, y, grab, clip, was: { ...clip.panel }, moved: false };
      c.setPointerCapture(e.pointerId);
      return;
    }
    const hit = [...s.boxes].reverse().find((b) => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
    if (!hit) { choose(null, null); return; }
    const [track, clip] = findClip(hit.clip.id);
    choose(track, clip);
    remember();
    s.drag = { kind: "frame", x, y, from: { ...clip.from }, to: { ...clip.to }, path: (clip.path || []).map((q) => ({ ...q })), clip, moved: false };
    c.setPointerCapture(e.pointerId);
  });
  c.addEventListener("pointermove", (e) => {
    const d = s.drag;
    const [x, y] = framePoint(e);
    if (!d) {
      const g = panelGrab(x, y);
      c.style.cursor = !g ? "" : g.edge ? "move" : g.corner % 2 ? "nesw-resize" : "nwse-resize";
      return;
    }
    if (d.kind !== "frame" && d.kind !== "panel") return;
    const dx = x - d.x, dy = y - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 3) return;
    d.moved = true;
    if (d.kind === "panel") {
      Object.assign(d.clip.panel, Panels.dragged(d.was, d.grab, dx, dy));
      touch();
      schedule();
      return;
    }
    d.clip.from.x = Math.round(d.from.x + dx); d.clip.from.y = Math.round(d.from.y + dy);
    d.clip.to.x = Math.round(d.to.x + dx); d.clip.to.y = Math.round(d.to.y + dy);
    (d.clip.path || []).forEach((q, i) => { q.x = Math.round(d.path[i].x + dx); q.y = Math.round(d.path[i].y + dy); });
    touch();
    schedule();
  });
  const end = () => {
    const d = s.drag;
    if (d?.kind !== "frame" && d?.kind !== "panel") return;
    if (!d.moved) s.undo.pop();
    s.drag = null;
    drawInspector();
  };
  c.addEventListener("pointerup", end);
  c.addEventListener("pointercancel", end);
}

// ---- the timeline: seek on the ruler; move, trim and choose clips -------------------

function laneAt(y) {
  const i = Math.floor((y - P.RULER) / P.LANE);
  return y >= P.RULER && i >= 0 && i < s.doc.tracks.length ? s.doc.tracks[i] : null;
}

function clipAt(t, x) {
  const sec = P.tOf(s, x);
  return [...t.clips].reverse().find((c) => sec >= c.at && sec <= c.at + c.length) || null;
}

// The key or movement point under (x, y in the lane), as {list, i, path}: effect keys sit
// along the bottom of a clip, movement points along the top (js/film/draw.js).
function keyUnder(clip, x, y) {
  const near = (list, ky) => list ? list.findIndex((q) => Math.abs(P.xOf(s, clip.at + q.t) - x) <= 5 && Math.abs(y - ky) <= 6) : -1;
  let i = near(clip.path, 11);
  if (i >= 0) return { list: clip.path, i, path: true };
  i = near(clip.keys, P.LANE - 11);
  return i >= 0 ? { list: clip.keys, i, path: false } : null;
}

// Times a moving edge snaps to: clip edges on every track, the play head, zero.
function snap(sec, skip) {
  let best = null, gap = SNAP_PX / s.zoom;
  const consider = (v) => { if (Math.abs(v - sec) < gap) { gap = Math.abs(v - sec); best = v; } };
  consider(0); consider(s.time);
  if (s.doc.bpm) {   // the nearest beat
    const beat = 60 / s.doc.bpm, b0 = s.doc.beat0 || 0;
    consider(b0 + Math.round((sec - b0) / beat) * beat);
  }
  for (const t of s.doc.tracks) for (const c of t.clips) if (c !== skip) { consider(c.at); consider(c.at + c.length); }
  return best;
}

function bindTimeline() {
  const c = s.ui.timeline;
  const pos = (e) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  c.addEventListener("pointerdown", (e) => {
    if (s.recording) return;
    const [x, y] = pos(e);
    c.setPointerCapture(e.pointerId);
    if (y < P.RULER) { s.drag = { kind: "seek" }; seek(P.tOf(s, x)); return; }
    const t = laneAt(y);
    if (!t) return;
    const clip = clipAt(t, x);
    if (!clip) { choose(t, null); seek(P.tOf(s, x)); s.drag = { kind: "seek" }; return; }
    choose(t, clip);
    const top = P.RULER + s.doc.tracks.indexOf(t) * P.LANE;
    const grab = keyUnder(clip, x, y - top);
    if (grab) {
      remember();
      s.drag = { kind: "key", x, clip, track: t, ...grab, t0: grab.list[grab.i].t, moved: false };
      return;
    }
    const left = P.xOf(s, clip.at), right = P.xOf(s, clip.at + clip.length);
    const mode = x - left < 7 ? "trim-left" : right - x < 7 ? "trim-right" : "move";
    remember();
    s.drag = { kind: mode, x, clip, track: t, orig: JSON.parse(JSON.stringify(clip)), moved: false };
  });
  c.addEventListener("pointermove", (e) => {
    const [x, y] = pos(e);
    const d = s.drag;
    if (!d) {
      const t = laneAt(y), clip = t && clipAt(t, x);
      const edge = clip && (x - P.xOf(s, clip.at) < 7 || P.xOf(s, clip.at + clip.length) - x < 7);
      const onKey = clip && keyUnder(clip, x, y - (P.RULER + s.doc.tracks.indexOf(t) * P.LANE));
      c.style.cursor = y < P.RULER ? "text" : onKey ? "col-resize" : edge ? "ew-resize" : clip ? "grab" : "default";
      return;
    }
    if (d.kind === "seek") { seek(P.tOf(s, x)); return; }
    if (d.kind === "key") {
      if (!d.moved && Math.abs(x - d.x) < 3) return;
      d.moved = true;
      // between its neighbours (a frame clear), so the keys stay in order
      const frame = 1 / (s.doc.fps || 30), list = d.list, i = d.i;
      const lo = i > 0 ? list[i - 1].t + frame : d.path ? frame : 0;
      const hi = i < list.length - 1 ? list[i + 1].t - frame : d.path ? d.clip.length - frame : d.clip.length;
      let t = d.t0 + (x - d.x) / s.zoom;
      const sn = snap(d.clip.at + t, null);
      if (sn !== null) { t = sn - d.clip.at; s.snapLine = sn; } else s.snapLine = null;
      list[i].t = Math.round(Math.min(hi, Math.max(lo, t)) * 1000) / 1000;
      touch();
      schedule();
      return;
    }
    const dt = (x - d.x) / s.zoom;
    if (!d.moved && Math.abs(x - d.x) < 3 && laneAt(y) === d.track) return;
    d.moved = true;
    const k = d.clip, o = d.orig;
    s.snapLine = null;
    if (d.kind === "move") {
      let at = Math.max(0, o.at + dt);
      const a = snap(at, k), b = snap(at + o.length, k);
      if (a !== null) { at = a; s.snapLine = a; } else if (b !== null) { at = b - o.length; s.snapLine = b; }
      k.at = round(Math.max(0, at));
      const to = laneAt(y);
      if (to && to !== d.track && to.kind === d.track.kind) {
        d.track.clips.splice(d.track.clips.indexOf(k), 1);
        to.clips.push(k);
        d.track = to;
        s.track = to.id;
        drawTracks();
      }
    } else if (d.kind === "trim-left") {
      const rate = k.type === "video" ? k.rate || 1 : 1;
      let at = Math.min(o.at + o.length - 0.1, Math.max(0, o.at + dt));
      const sn = snap(at, k); if (sn !== null && sn < o.at + o.length - 0.1) { at = sn; s.snapLine = sn; }
      if ("offset" in o) at = Math.max(at, o.at - o.offset / rate);   // not before the media starts
      k.at = round(at);
      k.length = round(o.length - (at - o.at));
      const shift = at - o.at;   // keys and points stay where they are in the film
      if (o.keys) k.keys = o.keys.map((q) => ({ ...q, t: round(Math.max(0, q.t - shift)) })).filter((q, n, all) => n === all.length - 1 || all[n + 1].t > 0);
      if (o.path) { k.path = o.path.map((q) => ({ ...q, t: round(q.t - shift) })).filter((q) => q.t > 0); if (!k.path.length) delete k.path; }
      if ("offset" in o) k.offset = round(o.offset + (at - o.at) * rate);
    } else {
      let end = Math.max(o.at + 0.1, o.at + o.length + dt);
      const sn = snap(end, k); if (sn !== null && sn > o.at + 0.1) { end = sn; s.snapLine = sn; }
      if (k.type === "audio") {
        const sd = engine.loaded.get(k.src)?.buffer.duration;
        if (sd) end = Math.min(end, o.at + sd - o.offset);
      }
      k.length = round(end - o.at);
    }
    touch();
    schedule();
  });
  const end = () => {
    const d = s.drag;
    if (!d) return;
    if (d.kind !== "seek" && !d.moved) s.undo.pop();
    if (d.kind === "key" && !d.moved) seek(d.clip.at + d.list[d.i].t);   // a click on a key goes to it
    s.drag = null;
    s.snapLine = null;
    drawInspector();
    schedule();
  };
  c.addEventListener("pointerup", end);
  c.addEventListener("pointercancel", end);
  c.addEventListener("wheel", (e) => {
    e.preventDefault();
    const [x] = pos(e);
    if (e.ctrlKey || e.metaKey) zoomAround(s.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), P.tOf(s, x));
    else { s.x0 = Math.max(0, s.x0 + (e.deltaX || e.deltaY) / s.zoom); schedule(); }
  }, { passive: false });
  // media dragged in from the bin
  c.addEventListener("dragover", (e) => { if (e.dataTransfer.types.includes("application/x-forge-media")) e.preventDefault(); });
  c.addEventListener("drop", (e) => {
    const raw = e.dataTransfer.getData("application/x-forge-media");
    if (!raw) return;
    e.preventDefault();
    const [x, y] = pos(e);
    const m = JSON.parse(raw);
    addMedia(m.src, m.kind, m.name, { at: Math.max(0, P.tOf(s, x)), track: laneAt(y) });
  });
}

const round = (x) => Math.round(x * 1000) / 1000;

// ---- media: the Gallery's pictures, videos, sounds and parallax scenes -------------

async function loadBin(mine) {
  const items = await get("/api/gallery").catch(() => []);
  if (mine !== gen) return;
  const out = [];
  for (const i of items) {
    const name = i.label || i.file;
    if (i.parts?.some((p) => p.file === "scene.json")) out.push({ kind: "scene", job: i.job, name, thumb: i.parts.find((p) => p.thumb)?.thumb, when: i.made });
    if (["image", "video", "audio"].includes(i.kind)) out.push({ kind: i.kind, src: D.srcOf(i.job, i.file), name, file: i.file, thumb: i.thumb, tool: i.tool_name, when: i.made });
  }
  s.gallery = out;
  drawBin();
}

function drawBin() {
  const q = s.ui.search.value.trim().toLowerCase();
  const shown = s.gallery.filter((m) => (s.filter === "all" || m.kind === s.filter)
    && (!q || `${m.name} ${m.file || ""} ${m.tool || ""}`.toLowerCase().includes(q))).slice(0, 240);
  s.ui.bin.replaceChildren(...(shown.length ? shown.map(binItem) : [el("p.video-hint", {}, "Nothing here yet. Tools' pictures, videos and sounds appear here once they finish.")]));
}

const KIND_LABEL = { image: "Picture", video: "Video", audio: "Sound", scene: "Parallax scene" };

function binItem(m) {
  const thumb = m.thumb ? el("img", { src: m.thumb, alt: "", loading: "lazy" }) : el("span.video-media-kind", {}, KIND_LABEL[m.kind]);
  const add = () => (m.kind === "scene" ? addScene(m) : addMedia(m.src, m.kind, m.name));
  const b = el("button.video-media", { type: "button", draggable: m.kind !== "scene" ? "true" : "false", "data-kind": m.kind,
    title: m.kind === "scene" ? "Add this scene as one track per depth layer, moving at their own speeds" : `Add at the play head (or drag onto the timeline)\n${m.file}`,
    onclick: add, ondragstart: (e) => {
      e.dataTransfer.setData("application/x-forge-media", JSON.stringify({ src: m.src, kind: m.kind, name: m.name }));
      e.dataTransfer.effectAllowed = "copy"; } },
  el("span.video-media-thumb", {}, thumb),
  el("span.video-media-name", {}, m.name),
  el("span.video-media-meta", {}, m.kind === "scene" ? "Parallax scene: layers" : `${KIND_LABEL[m.kind]}${m.tool ? `, ${m.tool}` : ""}`));
  return b;
}

async function mediaLength(src, kind) {
  if (kind === "image") return 4;
  if (kind === "audio") return (await engine.sound(src)).buffer.duration;
  const v = document.createElement("video");
  v.preload = "metadata";
  v.src = D.url(src);
  await new Promise((ok, fail) => { v.onloadedmetadata = ok; v.onerror = () => fail(new Error(`could not read ${D.nameOf(src)}`)); });
  return isFinite(v.duration) ? v.duration : 5;
}

// A picture, video or sound onto a track of its kind: the given or chosen one, else a new one.
async function addMedia(src, kind, name, where = {}) {
  const tk = kind === "audio" ? "audio" : "visual";
  let length;
  try { length = await mediaLength(src, kind); } catch (e) { note(e.message, true); return; }
  if (kind === "video") length = Math.min(length, 30);
  change(() => {
    let t = where.own ? null : [where.track, selectedTrack()].find((x) => x?.kind === tk);   // own: a track of its own
    if (!t) t = D.addTrack(s.doc, tk, where.own ? name.slice(0, 40) : kind === "audio" ? "Sound" : "Visual");
    let at = where.at ?? s.time;
    if (where.at === undefined && t.clips.some((c) => at < c.at + c.length && at + length > c.at)) {
      at = Math.max(...t.clips.map((c) => c.at + c.length));
    }
    const clip = D.clipDefaults({ type: kind, src, at: round(at), length: round(length) });
    if (kind === "video") clip.loop = false;
    t.clips.push(clip);
    s.track = t.id;
    s.clip = clip.id;
    s.doc.length = Math.max(s.doc.length, round(at + length));
  });
  note(`Added ${name || D.nameOf(src)}.`);
}

// A parallax scene (the Parallax tool's layers and scene.json) as one visual track per
// layer, front on top, each panning by its depth factor: the camera move made of parts
// that stay editable (change a layer's path, swap a layer, add a title between them).
async function addScene(m) {
  let scene;
  try { scene = await get(`/api/outputs/${m.job}/scene.json`); } catch (e) { note(e.message, true); return; }
  const at = s.time, length = scene.seconds || 8, W = s.doc.width;
  const pan = W * 0.05;
  const names = ["Near", "Middle", "Far", "Sky", "Back"];
  change(() => {
    let n = 0;
    const layers = scene.layers.map((l) => ({ ...l, label: l.figure ? "Figure" : names[n++] || `Layer ${n}` }));
    for (const l of [...layers].reverse()) {   // back first, each new track on top
      const f = l.factor ?? 1;
      const start = 1 + 0.12 * f + 0.02;
      const t = D.addTrack(s.doc, "visual", `${m.name.slice(0, 24)}: ${l.label}`, 0);
      t.clips.push(D.clipDefaults({ type: "image", src: D.srcOf(m.job, l.file), at, length, ease: "in-out",
        from: { x: round(pan * f), scale: round(start) }, to: { x: round(-pan * f), scale: round(start + 0.03 * f) } }));
      s.track = t.id;
    }
    s.clip = null;
    s.doc.length = Math.max(s.doc.length, round(at + length));
  });
  note(`Added ${m.name}: ${scene.layers.length} layers, each on its own track.`);
}

function addText() {
  change(() => {
    let t = selectedTrack();
    if (t?.kind !== "visual" || t.clips.some((c) => D.covers(c, s.time))) t = D.addTrack(s.doc, "visual", "Titles", 0);
    const clip = D.clipDefaults({ type: "text", text: "Title", at: round(s.time), length: 3, fade_in: 0.4, fade_out: 0.4 });
    t.clips.push(clip);
    s.track = t.id;
    s.clip = clip.id;
    s.doc.length = Math.max(s.doc.length, round(s.time + 3));
  });
}

// An ISF effect clip (plugins/README.md) on its own track on top, so it covers every
// clip below; rain by default, any other effect chosen in the inspector.
function addEffect() {
  change(() => {
    const t = D.addTrack(s.doc, "visual", "Effects", 0);
    const length = Math.max(3, round(s.doc.length - s.time)) || 3;
    const clip = D.clipDefaults({ type: "effect", plugin: "forgehorde/Rain", params: {}, at: round(s.time), length });
    t.clips.push(clip);
    s.track = t.id;
    s.clip = clip.id;
    s.doc.length = Math.max(s.doc.length, round(s.time + length));
  });
}

// A transition across the cut at the play head: one second, centred on it, on its own
// track on top (it changes everything below).
function addTransition() {
  change(() => {
    const t = D.addTrack(s.doc, "visual", "Transitions", 0);
    const at = round(Math.max(0, s.time - 0.5));
    const clip = D.clipDefaults({ type: "transition", plugin: "vidvox/Fade", params: {}, at, length: 1 });
    t.clips.push(clip);
    s.track = t.id;
    s.clip = clip.id;
    s.doc.length = Math.max(s.doc.length, round(at + 1));
  });
}

// The chosen effect's controls, from its ISF header (js/fx/controls.js). Its settings can
// be animated: keys along the clip (js/fx/keys.js), and the controls then show and change
// the values at the play head.
function effectControls(c) {
  const transition = c.type === "transition";
  const frame = 1 / (s.doc.fps || 30);
  const local = Math.min(c.length, Math.max(0, s.time - c.at));
  const animated = K.keyed(c);
  const shown = animated ? K.paramsAt(c, c.plugin, local) : c.params;
  return [
    FX.effectPicker(c.plugin, (id) => change(() => { c.plugin = id; c.params = {}; delete c.keys; }),
      transition ? { kinds: ["transition"], label: "Transition" } : { sound: true }),
    FX.kindNote(c.plugin),
    ...listenControl(c),
    ...FX.effectInputs(c.plugin, shown, (params, final) => {
      const apply = () => { if (animated) K.setAt(c, c.plugin, local, params, frame); else c.params = params; };
      if (final) change(apply, false);
      else { apply(); touch(); schedule(); }
    }),
    ...keyControls(c, local, frame),
    ...modControls(c),
    el("p.video-hint", {}, transition
      ? "Put its middle on the cut: it goes from the picture before the middle to the picture after it, over the clip's length. Its progress runs by itself; the other settings can be animated."
      : "The clip's opacity sets how strongly it shows; it works on every track below it."),
  ];
}

// Which sound an effect with sound inputs listens to.
function listenControl(c) {
  if (!ISF.hears(c.plugin)) return [];
  const tracks = s.doc.tracks.filter((t) => t.kind === "audio");
  if (!tracks.length) return [el("p.video-hint", {}, "This effect listens to a sound: add a sound track for it to follow.")];
  return [field("Listens to", choice(c.sound || "", [["", "All the film's sound"], ...tracks.map((t) => [t.id, t.name])],
    (v) => { if (v) c.sound = v; else delete c.sound; }))];
}

// The clip's animation: start it, or list its keys (go to one, how it moves on to the
// next, delete it), add a key at the play head, or stop animating.
function keyControls(c, local, frame) {
  if (!FX.animatable(c.plugin)) return [];
  if (!K.keyed(c)) {
    return [el("div.video-row", {}, el("button.small", { type: "button",
      title: "Change the settings over the clip's length: keys at its start and end, then change them at any moment",
      onclick: () => change(() => K.start(c, c.plugin, c.length), false) }, "Animate settings"),
      pasteButton(c, "effect", local, true))];
  }
  const here = K.keyAt(c, local, frame);
  const rows = c.keys.map((k, i) => el("div.video-key" + (k === here ? ".on" : ""), {},
    el("button.small", { type: "button", title: "Move the play head to this key", onclick: () => seek(c.at + k.t) }, `${k.t.toFixed(2)} s`),
    i < c.keys.length - 1
      ? el("select", { "aria-label": "How it moves on to the next key", onchange: (e) => change(() => { k.ease = e.target.value; }, false) },
        K.EASES.map(([v, label]) => el("option", { value: v, selected: (k.ease || "linear") === v }, label)))
      : el("span.video-hint", {}, "Last key"),
    copyButton("effect", i, () => ({ kind: "effect", plugin: c.plugin, one: { ...k.params } })),
    el("button.small", { type: "button", title: "Delete this key", onclick: () => change(() => { c.keys.splice(i, 1); if (!c.keys.length) delete c.keys; }, false) }, "Delete")));
  return [el("h4", {}, "Animation"),
    el("p.video-hint", {}, "Drag a key's diamond along the clip on the timeline to change when it happens."),
    el("p.video-hint", {}, here ? `Changes go into the key at ${here.t.toFixed(2)} s.`
      : `Changes add a key at the play head, ${local.toFixed(2)} s into the clip.`),
    ...rows,
    el("div.video-row", {},
      el("button.small", { type: "button", disabled: !!here, onclick: () => change(() => K.setAt(c, c.plugin, local, {}, frame), false) }, "Add key here"),
      pasteButton(c, "effect", local),
      el("button.small", { type: "button", title: "Copy every key, to paste onto another clip with the same effect",
        onclick: () => { s.keyCopy = { kind: "effect", plugin: c.plugin, all: JSON.parse(JSON.stringify(c.keys)) }; note("Copied the keys."); drawInspector(); } }, "Copy all"),
      el("button.small", { type: "button", title: "Keep the settings at the play head for the whole clip", onclick: () => change(() => K.stop(c, c.plugin, local), false) }, "Stop animating"))];
}

// Cut the chosen clip (or the chosen track's clip under the play head) in two at the
// play head; the movement carries on from where the first half left it.
function split() {
  let found = findClip(s.clip);
  if (!found || !D.covers(found[1], s.time)) {
    const t = selectedTrack(), c = t?.clips.find((x) => D.covers(x, s.time));
    found = c ? [t, c] : null;
  }
  if (!found) { note("Choose a clip under the play head to split.", true); return; }
  const [t, c] = found, cut = s.time - c.at;
  if (cut < 0.05 || c.length - cut < 0.05) return;
  change(() => {
    const b = JSON.parse(JSON.stringify(c));
    b.id = D.uid();
    if (c.from) {
      // the movement carries on from where the first half leaves it; each half keeps its points
      const pts = D.points(c), mid = D.moveAt(c, cut);
      for (const key of Object.keys(mid)) mid[key] = round(mid[key]);
      const before = (c.path || []).filter((q) => q.t < cut), after = (c.path || []).filter((q) => q.t > cut);
      const through = pts.filter((q) => q.t < cut).at(-1);   // the stretch the cut falls in
      if (through.ease !== "linear") { b.ease = "linear"; if (!before.length) c.ease = "linear"; else before.at(-1).ease = "linear"; }
      else b.ease = "linear";
      c.to = { ...mid };
      b.from = { ...mid };
      if (before.length) c.path = before; else delete c.path;
      if (after.length) b.path = after.map((q) => ({ ...q, t: round(q.t - cut) })); else delete b.path;
    }
    if ("offset" in c) b.offset = round(c.offset + cut * (c.type === "video" ? c.rate || 1 : 1));
    if (c.plugin) K.split(c, b, c.plugin, cut);
    b.at = round(s.time);
    b.length = round(c.length - cut);
    c.length = round(cut);
    c.fade_out = 0;
    b.fade_in = 0;
    t.clips.push(b);
    s.clip = b.id;
  });
}

function deleteClip() {
  const found = findClip(s.clip);
  if (!found) return;
  change(() => { found[0].clips.splice(found[0].clips.indexOf(found[1]), 1); s.clip = null; });
}

// ---- the inspector: everything about the chosen clip, or the film ------------------

function field(label, input) {
  return el("label.video-field", {}, label, input);
}

function num(value, set, opts = {}) {
  return el("input", { type: "number", value: round(value), step: opts.step ?? 0.1, min: opts.min, max: opts.max,
    onchange: (e) => { const v = +e.target.value; if (Number.isFinite(v)) change(() => set(v), opts.rebuild ?? false); } });
}

function choice(value, options, set) {
  return el("select", { onchange: (e) => change(() => set(e.target.value), false) },
    options.map(([v, label]) => el("option", { value: v, selected: v === value }, label)));
}

function drawInspector() {
  const u = s.ui, c = selected();
  s.inspectorAt = s.time;
  if (!c) {
    u.inspector.replaceChildren(
      el("h3", {}, "Film"),
      field("Background", el("input", { type: "color", value: s.doc.background || "#000000",
        onchange: (e) => change(() => { s.doc.background = e.target.value; }, false) })),
      field("Loudness of renders", choice(String(s.doc.master?.lufs || 0), [["0", "As mixed"], ...Loud.TARGETS.map(([v, l]) => [String(v), l])], (v) => {
        if (+v) s.doc.master = { ...(s.doc.master || {}), lufs: +v }; else delete s.doc.master;
      })),
      field("GIF beside the video", choice(String(s.doc.gif || 0), GIFS, (v) => { if (+v) s.doc.gif = +v; else delete s.doc.gif; })),
      ...designControls(),
      ...tempoControls(),
      versionPick(),
      el("p.video-hint", {}, "Click anything in the picture, or a clip on the timeline, to change it here."),
      el("p.video-hint", {}, "Pictures, videos and sounds come from the media on the left: click one to add it at the play head, or drag it onto a track. A parallax scene comes in as one track per depth layer."),
      el("p.video-hint", {}, "Keys: Space play, S split, Delete, arrow keys move a clip by a frame, Cmd-Z undo, Cmd-S save."));
    return;
  }
  const title = c.type === "text" ? "Text" : c.type === "effect" ? "Effect" : c.type === "transition" ? "Transition" : `${KIND_LABEL[c.type]}: ${D.nameOf(c.src)}`;
  const parts = [el("h3", {}, title),
    el("div.video-grid2", {},
      field("Starts at (s)", num(c.at, (v) => { c.at = Math.max(0, v); }, { min: 0 })),
      field("Length (s)", num(c.length, (v) => { c.length = Math.max(0.05, v); s.doc.length = Math.max(s.doc.length, c.at + c.length); }, { min: 0.05 })))];
  if (c.type === "text") {
    parts.push(
      field("Words", el("textarea.video-text", { rows: 3, onchange: (e) => change(() => { c.text = e.target.value.slice(0, 2000); }, false) }, c.text || "")),   // a textarea's words are its content, not a value attribute
      el("div.video-grid2", {},
        field("Size", num(c.size, (v) => { c.size = Math.max(4, v); }, { step: 2, min: 4 })),
        field("Weight", choice(String(c.weight), [["400", "Regular"], ["600", "Semibold"], ["800", "Bold"], ["900", "Black"]], (v) => { c.weight = +v; })),
        field("Typeface", choice(c.font, FONTS, (v) => { c.font = v; })),
        field("Colour", el("input", { type: "color", value: c.colour, onchange: (e) => change(() => { c.colour = e.target.value; }, false) })),
        field("Align", choice(c.align, [["left", "Left"], ["center", "Centre"], ["right", "Right"]], (v) => { c.align = v; })),
        field("Letter spacing", num(c.spacing || 0, (v) => { c.spacing = v; }, { step: 1 }))),
      el("label.video-check", {}, el("input", { type: "checkbox", checked: !!c.shadow, onchange: (e) => change(() => { c.shadow = e.target.checked; }, false) }), "Shadow"),
      ...bandControls(c));
  }
  if (c.type === "effect" || c.type === "transition") parts.push(...effectControls(c));
  if (c.type === "image" || c.type === "video") {
    parts.push(field("Fit", choice(c.fit, [["cover", "Fill the frame"], ["contain", "Whole picture"], ["none", "Actual size"]], (v) => { c.fit = v; })), ...panelControls(c));
  }
  if (["image", "video", "text"].includes(c.type) && !c.panel) parts.push(field("Blend", choice(c.blend || "normal",
    D.BLENDS.map((b) => [b, b[0].toUpperCase() + b.slice(1).replace("color", "colour").replace("-", " ")]), (v) => { if (v === "normal") delete c.blend; else c.blend = v; })));
  if (["image", "video", "audio"].includes(c.type)) parts.push(el("div.video-row", {}, toolOn(c)));
  if (c.type === "video") {
    parts.push(el("div.video-grid2", {},
      field("From second", num(c.offset, (v) => { c.offset = Math.max(0, v); }, { min: 0 })),
      field("Speed", num(c.rate || 1, (v) => { c.rate = Math.min(4, Math.max(0.25, v)); }, { step: 0.25, min: 0.25, max: 4 }))),
    el("label.video-check", {}, el("input", { type: "checkbox", checked: !!c.loop, onchange: (e) => change(() => { c.loop = e.target.checked; }, false) }), "Loop when it runs out"));
  }
  if (c.type === "audio") {
    parts.push(el("div.video-grid2", {},
      field("From second", num(c.offset, (v) => { c.offset = Math.max(0, v); }, { min: 0 })),
      field("Volume", num(c.gain ?? 1, (v) => { c.gain = Math.min(4, Math.max(0, v)); }, { step: 0.05, min: 0, max: 4 }))),
    ...duckControls(s.doc.tracks.find((t) => t.clips.includes(c))),
    el("div.video-row", {}, el("button.small", { type: "button", onclick: () => captionsFor(c),
      title: "Listen to this sound (Whisper, on this machine) and put what is said on a caption track, timed to the clip" }, "Make captions")));
  }
  if (c.type !== "transition") parts.push(el("div.video-grid2", {},
    field("Fade in (s)", num(c.fade_in || 0, (v) => { c.fade_in = Math.max(0, v); }, { min: 0 })),
    field("Fade out (s)", num(c.fade_out || 0, (v) => { c.fade_out = Math.max(0, v); }, { min: 0 }))));
  if (c.from) parts.push(...movement(c));
  parts.push(el("div.video-row", {}, el("button.small.danger", { type: "button", onclick: deleteClip }, "Delete clip")));
  u.inspector.replaceChildren(...parts);
}

// A band behind a text clip's words.
function bandControls(c) {
  const on = el("label.video-check", { title: "A coloured band behind the words, so they read over any picture" },
    el("input", { type: "checkbox", checked: !!c.box, onchange: (e) => change(() => { if (e.target.checked) c.box = { colour: Panels.toRgba("#000000", 0.72) }; else delete c.box; }, false) }), "Band behind the words");
  if (!c.box) return [on];
  const { hex, strength } = Panels.bandColour(c.box.colour), pad = c.box.pad ?? c.size * 0.45;
  return [on, el("div.video-grid2", {},
    field("Band colour", el("input", { type: "color", value: hex, onchange: (e) => change(() => { c.box.colour = Panels.toRgba(e.target.value, strength); }, false) })),
    field("Band strength", num(strength, (v) => { c.box.colour = Panels.toRgba(hex, v); }, { step: 0.05, min: 0, max: 1 })),
    field("Padding (px)", num(pad, (v) => { c.box.pad = Math.max(0, v); }, { step: 2, min: 0 })),
    field("Rounding (px)", num(c.box.radius ?? pad * 0.5, (v) => { c.box.radius = Math.max(0, v); }, { step: 2, min: 0 })))];
}

// A picture's or video's comic panel: its own box in the frame, which the picture fits and moves inside.
function panelControls(c) {
  const gutter = s.gutter ?? 16, sets = Panels.layouts(s.doc, gutter), P = c.panel;
  const place = el("select", { "aria-label": "Panel layout", onchange: (e) => {
    const [set, i] = e.target.value.split("/");
    if (sets[set]) change(() => { c.panel = { ...c.panel, ...sets[set][+i][1] }; }, false);
  } }, el("option", { value: "" }, P ? "Move to..." : "None"),
  ...Object.entries(sets).map(([name, list]) => el("optgroup", { label: name }, ...list.map(([label], i) => el("option", { value: `${name}/${i}` }, label)))));
  const head = [el("h4", {}, "Comic panel"), el("div.video-grid2", {}, field("Layout", place),
    field("Gutter (px)", el("input", { type: "number", min: 0, max: 200, step: 2, value: gutter, title: "The space round and between panels, for the layout picked next",
      onchange: (e) => { s.gutter = Math.min(200, Math.max(0, +e.target.value || 0)); drawInspector(); } })))];
  if (!P) return head;
  const side = (k, label, min) => field(label, num(P[k], (v) => { P[k] = min === undefined ? v : Math.max(min, v); }, { step: 1, min }));
  const colour = (k, label, value) => field(label, el("input", { type: "color", value: P[k] || value, onchange: (e) => change(() => { P[k] = e.target.value; }, false) }));
  return [...head, el("div.video-grid2", {},
    side("x", "Left (px)"), side("y", "Top (px)"), side("w", "Width (px)", 24), side("h", "Height (px)", 24),
    field("Border (px)", num(P.border ?? 8, (v) => { P.border = Math.min(64, Math.max(0, v)); }, { step: 1, min: 0, max: 64 })),
    field("Pop in (s)", num(P.pop || 0, (v) => { if (v > 0) P.pop = Math.min(2, v); else delete P.pop; }, { step: 0.05, min: 0, max: 2 })),
    colour("colour", "Border colour", "#f2f0ff"), colour("fill", "Behind it", "#05070f")),
  el("div.video-row", {}, el("button.small", { type: "button", onclick: () => change(() => { delete c.panel; }, false) }, "Remove panel")),
  el("p.video-hint", {}, "In the picture: drag a corner to resize the panel, its edge to move it, and inside it to move the picture.")];
}

// A film made from a design: open it, or bring in what has changed in it since.
function designControls() {
  const from = s.doc.design;
  if (!from) return [];
  return [el("div.video-row", {},
    el("a.small", { href: `#design/${from.id}` }, "Open its design"),
    el("button.small", { type: "button", title: "Draw the design's layers again as they are now; the movement you gave them stays", onclick: async () => {
      if (s.dirty && !(await save())) return;
      try {
        note("Drawing the design's layers...");
        const got = await send("POST", `/api/films/${s.doc.id}/from-design`, { base_rev: s.doc.rev });
        await open(s.doc.id, gen);
        note(`Up to date with the design${got.notes.length ? ` (${got.notes.join("; ")})` : ""}.`);
      } catch (e) { note(e.message, true); }
    } }, "Update from the design"))];
}

// ---- captions -------------------------------------------------------------------------

const CAPTION_LINE = 42;   // characters per line, the usual subtitle limit

// Words broken into at most two lines of about CAPTION_LINE characters.
function captionLines(text) {
  if (text.length <= CAPTION_LINE) return text;
  const words = text.split(/\s+/), half = text.length / 2;
  let run = 0, best = 1, gap = Infinity;
  words.slice(0, -1).forEach((w, i) => { run += w.length + 1; if (Math.abs(run - half) < gap) { gap = Math.abs(run - half); best = i + 1; } });
  return `${words.slice(0, best).join(" ")}\n${words.slice(best).join(" ")}`;
}

// The Captions tool on a sound clip; its lines become text clips on a caption track at the
// top (made the first time), each timed to where it is said in the film.
async function captionsFor(c) {
  try {
    const job = await send("POST", "/api/tools/captions/run", {
      inputs: { audio: c.src.replace(/^upload:/, "") },   // a tool input takes the bare upload id
      collection: "Video editor", label: `captions of ${D.nameOf(c.src)}` });
    note(`Listening to ${D.nameOf(c.src)} for captions (job ${job.id})...`);
    let done = null;
    for (let tries = 0; tries < 400 && !done; tries++) {
      await new Promise((r) => setTimeout(r, 2000));
      const j = await get(`/api/jobs/${job.id}`);
      if (j.status === "done") done = j;
      else if (["failed", "error", "cancelled"].includes(j.status)) throw new Error(`The captions tool stopped: ${j.error || j.status}`);
    }
    if (!done) throw new Error("The captions are taking too long; they will be in the Gallery when done.");
    const { cues } = await get(`/api/outputs/${job.id}/captions.json`);
    const size = Math.round(s.doc.height * 0.045);
    const y = s.doc.height / 2 - size * 1.9;
    let added = 0;
    change(() => {
      let track = s.doc.tracks.find((t) => t.captions);
      if (!track) { track = D.addTrack(s.doc, "visual", "Captions", 0); track.captions = true; }
      for (const cue of cues) {
        const a = Math.max(cue.start, c.offset), b = Math.min(cue.end, c.offset + c.length);
        if (b - a < 0.2) continue;   // said outside the part of the sound the clip plays
        const at = c.at + a - c.offset;
        track.clips = track.clips.filter((k) => k.at + k.length <= at || k.at >= at + (b - a));   // a new caption replaces one in its place
        track.clips.push(D.clipDefaults({ type: "text", text: captionLines(cue.text), at, length: b - a, size, weight: 600,
          from: { y }, to: { y }, shadow: true }));
        added++;
      }
      track.clips.sort((p, q) => p.at - q.at);
    });
    note(`${added} captions on the Captions track. Click one to change its words; renders keep them as SRT and VTT files too.`);
  } catch (e) {
    note(e.message, true);
  }
}

// Any tool on a clip's file: the result as a clip at the same moment, or in its place.
const toolOn = (c) => toolButton(() => ({ src: c.src, kind: c.type, name: D.nameOf(c.src), collection: s.doc.name || "Video editor",
  takes: ["image", "video", "audio"],
  add: (src, kind, name) => addMedia(src, kind, name, { at: c.at, own: true }),
  replace: (src) => {
    if (!s.doc.tracks.some((t) => t.clips.includes(c))) return note("That clip is gone; the result is in the Gallery.", true);
    change(() => { c.src = src; });
    note("Swapped in.");
  } }), note);

// A sound track's ducking (as in the Audio editor): it drops while another sound track plays,
// so music sits under a voice-over.
// ---- tempo and modulators ---------------------------------------------------------------

// The film's tempo: beat lines on the timeline, clips snapping to beats, and the beat for
// modulators. Taken from a song made in the Audio editor when one is in the film.
function tempoControls() {
  const songs = songClips();
  return [
    el("div.video-grid2", {},
      field("Tempo (bpm)", el("input", { type: "number", min: 20, max: 300, step: 0.5, value: s.doc.bpm || "", placeholder: "none",
        onchange: (e) => change(() => { const v = +e.target.value; if (v >= 20 && v <= 300) s.doc.bpm = v; else { delete s.doc.bpm; delete s.doc.beat0; } }, false) })),
      field("First beat at (s)", num(s.doc.beat0 || 0, (v) => { s.doc.beat0 = Math.max(0, v); }, { step: 0.01, min: 0 }))),
    songs.length ? el("div.video-row", {}, el("button.small", { type: "button",
      title: "Use the tempo of a song from the Audio editor that plays in this film, its first beat where its clip starts",
      onclick: () => tempoFromSong(songs[0]) }, "Tempo from the song")) : null,
  ].filter(Boolean);
}

// Sound clips that are renders of Audio editor songs (job:<id>/... from the audio-editor tool).
function songClips() {
  return s.doc.tracks.filter((t) => t.kind === "audio").flatMap((t) => t.clips).filter((c) => c.src?.startsWith("job:"));
}

async function tempoFromSong(c) {
  try {
    const job = await get(`/api/jobs/${c.src.slice(4).split("/")[0]}`);
    let bpm = job.result?.data?.bpm;
    const song = job.result?.data?.song;
    if (!bpm && song) bpm = (await get(`/api/songs/${song}`)).bpm;   // renders kept before songs carried their tempo
    if (!bpm) { note(`${D.nameOf(c.src)} is not a song from the Audio editor, so it has no tempo to take.`, true); return; }
    // the clip starts `offset` seconds into the song, whose beats start at 0
    const beat = 60 / bpm, first = (c.at - (c.offset || 0)) % beat;
    change(() => { s.doc.bpm = bpm; s.doc.beat0 = Math.round(((first + beat) % beat) * 1000) / 1000; }, false);
    note(`Tempo ${bpm} bpm from ${D.nameOf(c.src)}.`);
  } catch (e) { note(e.message, true); }
}

// An effect's modulators: settings that move with the beat or with a sound track's loudness.
function modControls(c) {
  const params = M.modulatable(c.plugin);
  if (!params.length) return [];
  const sounds = s.doc.tracks.filter((t) => t.kind === "audio");
  const edit = (fn) => change(fn, false);
  const rows = (c.mods || []).map((m, i) => {
    const parts = [
      el("div.video-grid2", {},
        field("Moves", choice(m.param, params.map((p) => [p.NAME, p.LABEL || p.NAME]), (v) => { m.param = v; })),
        field("With", choice(m.source === "sound" ? `sound:${m.track}` : "beat",
          [["beat", s.doc.bpm ? `Beat, ${s.doc.bpm}` : "Beat (no tempo)"], ...sounds.map((t) => [`sound:${t.id}`, t.name])],
          (v) => { if (v === "beat") { m.source = "beat"; } else { m.source = "sound"; m.track = v.slice(6); m.band ||= "low"; } }))),
    ];
    if (m.source === "sound") {
      parts.push(field("Part of the sound", choice(m.band || "all", M.BANDS, (v) => { m.band = v; })));
    } else {
      parts.push(el("div.video-grid2", {},
        el("label.video-field", { title: "Pulse: a hit that falls away. Ramp up: rises to each beat. Swell: a smooth rise and fall. On, off: half on, half off" }, "Shape",
          el("select", { onchange: (e) => change(() => { m.shape = e.target.value; }, false) },
            M.SHAPES.map(([v, l]) => el("option", { value: v, selected: (m.shape || "pulse") === v }, l)))),
        field("Repeats", choice(String(m.every || 1), M.EVERY.map(([v, l]) => [String(v), l]), (v) => { m.every = +v; }))));
      if ((m.shape || "pulse") === "pulse") parts.push(field("Falls over (beats)", num(m.release ?? 0.5, (v) => { m.release = Math.min(8, Math.max(0.02, v)); }, { step: 0.05, min: 0.02, max: 8 })));
    }
    parts.push(el("div.video-row", {},
      el("label.video-field", { title: "How far it pushes the setting, as a share of its range; below 0 pulls it down" }, "Depth",
        el("input", { type: "range", min: -1, max: 1, step: 0.05, value: m.depth ?? 0.5, onchange: (e) => edit(() => { m.depth = +e.target.value; }) })),
      el("button.small", { type: "button", title: "Remove this modulator", onclick: () => edit(() => { c.mods.splice(i, 1); if (!c.mods.length) delete c.mods; }) }, "Remove")));
    return el("div.video-mod", {}, ...parts);
  });
  return [el("h4", {}, "Moves with the music"), ...rows,
    el("div.video-row", {}, el("button.small", { type: "button",
      title: "Make a setting follow the film's beat or a sound track's loudness, on top of its keys",
      onclick: () => edit(() => { (c.mods ||= []).push(M.blank(c.plugin, s.doc)); }) }, "Add a modulator")),
    c.mods?.some((m) => m.source !== "sound") && !s.doc.bpm ? el("p.video-hint", {}, "Beat modulators need the film's tempo: set it in the Film panel (click an empty part of the timeline).") : null,
  ].filter(Boolean);
}

function duckControls(t) {
  const others = s.doc.tracks.filter((u) => u.kind === "audio" && u !== t);
  if (!t || !others.length) return [];
  const d = t.duck || {};
  const set = (k, v) => { t.duck = { amount: 9, threshold: 0.05, release: 0.25, ...t.duck, [k]: v }; };
  const out = [field(`Track "${t.name}" ducks under`, choice(d.under || "", [["", "Nothing"], ...others.map((u) => [u.id, u.name])],
    (v) => { if (v) set("under", v); else delete t.duck; }))];
  if (d.under) out.push(el("div.video-grid2", {},
    field("Drop (dB)", num(d.amount ?? 9, (v) => set("amount", Math.min(24, Math.max(1, v))), { step: 1, min: 1, max: 24 })),
    field("Release (s)", num(d.release ?? 0.25, (v) => set("release", Math.min(1.5, Math.max(0.05, v))), { step: 0.05, min: 0.05, max: 1.5 }))));
  return out;
}

// The clip's movement: its start, any points in between and its end, one shown at a time
// (the one at the play head, else the one picked), with presets.
function movement(c) {
  const rows = [["x", "Across (px)", 1], ["y", "Down (px)", 1], ["scale", "Scale", 0.01], ["opacity", "Opacity", 0.05], ["rotate", "Turn (deg)", 1]];
  const frame = 1 / (s.doc.fps || 30);
  const local = Math.min(c.length, Math.max(0, s.time - c.at));
  const pts = D.points(c);
  // which point the panel shows: the one at the play head, else the last picked, else the start
  const atHead = pts.findIndex((q) => Math.abs(q.t - local) <= frame / 2);
  if (atHead >= 0) s.movePoint = { clip: c.id, i: atHead };
  const pick = s.movePoint?.clip === c.id && s.movePoint.i < pts.length ? s.movePoint.i : 0;
  const last = pts.length - 1;
  const target = () => (pick === 0 ? c.from : pick === last ? c.to : c.path[pick - 1]);
  const pt = pts[pick];
  const preset = el("select", { "aria-label": "Movement preset", onchange: (e) => {
    if (e.target.value === "pop") { change(() => { Object.assign(c, Panels.popMove(c)); }, false); return; }
    const make = MOVES[e.target.value];
    if (!make) return;
    const [a, b] = make(s.doc);
    change(() => { c.from = { ...D.MOVE, ...a }; c.to = { ...D.MOVE, ...b }; delete c.path; }, false);
  } }, el("option", { value: "" }, "Movement preset..."), ...Object.keys(MOVES).map((k) => el("option", { value: k }, k[0].toUpperCase() + k.slice(1))),
  c.type === "text" ? el("option", { value: "pop" }, "Pop in and out") : null);
  const name = (i) => (i === 0 ? "Start" : i === last ? "End" : `${pts[i].t.toFixed(2)} s`);
  const inside = local > frame / 2 && local < c.length - frame / 2 && atHead < 0;
  const easeOf = pick === last ? null : choice(pick === 0 ? c.ease : pt.ease || "linear",
    [["linear", "Steady"], ["in", "Speed up"], ["out", "Slow down"], ["in-out", "Smooth"]],
    (v) => { if (pick === 0) c.ease = v; else target().ease = v; });
  return [
    el("h4", {}, "Movement over the clip"),
    el("div.video-row.video-points", { role: "group", "aria-label": "Movement points" }, ...pts.map((q, i) =>
      el("button.small" + (i === pick ? ".on" : ""), { type: "button", "aria-pressed": String(i === pick),
        title: "Show this point and move the play head to it",
        onclick: () => { s.movePoint = { clip: c.id, i }; seek(c.at + Math.min(q.t, c.length - frame)); drawInspector(); } }, name(i)))),
    el("div.video-move.one", {},
      ...rows.flatMap(([k, label, st]) => [el("span.video-move-label", {}, label), num(pt[k], (v) => { target()[k] = v; }, { step: st })])),
    el("div.video-row", {},
      easeOf ? field("Ease to the next point", easeOf) : el("span.video-hint", {}, "The last point"),
      pick > 0 && pick < last
        ? el("button.small", { type: "button", onclick: () => change(() => { c.path.splice(pick - 1, 1); if (!c.path.length) delete c.path; s.movePoint = { clip: c.id, i: pick - 1 }; }, false) }, "Delete point")
        : null,
      copyButton("move", pick, () => ({ kind: "move", one: { ...pick_values(pt) } }))),
    el("div.video-row", {},
      el("button.small", { type: "button", disabled: !inside, title: "A point at the play head, where the clip is now: then change it",
        onclick: () => change(() => { addPoint(c, local, D.moveAt(c, local)); }, false) }, "Add point here"),
      pasteButton(c, "move", local, inside || atHead >= 0),
      el("button.small", { type: "button", title: "Copy the whole movement, to paste onto another clip",
        onclick: () => { s.keyCopy = { kind: "move", all: D.points(c).map((q) => ({ ...q })), length: c.length }; note("Copied the movement."); drawInspector(); } }, "Copy all"),
      preset,
      el("button.small", { type: "button", title: "No movement: the end matches the start", onclick: () => change(() => { c.to = { ...c.from }; delete c.path; }, false) }, "Hold still")),
    el("p.video-hint", {}, "Drag a point's diamond along the clip on the timeline to change when it happens."),
  ];
}

const pick_values = (q) => Object.fromEntries(Object.keys(D.MOVE).map((k) => [k, q[k]]));

function addPoint(c, local, values) {
  const t = round3(local);
  c.path = [...(c.path || []).filter((q) => Math.abs(q.t - t) > 1e-3), { t, ...pick_values(values), ease: "linear" }].sort((a, b) => a.t - b.t);
  s.movePoint = { clip: c.id, i: c.path.findIndex((q) => q.t === t) + 1 };
}

const round3 = (v) => Math.round(v * 1000) / 1000;

// ---- copying and pasting keys and points ------------------------------------------------
// s.keyCopy: {kind: "move", one} | {kind: "move", all: path, length} | {kind: "effect", plugin, one: params} |
// {kind: "effect", plugin, all: keys}. "one" pastes at the play head; "all" replaces the clip's.

function copyButton(kind, i, make) {
  return el("button.small", { type: "button", title: "Copy this key's values, to paste at the play head here or on another clip",
    onclick: () => { s.keyCopy = make(); note(`Copied the ${kind === "move" ? "point" : "key"}'s values.`); drawInspector(); } }, "Copy");
}

function pasteButton(c, kind, local, room = true) {
  const k = s.keyCopy;
  if (!k || k.kind !== kind || (kind === "effect" && k.plugin !== c.plugin)) return null;
  if (k.one) {
    return el("button.small", { type: "button", disabled: !room && kind === "move", title: "The copied values at the play head",
      onclick: () => change(() => {
        if (kind === "move") {
          if (local <= 1e-3) c.from = { ...c.from, ...k.one };
          else if (local >= c.length - 1e-3) c.to = { ...c.to, ...k.one };
          else addPoint(c, local, k.one);
        } else {
          if (!K.keyed(c)) K.start(c, c.plugin, c.length);
          K.setAt(c, c.plugin, local, k.one, 1 / (s.doc.fps || 30));
        }
      }, false) }, "Paste here");
  }
  return el("button.small", { type: "button", title: "Replace this clip's keys with the copied ones (same times; any past its end are left out)",
    onclick: () => change(() => {
      if (kind === "move") {
        c.from = { ...k.all[0] }; c.ease = k.all[0].ease;
        const scale = c.length / k.length;   // the end stays the end
        c.to = { ...k.all.at(-1) };
        const mid = k.all.slice(1, -1).map((q) => ({ ...q, t: round3(q.t * scale) }));
        if (mid.length) c.path = mid; else delete c.path;
      } else {
        const keys = k.all.filter((q) => q.t <= c.length + 1e-3).map((q) => JSON.parse(JSON.stringify(q)));
        if (keys.length) c.keys = keys;
      }
    }, false) }, "Paste all");
}

// ---- keys ----------------------------------------------------------------------------

function onKey(e) {
  if (e.target.closest?.("input, select, textarea, dialog")) return;
  const mod = e.metaKey || e.ctrlKey;
  if (e.code === "Space") { e.preventDefault(); togglePlay(); }
  else if (e.key === "Home") seek(0);
  else if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); undo(!e.shiftKey); }
  else if (mod && e.key.toLowerCase() === "y") { e.preventDefault(); undo(false); }
  else if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); save(); }
  else if (!mod && e.key.toLowerCase() === "s") split();
  else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); deleteClip(); }
  else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    e.preventDefault();
    const by = (e.key === "ArrowLeft" ? -1 : 1) / s.doc.fps;
    const c = selected();
    if (c) change(() => { c.at = round(Math.max(0, c.at + by)); }, false);
    else seek(s.time + by);
  }
}

// ---- render: record the film and keep it in the Gallery ------------------------------

async function renderToGallery() {
  if (s.recording) return;
  if ((s.dirty || !s.doc.id) && !(await save())) return;
  stop();
  s.recording = true;
  const canvas = document.createElement("canvas");
  canvas.width = s.doc.width;
  canvas.height = s.doc.height;
  try {
    await Promise.all(s.doc.tracks.flatMap((t) => t.clips.filter((c) => c.type === "audio").map((c) => engine.sound(c.src))));
    let blob, said = "", sound = null;
    if (X.supported()) {
      note(`Rendering 0:00 of ${D.clock(s.doc.length)}...`);
      const r = await X.exportFilm(engine, s.doc, (t) => {
        s.time = t; follow(); drawAll();
        s.ui.status.textContent = `Rendering ${D.clock(t)} of ${D.clock(s.doc.length)}...`;
      });
      blob = r.blob;
      said = ` Rendered in ${r.seconds.toFixed(1)} s (${(s.doc.length / r.seconds).toFixed(1)}x real time).`;
      const l = sound = r.loudness;
      if (l?.after && Number.isFinite(l.after.lufs)) said += ` Sound ${l.after.lufs.toFixed(1)} LUFS, peak ${l.after.peak.toFixed(1)} dBFS${l.limited ? `: ${Loud.limiterSaid(l)}` : ""}.`;
    } else {
      note(`Recording 0:00 of ${D.clock(s.doc.length)}. It plays through once, in real time.`);
      blob = await engine.record(s.doc, canvas, (t) => {
        s.time = t; follow(); drawAll();
        s.ui.status.textContent = `Recording ${D.clock(t)} of ${D.clock(s.doc.length)}...`;
      });
    }
    note("Saving to the Gallery...");
    const r = await fetch(`/api/films/${s.doc.id}/render${X.limiterQuery(sound)}`, { method: "POST", credentials: "same-origin", body: blob });
    if (!r.ok) throw new Error(`render not saved: ${await r.text()}`);
    const done = await r.json();
    const failed = (done.checks || []).filter((c) => !c.ok);
    if (done.checks?.length) said += failed.length ? ` Check: ${failed.map((c) => c.said).join("; ")}.` : " Checked: length, picture and sound all as expected.";
    note(`In the Gallery (collection Films): ${done.files.join(" and ")}.${said}`, failed.length > 0,
      el("a", { href: `/api/outputs/${done.job}/${done.files[0]}`, target: "_blank", rel: "noopener" }, "Watch"),
      ...done.files.map((f) => el("a", { href: `/api/outputs/${done.job}/${f}`, download: f }, `Download ${f.split(".").pop().toUpperCase()}`)),
      el("a", { href: `#gallery/Films/${done.job}` }, "Open in Gallery"));
  } catch (e) {
    note(e.message, true);
  } finally {
    s.recording = false;
    stop();
  }
}

// Earlier saves of the film (each kept on the server): pick one to bring it back as unsaved
// changes on top of the current film, so Save restores it and Undo returns to now.
function versionPick() {
  const box = el("div.video-versions", {}, field("Earlier versions", el("select", { disabled: true }, el("option", {}, "Loading..."))));
  if (!s.doc.id) { box.replaceChildren(); return box; }
  get(`/api/films/${s.doc.id}/versions`).then((list) => {
    const when = (t) => new Date(t * 1000).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    const pick = el("select", { disabled: !list.length, onchange: async (e) => {
      const rev = e.target.value;
      if (!rev) return;
      const old = await get(`/api/films/${s.doc.id}/versions/${rev}`);
      change(() => {
        const keep = { id: s.doc.id, rev: s.doc.rev, by: s.doc.by };
        s.doc = Object.assign(D.fromJson(old), keep);
      });
      note(`Revision ${rev} is back as unsaved changes: Save keeps it, Undo returns to now.`);
    } }, el("option", { value: "" }, list.length ? `${list.length} earlier (now: revision ${s.doc.rev})` : "None yet"),
    ...list.map((v) => el("option", { value: v.rev }, `Revision ${v.rev}, ${v.by}, ${when(v.updated)} (${v.clips} clips)`)));
    box.replaceChildren(field("Earlier versions", pick));
  }).catch(() => box.replaceChildren());
  return box;
}

// Frames as pictures in the Gallery: `times`, or twelve spread over the film.
async function frames(times) {
  if (s.recording) return;
  if ((s.dirty || !s.doc.id) && !(await save())) return;
  stop();
  s.recording = true;
  try {
    const at = times || F.spread(s.doc, 12);
    note(at.length > 1 ? `Drawing ${at.length} frames...` : "Grabbing the frame...");
    const done = await F.keep(s.doc.id, await F.grab(engine, s.doc, at));
    const pick = at.length > 1 ? done.files[0] : done.files.find((f) => f.endsWith("s.png")) || done.files[0];
    note(at.length > 1 ? "Contact sheet in the Gallery (collection Films), with each frame." : `Frame ${D.clock(at[0])} in the Gallery (collection Films).`, false,
      el("a", { href: `/api/outputs/${done.job}/${pick}`, target: "_blank", rel: "noopener" }, "View"),
      el("a", { href: `#gallery/Films/${done.job}` }, "Open in Gallery"));
  } catch (e) {
    note(e.message, true);
  } finally {
    s.recording = false;
    drawAll();
  }
}

// For the Gallery's "Open in Video editor": remember the media, then open the editor.
export function openMedia(src, kind, name) {
  try { sessionStorage.setItem(IMPORT_KEY, JSON.stringify({ src, kind, name })); } catch { /* storage off */ }
  location.hash = "#video/import";
}
