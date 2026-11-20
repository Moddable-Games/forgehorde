// Layer motion in the Sprite editor: the current layer moves and fades over a run of
// frames along an ease (the same eases as the Video editor's keys, js/fx/ease.js).
// Moves are whole pixels, so the art stays crisp. It is baked into the cels as one undo
// step: either frame A's picture carried along (a coin flying up, a ghost drifting
// across) or each frame's own picture shifted (an effect layer drifting while it plays).
import { el } from "../api.js";
import { EASES, ease } from "../fx/ease.js";
import * as D from "./doc.js";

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
    el("option", { value: "own" }, "Each frame's own picture, shifted"));

  function fill() {
    const n = host.doc().frames.length;
    from.max = to.max = n;
    from.value = host.frame() + 1;
    to.value = n;
  }

  function apply() {
    const d = host.doc(), n = d.frames.length, id = host.layer();
    const a = Math.min(n, Math.max(1, Math.round(+from.value || 1))) - 1;
    const b = Math.min(n, Math.max(1, Math.round(+to.value || n))) - 1;
    if (b <= a) { host.note("Pick a later end frame than the start frame.", true); return; }
    const mx = Math.round(+dx.value || 0), my = Math.round(+dy.value || 0);
    const o0 = Math.min(100, Math.max(0, +fade0.value)) / 100, o1 = Math.min(100, Math.max(0, +fade1.value)) / 100;
    if (!mx && !my && o0 === 1 && o1 === 1) { host.note("Nothing to do: give it a move or a fade.", true); return; }
    host.structural(() => {
      const start = copy(d.frames[a].cels[id]);
      for (let i = a; i <= b; i++) {
        const e = ease(curve.value, (i - a) / (b - a));
        const cel = d.frames[i].cels[id];
        const src = carry.value === "carry" ? start : copy(cel);
        const g = D.ctx(cel);
        g.clearRect(0, 0, cel.width, cel.height);
        g.globalAlpha = o0 + (o1 - o0) * e;
        g.drawImage(src, Math.round(mx * e), Math.round(my * e));
        g.globalAlpha = 1;
      }
    });
    host.note(`Layer moved over frames ${a + 1} to ${b + 1}.`);
  }

  const body = el("div.sprite-fx-body", { hidden: true },
    el("p.sprite-hint", {}, "The current layer, from one frame to another:"),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "From frame", from), el("label.sprite-size", {}, "to", to)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Move x", dx), el("label.sprite-size", {}, "y", dy)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Opacity %", fade0), el("label.sprite-size", {}, "to", fade1)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Ease", curve)),
    el("label.sprite-size", {}, "What moves", carry),
    el("div.sprite-row", {}, el("button.small.primary", { type: "button", onclick: apply }, "Move the layer")));
  const toggle = el("button.small", { type: "button", "aria-expanded": "false", onclick: (e) => {
    body.hidden = !body.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!body.hidden));
    if (!body.hidden) fill();
  } }, "Show motion");
  return el("section", {}, el("h3", {}, "Motion"),
    el("p.sprite-hint", {}, "Move or fade a layer across frames, eased."), toggle, body);
}

function copy(c) {
  const out = D.canvas(c.width, c.height);
  D.ctx(out).drawImage(c, 0, 0);
  return out;
}
