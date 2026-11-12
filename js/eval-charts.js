// Quality against time on the Evals page: one small chart per mode (closed book,
// word search, word and meaning search), a point per model: right answers up,
// time for the whole set across. Up and to the left is better. Colours follow
// the model (same order as the Overview's history); hover or focus a point for
// tokens in and out and seconds per right answer.
import { el, get } from "./api.js";

const SVG = "http://www.w3.org/2000/svg";
const W = 360, H = 220, PAD = { l: 40, r: 18, t: 14, b: 34 };
const MODES = [["closed", "Closed book"], ["words", "Word search"], ["hybrid", "Word and meaning search"]];
const short = (m) => m.replace(/^ollama:/, "").replace(/^mlx:mlx-community\//, "mlx ");
const mins = (s) => s >= 90 ? `${Math.round(s / 60)} min` : `${Math.round(s)} s`;

function svg(tag, attrs = {}, ...kids) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.append(...kids.flat(Infinity).filter(Boolean));
  return n;
}

export async function qualityPanel(rows, of) {
  const order = (await get("/api/history").catch(() => ({ models: [] }))).models;
  const models = [...new Set([...order, ...rows.map((r) => r.model)])];
  const slot = Object.fromEntries(models.map((m, i) => [m, `series-${(i % 6) + 1}`]));
  const used = rows.map((r) => r.model);
  const tip = el("div.chart-tip", { hidden: true, role: "status" });
  const maxTime = Math.max(1, ...rows.flatMap((r) => MODES.map(([m]) => r[m]?.seconds || 0)));
  const charts = MODES.filter(([m]) => rows.some((r) => r[m])).map(([m, title]) => chart(m, title, rows, of, maxTime, slot, tip));
  return el("section.panel.panel-pad.history", {},
    el("div.panel-head", {}, el("h2", {}, "Quality against time")),
    el("p.small.muted", {}, "Right answers against the time the whole set took, per mode. Up and to the left is better. " +
      "Hover a point for tokens read and written (the cost of a run on this machine) and seconds per right answer."),
    el("ul.legend", {}, used.map((m) => el("li", {}, el(`span.swatch.${slot[m]}`, { "aria-hidden": "true" }), short(m)))),
    el("div.history-charts", {}, charts), tip);
}

function chart(mode, title, rows, of, maxTime, slot, tip) {
  const x = (s) => PAD.l + s / maxTime * (W - PAD.l - PAD.r);
  const y = (v) => H - PAD.b - v / of * (H - PAD.t - PAD.b);
  const grid = [0, of / 2, of].map((v) => [
    svg("line", { x1: PAD.l, x2: W - PAD.r, y1: y(v), y2: y(v), class: "grid" }),
    svg("text", { x: PAD.l - 8, y: y(v) + 4, class: "tick", "text-anchor": "end" }, String(Math.round(v)))]);
  const xt = [0, maxTime / 2, maxTime].map((s, i) => svg("text", { x: x(s), y: H - 16, class: "tick",
    "text-anchor": ["start", "middle", "end"][i] }, mins(s)));
  const dots = rows.filter((r) => r[mode]).map((r) => {
    const s = r[mode];
    const tokens = s.tokens_out == null || s.tokens_in == null ? "tokens not recorded for this run" :
      `${s.tokens_in.toLocaleString()} tokens read, ${s.tokens_out.toLocaleString()} written`;
    const text = `${short(r.model)}: ${s.right} of ${s.of} in ${mins(s.seconds)}` +
      (s.seconds_per_right ? `, ${s.seconds_per_right} s per right answer` : "") + `; ${tokens}`;
    const hit = svg("g", { class: "hit", tabindex: "0", "aria-label": text },
      svg("circle", { cx: x(s.seconds), cy: y(s.right), r: 12, class: "target" }),
      svg("circle", { cx: x(s.seconds), cy: y(s.right), r: 5, class: `dot ${slot[r.model]}` }));
    const show = () => {
      tip.textContent = text;
      tip.hidden = false;
      const box = hit.ownerSVGElement.getBoundingClientRect();
      const host = tip.parentElement.getBoundingClientRect();
      tip.style.left = `${Math.min(box.left - host.left + x(s.seconds) / W * box.width + 10, host.width - 320)}px`;
      tip.style.top = `${box.top - host.top + y(s.right) / H * box.height - 30}px`;
    };
    for (const ev of ["mouseenter", "focus"]) hit.addEventListener(ev, show);
    for (const ev of ["mouseleave", "blur"]) hit.addEventListener(ev, () => { tip.hidden = true; });
    return hit;
  });
  return el("figure.history-chart", {},
    el("figcaption.label", {}, title, el("span.machine", {}, ` · right of ${of}, time for the set`)),
    svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${title}: right answers against time per model` },
      grid, xt, svg("text", { x: W - PAD.r, y: H - 2, class: "tick", "text-anchor": "end" }, "time"), dots));
}
