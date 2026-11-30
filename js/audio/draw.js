// The Audio editor's drawing: the arrangement (a ruler, then one lane per track with
// its clips' waveforms or its notes) and the piano roll of the chosen notes track.
// Both share the horizontal view: `x0`, the beat at the left edge after the KEYS
// column, and `zoom`, pixels per beat, so a beat sits at the same x in both.
import * as D from "./doc.js";

export const KEYS = 44;     // px: the piano keys column (blank in the arrangement)
export const RULER = 24;    // px
export const LANE = 80;     // px per track
export const ROW = 10;      // px per semitone in the piano roll

export function colours(node) {
  const css = getComputedStyle(node);
  const v = (k) => css.getPropertyValue(k).trim();
  return {
    bg: v("--field"), panel: v("--panel"), panel2: v("--panel-2"), line: v("--line"), strong: v("--line-strong"),
    text: v("--text"), muted: v("--muted"), bad: v("--bad"), accent: v("--accent"), soft: v("--accent-soft"), cool: v("--cool"),
    series: [1, 2, 3, 4, 5, 6].map((i) => v(`--series-${i}`)),
  };
}

export const xOf = (st, beat) => KEYS + (beat - st.x0) * st.zoom;
export const beatOf = (st, x) => st.x0 + (x - KEYS) / st.zoom;

// Grid step in beats for the zoom: a beat, or whole bars when beats get too close.
export function gridStep(zoom) {
  for (const step of [0.25, 0.5, 1, 4, 8, 16, 32]) if (step * zoom >= 14) return step;
  return 64;
}

function grid(g, st, c, top, h, w) {
  const step = gridStep(st.zoom);
  const first = Math.floor(st.x0 / step) * step;
  for (let b = first; xOf(st, b) < w; b += step) {
    if (b < 0 || xOf(st, b) < KEYS) continue;
    const x = Math.round(xOf(st, b)) + 0.5;
    g.strokeStyle = b % D.BEATS_PER_BAR === 0 ? c.strong : c.line;
    g.beginPath(); g.moveTo(x, top); g.lineTo(x, top + h); g.stroke();
  }
}

function heads(g, st, c, h) {   // loop region, edit cursor and play head
  if (st.doc.loop) {
    const a = Math.max(KEYS, xOf(st, st.doc.loop[0])), b = xOf(st, st.doc.loop[1]);
    g.fillStyle = c.soft;
    if (b > a) g.fillRect(a, 0, b - a, h);
  }
  g.fillStyle = c.cool;
  if (xOf(st, st.cursor) >= KEYS) g.fillRect(Math.round(xOf(st, st.cursor)), 0, 1, h);
  if (st.playhead !== null && xOf(st, st.playhead) >= KEYS) {
    g.fillStyle = c.accent;
    g.fillRect(Math.round(xOf(st, st.playhead)), 0, 2, h);
  }
}

// The context drawn in CSS pixels on a canvas sized for the screen's pixel ratio.
function context(canvas) {
  const g = canvas.getContext("2d"), dpr = canvas.dpr || 1;
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return [g, canvas.width / dpr, canvas.height / dpr];
}

export function arrange(canvas, st, c) {
  const [g, w, h] = context(canvas), doc = st.doc;
  g.fillStyle = c.bg; g.fillRect(0, 0, w, h);
  // ruler
  g.fillStyle = c.panel; g.fillRect(0, 0, w, RULER);
  g.font = "11px " + getComputedStyle(canvas).fontFamily;
  g.fillStyle = c.muted; g.textBaseline = "middle";
  const barStep = Math.max(1, Math.ceil(40 / (st.zoom * D.BEATS_PER_BAR)));
  for (let bar = Math.max(0, Math.floor(st.x0 / D.BEATS_PER_BAR)); xOf(st, bar * D.BEATS_PER_BAR) < w; bar++) {
    if (bar % barStep === 0) g.fillText(String(bar + 1), xOf(st, bar * D.BEATS_PER_BAR) + 3, RULER / 2);
  }
  const end = xOf(st, doc.bars * D.BEATS_PER_BAR);
  grid(g, st, c, RULER, h - RULER, w);
  g.fillStyle = "rgba(0,0,0,0.25)";
  if (end < w) g.fillRect(end, RULER, w - end, h - RULER);
  doc.tracks.forEach((t, i) => {
    const top = RULER + i * LANE;
    const colour = c.series[i % c.series.length];
    if (st.track === t.id) { g.fillStyle = c.soft; g.fillRect(KEYS, top, w - KEYS, LANE); }
    g.strokeStyle = c.line; g.beginPath(); g.moveTo(0, top + LANE - 0.5); g.lineTo(w, top + LANE - 0.5); g.stroke();
    g.globalAlpha = D.audible(doc).includes(t) ? 1 : 0.4;
    if (t.kind === "audio") for (const clip of t.clips) drawClip(g, st, c, clip, top, colour, w);
    else if (t.drum) drawDrumLane(g, st, c, t, top, colour, w);
    else drawNotesLane(g, st, t, top, colour, w, c);
    g.globalAlpha = 1;
  });
  g.fillStyle = c.panel; g.fillRect(0, 0, KEYS, h);
  heads(g, st, c, h);
}

function drawClip(g, st, c, clip, top, colour, cw) {
  const x = xOf(st, clip.at), w = D.clipBeats(clip, st.doc.bpm) * st.zoom;
  const y = top + 4, h = LANE - 8;
  if (x > cw || x + w < KEYS) return;
  g.fillStyle = colour + "33"; g.fillRect(x, y, w, h);
  g.strokeStyle = st.clip === clip.id ? c.accent : colour;
  g.lineWidth = st.clip === clip.id ? 2 : 1;
  g.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
  g.lineWidth = 1;
  const s = st.engine.ready(clip.src);
  g.fillStyle = colour;
  if (s) {
    const mid = y + h / 2, from = Math.max(x, KEYS), to = Math.min(x + w, cw);
    const rate = D.clipRate(clip, st.doc.bpm), pass = clip.loop ? clip.loop / rate : Infinity;   // song seconds per pass
    const perPx = D.sec(1 / st.zoom, st.doc.bpm) * rate * s.peaks.rate;
    for (let px = from; px < to; px++) {
      const tl = D.sec((px - x) / st.zoom, st.doc.bpm);
      const i0 = Math.floor((clip.offset + (tl % pass) * rate) * s.peaks.rate);
      let m = 0;
      for (let i = i0, e = i0 + Math.max(1, perPx); i < e && i < s.peaks.length; i++) m = Math.max(m, s.peaks[i]);
      const a = Math.max(0.5, m * (h / 2 - 4));
      g.fillRect(px, mid - a, 1, a * 2);
    }
    if (clip.loop) {   // where each pass starts again
      g.strokeStyle = c.text; g.globalAlpha *= 0.5; g.setLineDash([3, 3]);
      const beatsPer = D.beats(pass, st.doc.bpm);
      for (let b = beatsPer; b < clip.span - 1e-6; b += beatsPer) {
        const lx = Math.round(xOf(st, clip.at + b)) + 0.5;
        if (lx < KEYS || lx > cw) continue;
        g.beginPath(); g.moveTo(lx, y + 2); g.lineTo(lx, y + h - 2); g.stroke();
      }
      g.setLineDash([]); g.globalAlpha /= 0.5;
    }
  } else {
    g.fillStyle = clip.src ? c.muted : c.bad; g.fillText(clip.src ? "loading..." : "missing sample (LMMS button: find it)", Math.max(x, KEYS) + 6, y + h / 2);
  }
  g.fillStyle = c.text; g.textBaseline = "top";
  const tag = clip.loop ? (clip.fit ? `  [loop, ${clip.fit} beats at the song's tempo]` : "  [loop]") : "";
  g.fillText((clip.label || (clip.orig || clip.src || "").split("/").pop()) + tag, Math.max(x, KEYS) + 5, y + 3);
  g.textBaseline = "middle";
}

// A drum lane: each pattern clip as a block named for its pattern, its hits drawn small
// (one row per kit sound), with a line where the pattern starts again.
function drawDrumLane(g, st, c, t, top, colour, cw) {
  const dr = t.drum, rows = dr.kit.length, y = top + 4, h = LANE - 8;
  const byId = new Map(dr.patterns.map((p) => [p.id, p]));
  for (const k of dr.clips) {
    const pt = byId.get(k.pattern);
    const x = xOf(st, k.at), w = k.span * st.zoom;
    if (x > cw || x + w < KEYS) continue;
    g.fillStyle = colour + "33"; g.fillRect(x, y, w, h);
    g.strokeStyle = st.clip === k.id ? c.accent : colour;
    g.lineWidth = st.clip === k.id ? 2 : 1;
    g.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
    g.lineWidth = 1;
    if (!pt) continue;
    const len = D.patternBeats(pt), rowH = (h - 18) / rows;
    g.fillStyle = colour;
    for (let start = 0; start < k.span - 1e-6; start += len) {
      dr.kit.forEach((kitRow, r) => {
        const hits = pt.hits[kitRow.p] || [];
        hits.forEach((v, i) => {
          const at = start + i / D.STEPS_PER_BEAT;
          if (!v || at >= k.span) return;
          const hx = xOf(st, k.at + at);
          if (hx < KEYS || hx > cw) return;
          g.fillRect(hx, y + 16 + r * rowH, Math.max(2, st.zoom / D.STEPS_PER_BEAT - 1), Math.max(1, rowH - 1));
        });
      });
      if (start > 0) {
        const lx = Math.round(xOf(st, k.at + start)) + 0.5;
        g.strokeStyle = c.text; g.globalAlpha *= 0.5; g.setLineDash([3, 3]);
        g.beginPath(); g.moveTo(lx, y + 2); g.lineTo(lx, y + h - 2); g.stroke();
        g.setLineDash([]); g.globalAlpha /= 0.5;
      }
    }
    g.fillStyle = c.text; g.textBaseline = "top";
    g.fillText(pt.name, Math.max(x, KEYS) + 5, y + 3);
    g.textBaseline = "middle";
  }
}

// The drum machine's step grid for the chosen pattern: a row per kit sound, a column per
// 16th (bars run on to the right), louder hits drawn stronger. Returns the layout for clicks.
export const STEP_W = 26, STEP_H = 26, NAME_W = 110;

export function steps(canvas, st, c, t) {
  const [g, w, h] = context(canvas);
  g.fillStyle = c.bg; g.fillRect(0, 0, w, h);
  const dr = t.drum, pt = dr.patterns.find((p) => p.id === dr.current) || dr.patterns[0];
  if (!pt) return;
  const n = D.patternBeats(pt) * D.STEPS_PER_BEAT;
  const colour = c.series[st.doc.tracks.indexOf(t) % c.series.length];
  g.font = "12px " + getComputedStyle(canvas).fontFamily;
  g.textBaseline = "middle";
  const playStep = st.audition && st.auditionAt != null ? Math.floor((st.auditionAt % D.patternBeats(pt)) * D.STEPS_PER_BEAT)
    : st.playhead !== null ? stepAt(st, t, pt) : -1;
  dr.kit.forEach((row, r) => {
    const y = 8 + r * STEP_H;
    g.fillStyle = c.text; g.fillText(row.name, 8, y + STEP_H / 2);
    const hits = pt.hits[row.p] || [];
    for (let i = 0; i < n; i++) {
      const x = NAME_W + i * STEP_W - st.stepX0;
      if (x + STEP_W < NAME_W || x > w) continue;
      const beatStart = Math.floor(i / D.STEPS_PER_BEAT) % 2 === 0;
      g.fillStyle = beatStart ? c.panel : c.panel2;
      g.fillRect(x + 1, y + 1, STEP_W - 2, STEP_H - 2);
      if (i % (D.STEPS_PER_BEAT * D.BEATS_PER_BAR) === 0 && i) { g.fillStyle = c.strong; g.fillRect(x - 1, y, 2, STEP_H); }
      const v = hits[i] || 0;
      if (v > 0) {
        g.globalAlpha = 0.35 + 0.65 * Math.min(1, v);
        g.fillStyle = colour; g.fillRect(x + 4, y + 4, STEP_W - 8, STEP_H - 8);
        g.globalAlpha = 1;
      }
      if (i === playStep) { g.strokeStyle = c.accent; g.lineWidth = 2; g.strokeRect(x + 2, y + 2, STEP_W - 4, STEP_H - 4); g.lineWidth = 1; }
    }
  });
}

// The step the play head is on in this pattern (if a clip of it is playing there), else -1.
function stepAt(st, t, pt) {
  const at = st.playhead;
  const k = t.drum.clips.find((x) => x.pattern === pt.id && at >= x.at && at < x.at + x.span);
  if (!k) return -1;
  return Math.floor(((at - k.at) % D.patternBeats(pt)) * D.STEPS_PER_BEAT);
}

// A notes lane looks like what plays it: a sample's waveform inside each note (LMMS's
// sample player), red outlines where the sample is missing, plain note bars for synths
// and LMMS instruments. A label at the left names the source.
function drawNotesLane(g, st, t, top, colour, cw, c) {
  const src = D.sourceOf(t);
  const name = (t.sampler?.orig || t.sampler?.src || "").split("/").pop();
  if (src.kind === "sample") drawSampleNotes(g, st, t, top, colour, cw, c);
  else if (src.kind === "missing") drawMissingNotes(g, st, t, top, cw, c);
  else drawNoteBars(g, st, t, top, colour, cw);
  const label = src.kind === "sample" ? `sample: ${name}` : src.kind === "missing"
    ? `missing sample: ${name} (LMMS button: find it)` : src.kind === "kit" ? "notes played by a sample per key" : src.kind === "lmms" ? (t.wam ? `notes played by ${src.label}` : `notes played by LMMS's ${t.lmms?.instrument || "instrument"}`)
    : "notes played by the synth";
  g.font = "11px " + getComputedStyle(g.canvas).fontFamily;
  g.textBaseline = "top";
  const w = g.measureText(label).width;
  g.fillStyle = c.panel; g.globalAlpha *= 0.85; g.fillRect(KEYS + 2, top + 2, w + 8, 15); g.globalAlpha /= 0.85;
  g.fillStyle = src.kind === "missing" ? c.bad : c.text;
  g.fillText(label, KEYS + 6, top + 4);
  g.textBaseline = "middle";
}

// How long a note sounds (beats) and where in the sample each moment comes from.
function sampleSpan(t, s, n, bpm) {
  const sm = t.sampler, dur = s.buffer.duration;
  const rate = 2 ** ((n.p - (sm.base ?? 69) + (sm.detune || 0) / 100) / 12);
  const a = (sm.start ?? 0) * dur, b = (sm.end ?? 1) * dur, l = (sm.lstart ?? 0) * dur;
  const natural = Math.max(0, b - a) / rate;
  let secs = n.full ? (sm.step || natural) : D.sec(n.d, bpm);
  if (!sm.loop) secs = Math.min(secs, natural);
  const at = (sec) => {   // seconds into the sample, sec seconds into the note
    let p = a + sec * rate;
    if (sm.loop && p > b && b > l) p = l + ((p - b) % (b - l));
    return sm.reverse ? dur - p : p;
  };
  return { beats: D.beats(secs, bpm), at };
}

function drawSampleNotes(g, st, t, top, colour, cw, c) {
  const s = st.engine.ready(t.sampler.src);
  if (!s) return drawNoteBars(g, st, t, top, colour, cw);
  const y = top + 18, h = LANE - 22, mid = y + h / 2;
  const notes = [...t.notes].sort((p, q) => p.t - q.t);
  notes.forEach((n, i) => {
    const x = xOf(st, n.t);
    if (x > cw) return;
    const span = sampleSpan(t, s, n, st.doc.bpm);
    const next = notes[i + 1] && notes[i + 1].t > n.t ? xOf(st, notes[i + 1].t) : Infinity;
    const end = Math.min(x + span.beats * st.zoom, next, cw);   // drawn up to the next hit
    if (end < KEYS) return;
    g.fillStyle = colour + "26"; g.fillRect(Math.max(x, KEYS), y, end - Math.max(x, KEYS), h);
    g.fillStyle = colour; g.fillRect(Math.max(x, KEYS), y, 1, h);   // the hit
    const perPx = D.sec(1 / st.zoom, st.doc.bpm);
    for (let px = Math.max(x, KEYS); px < end; px++) {
      const p0 = span.at(D.sec((px - x) / st.zoom, st.doc.bpm));
      const i0 = Math.floor(p0 * s.peaks.rate), n1 = Math.max(1, Math.ceil(perPx * s.peaks.rate));
      let m = 0;
      for (let k = i0; k < i0 + n1 && k < s.peaks.length; k++) if (k >= 0) m = Math.max(m, s.peaks[k]);
      const a = Math.max(0.5, m * (n.v ?? 0.8) * (h / 2 - 2));
      g.fillRect(px, mid - a, 1, a * 2);
    }
  });
}

function drawMissingNotes(g, st, t, top, cw, c) {
  const y = top + 18, h = LANE - 22;
  g.strokeStyle = c.bad; g.fillStyle = c.bad;
  for (const n of t.notes) {
    const x = xOf(st, n.t), w = Math.max(3, (n.full ? 1 : n.d) * st.zoom);
    if (x > cw || x + w < KEYS) continue;
    g.globalAlpha *= 0.15; g.fillRect(x, y, w, h); g.globalAlpha /= 0.15;
    g.setLineDash([4, 3]); g.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1); g.setLineDash([]);
  }
}

function drawNoteBars(g, st, t, top, colour, cw) {
  if (!t.notes.length) return;
  let lo = 127, hi = 0;
  for (const n of t.notes) { lo = Math.min(lo, n.p); hi = Math.max(hi, n.p); }
  const span = Math.max(12, hi - lo + 1), rowH = (LANE - 10) / span;
  g.fillStyle = colour;
  for (const n of t.notes) {
    const x = xOf(st, n.t);
    if (x > cw) continue;
    g.fillRect(x, top + 5 + (hi - n.p) * rowH, Math.max(1, n.d * st.zoom - 1), Math.max(2, rowH));
  }
}

export function pianoRoll(canvas, st, c, track) {
  const [g, w, h] = context(canvas);
  g.fillStyle = c.bg; g.fillRect(0, 0, w, h);
  g.font = "10px " + getComputedStyle(canvas).fontFamily;
  g.textBaseline = "middle";
  for (let p = st.pitchTop, y = 0; y < h; p--, y += ROW) {   // rows: black keys darker
    const black = [1, 3, 6, 8, 10].includes(p % 12);
    g.fillStyle = black ? c.panel : c.bg;
    g.fillRect(KEYS, y, w - KEYS, ROW);
    g.fillStyle = black ? "#2a2c31" : "#e8e6e1";   // keys look like keys in either theme
    g.fillRect(0, y, KEYS - 1, ROW - 1);
    if (p % 12 === 0) { g.fillStyle = "#2a2c31"; g.fillText(D.pitchName(p), 4, y + ROW / 2); }
    if (p % 12 === 0 || p % 12 === 5) { g.fillStyle = c.line; g.fillRect(KEYS, y + ROW - 1, w - KEYS, 1); }
  }
  grid(g, st, c, 0, h, w);
  if (!track) return;
  const colour = c.series[st.doc.tracks.indexOf(track) % c.series.length];
  for (const n of track.notes) {
    const x = xOf(st, n.t), y = (st.pitchTop - n.p) * ROW;
    if (x > w || x + n.d * st.zoom < KEYS || y < -ROW || y > h) continue;
    g.globalAlpha = 0.45 + 0.55 * (n.v ?? 0.8);
    g.fillStyle = st.notes.has(n) ? c.accent : colour;
    g.fillRect(x + 0.5, y + 1, Math.max(3, n.d * st.zoom - 1), ROW - 2);
    g.globalAlpha = 1;
  }
  heads(g, st, c, h);
}

// An automation lane (the chosen track's volume, pan, an effect's or a WAM instrument's
// setting over time) in the piano roll's place: points joined as they play (held for a
// step, ramped otherwise), the setting's own value as a dashed line before the first point.
// A range: {key, min, max, base, label(v), ticks: [v...], mid (the line drawn stronger)}.
const PAD = 12;   // px above and below the lane's range

export function laneRange(key, track, extra = null) {
  if (key === "gain") return { key, min: 0, max: 2, base: track.gain, mid: 1, ticks: [0, 0.5, 1, 1.5, 2], label: (v) => `${Math.round(v * 100)}%` };
  if (key === "pan") {
    return { key, min: -1, max: 1, base: track.pan, mid: 0, ticks: [-1, -0.5, 0, 0.5, 1],
      label: (v) => (Math.abs(v) < 0.005 ? "C" : `${v < 0 ? "L" : "R"}${Math.round(Math.abs(v) * 100)}`) };
  }
  if (!extra) return null;
  const { min, max, base, unit = "" } = extra;
  const span = max - min, digits = span >= 100 ? 0 : span >= 2 ? 1 : span >= 0.1 ? 2 : 4;
  return { key, min, max, base, mid: min < 0 && max > 0 ? 0 : null, ticks: [0, 0.25, 0.5, 0.75, 1].map((f) => min + f * span),
    label: (v) => `${(+v).toFixed(digits)}${unit ? " " + unit : ""}` };
}

export const laneY = (h, r, v) => PAD + (1 - (v - r.min) / (r.max - r.min)) * (h - 2 * PAD);
export const laneV = (h, r, y) => {
  const f = 1 - (y - PAD) / Math.max(1, h - 2 * PAD);
  return Math.min(r.max, Math.max(r.min, r.min + f * (r.max - r.min)));
};

export function lane(canvas, st, c, track, r) {
  const [g, w, h] = context(canvas);
  g.fillStyle = c.bg; g.fillRect(0, 0, w, h);
  g.fillStyle = c.panel; g.fillRect(0, 0, KEYS, h);
  g.font = "10px " + getComputedStyle(canvas).fontFamily;
  g.textBaseline = "middle";
  for (const v of r.ticks) {
    const y = Math.round(laneY(h, r, v)) + 0.5;
    g.strokeStyle = v === r.mid ? c.strong : c.line;
    g.beginPath(); g.moveTo(KEYS, y); g.lineTo(w, y); g.stroke();
    g.fillStyle = c.muted; g.fillText(r.label(v), 4, y);
  }
  grid(g, st, c, 0, h, w);
  const pts = track.automation?.[r.key]?.points || [];
  const base = r.base;
  const colour = c.series[st.doc.tracks.indexOf(track) % c.series.length];
  g.lineWidth = 2;
  g.strokeStyle = colour;
  g.setLineDash(pts.length ? [4, 4] : []);
  g.beginPath();
  g.moveTo(KEYS, laneY(h, r, base));
  g.lineTo(pts.length ? xOf(st, pts[0].t) : w, laneY(h, r, base));
  g.stroke();
  g.setLineDash([]);
  if (pts.length) {
    g.beginPath();
    g.moveTo(xOf(st, pts[0].t), laneY(h, r, pts[0].v));
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i];
      if (a.c === "step") g.lineTo(xOf(st, b.t), laneY(h, r, a.v));
      g.lineTo(xOf(st, b.t), laneY(h, r, b.v));
    }
    g.lineTo(w, laneY(h, r, pts[pts.length - 1].v));
    g.stroke();
    for (const p of pts) {
      const x = xOf(st, p.t);
      if (x < KEYS - 4 || x > w + 4) continue;
      g.fillStyle = st.point === p ? c.accent : colour;
      g.beginPath(); g.arc(x, laneY(h, r, p.v), 4, 0, Math.PI * 2); g.fill();
    }
  }
  g.lineWidth = 1;
  heads(g, st, c, h);
}
