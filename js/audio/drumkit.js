// The drum machine's own kit: each sound synthesised offline (Web Audio) and uploaded once as
// a WAV, so a drum track's sampler plays ordinary sounds that render, save and go to LMMS like
// any other. Uploads are named by their bytes, so making the kit again gives the same ids.
import { wav } from "./engine.js";

const RATE = 44100;
const VERSION = 2;          // bump when a sound's recipe changes
const MEMO = "forge-drumkit-v" + VERSION;

function noise(ctx, seconds) {
  const b = ctx.createBuffer(1, Math.ceil(seconds * RATE), RATE), d = b.getChannelData(0);
  let x = 12345;
  for (let i = 0; i < d.length; i++) { x = (x * 1103515245 + 12345) & 0x7fffffff; d[i] = x / 0x3fffffff - 1; }
  const src = ctx.createBufferSource();
  src.buffer = b;
  return src;
}

function decay(ctx, peak, seconds, at = 0) {
  const g = ctx.createGain();
  g.gain.setValueAtTime(peak, at);
  g.gain.exponentialRampToValueAtTime(0.001, at + seconds);
  return g;
}

function filter(ctx, type, freq, q = 0.7) {
  const f = ctx.createBiquadFilter();
  f.type = type; f.frequency.value = freq; f.Q.value = q;
  return f;
}

function tone(ctx, out, type, from, to, sweep, peak, length) {
  const o = ctx.createOscillator();
  o.type = type;
  o.frequency.setValueAtTime(from, 0);
  o.frequency.exponentialRampToValueAtTime(to, sweep);
  o.connect(decay(ctx, peak, length)).connect(out);
  o.start(0); o.stop(length);
}

function hiss(ctx, out, type, freq, q, peak, length, at = 0) {
  const n = noise(ctx, length + at);
  n.connect(filter(ctx, type, freq, q)).connect(decay(ctx, peak, length, at)).connect(out);
  n.start(at); n.stop(at + length);
}

const RECIPES = {
  kick: [0.5, (c, o) => { tone(c, o, "sine", 160, 42, 0.12, 1, 0.5); hiss(c, o, "lowpass", 3000, 0.7, 0.25, 0.01); }],
  snare: [0.3, (c, o) => { tone(c, o, "triangle", 220, 170, 0.05, 0.6, 0.12); hiss(c, o, "bandpass", 2400, 0.6, 0.7, 0.22); }],
  clap: [0.35, (c, o) => { for (const at of [0, 0.011, 0.022]) hiss(c, o, "bandpass", 1300, 1.2, 0.6, 0.03, at); hiss(c, o, "bandpass", 1300, 0.9, 0.6, 0.25, 0.03); }],
  hat: [0.08, (c, o) => hiss(c, o, "highpass", 7500, 0.7, 0.45, 0.06)],
  openhat: [0.45, (c, o) => hiss(c, o, "highpass", 7000, 0.7, 0.4, 0.4)],
  tomlow: [0.45, (c, o) => tone(c, o, "sine", 130, 85, 0.3, 0.9, 0.42)],
  tomhigh: [0.35, (c, o) => tone(c, o, "sine", 210, 140, 0.25, 0.85, 0.32)],
  ride: [0.9, (c, o) => {
    const bus = filter(c, "highpass", 5000);
    bus.connect(decay(c, 0.18, 0.85)).connect(o);
    for (const f of [540, 800, 1240, 1650, 2210, 3370]) { const x = c.createOscillator(); x.type = "square"; x.frequency.value = f * 2.1; x.connect(bus); x.start(0); x.stop(0.85); }
    hiss(c, o, "highpass", 9000, 0.7, 0.12, 0.6);
  }],
};

export const SOUNDS = Object.keys(RECIPES);

async function make(name) {
  const [length, recipe] = RECIPES[name];
  const ctx = new OfflineAudioContext(1, Math.ceil((length + 0.05) * RATE), RATE);
  const out = ctx.createGain();
  out.gain.value = 0.7;   // kick and snare together stay under full scale
  out.connect(ctx.destination);
  recipe(ctx, out);
  return wav(await ctx.startRendering());
}

function memo() {
  try { return JSON.parse(localStorage.getItem(MEMO) || "{}"); } catch { return {}; }
}

// The upload id of each kit sound named, making and uploading any not made yet: {name: src}.
export async function sounds(names) {
  const known = memo(), out = {};
  for (const name of names) {
    if (!RECIPES[name]) continue;
    if (!known[name]) {
      const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: await make(name) });
      if (!r.ok) throw new Error(`could not keep the ${name} sound (${r.status})`);
      known[name] = `upload:${(await r.json()).id}`;
      try { localStorage.setItem(MEMO, JSON.stringify(known)); } catch { /* storage off: made again next time */ }
    }
    out[name] = known[name];
  }
  return out;
}
