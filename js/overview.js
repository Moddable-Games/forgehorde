// Overview: everything ForgeHorde is working on, in one place. What is running,
// how far the Moddable model has come, then each project with its tools,
// trials, open roadmap steps, evaluation scores and open issues.
import { el, get, link, pageHead } from "./api.js";
import { historyPanel } from "./history.js";
import { reviewsPanel } from "./reviews.js";

const STATUS = { idea: "", reading: ".warn", trying: ".warn", adopted: ".ok", parked: "", rejected: ".bad",
  done: ".ok", now: ".warn", next: ".cool" };

export async function render(view) {
  const o = await get("/api/overview");
  view.append(pageHead("Overview", o.intro));
  const names = Object.fromEntries(o.projects.map((p) => [p.id, p.name]));
  view.append(await reviewsPanel());
  view.append(running(o.running));
  view.append(el("div.projects", {}, o.projects.map((p) => project(p, names))));
  if (o.bench) view.append(bench(o.bench));
  view.append(await historyPanel());
}

function running(jobs) {
  return el("section.panel.panel-pad.now-strip", {},
    el("span.label", {}, "Running now"),
    jobs.length
      ? el("ul.now-list", {}, jobs.map((j) => el("li", {},
        el("span.pill" + (j.status === "running" ? ".warn" : ""), {}, j.status), " ",
        link(`#jobs`, j.kind), el("span.machine.small", {}, ` ${j.last}`))))
      : el("span.muted", {}, "Nothing: the machine is free for the next heavy job."));
}

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// The steps towards a model of a project's own, as one track.
function ladder(steps) {
  const done = steps.filter((s) => s.done).length;
  return el("div.ladder", {},
    el("h3.label", {}, "Progress", el("span.machine", {}, ` · ${done} of ${steps.length} steps`)),
    el("ol.ladder-track", {}, steps.map((s) => el("li.rung" + (s.done ? ".done" : ""), {},
      el("span.rung-mark", { "aria-hidden": "true" }),
      el("strong", {}, s.step),
      el("span.small.muted", {}, s.evidence)))));
}

function project(p, names) {
  const open = p.steps.open;
  const tried = p.research.filter((r) => r.status !== "idea");
  const ideas = p.research.filter((r) => r.status === "idea");
  return el("section.panel.project", { id: `project-${p.id}` },
    el("div.panel-head", {}, el("h2", {}, p.name),
      p.ladder ? [link("#corpus", "Corpus"), link("#evals", "Evals")] : null,
      p.repo ? el("span.small.muted", {}, link(`https://github.com/${p.repo}`, p.repo)) : null),
    el("p.lede", {}, p.why),
    p.builds_on ? el("p.small", {}, "Builds on ", el("a", { href: `#overview`, onclick: (e) => {
      e.preventDefault(); document.getElementById(`project-${p.builds_on}`)?.scrollIntoView({ behavior: "smooth" });
    } }, names[p.builds_on]), ": it needs that model first, then a persona and a way to draft replies for approval.") : null,
    p.ladder ? ladder(p.ladder) : null,
    grid([
      p.tools.length || p.planned.length ? column("Tools", [
        ...p.tools.map((t) => el("li", {}, el("span.pill" + (t.ready ? ".ok" : ""), {}, t.ready ? "ready" : "missing"),
          " ", t.ready ? link(`#tools/${t.id}`, t.name) : t.name)),
        ...p.planned.map((x) => el("li", {}, el("span.pill", {}, "planned"), " ", x)),
      ]) : null,
      p.research.length ? column("Trials and research", [
        ...tried.map((r) => el("li", {}, el("span.pill" + (STATUS[r.status] ?? ""), {}, r.status), " ",
          link("#research", r.name), el("span.small.muted.block", {}, r.verdict))),
        ideas.length ? el("li", {}, el("span.pill", {}, `${ideas.length} ideas`), " ",
          ideas.flatMap((r, i) => [i ? ", " : "", link("#research", r.name)])) : null,
      ].filter(Boolean)) : null,
      p.steps.done.length || open.length || p.later ? column("Next on the roadmap", open.map((s) => el("li", {},
        el("span.pill" + (STATUS[s.status] ?? ""), {}, s.status), " ", s.text,
        s.result ? el("span.small.muted.block", {}, s.result) : null)),
        p.later ? `Nothing marked now or next; ${plural(p.later, "step")} for later.` : "Nothing marked now or next.",
        `${plural(p.steps.done.length, "step")} done`) : null,
    ]),
    p.eval || p.issues ? el("div.project-foot", {},
      p.eval ? evalLine(p.eval) : null,
      p.issues ? issuesLine(p.issues) : null) : null);
}

// Only the columns that have something in them; none at all, no grid.
function grid(columns) {
  const shown = columns.filter(Boolean);
  return shown.length ? el(`div.project-grid.cols-${shown.length}`, {}, shown) : null;
}

function column(title, items, empty = "", note = "") {
  return el("div.project-col", {},
    el("h3.label", {}, title, note ? el("span.machine", {}, ` · ${note}`) : null),
    items.length ? el("ul.plain", {}, items) : el("p.empty.small", {}, empty));
}

function evalLine(e) {
  const best = e.scores[0];
  return el("p.small", {}, el("strong", {}, "Evaluation: "), link("#evals", `${e.items} questions`),
    best ? [", best ", el("span.machine", {}, `${best.right} of ${best.of}`), ` (${best.model.replace(/^ollama:/, "")}, ${best.retrieval ? "with retrieval" : "closed book"})`]
      : ", no model run yet");
}

function issuesLine(i) {
  if (i.error) return el("p.small.muted", {}, `Issues: could not read (${i.error})`);
  return el("p.small", {}, el("strong", {}, "Open issues: "), link(i.url, el("span.machine", {}, String(i.open))),
    i.newest.length ? el("span.muted", {}, `, newest: ${i.newest.map((n) => `#${n.number} ${n.title}`).join("; ")}`) : null);
}

function bench(s) {
  return el("section.panel", {},
    el("div.panel-head", {}, el("h2", {}, "Coding bench, last suite"), el("span.grow"), link("#bench", "Bench")),
    el("div.scroll-x", {}, el("table.list.board", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Model"), el("th", {}, "Tests passed"), el("th", {}, "Speed"), el("th", {}, "Time"))),
      el("tbody", {}, s.board.map((b) => el("tr", {},
        el("td", {}, b.model.replace(/^ollama:/, "")),
        el("td.num", {}, `${b.passed} of ${b.total}`),
        el("td.num.machine", {}, b.tokens_per_s ? `${b.tokens_per_s} tok/s` : ""),
        el("td.num.machine", {}, `${Math.round(b.seconds / 60)} min`)))))));
}
