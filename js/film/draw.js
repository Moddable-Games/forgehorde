// The Video editor's timeline drawing: a ruler in seconds, then one lane per track
// with its clips (a picture's thumbnail, a sound's waveform, a title's words), the
// play head and the film's end. `x0` is the second at the left edge and `zoom`
// pixels per second.
import * as D from "./doc.js";
import * as FX from "../fx/controls.js";

export const RULER = 26;   // px
export const LANE = 52;    // px per track

export function colours(node) {
  const css = getComputedStyle(node);
  const v = (k) => css.getPropertyValue(k).trim();
  return {
    bg: v("--field"), panel: v("--panel"), line: v("--line"), strong: v("--line-strong"),
    text: v("--text"), muted: v("--muted"), accent: v("--accent"), soft: v("--accent-soft"), cool: v("--cool"),
    series: [1, 2, 3, 4, 5, 6].map((i) => v(`--series-${i}`)),
  };
}

export const TYPE_COLOUR = { video: 0, image: 1, text: 2, audio: 3 };

export const xOf = (st, t) => (t - st.x0) * st.zoom;
export const tOf = (st, x) => st.x0 + x / st.zoom;

// Ruler step in seconds for the zoom: labels at least 60 px apart.
export function step(zoom) {
  for (const s of [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300]) if (s * zoom >= 60) return s;
  return 600;
}

function context(canvas) {
  const g = canvas.getContext("2d"), dpr = canvas.dpr || 1;
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return [g, canvas.width / dpr, canvas.height / dpr];
}

export function timeline(canvas, st, c) {
  const [g, w, h] = context(canvas), doc = st.doc;
  g.fillStyle = c.bg; g.fillRect(0, 0, w, h);
  g.font = "11px " + getComputedStyle(canvas).fontFamily;
  // ruler
  g.fillStyle = c.panel; g.fillRect(0, 0, w, RULER);
  const sp = step(st.zoom);
  g.textBaseline = "middle";
  for (let t = Math.max(0, Math.floor(st.x0 / sp) * sp); xOf(st, t) < w; t += sp) {
    const x = Math.round(xOf(st, t)) + 0.5;
    g.fillStyle = c.strong; g.fillRect(x, RULER - 7, 1, 7);
    g.fillStyle = c.line; g.fillRect(x, RULER, 1, h - RULER);
    g.fillStyle = c.muted; g.fillText(D.clock(t).replace(/\.00$/, ""), x + 3, RULER / 2 - 2);
  }
  // beats, when the film has a tempo: a faint line each beat, a stronger one each bar (4 beats),
  // thinned out when they would be closer than 6 px
  if (doc.bpm) {
    const beat = 60 / doc.bpm, b0 = doc.beat0 || 0;
    let every = 1;
    while (beat * every * st.zoom < 6) every *= 2;
    const first = Math.ceil((st.x0 - b0) / (beat * every)) * every;
    for (let n = Math.max(0, first); ; n += every) {
      const x = Math.round(xOf(st, b0 + n * beat)) + 0.5;
      if (x > w) break;
      g.globalAlpha = n % 4 === 0 ? 0.5 : 0.22;
      g.fillStyle = c.cool; g.fillRect(x, RULER - (n % 4 === 0 ? 5 : 3), 1, n % 4 === 0 ? 5 : 3);
      g.fillStyle = c.line; g.fillRect(x, RULER, 1, h - RULER);
    }
    g.globalAlpha = 1;
  }
  // past the film's end
  const end = xOf(st, doc.length);
  if (end < w) { g.fillStyle = "rgba(0,0,0,0.28)"; g.fillRect(Math.max(0, end), RULER, w - end, h - RULER); }
  doc.tracks.forEach((t, i) => {
    const top = RULER + i * LANE;
    if (st.track === t.id) { g.fillStyle = c.soft; g.fillRect(0, top, w, LANE); }
    g.fillStyle = c.line; g.fillRect(0, top + LANE - 1, w, 1);
    g.globalAlpha = t.hidden || t.mute ? 0.35 : 1;
    for (const clip of t.clips) drawClip(g, st, c, clip, top, w);
    g.globalAlpha = 1;
  });
  // play head
  const x = Math.round(xOf(st, st.time));
  if (x >= 0 && x <= w) {
    g.fillStyle = c.accent;
    g.fillRect(x - 1, 0, 2, h);
    g.beginPath(); g.moveTo(x - 6, 0); g.lineTo(x + 6, 0); g.lineTo(x, 8); g.closePath(); g.fill();
  }
  if (st.snapLine !== null && st.snapLine !== undefined) {
    g.fillStyle = c.cool; g.fillRect(Math.round(xOf(st, st.snapLine)), RULER, 1, h - RULER);
  }
}

function drawClip(g, st, c, clip, top, cw) {
  const x = xOf(st, clip.at), w = clip.length * st.zoom, y = top + 4, h = LANE - 8;
  if (x > cw || x + w < 0) return;
  const colour = c.series[TYPE_COLOUR[clip.type] % c.series.length];
  const on = st.clip === clip.id;
  g.save();
  g.beginPath(); g.rect(x, y, w, h); g.clip();
  g.fillStyle = colour + "40"; g.fillRect(x, y, w, h);
  if (clip.type === "image") {
    const img = st.engine.image(clip.src);
    if (img) {
      const tw = (h * img.naturalWidth) / img.naturalHeight;
      for (let px = x; px < Math.min(x + w, cw); px += tw * 3) g.drawImage(img, px, y, tw, h);
    }
  } else if (clip.type === "audio") {
    const s = st.engine.loaded.get(clip.src);
    if (s) {
      g.fillStyle = colour;
      const mid = y + h / 2 + 6, from = Math.max(x, 0), to = Math.min(x + w, cw);
      for (let px = from; px < to; px++) {
        const i = Math.floor((clip.offset + (px - x) / st.zoom) * s.peaks.rate);
        const a = Math.max(0.5, (s.peaks[i] || 0) * (h / 2 - 8));
        g.fillRect(px, mid - a, 1, a * 2);
      }
    }
  } else if (clip.type === "video") {
    g.fillStyle = colour + "70";
    for (let px = x + 4; px < Math.min(x + w, cw); px += 14) g.fillRect(px, y + h - 7, 8, 4);
  }
  // fades as ramps
  g.fillStyle = "rgba(0,0,0,0.35)";
  if (clip.fade_in > 0) { g.beginPath(); g.moveTo(x, y); g.lineTo(x + clip.fade_in * st.zoom, y); g.lineTo(x, y + h); g.fill(); }
  if (clip.fade_out > 0) { g.beginPath(); g.moveTo(x + w, y); g.lineTo(x + w - clip.fade_out * st.zoom, y); g.lineTo(x + w, y + h); g.fill(); }
  // keys of animated effect settings, as small diamonds along the bottom
  if (clip.keys?.length) {
    g.fillStyle = c.text;
    for (const k of clip.keys) {
      const kx = x + k.t * st.zoom, ky = y + h - 7;
      g.beginPath(); g.moveTo(kx, ky - 4); g.lineTo(kx + 4, ky); g.lineTo(kx, ky + 4); g.lineTo(kx - 4, ky); g.closePath(); g.fill();
    }
  }
  // movement points in between, as hollow diamonds along the top
  if (clip.path?.length) {
    g.strokeStyle = c.text;
    g.lineWidth = 1.5;
    for (const q of clip.path) {
      if (q.t <= 0 || q.t >= clip.length) continue;
      const kx = x + q.t * st.zoom, ky = y + 7;
      g.beginPath(); g.moveTo(kx, ky - 4); g.lineTo(kx + 4, ky); g.lineTo(kx, ky + 4); g.lineTo(kx - 4, ky); g.closePath(); g.stroke();
    }
  }
  // label
  const label = clip.type === "text" ? `T  ${clip.text.split("\n")[0]}` : clip.type === "effect" || clip.type === "transition" ? `${FX.KINDS[FX.kindOf(clip.plugin)].short}  ${clip.plugin.split("/").pop()}${clip.keys?.length ? "  (animated)" : ""}` : D.nameOf(clip.src);
  g.font = "11px " + getComputedStyle(g.canvas).fontFamily;
  const tw = g.measureText(label).width + 8;
  g.fillStyle = c.panel + "d0"; g.fillRect(Math.max(x, 0) + 3, y + 3, Math.min(tw, w - 6), 15);
  g.fillStyle = c.text; g.textBaseline = "middle";
  g.fillText(label, Math.max(x, 0) + 7, y + 11);
  g.restore();
  g.strokeStyle = on ? c.accent : colour;
  g.lineWidth = on ? 2 : 1;
  g.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
  g.lineWidth = 1;
  if (on) {   // trim handles
    g.fillStyle = c.accent;
    g.fillRect(x, y, 4, h); g.fillRect(x + w - 4, y, 4, h);
  }
}
