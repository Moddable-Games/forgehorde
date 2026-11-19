// The Video editor's film: what server/forge/films.py stores, plus helpers for clips,
// movement over a clip and sound references. Times are seconds; positions are pixels
// from the frame's centre, so a clip at x 0, y 0, scale 1 sits centred and fills the
// frame by its fit.

export const MOVE = { x: 0, y: 0, scale: 1, opacity: 1, rotate: 0 };
export const TEXT = { font: "Inter, system-ui, sans-serif", size: 72, weight: 800, colour: "#ffffff",
  align: "center", spacing: 0, shadow: true };

export function uid() {
  return Math.random().toString(36).slice(2, 10);
}

export function blank() {
  return { id: null, name: "Untitled film", width: 1280, height: 720, fps: 30, length: 10,
    background: "#000000", tracks: [], rev: 0 };
}

export function fromJson(d) {
  return {
    ...blank(), ...d,
    tracks: (d.tracks || []).map((t) => ({
      hidden: false, mute: false, clips: [], ...t,
      clips: (t.clips || []).map(clipDefaults),
    })),
  };
}

export function clipDefaults(c) {
  const out = { id: uid(), at: 0, length: 3, ...c };
  if (c.type === "audio") return { offset: 0, gain: 1, fade_in: 0, fade_out: 0, ...out };
  const moved = { ease: "linear", fade_in: 0, fade_out: 0, ...out,
    from: { ...MOVE, ...(c.from || {}) }, to: { ...MOVE, ...(c.to || c.from || {}) } };
  if (c.type === "text") return { ...TEXT, text: "Title", ...moved };
  if (c.type === "effect") return { params: {}, ...moved };
  if (c.type === "transition") return { params: {}, ...out };   // an ISF transition across a cut below it   // an ISF effect over the tracks below (plugins/README.md)
  if (c.type === "video") return { fit: "cover", offset: 0, loop: true, rate: 1, ...moved };
  return { fit: "cover", ...moved };
}

export function toJson(doc) {
  const { id, name, width, height, fps, length, background, tracks } = doc;
  return { id, name, width, height, fps, length, background, tracks: JSON.parse(JSON.stringify(tracks)) };
}

// "job:<job>/<file>" -> /api/outputs/<job>/<file>; "upload:<id>" -> /api/uploads/<id>
export function url(src) {
  if (src.startsWith("job:")) return "/api/outputs/" + src.slice(4).split("/").map(encodeURIComponent).join("/");
  if (src.startsWith("upload:")) return "/api/uploads/" + encodeURIComponent(src.slice(7));
  throw new Error(`not a media reference: ${src}`);
}

export const srcOf = (job, file) => `job:${job}/${file}`;
export const nameOf = (src) => (src || "").split("/").pop();

const EASE = {
  linear: (k) => k,
  in: (k) => k * k,
  out: (k) => 1 - (1 - k) * (1 - k),
  "in-out": (k) => (k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) * (1 - k)),
};

// Where a visual clip is at film time t: its movement, eased, times its fades.
export function stateAt(c, t) {
  const k = Math.min(1, Math.max(0, (t - c.at) / c.length));
  const e = (EASE[c.ease] || EASE.linear)(k);
  const m = {};
  for (const key of Object.keys(MOVE)) m[key] = c.from[key] + (c.to[key] - c.from[key]) * e;
  const into = t - c.at, left = c.at + c.length - t;
  if (c.fade_in > 0 && into < c.fade_in) m.opacity *= Math.max(0, into / c.fade_in);
  if (c.fade_out > 0 && left < c.fade_out) m.opacity *= Math.max(0, left / c.fade_out);
  return m;
}

export const covers = (c, t) => t >= c.at && t < c.at + c.length;

// The last second anything plays (at least the film's length).
export function endOf(doc) {
  let end = 0;
  for (const t of doc.tracks) for (const c of t.clips) end = Math.max(end, c.at + c.length);
  return end;
}

export function addTrack(doc, kind, name, index = kind === "audio" ? doc.tracks.length : 0) {
  const t = { id: uid(), name, kind, hidden: false, mute: false, clips: [] };
  doc.tracks.splice(index, 0, t);
  return t;
}

export function clock(sec) {
  const m = Math.floor(sec / 60), s = sec - m * 60;
  return `${m}:${s.toFixed(2).padStart(5, "0")}`;
}
