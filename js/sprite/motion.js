// Layer motion in the Sprite editor: the current layer moves and fades over a run of
// frames along an ease (the same eases as the Video editor's keys, js/fx/ease.js).
// Moves are whole pixels, so the art stays crisp. A move is baked into the cels as one undo
// step: either frame A's picture carried along (a coin flying up, a ghost drifting across)
// or each frame's own picture shifted (an effect layer drifting while it plays), or a shape
// tween: the start frame's shape turning into the end frame's over the frames between
// (js/sprite/tween.js), which can move and fade as well.
//
// Each move is also kept in the sprite (doc.moves) with the cels as they were before it, so
// it can be changed or taken out later: its frames go back to how they were, and the move is
// made again with the new settings. Painting on those frames after the move is noticed (each
// baked cel's fingerprint is kept) and the change asks once more before replacing it.
import { el } from "../api.js";
import { EASES, ease } from "../fx/ease.js";
import * as D from "./doc.js";
import { tweener } from "./tween.js";

// host: { doc(), frame(), layer(), structural(fn), note(text, bad) }
export function panel(host) {
  const num = (label, value, attrs = {}) => el("input", { type: "number", value, "aria-label": label, ...attrs });
  const from = num("From frame", 1, { min: 1 }), to = num("To frame", 1, { min: 1 });
  const dx = num("Move right by", 0), dy = num("Move down by", 0);
  const fade0 = num("Opacity at the start", 100, { min: 0, max: 100 }), fade1 = num("Opacity at the end", 100, { min: 0, max: 100 });
  const curve = el("select", { "aria-label": "Ease" },
    EASES.filter(([v]) => v !== "hold").map(([v, label]) => el("option", { value: v }, label)));
  const carry = el("select", { "aria-label": "Which picture moves" },
    el("option", { value: "carry" }, "The start frame's picture, carried along"),
    el("option", { value: "own" }, "Each frame's own picture, shifted"),
    el("option", { value: "shape" }, "The start frame's shape turning into the end frame's (shape tween)"));
  const list = el("div.sprite-moves");
  const go = el("button.small.primary", { type: "button", onclick: () => apply() }, "Move the layer");
  const cancel = el("button.small", { type: "button", hidden: true, onclick: () => stopEditing() }, "Cancel");
  let editing = null;      // the move being changed
  let warned = null;       // a move whose frames were painted on since, already warned about

  function fill() {
    const n = host.doc().frames.length;
    from.max = to.max = n;
    if (editing) return;
    from.value = host.frame() + 1;
    to.value = n;
  }

  function settings() {
    const n = host.doc().frames.length;
    const a = Math.min(n, Math.max(1, Math.round(+from.value || 1))) - 1;
    const b = Math.min(n, Math.max(1, Math.round(+to.value || n))) - 1;
    return { from: a, to: b, dx: Math.round(+dx.value || 0), dy: Math.round(+dy.value || 0),
      o0: Math.min(100, Math.max(0, +fade0.value)) / 100, o1: Math.min(100, Math.max(0, +fade1.value)) / 100,
      ease: curve.value, carry: carry.value === "carry", shape: carry.value === "shape" };
  }

  // The move baked into the cels; returns {before, after} for the record.
  function bake(d, layerId, m) {
    const before = {}, after = {};
    const start = copy(d.frames[m.from].cels[layerId]);
    const tween = m.shape ? tweener(start, copy(d.frames[m.to].cels[layerId])) : null;
    for (let i = m.from; i <= m.to; i++) {
      const cel = d.frames[i].cels[layerId];
      before[i] = cel.toDataURL("image/png");
      const e = ease(m.ease, (i - m.from) / (m.to - m.from));
      const src = tween ? tween(e) : m.carry ? start : copy(cel);
      const g = D.ctx(cel);
      g.clearRect(0, 0, cel.width, cel.height);
      g.globalAlpha = m.o0 + (m.o1 - m.o0) * e;
      g.drawImage(src, Math.round(m.dx * e), Math.round(m.dy * e));
      g.globalAlpha = 1;
      after[i] = fingerprint(cel);
    }
    return { before, after };
  }

  async function apply() {
    const d = host.doc(), id = host.layer();
    const m = settings();
    if (m.to <= m.from) { host.note("Pick a later end frame than the start frame.", true); return; }
    if (!m.shape && !m.dx && !m.dy && m.o0 === 1 && m.o1 === 1) { host.note("Nothing to do: give it a move or a fade.", true); return; }
    if (m.shape && m.to - m.from < 2) { host.note("A shape tween needs at least one frame between the start and end frames.", true); return; }
    const old = editing;
    if (old) {
      const why = blocked(d, old);
      if (why) { host.note(why, true); return; }
      if (painted(d, old) && warned !== old.id) {
        warned = old.id;
        host.note(`Frames ${old.from + 1} to ${old.to + 1} were painted on after this move: click Change the move again to replace those changes too.`, true);
        return;
      }
    }
    const pictures = old ? await loadAll(old.before) : null;
    host.structural(() => {
      if (old) {
        putBack(d, old, pictures);
        d.moves = d.moves.filter((x) => x.id !== old.id);
      }
      const record = { id: D.newId("m"), layer: id, ...m, frames: d.frames.length, ...bake(d, id, m) };
      d.moves = [...(d.moves || []), record];
    });
    host.note(old ? `Move changed: frames ${m.from + 1} to ${m.to + 1}.` : `Layer moved over frames ${m.from + 1} to ${m.to + 1}.`);
    stopEditing();
  }

  async function remove(m) {
    const d = host.doc();
    const why = blocked(d, m);
    if (why) { host.note(why, true); return; }
    if (painted(d, m) && warned !== m.id) {
      warned = m.id;
      host.note(`Frames ${m.from + 1} to ${m.to + 1} were painted on after this move: click Take out again to lose those changes too.`, true);
      return;
    }
    const pictures = await loadAll(m.before);
    host.structural(() => {
      putBack(d, m, pictures);
      d.moves = d.moves.filter((x) => x.id !== m.id);
    });
    host.note(`Move taken out: frames ${m.from + 1} to ${m.to + 1} are as they were.`);
    if (editing?.id === m.id) stopEditing();
    else draw();
  }

  // Why a move can no longer be changed (frames added or taken out, a later move on the same
  // frames), or "" when it can.
  function blocked(d, m) {
    if (m.frames !== d.frames.length) return "Frames were added or taken out since this move, so it can no longer be changed (undo or paint it by hand).";
    if (!d.layers.some((l) => l.id === m.layer)) return "Its layer is gone.";
    const now = d.frames.map((f) => fingerprint(f.cels[m.layer]));
    const moved = Object.entries(m.after).some(([i, f]) => now[i] !== f && now.some((g, j) => j !== +i && g === f));
    if (moved) return "Frames were moved around since this move, so it can no longer be changed (undo or paint it by hand).";
    const later = (d.moves || []).slice((d.moves || []).indexOf(m) + 1)
      .find((x) => x.layer === m.layer && x.from <= m.to && m.from <= x.to);
    return later ? `A later move (frames ${later.from + 1} to ${later.to + 1}) sits on top of it: change or take out that one first.` : "";
  }

  const painted = (d, m) => Object.entries(m.after).some(([i, f]) => fingerprint(d.frames[i].cels[m.layer]) !== f);

  function putBack(d, m, pictures) {
    for (const [i, img] of Object.entries(pictures)) {
      const cel = d.frames[i].cels[m.layer], g = D.ctx(cel);
      g.clearRect(0, 0, cel.width, cel.height);
      g.drawImage(img, 0, 0);
    }
  }

  function edit(m) {
    editing = m;
    warned = null;
    from.value = m.from + 1; to.value = m.to + 1; dx.value = m.dx; dy.value = m.dy;
    fade0.value = Math.round(m.o0 * 100); fade1.value = Math.round(m.o1 * 100);
    curve.value = m.ease; carry.value = m.shape ? "shape" : m.carry ? "carry" : "own";
    go.textContent = "Change the move";
    cancel.hidden = false;
    host.note(`Changing the move on frames ${m.from + 1} to ${m.to + 1}: set it again, then Change the move.`);
    draw();
  }

  function stopEditing() {
    editing = null;
    warned = null;
    go.textContent = "Move the layer";
    cancel.hidden = true;
    fill();
    draw();
  }

  // The moves on the current layer, newest last.
  function draw() {
    const d = host.doc(), id = host.layer();
    if (editing && !(d.moves || []).includes(editing)) { editing = null; go.textContent = "Move the layer"; cancel.hidden = true; }
    const mine = (d.moves || []).filter((m) => m.layer === id);
    list.replaceChildren(...(mine.length ? [el("p.sprite-hint", {}, "Moves on this layer:")] : []), ...mine.map((m) => {
      const parts = m.shape ? ["shape tween"] : [];
      if (m.dx || m.dy) parts.push(`${m.dx >= 0 ? "+" : ""}${m.dx}, ${m.dy >= 0 ? "+" : ""}${m.dy} px`);
      if (m.o0 !== 1 || m.o1 !== 1) parts.push(`opacity ${Math.round(m.o0 * 100)} to ${Math.round(m.o1 * 100)} %`);
      const name = (EASES.find(([v]) => v === m.ease) || [, m.ease])[1];
      return el("div.sprite-move" + (editing === m ? ".on" : ""), {},
        el("span", { title: m.shape ? "The start frame's shape turning into the end frame's" : m.carry ? "The start frame's picture, carried along" : "Each frame's own picture, shifted" },
          `Frames ${m.from + 1}-${m.to + 1}: ${parts.join(", ")}, ${String(name).toLowerCase()}`),
        el("button.small", { type: "button", onclick: () => edit(m) }, "Change"),
        el("button.small", { type: "button", onclick: () => remove(m) }, "Take out"));
    }));
  }

  const body = el("div.sprite-fx-body", { hidden: true },
    el("p.sprite-hint", {}, "The current layer, from one frame to another:"),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "From frame", from), el("label.sprite-size", {}, "to", to)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Move x", dx), el("label.sprite-size", {}, "y", dy)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Opacity %", fade0), el("label.sprite-size", {}, "to", fade1)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Ease", curve)),
    el("label.sprite-size", {}, "What moves", carry),
    el("div.sprite-row", {}, go, cancel),
    list);
  const toggle = el("button.small", { type: "button", "aria-expanded": "false", onclick: (e) => {
    body.hidden = !body.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!body.hidden));
    if (!body.hidden) { fill(); draw(); }
  } }, "Show motion");
  const section = el("section", {}, el("h3", {}, "Motion"),
    el("p.sprite-hint", {}, "Move, fade or shape-tween a layer across frames, eased. Moves stay listed, to change or take out later."), toggle, body);
  section.refresh = () => { if (!body.hidden) draw(); };   // the editor calls it when the layer, frames or undo change things
  return section;
}

function copy(c) {
  const out = D.canvas(c.width, c.height);
  D.ctx(out).drawImage(c, 0, 0);
  return out;
}

// A short fingerprint of a cel's pixels (FNV-1a over the RGBA bytes).
function fingerprint(c) {
  const px = D.ctx(c).getImageData(0, 0, c.width, c.height).data;
  let h = 0x811c9dc5;
  for (let i = 0; i < px.length; i++) h = Math.imul(h ^ px[i], 0x01000193);
  return (h >>> 0).toString(36);
}

function loadAll(map) {
  return Promise.all(Object.entries(map).map(([i, src]) => new Promise((ok, fail) => {
    const img = new Image();
    img.onload = () => ok([i, img]);
    img.onerror = () => fail(new Error("a saved frame could not be read"));
    img.src = src;
  }))).then(Object.fromEntries);
}
