// Time stretch that keeps the pitch (WSOLA: waveform-similarity overlap-add). Short windows
// of the sound are laid down at the new spacing; each is taken from wherever near its ideal
// place lines up best with what is already written, so the wave carries on without the
// phasing a plain overlap gives. Good for loops within about half to twice their speed;
// sharp drum hits soften a little at the far ends.
const WIN = 1024;          // samples per window (23 ms at 44.1 kHz)
const HOP = WIN / 2;       // output spacing: half-overlapping Hann windows sum to one
const SEEK = 256;          // how far either side of the ideal place a window may come from

const hann = new Float32Array(WIN).map((_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / WIN));

// A copy of `buffer` lasting 1/rate as long (rate 2: twice as fast, half the length).
export function stretch(buffer, rate) {
  if (Math.abs(rate - 1) < 0.002) return buffer;
  const inLen = buffer.length, outLen = Math.max(WIN, Math.round(inLen / rate));
  const chans = buffer.numberOfChannels;
  const src = Array.from({ length: chans }, (_, c) => buffer.getChannelData(c));
  const mono = chans === 1 ? src[0] : src[0].map((v, i) => (v + src[1][i]) / 2);
  const out = Array.from({ length: chans }, () => new Float32Array(outLen + WIN));
  let prev = 0;   // where the last window was taken from
  for (let o = 0; o < outLen; o += HOP) {
    const ideal = Math.round(o * rate);
    let at = Math.min(Math.max(0, ideal), Math.max(0, inLen - WIN));
    if (o > 0) {
      // the natural continuation of the last window is prev + HOP: pick the nearby window most like it
      const want = prev + HOP;
      let best = -Infinity;
      const lo = Math.max(0, ideal - SEEK), hi = Math.min(inLen - WIN, ideal + SEEK);
      for (let k = lo; k <= hi; k += 4) {
        let sum = 0;
        for (let i = 0; i < HOP; i += 8) sum += mono[k + i] * (mono[want + i] || 0);
        if (sum > best) { best = sum; at = k; }
      }
    }
    for (let c = 0; c < chans; c++) {
      const d = src[c], w = out[c];
      // the first and last windows keep their outer half whole (no fade at the ends, where a loop joins itself)
      const first = o === 0, last = o + HOP >= outLen;
      for (let i = 0; i < WIN && at + i < inLen; i++) {
        const k = (first && i < HOP) || (last && i >= HOP) ? 1 : hann[i];
        w[o + i] += d[at + i] * k;
      }
    }
    prev = at;
  }
  const result = new AudioBuffer({ numberOfChannels: chans, length: outLen, sampleRate: buffer.sampleRate });
  for (let c = 0; c < chans; c++) result.copyToChannel(out[c].subarray(0, outLen), c);
  return result;
}
