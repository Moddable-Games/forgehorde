// The Audio editor's song: what server/forge/songs.py stores, plus helpers for beats,
// seconds and sound references. Times on the grid are beats (4 to a bar); clip offsets
// and lengths are seconds of the sound, so a clip keeps its sound when the tempo moves.

export const BEATS_PER_BAR = 4;
export const SYNTH = { wave: "sawtooth", attack: 0.01, release: 0.25, cutoff: 3200 };

export function uid() {
  return Math.random().toString(36).slice(2, 10);
}

export function blank() {
  return { id: null, name: "Untitled song", bpm: 120, bars: 16, loop: null, tracks: [], rev: 0 };
}

export function fromJson(d) {
  return {
    ...blank(), ...d,
    tracks: (d.tracks || []).map((t) => ({
      gain: 1, pan: 0, mute: false, solo: false, clips: [], notes: [], effects: [], effectsOn: true, ...t,
      synth: t.kind === "notes" ? { ...SYNTH, ...(t.synth || {}) } : undefined,
    })),
  };
}

export function toJson(doc) {
  const { id, name, bpm, bars, loop, tracks, lmms, master } = doc;
  const out = { id, name, bpm, bars, loop, tracks: JSON.parse(JSON.stringify(tracks)) };
  if (master) out.master = { ...master };
  if (lmms) out.lmms = JSON.parse(JSON.stringify(lmms));
  return out;
}

// A fingerprint of what shapes a track's sound (not its volume, pan, mute or solo): a
// stem LMMS rendered from an older fingerprint is out of date.
// What a WAM render holds: the notes, the instrument's settings and its setting lanes. Effects play live over
// it, so changing them does not make the render out of date.
export function wamRenderOf(t) {
  const lanes = Object.entries(t.automation || {}).filter(([k]) => k.startsWith("wam:"));
  const text = JSON.stringify({ notes: t.notes, wam: t.wam ? [t.wam.plugin, t.wam.state] : null, ...(lanes.length ? { lanes } : {}) });
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return "w" + (h >>> 0).toString(16);
}

export function soundOf(t) {
  const { notes, clips, sampler, synth, effects, effectsOn, chord, arp, automation } = t;
  const wam = t.wam ? [t.wam.plugin, t.wam.state] : undefined;   // undefined leaves older fingerprints as they were
  const text = JSON.stringify({ notes, clips, sampler, synth, effects, effectsOn, chord, arp, automation, wam });
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return (h >>> 0).toString(16);
}

// What makes a track's sound, so the editor can show it: "audio" (clips of recorded
// sound), "sample" (notes play one sample, LMMS's sample player), "lmms" (notes play keys
// LMMS recorded from one of its instruments), "kit" (a sample per key not made by LMMS:
// drum hits cut from a stem), "synth" (the editor's own synth) or
// "missing" (notes meant to play a sample that has not been found).
export function sourceOf(t) {
  if (t.kind === "audio") {
    const lost = (t.clips || []).filter((c) => !c.src && c.orig).length;
    return lost ? { kind: "missing", label: `${lost} missing`, short: "Missing" } : { kind: "audio", label: "audio", short: "Audio" };
  }
  const sm = t.sampler;
  if (!sm || sm.off) return { kind: "synth", label: "synth", short: "Synth" };
  if (t.wam && Object.keys(sm.keys || {}).length) return { kind: "lmms", label: t.wam.label || t.wam.plugin, short: "WAM" };
  // a sample per key that LMMS did not make: a kit (a song made from a sound plays each drum with a hit cut from its stem)
  if (Object.keys(sm.keys || {}).length && !sm.baked && !t.lmms) return { kind: "kit", label: "a sample per key", short: "Samples" };
  if (Object.keys(sm.keys || {}).length) return { kind: "lmms", label: `LMMS ${t.lmms?.instrument || "instrument"}`, short: "LMMS synth" };
  if (sm.src) return { kind: "sample", label: "sample", short: "Sample" };
  if (sm.orig) return { kind: "missing", label: "missing sample", short: "Missing" };
  return { kind: "synth", label: "synth", short: "Synth" };
}

// Samples a song names but has not found yet: [{orig, tracks}].
export function missing(doc) {
  const out = new Map();
  for (const t of doc.tracks) {
    const names = [...(t.clips || []).filter((c) => !c.src && c.orig).map((c) => c.orig),
      ...(t.sampler && !t.sampler.src && t.sampler.orig && !Object.keys(t.sampler.keys || {}).length ? [t.sampler.orig] : [])];
    for (const n of names) out.set(n, [...new Set([...(out.get(n) || []), t.name])]);
  }
  return [...out].map(([orig, tracks]) => ({ orig, tracks }));
}

// "job:<job>/<file>" -> /api/outputs/<job>/<file>; "upload:<id>" -> /api/uploads/<id>
export function url(src) {
  if (src.startsWith("job:")) return "/api/outputs/" + src.slice(4).split("/").map(encodeURIComponent).join("/");
  if (src.startsWith("upload:")) return "/api/uploads/" + encodeURIComponent(src.slice(7));
  throw new Error(`not a sound: ${src}`);
}

export function srcOf(item) {
  return `job:${item.job}/${item.file}`;
}

export const sec = (beats, bpm) => (beats * 60) / bpm;
export const beats = (seconds, bpm) => (seconds * bpm) / 60;

// The last beat anything plays on (at least the song's bars).
export function endBeat(doc) {
  let end = doc.bars * BEATS_PER_BAR;
  for (const t of doc.tracks) {
    for (const c of t.clips || []) end = Math.max(end, c.at + clipBeats(c, doc.bpm));
    for (const n of t.notes || []) end = Math.max(end, n.t + n.d);
  }
  return end;
}

// Which tracks sound: with any track soloed, only soloed ones; never muted ones.
export function audible(doc) {
  const solo = doc.tracks.some((t) => t.solo);
  return doc.tracks.filter((t) => !t.mute && (!solo || t.solo));
}

// The sounds a notes track's sampler plays (none for a synth track).
export function samplerSrcs(t) {
  const sm = t.sampler;
  return sm ? [sm.src, ...Object.values(sm.keys || {})].filter(Boolean) : [];
}

export function addAudioTrack(doc, name, src, seconds, at = 0) {
  const t = { id: uid(), name, kind: "audio", gain: 1, pan: 0, mute: false, solo: false,
    clips: [{ id: uid(), src, at, offset: 0, length: seconds }] };
  doc.tracks.push(t);
  return t;
}

export function addNotesTrack(doc, name, notes = [], index = doc.tracks.length) {
  const t = { id: uid(), name, kind: "notes", gain: 0.6, pan: 0, mute: false, solo: false,
    synth: { ...SYNTH }, notes };
  doc.tracks.splice(index, 0, t);
  return t;
}

// The audio notes tool's notes (seconds into the sound) on the grid, for a clip that
// plays that sound from `clip.offset` starting at beat `clip.at`.
export function notesFromSound(found, clip, bpm) {
  const out = [];
  for (const n of found) {
    if (n.end <= clip.offset || n.start >= clip.offset + clip.length) continue;
    const t = clip.at + beats(Math.max(0, n.start - clip.offset), bpm);
    const d = beats(Math.min(n.end, clip.offset + clip.length) - Math.max(n.start, clip.offset), bpm);
    out.push({ t: round(t), d: Math.max(1 / 16, round(d)), p: n.pitch, v: Math.round(n.velocity * 100) / 100 });
  }
  return out;
}

const round = (x) => Math.round(x * 1000) / 1000;

export const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
export const pitchName = (p) => NAMES[p % 12] + (Math.floor(p / 12) - 1);

// ---- loops ---------------------------------------------------------------------------
// A loop clip repeats part of its sound: `loop` seconds of it from `offset`, for `span`
// beats of the song. `fit` (beats) stretches that part to fill exactly so many beats at the
// song's tempo, so it follows tempo changes; `pitch` "keep" (the default) stretches in time
// only, "follow" plays it faster or slower like a record. A plain clip plays `length`
// seconds of its sound once.

export const clipBeats = (c, bpm) => (c.loop ? c.span : beats(c.length, bpm));

// How fast the sound plays in a clip (1 unless fitted to the tempo).
export const clipRate = (c, bpm) => (c.loop && c.fit ? c.loop / sec(c.fit, bpm) : 1);

// The likeliest number of beats a loop lasts: whole bars (or 1, 2 beats) at a tempo nearest
// the song's, between 60 and 200 BPM. null when the sound is too long or short to be a loop.
export function guessBeats(seconds, bpm) {
  let best = null;
  for (const n of [1, 2, 4, 8, 16, 32, 64]) {
    const tempo = (n * 60) / seconds;
    if (tempo < 60 || tempo > 200) continue;
    const off = Math.abs(Math.log(tempo / bpm));
    if (!best || off < best.off) best = { n, off, tempo };
  }
  return best && best.off < Math.log(1.35) ? best.n : null;
}

// A clip turned into a loop of its current part, repeated to fill `span` beats.
export function makeLoop(c, bpm, fit) {
  c.loop = c.length;
  if (fit) c.fit = fit;
  c.span = c.fit || beats(c.length, bpm);
  c.pitch = c.pitch || "keep";
}

export function unLoop(c, bpm) {
  c.length = Math.min(c.loop, sec(c.span, bpm) * clipRate(c, bpm));
  delete c.loop; delete c.fit; delete c.span; delete c.pitch;
}

// A copy of a clip (a new id), for duplicating and pasting.
export const copyClip = (c, at) => ({ ...JSON.parse(JSON.stringify(c)), id: uid(), at });

// ---- drum machine --------------------------------------------------------------------
// A drum track is a notes track with `drum`: a kit (one row per sound, each a sampler key),
// patterns of 16th steps, and pattern clips placed on the song. Its notes are made from those
// (drumNotes), so it plays, renders and goes to LMMS like any sampled notes track.
//   drum: {kit: [{p, name, sound}], patterns: [{id, name, bars, hits: {"<p>": [velocity per step]}}],
//          clips: [{id, pattern, at, span}], current: pattern id}
export const STEPS_PER_BEAT = 4;
export const KIT = [
  { p: 36, name: "Kick", sound: "kick" }, { p: 38, name: "Snare", sound: "snare" },
  { p: 39, name: "Clap", sound: "clap" }, { p: 42, name: "Closed hat", sound: "hat" },
  { p: 46, name: "Open hat", sound: "openhat" }, { p: 45, name: "Low tom", sound: "tomlow" },
  { p: 48, name: "High tom", sound: "tomhigh" }, { p: 51, name: "Ride", sound: "ride" },
];

export function blankPattern(name, bars = 1) {
  return { id: uid(), name, bars, hits: {} };
}

// A starting beat: four on the floor, snare and clap on 2 and 4, hats on the off-beats.
export function starterPattern() {
  const pt = blankPattern("Pattern 1");
  const row = (p, steps, v = 0.9) => { pt.hits[p] = Array(16).fill(0); for (const i of steps) pt.hits[p][i] = v; };
  row(36, [0, 4, 8, 12]);
  row(38, [4, 12]);
  row(42, [2, 6, 10, 14], 0.6);
  return pt;
}

export function addDrumTrack(doc, name = "Drums", index = doc.tracks.length) {
  const pt = starterPattern();
  const t = { id: uid(), name, kind: "notes", gain: 0.8, pan: 0, mute: false, solo: false, synth: { ...SYNTH }, notes: [],
    sampler: { keys: {}, base: 60, oneshot: true },
    drum: { kit: KIT.map((k) => ({ ...k })), patterns: [pt], clips: [{ id: uid(), pattern: pt.id, at: 0, span: doc.bars * BEATS_PER_BAR }], current: pt.id } };
  t.notes = drumNotes(t);
  doc.tracks.splice(index, 0, t);
  return t;
}

// The notes a drum track's pattern clips play: each clip repeats its pattern over its span.
export function drumNotes(t) {
  const dr = t.drum, out = [];
  const byId = new Map(dr.patterns.map((p) => [p.id, p]));
  for (const c of dr.clips) {
    const pt = byId.get(c.pattern);
    if (!pt) continue;
    const len = pt.bars * BEATS_PER_BAR, steps = len * STEPS_PER_BEAT;
    for (let start = 0; start < c.span - 1e-6; start += len) {
      for (const [p, row] of Object.entries(pt.hits)) {
        for (let i = 0; i < steps; i++) {
          const v = row[i] || 0;
          const at = start + i / STEPS_PER_BEAT;
          if (v > 0 && at < c.span - 1e-6) out.push({ t: round(c.at + at), d: 1 / STEPS_PER_BEAT, p: +p, v, full: true });
        }
      }
    }
  }
  return out.sort((a, b) => a.t - b.t || a.p - b.p);
}

export const patternBeats = (pt) => pt.bars * BEATS_PER_BAR;
