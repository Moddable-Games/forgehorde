// Score history on the Bench page: every eval and bench score by date, one small
// chart per measure (each with its own scale: never two measures on one axis),
// models in fixed colours that follow the model, a legend, hover details on
// every point, and a table view of the same numbers. Corpus size per build below.
import { el, get } from "./api.js";

const SVG = "http://www.w3.org/2000/svg";
const W = 520, H = 190, PAD = { l: 40, r: 16, t: 12, b: 28 };
const short = (m) => m.replace(/^ollama:/, "").replace(/^mlx:mlx-community\//, "mlx ");
const day = (t) => new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const when = (t) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function svg(tag, attrs = {}, ...kids) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.append(...kids.flat(Infinity).filter(Boolean));
  return n;
}

export async function historyPanel() {
  const h = await get("/api/history").catch(() => null);
  if (!h || !h.groups.length) return el("span");
  const slot = Object.fromEntries(h.models.map((m, i) => [m, `series-${(i % 6) + 1}`]));
  const times = h.groups.flatMap((g) => g.series.flatMap((s) => s.points.map((p) => p.at)));
  const t0 = Math.min(...times), t1 = Math.max(...times);
  const tip = el("div.chart-tip", { hidden: true, role: "status" });
  return el("section.panel.panel-pad.history", {},
    el("div.panel-head", {}, el("h2", {}, "Score history")),
    el("p.small.muted", {}, "Every saved run, re-scored with today's rules. A point per run; lines join one model's runs in time."),
    el("ul.legend", {}, h.models.map((m) => el("li", {}, el(`span.swatch.${slot[m]}`, { "aria-hidden": "true" }), short(m)))),
    el("div.history-charts", {}, h.groups.map((g) => chart(g, slot, t0, t1, tip))),
    tip,
    el("details", {}, el("summary.small", {}, "Table view"), table(h)),
    corpusLine(h.corpus));
}

function chart(g, slot, t0, t1, tip) {
  const of = Math.max(...g.series.flatMap((s) => s.points.map((p) => p.of)));
  const span = t1 - t0;
  const x = (t) => span ? PAD.l + (t - t0) / span * (W - PAD.l - PAD.r) : (PAD.l + W - PAD.r) / 2;
  const y = (v) => H - PAD.b - v / of * (H - PAD.t - PAD.b);
  const grid = [0, of / 2, of].map((v) => [
    svg("line", { x1: PAD.l, x2: W - PAD.r, y1: y(v), y2: y(v), class: "grid" }),
    svg("text", { x: PAD.l - 8, y: y(v) + 4, class: "tick", "text-anchor": "end" }, String(Math.round(v)))]);
  const ticks = span ? [t0, t1] : [t0];
  const sameDay = day(t0) === day(t1);
  const label = (t) => sameDay ? new Date(t * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : day(t);
  const xs = ticks.map((t, i) => svg("text", { x: x(t), y: H - 8, class: "tick",
    "text-anchor": span ? (i ? "end" : "start") : "middle" }, label(t)));
  const marks = g.series.map((s) => {
    const pts = s.points;
    const line = pts.length > 1 ? svg("polyline", { class: `line ${slot[s.model]}`,
      points: pts.map((p) => `${x(p.at)},${y(p.value)}`).join(" ") }) : null;
    const dots = pts.map((p) => {
      const text = `${short(s.model)}: ${p.value} of ${p.of}, ${when(p.at)}`;
      const show = (e) => {
        tip.textContent = text;
        tip.hidden = false;
        const box = e.currentTarget.ownerSVGElement.getBoundingClientRect();
        const host = tip.parentElement.getBoundingClientRect();
        tip.style.left = `${box.left - host.left + x(p.at) / W * box.width + 10}px`;
        tip.style.top = `${box.top - host.top + y(p.value) / H * box.height - 30}px`;
      };
      const hit = svg("g", { class: "hit", tabindex: "0", "aria-label": text },
        svg("circle", { cx: x(p.at), cy: y(p.value), r: 12, class: "target" }),
        svg("circle", { cx: x(p.at), cy: y(p.value), r: 4.5, class: `dot ${slot[s.model]}` }));
      for (const ev of ["mouseenter", "focus"]) hit.addEventListener(ev, show);
      for (const ev of ["mouseleave", "blur"]) hit.addEventListener(ev, () => { tip.hidden = true; });
      return hit;
    });
    return [line, ...dots];
  });
  return el("figure.history-chart", {},
    el("figcaption.label", {}, g.title, el("span.machine", {}, ` · out of ${of}`)),
    svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${g.title}, scores over time` }, grid, xs, marks));
}

function table(h) {
  const rows = h.groups.flatMap((g) => g.series.flatMap((s) => s.points.map((p) => ({ g: g.title, m: short(s.model), p }))))
    .sort((a, b) => b.p.at - a.p.at);
  return el("div.scroll-x", {}, el("table.list", {},
    el("thead", {}, el("tr", {}, el("th", {}, "When"), el("th", {}, "Measure"), el("th", {}, "Model"), el("th", {}, "Score"))),
    el("tbody", {}, rows.map((r) => el("tr", {}, el("td.machine.small", {}, when(r.p.at)), el("td", {}, r.g),
      el("td", {}, r.m), el("td.num", {}, `${r.p.value} of ${r.p.of}`))))));
}

function corpusLine(corpora) {
  const parts = corpora.flatMap((c, i) => [i ? "; " : "", `${c.name}: `,
    ...c.points.flatMap((p, j) => [j ? ", " : "", el("span.machine", {}, `${p.documents} docs, ${(p.chars / 1e6).toFixed(1)} M chars`), ` (${day(p.at)})`])]);
  return el("p.small", {}, el("strong", {}, "Corpus builds: "), ...parts.filter((x) => x !== ""));
}
