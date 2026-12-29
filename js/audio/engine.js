// The Audio editor's sound: Web Audio playback of a song (audio clips and synth notes),
// looping, and the same schedule rendered offline to a WAV mix. Sounds are fetched and
// decoded once per page and kept with their peaks for drawing waveforms.
import * as D from "./doc.js";
import * as FX from "./effects.js";
import { expand } from "./chords.js";
import { stretch } from "./stretch.js";
import * as Loud from "./loudness.js";

const AHEAD = 0.4;   // seconds: the next loop pass is scheduled this early
const SLICE = 4, LEAD = 1;   // seconds: notes are made a slice at a time, this long before it starts

export class Engine {
  constructor() {
    this.ctx = null;
    this.sounds = new Map();   // src -> Promise<{buffer, peaks}>
    this.play = null;          // {nodes, t0, beat0, ...} while playing
  }

  context() {
    if (!this.ctx) this.ctx = new AudioContext();
    return this.ctx;
  }

  // A sound, decoded, with a peak per 256 samples for its waveform.
  load(src) {
    if (!this.sounds.has(src)) {
      const ctx = this.context();
      this.sounds.set(src, fetch(D.url(src), { credentials: "same-origin" })
        .then((r) => { if (!r.ok) throw new Error(`could not fetch ${src} (${r.status})`); return r.arrayBuffer(); })
        .then((b) => ctx.decodeAudioData(b))
        .then((buffer) => ({ buffer, peaks: peaks(buffer) }))
        .catch((e) => { this.sounds.delete(src); throw e; }));
    }
    return this.sounds.get(src);
  }

  ready(src) {   // the loaded sound now, or null (drawing never waits)
    return this.loaded?.get(src) || null;
  }

  async loadAll(doc, onEach) {
    this.loaded = this.loaded || new Map();
    const srcs = new Set(doc.tracks.flatMap((t) => [...(t.clips || []).map((c) => c.src), ...D.samplerSrcs(t), t.stem?.src])
      .filter(Boolean));
    await Promise.all([...srcs].map((src) => this.load(src).then((s) => { this.loaded.set(src, s); onEach?.(); })
      .catch((e) => onEach?.(e))));
  }

  // ---- live playback ----------------------------------------------------------
  start(doc, fromBeat) {
    this.stop();
    const ctx = this.context();
    ctx.resume();
    const end = doc.loop ? doc.loop[1] : D.endBeat(doc);
    const p = { doc, nodes: [], from: fromBeat, t0: ctx.currentTime + 0.05, beat0: fromBeat, end, timer: null, timers: new Set() };
    this.play = p;
    const slices = new Map();   // notes made a few seconds before they sound (schedule)
    const pass = (beatFrom, when) => {
      p.nodes.push(...schedule(ctx, ctx.destination, doc, this.loaded, beatFrom, end, when, slices));
      for (const [k, make] of slices) {
        slices.delete(k);
        const timer = setTimeout(() => {
          p.timers.delete(timer);
          if (this.play !== p) return;
          p.nodes = p.nodes.filter((n) => n.endsAt === undefined || n.endsAt > ctx.currentTime);
          for (const fn of make) p.nodes.push(...fn());
        }, Math.max(0, (when + k * SLICE - ctx.currentTime - LEAD) * 1000));
        p.timers.add(timer);
      }
      const passEnd = when + D.sec(end - beatFrom, doc.bpm);
      if (!doc.loop) { p.stopAt = passEnd; return; }
      p.timer = setTimeout(() => {
        if (this.play !== p) return;
        p.nodes = p.nodes.filter((n) => n.endsAt === undefined || n.endsAt > ctx.currentTime);
        pass(doc.loop[0], passEnd);
        p.passes = (p.passes || []).concat([[passEnd, doc.loop[0]]]);
      }, Math.max(0, (passEnd - ctx.currentTime - AHEAD) * 1000));
    };
    pass(fromBeat, p.t0);
    return p;
  }

  stop() {
    const p = this.play;
    if (!p) return;
    clearTimeout(p.timer);
    p.timers.forEach(clearTimeout);
    for (const n of p.nodes) { try { n.stop ? n.stop() : null; n.disconnect(); } catch { /* already done */ } }
    this.play = null;
  }

  // The beat under the play head, or null when stopped (or past the end).
  position() {
    const p = this.play;
    if (!p) return null;
    const now = this.ctx.currentTime;
    if (p.stopAt && now >= p.stopAt) { this.stop(); return null; }
    let t0 = p.t0, b0 = p.beat0;
    for (const [at, beat] of p.passes || []) if (now >= at) { t0 = at; b0 = beat; }
    return b0 + D.beats(Math.max(0, now - t0), p.doc.bpm);
  }

  preview(synth, pitch) {   // one short note, when a note is placed
    const ctx = this.context();
    ctx.resume();
    voice(ctx, ctx.destination, synth, pitch, 0.7, ctx.currentTime, 0.25, 0.5);
  }

  // ---- the mix --------------------------------------------------------------------
  async render(doc) {
    await this.loadAll(doc);
    const rate = 44100;
    const end = D.endBeat(doc);
    const tail = doc.tracks.some((t) => t.effects?.some((f) => f.on !== false && ["reverbsc", "delay"].includes(f.type))) ? 4 : 1;
    const seconds = D.sec(end, doc.bpm) + tail;   // the last note's tail, and the effects' 
    const off = new OfflineAudioContext(2, Math.ceil(seconds * rate), rate);
    const slices = new Map();
    schedule(off, off.destination, doc, this.loaded, 0, end, 0, slices);
    for (const [k, make] of slices) {   // the mix stops there while the next notes are made
      off.suspend(k * SLICE - LEAD).then(() => { make.forEach((fn) => fn()); return off.resume(); });
    }
    const mix = await off.startRendering();
    // the song's loudness target (doc.master.lufs), measured on the finished mix
    this.loudness = doc.master?.lufs ? Loud.normalise(mix, doc.master.lufs) : { after: Loud.measure(mix) };
    return wav(mix);
  }
}

// Everything audible from beat `from` to `to`, starting at context time `when`.
// Each track is wired the way LMMS wires it: its notes (each with its own volume and
// pan), then the track's volume and pan (both can be automated), then its effects.
// A song made from a recording has thousands of notes, and a note costs time from the moment
// it is made, silent or not. So notes after the first SLICE seconds go into `slices` (slice
// number -> functions that make them, each returning its nodes) for the caller to run LEAD
// seconds before the slice starts.
function schedule(ctx, out, doc, loaded, from, to, when, slices) {
  const nodes = [];
  const master = ctx.createGain();
  master.gain.value = (doc.lmms?.master?.vol ?? 100) / 100;
  master.connect(out);
  nodes.push(master);
  const pitch = doc.lmms?.master?.pitch || 0;
  const taps = new Map(), ducked = [];   // each track's level after its volume; tracks that duck under one
  for (const t of D.audible(doc)) {
    const stem = t.stem?.on && t.stem.src && loaded?.get(t.stem.src);
    if (stem && t.stem.from === "wam") {
      // a WAM render is the instrument alone: the track's effects still apply to it
      // (LMMS stems below already carry LMMS's own effects and master volume)
      const fxIn = ctx.createGain();
      nodes.push(fxIn, ...FX.buildChain(ctx, fxIn, master, t.effects, t.effectsOn !== false, fxLanes(t, doc.bpm, from, to, when)));
      nodes.push(...playStem(ctx, fxIn, doc, t, stem, from, to, when));
      continue;
    }
    if (stem) { nodes.push(...playStem(ctx, out, doc, t, stem, from, to, when)); continue; }   // LMMS applied its master volume
    const input = ctx.createGain();
    const vol = ctx.createGain();
    vol.gain.value = 0;
    const lift = ctx.createGain();   // the LMMS mixer channel's volume, when there is one
    lift.gain.value = t.lmms?.fxvol ?? 1;
    input.connect(vol).connect(lift);
    nodes.push(input, vol, lift);
    taps.set(t.id, lift);
    let after = lift;
    if (t.duck?.under) {   // its level drops while the other track plays (wired once every track exists)
      const duck = ctx.createGain();
      lift.connect(duck);
      nodes.push(duck);
      ducked.push([t, duck]);
      after = duck;
    }
    automate(vol.gain, t.automation?.gain?.points, t.gain, doc.bpm, from, to, when);
    const panned = ctx.createGain();
    nodes.push(panned, ...pan(ctx, after, panned, t, doc.bpm, from, to, when));
    nodes.push(...FX.buildChain(ctx, panned, master, t.effects, t.effectsOn !== false, fxLanes(t, doc.bpm, from, to, when)));
    if (t.kind === "audio") {
      for (const c of t.clips) {
        const s = c.src && !c.mute && loaded?.get(c.src);
        if (!s) continue;
        if (c.loop) { nodes.push(...loopClip(ctx, input, doc, c, s.buffer, from, to, when)); continue; }
        const cStart = c.at, cEnd = c.at + D.beats(c.length, doc.bpm);
        const a = Math.max(cStart, from), b = Math.min(cEnd, to);
        if (b <= a) continue;
        const src = ctx.createBufferSource();
        src.buffer = s.buffer;
        src.connect(input);
        const at = when + D.sec(a - from, doc.bpm);
        src.start(at, c.offset + D.sec(a - cStart, doc.bpm), D.sec(b - a, doc.bpm));
        src.endsAt = at + D.sec(b - a, doc.bpm);
        nodes.push(src);
      }
    } else {
      const notes = expand(t, doc.bpm);
      const next = retriggers(t, notes);
      for (const n of notes) {
        if (n.t < from || n.t >= to) continue;
        let d = Math.min(n.d, to - n.t);
        const cut = next.get(n);
        const cutAt = cut === undefined ? undefined : when + D.sec(cut - from, doc.bpm);
        if (cut !== undefined && !n.full) d = Math.min(d, cut - n.t);
        const at = when + D.sec(n.t - from, doc.bpm), dur = D.sec(d, doc.bpm);
        const p = n.p + pitch;
        const make = () => {
          const made = [];
          const noteOut = notePan(ctx, input, n.pan, made);
          if (t.sampler && !t.sampler.off) {
            // a sampler plays its sample or nothing: never the synth in place of a sample
            // still loading or not found (that was a loud buzz where a voice should be)
            const smp = sampled(loaded, t.sampler, p);
            if (smp) made.push(...sampleVoice(ctx, noteOut, t, smp, n.v ?? 0.8, at, dur, !!n.full, cutAt));
          } else made.push(...voice(ctx, noteOut, t.synth, p, n.v ?? 0.8, at, dur));
          for (const x of made) x.endsAt ??= at + dur + 10;   // so playback can let go of them
          return made;
        };
        const k = Math.floor((at - when) / SLICE);
        if (k < 1) nodes.push(...make());
        else slices.set(k, [...(slices.get(k) || []), make]);
      }
    }
  }
  for (const [t, duck] of ducked) {
    const tap = taps.get(t.duck.under);
    if (tap) nodes.push(...sidechain(ctx, tap, duck.gain, t.duck));
  }
  return nodes;
}

// A loop clip: its part of the sound (fitted to the tempo when it has `fit`) played over and
// over for its span, each pass with a 3 ms fade at both ends so the joins do not click.
const stretched = new WeakMap();   // buffer -> Map(rate -> the buffer stretched to that rate, pitch kept)
const SEAM = 0.003;

function loopClip(ctx, out, doc, c, buffer, from, to, when) {
  const rate = D.clipRate(c, doc.bpm), keep = c.pitch !== "follow" && Math.abs(rate - 1) > 0.002;
  let buf = buffer;
  if (keep) {
    if (!stretched.has(buffer)) stretched.set(buffer, new Map());
    const byRate = stretched.get(buffer), k = rate.toFixed(4);
    if (!byRate.has(k)) byRate.set(k, stretch(buffer, rate));
    buf = byRate.get(k);
  }
  const pass = c.loop / rate;                        // seconds of song per pass
  const start = keep ? c.offset / rate : c.offset;   // where the part starts in buf
  const speed = keep ? 1 : rate;
  const made = [];
  const end = Math.min(c.at + c.span, to);
  for (let k = 0; ; k++) {
    const p0 = c.at + D.beats(k * pass, doc.bpm);
    if (p0 >= end - 1e-6) break;
    const p1 = Math.min(c.at + D.beats((k + 1) * pass, doc.bpm), end);
    const a = Math.max(p0, from);
    if (p1 <= a) continue;
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.playbackRate.value = speed;
    const g = ctx.createGain();
    const t0 = when + D.sec(a - from, doc.bpm), t1 = when + D.sec(p1 - from, doc.bpm);
    g.gain.setValueAtTime(a > p0 ? 1 : 0, t0);
    if (a === p0) g.gain.linearRampToValueAtTime(1, t0 + SEAM);
    g.gain.setValueAtTime(1, Math.max(t0, t1 - SEAM));
    g.gain.linearRampToValueAtTime(0, t1);
    src.connect(g).connect(out);
    src.start(t0, start + D.sec(a - p0, doc.bpm) * speed);
    src.stop(t1 + 0.01);
    src.endsAt = t1;
    made.push(src, g);
  }
  return made;
}

// Instruments that run as one stream in LMMS (ZynAddSubFX) let go of a key when it is
// struck again: note -> beat where the same key next starts.
const ONE_STREAM = ["zynaddsubfx"];

function retriggers(t, notes) {
  const out = new Map();
  if (!t.sampler?.baked || !ONE_STREAM.includes(t.lmms?.instrument)) return out;
  const last = new Map();
  for (const n of [...notes].sort((a, b) => a.t - b.t)) {
    const prev = last.get(n.p);
    if (prev && n.t > prev.t) out.set(prev, n.t);
    last.set(n.p, n);
  }
  return out;
}

// LMMS's panning: the far side is turned down, the near side kept (no equal-power law).
const PAN_LEFT = new Float32Array([1, 1, 0]), PAN_RIGHT = new Float32Array([0, 1, 1]);

// A mono sound reaches a splitter on its left channel only (discrete up-mix): this node
// up-mixes it to both sides first, as LMMS plays mono samples.
export function stereo(ctx) {
  return new GainNode(ctx, { channelCount: 2, channelCountMode: "explicit", channelInterpretation: "speakers" });
}

function pan(ctx, from, to, t, bpm, b0, b1, when) {
  const split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
  const l = ctx.createGain(), r = ctx.createGain();
  const up = stereo(ctx);
  from.connect(up).connect(split);
  split.connect(l, 0).connect(merge, 0, 0);
  split.connect(r, 1).connect(merge, 0, 1);
  merge.connect(to);
  const pts = t.automation?.pan?.points;
  if (!pts?.length) {
    const v = t.pan || 0;
    l.gain.value = v > 0 ? 1 - v : 1;
    r.gain.value = v < 0 ? 1 + v : 1;
    return [up, split, merge, l, r];
  }
  l.gain.value = 0;
  r.gain.value = 0;
  const value = ctx.createConstantSource();
  const sl = ctx.createWaveShaper(), sr = ctx.createWaveShaper();
  sl.curve = PAN_LEFT;
  sr.curve = PAN_RIGHT;
  value.offset.value = 0;
  value.connect(sl).connect(l.gain);
  value.connect(sr).connect(r.gain);
  automate(value.offset, pts, t.pan || 0, bpm, b0, b1, when);
  value.start(when);
  return [up, split, merge, l, r, value, sl, sr];
}

function notePan(ctx, out, p, nodes) {
  if (!p) return out;
  const up = stereo(ctx), split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
  const l = ctx.createGain(), r = ctx.createGain();
  l.gain.value = p > 0 ? 1 - p : 1;
  r.gain.value = p < 0 ? 1 + p : 1;
  up.connect(split);
  split.connect(l, 0).connect(merge, 0, 0);
  split.connect(r, 1).connect(merge, 0, 1);
  merge.connect(out);
  nodes.push(up, split, merge, l, r);
  return up;
}

// Automation of effect settings: lanes keyed "fx:<effect id>:<setting>" (or "wet") move
// the controls the effect hands out (js/audio/effects.js buildChain), each through its own
// mapping (dB to gain, a share of the mix...). Before a lane's first point the setting holds.
function fxLanes(t, bpm, from, to, when) {
  const lanes = t.automation || {};
  if (!Object.keys(lanes).some((k) => k.startsWith("fx:"))) return null;
  return (fx, controls) => {
    for (const [key, list] of Object.entries(controls)) {
      const pts = lanes[`fx:${fx.id}:${key}`]?.points;
      if (!pts?.length) continue;
      const base = key === "wet" ? Math.max(-1, Math.min(1, fx.wet ?? 1)) : { ...FX.defaults(fx.type), ...(fx.params || {}) }[key];
      for (const [param, map] of list) {
        automate(param, pts.map((pt) => ({ ...pt, v: map(pt.v) })), map(base), bpm, from, to, when);
      }
    }
  };
}

// Ducking: the trigger's level (rectified, smoothed to an envelope) pulls `param` down by up
// to `amount` dB, fully once the envelope reaches `threshold`. Plain nodes, so playback and the
// render duck the same way. `release` (s) sets how slowly the level comes back.
const DUCK_CURVE = 1024;

export function sidechain(ctx, tap, param, { amount = 9, threshold = 0.05, release = 0.25 }) {
  const rect = ctx.createWaveShaper();   // |x|
  rect.curve = Float32Array.from({ length: DUCK_CURVE }, (_, i) => Math.abs((i / (DUCK_CURVE - 1)) * 2 - 1));
  const smooth = ctx.createBiquadFilter();
  smooth.type = "lowpass";
  smooth.frequency.value = 1 / (2 * Math.PI * Math.max(0.03, release));
  smooth.Q.value = 0.5;
  const depth = 1 - 10 ** (-Math.abs(amount) / 20);
  const shape = ctx.createWaveShaper();   // envelope -> gain change (0 .. -depth), added to the gain's 1
  shape.curve = Float32Array.from({ length: DUCK_CURVE }, (_, i) => {
    const x = (i / (DUCK_CURVE - 1)) * 2 - 1;
    return -depth * Math.min(1, Math.max(0, x) / Math.max(0.005, threshold));
  });
  tap.connect(rect).connect(smooth).connect(shape).connect(param);
  return [rect, smooth, shape];
}

// An automation lane on an AudioParam: the value at `from`, then each point after it, held
// (step) or ramped (linear, smooth) from the point before. Before the first point the
// knob's own value holds, as in LMMS.
function automate(param, points, base, bpm, from, to, when) {
  if (!points?.length) { param.setValueAtTime(base, when); return; }
  param.setValueAtTime(valueAt(points, base, from), when);
  for (let i = 0; i < points.length; i++) {
    const pt = points[i];
    if (pt.t <= from) continue;
    if (pt.t > to) break;
    const at = when + D.sec(pt.t - from, bpm), prev = points[i - 1];
    if (!prev || prev.c === "step") param.setValueAtTime(pt.v, at);
    else param.linearRampToValueAtTime(pt.v, at);
  }
}

export function valueAt(points, base, beat) {
  if (!points?.length || beat < points[0].t) return base;
  for (let i = points.length - 1; i >= 0; i--) {
    const a = points[i];
    if (beat < a.t) continue;
    const b = points[i + 1];
    if (!b || a.c === "step") return a.v;
    return a.v + ((b.v - a.v) * (beat - a.t)) / (b.t - a.t);
  }
  return base;
}

// LMMS's own render of the track, played in place of its notes (volume follows the knob).
function playStem(ctx, out, doc, t, stem, from, to, when) {
  const g = ctx.createGain();
  g.gain.value = t.gain / (t.stem.gain || t.gain || 1);
  g.connect(out);
  const length = D.beats(stem.buffer.duration, doc.bpm);
  const b = Math.min(length, to);
  if (b <= from) return [g];
  const src = ctx.createBufferSource();
  src.buffer = stem.buffer;
  src.connect(g);
  src.start(when, D.sec(from, doc.bpm), D.sec(b - from, doc.bpm));
  src.endsAt = when + D.sec(b - from, doc.bpm);
  return [g, src];
}

// The sample a sampler plays for a pitch: that key's own sample, else the nearest key's
// (or the single sample) pitched by the distance; null while it is still loading.
function sampled(loaded, sm, pitch) {
  let src = null, base = sm.base ?? 69;
  const keys = Object.keys(sm.keys || {}).map(Number);
  if (keys.length) {
    base = keys.reduce((a, b) => (Math.abs(b - pitch) < Math.abs(a - pitch) ? b : a));
    src = sm.keys[base];
  } else src = sm.src;
  const s = src && loaded?.get(src);
  return s ? { buffer: s.buffer, rate: 2 ** ((pitch - base + (keys.length ? 0 : (sm.detune || 0) / 100)) / 12) } : null;
}

function reversed(buffer) {
  if (!buffer._rev) {
    const r = new AudioBuffer({ length: buffer.length, numberOfChannels: buffer.numberOfChannels, sampleRate: buffer.sampleRate });
    for (let c = 0; c < buffer.numberOfChannels; c++) r.getChannelData(c).set(buffer.getChannelData(c).slice().reverse());
    buffer._rev = r;
  }
  return buffer._rev;
}

// A sampled note, as LMMS's sample player plays it: from the start point to the end point
// (reversed, looped), held for the note and cut when it ends (a beat step plays the whole
// sample), shaped by the volume envelope and filter when the track has them. Samples LMMS
// made of its own instruments (baked) already carry their envelope.
function sampleVoice(ctx, out, t, smp, vel, at, dur, full, cutAt) {
  const sm = t.sampler;
  const buffer = sm.reverse ? reversed(smp.buffer) : smp.buffer;
  const len = buffer.duration;
  let a = (sm.start ?? 0) * len, b = (sm.end ?? 1) * len;
  if (sm.reverse) [a, b] = [len - b, len - a];
  b = Math.max(a + 0.001, b);
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  src.playbackRate.value = smp.rate;
  if (sm.loop && !sm.oneshot && !full) {
    src.loop = true;
    src.loopStart = sm.reverse ? a : Math.max(a, (sm.lstart ?? 0) * len);
    src.loopEnd = b;
  }
  const natural = (b - a) / smp.rate;
  const env = ctx.createGain();
  const peak = vel * (sm.amp ?? 1);
  const e = sm.env && !sm.baked ? envelope(sm.env) : null;
  let stop;
  if (full && !sm.baked && sm.step) dur = sm.step;   // LMMS plays a beat step for its envelope's length
  if (sm.oneshot || (full && !(!sm.baked && sm.step))) {
    stop = at + natural;
    env.gain.setValueAtTime(peak, at);
    if (cutAt !== undefined && cutAt < stop) {   // the key struck again: let go
      env.gain.setValueAtTime(peak, cutAt);
      env.gain.linearRampToValueAtTime(0, cutAt + 0.03);
      stop = cutAt + 0.03;
    }
  } else {
    const held = Math.max(0.005, src.loop ? dur : Math.min(dur, natural));
    const rel = e ? e.rel : sm.baked ? Math.max(0.03, sm.rel ?? 0.03) : 0.005;
    stop = at + held + rel;
    if (e) shape(env.gain, e, peak, at, held);
    else {
      env.gain.setValueAtTime(peak, at);
      env.gain.setValueAtTime(peak, at + held);
      env.gain.linearRampToValueAtTime(0, stop);
    }
  }
  let head = src;
  const made = [src, env];
  if (sm.filter && !sm.baked) {
    const f = FX.filterNodes(ctx, sm.filter.type, sm.filter.cut, sm.filter.res);
    src.connect(f.input);
    head = f.output;
    made.push(...f.nodes);
  }
  head.connect(env).connect(out);
  src.start(at, a, src.loop ? undefined : b - a);
  src.stop(stop + 0.02);
  src.endsAt = stop;
  return made;
}

// LMMS's volume envelope (stable-1.2): each stage is 5 s x knob squared; decay runs to the
// sustain level; the level is amount x envelope + (1 - amount).
function envelope(env) {
  const sq = (v) => 5 * v * v;
  const amt = env.amt ?? 0, sus = env.sus ?? 0.5;
  return { pdel: sq(env.pdel || 0), att: sq(env.att || 0), hold: sq(env.hold ?? 0.5),
    dec: 5 * ((env.dec ?? 0.5) * (1 - sus)) ** 2, sus, rel: Math.max(0.002, sq(env.rel ?? 0.1)), amt,
    add: amt >= 0 ? 1 - amt : 1 };
}

function shape(param, e, peak, at, held) {
  const lv = (x) => peak * (e.amt * x + e.add);
  const p1 = e.pdel, p2 = p1 + e.att, p3 = p2 + e.hold, p4 = p3 + e.dec;
  const stages = [[0, 0], [p1, 0], [p2, 1], [p3, 1], [p4, e.sus]];   // seconds from the note's start, level
  let level = e.sus;
  param.setValueAtTime(lv(0), at);
  for (let i = 1; i < stages.length; i++) {
    const [t0, v0] = stages[i - 1], [t1, v1] = stages[i];
    if (t1 <= held) { param.linearRampToValueAtTime(lv(v1), at + t1); continue; }
    level = v0 + ((v1 - v0) * (held - t0)) / Math.max(1e-6, t1 - t0);   // released mid-stage
    param.linearRampToValueAtTime(lv(level), at + held);
    break;
  }
  param.setValueAtTime(lv(level), at + held);
  param.linearRampToValueAtTime(lv(0), at + held + e.rel);   // release: the envelope back to 0
}

// A synth note: oscillator, low-pass filter, attack and release.
function voice(ctx, out, synth, pitch, vel, at, dur, level = 0.35) {
  const s = { ...D.SYNTH, ...synth };
  const osc = ctx.createOscillator();
  osc.type = s.wave;
  osc.frequency.value = 440 * 2 ** ((pitch - 69) / 12);
  const filter = ctx.createBiquadFilter();
  filter.type = "lowpass";
  filter.frequency.value = s.cutoff;
  const env = ctx.createGain();
  const peak = level * vel;
  env.gain.setValueAtTime(0, at);
  env.gain.linearRampToValueAtTime(peak, at + s.attack);
  env.gain.setValueAtTime(peak, at + Math.max(s.attack, dur));
  env.gain.linearRampToValueAtTime(0, at + Math.max(s.attack, dur) + s.release);
  osc.connect(filter).connect(env).connect(out);
  osc.start(at);
  osc.stop(at + Math.max(s.attack, dur) + s.release + 0.02);
  osc.endsAt = at + dur + s.release;
  return [osc, filter, env];
}

function peaks(buffer, step = 256) {
  const n = Math.ceil(buffer.length / step);
  const out = new Float32Array(n);
  for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
    const d = buffer.getChannelData(ch);
    for (let i = 0; i < n; i++) {
      let m = 0;
      for (let j = i * step, e = Math.min(d.length, j + step); j < e; j++) m = Math.max(m, Math.abs(d[j]));
      out[i] = Math.max(out[i], m);
    }
  }
  out.rate = buffer.sampleRate / step;   // peaks per second
  return out;
}

// 16-bit stereo WAV.
export function wav(buffer) {
  const ch = buffer.numberOfChannels, n = buffer.length, rate = buffer.sampleRate;
  const view = new DataView(new ArrayBuffer(44 + n * ch * 2));
  const str = (o, s) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); view.setUint32(4, 36 + n * ch * 2, true); str(8, "WAVE"); str(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, ch, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * ch * 2, true); view.setUint16(32, ch * 2, true);
  view.setUint16(34, 16, true); str(36, "data"); view.setUint32(40, n * ch * 2, true);
  const data = [...Array(ch)].map((_, c) => buffer.getChannelData(c));
  for (let i = 0, o = 44; i < n; i++) {
    for (let c = 0; c < ch; c++, o += 2) view.setInt16(o, Math.max(-1, Math.min(1, data[c][i])) * 0x7fff, true);
  }
  return new Blob([view], { type: "audio/wav" });
}
