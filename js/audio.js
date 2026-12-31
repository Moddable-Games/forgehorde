// Audio editor (Edit section, #audio[/<id>|/import]): our own small DAW for the
// sounds the tools make. Audio tracks hold clips of tool outputs (moved and trimmed
// on a bar grid), notes tracks hold notes played by a simple synth (edited in the
// piano roll, or found in a sound by the audio notes tool). Songs are saved on the
// server (/api/songs) like sprites, so a person here and an agent with a key work on
// the same song; each save carries the revision it started from, and the page follows
// saves made elsewhere. The mix renders to a WAV in the browser.
import { el, get, send } from "./api.js";
import * as D from "./audio/doc.js";
import * as FX from "./audio/effects.js";
import * as P from "./audio/draw.js";
import { Engine } from "./audio/engine.js";
import * as Panels from "./audio/panels.js";
import { openLmms } from "./audio/lmms-panel.js";
import * as Wam from "./audio/wam.js";
import * as Drums from "./audio/drums.js";
import * as Loud from "./audio/loudness.js";
import { toolButton } from "./use-tool.js";

const IMPORT_KEY = "forge-audio-import";   // the Gallery leaves {src, name} here
const POLL_MS = 4000;
const HEAD_W = 220;                        // px: track headers, and the piano roll's side panel
const NOTE_LENGTHS = [["0.25", "1/16"], ["0.5", "1/8"], ["1", "1/4 (a beat)"], ["2", "1/2"], ["4", "a bar"]];
const WAVES = ["sawtooth", "square", "triangle", "sine"];

let s = null;   // the editor's state while the page is open
let gen = 0;    // bumped per render: a load that finishes after the page moved on is dropped
const engine = new Engine();   // kept across visits: decoded sounds stay cached

export async function render(view, [sid]) {
  const mine = ++gen;
  s = {
    doc: D.blank(), engine, x0: 0, zoom: 24, pitchTop: 84, cursor: 0, playhead: null,
    track: null, clip: null, clipboard: null, stepX0: 0, notes: new Set(), noteLen: 1, dirty: false, warned: false, lane: null, point: null, openFx: new Set(),
    undo: [], redo: [], drag: null, raf: 0, ui: {}, c: null,
  };
  view.append(layout());
  s.c = P.colours(view);
  const sizer = new ResizeObserver(() => sizeCanvases());
  sizer.observe(s.ui.arrangeBox);
  sizer.observe(s.ui.rollBox);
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
    sizer.disconnect();
    stop();
    document.removeEventListener("keydown", keys);
    window.removeEventListener("beforeunload", unload);
  };
}

// ---- documents: open, save, follow the server -----------------------------------

async function open(sid, mine = gen) {
  const doc = D.fromJson(await get(`/api/songs/${sid}`));
  if (mine === gen) { setDoc(doc); refreshList(); }
}

async function openLatestOrBlank(mine) {
  const list = await get("/api/songs");
  if (mine !== gen) return;
  if (list.length) {
    await open(list[0].id, mine);
    if (mine === gen) history.replaceState(null, "", `#audio/${list[0].id}`);
  } else setDoc(D.blank());
  refreshList();
}

async function importFromGallery(mine) {
  let pick = null;
  try { pick = JSON.parse(sessionStorage.getItem(IMPORT_KEY) || "null"); } catch { /* storage off */ }
  if (!pick) return openLatestOrBlank(mine);
  sessionStorage.removeItem(IMPORT_KEY);
  const doc = D.blank();
  doc.name = pick.name || "Untitled song";
  setDoc(doc);
  refreshList();
  await addSound(pick.src, pick.name);
}

function setDoc(doc, keepPlace = false) {
  stop();
  const track = keepPlace && doc.tracks.some((t) => t.id === s.track) ? s.track : doc.tracks[0]?.id || null;
  Object.assign(s, { doc, track, clip: null, notes: new Set(), dirty: false, warned: false });
  if (!keepPlace) Object.assign(s, { undo: [], redo: [], x0: 0, cursor: 0 });
  drawHead();
  drawTracks();
  engine.loadAll(doc, (err) => { if (err) note(err.message, true); drawCanvases(); });
}

async function save(asCopy = false) {
  const body = D.toJson(s.doc);
  if (asCopy) { delete body.id; body.name = `${s.doc.name} (copy)`; }
  try {
    const saved = await send("PUT", "/api/songs", { song: body, base_rev: asCopy ? null : s.doc.rev });
    Object.assign(s.doc, { id: saved.id, rev: saved.rev, name: saved.name, by: saved.by });
    s.dirty = false;
    history.replaceState(null, "", `#audio/${saved.id}`);
    note(`Saved (revision ${saved.rev}).`);
    refreshList();
    drawHead();
  } catch (e) {
    if (/changed since you opened it/.test(e.message)) conflict();
    else note(e.message, true);
  }
}

function conflict() {
  note("Someone else saved this song after you opened it.", true,
    el("button.small", { type: "button", onclick: () => open(s.doc.id).then(() => note("Reloaded their version.")) }, "Load theirs (drops your changes)"),
    el("button.small", { type: "button", onclick: () => save(true) }, "Save yours as a copy"));
}

// Another editor (a person, or an agent through the API) saved: follow it, or warn.
async function checkServer() {
  if (!s.doc?.id || s.drag || document.hidden) return;
  const list = await get("/api/songs").catch(() => null);
  const mine = list?.find((x) => x.id === s.doc.id);
  if (!mine || mine.rev <= s.doc.rev) return;
  if (s.dirty) {
    if (!s.warned) conflict();
    s.warned = true;
    return;
  }
  setDoc(D.fromJson(await get(`/api/songs/${s.doc.id}`)), true);
  note(`Updated: ${mine.by} saved revision ${mine.rev}.`);
}

async function refreshList() {
  const list = await get("/api/songs").catch(() => []);
  const u = s.ui;
  u.list.replaceChildren(el("option", { value: "" }, list.length ? "Saved songs..." : "No saved songs yet"),
    ...list.map((x) => el("option", { value: x.id, selected: x.id === s.doc.id }, `${x.name} (${x.tracks} tracks)`)));
}

async function pickSong(id) {
  if (!id || id === s.doc.id) return;
  if (s.dirty) {
    note("Unsaved changes.", true,
      el("button.small", { type: "button", onclick: () => { s.dirty = false; pickSong(id); } }, "Open anyway (drops them)"));
    s.ui.list.value = s.doc.id || "";
    return;
  }
  await open(id);
  history.replaceState(null, "", `#audio/${id}`);
}

function newSong() {
  setDoc(D.blank());
  history.replaceState(null, "", "#audio");
  refreshList();
  note("New song. Add a sound or a notes track.");
}

// ---- layout ------------------------------------------------------------------------
// bar (song, name, tempo, transport, save) / track headers | arrangement / piano roll

function layout() {
  const u = s.ui;
  u.list = el("select", { "aria-label": "Open a song", onchange: (e) => pickSong(e.target.value) });
  u.name = el("input.audio-name", { "aria-label": "Song name", oninput: (e) => { s.doc.name = e.target.value; touch(); } });
  u.bpm = el("input", { type: "number", min: 20, max: 300, "aria-label": "Tempo (beats per minute)",
    onchange: (e) => change(() => { s.doc.bpm = Math.min(300, Math.max(20, +e.target.value || 120)); }) });
  u.bars = el("input", { type: "number", min: 1, max: 1024, "aria-label": "Length in bars",
    onchange: (e) => change(() => { s.doc.bars = Math.min(1024, Math.max(1, Math.round(+e.target.value) || 16)); }) });
  u.play = el("button.small.primary", { type: "button", onclick: togglePlay, title: "Play or stop (space)" }, "Play");
  u.loop = el("input", { type: "checkbox", onchange: (e) => change(() => {
    s.doc.loop = e.target.checked ? (s.doc.loop || [0, s.doc.bars * D.BEATS_PER_BAR]) : null; }) });
  u.time = el("span.audio-time", { "aria-live": "off" });
  u.status = el("span.audio-status", { role: "status" });
  u.heads = el("div.audio-heads");
  u.arrange = el("canvas.audio-arrange");
  u.arrangeBox = el("div.audio-arrange-box", {}, u.arrange);
  u.sideHead = el("div.audio-side-main");
  u.sideMain = el("div.audio-side-main");
  u.wamBox = el("div.audio-wam-box");   // kept between redraws: its instrument frame must not reload
  u.side = el("div.audio-side", {}, u.sideHead, u.wamBox, u.sideMain);
  u.piano = el("canvas.audio-piano");
  u.rollBox = el("div.audio-roll-box", {}, u.piano);
  u.picker = el("dialog.audio-picker");
  u.file = el("input", { type: "file", hidden: true, accept: ".mmp,.mmpz,.wav,.mp3,.flac,.ogg", onchange: importFile });
  bindArrange();
  Drums.bind(drumsCtx(), u.piano);
  bindPiano();
  return el("div.audio", {},
    el("div.audio-bar", {}, u.list, u.name,
      el("label.audio-field", {}, "BPM", u.bpm), el("label.audio-field", {}, "Bars", u.bars),
      u.play,
      el("button.small", { type: "button", onclick: () => { stop(); s.cursor = 0; s.x0 = 0; drawCanvases(); }, title: "Back to the start (Home)" }, "To start"),
      el("label.audio-check", { title: "Shift-drag on the ruler to set the loop" }, u.loop, "Loop"),
      u.time,
      el("button.small", { type: "button", onclick: newSong }, "New"),
      el("button.small", { type: "button", onclick: () => u.file.click(), title: "Open an LMMS project (.mmp, .mmpz) as a new song, or add a sound file (WAV, MP3, FLAC, Ogg)" }, "Import file"), u.file,
      el("button.small", { type: "button", onclick: openPicker }, "Add sound"),
      el("button.small", { type: "button", onclick: () => change(() => { s.track = D.addNotesTrack(s.doc, "Notes").id; }) }, "Add notes track"),
      el("button.small", { type: "button", title: "A drum machine track: a step sequencer at the song's tempo, its patterns placed on the lane", onclick: addDrums }, "Add drums"),
      el("button.small", { type: "button", title: "Copy everything in the loop region (shift-drag on the ruler) to just after it, moving what follows along", onclick: repeatLoop }, "Repeat loop"),
      (u.loudness = loudnessPick()),
      el("button.small", { type: "button", onclick: renderToGallery, title: "Mix the song and keep it in the Gallery as MP3 and WAV, with download links" }, "Render to Gallery"),
      el("button.small", { type: "button", onclick: exportMix, title: "Mix the song and download it as a WAV now" }, "Download WAV"),
      el("button.small", { type: "button", onclick: () => openLmms(lmmsCtx()), title: "Save as an LMMS project, read it back after editing it in LMMS, LMMS's own render and stems, samples and their folders" }, "LMMS"),
      el("button.small.primary", { type: "button", onclick: () => save() }, "Save"), u.status),
    el("div.audio-main", {},
      el("div.audio-heads-col", {}, el("div.audio-ruler-gap"), u.heads),
      u.arrangeBox),
    el("div.audio-roll", {}, u.side, u.rollBox),
    u.picker);
}

function note(text, bad = false, ...actions) {
  s.ui.status.className = "audio-status" + (bad ? " bad" : "");
  s.ui.status.replaceChildren(text, ...actions);
}

function touch() {
  s.dirty = true;
  s.ui.status.className = "audio-status";
  s.ui.status.textContent = "Unsaved changes";
}

// Every edit goes through here: one undo step, then redraw.
function change(fn, redrawTracks = true) {
  remember();
  fn();
  touch();
  drawHead();
  if (redrawTracks) drawTracks(); else drawCanvases();
  loadNew();
}

// Sounds a change brought in (a WAM render, recorded keys, an LMMS stem) are fetched for
// the player; without this Play kept using the sounds loaded when the song was opened.
function loadNew() {
  const missing = s.doc.tracks.some((t) => [...(t.clips || []).map((c) => c.src), ...D.samplerSrcs(t), t.stem?.src]
    .some((src) => src && !engine.ready(src)));
  if (!missing) return;
  engine.loadAll(s.doc, (err) => {
    if (err) note(err.message, true);
    drawCanvases();
    if (engine.play && !s.doc.tracks.some((t) => [...D.samplerSrcs(t), t.stem?.src].some((src) => src && !engine.ready(src)))) {
      togglePlay(true);   // playing: restart where it is, now with the new sounds
    }
  });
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
  s.notes = new Set();
  loadNew();
  touch();
  drawHead();
  drawTracks();
}

function drawHead() {
  const u = s.ui, d = s.doc;
  if (document.activeElement !== u.name) u.name.value = d.name;
  if (document.activeElement !== u.bpm) u.bpm.value = d.bpm;
  if (document.activeElement !== u.bars) u.bars.value = d.bars;
  u.loop.checked = !!d.loop;
  if (u.loudness) u.loudness.value = String(d.master?.lufs || 0);
}

// Track headers (one per lane) and the piano roll's side panel follow the tracks.
function drawTracks() {
  s.ui.heads.replaceChildren(...s.doc.tracks.map(trackHead));
  drawSide();
  sizeCanvases();
}

function trackHead(t, i) {
  const on = s.track === t.id;
  const toggle = (key, label, title) => el("button.small.audio-toggle", { type: "button", title, "aria-pressed": String(!!t[key]),
    onclick: () => change(() => { t[key] = !t[key]; }) }, label);
  return el("div.audio-head" + (on ? ".on" : ""), { "data-colour": i % 6, onclick: (e) => {
    if (e.target.closest("button, input, select")) return;
    pick(t); } },
    el("div.audio-head-row", {},
      el("span.audio-swatch"),
      el("input.audio-track-name", { value: t.name, "aria-label": "Track name",
        onchange: (e) => change(() => { t.name = e.target.value.slice(0, 60) || t.name; }) }),
      toggle("mute", "M", "Mute"), toggle("solo", "S", "Solo")),
    el("div.audio-head-row", {},
      el("input", { type: "range", min: 0, max: 200, value: Math.round(t.gain * 100), "aria-label": "Volume", title: "Volume",
        onchange: (e) => change(() => { t.gain = +e.target.value / 100; }, false) }),
      el("input", { type: "range", min: -100, max: 100, value: Math.round(t.pan * 100), "aria-label": "Pan", title: "Pan (double-click: centre)",
        ondblclick: (e) => { e.target.value = 0; change(() => { t.pan = 0; }, false); },
        onchange: (e) => change(() => { t.pan = +e.target.value / 100; }, false) })),
    el("div.audio-head-row", {},
      t.kind === "audio"
        ? el("button.small", { type: "button", title: "The notes the audio notes tool finds in this sound, as a notes track below", onclick: () => notesOf(t) }, "Notes")
        : t.drum ? el("span.audio-kind", { title: `${t.drum.patterns.length} pattern(s), ${t.notes.length} hits` }, "Drums")
        : el("span.audio-kind" + (D.sourceOf(t).kind === "missing" ? ".bad" : ""), { title: `${t.notes.length} notes, played by: ${D.sourceOf(t).label}` },
          D.sourceOf(t).short),
      t.kind === "audio" && t.clips.length ? toolOn(t) : null,
      el("button.small", { type: "button", title: "Move up", onclick: () => moveTrack(t, -1) }, "Up"),
      el("button.small", { type: "button", title: "Move down", onclick: () => moveTrack(t, 1) }, "Down"),
      el("button.small.danger", { type: "button", onclick: () => change(() => {
        s.doc.tracks.splice(s.doc.tracks.indexOf(t), 1);
        if (s.track === t.id) s.track = s.doc.tracks[0]?.id || null; }) }, "Delete")));
}

// Choose a track; a notes track scrolls the piano roll to its notes.
function pick(t) {
  if (s.track !== t.id && t.kind === "notes" && t.notes.length) {
    const ps = t.notes.map((n) => n.p);
    const rows = Math.floor(s.ui.rollBox.clientHeight / P.ROW);
    const mid = (Math.max(...ps) + Math.min(...ps)) / 2;
    s.pitchTop = Math.min(127, Math.max(Math.max(...ps) + 2, Math.round(mid + rows / 2)));
  }
  s.track = t.id;
  drawTracks();
}

function moveTrack(t, by) {
  const i = s.doc.tracks.indexOf(t), j = i + by;
  if (j < 0 || j >= s.doc.tracks.length) return;
  change(() => { s.doc.tracks.splice(i, 1); s.doc.tracks.splice(j, 0, t); });
}

function selectedTrack() {
  return s.doc.tracks.find((t) => t.id === s.track) || null;
}

function drawSide() {
  const t = selectedTrack();
  const u = s.ui;
  if (!t) {
    u.sideHead.replaceChildren(el("h3", {}, "Track"), el("p.audio-hint", {}, "Pick a track to edit its notes, effects and automation."));
    u.sideMain.replaceChildren();
    Wam.section(u.wamBox, null, wamCtx());
    return;
  }
  const views = [["", t.drum ? "Steps" : t.kind === "notes" ? "Notes" : "Clips"], ["gain", "Volume"], ["pan", "Pan"]].map(([k, label]) =>
    el("button.small.audio-toggle", { type: "button", "aria-pressed": String((s.lane || "") === k),
      title: k ? `Draw this track's ${label.toLowerCase()} over time (automation) below` : undefined,
      onclick: () => { s.lane = k || null; s.point = null; drawSide(); drawCanvases(); } }, label));
  const more = moreLanes(t);
  if (more) views.push(more);
  const hint = s.lane
    ? "Click to add a point, drag to move it, right-click to delete, shift-click to hold its value (step) until the next."
    : t.drum ? "The chosen pattern's steps are below."
    : t.kind === "notes" ? "Click to add a note, drag to move, drag its right end to lengthen, right-click to delete. Shift-click adds to the selection; Delete removes it."
      : "Clips are edited in the arrangement above.";
  const parts = [el("h3", {}, t.name), el("div.audio-head-row", {}, ...views), el("p.audio-hint", {}, hint)];
  if (t.drum && !s.lane) parts.push(...Drums.panel(drumsCtx(), t));
  parts.push(...clipPanel(t));
  if (!s.lane) parts.push(...duckPanel(t));
  if (t.kind === "notes" && !t.drum) {
    parts.push(...Panels.playing(t, change),
      el("h4", {}, "Synth"),
      el("label.audio-field", {}, "Synth sound",
        el("select", { onchange: (e) => change(() => { t.synth.wave = e.target.value; }, false) },
          WAVES.map((w) => el("option", { value: w, selected: t.synth.wave === w }, w)))),
      el("label.audio-field", {}, "Brightness",
        el("input", { type: "range", min: 200, max: 12000, step: 100, value: t.synth.cutoff,
          onchange: (e) => change(() => { t.synth.cutoff = +e.target.value; }, false) })),
      el("label.audio-field", {}, "Release",
        el("input", { type: "range", min: 0.02, max: 2, step: 0.02, value: t.synth.release,
          onchange: (e) => change(() => { t.synth.release = +e.target.value; }, false) })),
      el("label.audio-field", {}, "New notes",
        el("select", { onchange: (e) => { s.noteLen = +e.target.value; } },
          NOTE_LENGTHS.map(([v, label]) => el("option", { value: v, selected: +v === s.noteLen }, label)))));
  }
  parts.push(...Panels.effects(t, change, s.openFx), ...Panels.stem(t, change));
  const shown = parts.filter((p) => p != null);
  u.sideHead.replaceChildren(...shown.slice(0, 3));   // name, views, hint; then the instrument
  u.sideMain.replaceChildren(...shown.slice(3));
  Wam.section(u.wamBox, t.drum ? null : t, wamCtx());
}

// What the WAM instrument section needs from the editor.
function wamCtx() {
  return { track: selectedTrack, doc: () => s.doc, change, refresh: () => { if (s) drawSide(); } };
}

// What the LMMS dialog needs from the editor.
function lmmsCtx() {
  return { s, note, change, saveFirst, redraw: drawCanvases,
    reopen: async () => { if (s.doc.id) setDoc(D.fromJson(await get(`/api/songs/${s.doc.id}`)), true); } };
}

// ---- canvases ------------------------------------------------------------------------

function sizeCanvases() {
  const dpr = window.devicePixelRatio || 1;
  const fit = (canvas, box, h) => {
    const w = Math.max(100, box.clientWidth);
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.dpr = dpr;
  };
  fit(s.ui.arrange, s.ui.arrangeBox, P.RULER + Math.max(1, s.doc.tracks.length) * P.LANE);
  fit(s.ui.piano, s.ui.rollBox, Math.max(120, s.ui.rollBox.clientHeight));
  drawCanvases();
}

function drawCanvases() {
  if (!s?.c) return;
  P.arrange(s.ui.arrange, s, s.c);
  const t = selectedTrack();
  const range = s.lane && t ? laneRange(t) : null;
  if (s.lane && !range) s.lane = null;   // its effect is gone, or another track has no such setting
  if (range) P.lane(s.ui.piano, s, s.c, t, range);
  else if (t?.drum) P.steps(s.ui.piano, s, s.c, t);
  else P.pianoRoll(s.ui.piano, s, s.c, t?.kind === "notes" ? t : null);
  const at = s.playhead ?? s.cursor;
  const bar = Math.floor(at / D.BEATS_PER_BAR) + 1, beat = Math.floor(at % D.BEATS_PER_BAR) + 1;
  s.ui.time.textContent = `${bar}.${beat}  ${fmt(D.sec(at, s.doc.bpm))}`;
}

const fmt = (sec) => `${Math.floor(sec / 60)}:${(sec % 60).toFixed(1).padStart(4, "0")}`;

function snap(beat, e) {
  if (e?.altKey) return beat;
  const step = Math.min(1, P.gridStep(s.zoom));
  return Math.round(beat / step) * step;
}

function local(e, canvas) {
  const r = canvas.getBoundingClientRect();
  return { x: e.clientX - r.left, y: e.clientY - r.top };
}

// Wheel: sideways (or shift) scrolls through time, ctrl or cmd zooms round the pointer.
function wheel(e, canvas, vertical) {
  const { x } = local(e, canvas);
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault();
    const at = P.beatOf(s, x);
    s.zoom = Math.min(400, Math.max(2, s.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
    s.x0 = Math.max(0, at - (x - P.KEYS) / s.zoom);
  } else if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
    e.preventDefault();
    s.x0 = Math.max(0, s.x0 + (e.deltaX || e.deltaY) / s.zoom);
  } else if (vertical) {
    e.preventDefault();
    vertical(e.deltaY);
  } else return;
  drawCanvases();
}

// ---- the arrangement: ruler (cursor, loop), clips (move, trim) -----------------------------

function bindArrange() {
  const c = s.ui.arrange;
  c.addEventListener("wheel", (e) => wheel(e, c), { passive: false });
  c.addEventListener("pointerdown", (e) => {
    const { x, y } = local(e, c);
    if (x < P.KEYS) return;
    const beat = P.beatOf(s, x);
    c.setPointerCapture(e.pointerId);
    if (y < P.RULER) {
      s.drag = { kind: e.shiftKey ? "loop" : "seek", from: snap(beat, e) };
      if (!e.shiftKey) { s.cursor = Math.max(0, snap(beat, e)); if (engine.play) togglePlay(true); }
      drawCanvases();
      return;
    }
    const t = s.doc.tracks[Math.floor((y - P.RULER) / P.LANE)];
    if (!t) return;
    const changedTrack = s.track !== t.id;
    if (changedTrack) pick(t);
    let clip = laneClips(t).reverse().find((k) => beat >= k.at && beat <= k.at + clipSpan(k));
    if (clip) {
      const x1 = P.xOf(s, clip.at), x2 = P.xOf(s, clip.at + clipSpan(clip));
      const kind = x2 - x < 7 ? "trimR" : x - x1 < 7 ? "trimL" : "move";
      let dup = false;
      if (e.altKey && kind === "move") {   // alt-drag: drag a copy, the clip stays
        remember();
        clip = D.copyClip(clip, clip.at);
        laneClips(t, true).push(clip);
        dup = true;
      }
      const before = s.clip;
      s.clip = clip.id;
      s.drag = { kind, clip, track: t, start: beat, orig: { ...clip }, saved: dup, dup };
      if (before !== s.clip) drawSide();   // the clip's own settings
    } else {
      if (s.clip) { s.clip = null; drawSide(); }
      s.cursor = Math.max(0, snap(beat, e));
    }
    drawCanvases();
  });
  c.addEventListener("pointermove", (e) => {
    const { x, y } = local(e, c);
    const d = s.drag;
    if (!d) {
      c.style.cursor = y < P.RULER ? "text" : edgeAt(x, y) ? "ew-resize" : "default";
      return;
    }
    const beat = P.beatOf(s, x);
    if (d.kind === "seek") s.cursor = Math.max(0, snap(beat, e));
    else if (d.kind === "loop") {
      const a = Math.max(0, Math.min(d.from, snap(beat, e))), b = Math.max(d.from, snap(beat, e));
      if (b > a) { s.doc.loop = [a, b]; s.ui.loop.checked = true; touch(); }
    } else dragClip(d, beat, y, e);
    drawCanvases();
  });
  const end = () => {
    const d = s.drag;
    s.drag = null;
    if (!d?.saved || !d.track) return;
    if (d.track.drum) { d.track.notes = D.drumNotes(d.track); loadNew(); }
    const last = d.clip.at + clipSpan(d.clip);   // the song grows to hold a clip dragged past its end
    if (last > s.doc.bars * D.BEATS_PER_BAR) { s.doc.bars = Math.ceil(last / D.BEATS_PER_BAR); drawHead(); }
    drawSide();
  };
  c.addEventListener("pointerup", end);
  c.addEventListener("pointercancel", end);
  // sound files from the computer, or sounds dragged from the Add sound list, dropped on a lane
  c.addEventListener("dragover", (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; });
  c.addEventListener("drop", (e) => {
    e.preventDefault();
    const { x, y } = local(e, c);
    const at = Math.max(0, snap(P.beatOf(s, Math.max(P.KEYS, x)), e));
    const lane = s.doc.tracks[Math.floor((y - P.RULER) / P.LANE)];
    const to = lane?.kind === "audio" ? lane : null;
    const fromList = e.dataTransfer.getData("application/x-forge-sound");
    if (fromList) { const { src, name } = JSON.parse(fromList); addSound(src, name, { at, track: to }); return; }
    for (const file of e.dataTransfer.files) uploadSound(file, { at, track: to });
  });
}

// The clips on a track's lane: audio clips, or a drum track's pattern clips (live arrays when `live`).
function laneClips(t, live = false) {
  const list = t.kind === "audio" ? t.clips : t.drum ? t.drum.clips : [];
  return live ? list : [...list];
}

function clipSpan(k) {
  return k.pattern ? k.span : D.clipBeats(k, s.doc.bpm);
}

function edgeAt(x, y) {
  const t = s.doc.tracks[Math.floor((y - P.RULER) / P.LANE)];
  if (!t) return false;
  return laneClips(t).some((k) => {
    const x1 = P.xOf(s, k.at), x2 = P.xOf(s, k.at + clipSpan(k));
    return Math.abs(x - x1) < 7 || Math.abs(x - x2) < 7;
  });
}

function dragClip(d, beat, y, e) {
  const { clip, orig } = d;
  const db = beat - d.start;
  if (!d.saved) { if (Math.abs(db) * s.zoom < 3) return; remember(); d.saved = true; }
  const q = (b) => (d.dup ? (e.shiftKey ? b : snap(b)) : snap(b, e));   // a copy dragged with alt still snaps (shift: free)
  if (d.kind === "move") {
    clip.at = Math.max(0, q(orig.at + db));
    const to = s.doc.tracks[Math.floor((y - P.RULER) / P.LANE)];   // dragged onto another track of its kind
    if (to && to !== d.track && (clip.pattern ? !!to.drum : to.kind === "audio")) {
      if (!clip.pattern || to.drum.patterns.some((p) => p.id === clip.pattern)) {
        const from = laneClips(d.track, true);
        from.splice(from.indexOf(clip), 1);
        laneClips(to, true).push(clip);
        if (d.track.drum) d.track.notes = D.drumNotes(d.track);
        d.track = to;
        s.track = to.id;
      }
    }
  } else if (clip.pattern || clip.loop) {
    // drum blocks and loops: the right end repeats, the left end moves the start
    if (d.kind === "trimR") clip.span = Math.max(0.25, q(orig.at + orig.span + db) - orig.at);
    else {
      const at = Math.min(Math.max(0, q(orig.at + db)), orig.at + orig.span - 0.25);
      Object.assign(clip, { at, span: orig.span - (at - orig.at) });
    }
  } else if (d.kind === "trimR") {
    const s0 = engine.ready(clip.src);
    const full = s0 ? s0.buffer.duration : orig.offset + orig.length;
    const endBeat = q(orig.at + D.beats(orig.length, s.doc.bpm) + db);
    const want = D.sec(endBeat - orig.at, s.doc.bpm);
    if (s0 && want > full - orig.offset + 0.02) {
      // dragged past the end of its sound: it becomes a loop of what it played, repeated
      Object.assign(clip, { length: orig.length });
      D.makeLoop(clip, s.doc.bpm, D.guessBeats(orig.length, s.doc.bpm));
      clip.span = endBeat - orig.at;
      d.orig = { ...clip, span: D.clipBeats(clip, s.doc.bpm) };
      d.start = beat;
      note("Now a loop: it repeats to fill the clip. Its settings are under the track's name below.");
      drawSide();
    } else clip.length = Math.min(full - orig.offset, Math.max(0.05, want));
  } else {
    let at = q(orig.at + db);
    at = Math.max(at, orig.at - D.beats(orig.offset, s.doc.bpm), 0);   // not before the sound starts
    at = Math.min(at, orig.at + D.beats(orig.length - 0.05, s.doc.bpm));
    const moved = D.sec(at - orig.at, s.doc.bpm);
    Object.assign(clip, { at, offset: orig.offset + moved, length: orig.length - moved });
  }
  if (d.track.drum && d.kind !== "move") d.track.notes = D.drumNotes(d.track);
  touch();
}

// ---- copy, paste, repeat -----------------------------------------------------------------

function selectedClip() {
  const t = selectedTrack();
  return t && s.clip ? laneClips(t, true).find((k) => k.id === s.clip) || null : null;
}

function copyClip() {
  const k = selectedClip();
  if (!k) return false;
  s.clipboard = { drum: !!k.pattern, clip: JSON.parse(JSON.stringify(k)) };
  note("Copied the clip: Cmd-V pastes it at the edit cursor on the chosen track.");
  return true;
}

function pasteClip(at = s.cursor) {
  const t = selectedTrack(), cb = s.clipboard;
  if (!t || !cb) return false;
  if (cb.drum ? !t.drum?.patterns.some((p) => p.id === cb.clip.pattern) : t.kind !== "audio") {
    note(cb.drum ? "Paste a drum block on its own drum track." : "Paste a sound clip on an audio track.", true);
    return true;
  }
  change(() => {
    const k = D.copyClip(cb.clip, Math.max(0, at));
    laneClips(t, true).push(k);
    s.clip = k.id;
    if (t.drum) t.notes = D.drumNotes(t);
    s.doc.bars = Math.max(s.doc.bars, Math.ceil((k.at + clipSpan(k)) / D.BEATS_PER_BAR));
  });
  return true;
}

// Cmd-D: a copy straight after the clip.
function duplicateClip() {
  const k = selectedClip();
  if (!k) return false;
  s.clipboard = { drum: !!k.pattern, clip: JSON.parse(JSON.stringify(k)) };
  return pasteClip(k.at + clipSpan(k));
}

// Everything in the loop region copied to just after it; whatever came after moves along.
function repeatLoop() {
  const r = s.doc.loop;
  if (!r) { note("Shift-drag on the ruler to mark the bars to repeat, then press Repeat loop.", true); return; }
  const [a, b] = r, len = b - a;
  change(() => {
    for (const t of s.doc.tracks) {
      const later = (x) => x >= b - 1e-6;
      const inside = (x) => x >= a - 1e-6 && x < b - 1e-6;
      for (const list of [t.clips, t.drum?.clips].filter(Boolean)) {
        const copies = list.filter((k) => inside(k.at)).map((k) => D.copyClip(k, k.at + len));
        for (const k of list) if (later(k.at)) k.at += len;
        list.push(...copies);
      }
      if (t.drum) t.notes = D.drumNotes(t);
      else if (t.notes?.length) {
        const copies = t.notes.filter((n) => inside(n.t)).map((n) => ({ ...n, t: n.t + len }));
        for (const n of t.notes) if (later(n.t)) n.t += len;
        t.notes.push(...copies);
      }
      for (const lane of Object.values(t.automation || {})) {
        const pts = lane.points || [];
        const copies = pts.filter((p) => inside(p.t)).map((p) => ({ ...p, t: p.t + len }));
        for (const p of pts) if (later(p.t)) p.t += len;
        lane.points = [...pts, ...copies].sort((p, q) => p.t - q.t);
      }
    }
    s.doc.bars += Math.ceil(len / D.BEATS_PER_BAR);
    s.doc.loop = [b, b + len];
  });
  note(`Repeated ${len / D.BEATS_PER_BAR} bar(s); the loop now marks the copy.`);
}

// ---- drums ----------------------------------------------------------------------------------

function drumsCtx() {
  return { s, change, note, track: selectedTrack, redraw: () => { drawSide(); drawCanvases(); }, preview: previewHit, loadNew, audition };
}

async function addDrums() {
  let t;
  change(() => { t = D.addDrumTrack(s.doc); s.track = t.id; s.lane = null; });
  await Drums.fillKit(drumsCtx(), t);
}

// The chosen pattern alone, looped at the song's tempo, the other tracks silent. Edits to it
// are heard from the next pass; the step grid shows where it is.
function audition(t) {
  if (s.audition) { stop(); return; }
  stop();
  const pt = Drums.current(t), len = D.patternBeats(pt);
  const solo = { ...t, mute: false, solo: false, drum: { ...t.drum, clips: [{ id: "audition", pattern: pt.id, at: 0, span: len }] } };
  solo.notes = D.drumNotes(solo);
  const doc = { ...s.doc, tracks: [solo], loop: [0, len] };
  let heard = t.notes;
  engine.start(doc, 0);
  s.audition = { track: t.id };
  drawSide();
  const tick = () => {
    if (!s?.audition) return;
    if (t.notes !== heard) { heard = t.notes; solo.notes = D.drumNotes(solo); }   // an edit: the next pass plays it
    const at = engine.position();
    if (at === null) { stop(); return; }
    s.auditionAt = at;
    drawCanvases();
    s.raf = requestAnimationFrame(tick);
  };
  s.raf = requestAnimationFrame(tick);
}

async function previewHit(t, p) {
  const src = t.sampler?.keys?.[p];
  if (!src) return;
  try {
    const sound = await engine.load(src);
    const ctx = engine.context();
    ctx.resume();
    const n = ctx.createBufferSource();
    n.buffer = sound.buffer;
    const g = ctx.createGain();
    g.gain.value = 0.6 * t.gain;
    n.connect(g).connect(ctx.destination);
    n.start();
  } catch { /* not loaded: no preview */ }
}

// ---- a clip's own settings (side panel) --------------------------------------------------

const FIT_BEATS = [1, 2, 4, 8, 16, 32, 64];

function clipPanel(t) {
  const k = selectedClip();
  if (!k || t.kind !== "audio") return [];
  const sound = engine.ready(k.src);
  const parts = [el("h4", {}, "Clip"),
    el("label.audio-check", { title: "Repeat this part of the sound to fill the clip (dragging the right end past the sound's end does this too)" },
      el("input", { type: "checkbox", checked: !!k.loop, onchange: (e) => change(() => {
        if (e.target.checked) D.makeLoop(k, s.doc.bpm, D.guessBeats(k.length, s.doc.bpm)); else D.unLoop(k, s.doc.bpm);
      }) }), "Loop")];
  if (k.loop) {
    const guess = D.guessBeats(k.loop, s.doc.bpm);
    parts.push(
      el("label.audio-field", { title: "Stretch the loop so it lasts exactly this many beats at the song's tempo (and follows tempo changes)" }, "Fit to tempo",
        el("select", { onchange: (e) => change(() => {
          const n = +e.target.value;
          if (n) { const passes = k.span / (k.fit || D.beats(k.loop, s.doc.bpm)); k.fit = n; k.span = Math.round(passes * n * 4) / 4; }
          else { const passes = k.span / k.fit; delete k.fit; k.span = passes * D.beats(k.loop, s.doc.bpm); }
        }) }, [el("option", { value: 0, selected: !k.fit }, "Off (its own speed)"),
          ...FIT_BEATS.map((n) => el("option", { value: n, selected: k.fit === n }, `${n} beat${n > 1 ? "s" : ""}${n === guess ? " (likely)" : ""}`))])),
      el("label.audio-field", {}, "Pitch",
        el("select", { disabled: !k.fit, onchange: (e) => change(() => { k.pitch = e.target.value; }) },
          el("option", { value: "keep", selected: k.pitch !== "follow" }, "Keep (stretch in time)"),
          el("option", { value: "follow", selected: k.pitch === "follow" }, "Follow the speed (like a record)"))),
      el("button.small", { type: "button", title: "Repeat it to the end of the song", onclick: () => change(() => {
        k.span = Math.max(0.25, s.doc.bars * D.BEATS_PER_BAR - k.at);
      }) }, "Fill to the end"));
    if (k.fit && sound) parts.push(el("p.audio-hint", {}, `Its own tempo: about ${Math.round((k.fit * 60) / k.loop)} BPM; the song's: ${s.doc.bpm}.`));
  }
  parts.push(el("p.audio-hint", {}, "Alt-drag a clip to copy it; Cmd-C, Cmd-V (at the edit cursor) and Cmd-D (copy just after) work on the chosen clip."));
  return parts;
}

// ---- the piano roll -------------------------------------------------------------------

function notesTrack() {
  const t = selectedTrack();
  return t?.kind === "notes" && !t.drum ? t : null;
}

function noteAt(t, x, y) {
  const p = s.pitchTop - Math.floor(y / P.ROW), beat = P.beatOf(s, x);
  return [...t.notes].reverse().find((n) => n.p === p && beat >= n.t && beat <= n.t + n.d) || null;
}

function bindPiano() {
  const c = s.ui.piano;
  c.addEventListener("wheel", (e) => wheel(e, c, (dy) => {
    s.pitchTop = Math.min(127, Math.max(12, s.pitchTop + Math.sign(dy) * -2));
  }), { passive: false });
  c.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    if (s.lane) { laneDelete(e); return; }
    const t = notesTrack();
    const { x, y } = local(e, c);
    const n = t && noteAt(t, x, y);
    if (n) change(() => { t.notes.splice(t.notes.indexOf(n), 1); s.notes.delete(n); }, false);
  });
  c.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    if (s.lane) { laneDown(e); return; }
    const t = notesTrack();
    if (!t) return;
    const { x, y } = local(e, c);
    const p = s.pitchTop - Math.floor(y / P.ROW);
    if (x < P.KEYS) { engine.preview(t.synth, p); return; }
    c.setPointerCapture(e.pointerId);
    const beat = P.beatOf(s, x);
    let n = noteAt(t, x, y);
    if (n) {
      if (e.shiftKey) { s.notes.has(n) ? s.notes.delete(n) : s.notes.add(n); drawCanvases(); return; }
      if (!s.notes.has(n)) s.notes = new Set([n]);
      const resize = P.xOf(s, n.t + n.d) - x < 6;
      s.drag = { kind: resize ? "resize" : "move", start: beat, startP: p, saved: false,
        orig: [...s.notes].map((m) => [m, { ...m }]) };
    } else {
      remember();
      const step = Math.min(1, P.gridStep(s.zoom));
      n = { t: Math.max(0, e.altKey ? beat : Math.floor(beat / step) * step), d: s.noteLen, p, v: 0.8 };
      t.notes.push(n);
      s.notes = new Set([n]);
      engine.preview(t.synth, p);
      touch();
      s.drag = { kind: "resize", start: n.t + n.d, startP: p, saved: true, orig: [[n, { ...n }]] };
    }
    drawCanvases();
  });
  c.addEventListener("pointermove", (e) => {
    if (s.lane) { laneMove(e); return; }
    const { x, y } = local(e, c);
    const t = notesTrack(), d = s.drag;
    if (!d) {
      const n = t && x >= P.KEYS && noteAt(t, x, y);
      c.style.cursor = n && P.xOf(s, n.t + n.d) - x < 6 ? "ew-resize" : n ? "grab" : "crosshair";
      return;
    }
    const db = P.beatOf(s, x) - d.start, dp = s.pitchTop - Math.floor(y / P.ROW) - d.startP;
    if (!d.saved) { if (Math.abs(db) * s.zoom < 3 && !dp) return; remember(); d.saved = true; }
    const step = e.altKey ? 0 : Math.min(1, P.gridStep(s.zoom));
    const q = (v) => (step ? Math.round(v / step) * step : v);
    for (const [n, o] of d.orig) {
      if (d.kind === "move") { n.t = Math.max(0, o.t + q(db)); n.p = Math.min(127, Math.max(0, o.p + dp)); }
      else n.d = Math.max(step || 1 / 16, o.d + q(db));
    }
    if (d.kind === "move" && dp !== d.lastDp) { d.lastDp = dp; engine.preview(t.synth, d.orig[0][0].p); }
    touch();
    drawCanvases();
  });
  const end = () => { if (s.drag) { s.drag = null; drawTracks(); } };
  c.addEventListener("pointerup", end);
  c.addEventListener("pointercancel", end);
}

// ---- automation lane (volume or pan over time), in the piano roll's place -------------------

// Every setting of the track that a lane can move besides volume and pan: each effect's
// automatable settings ("fx:<effect id>:<setting>", js/audio/effects.js) and, for a WAM 2
// instrument whose frame has loaded, its parameters ("wam:<id>", played into its render).
function laneChoices(t) {
  const out = [];
  for (const fx of t.effects || []) {
    if (!fx.id) continue;
    const name = FX.effectDef(fx.type)?.label || fx.type;
    for (const [key, q] of FX.automatable(fx.type)) {
      out.push({ key: `fx:${fx.id}:${key}`, label: `${name}: ${q.label}${q.unit ? ` (${q.unit})` : ""}`,
        min: q.min, max: q.max, unit: q.unit, base: key === "wet" ? (fx.wet ?? 1) : { ...FX.defaults(fx.type), ...(fx.params || {}) }[key] });
    }
  }
  for (const q of Wam.paramInfo(t)) {
    out.push({ key: `wam:${q.id}`, label: `${q.plugin || "Instrument"}: ${q.label}`, min: q.min, max: q.max, unit: q.units,
      base: t.wam?.state?.params?.[q.id] ?? q.def });
  }
  return out;
}

// The chosen lane's range, or null (its effect was taken out, or its instrument is not loaded).
function laneRange(t = selectedTrack()) {
  if (!t || !s.lane) return null;
  if (s.lane === "gain" || s.lane === "pan") return P.laneRange(s.lane, t);
  const c = laneChoices(t).find((x) => x.key === s.lane);
  return c ? P.laneRange(s.lane, t, c) : null;
}

function moreLanes(t) {
  const choices = laneChoices(t);
  const kept = Object.keys(t.automation || {}).filter((k) => k !== "gain" && k !== "pan");
  if (!choices.length && !kept.length) return null;
  const has = (k) => (t.automation?.[k]?.points || []).length > 0;
  const options = choices.map((c) => el("option", { value: c.key, selected: s.lane === c.key }, `${has(c.key) ? "\u2022 " : ""}${c.label}`));
  for (const k of kept) {   // lanes whose effect or instrument is not here now (still kept in the song)
    if (!choices.some((c) => c.key === k)) options.push(el("option", { value: k, disabled: true }, `\u2022 ${k} (${k.startsWith("wam:") ? "open the instrument to edit" : "its effect is gone"})`));
  }
  return el("select.audio-lane-pick", { "aria-label": "Automate another setting", title: "Draw an effect's or the instrument's setting over time",
    onchange: (e) => { s.lane = e.target.value || null; s.point = null; drawSide(); drawCanvases(); } },
    el("option", { value: "", selected: !choices.some((c) => c.key === s.lane) }, "Other settings..."), ...options);
}

function lanePoints(create = false) {
  const t = selectedTrack();
  if (!t) return null;
  if (create) ((t.automation ||= {})[s.lane] ||= { points: [] });
  return t.automation?.[s.lane]?.points || null;
}

function pointAt(x, y) {
  const c = s.ui.piano, h = c.clientHeight;
  return (lanePoints() || []).find((p) => Math.abs(P.xOf(s, p.t) - x) < 7 && Math.abs(P.laneY(h, laneRange(), p.v) - y) < 7) || null;
}

function laneDown(e) {
  const c = s.ui.piano;
  const { x, y } = local(e, c);
  if (x < P.KEYS) return;
  c.setPointerCapture(e.pointerId);
  let p = pointAt(x, y);
  if (p && e.shiftKey) { change(() => { p.c = p.c === "step" ? "linear" : "step"; }, false); return; }
  remember();
  if (!p) {
    const step = Math.min(1, P.gridStep(s.zoom));
    const beat = Math.max(0, e.altKey ? P.beatOf(s, x) : Math.round(P.beatOf(s, x) / step) * step);
    p = { t: beat, v: Math.round(P.laneV(c.clientHeight, laneRange(), y) * 100) / 100, c: "linear" };
    const pts = lanePoints(true);
    pts.push(p);
    pts.sort((a, b) => a.t - b.t);
    touch();
  }
  s.point = p;
  s.drag = { kind: "point" };
  drawCanvases();
}

function laneMove(e) {
  const c = s.ui.piano;
  const { x, y } = local(e, c);
  if (!s.drag) { c.style.cursor = pointAt(x, y) ? "grab" : x >= P.KEYS ? "crosshair" : "default"; return; }
  const p = s.point, step = e.altKey ? 0 : Math.min(1, P.gridStep(s.zoom));
  const beat = Math.max(0, P.beatOf(s, x));
  p.t = step ? Math.round(beat / step) * step : beat;
  p.v = Math.round(P.laneV(c.clientHeight, laneRange(), y) * 100) / 100;
  lanePoints().sort((a, b) => a.t - b.t);
  touch();
  drawCanvases();
}

function laneDelete(e) {
  const { x, y } = local(e, s.ui.piano);
  const p = pointAt(x, y);
  if (!p) return;
  change(() => {
    const pts = lanePoints();
    pts.splice(pts.indexOf(p), 1);
    if (!pts.length) delete selectedTrack().automation[s.lane];
  }, false);
}

// ---- transport -----------------------------------------------------------------------

function togglePlay(restart = false) {
  if (s.audition || (engine.play && !restart)) { stop(); return; }
  if (s.doc.tracks.some((t) => t.clips?.some((c) => c.src && !engine.ready(c.src)))) note("Some sounds are still loading; they join once loaded.");
  const from = s.doc.loop && (s.cursor < s.doc.loop[0] || s.cursor >= s.doc.loop[1]) ? s.doc.loop[0] : s.cursor;
  engine.start(s.doc, from);
  s.ui.play.textContent = "Stop";
  cancelAnimationFrame(s.raf);
  const tick = () => {
    if (!s) return;
    const at = engine.position();
    s.playhead = at;
    if (at === null) { stop(); return; }
    const w = s.ui.arrange.clientWidth;
    if (P.xOf(s, at) > w - 40) s.x0 = at - (w * 0.2 - P.KEYS) / s.zoom;   // follow the play head
    drawCanvases();
    s.raf = requestAnimationFrame(tick);
  };
  s.raf = requestAnimationFrame(tick);
}

function stop() {
  engine.stop();
  if (!s) return;
  cancelAnimationFrame(s.raf);
  s.playhead = null;
  if (s.audition) { s.audition = null; s.auditionAt = null; drawSide(); }
  if (s.ui.play) s.ui.play.textContent = "Play";
  drawCanvases();
}

function onKey(e) {
  if (e.target.closest?.("input, select, textarea, dialog")) return;
  const mod = e.metaKey || e.ctrlKey;
  if (e.code === "Space") { e.preventDefault(); togglePlay(); }
  else if (e.key === "Home") { s.cursor = 0; s.x0 = 0; drawCanvases(); }
  else if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); undo(!e.shiftKey); }
  else if (mod && e.key.toLowerCase() === "y") { e.preventDefault(); undo(false); }
  else if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); save(); }
  else if (mod && e.key.toLowerCase() === "c" && !window.getSelection()?.toString()) { if (copyClip()) e.preventDefault(); }
  else if (mod && e.key.toLowerCase() === "v") { if (pasteClip()) e.preventDefault(); }
  else if (mod && e.key.toLowerCase() === "d") { e.preventDefault(); duplicateClip(); }
  else if (e.key === "Delete" || e.key === "Backspace") {
    const t = selectedTrack();
    if (t?.kind === "notes" && s.notes.size) {
      e.preventDefault();
      change(() => { t.notes = t.notes.filter((n) => !s.notes.has(n)); s.notes = new Set(); }, false);
    } else if (t && s.clip && laneClips(t).some((k) => k.id === s.clip)) {
      e.preventDefault();
      change(() => {
        const list = laneClips(t, true);
        list.splice(list.findIndex((k) => k.id === s.clip), 1);
        if (t.drum) t.notes = D.drumNotes(t);
        s.clip = null;
      });
    }
  }
}

// ---- sounds in: the Gallery's audio, and the notes found in it --------------------------

async function openPicker() {
  const u = s.ui;
  const list = el("ul.audio-picks");
  const search = el("input", { type: "search", placeholder: "Filter by name, tool or collection", "aria-label": "Filter sounds" });
  u.picker.replaceChildren(el("form.audio-picker-head", { method: "dialog" },
    el("h3", {}, "Add a sound from the Gallery (or drag one onto a lane)"), el("button.small", { type: "submit" }, "Close")), search, list);
  u.picker.show();   // not modal: its sounds can be dragged onto the lanes
  list.append(el("li.audio-hint", {}, "Loading..."));
  const items = (await get("/api/gallery").catch(() => [])).filter((i) => i.kind === "audio");
  const show = () => {
    const q = search.value.trim().toLowerCase();
    const hits = items.filter((i) => !q || [i.file, i.label, i.tool_name, i.collection, i.prompt].some((v) => (v || "").toLowerCase().includes(q)));
    list.replaceChildren(...(hits.length ? hits.slice(0, 200).map((i) => el("li.audio-pick-row", { draggable: "true",
      title: "Click Add, or drag it onto a lane",
      ondragstart: (e) => { e.dataTransfer.setData("application/x-forge-sound", JSON.stringify({ src: D.srcOf(i), name: soundName(i) })); e.dataTransfer.effectAllowed = "copy"; } },
      el("button.audio-pick", { type: "button", onclick: () => { u.picker.close(); addSound(D.srcOf(i), soundName(i)); } },
        el("strong", {}, soundName(i)),
        el("span", {}, [i.tool_name, i.collection, new Date((i.made || 0) * 1000).toLocaleDateString()].filter(Boolean).join(", "))),
      el("button.small", { type: "button", title: "Split it into stems and turn each into notes: a new song to edit note by note",
        onclick: () => { u.picker.close(); songFromSound(D.srcOf(i), soundName(i)); } }, "As a new song")))
      : [el("li.audio-hint", {}, items.length ? "Nothing matches." : "No sounds in the Gallery yet.")]));
  };
  search.addEventListener("input", show);
  show();
}

// A finished sound as a new song to edit note by note (server/forge/song_from_audio.py):
// split into stems, each stem's notes found and played by a sample of its own sound.
async function songFromSound(src, name) {
  if (s.dirty) { note("Save or drop your changes before opening another song.", true); return; }
  let task;
  try {
    task = await send("POST", "/api/songs/from-sound", { src, name: `${name} (notes)`.slice(0, 80) });
  } catch (e) { note(e.message, true); return; }
  while (task.status === "running") {
    note(`Turning ${name} into a song: ${task.message || "starting"}. Stem splits wait their turn on the queue.`);
    await new Promise((r) => setTimeout(r, 3000));
    task = await get(`/api/lmms/tasks/${task.id}`).catch(() => ({ status: "failed", message: "lost track of the task (was the server restarted?)" }));
  }
  if (task.status === "failed") { note(`Could not turn ${name} into a song: ${task.message}`, true); return; }
  await open(task.result.song);
  history.replaceState(null, "", `#audio/${task.result.song}`);
  note(`${task.result.name}: ${task.result.tracks.join(", ")} at ${task.result.bpm} BPM. Each track plays its notes with a sample of its own `
    + "sound; switch on its stem to hear the original part. The whole sound is the muted top track.");
}

function soundName(i) {
  const file = i.file.replace(/\.[^.]+$/, "");
  return i.label && !/^(song|notes)-?\d*$/.test(file) ? `${file} (${i.label})` : i.label || file;
}

// A file from this computer: an LMMS project becomes a new song (its instruments as
// samplers, made on the server); a sound is uploaded and added as an audio track.
async function importFile(e) {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const name = file.name.replace(/\.[^.]+$/, "");
  try {
    if (/\.mmpz?$/i.test(file.name)) {
      if (s.dirty) { note("Save or drop your changes before opening another song.", true); return; }
      note(`Importing ${file.name}: LMMS plays each instrument the browser cannot once per key (a few seconds per new instrument)...`);
      const r = await fetch(`/api/songs/import-lmms?name=${encodeURIComponent(name)}`, { method: "POST", credentials: "same-origin", body: file });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `import failed (${r.status})`);
      const song = await r.json();
      await open(song.id);
      history.replaceState(null, "", `#audio/${song.id}`);
      const w = song.warnings || [], miss = song.missing || [];
      note(`Imported ${file.name}: ${song.tracks.length} tracks.${w.length ? " " + w.join("; ") + "." : ""}`
        + (miss.length ? ` ${miss.length} samples were not found and play on the synth.` : ""), miss.length > 0,
      ...(miss.length ? [el("button.small", { type: "button", onclick: () => openLmms(lmmsCtx(), "missing") }, "Find them")] : []));
      if (miss.length) openLmms(lmmsCtx(), "missing");
    } else {
      await uploadSound(file);
    }
  } catch (err) {
    note(err.message, true);
  }
}

async function uploadSound(file, where = {}) {
  if (!/\.(wav|mp3|flac|ogg)$/i.test(file.name)) { note(`${file.name}: drop WAV, MP3, FLAC or Ogg sounds here.`, true); return; }
  note(`Uploading ${file.name}...`);
  try {
    const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: file });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `upload failed (${r.status})`);
    await addSound(`upload:${(await r.json()).id}`, file.name.replace(/\.[^.]+$/, ""), where);
  } catch (e) { note(e.message, true); }
}

// A sound onto the song: on `where.track` (an audio track) at `where.at`, else a new track at
// the edit cursor. A short sound that lasts whole bars at a tempo near the song's comes in as a
// loop fitted to the tempo, four bars long (drag its right end for more).
const LOOP_MAX_SECONDS = 20;

async function addSound(src, name, where = {}) {
  note(`Loading ${name}...`);
  try {
    const sound = await engine.load(src);
    (engine.loaded = engine.loaded || new Map()).set(src, sound);
    const seconds = sound.buffer.duration;
    const fit = seconds <= LOOP_MAX_SECONDS ? D.guessBeats(seconds, s.doc.bpm) : null;
    const at = where.at ?? s.cursor;
    let clip;
    change(() => {
      if (where.track) {
        clip = { id: D.uid(), src, at, offset: 0, length: seconds, label: name.slice(0, 80) };
        where.track.clips.push(clip);
        s.track = where.track.id;
      } else {
        const t = D.addAudioTrack(s.doc, name.slice(0, 60), src, seconds, at);
        clip = t.clips[0];
        clip.label = name.slice(0, 80);
        s.track = t.id;
      }
      if (fit) {
        D.makeLoop(clip, s.doc.bpm, fit);
        clip.span = Math.max(fit, 4 * D.BEATS_PER_BAR);
      }
      s.clip = clip.id;
      s.doc.bars = Math.max(s.doc.bars, Math.ceil((at + D.clipBeats(clip, s.doc.bpm)) / D.BEATS_PER_BAR));
    });
    note(fit ? `Added ${name} as a loop: ${fit} beats at the song's tempo (its own is about ${Math.round((fit * 60) / seconds)} BPM). Untick Loop under the track to play it once.`
      : `Added ${name} (${fmt(seconds)}).`);
  } catch (e) {
    note(e.message, true);
  }
}

// An audio track's notes: the audio notes tool's newest run on its sound, as a notes
// track under it; if the sound has none yet, the tool runs and the notes arrive after.
async function notesOf(t) {
  const clip = t.clips[0];
  if (!clip) return note("This track has no sound.", true);
  try {
    const found = await get(`/api/song-notes?src=${encodeURIComponent(clip.src)}`).catch((e) => {
      if (/not been turned into notes/.test(e.message)) return null;
      throw e;
    });
    if (found) return addNotesFor(t, clip, found);
    const job = await send("POST", "/api/tools/audio-notes/run", {
      inputs: { audio: clip.src.replace(/^upload:/, "") }, collection: "Audio editor", label: `notes of ${t.name}` });
    note(`Finding the notes in ${t.name} (job ${job.id})...`);
    for (let tries = 0; tries < 200; tries++) {
      await new Promise((r) => setTimeout(r, 3000));
      const j = await get(`/api/jobs/${job.id}`);
      if (j.status === "done") return addNotesFor(t, clip, await get(`/api/song-notes?src=${encodeURIComponent(clip.src)}`));
      if (["failed", "error", "cancelled"].includes(j.status)) throw new Error(`The notes tool stopped: ${j.error || j.status}`);
    }
  } catch (e) {
    note(e.message, true);
  }
}

// Any tool on the track's sound (the chosen clip's, else its first): the result as a track of its
// own at the same place, or in the clip.
const toolOn = (t) => toolButton(() => {
  const clip = t.clips.find((c) => c.id === s.clip) || t.clips[0];
  return { src: clip.src, kind: "audio", name: t.name, collection: s.doc.name || "Audio editor",
    add: (src, kind, name) => addSound(src, name, { at: clip.at }),
    replace: async (src) => {
      note("Loading the new sound...");
      const sound = await engine.load(src);
      (engine.loaded = engine.loaded || new Map()).set(src, sound);
      change(() => { clip.src = src; });
      note("Swapped in.");
    } };
}, note);

function addNotesFor(t, clip, found) {
  const notes = D.notesFromSound(found.notes, clip, s.doc.bpm);
  change(() => {
    const n = D.addNotesTrack(s.doc, `${t.name} notes`.slice(0, 60), notes, s.doc.tracks.indexOf(t) + 1);
    n.mute = true;   // heard beside its sound only when unmuted
    pick(n);
  });
  note(`${notes.length} notes from ${t.name} (muted: unmute it, or mute the sound, to hear them).`);
}

// ---- the mix out -----------------------------------------------------------------------

async function exportMix() {
  note("Rendering the mix...");
  try {
    const blob = await engine.render(s.doc);
    const a = el("a", { href: URL.createObjectURL(blob), download: `${s.doc.name.replace(/[^\w -]+/g, "").trim() || "mix"}.wav` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    note(`Mix rendered (${fmt(D.sec(D.endBeat(s.doc), s.doc.bpm))}). ${loudnessSaid()}`);
  } catch (e) {
    note(e.message, true);
  }
}

// The mix kept in the Gallery (collection Songs): the server adds an MP3 beside the WAV.
async function renderToGallery() {
  if ((s.dirty || !s.doc.id) && !(await saveFirst())) return;
  note("Rendering the mix...");
  try {
    const blob = await engine.render(s.doc);
    note("Saving to the Gallery...");
    const r = await fetch(`/api/songs/${s.doc.id}/render`, { method: "POST", credentials: "same-origin", body: blob });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `render not saved (${r.status})`);
    const done = await r.json();
    const fileLink = (f) => el("a", { href: `/api/outputs/${done.job}/${f}`, download: f }, `Download ${f.split(".").pop().toUpperCase()}`);
    note(`In the Gallery (collection Songs), ${fmt(D.sec(D.endBeat(s.doc), s.doc.bpm))}. ${loudnessSaid()}`, false,
      ...done.files.map(fileLink), el("a", { href: `#gallery/Songs/${done.job}` }, "Open in Gallery"));
  } catch (e) {
    note(e.message, true);
  }
}

// The song's loudness target for renders (stored with the song, doc.master.lufs).
function loudnessPick() {
  const now = s.doc?.master?.lufs || 0;
  return el("select.audio-loudness", { "aria-label": "Loudness of renders", title: "Renders are measured (BS.1770) and brought to this loudness, a limiter holding the peaks at -1 dBTP",
    onchange: (e) => change(() => {
      const v = +e.target.value;
      if (v) s.doc.master = { ...(s.doc.master || {}), lufs: v }; else delete s.doc.master;
    }) },
  el("option", { value: 0, selected: !now }, "Loudness as mixed"),
  ...Loud.TARGETS.map(([v, label]) => el("option", { value: v, selected: now === v, title: label }, `Loudness ${label.split(" (")[0]}`)));
}

function loudnessSaid() {
  const l = engine.loudness;
  if (!l?.after || !Number.isFinite(l.after.lufs)) return "";
  const n = (v) => v.toFixed(1).replace("-", "\u2212");
  if (!l.before) return `Loudness ${n(l.after.lufs)} LUFS, peak ${n(l.after.peak)} dBFS.`;
  return `Loudness ${n(l.before.lufs)} -> ${n(l.after.lufs)} LUFS (${l.gain >= 0 ? "+" : ""}${n(l.gain)} dB)`
    + (l.limited ? `, peak ${n(l.after.peak)} dBTP: ${Loud.limiterSaid(l)}.` : ".");
}

// A track's ducking: it drops while another track plays (a voice over music, a kick over a bass).
function duckPanel(t) {
  const others = s.doc.tracks.filter((u) => u !== t);
  if (!others.length) return [];
  const d = t.duck || {};
  const set = (k, v) => change(() => { t.duck = { amount: 9, threshold: 0.05, release: 0.25, ...t.duck, [k]: v }; }, false);
  const parts = [el("h4", {}, "Ducking"),
    el("label.audio-field", { title: "This track gets quieter while the chosen track plays" }, "Duck under",
      el("select", { onchange: (e) => change(() => { if (e.target.value) set("under", e.target.value); else delete t.duck; }) },
        el("option", { value: "", selected: !d.under }, "Nothing"),
        ...others.map((u) => el("option", { value: u.id, selected: d.under === u.id }, u.name))))];
  if (d.under) parts.push(
    el("label.audio-field", { title: "How far it drops while the other track is loud" }, `Drop (${d.amount ?? 9} dB)`,
      el("input", { type: "range", min: 1, max: 24, step: 1, value: d.amount ?? 9, onchange: (e) => set("amount", +e.target.value) })),
    el("label.audio-field", { title: "Lower: quiet sounds on the other track already drop it fully" }, "Sensitivity",
      el("input", { type: "range", min: 0, max: 1, step: 0.05, value: 1 - Math.log10((d.threshold ?? 0.05) / 0.005) / 2,
        onchange: (e) => set("threshold", +(0.005 * 10 ** (2 * (1 - +e.target.value))).toFixed(4)) })),
    el("label.audio-field", { title: "How slowly it comes back up" }, `Release (${Math.round((d.release ?? 0.25) * 1000)} ms)`,
      el("input", { type: "range", min: 0.05, max: 1.5, step: 0.05, value: d.release ?? 0.25, onchange: (e) => set("release", +e.target.value) })));
  return parts;
}

async function saveFirst() {
  await save();
  return !s.dirty && !!s.doc.id;
}

// The Gallery's "Open in Audio editor": a new song holding that sound.
export function openSound(src, name) {
  try { sessionStorage.setItem(IMPORT_KEY, JSON.stringify({ src, name })); } catch { /* storage off */ }
  location.hash = "#audio/import";
}
