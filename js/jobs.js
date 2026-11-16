// Jobs: everything queued, running or finished, with its files.
import { el, get, pageHead, send } from "./api.js";
import { render as md } from "./md.js";

// The filters in the nav's second row: #jobs/<filter>. Anything else after
// #jobs/ is a job id to open on.
export const FILTERS = [["", "All"], ["active", "Active"], ["tools", "Tools"], ["evals", "Evals"],
  ["bench", "Bench"], ["downloads", "Downloads"], ["failed", "Failed"]];
const KEEP = {
  active: (j) => j.status === "running" || j.status === "queued",
  tools: (j) => j.kind === "tool",
  evals: (j) => j.kind === "eval" || j.kind === "embed-index",
  bench: (j) => j.kind === "bench",
  downloads: (j) => j.kind === "download",
  failed: (j) => j.status === "failed" || j.status === "cancelled",
};
const EMPTY = { active: "Nothing is running or waiting.", failed: "No job has failed." };

export async function render(view, [arg] = []) {
  const keep = KEEP[arg] || (() => true);
  const focus = KEEP[arg] ? null : arg;
  const list = el("div.job-list", {});
  view.append(pageHead("Jobs", "Tool runs, bench runs, evaluations and model downloads, newest first. Two lanes: one heavy job (a big model) and one light job (image checks, small models) run at a time; the rest wait in line. Each finished job records its memory peak."), list);
  // Only cards whose job changed are rebuilt; the rest keep their DOM, so an open
  // details section, a scrolled report or a playing audio player is left alone.
  const shown = new Map();   // job id -> {sig, node}
  const draw = async () => {
    const every = await get("/api/jobs");
    const places = linePlaces(every);   // places in line count every waiting job
    const jobs = every.filter(keep);
    if (!jobs.length) {
      shown.clear();
      list.replaceChildren(el("p.empty", {}, EMPTY[arg] || (every.length ? "No jobs of this kind yet." : "No jobs yet. Runs from the Tools and Bench pages appear here.")));
      return every.some((j) => j.status === "running" || j.status === "queued");
    }
    const nodes = jobs.map((j) => {
      const sig = JSON.stringify([j.status, j.log.length, j.finished, j.error, places[j.id]]);
      const was = shown.get(j.id);
      if (was && was.sig === sig) return was.node;
      const node = card(j, places[j.id]);
      if (was) was.node.replaceWith(node);
      shown.set(j.id, { sig, node });
      return node;
    });
    const ids = new Set(jobs.map((j) => j.id));
    for (const id of [...shown.keys()]) if (!ids.has(id)) shown.delete(id);
    // Re-order only when the list itself changed (a new job, a deleted one).
    const current = [...list.children];
    if (current.length !== nodes.length || nodes.some((n, i) => current[i] !== n)) list.replaceChildren(...nodes);
    return every.some((j) => j.status === "running" || j.status === "queued");
  };
  let live = await draw();
  // #jobs/<id> opens on one job: scrolled to, marked, its details open.
  const target = focus && shown.get(focus)?.node;
  if (target) {
    target.classList.add("focus");
    target.querySelectorAll("details").forEach((d) => { d.open = true; });
    target.scrollIntoView({ block: "start" });
  }
  // Refresh every 3 s while anything is queued or running; stops when the page is left.
  const timer = setInterval(async () => {
    if (live) live = await draw();
  }, 3000);
  return () => clearInterval(timer);
}

// Each waiting job's place in its lane's line: oldest queued runs first.
// Jobs from before the two lanes have no lane and count as heavy.
function linePlaces(jobs) {
  const places = {};
  for (const lane of ["heavy", "light"]) {
    jobs.filter((j) => (j.lane || "heavy") === lane && j.status === "queued")
      .sort((a, b) => a.queued - b.queued)
      .forEach((j, i) => { places[j.id] = `${lane} lane, ${i === 0 ? "next" : `${ordinal(i + 1)} in line`}`; });
  }
  return places;
}

function ordinal(n) {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  return n + (teen ? "th" : { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
}

function card(job, place) {
  const when = new Date(job.queued * 1000).toLocaleString();
  const took = job.finished && job.started ? `${(job.finished - job.started).toFixed(1)} s` : "";
  const status = { done: ".ok", failed: ".bad", running: ".warn", queued: "" }[job.status] ?? "";
  const remove = el("button.small.danger", { onclick: async (e) => {
    await send("DELETE", `/api/jobs/${job.id}`);
    e.target.closest(".panel").remove();
  } }, "Delete");
  const stop = el("button.small.danger", { onclick: async (e) => {
    e.target.disabled = true;
    await send("POST", `/api/jobs/${job.id}/cancel`);
    e.target.textContent = "Cancelling";
  } }, "Cancel");
  const open = job.status === "running" || job.status === "queued";
  return el(`section.panel.job.${job.status}`, {},
    el("div.panel-head", {}, el("h3", {}, title(job)), el("span.pill" + status, {}, job.status),
      open ? stop : remove),
    el("div.meta", {}, el("span", {}, when), took ? el("span", {}, took) : null, el("span", {}, `by ${job.who}`),
      place ? el("span.line-place", {}, place) : null),
    job.kind === "tool" ? el("p.params", {}, Object.entries(job.params.inputs).map(([k, v]) => `${k}: ${String(v).slice(0, 80)}`).join("; ")) : null,
    job.status === "running" && job.log.length ? el("div.log", {}, job.log.slice(-3).join("\n")) : null,
    job.error ? el("p.error", {}, job.error.split("\n")[0], " ", el("a", { href: "#logs" }, "Full log")) : null,
    job.memory ? el("p.machine.small", { title: "Peak while the job ran: the whole machine, then ForgeHorde and its tool processes, Ollama and the MLX model" }, memoryLine(job.memory)) : null,
    job.status === "done" ? outputs(job) : null);
}

function memoryLine(m) {
  const parts = [`Memory peak ${m.peak_used_gb} of ${Math.round(m.total_gb)} GB (from ${m.start_used_gb})`];
  if (m.swap_grew_gb) parts.push(`swap +${m.swap_grew_gb} GB`);
  parts.push(`ForgeHorde and tools ${m.peak_forge_gb} GB`);
  if (m.peak_ollama_gb) parts.push(`Ollama ${m.peak_ollama_gb} GB`);
  if (m.peak_mlx_gb) parts.push(`MLX ${m.peak_mlx_gb} GB`);
  if (m.models?.length) parts.push(`loaded: ${m.models.map((x) => x.replace(/^ollama:/, "")).join(", ")}`);
  return parts.join(", ");
}

function title(job) {
  if (job.kind === "tool") return job.params.tool;
  if (job.kind === "bench") return `bench: ${job.params.task}`;
  if (job.kind === "download") return `download: ${job.params.name || job.params.repo}${job.params.files ? `, ${job.params.files.join(", ")}` : ""}${job.params.backend === "ollama" ? " (Ollama)" : ""}`;
  if (job.kind === "eval") return `eval: ${job.params.set}, ${job.params.models.length} models`;
  return job.kind;
}

// Files a job made: audio plays, images show, the rest download.
export function outputs(job) {
  const box = el("div.outputs", {});
  if (job.kind === "bench") {
    box.append(el("a", { href: `#bench/${job.result.run}` }, "Open the bench run"));
    return box;
  }
  for (const name of job.result?.files || []) {
    const url = `/api/outputs/${job.id}/${name}`;
    if (/\.(wav|mp3|ogg|flac)$/i.test(name)) box.append(el("div.output", {}, el("span.file", {}, name), el("audio", { controls: true, src: url, preload: "none" })));
    else if (/\.(png|jpe?g|webp|gif)$/i.test(name)) box.append(el("div.output", {}, el("span.file", {}, name), el("a", { href: url, target: "_blank" }, el("img", { src: url, alt: name }))));
    else if (/\.(webm|mp4|mov)$/i.test(name)) box.append(el("div.output", {}, el("span.file", {}, name), el("video", { controls: true, loop: true, src: url, preload: "metadata" })));
    else if (/\.md$/i.test(name)) box.append(report(url, name));
    else box.append(el("a", { href: url }, name));
  }
  const data = Object.entries(job.result?.data || {});
  const simple = data.filter(([, v]) => v === null || typeof v !== "object");
  const lists = data.filter(([, v]) => Array.isArray(v) && v.length && typeof v[0] === "object");
  const listed = new Set(lists.map(([k]) => k));
  const other = data.filter(([k, v]) => v !== null && typeof v === "object" && !listed.has(k));
  if (simple.length) box.append(el("div.meta", {}, simple.map(([k, v]) => el("span", {}, `${label(k)}: ${v}`))));
  for (const [k, rows] of lists) box.append(table(label(k), rows));
  for (const [k, v] of other)
    if (!Array.isArray(v) || v.length) box.append(el("details.small", {}, el("summary", {}, label(k)), el("pre", {}, JSON.stringify(v, null, 1))));
  return box;
}

const label = (k) => k.replace(/_/g, " ");

// A list of findings (worst files, worst lines) as a table; nested values as compact text.
function table(title, rows) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  const cell = (v) => v !== null && typeof v === "object"
    ? Object.entries(v).filter(([, x]) => x).map(([a, x]) => `${label(a)} ${x}`).join(", ") : String(v ?? "");
  return el("div.output", {}, el("span.file", {}, title),
    el("div.scroll-x", {}, el("table.list.small", {},
      el("thead", {}, el("tr", {}, cols.map((c) => el("th", {}, label(c))))),
      el("tbody", {}, rows.map((r) => el("tr", {}, cols.map((c) => el("td", {}, cell(r[c])))))))));
}

// A Markdown report shown in place, with the file still a link.
function report(url, name) {
  const body = el("div.report", {}, el("p.small.muted", {}, "Loading the report…"));
  fetch(url).then((r) => r.ok ? r.text() : Promise.reject(new Error(r.statusText)))
    .then((text) => body.replaceChildren(md(text)))
    .catch((e) => body.replaceChildren(el("p.error", {}, `Could not load ${name}: ${e.message}`)));
  return el("div.output", {}, el("a.file", { href: url }, name), body);
}
