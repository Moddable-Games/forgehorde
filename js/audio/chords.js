// LMMS's chord stacking and arpeggio, so a track keeps them as settings (not baked into
// its notes) and plays them here the way LMMS does. The table is LMMS 1.2's, in its order:
// a track's chord.type and arp.type are indexes into it, as LMMS saves them.

export const CHORDS = [
  ["octave", [0]], ["Major", [0, 4, 7]], ["Majb5", [0, 4, 6]], ["minor", [0, 3, 7]], ["minb5", [0, 3, 6]],
  ["sus2", [0, 2, 7]], ["sus4", [0, 5, 7]], ["aug", [0, 4, 8]], ["augsus4", [0, 5, 8]], ["tri", [0, 3, 6, 9]],
  ["6", [0, 4, 7, 9]], ["6sus4", [0, 5, 7, 9]], ["6add9", [0, 4, 7, 9, 14]], ["m6", [0, 3, 7, 9]], ["m6add9", [0, 3, 7, 9, 14]],
  ["7", [0, 4, 7, 10]], ["7sus4", [0, 5, 7, 10]], ["7#5", [0, 4, 8, 10]], ["7b5", [0, 4, 6, 10]], ["7#9", [0, 4, 7, 10, 15]],
  ["7b9", [0, 4, 7, 10, 13]], ["7#5#9", [0, 4, 8, 10, 15]], ["7#5b9", [0, 4, 8, 10, 13]], ["7b5b9", [0, 4, 6, 10, 13]],
  ["7add11", [0, 4, 7, 10, 17]], ["7add13", [0, 4, 7, 10, 21]], ["7#11", [0, 4, 7, 10, 18]],
  ["Maj7", [0, 4, 7, 11]], ["Maj7b5", [0, 4, 6, 11]], ["Maj7#5", [0, 4, 8, 11]], ["Maj7#11", [0, 4, 7, 11, 18]], ["Maj7add13", [0, 4, 7, 11, 21]],
  ["m7", [0, 3, 7, 10]], ["m7b5", [0, 3, 6, 10]], ["m7b9", [0, 3, 7, 10, 13]], ["m7add11", [0, 3, 7, 10, 17]], ["m7add13", [0, 3, 7, 10, 21]],
  ["m-Maj7", [0, 3, 7, 11]], ["m-Maj7add11", [0, 3, 7, 11, 17]], ["m-Maj7add13", [0, 3, 7, 11, 21]],
  ["9", [0, 4, 7, 10, 14]], ["9sus4", [0, 5, 7, 10, 14]], ["add9", [0, 4, 7, 14]], ["9#5", [0, 4, 8, 10, 14]], ["9b5", [0, 4, 6, 10, 14]],
  ["9#11", [0, 4, 7, 10, 14, 18]], ["9b13", [0, 4, 7, 10, 14, 20]],
  ["Maj9", [0, 4, 7, 11, 14]], ["Maj9sus4", [0, 5, 7, 11, 15]], ["Maj9#5", [0, 4, 8, 11, 14]], ["Maj9#11", [0, 4, 7, 11, 14, 18]],
  ["m9", [0, 3, 7, 10, 14]], ["madd9", [0, 3, 7, 14]], ["m9b5", [0, 3, 6, 10, 14]], ["m9-Maj7", [0, 3, 7, 11, 14]],
  ["11", [0, 4, 7, 10, 14, 17]], ["11b9", [0, 4, 7, 10, 13, 17]], ["Maj11", [0, 4, 7, 11, 14, 17]], ["m11", [0, 3, 7, 10, 14, 17]],
  ["m-Maj11", [0, 3, 7, 11, 14, 17]],
  ["13", [0, 4, 7, 10, 14, 21]], ["13#9", [0, 4, 7, 10, 15, 21]], ["13b9", [0, 4, 7, 10, 13, 21]], ["13b5b9", [0, 4, 6, 10, 13, 21]],
  ["Maj13", [0, 4, 7, 11, 14, 21]], ["m13", [0, 3, 7, 10, 14, 21]], ["m-Maj13", [0, 3, 7, 11, 14, 21]],
  ["Major scale", [0, 2, 4, 5, 7, 9, 11]], ["Harmonic minor", [0, 2, 3, 5, 7, 8, 11]], ["Melodic minor", [0, 2, 3, 5, 7, 9, 11]],
  ["Whole tone", [0, 2, 4, 6, 8, 10]], ["Diminished", [0, 2, 3, 5, 6, 8, 9, 11]], ["Major pentatonic", [0, 2, 4, 7, 9]],
  ["Minor pentatonic", [0, 3, 5, 7, 10]], ["Jap in sen", [0, 1, 5, 7, 10]], ["Major bebop", [0, 2, 4, 5, 7, 8, 9, 11]],
  ["Dominant bebop", [0, 2, 4, 5, 7, 9, 10, 11]], ["Blues", [0, 3, 5, 6, 7, 10]], ["Arabic", [0, 1, 4, 5, 7, 8, 11]],
  ["Enigmatic", [0, 1, 4, 6, 8, 10, 11]], ["Neopolitan", [0, 1, 3, 5, 7, 9, 11]], ["Neopolitan minor", [0, 1, 3, 5, 7, 8, 11]],
  ["Hungarian minor", [0, 2, 3, 6, 7, 8, 11]], ["Dorian", [0, 2, 3, 5, 7, 9, 10]], ["Phrygian", [0, 1, 3, 5, 7, 8, 10]],
  ["Lydian", [0, 2, 4, 6, 7, 9, 11]], ["Mixolydian", [0, 2, 4, 5, 7, 9, 10]], ["Aeolian", [0, 2, 3, 5, 7, 8, 10]],
  ["Locrian", [0, 1, 3, 5, 6, 8, 10]], ["Minor", [0, 2, 3, 5, 7, 8, 10]], ["Chromatic", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]],
  ["Half-Whole Diminished", [0, 1, 3, 4, 6, 7, 9, 10]], ["5", [0, 7]], ["Phrygian dominant", [0, 1, 4, 5, 7, 8, 10]],
  ["Persian", [0, 1, 4, 5, 6, 8, 11]],
];
export const ARP_DIRS = ["Up", "Down", "Up and down", "Down and up", "Random"];
export const ARP_MODES = ["Free", "Sort", "Sync"];
const SYNC_BEATS = [0, 8, 4, 2, 1, 0.5, 0.25, 0.125];   // LMMS tempo-sync modes, in beats

const intervals = (type) => (CHORDS[type] || CHORDS[0])[1];

// The arpeggio's step in milliseconds (its own time, or synced to the tempo).
export function arpMs(arp, bpm) {
  const mode = arp.sync || 0;
  if (!mode) return Math.max(10, arp.time ?? 200);
  const beats = mode === 8 ? (4 * (arp.num || 4)) / (arp.den || 4) : SYNC_BEATS[mode] || 1;
  return (beats * 60000) / bpm;
}

// The notes a track really plays: chord stacking and the arpeggio applied to its notes
// (each a copy with t, d, p, v, pan). Plain tracks return their notes unchanged.
export function expand(track, bpm) {
  const chord = track.chord, arp = track.arp;
  if (!chord && !arp) return track.notes;
  const out = [];
  let seed = 1;
  const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  for (const n of track.notes) {
    if (chord) {
      for (let o = 0; o < Math.max(1, chord.range || 1); o++) {
        for (const iv of intervals(chord.type)) push(out, { ...n, p: n.p + o * 12 + iv });
      }
    }
    if (arp) {
      const steps = intervals(arp.type), size = steps.length;
      const range = size * Math.max(1, arp.range || 1);
      const stepBeats = (arpMs(arp, bpm) / 60000) * bpm;
      const gate = stepBeats * Math.max(0.01, (arp.gate ?? 100) / 100);
      const count = n.full ? 1 : Math.max(1, Math.ceil(n.d / stepBeats - 1e-6));
      for (let i = 0; i < count; i++) {
        let idx;
        const dir = arp.dir || 0;
        if (dir === 0) idx = i % range;
        else if (dir === 1) idx = range - (i % range) - 1;
        else if (dir === 4) idx = Math.floor(rand() * range);
        else {
          const span = Math.max(1, range * 2 - 2), k = range > 1 ? i % span : 0;
          const up = k < range ? k : range - (k - range) - 2;
          idx = dir === 2 ? up : range - up - 1;
        }
        const t = n.t + i * stepBeats;
        const d = n.full ? n.d : Math.min(gate, n.t + n.d - t);
        if (d > 0) push(out, { ...n, t, d, p: n.p + Math.floor(idx / size) * 12 + steps[idx % size] });
      }
    }
  }
  return out;
}

function push(out, n) {
  if (n.p >= 0 && n.p <= 127) out.push(n);
}
