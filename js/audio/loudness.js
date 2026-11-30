// Loudness as streaming services and broadcasters measure it: integrated LUFS by ITU-R
// BS.1770-4 (K-weighting, 400 ms blocks overlapping by 75 %, gated at -70 LUFS and then 10 LU
// under the ungated level). The filter coefficients are worked out for the buffer's own sample
// rate, as pyloudnorm does, so 44.1 and 48 kHz renders read the same.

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
export const PEAK_CEILING = -1;   // dBFS: the gain stops here rather than clip

// The buffer scaled toward `target` LUFS, its gain held so no sample passes the ceiling.
// Returns {before, after, gain (dB), limited}; the buffer is changed in place.
export function normalise(buffer, target) {
  const m = measure(buffer);
  if (!Number.isFinite(m.lufs)) return { before: m, after: m, gain: 0, limited: false };
  let gain = target - m.lufs;
  const limited = m.peak + gain > PEAK_CEILING;
  if (limited) gain = PEAK_CEILING - m.peak;
  const k = 10 ** (gain / 20);
  for (let c = 0; c < buffer.numberOfChannels; c++) {
    const d = buffer.getChannelData(c);
    for (let i = 0; i < d.length; i++) d[i] *= k;
  }
  return { before: m, after: { lufs: m.lufs + gain, peak: m.peak + gain }, gain, limited };
}
