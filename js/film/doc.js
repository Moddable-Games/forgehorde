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
  if (c.type === "transition") return { params: {}, ...out };   // an ISF transition across a cut below it
  if (c.type === "video") return { fit: "cover", offset: 0, loop: true, rate: 1, ...moved };
  return { fit: "cover", ...moved };
}

export function toJson(doc) {
  const { id, name, width, height, fps, length, background, tracks, master, bpm, beat0, gif, design } = doc;
  const out = { id, name, width, height, fps, length, background, tracks: JSON.parse(JSON.stringify(tracks)) };
  if (master) out.master = { ...master };
  if (gif) out.gif = gif;
  if (design) out.design = { ...design };   // the design page it was made from (server/forge/design_film.py)
  if (bpm) { out.bpm = bpm; out.beat0 = beat0 || 0; }
  return out;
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

export const BLENDS = ["normal", "multiply", "screen", "overlay", "darken", "lighten", "color-dodge", "color-burn",
  "hard-light", "soft-light", "difference", "exclusion", "hue", "saturation", "color", "luminosity"];

export const EASES = Object.keys(EASE);

// A clip's movement as points along it: the start, any points in between (`path`:
// [{t (seconds into the clip), x, y, scale, opacity, rotate, ease}], sorted by t), the end.
// Each stretch moves along the ease of the point it starts from (the start's is c.ease).
export function points(c) {
  const mid = (c.path || []).filter((p) => p.t > 0 && p.t < c.length);
  return [{ t: 0, ...c.from, ease: c.ease }, ...mid.map((p) => ({ ...MOVE, ...p })), { t: c.length, ...c.to, ease: "linear" }];
}

// The movement `local` seconds into the clip (no fades).
export function moveAt(c, local) {
  const pts = points(c);
  let i = pts.findIndex((p) => p.t > local);
  if (i <= 0) i = i === 0 ? 1 : pts.length - 1;
  const a = pts[i - 1], b = pts[i];
  const k = b.t > a.t ? Math.min(1, Math.max(0, (local - a.t) / (b.t - a.t))) : 1;
  const e = (EASE[a.ease] || EASE.linear)(k);
  const m = {};
  for (const key of Object.keys(MOVE)) m[key] = a[key] + (b[key] - a[key]) * e;
  return m;
}

// Where a visual clip is at film time t: its movement, eased, times its fades.
export function stateAt(c, t) {
  const m = moveAt(c, Math.min(c.length, Math.max(0, t - c.at)));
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
