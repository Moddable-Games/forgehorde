// The Video editor's picture and sound: draws a film at any second onto a canvas
// (pictures, videos and text, back track first, each clip moved, scaled and faded by
// its movement), plays it with its sounds through Web Audio, and records it in real
// time to a WebM (the canvas's stream plus the mix).
import * as Panels from "./panels.js";
import * as D from "./doc.js";
import * as K from "../fx/keys.js";
import * as ISF from "../fx/isf.js";
import * as M from "../fx/mods.js";
import * as Sound from "../fx/sound.js";
import { sidechain } from "../audio/engine.js";

export class Engine {
  constructor() {
    this.images = new Map();   // src -> HTMLImageElement (decoded)
    this.videos = new Map();   // clip id -> HTMLVideoElement (each clip its own, so two cuts of one video play apart)
    this.sounds = new Map();   // src -> Promise<{buffer, peaks}>
    this.loaded = new Map();   // src -> {buffer, peaks}
    this.ctx = null;
    this.play = null;          // {t0, from, nodes, out} while playing
    this.onChange = null;      // called when media arrives (redraw)
  }

  audio() {
    if (!this.ctx) this.ctx = new AudioContext();
    return this.ctx;
  }

  // ---- media ---------------------------------------------------------------------
  image(src) {
    let img = this.images.get(src);
    if (!img) {
      img = new Image();
      img.decoding = "async";
      img.onload = () => this.onChange?.();
      img.onerror = () => { img.failed = true; this.onChange?.(); };
      img.src = D.url(src);
      this.images.set(src, img);
    }
    return img.complete && img.naturalWidth ? img : null;
  }

  video(clip) {
    let v = this.videos.get(clip.id);
    if (!v || v.dataset.src !== clip.src) {
      v = document.createElement("video");
      v.muted = true;            // a video's own sound is not used; sounds go on audio tracks
      v.playsInline = true;
      v.preload = "auto";
      v.crossOrigin = "use-credentials";
      v.dataset.src = clip.src;
      v.src = D.url(clip.src);
      v.addEventListener("loadeddata", () => this.onChange?.());
      v.addEventListener("seeked", () => { if (!this.play) this.onChange?.(); });
      this.videos.set(clip.id, v);
    }
    return v;
  }

  sound(src) {
    if (!this.sounds.has(src)) {
      const ctx = this.audio();
      this.sounds.set(src, fetch(D.url(src), { credentials: "same-origin" })
        .then((r) => { if (!r.ok) throw new Error(`could not fetch ${src} (${r.status})`); return r.arrayBuffer(); })
        .then((b) => ctx.decodeAudioData(b))
        .then((buffer) => { const s = { buffer, peaks: peaks(buffer) }; this.loaded.set(src, s); this.onChange?.(); return s; })
        .catch((e) => { this.sounds.delete(src); throw e; }));
    }
    return this.sounds.get(src);
  }

  loadAll(doc, onError) {
    for (const t of doc.tracks) for (const c of t.clips) {
      if (c.type === "image") this.image(c.src);
      else if (c.type === "video") this.video(c);
      else if (c.type === "audio") this.sound(c.src).catch((e) => onError?.(e));
    }
  }

  // Seconds into a video clip's file at film time t.
  static videoTime(c, v, t) {
    let at = c.offset + (t - c.at) * (c.rate || 1);
    const dur = v.duration;
    if (c.loop && dur > 0 && isFinite(dur)) at = c.offset + ((at - c.offset) % Math.max(0.05, dur - c.offset));
    return Math.max(0, isFinite(dur) && dur > 0 ? Math.min(at, dur - 0.01) : at);
  }

  // ---- drawing ---------------------------------------------------------------------
  // The frame at second t. `boxes` (optional array) gets each drawn clip's corners in
  // frame pixels, front clip last, so the preview can pick and drag what is under the pointer.
  // `top`: draw only the tracks from this one down (a transition draws what is under it).
  draw(g, doc, t, boxes, top = 0) {
    const W = doc.width, H = doc.height;
    g.save();
    g.fillStyle = doc.background || "#000";
    g.fillRect(0, 0, W, H);
    const visual = doc.tracks.filter((tr) => tr.kind === "visual" && !tr.hidden);
    for (let i = visual.length - 1; i >= top; i--) {
      for (const c of visual[i].clips) {
        if (!D.covers(c, t)) continue;
        if (c.type === "transition") this.drawTransition(g, doc, c, t, i);
        else this.drawClip(g, doc, c, t, boxes);
      }
    }
    g.restore();
  }

  // An ISF transition across a cut on the tracks below it: the picture from just before
  // the clip's middle (held) into the live picture after it, or the live picture into the
  // one just after the middle (held), with progress 0 to 1 over the clip. Held frames do
  // not move videos (they show the frame the video is on).
  drawTransition(g, doc, c, t, index) {
    const W = g.canvas.width, H = g.canvas.height, cut = c.at + c.length / 2, step = 1 / (doc.fps || 30);
    const pad = (k) => {
      const key = `${index}:${k}`;
      let cv = (this.scratch ||= new Map()).get(key);
      if (!cv) { cv = document.createElement("canvas"); this.scratch.set(key, cv); }
      if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
      return cv;
    };
    const from = pad("from"), to = pad("to");
    const held = (cv, when) => { const was = this.hold; this.hold = true; this.draw(cv.getContext("2d"), doc, when, null, index + 1); this.hold = was; };
    if (t < cut) { this.draw(from.getContext("2d"), doc, t, null, index + 1); held(to, cut); }
    else { held(from, cut - step); this.draw(to.getContext("2d"), doc, t, null, index + 1); }
    const progress = Math.min(1, Math.max(0, (t - c.at) / c.length));
    const out = ISF.apply(c.plugin, { ...M.apply(K.paramsAt(c, c.plugin, t - c.at), c, c.plugin, doc, t, this.loaded), progress }, { startImage: from, endImage: to }, t, W, H);
    g.save();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(out || (progress < 0.5 ? from : to), 0, 0, W, H);   // a plain cut while the effect loads
    g.restore();
  }

  drawClip(g, doc, c, t, boxes) {
    const W = doc.width, H = doc.height, m = D.stateAt(c, t);
    if (m.opacity <= 0.001) return;
    let w, h, paint;
    if (c.type === "image" || c.type === "video") {
      const media = c.type === "image" ? this.image(c.src) : this.video(c);
      if (!media) return;
      const iw = media.naturalWidth || media.videoWidth, ih = media.naturalHeight || media.videoHeight;
      if (!iw || !ih) return;
      if (c.type === "video" && !this.play && !this.hold) {
        const want = Engine.videoTime(c, media, t);
        if (Math.abs(media.currentTime - want) > 0.02 && !media.seeking) media.currentTime = want;
      }
      // A panel clip fits its picture to its own box (comic-book layouts), not the frame.
      const bw = c.panel ? c.panel.w : W, bh = c.panel ? c.panel.h : H;
      const fit = c.fit === "contain" ? Math.min(bw / iw, bh / ih) : c.fit === "none" ? 1 : Math.max(bw / iw, bh / ih);
      w = iw * fit; h = ih * fit;
      paint = () => g.drawImage(media, -w / 2, -h / 2, w, h);
    } else if (c.type === "text") {
      g.font = `${c.weight} ${c.size}px ${c.font}`;
      if ("letterSpacing" in g) g.letterSpacing = `${c.spacing || 0}px`;
      const lines = String(c.text).split("\n");
      const lh = c.size * 1.12;
      w = Math.max(1, ...lines.map((l) => g.measureText(l).width));
      h = lh * lines.length;
      paint = () => {
        g.fillStyle = c.colour;
        g.textBaseline = "middle";
        g.textAlign = c.align;
        if (c.shadow) { g.shadowColor = "rgba(0,0,0,0.55)"; g.shadowBlur = c.size * 0.25; g.shadowOffsetY = c.size * 0.04; }
        const x = c.align === "left" ? -w / 2 : c.align === "right" ? w / 2 : 0;
        if (c.box) {   // a band behind the words, so they read over any picture
          const pad = c.box.pad ?? c.size * 0.45;
          g.save();
          g.fillStyle = c.box.colour || "rgba(0,0,0,0.72)";
          g.beginPath();
          g.roundRect(-w / 2 - pad, -h / 2 - pad * 0.6, w + pad * 2, h + pad * 1.2, c.box.radius ?? pad * 0.5);
          g.fill();
          g.restore();
        }
        lines.forEach((l, i) => g.fillText(l, x, -h / 2 + lh * (i + 0.5)));
      };
    } else if (c.type === "effect") {
      // everything drawn so far (the tracks below) goes through the effect; the result
      // replaces it, mixed by the clip's opacity. Time is the film's, so an effect runs on
      // smoothly across cuts and renders the same every time.
      const out = ISF.apply(c.plugin, M.apply(K.paramsAt(c, c.plugin, t - c.at), c, c.plugin, doc, t, this.loaded), g.canvas, t, g.canvas.width, g.canvas.height,
        ISF.hears(c.plugin) ? Sound.heard(doc, t, this.loaded, c.sound) : null);
      if (!out) return;
      g.save();
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalAlpha = Math.min(1, m.opacity);
      g.drawImage(out, 0, 0, g.canvas.width, g.canvas.height);
      g.restore();
      return;
    } else return;
    const P = c.panel;
    if (P) {   // the panel: its box clips the picture, which moves and zooms inside it
      if (boxes) boxes.push({ clip: c, x: P.x, y: P.y, w: P.w, h: P.h });
      const pop = Panels.popScale(t - c.at, c.length, P.pop);
      if (pop <= 0) return;
      g.save();
      g.translate(P.x + P.w / 2, P.y + P.h / 2);
      g.scale(pop, pop);
      g.translate(-P.x - P.w / 2, -P.y - P.h / 2);
      g.save();
      g.globalAlpha = Math.min(1, m.opacity);
      g.fillStyle = P.fill || "#05070f";
      g.fillRect(P.x, P.y, P.w, P.h);
      g.beginPath(); g.rect(P.x, P.y, P.w, P.h); g.clip();
      g.translate(P.x + P.w / 2 + m.x, P.y + P.h / 2 + m.y);
      g.rotate((m.rotate * Math.PI) / 180);
      g.scale(m.scale, m.scale);
      paint();
      g.restore();
      if (P.border !== 0) {
        g.save();
        g.globalAlpha = Math.min(1, m.opacity);
        g.lineWidth = P.border ?? 8;
        g.strokeStyle = P.colour || "#f2f0ff";
        g.strokeRect(P.x, P.y, P.w, P.h);
        g.restore();
      }
      g.restore();
      return;
    }
    g.save();
    g.globalAlpha = Math.min(1, m.opacity);
    if (c.blend && c.blend !== "normal") g.globalCompositeOperation = c.blend;
    g.translate(W / 2 + m.x, H / 2 + m.y);
    g.rotate((m.rotate * Math.PI) / 180);
    g.scale(m.scale, m.scale);
    paint();
    g.restore();
    if (boxes) {
      const half = [w / 2 * m.scale, h / 2 * m.scale];
      boxes.push({ clip: c, x: W / 2 + m.x - half[0], y: H / 2 + m.y - half[1], w: half[0] * 2, h: half[1] * 2 });
    }
  }

  // ---- playback ----------------------------------------------------------------------
  // Plays from second `from`; `out` is where sound goes (the speakers, or a recorder too).
  start(doc, from, extraOut = null) {
    this.stop();
    const ctx = this.audio();
    ctx.resume();
    const t0 = ctx.currentTime + 0.08;
    const nodes = schedule(ctx, [ctx.destination, extraOut].filter(Boolean), doc, this.loaded, from, t0);
    this.play = { t0, from, nodes, doc };
    for (const tr of doc.tracks) {
      if (tr.kind !== "visual") continue;
      for (const c of tr.clips) if (c.type === "video") {
        const v = this.video(c);
        v.playbackRate = c.rate || 1;
      }
    }
    return this.play;
  }

  stop() {
    const p = this.play;
    if (!p) return;
    for (const n of p.nodes) { try { n.stop?.(); n.disconnect(); } catch { /* done */ } }
    for (const v of this.videos.values()) v.pause();
    this.play = null;
  }

  // Film second now, while playing; keeps playing videos in step with the clock.
  now() {
    const p = this.play;
    if (!p) return null;
    const t = p.from + Math.max(0, this.ctx.currentTime - p.t0);
    for (const tr of p.doc.tracks) {
      if (tr.kind !== "visual" || tr.hidden) continue;
      for (const c of tr.clips) {
        if (c.type !== "video") continue;
        const v = this.video(c);
        if (D.covers(c, t)) {
          const want = Engine.videoTime(c, v, t);
          if (Math.abs(v.currentTime - want) > 0.15) v.currentTime = want;
          if (v.paused) v.play().catch(() => {});
        } else if (!v.paused) v.pause();
      }
    }
    return t;
  }

  // Real-time recording of the whole film to a WebM Blob; onTick(second) while it runs.
  async record(doc, canvas, onTick) {
    const ctx = this.audio();
    await ctx.resume();
    const out = ctx.createMediaStreamDestination();
    const stream = new MediaStream([...canvas.captureStream(doc.fps).getVideoTracks(), ...out.stream.getAudioTracks()]);
    const type = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"].find((x) => MediaRecorder.isTypeSupported(x));
    const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 12_000_000 });
    const chunks = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const done = new Promise((ok) => { rec.onstop = ok; });
    const g = canvas.getContext("2d");
    // first frames ready before the clock starts
    for (const tr of doc.tracks) for (const c of tr.clips) if (c.type === "video" && D.covers(c, 0)) {
      const v = this.video(c); v.currentTime = Engine.videoTime(c, v, 0);
    }
    await new Promise((ok) => setTimeout(ok, 300));
    rec.start(250);
    this.start(doc, 0, out);
    await new Promise((ok) => {
      const tick = () => {
        const t = this.now();
        if (t === null || t >= doc.length) { ok(); return; }
        this.draw(g, doc, t);
        onTick?.(t);
        requestAnimationFrame(tick);
      };
      tick();
    });
    this.stop();
    rec.stop();
    await done;
    return new Blob(chunks, { type: "video/webm" });
  }
}

// Every audible sound clip from second `from`, starting at context time `when`. Each sound
// track plays through its own bus, so it can duck under another (tr.duck, as in the Audio
// editor: a voice-over pulls the music down).
export function schedule(ctx, outs, doc, loaded, from, when) {
  const nodes = [], buses = new Map();
  for (const tr of doc.tracks) {
    if (tr.kind !== "audio" || tr.mute) continue;
    const bus = ctx.createGain();
    for (const o of outs) bus.connect(o);
    buses.set(tr.id, bus);
    nodes.push(bus);
    for (const c of tr.clips) {
      const s = loaded.get(c.src);
      const end = c.at + c.length;
      if (!s || end <= from) continue;
      const a = Math.max(c.at, from);
      const src = ctx.createBufferSource();
      src.buffer = s.buffer;
      const gain = ctx.createGain();
      const start = when + (a - from), stop = when + (end - from);
      const level = c.gain ?? 1;
      gain.gain.setValueAtTime(level, start);
      if (c.fade_in > 0) {
        const into = a - c.at;
        gain.gain.setValueAtTime(level * Math.min(1, into / c.fade_in), start);
        if (into < c.fade_in) gain.gain.linearRampToValueAtTime(level, start + (c.fade_in - into));
      }
      if (c.fade_out > 0) {
        const fadeAt = Math.max(start, stop - c.fade_out);
        gain.gain.setValueAtTime(level, fadeAt);
        gain.gain.linearRampToValueAtTime(0, stop);
      }
      src.connect(gain).connect(bus);
      src.start(start, c.offset + (a - c.at), end - a);
      nodes.push(src, gain);
    }
  }
  for (const tr of doc.tracks) {
    const bus = buses.get(tr.id), tap = buses.get(tr.duck?.under);
    if (bus && tap && tap !== bus) nodes.push(...sidechain(ctx, tap, bus.gain, tr.duck));
  }
  return nodes;
}

function peaks(buffer, perSecond = 50) {
  const step = Math.max(1, Math.floor(buffer.sampleRate / perSecond));
  const n = Math.ceil(buffer.length / step);
  const out = new Float32Array(n);
  for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
    const d = buffer.getChannelData(ch);
    for (let i = 0; i < n; i++) {
      let m = 0;
      for (let j = i * step, e = Math.min(d.length, j + step); j < e; j += 4) m = Math.max(m, Math.abs(d[j]));
      out[i] = Math.max(out[i], m);
    }
  }
  out.rate = buffer.sampleRate / step;
  return out;
}
