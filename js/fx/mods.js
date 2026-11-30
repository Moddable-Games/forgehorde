// Modulators: an effect's number settings moving with the music, on top of their keys.
// A modulated thing has `mods`: [{param, source, depth, ...}], where
//   source "beat":  a shape repeating at the film's tempo (doc.bpm, first beat at doc.beat0):
//                   `shape` pulse | saw | sine | square, `every` beats (0.25 to 8), `release`
//                   (a pulse's fall, in beats)
//   source "sound": how loud a sound track is (`track`, its id), in a `band` (all | low | mid | high)
// and `depth` is how far it pushes the setting, as a share of the setting's range (-1 to 1).
// Everything is worked out from the film time alone (no state), so a render, a seek and
// the preview all give the same frame.
import * as ISF from "./isf.js";

export const SHAPES = [["pulse", "Pulse"], ["saw", "Ramp up"], ["sine", "Swell"], ["square", "On, off"]];
export const BANDS = [["all", "Whole sound"], ["low", "Lows (kick, bass)"], ["mid", "Mids (voice, chords)"], ["high", "Highs (hats, air)"]];
export const EVERY = [[0.25, "Every 1/4 beat"], [0.5, "Every 1/2 beat"], [1, "Every beat"], [2, "Every 2 beats"], [4, "Every bar (4 beats)"], [8, "Every 2 bars"]];

// The settings that can be modulated: numbers with a range.
export const modulatable = (plugin) => (ISF.info(plugin)?.inputs || [])
  .filter((i) => i.TYPE === "float" && Number.isFinite(i.MIN) && Number.isFinite(i.MAX) && i.NAME !== "progress");

export function blank(plugin, doc) {
  const first = modulatable(plugin)[0];
  const sound = doc.tracks.find((t) => t.kind === "audio" && t.clips.length);
  return { param: first?.NAME, source: doc.bpm || !sound ? "beat" : "sound", shape: "pulse", every: 1, release: 0.5,
    track: sound?.id, band: "low", depth: 0.5 };
}

// 0..1 at film second t for a beat modulator.
export function beatLevel(m, doc, t) {
  if (!doc.bpm) return 0;
  const beats = ((t - (doc.beat0 || 0)) * doc.bpm) / 60;
  const every = m.every || 1;
  const phase = ((beats / every) % 1 + 1) % 1;   // 0..1 through each repeat
  switch (m.shape) {
    case "saw": return phase;
    case "sine": return 0.5 - 0.5 * Math.cos(phase * 2 * Math.PI);
    case "square": return phase < 0.5 ? 1 : 0;
    default: return Math.exp(-(phase * every) / Math.max(0.02, (m.release ?? 0.5) / 3));   // pulse: down to 5 % after `release` beats
  }
}

// ---- sound levels: an envelope per sound and band, measured once ------------------------

const RATE = 100;                    // envelope values per second
const envelopes = new Map();         // `${src}|${band}` -> Float32Array (0..1 of that sound's loudest moment)

function onePole(cut, rate) { return 1 - Math.exp((-2 * Math.PI * cut) / rate); }

// The band's loudness through the sound, 0..1: filtered, rectified, followed with a fast
// rise and a 120 ms fall, then scaled so its loudest moment is 1.
function envelope(buffer, band) {
  const rate = buffer.sampleRate, n = buffer.length;
  const L = buffer.getChannelData(0), R = buffer.numberOfChannels > 1 ? buffer.getChannelData(1) : L;
  const lo = onePole(200, rate), hi = onePole(2500, rate);
  const fall = Math.exp(-1 / (0.12 * rate)), rise = Math.exp(-1 / (0.005 * rate));
  const out = new Float32Array(Math.ceil((n / rate) * RATE) + 1);
  let low = 0, high = 0, follow = 0, peak = 1e-9;
  const hop = rate / RATE;
  let next = 0, k = 0;
  for (let i = 0; i < n; i++) {
    const x = (L[i] + R[i]) / 2;
    low += lo * (x - low);                    // below 200 Hz
    high += hi * (x - high);                  // below 2.5 kHz (x - high = above it)
    const v = Math.abs(band === "low" ? low : band === "high" ? x - high : band === "mid" ? high - low : x);
    follow = v > follow ? v + (follow - v) * rise : follow * fall;
    if (i >= next) { out[k++] = follow; if (follow > peak) peak = follow; next += hop; }
  }
  for (let i = 0; i < out.length; i++) out[i] /= peak;
  return out;
}

function envelopeOf(src, band, loaded) {
  const key = `${src}|${band}`;
  if (envelopes.has(key)) return envelopes.get(key);
  const s = loaded.get(src);
  if (!s?.buffer) return null;   // not decoded yet: no movement until it is
  const env = envelope(s.buffer, band);
  envelopes.set(key, env);
  return env;
}

// 0..1 at film second t: the loudest clip of the track playing then, with its volume and fades.
export function soundLevel(m, doc, t, loaded) {
  const track = doc.tracks.find((x) => x.id === m.track);
  if (!track || track.mute) return 0;
  let level = 0;
  for (const c of track.clips) {
    if (t < c.at || t >= c.at + c.length) continue;
    const env = envelopeOf(c.src, m.band || "all", loaded);
    if (!env) continue;
    const local = t - c.at;
    let v = env[Math.min(env.length - 1, Math.max(0, Math.round((local + (c.offset || 0)) * RATE)))] * Math.min(1, c.gain ?? 1);
    if (c.fade_in && local < c.fade_in) v *= local / c.fade_in;
    if (c.fade_out && c.length - local < c.fade_out) v *= (c.length - local) / c.fade_out;
    level = Math.max(level, v);
  }
  return level;
}

// The settings with every modulator applied (numbers stay inside their range).
export function apply(params, thing, plugin, doc, t, loaded) {
  if (!thing?.mods?.length) return params;
  const out = { ...params };
  const inputs = Object.fromEntries(modulatable(plugin).map((i) => [i.NAME, i]));
  for (const m of thing.mods) {
    const i = inputs[m.param];
    if (!i || !Number.isFinite(out[m.param])) continue;
    const level = m.source === "sound" ? soundLevel(m, doc, t, loaded) : beatLevel(m, doc, t);
    out[m.param] = Math.min(i.MAX, Math.max(i.MIN, out[m.param] + (m.depth ?? 0.5) * (i.MAX - i.MIN) * level));
  }
  return out;
}
