// The film rendered as fast as the machine can draw it, not in real time: every frame is
// drawn in turn (videos seeked to it first) and encoded with WebCodecs, the sound mixed
// offline at once, both written as a WebM (webm.js). The same frames every time, at any
// speed, so a 2-minute film of pictures renders in seconds; one heavy with video takes as
// long as its seeks. Falls back to the real-time recorder where WebCodecs is missing.
import * as D from "./doc.js";
import * as ISF from "../fx/isf.js";
import * as Loud from "../audio/loudness.js";
import { schedule } from "./engine.js";
import { write, opusHead } from "./webm.js";

const RATE = 48000;            // Opus works at 48 kHz
const KEY_EVERY = 2;           // seconds between video key frames
const QUEUE = 6;               // encoder backlog before drawing waits

export const supported = () => typeof VideoEncoder === "function" && typeof AudioEncoder === "function";

async function videoCodec(doc) {
  const base = { width: doc.width, height: doc.height, framerate: doc.fps, latencyMode: "quality",
    bitrate: Math.round(doc.width * doc.height * doc.fps * 0.25) };
  for (const [codec, id] of [["vp09.00.10.08", "V_VP9"], ["vp8", "V_VP8"]]) {
    const config = { ...base, codec };
    if ((await VideoEncoder.isConfigSupported(config)).supported) return { config, id };
  }
  throw new Error("this browser cannot encode VP9 or VP8 video");
}

// Everything the frames need, loaded before the first one: pictures decoded, videos ready
// to seek, effects compiled, fonts in.
export async function ready(engine, doc) {
  // effects bind their pictures and settings by the catalogue's description of them: without
  // it a transition samples empty pictures (black)
  if (doc.tracks.some((t) => t.clips.some((c) => c.plugin))) await ISF.catalogue();
  const waits = [document.fonts?.ready];
  for (const t of doc.tracks) for (const c of t.clips) {
    if (c.type === "image") waits.push(new Promise((ok) => {
      const check = () => { const img = engine.images.get(c.src); if (engine.image(c.src) || img?.failed) ok(); else setTimeout(check, 50); };
      check();
    }));
    else if (c.type === "video") {
      const v = engine.video(c);
      if (v.readyState < 2) waits.push(new Promise((ok) => { v.addEventListener("loadeddata", ok, { once: true }); v.addEventListener("error", ok, { once: true }); }));
    } else if (c.plugin) waits.push(ISF.prepare(c.plugin).catch(() => false));
    else if (c.type === "audio") waits.push(engine.sound(c.src).catch(() => null));
  }
  await Promise.all(waits);
}

function seek(v, at) {
  if (Math.abs(v.currentTime - at) < 0.001 && !v.seeking) return null;
  return new Promise((ok) => {
    const done = () => { clearTimeout(timer); ok(); };
    const timer = setTimeout(done, 2000);   // a seek that never reports: draw what is there
    v.addEventListener("seeked", done, { once: true });
    v.currentTime = at;
  });
}

// Every video on screen at second t moved to its frame. A transition also shows a held
// picture from its cut: videos there that are not on screen at t are moved to the cut.
export async function seekAll(engine, doc, t) {
  const want = new Map();   // clip -> its second
  const visual = doc.tracks.filter((tr) => tr.kind === "visual" && !tr.hidden);
  visual.forEach((tr, i) => {
    for (const c of tr.clips) {
      if (c.type === "video" && D.covers(c, t)) want.set(c, t);
      if (c.type !== "transition" || !D.covers(c, t)) continue;
      const cut = c.at + c.length / 2, held = t < cut ? cut : cut - 1 / doc.fps;
      for (const below of visual.slice(i + 1)) for (const v of below.clips) {
        if (v.type === "video" && D.covers(v, held) && !want.has(v)) want.set(v, held);
      }
    }
  });
  const waits = [];
  for (const [c, at] of want) {
    const v = engine.video(c);
    if (v.readyState >= 1) waits.push(seek(v, engine.constructor.videoTime(c, v, at)));
  }
  await Promise.all(waits.filter(Boolean));
}

// The sound, mixed offline (and brought to the film's loudness target, if it has one).
async function mix(engine, doc) {
  const off = new OfflineAudioContext(2, Math.ceil(doc.length * RATE), RATE);
  schedule(off, [off.destination], doc, engine.loaded, 0, 0);
  const buffer = await off.startRendering();
  const loudness = doc.master?.lufs ? Loud.normalise(buffer, doc.master.lufs) : { after: Loud.measure(buffer) };
  return { buffer, loudness };
}

async function encodeAudio(buffer) {
  const chunks = [];
  let head = null, failed = null;
  const enc = new AudioEncoder({
    output: (chunk, meta) => {
      if (meta?.decoderConfig?.description && !head) head = new Uint8Array(meta.decoderConfig.description);
      const data = new Uint8Array(chunk.byteLength);
      chunk.copyTo(data);
      chunks.push({ t: chunk.timestamp / 1000, data });
    },
    error: (e) => { failed = e; },
  });
  enc.configure({ codec: "opus", sampleRate: RATE, numberOfChannels: 2, bitrate: 192000 });
  const step = RATE;   // one second of sound per AudioData
  const L = buffer.getChannelData(0), R = buffer.getChannelData(1);
  for (let at = 0; at < buffer.length; at += step) {
    const n = Math.min(step, buffer.length - at);
    const planes = new Float32Array(n * 2);
    planes.set(L.subarray(at, at + n), 0);
    planes.set(R.subarray(at, at + n), n);
    const data = new AudioData({ format: "f32-planar", sampleRate: RATE, numberOfFrames: n, numberOfChannels: 2,
      timestamp: Math.round((at / RATE) * 1e6), data: planes });
    enc.encode(data);
    data.close();
  }
  await enc.flush();
  enc.close();
  if (failed) throw failed;
  return { rate: RATE, channels: 2, head: head || opusHead(2, RATE), chunks };
}

// The film as a WebM Blob. onTick(second) after each frame; `signal` (AbortSignal) stops it.
// Returns {blob, loudness, frames, seconds}.
export async function exportFilm(engine, doc, onTick, signal) {
  const started = performance.now();
  await ready(engine, doc);
  const { config, id } = await videoCodec(doc);
  const canvas = document.createElement("canvas");   // a real canvas: effects take it as their picture
  canvas.width = doc.width;
  canvas.height = doc.height;
  const g = canvas.getContext("2d");
  const chunks = [];
  let failed = null;
  const enc = new VideoEncoder({
    output: (chunk) => {
      const data = new Uint8Array(chunk.byteLength);
      chunk.copyTo(data);
      chunks.push({ t: chunk.timestamp / 1000, key: chunk.type === "key", data });
    },
    error: (e) => { failed = e; },
  });
  enc.configure(config);
  const frames = Math.max(1, Math.round(doc.length * doc.fps));
  engine.hold = true;   // frames are seeked here, not by the drawing
  try {
    for (let i = 0; i < frames; i++) {
      if (signal?.aborted) throw new Error("Render stopped.");
      if (failed) throw failed;
      const t = i / doc.fps;
      await seekAll(engine, doc, t);
      engine.draw(g, doc, t);
      const frame = new VideoFrame(canvas, { timestamp: Math.round((i * 1e6) / doc.fps), duration: Math.round(1e6 / doc.fps) });
      enc.encode(frame, { keyFrame: i % Math.round(doc.fps * KEY_EVERY) === 0 });
      frame.close();
      while (enc.encodeQueueSize > QUEUE) await new Promise((ok) => setTimeout(ok, 2));
      if (i % 3 === 0) { onTick?.(t); await new Promise((ok) => setTimeout(ok, 0)); }   // let the page draw its progress
    }
    await enc.flush();
  } finally {
    engine.hold = false;
    enc.close?.();
  }
  if (failed) throw failed;
  const hasSound = doc.tracks.some((t) => t.kind === "audio" && !t.mute && t.clips.length);
  const sound = hasSound ? await mix(engine, doc) : null;
  const audio = sound ? await encodeAudio(sound.buffer) : null;
  const blob = write({ video: { codec: id, width: doc.width, height: doc.height, chunks }, audio, duration: doc.length * 1000 });
  return { blob, loudness: sound?.loudness || null, frames, seconds: (performance.now() - started) / 1000 };
}

// What the limiter did, sent along with the render so its checks can say so.
export const limiterQuery = (l) => (l?.limited ? `?limiter_db=${l.reduction.toFixed(2)}&limiter_share=${l.share.toFixed(4)}` : "");
