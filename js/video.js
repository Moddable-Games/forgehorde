// Video editor (Studio section, #video[/<id>|/import]): our own editor for cutting the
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

const IMPORT_KEY = "forge-video-import";   // the Gallery leaves {src, kind, name} here
const POLL_MS = 4000;
const SNAP_PX = 8;
const SIZES = [["1280x720", "1280 x 720 (16:9)"], ["1920x1080", "1920 x 1080 (16:9)"],
  ["720x1280", "720 x 1280 (9:16)"], ["1080x1080", "1080 x 1080 (square)"], ["1344x768", "1344 x 768 (parallax scenes)"]];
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
  setDoc(D.fromJson(await get(`/api/films/${s.doc.id}`)), true);
  note(`Updated: ${mine.by} saved revision ${mine.rev}.`);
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
      el("button.small", { type: "button", onclick: renderToGallery, title: "Record the film and keep it in the Gallery as MP4 and WebM" }, "Render to Gallery"),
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
    g.restore();
  }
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
    if (d?.kind !== "frame") return;
    const [x, y] = framePoint(e);
    const dx = x - d.x, dy = y - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 3) return;
    d.moved = true;
    d.clip.from.x = Math.round(d.from.x + dx); d.clip.from.y = Math.round(d.from.y + dy);
    d.clip.to.x = Math.round(d.to.x + dx); d.clip.to.y = Math.round(d.to.y + dy);
    (d.clip.path || []).forEach((q, i) => { q.x = Math.round(d.path[i].x + dx); q.y = Math.round(d.path[i].y + dy); });
    touch();
    schedule();
  });
  const end = () => {
    const d = s.drag;
    if (d?.kind !== "frame") return;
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
    let t = [where.track, selectedTrack()].find((x) => x?.kind === tk);
    if (!t) t = D.addTrack(s.doc, tk, kind === "audio" ? "Sound" : "Visual");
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
      transition ? { kinds: ["transition"], label: "Transition" } : {}),
    FX.kindNote(c.plugin),
    ...FX.effectInputs(c.plugin, shown, (params, final) => {
      const apply = () => { if (animated) K.setAt(c, c.plugin, local, params, frame); else c.params = params; };
      if (final) change(apply, false);
      else { apply(); touch(); schedule(); }
    }),
    ...keyControls(c, local, frame),
    el("p.video-hint", {}, transition
      ? "Put its middle on the cut: it goes from the picture before the middle to the picture after it, over the clip's length. Its progress runs by itself; the other settings can be animated."
      : "The clip's opacity sets how strongly it shows; it works on every track below it."),
  ];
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
      el("label.video-check", {}, el("input", { type: "checkbox", checked: !!c.shadow, onchange: (e) => change(() => { c.shadow = e.target.checked; }, false) }), "Shadow"));
  }
  if (c.type === "effect" || c.type === "transition") parts.push(...effectControls(c));
  if (c.type === "image" || c.type === "video") {
    parts.push(field("Fit", choice(c.fit, [["cover", "Fill the frame"], ["contain", "Whole picture"], ["none", "Actual size"]], (v) => { c.fit = v; })));
  }
  if (c.type === "video") {
    parts.push(el("div.video-grid2", {},
      field("From second", num(c.offset, (v) => { c.offset = Math.max(0, v); }, { min: 0 })),
      field("Speed", num(c.rate || 1, (v) => { c.rate = Math.min(4, Math.max(0.25, v)); }, { step: 0.25, min: 0.25, max: 4 }))),
    el("label.video-check", {}, el("input", { type: "checkbox", checked: !!c.loop, onchange: (e) => change(() => { c.loop = e.target.checked; }, false) }), "Loop when it runs out"));
  }
  if (c.type === "audio") {
    parts.push(el("div.video-grid2", {},
      field("From second", num(c.offset, (v) => { c.offset = Math.max(0, v); }, { min: 0 })),
      field("Volume", num(c.gain ?? 1, (v) => { c.gain = Math.min(4, Math.max(0, v)); }, { step: 0.05, min: 0, max: 4 }))));
  }
  if (c.type !== "transition") parts.push(el("div.video-grid2", {},
    field("Fade in (s)", num(c.fade_in || 0, (v) => { c.fade_in = Math.max(0, v); }, { min: 0 })),
    field("Fade out (s)", num(c.fade_out || 0, (v) => { c.fade_out = Math.max(0, v); }, { min: 0 }))));
  if (c.from) parts.push(...movement(c));
  parts.push(el("div.video-row", {}, el("button.small.danger", { type: "button", onclick: deleteClip }, "Delete clip")));
  u.inspector.replaceChildren(...parts);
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
    const make = MOVES[e.target.value];
    if (!make) return;
    const [a, b] = make(s.doc);
    change(() => { c.from = { ...D.MOVE, ...a }; c.to = { ...D.MOVE, ...b }; delete c.path; }, false);
  } }, el("option", { value: "" }, "Movement preset..."), ...Object.keys(MOVES).map((k) => el("option", { value: k }, k[0].toUpperCase() + k.slice(1))));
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
    note(`Recording 0:00 of ${D.clock(s.doc.length)}. It plays through once, in real time.`);
    const blob = await engine.record(s.doc, canvas, (t) => {
      s.time = t; follow(); drawAll();
      s.ui.status.textContent = `Recording ${D.clock(t)} of ${D.clock(s.doc.length)}...`;
    });
    note("Saving to the Gallery...");
    const r = await fetch(`/api/films/${s.doc.id}/render`, { method: "POST", credentials: "same-origin", body: blob });
    if (!r.ok) throw new Error(`render not saved: ${await r.text()}`);
    const done = await r.json();
    note(`In the Gallery (collection Films): ${done.files.join(" and ")}.`, false,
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

// For the Gallery's "Open in Video editor": remember the media, then open the editor.
export function openMedia(src, kind, name) {
  try { sessionStorage.setItem(IMPORT_KEY, JSON.stringify({ src, kind, name })); } catch { /* storage off */ }
  location.hash = "#video/import";
}
