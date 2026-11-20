// WAM instruments on notes tracks (plugins/wam, server/forge/wam.py). The instrument runs
// in a sandboxed frame (plugins/wam/host/host.js) with its presets and a keyboard; the
// editor asks it to render notes and keeps the sound, two ways:
//   Record keys: one sample per pitch the track uses, held for its longest note, which the
//     sampler plays (notes stay editable, like the keys LMMS records of its instruments);
//   Render the track: the whole part at once (chords ring together, tails overlap), kept as
//     the track's stem and played in place of its notes.
// Frames live in a box of their own beside the track panel, so the panel's redraws never
// reload the instrument.
import { el, get } from "../api.js";
import * as D from "./doc.js";

let list = null;
const frames = new Map();   // iframe contentWindow -> frame record
let current = null;         // {track, plugin, iframe, ready, label, jobs}
let jobCount = 0;

export async function plugins() {
  list ||= await get("/api/plugins/wam");
  return list;
}

// What a track's recorded keys were made from, to tell when they are out of date.
const madeFrom = (t) => JSON.stringify([t.wam?.plugin, t.wam?.state || null]);

addEventListener("message", (e) => {
  const f = frames.get(e.source);
  if (!f) return;
  const m = e.data || {};
  const t = f.ctx.track();
  if (m.wam === "hello" && t?.wam) e.source.postMessage({ wam: "state", state: t.wam.state || null }, "*");
  else if (m.wam === "ready") {
    f.ready = true;
    f.params = Array.isArray(m.params) ? m.params : [];
    f.ctx.status("");
    f.full?.refresh?.();   // the track panel can now list the instrument's settings as lanes
  }
  else if (m.wam === "size" && m.height > 0) f.iframe.style.height = `${Math.min(460, Math.max(120, m.height + 2))}px`;
  else if (m.wam === "state" && t?.wam && m.state && typeof m.state === "object") {
    if (JSON.stringify(m.state) !== JSON.stringify(t.wam.state)) {
      const name = list?.find((x) => x.id === t.wam.plugin)?.name || t.wam.plugin;
      f.ctx.change(() => { t.wam.state = m.state; t.wam.label = (m.label ? `${name} ${m.label}` : name).slice(0, 200); }, false);
      section(f.box, f.full.track(), f.full);   // shows "Use ... on the track" (the frame is kept)
    }
  } else if (m.wam === "progress" && f.jobs.has(m.job)) {
    f.ctx.status(String(m.text || "").slice(0, 200));
  } else if (m.wam === "rendered") {
    const job = f.jobs.get(m.job);
    if (job && Array.isArray(m.channels)) { f.jobs.delete(m.job); job.resolve(m); }
  } else if (m.wam === "error") {
    const job = f.jobs.get(m.job);
    if (job) { f.jobs.delete(m.job); job.reject(new Error(m.message)); }
    else f.ctx.status(`The instrument stopped: ${m.message}`, true);
  }
});

function render(f, events, seconds) {
  const job = ++jobCount;
  return new Promise((resolve, reject) => {
    f.jobs.set(job, { resolve, reject });
    f.iframe.contentWindow.postMessage({ wam: "render", job, events, seconds }, "*");
  });
}

// ---- sound to WAV, uploaded -----------------------------------------------------------

function wav(channels, rate, from = 0, to = channels[0].length) {
  const n = Math.max(1, to - from), ch = channels.length;
  const buf = new ArrayBuffer(44 + n * ch * 2), v = new DataView(buf);
  const text = (at, s) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); v.setUint32(4, 36 + n * ch * 2, true); text(8, "WAVE");
  text(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, ch, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * ch * 2, true); v.setUint16(32, ch * 2, true); v.setUint16(34, 16, true);
  text(36, "data"); v.setUint32(40, n * ch * 2, true);
  let at = 44;
  for (let i = from; i < from + n; i++) {
    for (let c = 0; c < ch; c++) {
      const x = Math.max(-1, Math.min(1, channels[c][i] || 0));
      v.setInt16(at, x < 0 ? x * 0x8000 : x * 0x7fff, true);
      at += 2;
    }
  }
  return new Blob([buf], { type: "audio/wav" });
}

async function upload(blob) {
  const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: blob });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `upload failed (${r.status})`);
  return `upload:${(await r.json()).id}`;
}

// The last sample louder than about -70 dB, so recorded tails end where the sound does.
function soundEnd(channels, from, to) {
  for (let i = to - 1; i > from; i--) {
    if (channels.some((c) => Math.abs(c[i]) > 3e-4)) return Math.min(to, i + 256);
  }
  return from + 1;
}

// ---- recording keys and rendering the track -------------------------------------------

const velocity = (v) => Math.max(1, Math.min(127, Math.round((v ?? 0.8) * 100)));

// The pitches to record: every pitch the notes use, with no gap wider than a minor third
// (chords and arpeggios play pitches the notes do not name; the nearest key is retuned).
function pitchesFor(t) {
  const used = [...new Set((t.notes || []).map((n) => n.p))].sort((a, b) => a - b);
  if (!used.length) return Array.from({ length: 17 }, (_, i) => 36 + i * 3);   // C2 to C6
  const top = used.at(-1) + (t.chord || t.arp ? 12 * Math.min(2, (t.chord?.range || t.arp?.range || 1)) : 0);
  const out = new Set(used);
  const sorted = [...new Set([...used, top])].sort((a, b) => a - b);
  for (let i = 1; i < sorted.length; i++) for (let p = sorted[i - 1] + 3; p < sorted[i]; p += 3) out.add(p);
  out.add(top);
  return [...out].filter((p) => p >= 0 && p <= 127).sort((a, b) => a - b);
}

async function recordKeys(f, t, doc) {
  const pitches = pitchesFor(t);
  const longest = Math.max(0.5, ...(t.notes || []).map((n) => D.sec(n.d, doc.bpm)));
  const hold = Math.min(6, Math.round(longest * 100) / 100), tail = 2.5, slot = hold + tail;
  const events = pitches.flatMap((p, i) => [{ t: i * slot, p, v: 100, on: true }, { t: i * slot + hold, p, on: false }]);
  f.ctx.status(`Recording ${pitches.length} keys, each held ${hold} s...`);
  const out = await render(f, events, pitches.length * slot);
  const keys = {};
  for (const [i, p] of pitches.entries()) {
    f.ctx.status(`Saving key ${i + 1} of ${pitches.length}...`);
    const from = Math.round(i * slot * out.rate), to = Math.round((i + 1) * slot * out.rate);
    const end = Math.max(from + Math.round(hold * out.rate), soundEnd(out.channels, from, to));
    keys[p] = await upload(wav(out.channels, out.rate, from, end));
  }
  t = f.ctx.doc().tracks.find((x) => x.id === t.id) || t;
  f.ctx.change(() => {
    t.sampler = { keys, baked: true, hold, rel: 0.12, oneshot: false, amp: 1 };
    t.wam.keysFrom = madeFrom(t);
    t.wam.keysLabel = t.wam.label;
  });
  const t2 = f.ctx.track();
  f.ctx.status(t2?.stem?.on && t2.stem.from === "wam"
    ? `Recorded ${pitches.length} keys from ${t.wam.label || "the instrument"}, but the track still plays its render: render the track again, or untick the render in the stem section to hear the keys.`
    : `Recorded ${pitches.length} keys from ${t.wam.label || "the instrument"}.`, !!(t2?.stem?.on && t2.stem.from === "wam"));
}

// The instrument's setting lanes ("wam:<id>") as timed setting changes for the render: each
// point, and ramps between points as steps of 0.1 s (a held point jumps at the next).
function settingEvents(t, doc) {
  const out = [];
  for (const [key, lane] of Object.entries(t.automation || {})) {
    if (!key.startsWith("wam:")) continue;
    const id = key.slice(4), pts = lane.points || [];
    pts.forEach((a, i) => {
      out.push({ t: D.sec(a.t, doc.bpm), param: id, value: a.v });
      const b = pts[i + 1];
      if (!b || a.c === "step") return;
      const t0 = D.sec(a.t, doc.bpm), t1 = D.sec(b.t, doc.bpm);
      for (let x = t0 + 0.1; x < t1 - 0.05; x += 0.1) out.push({ t: x, param: id, value: a.v + ((b.v - a.v) * (x - t0)) / (t1 - t0) });
    });
  }
  return out;
}

async function renderTrack(f, t, doc) {
  if (!t.notes?.length) throw new Error("this track has no notes to render");
  const events = t.notes.flatMap((n) => [
    { t: D.sec(n.t, doc.bpm), p: n.p, v: velocity(n.v), on: true },
    { t: D.sec(n.t + n.d, doc.bpm), p: n.p, on: false }]);
  events.push(...settingEvents(t, doc));
  const seconds = Math.max(...events.map((e) => e.t)) + 4;
  if (seconds > 900) throw new Error("the track is longer than 15 minutes");
  f.ctx.status(`Rendering ${t.notes.length} notes (${Math.round(seconds)} s)...`);
  const out = await render(f, events, seconds);
  // Chords can peak over full scale, which 16-bit WAV would clip: save it quieter and let
  // the stem's gain (the player divides by it) bring it back up.
  let peak = 0;
  for (const c of out.channels) for (let i = 0; i < c.length; i++) peak = Math.max(peak, Math.abs(c[i]));
  const k = peak > 0.89 ? 0.89 / peak : 1;
  if (k < 1) for (const c of out.channels) for (let i = 0; i < c.length; i++) c[i] *= k;
  const src = await upload(wav(out.channels, out.rate, 0, soundEnd(out.channels, 0, out.channels[0].length)));
  t = f.ctx.doc().tracks.find((x) => x.id === t.id) || t;
  f.ctx.change(() => {
    t.stem = { src, on: true, gain: t.gain * k, from: "wam" }; t.stem.basis = D.wamRenderOf(t);
    t.wam.renderFrom = madeFrom(t); t.wam.renderLabel = t.wam.label;
  });
  f.ctx.status("Rendered: the track now plays the render (untick it in the stem section to hear the keys).");
}

// The instrument's settings automation can move (WAM 2), once its frame has loaded for this
// track: [{id, label, min, max, def, type, units}], else [].
export function paramInfo(t) {
  return current && t && current.track === t.id && current.ready ? (current.params || []).map((q) => ({ ...q, plugin: current.name })) : [];
}

// ---- the track panel's section ----------------------------------------------------------

function dropFrame(box) {
  if (!current) return;
  frames.delete(current.iframe.contentWindow);
  current.jobs.forEach((j) => j.reject(new Error("the instrument was closed")));
  current.iframe.remove();
  current = null;
  box.holder?.replaceChildren();
}

function frameFor(box, t, p, ctx) {
  if (current && current.track === t.id && current.plugin === p.id) return current;
  dropFrame(box);
  const iframe = el("iframe.audio-wam-frame", { sandbox: "allow-scripts", allow: "autoplay",
    title: `${p.name}: presets and a keyboard`, src: p.frame });
  current = { track: t.id, plugin: p.id, name: p.name, iframe, ready: false, jobs: new Map(), ctx: null, box, full: ctx };
  box.holder.replaceChildren(iframe);
  frames.set(iframe.contentWindow, current);
  current.ctx = { track: ctx.track, doc: ctx.doc, change: ctx.change,
    status: (text, bad) => { box.status.textContent = text; box.status.classList.toggle("bad", !!bad); } };
  return current;
}

// Draws the section into `box`, a container kept beside the panel (its frame survives the
// panel's redraws). ctx: {track() (the selected track), doc(), change(fn, redraw)}.
export function section(box, t, ctx) {
  if (!box.top) {
    box.top = el("div.audio-wam");
    box.holder = el("div.audio-wam");
    box.status = el("p.audio-hint");
    box.bottom = el("div.audio-wam");
    box.replaceChildren(box.top, box.holder, box.status, box.bottom);
  }
  if (!t || t.kind !== "notes") { box.hidden = true; dropFrame(box); return; }
  box.hidden = false;
  if (!list) {
    box.top.replaceChildren(el("h4", {}, "WAM instrument"), el("p.audio-hint", {}, "Loading the instruments..."));
    plugins().then(() => section(box, ctx.track(), ctx)).catch((e) => box.top.replaceChildren(el("p.audio-hint.bad", {}, String(e.message || e))));
    return;
  }
  const installed = list.filter((p) => p.installed);
  const p = list.find((x) => x.id === t.wam?.plugin);
  const top = [el("h4", {}, "WAM instrument"),
    installed.length ? el("label.audio-field", { title: "A web synth plays this track: pick a preset, try it on the keys, then record it" }, "Instrument",
      el("select", { onchange: (e) => ctx.change(() => {
        if (e.target.value) t.wam = { plugin: e.target.value, state: null, label: "" };
        else delete t.wam;
      }) }, el("option", { value: "" }, "None (sampler or synth)"),
      installed.map((x) => el("option", { value: x.id, selected: x.id === t.wam?.plugin }, x.name))))
      : el("p.audio-hint", {}, "No WAM instruments are installed: run plugins/wam/install.py."),
    p ? el("p.audio-hint", {}, `${p.about} By ${p.author}, ${p.licence}.`) : null,
    t.wam && !p?.installed ? el("p.audio-hint.bad", {}, `${t.wam.plugin} is not installed here: run plugins/wam/install.py ${t.wam.plugin}.`) : null];
  box.top.replaceChildren(...top.filter(Boolean));   // replaceChildren would write null as text
  if (!p?.installed) { dropFrame(box); box.bottom.replaceChildren(); box.status.textContent = ""; return; }
  const f = frameFor(box, t, p, ctx);
  const run = (fn) => async () => {
    if (!f.ready) { f.ctx.status("The instrument is still loading."); return; }
    try { await fn(f, ctx.track(), ctx.doc()); } catch (e) { f.ctx.status(`Not done: ${e.message || e}`, true); }
  };
  // What the track plays now, and whether the sound picked in the frame differs from it
  const rendered = t.stem?.from === "wam" && t.stem.on;
  const playsFrom = rendered ? t.wam.renderFrom : t.sampler?.baked ? t.wam.keysFrom : null;
  const playsLabel = rendered ? t.wam.renderLabel : t.wam.keysLabel;
  const changed = playsFrom ? playsFrom !== madeFrom(t) : true;
  const picked = t.wam.label || p.name;
  const use = async (f2, t2, doc) => { if (rendered) await renderTrack(f2, t2, doc); else await recordKeys(f2, t2, doc); };
  box.bottom.replaceChildren(...[
    el("p.audio-hint", {}, rendered && !playsFrom ? "The track plays an earlier render of this instrument (its stem); pick a sound above, then use it."
      : playsFrom ? `The track plays: ${playsLabel || "an earlier sound of this instrument"} (${rendered ? "rendered" : "recorded keys"}).`
      : "The track does not play this instrument yet: pick a sound above, then use it."),
    changed ? el("button.small.primary", { type: "button", onclick: run(use),
      title: rendered ? "Render the track again with the sound picked above" : "Record the keys again with the sound picked above" },
      `Use ${picked.length > 40 ? "this sound" : picked} on the track`) : null,
    el("div.audio-head-row", {},
      el("button.small", { type: "button", onclick: run(recordKeys),
        title: "One sample per pitch the notes use, held for the longest note; the notes stay editable" }, "Record keys"),
      el("button.small", { type: "button", onclick: run(renderTrack),
        title: "The whole part rendered at once (chords and tails exact), played in place of the notes" }, "Render the track"))].filter(Boolean));
}
