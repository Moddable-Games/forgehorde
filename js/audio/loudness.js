// Loudness as streaming services and broadcasters measure it: integrated LUFS by ITU-R
// BS.1770-4 (K-weighting, 400 ms blocks overlapping by 75 %, gated at -70 LUFS and then 10 LU
// under the ungated level). The filter coefficients are worked out for the buffer's own sample
// rate, as pyloudnorm does, so 44.1 and 48 kHz renders read the same.
import * as Limit from "./limiter.js";

// Biquad coefficients [b0, b1, b2, a1, a2] (a0 = 1) for the K-weighting's two stages.
function shelf(rate) {
  const G = 3.999843853973347, Q = 0.7071752369554196, fc = 1681.974450955533;
  const K = Math.tan((Math.PI * fc) / rate), Vh = 10 ** (G / 20), Vb = Vh ** 0.4996667741545416;
  const a0 = 1 + K / Q + K * K;
  return [(Vh + (Vb * K) / Q + K * K) / a0, (2 * (K * K - Vh)) / a0, (Vh - (Vb * K) / Q + K * K) / a0,
    (2 * (K * K - 1)) / a0, (1 - K / Q + K * K) / a0];
}

function highpass(rate) {
  const Q = 0.5003270373238773, fc = 38.13547087602444;
  const K = Math.tan((Math.PI * fc) / rate), a0 = 1 + K / Q + K * K;
  return [1, -2, 1, (2 * (K * K - 1)) / a0, (1 - K / Q + K * K) / a0];
}

function filter(x, [b0, b1, b2, a1, a2]) {
  const y = new Float32Array(x.length);
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let i = 0; i < x.length; i++) {
    const v = b0 * x[i] + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
    x2 = x1; x1 = x[i]; y2 = y1; y1 = v; y[i] = v;
  }
  return y;
}

const toLufs = (power) => -0.691 + 10 * Math.log10(power);

// {lufs, peak} of an AudioBuffer: lufs is -Infinity for silence, peak is the sample peak in dBFS.
export function measure(buffer) {
  const rate = buffer.sampleRate, block = Math.round(0.4 * rate), step = Math.round(0.1 * rate);
  const sh = shelf(rate), hp = highpass(rate);
  const chans = [];
  let peak = 0;
  for (let c = 0; c < Math.min(2, buffer.numberOfChannels); c++) {   // left and right weigh 1 each
    const d = buffer.getChannelData(c);
    for (let i = 0; i < d.length; i++) { const a = Math.abs(d[i]); if (a > peak) peak = a; }
    chans.push(filter(filter(d, sh), hp));
  }
  // mean square of each block, summed over the channels (running sums keep it linear time)
  const sums = chans.map((y) => { const s = new Float64Array(y.length + 1); for (let i = 0; i < y.length; i++) s[i + 1] = s[i] + y[i] * y[i]; return s; });
  const blocks = [];
  for (let a = 0; a + block <= buffer.length; a += step) {
    let z = 0;
    for (const s of sums) z += (s[a + block] - s[a]) / block;
    blocks.push(z);
  }
  const gated = (list, floor) => list.filter((z) => toLufs(z) > floor);
  const abs = gated(blocks, -70);
  if (!abs.length) return { lufs: -Infinity, peak: 20 * Math.log10(peak || 1e-9) };
  const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;
  const rel = gated(abs, toLufs(mean(abs)) - 10);
  return { lufs: toLufs(mean(rel.length ? rel : abs)), peak: 20 * Math.log10(peak || 1e-9) };
}

// Targets offered when a song is rendered.
export const TARGETS = [
  [-14, "-14 LUFS (streaming: Spotify, YouTube)"],
  [-16, "-16 LUFS (podcasts, Apple Music)"],
  [-18, "-18 LUFS (game music under dialogue)"],
  [-23, "-23 LUFS (broadcast, EBU R128)"],
];
export const PEAK_CEILING = -1;   // dBTP: the limiter holds every peak here
const PASSES = 5;                 // limiting costs a little loudness: turned up again at most this often

// The buffer brought to `target` LUFS, with a true-peak limiter (limiter.js) holding the peaks
// at the ceiling. Changed in place. Returns {before, after ({lufs, peak}, dBTP), gain (dB),
// limited, reduction (dB, the most the limiter turned down), share (part of the sound it
// turned down by over 3 dB)}.
export function normalise(buffer, target) {
  const before = measure(buffer);
  if (!Number.isFinite(before.lufs)) return { before, after: before, gain: 0, limited: false, reduction: 0, share: 0 };
  const chans = Array.from({ length: buffer.numberOfChannels }, (_, c) => buffer.getChannelData(c));
  const levels = Limit.peaks(chans), top = 20 * Math.log10(Limit.highest(levels) || 1e-9);
  let gain = target - before.lufs;
  if (top + gain <= PEAK_CEILING) {
    scale(chans, 10 ** (gain / 20));
    return { before, after: { lufs: target, peak: top + gain }, gain, limited: false, reduction: 0, share: 0 };
  }
  const ceiling = 10 ** (PEAK_CEILING / 20), rate = buffer.sampleRate;
  let made = null, best = null;
  for (let pass = 0; pass < PASSES; pass++) {
    const env = Limit.envelope(levels, 10 ** (gain / 20), ceiling, rate);
    made = chans.map((d) => { const k = 10 ** (gain / 20), y = new Float32Array(d.length); for (let i = 0; i < d.length; i++) y[i] = d[i] * k * env.gain[i]; return y; });
    const lufs = measure({ sampleRate: rate, length: buffer.length, numberOfChannels: made.length, getChannelData: (c) => made[c] }).lufs;
    best = { gain, lufs, reduction: env.reduction, share: env.share };
    if (Math.abs(target - lufs) < 0.05) break;
    if (pass < PASSES - 1) gain += target - lufs;
  }
  chans.forEach((d, c) => d.set(made[c]));
  const peak = 20 * Math.log10(Limit.highest(Limit.peaks(made)) || 1e-9);
  return { before, after: { lufs: best.lufs, peak }, gain: best.gain, limited: true, reduction: best.reduction, share: best.share };
}

function scale(chans, k) {
  for (const d of chans) for (let i = 0; i < d.length; i++) d[i] *= k;
}

// What the limiter did, in words ("" when it had nothing to do).
export function limiterSaid(l) {
  if (!l?.limited) return "";
  const most = `the limiter turned peaks down by up to ${l.reduction.toFixed(1)} dB`;
  return l.share > SQUASHED ? `${most}, and by over 3 dB for ${Math.round(l.share * 100)} % of the time: a lower target would sound more open` : most;
}
export const SQUASHED = 0.05;
