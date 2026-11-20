// Track effects for the Audio editor, in Web Audio. The settings use LMMS's own names and
// units, so an effect goes to LMMS and back unchanged (server/forge/lmms_effects.py).
//
// Each effect is one entry in a registry: other modules add theirs with
//   registerEffect(type, { label, params: { key: { min, max, step, label, unit, def } }, build })
// where build(ctx, params) returns { input, output } nodes (a sub-graph). The chain wraps
// every effect in LMMS's wet/dry knob: out = dry * (1 - wet) + effect * wet.
// Type "lmms" is a plugin only LMMS can play: the sound passes through unchanged here.

const REG = new Map();

export function registerEffect(type, def) {
  REG.set(type, def);
}

export function effectDef(type) {
  return REG.get(type) || null;
}

export function effectTypes() {
  return [...REG.entries()].filter(([type]) => type !== "lmms").map(([type, d]) => ({ type, label: d.label }));
}

// The settings of an effect type that automation can move: [[key, {min, max, label, unit}]].
// "wet" (the effect's wet/dry) for every type; the rest are the ones its build hands out live.
export function automatable(type) {
  const def = REG.get(type);
  if (!def) return [];
  return [["wet", { min: -1, max: 1, label: "Wet/dry", unit: "" }],
    ...(def.live || []).map((k) => [k, def.params[k]]).filter(([, q]) => q)];
}

export function defaults(type) {
  const d = REG.get(type);
  return d ? Object.fromEntries(Object.entries(d.params).map(([k, p]) => [k, p.def])) : {};
}

const db = (v) => 10 ** (v / 20);
const p = (min, max, def, label, step = 0, unit = "") => ({ min, max, def, label, step: step || (max - min) / 200, unit });
const ON = p(0, 1, 0, "On", 1);

// A chain of effects between `input` and `output`; returns the nodes made (to stop later).
// live(fx, controls): optional; for each effect built, its automatable controls:
// {setting: [[AudioParam, value -> param value], ...], wet: [...]} (see liveOf).
export function buildChain(ctx, input, output, effects, chainOn = true, live = null) {
  let at = input;
  const made = [];
  for (const fx of chainOn ? effects || [] : []) {
    const def = REG.get(fx.type);
    if (!def || fx.on === false) continue;
    const params = { ...defaults(fx.type), ...(fx.params || {}) };
    const g = def.build(ctx, params);
    const wet = Math.max(-1, Math.min(1, fx.wet ?? 1));
    const mix = ctx.createGain();
    const dry = ctx.createGain(), wetG = ctx.createGain();
    dry.gain.value = 1 - wet;
    wetG.gain.value = wet;
    at.connect(dry).connect(mix);
    at.connect(g.input);
    g.output.connect(wetG).connect(mix);
    made.push(mix, dry, wetG, ...(g.nodes || []));
    if (live) live(fx, { ...(g.live || {}), wet: [[wetG.gain, (v) => v], [dry.gain, (v) => 1 - v]] });
    at = mix;
  }
  at.connect(output);
  return made;
}

// ---- LMMS built-ins ---------------------------------------------------------------------

// ReverbSC, matched to LMMS's: decay times measured from its response to a click, and
// the level per octave band measured by deconvolving its response to noise (colour
// 10 kHz): its feedback loop rings mid frequencies louder than lows and highs.
const REVSC_T60 = [[0.2, 0.28], [0.44, 0.52], [0.6, 0.74], [0.75, 1.26], [0.89, 2.94], [0.95, 6.42]];
const REVSC_BANDS = [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000];
const REVSC_GAIN = [   // dB per band, by size
  [0.2, [-20.3, -16.7, -14.8, -13.6, -13.3, -13.4, -13.9, -15.5, -19.5]],
  [0.44, [-12.4, -8.7, -7.1, -5.9, -5.6, -5.8, -6.5, -8.2, -12.4]],
  [0.6, [-8.2, -4.4, -3.1, -2.2, -1.8, -2.1, -2.9, -5.0, -9.4]],
  [0.75, [-4.0, 0.1, 1.0, 1.5, 1.7, 1.5, 0.3, -2.4, -7.2]],
  [0.89, [1.8, 6.0, 6.5, 6.5, 6.3, 6.1, 3.9, 0.2, -5.2]],
  [0.95, [6.6, 10.5, 10.9, 10.5, 9.9, 9.4, 6.0, 1.4, -4.5]],
];

// The deconvolution's noise floor adds about 3.35 dB at every size: its totals against
// steady white noise through LMMS (-19.5, -12.2, -8.8, -5.8, -2.4, 0.0 dB) say so.
const REVSC_FLOOR = -3.35;

function between(table, x) {   // [row before, row after, fraction] for a value in a sorted table
  let i = 1;
  while (i < table.length - 1 && table[i][0] < x) i++;
  return [table[i - 1], table[i], (x - table[i - 1][0]) / (table[i][0] - table[i - 1][0])];
}

function revsc(size, colour) {
  const s = Math.min(0.99, Math.max(0.05, size));
  const [ta, tb, tf] = between(REVSC_T60, s);
  const t60 = Math.max(0.05, Math.exp(Math.log(ta[1]) + (Math.log(tb[1]) - Math.log(ta[1])) * tf));
  const [ga, gb, gf] = between(REVSC_GAIN, s);
  const lp = (f, fc) => 1 / (1 + (f / fc) ** 2);   // one-pole power response
  const gains = REVSC_BANDS.map((f, k) => ga[1][k] + (gb[1][k] - ga[1][k]) * gf + REVSC_FLOOR
    + 10 * Math.log10(lp(f, Math.max(100, colour)) / lp(f, 10000)));
  return { t60, gains };
}

registerEffect("reverbsc", {
  live: ["input_gain", "output_gain"],
  label: "Reverb",
  params: { input_gain: p(-60, 15, 0, "Input", 0.5, "dB"), size: p(0, 1, 0.89, "Size", 0.01),
    color: p(100, 15000, 10000, "Colour", 50, "Hz"), output_gain: p(-60, 15, 0, "Output", 0.5, "dB") },
  build(ctx, q) {
    const pre = ctx.createGain(), post = ctx.createGain();
    pre.gain.value = db(q.input_gain);
    post.gain.value = db(q.output_gain);
    const conv = ctx.createConvolver();
    conv.normalize = false;
    conv.buffer = impulse(ctx, q.size, q.color);
    pre.connect(conv).connect(post);
    return { input: pre, output: post, nodes: [pre, post, conv],
      live: { input_gain: [[pre.gain, db]], output_gain: [[post.gain, db]] } };
  },
});

// Decorrelated decaying noise per channel, its spectrum shaped to the measured band levels
// (between bands, interpolated on a log-frequency scale). Kept per setting and rate.
const IRS = new Map();

function impulse(ctx, size, colour) {
  const rate = ctx.sampleRate;
  const key = `${size.toFixed(3)}:${Math.round(colour)}:${rate}`;
  if (IRS.has(key)) return IRS.get(key);
  const { t60, gains } = revsc(size, colour);
  let n = 1;
  while (n < Math.min(14, t60 * 1.3) * rate) n <<= 1;
  const buf = ctx.createBuffer(2, n, rate);
  const k = -6.9 / (t60 * rate);   // amplitude reaches -60 dB at t60
  let norm = 0;
  for (let i = 0; i < n; i++) norm += Math.exp(2 * k * i);
  const amp = 1 / Math.sqrt(norm);   // flat |H|^2 = 1 before shaping
  const logB = REVSC_BANDS.map(Math.log2);
  const shape = new Float64Array(n / 2 + 1);
  for (let j = 0; j <= n / 2; j++) {
    const lf = Math.log2(Math.max(1, (j * rate) / n));
    let g;
    if (lf <= logB[0]) g = gains[0];
    else if (lf >= logB[logB.length - 1]) g = gains[gains.length - 1];
    else {
      let b = 1;
      while (logB[b] < lf) b++;
      g = gains[b - 1] + ((gains[b] - gains[b - 1]) * (lf - logB[b - 1])) / (logB[b] - logB[b - 1]);
    }
    shape[j] = 10 ** (g / 20);
  }
  for (let ch = 0; ch < 2; ch++) {
    const re = new Float64Array(n), im = new Float64Array(n);
    let seed = 12345 + ch * 7919;
    for (let i = 0; i < n; i++) {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      const u = (seed / 0x7fffffff) * 2 - 1;
      re[i] = u * Math.sqrt(3) * amp * Math.exp(k * i);   // unit-variance noise, decaying
    }
    fft(re, im, false);
    for (let j = 0; j <= n / 2; j++) {
      re[j] *= shape[j]; im[j] *= shape[j];
      if (j > 0 && j < n / 2) { re[n - j] *= shape[j]; im[n - j] *= shape[j]; }
    }
    fft(re, im, true);
    const d = buf.getChannelData(ch);
    for (let i = 0; i < n; i++) d[i] = re[i];
  }
  IRS.set(key, buf);
  return buf;
}

// In-place radix-2 FFT (inverse scaled by 1/n).
function fft(re, im, inverse) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = ((inverse ? 2 : -2) * Math.PI) / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let j = 0; j < len / 2; j++) {
        const a = i + j, b = a + len / 2;
        const xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
        re[b] = re[a] - xr; im[b] = im[a] - xi;
        re[a] += xr; im[a] += xi;
        const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
      }
    }
  }
  if (inverse) for (let i = 0; i < n; i++) { re[i] /= n; im[i] /= n; }
}

function lfo(ctx, freq, depth, target) {
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.frequency.value = freq;
  g.gain.value = depth;
  o.connect(g).connect(target);
  o.start();
  return [o, g];
}

registerEffect("delay", {
  live: ["DelayTimeSamples", "FeebackAmount", "OutGain"],
  label: "Delay",
  params: { DelayTimeSamples: p(0.01, 5, 0.5, "Time", 0.01, "s"), FeebackAmount: p(0, 1, 0, "Feedback", 0.01),
    LfoFrequency: p(0.01, 5, 2, "LFO rate", 0.01, "Hz"), LfoAmount: p(0, 0.5, 0, "LFO depth", 0.005, "s"),
    OutGain: p(-60, 20, 0, "Output", 0.5, "dB") },
  build(ctx, q) {
    const input = ctx.createGain(), out = ctx.createGain(), fb = ctx.createGain();
    const d = ctx.createDelay(6);
    d.delayTime.value = q.DelayTimeSamples;
    fb.gain.value = Math.min(0.98, q.FeebackAmount);
    out.gain.value = db(q.OutGain);
    input.connect(d).connect(fb).connect(d);
    d.connect(out);
    const mod = q.LfoAmount > 0 ? lfo(ctx, q.LfoFrequency, q.LfoAmount, d.delayTime) : [];
    return { input, output: out, nodes: [input, out, fb, d, ...mod],
      live: { DelayTimeSamples: [[d.delayTime, (v) => v]], FeebackAmount: [[fb.gain, (v) => Math.min(0.98, v)]], OutGain: [[out.gain, db]] } };
  },
});

registerEffect("flanger", {
  live: ["DelayTimeSamples", "Feedback"],
  label: "Flanger",
  params: { DelayTimeSamples: p(0.0001, 0.05, 0.001, "Delay", 0.0001, "s"), LfoFrequency: p(0.01, 60, 0.25, "LFO rate", 0.01, "Hz"),
    LfoAmount: p(0, 0.0025, 0, "LFO depth", 0.00005, "s"), Feedback: p(0, 1, 0, "Feedback", 0.01),
    WhiteNoise: p(0, 0.05, 0, "Noise", 0.001), Invert: { ...ON, label: "Invert" } },
  build(ctx, q) {
    const input = ctx.createGain(), out = ctx.createGain(), fb = ctx.createGain();
    const d = ctx.createDelay(0.1);
    d.delayTime.value = q.DelayTimeSamples;
    fb.gain.value = Math.min(0.95, q.Feedback) * (q.Invert >= 0.5 ? -1 : 1);
    input.connect(d).connect(fb).connect(d);
    input.connect(out);
    d.connect(out);
    const mod = q.LfoAmount > 0 ? lfo(ctx, q.LfoFrequency, q.LfoAmount, d.delayTime) : [];
    const sign = q.Invert >= 0.5 ? -1 : 1;
    return { input, output: out, nodes: [input, out, fb, d, ...mod],
      live: { DelayTimeSamples: [[d.delayTime, (v) => v]], Feedback: [[fb.gain, (v) => Math.min(0.95, v) * sign]] } };
  },
});

registerEffect("amplifier", {
  live: ["volume", "pan"],
  label: "Amplifier",
  params: { volume: p(0, 200, 100, "Volume", 1, "%"), pan: p(-100, 100, 0, "Pan", 1),
    left: p(0, 200, 100, "Left", 1, "%"), right: p(0, 200, 100, "Right", 1, "%") },
  build(ctx, q) {
    const input = new GainNode(ctx, { channelCount: 2, channelCountMode: "explicit", channelInterpretation: "speakers" });
    const split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
    const l = ctx.createGain(), r = ctx.createGain();
    const v = q.volume / 100, pn = q.pan / 100;
    l.gain.value = v * (q.left / 100) * (pn > 0 ? 1 - pn : 1);
    r.gain.value = v * (q.right / 100) * (pn < 0 ? 1 + pn : 1);
    input.connect(split);
    split.connect(l, 0).connect(merge, 0, 0);
    split.connect(r, 1).connect(merge, 0, 1);
    const lg = (vol, pan) => (vol / 100) * (q.left / 100) * (pan > 0 ? 1 - pan / 100 : 1);
    const rg = (vol, pan) => (vol / 100) * (q.right / 100) * (pan < 0 ? 1 + pan / 100 : 1);
    return { input, output: merge, nodes: [input, split, merge, l, r],
      live: { volume: [[l.gain, (v) => lg(v, q.pan)], [r.gain, (v) => rg(v, q.pan)]],
        pan: [[l.gain, (v) => lg(q.volume, v)], [r.gain, (v) => rg(q.volume, v)]] } };
  },
});

registerEffect("bassbooster", {
  live: ["freq", "gain"],
  label: "Bass booster",
  params: { freq: p(50, 200, 100, "Frequency", 1, "Hz"), gain: p(0.1, 5, 1, "Gain", 0.05), ratio: p(0.1, 10, 2, "Ratio", 0.1) },
  build(ctx, q) {
    const f = ctx.createBiquadFilter();
    f.type = "lowshelf";
    f.frequency.value = q.freq;
    const boost = (gain) => 20 * Math.log10(1 + gain * Math.min(q.ratio, 4) / 2);
    f.gain.value = boost(q.gain);
    return { input: f, output: f, nodes: [f], live: { freq: [[f.frequency, (v) => v]], gain: [[f.gain, boost]] } };
  },
});

// LMMS's filter list (DualFilter and the instrument filter share it) as Web Audio biquads.
export const FILTERS = ["LowPass", "HiPass", "BandPass csg", "BandPass czpg", "Notch", "Allpass", "Moog", "2x LowPass",
  "RC LowPass 12dB", "RC BandPass 12dB", "RC HighPass 12dB", "RC LowPass 24dB", "RC BandPass 24dB", "RC HighPass 24dB",
  "Vocal Formant Filter", "2x Moog", "SV LowPass", "SV BandPass", "SV HighPass", "SV Notch", "Fast Formant", "Tripole"];
const FILTER_KIND = ["lowpass", "highpass", "bandpass", "bandpass", "notch", "allpass", "lowpass", "lowpass",
  "lowpass", "bandpass", "highpass", "lowpass", "bandpass", "highpass", "bandpass", "lowpass", "lowpass", "bandpass",
  "highpass", "notch", "bandpass", "lowpass"];
const DOUBLE = new Set([7, 11, 12, 13, 15]);   // two poles more: a second stage

export function filterNodes(ctx, type, cut, res) {
  const kind = FILTER_KIND[type] || "lowpass";
  const stages = DOUBLE.has(type) ? 2 : 1;
  const nodes = [];
  for (let i = 0; i < stages; i++) {
    const f = ctx.createBiquadFilter();
    f.type = kind;
    f.frequency.value = Math.min(ctx.sampleRate / 2.1, Math.max(10, cut));
    f.Q.value = Math.max(0.0001, kind === "lowpass" || kind === "highpass" ? 0.5 + res : res * 2);
    if (nodes.length) nodes[nodes.length - 1].connect(f);
    nodes.push(f);
  }
  return { input: nodes[0], output: nodes[nodes.length - 1], nodes };
}

registerEffect("dualfilter", {
  live: ["cut1", "gain1", "mix", "cut2", "gain2"],
  label: "Dual filter",
  params: { enabled1: { ...ON, def: 1, label: "Filter 1" }, filter1: p(0, 21, 0, "Type 1", 1), cut1: p(1, 20000, 7000, "Cutoff 1", 10, "Hz"),
    res1: p(0.01, 10, 0.5, "Resonance 1", 0.01), gain1: p(0, 200, 100, "Gain 1", 1, "%"), mix: p(-1, 1, 0, "Mix", 0.01),
    enabled2: { ...ON, label: "Filter 2" }, filter2: p(0, 21, 0, "Type 2", 1), cut2: p(1, 20000, 7000, "Cutoff 2", 10, "Hz"),
    res2: p(0.01, 10, 0.5, "Resonance 2", 0.01), gain2: p(0, 200, 100, "Gain 2", 1, "%") },
  build(ctx, q) {
    const input = ctx.createGain(), out = ctx.createGain();
    const nodes = [input, out];
    const mix = (q.mix + 1) / 2;   // -1: filter 1 only, 1: filter 2 only
    const live = { mix: [] };
    for (const [i, share] of [[1, 1 - mix], [2, mix]]) {
      const g = ctx.createGain();
      g.gain.value = share * (q[`gain${i}`] / 100);
      nodes.push(g);
      const part = (m) => (i === 1 ? 1 - (m + 1) / 2 : (m + 1) / 2);
      live[`gain${i}`] = [[g.gain, (v) => share * (v / 100)]];
      live.mix.push([g.gain, (m) => part(m) * (q[`gain${i}`] / 100)]);
      if (q[`enabled${i}`] >= 0.5) {
        const f = filterNodes(ctx, Math.round(q[`filter${i}`]), q[`cut${i}`], q[`res${i}`]);
        input.connect(f.input);
        f.output.connect(g);
        nodes.push(...f.nodes);
        live[`cut${i}`] = f.nodes.map((n) => [n.frequency, (v) => Math.min(ctx.sampleRate / 2.1, Math.max(10, v))]);
      } else input.connect(g);
      g.connect(out);
    }
    return { input, output: out, nodes, live };
  },
});

registerEffect("eq", {
  live: ["Inputgain", "Outputgain", "HPfreq", "LowShelffreq", "Lowshelfgain", "Peak1freq", "Peak1gain", "Peak2freq", "Peak2gain", "Peak3freq", "Peak3gain", "Peak4freq", "Peak4gain", "Highshelffreq", "HighShelfgain", "LPfreq"],
  label: "Equaliser",
  params: Object.fromEntries([
    ["Inputgain", p(-60, 20, 0, "Input", 0.5, "dB")], ["Outputgain", p(-60, 20, 0, "Output", 0.5, "dB")],
    ["HPactive", { ...ON, label: "High-pass" }], ["HPfreq", p(20, 20000, 31, "High-pass", 1, "Hz")],
    ["Lowshelfactive", { ...ON, label: "Low shelf" }], ["LowShelffreq", p(20, 20000, 80, "Low shelf", 1, "Hz")], ["Lowshelfgain", p(-18, 18, 0, "Low shelf", 0.5, "dB")],
    ...[1, 2, 3, 4].flatMap((i) => [[`Peak${i}active`, { ...ON, label: `Peak ${i}` }],
      [`Peak${i}freq`, p(20, 20000, [120, 250, 2000, 4000][i - 1], `Peak ${i}`, 1, "Hz")],
      [`Peak${i}gain`, p(-18, 18, 0, `Peak ${i}`, 0.5, "dB")], [`Peak${i}bw`, p(0.1, 4, 0.3, `Peak ${i} width`, 0.01)]]),
    ["Highshelfactive", { ...ON, label: "High shelf" }], ["Highshelffreq", p(20, 20000, 12000, "High shelf", 1, "Hz")], ["HighShelfgain", p(-18, 18, 0, "High shelf", 0.5, "dB")],
    ["LPactive", { ...ON, label: "Low-pass" }], ["LPfreq", p(20, 20000, 18000, "Low-pass", 1, "Hz")],
  ]),
  build(ctx, q) {
    const input = ctx.createGain(), out = ctx.createGain();
    input.gain.value = db(q.Inputgain);
    out.gain.value = db(q.Outputgain);
    const chain = [];
    const live = { Inputgain: [[input.gain, db]], Outputgain: [[out.gain, db]] };
    const same = (v) => v;
    const band = (type, freq, gain = 0, Q = 0.707, keys = {}) => {
      const f = ctx.createBiquadFilter();
      Object.assign(f, { type });
      f.frequency.value = freq;
      f.gain.value = gain;
      f.Q.value = Q;
      chain.push(f);
      if (keys.freq) live[keys.freq] = [[f.frequency, same]];
      if (keys.gain) live[keys.gain] = [[f.gain, same]];
    };
    if (q.HPactive >= 0.5) band("highpass", q.HPfreq, 0, 0.707, { freq: "HPfreq" });
    if (q.Lowshelfactive >= 0.5) band("lowshelf", q.LowShelffreq, q.Lowshelfgain, 0.707, { freq: "LowShelffreq", gain: "Lowshelfgain" });
    for (const i of [1, 2, 3, 4]) {
      if (q[`Peak${i}active`] >= 0.5) band("peaking", q[`Peak${i}freq`], q[`Peak${i}gain`], 1 / Math.max(0.05, q[`Peak${i}bw`]), { freq: `Peak${i}freq`, gain: `Peak${i}gain` });
    }
    if (q.Highshelfactive >= 0.5) band("highshelf", q.Highshelffreq, q.HighShelfgain, 0.707, { freq: "Highshelffreq", gain: "HighShelfgain" });
    if (q.LPactive >= 0.5) band("lowpass", q.LPfreq, 0, 0.707, { freq: "LPfreq" });
    let at = input;
    for (const f of chain) at = at.connect(f);
    at.connect(out);
    return { input, output: out, nodes: [input, out, ...chain], live };
  },
});

// ---- the editor's own (LMMS 1.2 gets them as the LADSPA plugin they came from) ---------------

registerEffect("chorus", {
  live: ["rate", "depth", "delay"],
  label: "Chorus",
  params: { rate: p(0.05, 5, 0.8, "Rate", 0.05, "Hz"), depth: p(0, 0.01, 0.003, "Depth", 0.0001, "s"),
    delay: p(0.005, 0.04, 0.015, "Delay", 0.001, "s"), voices: p(1, 4, 3, "Voices", 1) },
  build(ctx, q) {
    const input = ctx.createGain(), out = ctx.createGain();
    const nodes = [input, out];
    const n = Math.max(1, Math.round(q.voices));
    const live = { rate: [], depth: [], delay: [] };
    for (let i = 0; i < n; i++) {
      const d = ctx.createDelay(0.1), g = ctx.createGain();
      d.delayTime.value = q.delay * (1 + i * 0.3);
      g.gain.value = 1 / n;
      input.connect(d).connect(g).connect(out);
      const [osc, depth] = lfo(ctx, q.rate * (1 + i * 0.17), q.depth, d.delayTime);
      nodes.push(d, g, osc, depth);
      live.rate.push([osc.frequency, (v) => v * (1 + i * 0.17)]);
      live.depth.push([depth.gain, (v) => v]);
      live.delay.push([d.delayTime, (v) => v * (1 + i * 0.3)]);
    }
    return { input, output: out, nodes, live };
  },
});

registerEffect("compressor", {
  live: ["threshold", "ratio", "attack", "release", "makeup"],
  label: "Compressor",
  params: { threshold: p(-60, 0, -18, "Threshold", 0.5, "dB"), ratio: p(1, 20, 4, "Ratio", 0.1),
    attack: p(0, 1, 0.01, "Attack", 0.001, "s"), release: p(0, 1, 0.2, "Release", 0.01, "s"), makeup: p(0, 24, 3, "Make-up", 0.5, "dB") },
  build(ctx, q) {
    const c = ctx.createDynamicsCompressor(), g = ctx.createGain();
    c.threshold.value = q.threshold;
    c.ratio.value = q.ratio;
    c.attack.value = q.attack;
    c.release.value = q.release;
    g.gain.value = db(q.makeup);
    c.connect(g);
    const same = (v) => v;
    return { input: c, output: g, nodes: [c, g], live: { threshold: [[c.threshold, same]], ratio: [[c.ratio, same]],
      attack: [[c.attack, same]], release: [[c.release, same]], makeup: [[g.gain, db]] } };
  },
});

registerEffect("distortion", {
  live: ["tone"],
  label: "Distortion",
  params: { drive: p(1, 50, 4, "Drive", 0.5), tone: p(500, 20000, 6000, "Tone", 50, "Hz") },
  build(ctx, q) {
    const ws = ctx.createWaveShaper(), f = ctx.createBiquadFilter();
    const curve = new Float32Array(1024);
    for (let i = 0; i < curve.length; i++) {
      const x = (i / (curve.length - 1)) * 2 - 1;
      curve[i] = Math.tanh(x * q.drive) / Math.tanh(q.drive);
    }
    ws.curve = curve;
    ws.oversample = "2x";
    f.type = "lowpass";
    f.frequency.value = q.tone;
    ws.connect(f);
    return { input: ws, output: f, nodes: [ws, f], live: { tone: [[f.frequency, (v) => v]] } };
  },
});

// A plugin only LMMS plays: passes the sound through here.
registerEffect("lmms", {
  label: "LMMS plugin",
  params: {},
  build(ctx) {
    const g = ctx.createGain();
    return { input: g, output: g, nodes: [g] };
  },
});
