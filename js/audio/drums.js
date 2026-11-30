// The drum machine (a notes track with `drum`, js/audio/doc.js): its side panel (patterns,
// kit) and the step grid in the piano roll's place. Every change makes the track's notes again
// from its patterns, so the rest of the editor (play, render, LMMS) sees an ordinary track.
import { el, get, send } from "../api.js";
import * as D from "./doc.js";
import * as P from "./draw.js";
import * as Kit from "./drumkit.js";

const SOUND_NAMES = { kick: "Kick", snare: "Snare", clap: "Clap", hat: "Closed hat", openhat: "Open hat",
  tomlow: "Low tom", tomhigh: "High tom", ride: "Ride" };

// The drum banks (LMMS's factory kits and packs from your sample folders, server/forge/drumkits.py),
// fetched once per visit.
let banks = null;
export const bankList = () => (banks ||= get("/api/drumkits").catch((e) => { banks = null; throw e; }));
const SYNTH = "synth:", BANK = "bank:";

export const current = (t) => t.drum.patterns.find((p) => p.id === t.drum.current) || t.drum.patterns[0];

// Changes to a drum track go through here: the edit, then its notes made again.
function edit(ctx, t, fn, redrawTracks = false) {
  ctx.change(() => { fn(); t.notes = D.drumNotes(t); }, redrawTracks);
}

// The kit's sounds made (once) and uploaded, then set on the track's sampler keys.
export async function fillKit(ctx, t) {
  const want = t.drum.kit.filter((k) => !k.pick && !t.sampler.keys[k.p] && Kit.SOUNDS.includes(k.sound));
  if (!want.length) return;
  ctx.note("Making the drum kit's sounds...");
  try {
    const made = await Kit.sounds(want.map((k) => k.sound));
    ctx.change(() => { for (const k of want) if (made[k.sound]) t.sampler.keys[k.p] = made[k.sound]; }, false);
    ctx.note("Drum kit ready: click the steps below to change the beat.");
  } catch (e) { ctx.note(e.message, true); }
}

// Bank sounds into slots: [[kit row, {key, name}]], loaded as uploads then set on the sampler.
async function useBankSounds(ctx, t, pairs, bankId) {
  const loaded = await send("POST", "/api/drumkits/load", { keys: [...new Set(pairs.map(([, x]) => x.key))] });
  edit(ctx, t, () => {
    if (bankId !== undefined) t.drum.bank = bankId;
    for (const [row, x] of pairs) {
      if (!loaded[x.key]) continue;
      row.pick = { key: x.key, name: x.name };
      t.sampler.keys[row.p] = loaded[x.key];
    }
  }, false);
  ctx.loadNew();
}

// A whole bank into the kit: each slot takes the bank's pick for its role; slots the bank has
// no sound for keep (or go back to) the sounds made here.
async function chooseBank(ctx, t, id) {
  if (!id) {
    edit(ctx, t, () => { delete t.drum.bank; for (const row of t.drum.kit) { delete row.pick; delete t.sampler.keys[row.p]; } }, true);
    await fillKit(ctx, t);
    return;
  }
  ctx.note("Loading the bank's sounds...");
  try {
    const bank = (await bankList()).banks.find((b) => b.id === id);
    const pairs = [], rest = [];
    for (const row of t.drum.kit) {
      const key = bank.default[row.sound];
      const x = key && bank.sounds[row.sound].find((y) => y.key === key);
      if (x) pairs.push([row, x]); else rest.push(row);
    }
    edit(ctx, t, () => { for (const row of rest) { delete row.pick; delete t.sampler.keys[row.p]; } }, false);
    await useBankSounds(ctx, t, pairs, id);
    await fillKit(ctx, t);
    ctx.note(`Kit: ${bank.name}${rest.length ? ` (${rest.map((r) => r.name).join(", ")} made here: the bank has none)` : ""}. Each slot can take any of its sounds.`);
    ctx.redraw();
  } catch (e) { ctx.note(e.message, true); }
}

// One slot's sound: a sound made here, or any sound in the kit's bank (grouped by role).
async function chooseSlot(ctx, t, row, value) {
  if (value.startsWith(SYNTH)) {
    edit(ctx, t, () => { delete row.pick; row.sound = value.slice(SYNTH.length); delete t.sampler.keys[row.p]; });
    await fillKit(ctx, t);
  } else {
    const key = value.slice(BANK.length);
    const bank = (await bankList()).banks.find((b) => b.id === t.drum.bank);
    const x = bank && Object.values(bank.sounds).flat().find((y) => y.key === key);
    if (x) await useBankSounds(ctx, t, [[row, x]]);
  }
  ctx.preview(t, row.p);
}

function kitSection(ctx, t) {
  const box = el("div.audio-kit", {}, el("h4", {}, "Kit"), el("p.audio-hint", {}, "Loading the drum banks..."));
  const madeHere = Kit.SOUNDS.map((x) => el("option", { value: SYNTH + x }, SOUND_NAMES[x] || x));
  bankList().then(({ roles, banks: list }) => {
    const bank = list.find((b) => b.id === t.drum.bank);
    const groups = new Map();
    for (const b of list) { if (!groups.has(b.from)) groups.set(b.from, []); groups.get(b.from).push(b); }
    const pickBank = el("select", { "aria-label": "Drum bank", onchange: (e) => chooseBank(ctx, t, e.target.value) },
      el("option", { value: "", selected: !bank }, "Made here (synthesised)"),
      ...[...groups].map(([from, bs]) => el("optgroup", { label: from },
        ...bs.map((b) => el("option", { value: b.id, selected: b === bank }, b.name)))));
    const rows = t.drum.kit.map((row) => {
      const value = row.pick ? BANK + row.pick.key : SYNTH + row.sound;
      const options = [el("optgroup", { label: "Made here" }, ...madeHere.map((o) => o.cloneNode(true)))];
      if (bank) {
        // this slot's own role first, then every other role the bank has
        const order = [row.sound, ...Object.keys(bank.sounds).filter((r) => r !== row.sound)];
        for (const role of order) {
          if (!bank.sounds[role]) continue;
          options.push(el("optgroup", { label: `${bank.name}: ${roles[role] || role}` },
            ...bank.sounds[role].map((x) => el("option", { value: BANK + x.key }, x.name))));
        }
      }
      const select = el("select", { "aria-label": `${row.name} sound`, onchange: (e) => chooseSlot(ctx, t, row, e.target.value) }, ...options);
      select.value = value;
      if (select.value !== value && row.pick) select.prepend(el("option", { value, selected: true }, row.pick.name));
      return el("div.audio-kit-row", {},
        el("button.small", { type: "button", title: `Hear the ${row.name.toLowerCase()}`, "aria-label": `Hear the ${row.name}`, onclick: () => ctx.preview(t, row.p) }, "\u25B6"),
        el("span.audio-kit-name", {}, row.name), select);
    });
    box.replaceChildren(el("h4", {}, "Kit"),
      el("label.audio-kit-bank", { title: "Fill every slot from a drum bank: LMMS's own kits, or a pack in your sample folders" }, "Bank (fills every slot)", pickBank),
      ...rows,
      el("p.audio-hint", {}, "A slot can take any sound in the bank, a clap in the snare slot included."));
  }).catch((e) => box.replaceChildren(el("h4", {}, "Kit"), el("p.audio-hint.bad", {}, `The drum banks did not load: ${e.message}`)));
  return box;
}

export function panel(ctx, t) {
  const dr = t.drum, pt = current(t);
  const pick = el("select", { "aria-label": "Pattern", onchange: (e) => { dr.current = e.target.value; ctx.redraw(); } },
    dr.patterns.map((p) => el("option", { value: p.id, selected: p.id === pt.id }, p.name)));
  const bars = el("select", { "aria-label": "Pattern length",
    onchange: (e) => edit(ctx, t, () => {
      const n = +e.target.value, steps = n * D.BEATS_PER_BAR * D.STEPS_PER_BEAT;
      for (const [p, row] of Object.entries(pt.hits)) {   // longer: the bars so far repeat into the new ones
        pt.hits[p] = Array.from({ length: steps }, (_, i) => row[i % row.length] || 0);
      }
      pt.bars = n;
    }) }, [1, 2, 4].map((n) => el("option", { value: n, selected: pt.bars === n }, n === 1 ? "1 bar" : `${n} bars`)));
  const newPattern = (copy) => edit(ctx, t, () => {
    const p = copy ? { ...JSON.parse(JSON.stringify(pt)), id: D.uid(), name: `${pt.name} copy` } : D.blankPattern(`Pattern ${dr.patterns.length + 1}`, pt.bars);
    dr.patterns.push(p);
    dr.current = p.id;
  }, true);
  return [
    el("h4", {}, "Drum machine"),
    el("label.audio-field", {}, "Pattern", pick),
    el("label.audio-field", {}, "Length", bars),
    el("label.audio-field", {}, "Name", el("input", { value: pt.name, onchange: (e) => edit(ctx, t, () => { pt.name = e.target.value.slice(0, 40) || pt.name; }, true) })),
    el("div.audio-head-row", {},
      el("button.small", { type: "button", onclick: () => newPattern(false) }, "New"),
      el("button.small", { type: "button", onclick: () => newPattern(true) }, "Copy"),
      el("button.small.danger", { type: "button", disabled: dr.patterns.length < 2, onclick: () => edit(ctx, t, () => {
        dr.patterns = dr.patterns.filter((p) => p !== pt);
        dr.clips = dr.clips.filter((k) => k.pattern !== pt.id);
        dr.current = dr.patterns[0].id;
      }, true) }, "Delete")),
    el("button.small", { type: "button", title: "Put this pattern on the drum lane at the edit cursor, a pass long (drag its right end to repeat it)",
      onclick: () => edit(ctx, t, () => {
        const k = { id: D.uid(), pattern: pt.id, at: ctx.s.cursor, span: D.patternBeats(pt) };
        dr.clips.push(k);
        ctx.s.clip = k.id;
      }, true) }, "Place at the cursor"),
    el("button.small", { type: "button", title: "Hear this pattern alone, looped at the song's tempo (other tracks silent); press again to stop",
      onclick: () => ctx.audition(t) }, ctx.s.audition ? "Stop the pattern" : "Play this pattern"),
    el("p.audio-hint", {}, "Click a step to add a hit, click it again to remove it; shift-click for a soft hit. "
      + "On the lane above: drag a block to move it, drag its right end to repeat the pattern, alt-drag to copy it."),
    kitSection(ctx, t),
  ];
}

// The step grid: click toggles a hit, shift-click a soft one; the wheel scrolls longer patterns.
export function bind(ctx, canvas) {
  const hit = (e) => {
    const t = ctx.track();
    if (!t?.drum || ctx.s.lane) return null;
    const r = canvas.getBoundingClientRect();
    const x = e.clientX - r.left + ctx.s.stepX0, y = e.clientY - r.top;
    const row = Math.floor((y - 8) / P.STEP_H), step = Math.floor((x - P.NAME_W) / P.STEP_W);
    const pt = current(t);
    if (row < 0 || row >= t.drum.kit.length || x < P.NAME_W || step >= D.patternBeats(pt) * D.STEPS_PER_BEAT) return { t, row: -1 };
    return { t, pt, row, step };
  };
  canvas.addEventListener("pointerdown", (e) => {
    const h = hit(e);
    if (!h) return;
    e.stopImmediatePropagation();
    if (h.row < 0) return;
    const { t, pt, row, step } = h;
    const p = t.drum.kit[row].p, n = D.patternBeats(pt) * D.STEPS_PER_BEAT;
    const was = (pt.hits[p] || [])[step] || 0;
    edit(ctx, t, () => {
      pt.hits[p] = pt.hits[p] || Array(n).fill(0);
      pt.hits[p][step] = was && !e.shiftKey ? 0 : e.shiftKey ? 0.45 : 0.9;
    });
    if (!was) ctx.preview(t, p);
  }, true);
  canvas.addEventListener("wheel", (e) => {
    const t = ctx.track();
    if (!t?.drum || ctx.s.lane) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const pt = current(t), full = P.NAME_W + D.patternBeats(pt) * D.STEPS_PER_BEAT * P.STEP_W;
    ctx.s.stepX0 = Math.max(0, Math.min(full - canvas.clientWidth + 20, ctx.s.stepX0 + (e.deltaX || e.deltaY)));
    ctx.redraw();
  }, { passive: false, capture: true });
}
