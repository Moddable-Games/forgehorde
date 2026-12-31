// What an ISF effect with sound inputs hears at one moment of a film: `audio` (the waveform)
// and `audioFFT` (the spectrum) as small pictures, left channel in one row and right in the
// other, as ISF hosts give them. Worked out from the film time alone, so a render, a seek and
// the preview all draw the same frame.
//   audio     1024 samples ending at that moment, silence at mid grey
//   audioFFT  512 bins from 0 Hz to half the sound's rate, -100 dB black to -30 dB white
//             (the range a browser's own analyser uses), averaged over three moments

const N = 1024, BINS = N / 2, MOMENTS = [0, 0.012, 0.024];
const FLOOR = -100, TOP = -30;

const windowed = Float32Array.from({ length: N }, (_, i) =>   // Blackman
  0.42 - 0.5 * Math.cos((2 * Math.PI * i) / N) + 0.08 * Math.cos((4 * Math.PI * i) / N));

// Magnitudes of a real signal of N samples (radix-2, in place).
export function spectrum(x) {
  const re = new Float32Array(N), im = new Float32Array(N);
  const bits = Math.log2(N);
  for (let i = 0; i < N; i++) {
    let j = 0;
    for (let b = 0; b < bits; b++) if (i & (1 << b)) j |= 1 << (bits - 1 - b);
    re[j] = x[i] * windowed[i];
  }
  for (let size = 2; size <= N; size *= 2) {
    const half = size / 2, step = (-2 * Math.PI) / size;
    for (let k = 0; k < half; k++) {
      const c = Math.cos(step * k), s = Math.sin(step * k);
      for (let a = k; a < N; a += size) {
        const b = a + half, r = re[b] * c - im[b] * s, i = re[b] * s + im[b] * c;
        re[b] = re[a] - r; im[b] = im[a] - i;
        re[a] += r; im[a] += i;
      }
    }
  }
  const out = new Float32Array(BINS);
  for (let i = 0; i < BINS; i++) out[i] = Math.hypot(re[i], im[i]) / N;
  return out;
}

// The film's sound around second t: N samples ending there, [left, right]. `track`: one sound
// track's id, else every track that is not muted.
export function samples(doc, t, loaded, track) {
  const out = [new Float32Array(N), new Float32Array(N)];
  const picked = doc.tracks.filter((x) => x.kind === "audio" && !x.mute && (!track || x.id === track));
  for (const tr of picked) for (const c of tr.clips) {
    const buffer = loaded.get(c.src)?.buffer;
    if (!buffer || t < c.at || t - N / buffer.sampleRate >= c.at + c.length) continue;
    const rate = buffer.sampleRate, gain = c.gain ?? 1;
    const chans = [buffer.getChannelData(0), buffer.getChannelData(buffer.numberOfChannels > 1 ? 1 : 0)];
    const last = Math.round((t - c.at + (c.offset || 0)) * rate);
    for (let i = 0; i < N; i++) {
      const local = t - c.at - (N - 1 - i) / rate;   // seconds into the clip
      if (local < 0 || local >= c.length) continue;
      let g = gain;
      if (c.fade_in && local < c.fade_in) g *= local / c.fade_in;
      if (c.fade_out && c.length - local < c.fade_out) g *= (c.length - local) / c.fade_out;
      const at = last - (N - 1 - i);
      out[0][i] += (chans[0][at] || 0) * g;
      out[1][i] += (chans[1][at] || 0) * g;
    }
  }
  return out;
}

function picture(width, rows, level) {
  const cv = document.createElement("canvas");
  cv.width = width; cv.height = 2;
  const g = cv.getContext("2d"), img = g.createImageData(width, 2);
  rows.forEach((row, y) => {
    for (let x = 0; x < width; x++) {
      const v = Math.min(255, Math.max(0, Math.round(level(row[x]) * 255))), p = (y * width + x) * 4;
      img.data[p] = img.data[p + 1] = img.data[p + 2] = v;
      img.data[p + 3] = 255;
    }
  });
  g.putImageData(img, 0, 0);
  return cv;
}

const wave = (rows) => picture(N, rows, (v) => 0.5 + v / 2);
const bars = (rows) => picture(BINS, rows, (v) => (20 * Math.log10(v || 1e-9) - FLOOR) / (TOP - FLOOR));

// {audio, audioFFT}: the two pictures at film second t.
export function heard(doc, t, loaded, track) {
  const now = samples(doc, t, loaded, track);
  const sums = [new Float32Array(BINS), new Float32Array(BINS)];
  for (const back of MOMENTS) {
    const rows = back ? samples(doc, t - back, loaded, track) : now;
    rows.forEach((row, c) => { const m = spectrum(row); for (let i = 0; i < BINS; i++) sums[c][i] += m[i] / MOMENTS.length; });
  }
  return { audio: wave(now), audioFFT: bars(sums) };
}

let quiet = null;
export function silence() {
  quiet ||= { audio: wave([new Float32Array(N), new Float32Array(N)]), audioFFT: bars([new Float32Array(BINS), new Float32Array(BINS)]) };
  return quiet;
}
