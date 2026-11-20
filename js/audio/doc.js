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
  const { id, name, bpm, bars, loop, tracks, lmms } = doc;
  const out = { id, name, bpm, bars, loop, tracks: JSON.parse(JSON.stringify(tracks)) };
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
// LMMS recorded from one of its instruments), "synth" (the editor's own synth) or
// "missing" (notes meant to play a sample that has not been found).
export function sourceOf(t) {
  if (t.kind === "audio") {
    const lost = (t.clips || []).filter((c) => !c.src && c.orig).length;
    return lost ? { kind: "missing", label: `${lost} missing`, short: "Missing" } : { kind: "audio", label: "audio", short: "Audio" };
  }
  const sm = t.sampler;
  if (!sm || sm.off) return { kind: "synth", label: "synth", short: "Synth" };
  if (t.wam && Object.keys(sm.keys || {}).length) return { kind: "lmms", label: t.wam.label || t.wam.plugin, short: "WAM" };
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
    for (const c of t.clips || []) end = Math.max(end, c.at + beats(c.length, doc.bpm));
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
