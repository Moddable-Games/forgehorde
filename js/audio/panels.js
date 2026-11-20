// The Audio editor's track panel sections: how a notes track is played (its sample
// player, chords, arpeggio), its effects, and LMMS's render of it (stem). Each edit goes
// through `change(fn, redraw)` so it is one undo step.
import { el } from "../api.js";
import * as D from "./doc.js";
import * as FX from "./effects.js";
import { CHORDS, ARP_DIRS, ARP_MODES } from "./chords.js";

const LOOPS = ["No loop", "Loop", "Ping-pong (plays as a loop here)"];

const field = (label, control, title) => el("label.audio-field", { title }, label, control);

function slider(value, min, max, step, onSet, title) {
  return el("input", { type: "range", min, max, step, value, title,
    onchange: (e) => onSet(+e.target.value) });
}

function check(checked, label, onSet, title) {
  return el("label.audio-check", { title }, el("input", { type: "checkbox", checked: !!checked,
    onchange: (e) => onSet(e.target.checked) }), label);
}

function select(options, value, onSet) {
  return el("select", { onchange: (e) => onSet(e.target.value) },
    options.map(([v, label]) => el("option", { value: v, selected: String(v) === String(value) }, label)));
}

// ---- how the notes are played -------------------------------------------------------------

export function playing(t, change) {
  const out = [];
  const sm = t.sampler;
  if (sm && !sm.baked && sm.src) {
    out.push(el("h4", {}, "Sample player"),
      el("p.audio-hint", {}, `${sm.orig || "Its sample"}, pitched from ${D.pitchName(sm.base ?? 69)}.`),
      field("Start", slider(sm.start ?? 0, 0, 1, 0.001, (v) => change(() => { sm.start = Math.min(v, (sm.end ?? 1) - 0.001); }, false))),
      field("End", slider(sm.end ?? 1, 0, 1, 0.001, (v) => change(() => { sm.end = Math.max(v, (sm.start ?? 0) + 0.001); }, false))),
      field("Loop", select(LOOPS.map((l, i) => [i, l]), sm.loop || 0, (v) => change(() => { sm.loop = +v; }, false))),
      field("Loop from", slider(sm.lstart ?? 0, 0, 1, 0.001, (v) => change(() => { sm.lstart = v; }, false))),
      field("Amplify", slider(sm.amp ?? 1, 0, 5, 0.01, (v) => change(() => { sm.amp = v; }, false)), "LMMS's Amplify, 100 % = as recorded"),
      check(sm.reverse, "Reversed", (v) => change(() => { sm.reverse = v; }, false)),
      sm.env ? el("p.audio-hint", {}, "Shaped by its LMMS volume envelope.") : null);
  } else if (sm?.baked && t.wam && Object.keys(sm.keys || {}).length) {
    out.push(el("p.audio-hint", {}, `Played by ${Object.keys(sm.keys).length} keys recorded from ${t.wam.keysLabel || t.wam.label || t.wam.plugin} (WAM instrument below). `
      + "Notes on other keys are pitched from the nearest."));
  } else if (sm?.baked && Object.keys(sm.keys || {}).length) {
    out.push(el("p.audio-hint", {}, `Played by samples LMMS made of its ${t.lmms?.instrument || "instrument"}: `
      + `${Object.keys(sm.keys).length} keys${sm.oneshot ? ", each hit rings out" : ""}. Notes on other keys are pitched from the nearest.`));
  } else if (sm && !sm.src && sm.orig) {
    out.push(el("p.audio-hint.bad", {}, `Its sample ${sm.orig} is missing: the synth plays it until it is found (LMMS menu).`));
  }
  if (sm) out.push(check(sm.off, "Play with the synth instead", (v) => change(() => { sm.off = v; }, false)));
  out.push(el("h4", {}, "Chord and arpeggio"),
    field("Chord", select([["", "None"], ...CHORDS.map(([n], i) => [i, n])], t.chord ? t.chord.type : "",
      (v) => change(() => { t.chord = v === "" ? undefined : { type: +v, range: t.chord?.range || 1 }; }))),
    t.chord ? field("Octaves", slider(t.chord.range || 1, 1, 9, 1, (v) => change(() => { t.chord.range = v; }, false))) : null,
    field("Arpeggio", select([["", "None"], ...CHORDS.map(([n], i) => [i, n])], t.arp ? t.arp.type : "",
      (v) => change(() => { t.arp = v === "" ? undefined : { range: 1, time: 200, gate: 100, dir: 0, mode: 0, ...(t.arp || {}), type: +v }; }))));
  if (t.arp) {
    const a = t.arp;
    out.push(field("Direction", select(ARP_DIRS.map((n, i) => [i, n]), a.dir || 0, (v) => change(() => { a.dir = +v; }, false))),
      field("Octaves", slider(a.range || 1, 1, 9, 1, (v) => change(() => { a.range = v; }, false))),
      a.sync ? el("p.audio-hint", {}, "Step time follows the tempo (set in LMMS).")
        : field("Step (ms)", slider(a.time ?? 200, 25, 2000, 5, (v) => change(() => { a.time = v; }, false))),
      field("Gate", slider(a.gate ?? 100, 1, 200, 1, (v) => change(() => { a.gate = v; }, false)), "How much of each step a note lasts (%)"),
      field("Mode", select(ARP_MODES.map((n, i) => [i, n]), a.mode || 0, (v) => change(() => { a.mode = +v; }, false)), "Kept for LMMS; here every mode starts the arpeggio with its note"));
  }
  return out;
}

// ---- effects ----------------------------------------------------------------------------------

export function effects(t, change, openSet = new Set()) {
  const list = t.effects || (t.effects = []);
  const add = el("select", { "aria-label": "Add an effect", onchange: (e) => {
    const type = e.target.value;
    if (!type) return;
    change(() => { list.push({ id: D.uid(), type, on: true, wet: 1, params: FX.defaults(type) }); });
  } }, el("option", { value: "" }, "Add an effect..."), ...FX.effectTypes().map((x) => el("option", { value: x.type }, x.label)));
  return [
    el("h4", {}, "Effects"),
    check(t.effectsOn !== false, "Effects on", (v) => change(() => { t.effectsOn = v; }, false), "LMMS's switch for the whole chain"),
    ...list.map((fx, i) => effectBox(t, fx, i, change, openSet)),
    add,
  ];
}

function effectBox(t, fx, i, change, openSet) {
  const def = FX.effectDef(fx.type);
  const list = t.effects;
  const move = (by) => change(() => { const j = i + by; if (j < 0 || j >= list.length) return; list.splice(i, 1); list.splice(j, 0, fx); });
  const note = fx.type === "lmms" ? `Plays only in LMMS (${fx.lmms?.label}); the sound passes through here.`
    : fx.approx ? `Stands in for LMMS's ${fx.lmms?.label}, which LMMS keeps until a setting here changes.` : null;
  const params = Object.entries(def?.params || {}).map(([k, p]) => {
    const v = fx.params?.[k] ?? p.def;
    return p.step === 1 && p.max === 1 && p.min === 0
      ? check(v >= 0.5, p.label, (on) => change(() => { (fx.params ||= {})[k] = on ? 1 : 0; }, false))
      : field(p.label, slider(v, p.min, p.max, p.step, (nv) => change(() => { (fx.params ||= {})[k] = nv; }, false),
        `${p.label}${p.unit ? ` (${p.unit})` : ""}`));
  });
  const open = el("details.audio-fx", { open: openSet.has(fx.id), ontoggle: (e) => {
    if (e.target.open) openSet.add(fx.id); else openSet.delete(fx.id); } },
    el("summary", {}, el("span", {}, def?.label || fx.type), fx.on === false ? el("span.audio-kind", {}, " off") : null),
    note ? el("p.audio-hint", {}, note) : null,
    check(fx.on !== false, "On", (v) => change(() => { fx.on = v; }, false)),
    field("Wet/dry", slider(fx.wet ?? 1, -1, 1, 0.01, (v) => change(() => { fx.wet = v; }, false)), "LMMS's W/D knob: 1 all effect, 0 all dry"),
    ...params,
    el("div.audio-head-row", {},
      el("button.small", { type: "button", onclick: () => move(-1) }, "Up"),
      el("button.small", { type: "button", onclick: () => move(1) }, "Down"),
      el("button.small.danger", { type: "button", onclick: () => change(() => { list.splice(list.indexOf(fx), 1); }) }, "Remove")));
  return open;
}

// ---- LMMS's own render of the track -------------------------------------------------------------

export function stem(t, change) {
  if (!t.stem?.src) return [];
  const of = t.stem.from === "wam" ? D.wamRenderOf : D.soundOf;
  if (t.stem.basis == null || (t.stem.from === "wam" && !String(t.stem.basis).startsWith("w"))) t.stem.basis = of(t);   // made from the song as saved
  const stale = t.stem.basis !== of(t);
  if (t.stem.from === "wam") {
    return [el("h4", {}, "Instrument render"),
      check(t.stem.on, "Play the WAM instrument's render of this track", (v) => change(() => { t.stem.on = v; }, false),
        "The whole part as the instrument played it, in place of the notes"),
      stale ? el("p.audio-hint.bad", {}, "Made before the last changes to this track: render the track again to hear them.") : null];
  }
  return [el("h4", {}, "LMMS render"),
    check(t.stem.on, "Play LMMS's render of this track", (v) => change(() => { t.stem.on = v; }, false),
      "Exactly what LMMS plays, in place of the notes and effects here"),
    stale ? el("p.audio-hint.bad", {}, "Made before the last changes to this track: make stems again to hear them in LMMS's render.") : null];
}
