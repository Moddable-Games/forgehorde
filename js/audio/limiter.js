// A true-peak limiter for finished mixes (js/audio/loudness.js, normalise): the loudest
// moments are turned down for a few milliseconds so the rest can reach the loudness target.
// It works on the whole sound at once, so it sees each peak coming: the gain is already down
// when the peak arrives, and recovers over RELEASE seconds. Both channels share one gain, so
// the stereo picture stays put.

const HALF = 0.001;      // seconds of ramp either side of a peak
const RELEASE = 0.08;    // seconds for the gain to recover (one time constant)
const TAPS = 12;         // per in-between point

// Windowed-sinc weights for the three points between two samples (4x oversampling).
const BETWEEN = [0.25, 0.5, 0.75].map((frac) => {
  const w = new Float64Array(TAPS);
  let sum = 0;
  for (let n = 0; n < TAPS; n++) {
    const x = n - (TAPS / 2 - 1) - frac, r = x / (TAPS / 2);
    w[n] = (Math.sin(Math.PI * x) / (Math.PI * x)) * Math.cos((Math.PI * r) / 2) ** 2;
    sum += w[n];
  }
  return w.map((v) => v / sum);
});

// The highest level at or just after each sample, over all channels, in-between points included.
export function peaks(channels) {
  const len = channels[0].length, out = new Float32Array(len), back = TAPS / 2 - 1;
  for (const d of channels) {
    for (let i = 0; i < len; i++) {
      let top = Math.abs(d[i]);
      if (i >= back && i + TAPS - back <= len) {
        for (const w of BETWEEN) {
          let v = 0;
          for (let n = 0; n < TAPS; n++) v += d[i - back + n] * w[n];
          if (v < 0) v = -v;
          if (v > top) top = v;
        }
      }
      if (top > out[i]) out[i] = top;
    }
  }
  return out;
}

export function highest(levels) {
  let top = 0;
  for (let i = 0; i < levels.length; i++) if (levels[i] > top) top = levels[i];
  return top;
}

// The gain for every sample (0 to 1) that keeps `levels` * k at or under `ceiling`.
// {gain, reduction: the most it turns down (dB), share: part of the sound turned down over 3 dB}
export function envelope(levels, k, ceiling, rate) {
  const len = levels.length, half = Math.max(1, Math.round(HALF * rate)), size = 2 * half + 1;
  const need = (i) => { const p = levels[i] * k; return p > ceiling ? ceiling / p : 1; };
  // the lowest need within `half` samples either side (a queue of falling candidates), then the release
  const held = new Float32Array(len), queue = new Int32Array(len);
  const rise = 1 - Math.exp(-1 / (RELEASE * rate));
  let head = 0, tail = 0, next = 0, last = 1;
  for (let i = 0; i < len; i++) {
    for (; next < len && next <= i + half; next++) {
      const v = need(next);
      while (tail > head && need(queue[tail - 1]) >= v) tail--;
      queue[tail++] = next;
    }
    while (queue[head] < i - half) head++;
    last = Math.min(need(queue[head]), last + (1 - last) * rise);
    held[i] = last;
  }
  // averaged over the same width: a smooth ramp that still meets every need in its middle
  const gain = new Float32Array(len);
  let sum = 0, lowest = 1, deep = 0;
  for (let j = -half; j <= half; j++) sum += held[Math.min(len - 1, Math.max(0, j))];
  for (let i = 0; i < len; i++) {
    const g = Math.min(1, sum / size);
    gain[i] = g;
    if (g < lowest) lowest = g;
    if (g < 0.708) deep++;
    sum += held[Math.min(len - 1, i + half + 1)] - held[Math.max(0, i - half)];
  }
  return { gain, reduction: -20 * Math.log10(lowest), share: len ? deep / len : 0 };
}
