// Keyframes for an ISF effect's settings, shared by the editors (the Video editor's effect
// and transition clips today). A keyed thing has `params` (its settings when nothing is
// keyed) and `keys`: [{t (seconds from its start), params, ease}], sorted by t. Between two
// keys every number, colour and point moves from one to the next along the first key's
// ease; on/off and list choices switch at the next key. Before the first key and after
// the last, their values hold.
import * as ISF from "./isf.js";

export const EASES = [["linear", "Steady"], ["in", "Speed up"], ["out", "Slow down"], ["in-out", "Smooth"], ["hold", "Jump at the next key"]];

const EASE = {
  linear: (k) => k,
  in: (k) => k * k,
  out: (k) => 1 - (1 - k) * (1 - k),
  "in-out": (k) => (k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) * (1 - k)),
  hold: () => 0,
};

export const keyed = (thing) => Array.isArray(thing?.keys) && thing.keys.length > 0;

function mix(type, a, b, e) {
  if (a === undefined) return b;
  if (b === undefined) return a;
  if (type === "float") return a + (b - a) * e;
  if ((type === "color" || type === "point2D") && Array.isArray(a) && Array.isArray(b)) return a.map((x, i) => x + ((b[i] ?? x) - x) * e);
  return e < 1 ? a : b;   // bool, long: switch at the next key
}

// The settings at `t` seconds from the thing's start: its params with the keys applied.
export function paramsAt(thing, plugin, t) {
  const base = { ...ISF.defaults(plugin), ...(thing.params || {}) };
  if (!keyed(thing)) return base;
  const keys = thing.keys;
  let i = keys.findIndex((k) => k.t > t);
  if (i === -1) return { ...base, ...keys.at(-1).params };
  if (i === 0) return { ...base, ...keys[0].params };
  const a = keys[i - 1], b = keys[i];
  const k = b.t > a.t ? (t - a.t) / (b.t - a.t) : 1;
  const e = (EASE[a.ease] || EASE.linear)(Math.min(1, Math.max(0, k)));
  const out = { ...base };
  const types = Object.fromEntries((ISF.info(plugin)?.inputs || []).map((x) => [x.NAME, x.TYPE]));
  for (const name of new Set([...Object.keys(a.params || {}), ...Object.keys(b.params || {})])) {
    out[name] = mix(types[name], a.params?.[name] ?? base[name], b.params?.[name] ?? base[name], e);
  }
  return out;
}

// The key within half a frame of t (the one an edit at the play head changes), or null.
export function keyAt(thing, t, frame = 1 / 30) {
  return (thing.keys || []).find((k) => Math.abs(k.t - t) <= frame / 2) || null;
}

// Change settings at t: the key there takes them (made if there is none, starting from the
// values at t so the rest of the curve keeps its shape).
export function setAt(thing, plugin, t, params, frame) {
  let k = keyAt(thing, t, frame);
  if (!k) {
    k = { t: Math.round(t * 1000) / 1000, params: paramsAt(thing, plugin, t), ease: "linear" };
    thing.keys.push(k);
    thing.keys.sort((a, b) => a.t - b.t);
  }
  k.params = { ...k.params, ...params };
  return k;
}

// Start keying: a key at each end holding today's settings.
export function start(thing, plugin, length) {
  const now = paramsAt(thing, plugin, 0);
  thing.keys = [{ t: 0, params: { ...now }, ease: "linear" }, { t: Math.round(length * 1000) / 1000, params: { ...now }, ease: "linear" }];
}

// Stop keying: the settings at t become the fixed ones.
export function stop(thing, plugin, t) {
  thing.params = paramsAt(thing, plugin, t);
  delete thing.keys;
}

// Keys follow a clip cut in two at `cut` seconds: each half keeps its own keys, with a key
// at the cut holding the values there so neither half changes.
export function split(a, b, plugin, cut) {
  if (!keyed(a)) return;
  const at = paramsAt(a, plugin, cut);
  const before = a.keys.filter((k) => k.t < cut), after = a.keys.filter((k) => k.t > cut);
  a.keys = [...before, { t: cut, params: { ...at }, ease: "linear" }];
  b.keys = [{ t: 0, params: { ...at }, ease: before.at(-1)?.ease || "linear" }, ...after.map((k) => ({ ...k, t: Math.round((k.t - cut) * 1000) / 1000 }))];
}
