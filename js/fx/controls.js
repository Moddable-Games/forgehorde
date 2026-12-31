// The controls for an ISF effect (its pick list plus one control per input in its header),
// shared by the Video and Design editors. `set(params, final)` is called with the new
// params: final false while a slider moves (redraw only), true when a change is made
// (one undo step).
import { el } from "../api.js";
import * as ISF from "./isf.js";

const hex = (v) => "#" + v.slice(0, 3).map((x) => Math.round(Math.min(1, Math.max(0, x)) * 255).toString(16).padStart(2, "0")).join("");
const rgba = (h, a) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16) / 255).concat(a ?? 1);

// The three kinds of ISF effect, told apart by their inputs (server/forge/isf.py): a
// filter takes the picture under it (inputImage), a transition takes two (startImage,
// endImage) and a progress, a generator takes none and draws its own picture.
export const KINDS = {
  filter: { name: "Filter", short: "FX", about: "Changes the picture under it (blur, colour, glitch, weather)." },
  generator: { name: "Generator", short: "GEN", about: "Draws a picture of its own (patterns, noise, light) in place of what is under it; lower its opacity to lay it over." },
  transition: { name: "Transition", short: "TR", about: "Goes from one picture to the next across a cut." },
};
const ORDER = ["filter", "generator", "transition"];

export const kindOf = (id) => ISF.info(id)?.kind || "filter";

export function kindNote(id) {
  const k = KINDS[kindOf(id)];
  return el("p.fx-hint.fx-kind", {}, el("span.fx-badge", { "data-kind": kindOf(id) }, k.short), ` ${k.name}. ${k.about}`);
}

// Whether the effect has settings to animate (a transition's progress runs by itself).
export const animatable = (id) => ISF.controls(id).length > 0;

// kinds: which of filter, generator, transition to offer; still: leave out feedback effects
// (they build up over many frames, so a still picture shows nothing of them); sound: offer
// effects that listen to a sound too (the Video editor has one to give them). Grouped by
// kind, then pack: "Filters from vidvox".
export function effectPicker(plugin, onPick, { kinds = ["filter", "generator"], still = false, sound = false, label = "Effect" } = {}) {
  const packs = {};
  const items = ISF.listing().filter((p) => (sound || !p.audio) && kinds.includes(p.kind) && !(still && p.persistent))
    .sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));
  for (const p of items) (packs[`${KINDS[p.kind].name}s from ${p.pack}`] ||= []).push(p);
  return el("label.fx-field", {}, label,
    el("select", { onchange: (e) => onPick(e.target.value) },
      Object.entries(packs).map(([pack, list]) => el("optgroup", { label: pack },
        list.map((p) => el("option", { value: p.id, selected: p.id === plugin }, `${KINDS[p.kind].short}  ${p.name}`))))));
}

export function effectInputs(plugin, params, set) {
  const p = ISF.info(plugin);
  if (!p) return [el("p.fx-hint", {}, "Loading the effects...")];
  const out = [];
  if (p.description) out.push(el("p.fx-hint", {}, p.description));
  const bad = ISF.problem(plugin);
  if (bad) out.push(el("p.fx-hint.fx-bad", {}, `This effect did not compile here: ${bad}`));
  const vals = { ...ISF.defaults(plugin), ...(params || {}) };
  const put = (k, v, final = true) => { vals[k] = v; set({ ...(params || {}), [k]: v }, final); params = { ...(params || {}), [k]: v }; };
  const field = (label, input) => el("label.fx-field", {}, label, input);
  for (const i of ISF.controls(plugin)) {
    const label = i.LABEL || i.NAME, v = vals[i.NAME];
    if (i.TYPE === "float") {
      const lo = i.MIN ?? 0, hi = i.MAX ?? 1;
      out.push(field(label, el("input", { type: "range", min: lo, max: hi, step: (hi - lo) / 200, value: v,
        oninput: (e) => put(i.NAME, +e.target.value, false), onchange: (e) => put(i.NAME, +e.target.value) })));
    } else if (i.TYPE === "bool") {
      out.push(el("label.fx-check", {}, el("input", { type: "checkbox", checked: !!v, onchange: (e) => put(i.NAME, e.target.checked) }), label));
    } else if (i.TYPE === "long") {
      const values = i.VALUES || [], labels = i.LABELS || values.map(String);
      out.push(field(label, el("select", { onchange: (e) => put(i.NAME, +e.target.value) },
        values.map((x, k) => el("option", { value: String(x), selected: x === v }, String(labels[k]))))));
    } else if (i.TYPE === "color") {
      out.push(field(label, el("input", { type: "color", value: hex(v), onchange: (e) => put(i.NAME, rgba(e.target.value, v[3])) })));
    } else if (i.TYPE === "point2D") {
      out.push(el("div.fx-pair", {},
        field(`${label} across`, el("input", { type: "number", step: 0.01, value: v[0], onchange: (e) => put(i.NAME, [+e.target.value, vals[i.NAME][1]]) })),
        field(`${label} down`, el("input", { type: "number", step: 0.01, value: v[1], onchange: (e) => put(i.NAME, [vals[i.NAME][0], +e.target.value]) }))));
    }
  }
  out.push(el("p.fx-hint", {}, `From ${p.pack}${p.licence ? ` (${p.licence})` : ""}.`));
  return out;
}
