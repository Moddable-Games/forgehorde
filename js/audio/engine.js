// The Audio editor's sound: Web Audio playback of a song (audio clips and synth notes),
// looping, and the same schedule rendered offline to a WAV mix. Sounds are fetched and
// decoded once per page and kept with their peaks for drawing waveforms.
import * as D from "./doc.js";

const AHEAD = 0.4;   // seconds: the next loop pass is scheduled this early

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
    const srcs = new Set(doc.tracks.flatMap((t) => [...(t.clips || []).map((c) => c.src), ...D.samplerSrcs(t)]));
    await Promise.all([...srcs].map((src) => this.load(src).then((s) => { this.loaded.set(src, s); onEach?.(); })
      .catch((e) => onEach?.(e))));
  }

  // ---- live playback ----------------------------------------------------------
  start(doc, fromBeat) {
    this.stop();
    const ctx = this.context();
    ctx.resume();
    const end = doc.loop ? doc.loop[1] : D.endBeat(doc);
    const p = { doc, nodes: [], from: fromBeat, t0: ctx.currentTime + 0.05, beat0: fromBeat, end, timer: null };
    this.play = p;
    const pass = (beatFrom, when) => {
      p.nodes.push(...schedule(ctx, ctx.destination, doc, this.loaded, beatFrom, end, when));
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
    const seconds = D.sec(end, doc.bpm) + 1;   // the last note's tail
    const off = new OfflineAudioContext(2, Math.ceil(seconds * rate), rate);
    schedule(off, off.destination, doc, this.loaded, 0, end, 0);
    return wav(await off.startRendering());
  }
}

// Everything audible from beat `from` to `to`, starting at context time `when`.
function schedule(ctx, out, doc, loaded, from, to, when) {
  const nodes = [];
  for (const t of D.audible(doc)) {
    const gain = ctx.createGain();
    gain.gain.value = t.gain;
    const pan = ctx.createStereoPanner();
    pan.pan.value = t.pan;
    gain.connect(pan).connect(out);
    nodes.push(gain, pan);
    if (t.kind === "audio") {
      for (const c of t.clips) {
        const s = loaded?.get(c.src);
        if (!s) continue;
        const cStart = c.at, cEnd = c.at + D.beats(c.length, doc.bpm);
        const a = Math.max(cStart, from), b = Math.min(cEnd, to);
        if (b <= a) continue;
        const src = ctx.createBufferSource();
        src.buffer = s.buffer;
        src.connect(gain);
        const at = when + D.sec(a - from, doc.bpm);
        src.start(at, c.offset + D.sec(a - cStart, doc.bpm), D.sec(b - a, doc.bpm));
        src.endsAt = at + D.sec(b - a, doc.bpm);
        nodes.push(src);
      }
    } else {
      for (const n of t.notes) {
        if (n.t < from || n.t >= to) continue;
        const d = Math.min(n.d, to - n.t);
        const at = when + D.sec(n.t - from, doc.bpm), dur = D.sec(d, doc.bpm);
        const smp = t.sampler && !t.sampler.off && sampled(loaded, t.sampler, n.p);
        nodes.push(...(smp ? sampleVoice(ctx, gain, t, smp, n.v ?? 0.8, at, dur)
          : voice(ctx, gain, t.synth, n.p, n.v ?? 0.8, at, dur)));
      }
    }
  }
  return nodes;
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
  return s ? { buffer: s.buffer, rate: 2 ** ((pitch - base) / 12) } : null;
}

// A sampled note: the sample from its start, held for the note (or to its end, one-shot,
// as drum hits ring on), then released.
function sampleVoice(ctx, out, t, smp, vel, at, dur) {
  const sm = t.sampler, release = t.synth?.release ?? 0.2;
  const src = ctx.createBufferSource();
  src.buffer = smp.buffer;
  src.playbackRate.value = smp.rate;
  src.loop = !!sm.loop;
  const env = ctx.createGain();
  const peak = vel * (sm.amp ?? 1);
  const natural = smp.buffer.duration / smp.rate;
  const stop = sm.oneshot ? at + natural : at + Math.max(0.01, dur) + release;
  env.gain.setValueAtTime(peak, at);
  if (!sm.oneshot) {
    env.gain.setValueAtTime(peak, at + Math.max(0.01, dur));
    env.gain.linearRampToValueAtTime(0, stop);
  }
  src.connect(env).connect(out);
  src.start(at);
  src.stop(stop + 0.02);
  src.endsAt = stop;
  return [src, env];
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
function wav(buffer) {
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
