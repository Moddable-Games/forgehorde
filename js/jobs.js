// Jobs: everything queued, running or finished, with its files.
import { el, get, pageHead, send, tabs } from "./api.js";
import { render as md } from "./md.js";
import { reviewsPanel } from "./reviews.js";

// The filters, as tabs on the page: #jobs/<filter>. Anything else after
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
  const bar = el("div.queue-bar", {});
  view.append(pageHead("Jobs", "Tool runs, bench runs, evaluations and model downloads, newest first. Three lanes: one heavy job (a big model), one light job (image checks, small models) and one Code Mode script (which waits on the others) run at a time; the rest wait in line, urgent first, overnight last (and only inside the overnight window). Each finished job records its memory peak."),
    await reviewsPanel(),
    tabs(FILTERS.map(([f, label]) => [f ? `#jobs/${f}` : "#jobs", label]), KEEP[arg] ? `#jobs/${arg}` : "#jobs"), bar, list);
  let barSig = "";
  // Only cards whose job changed are rebuilt; the rest keep their DOM, so an open
  // details section, a scrolled report or a playing audio player is left alone.
  const shown = new Map();   // job id -> {sig, node}
  const draw = async () => {
    const [every, queue, night] = await Promise.all([get("/api/jobs"), get("/api/queue").catch(() => null),
      get("/api/queue/overnight").catch(() => null)]);
    const places = queue ? queuePlaces(queue) : linePlaces(every);   // places in line count every waiting job
    if (queue) {
      const sig = JSON.stringify([queue, night]);
      if (sig !== barSig) { barSig = sig; bar.replaceChildren(...queueBar(queue, () => draw()), ...overnightRow(night)); }
    }
    const jobs = every.filter(keep);
    if (!jobs.length) {
      shown.clear();
      list.replaceChildren(el("p.empty", {}, EMPTY[arg] || (every.length ? "No jobs of this kind yet." : "No jobs yet. Runs from the Tools and Bench pages appear here.")));
      return every.some((j) => j.status === "running" || j.status === "queued");
    }
    const nodes = jobs.map((j) => {
      const sig = JSON.stringify([j.status, j.log.length, j.finished, j.error, places[j.id], j.priority]);
      const was = shown.get(j.id);
      if (was && was.sig === sig) return was.node;
      const node = card(j, places[j.id], () => draw());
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

// The lanes at the top of the page: what runs, how many wait and for how long, pause and
// resume, and cancelling every waiting job of one collection.
const LANE_NAMES = { heavy: "Heavy lane", light: "Light lane", script: "Script lane" };

function queueBar(queue, redraw) {
  const rows = Object.entries(queue).map(([lane, q]) => {
    const running = q.running ? `running ${q.running.label || q.running.tool || q.running.kind}` : "idle";
    const held = q.waiting.filter((w) => w.held).length, ready = q.waiting.length - held;
    const waiting = [ready ? `${ready} waiting, about ${duration(q.total_s)}` : null,
      held ? `${held} held for the overnight window` : null].filter(Boolean).join(", ") || "nothing waiting";
    const toggle = el("button.small", { onclick: async (e) => {
      e.target.disabled = true;
      await send("POST", `/api/queue/${lane}/pause`, { paused: !q.paused });
      redraw();
    } }, q.paused ? "Resume" : "Pause");
    return el("div.queue-lane" + (q.paused ? ".paused" : ""), {},
      el("strong", {}, LANE_NAMES[lane] || lane),
      el("span", {}, q.paused ? (q.running ? `paused: ${running} finishes, then nothing new starts` : "paused") : running),
      el("span.muted", {}, waiting), toggle);
  });
  const collections = [...new Set(Object.values(queue).flatMap((q) => q.waiting.map((w) => w.collection)).filter(Boolean))];
  if (collections.length) {
    const pick = el("select", { "aria-label": "Collection to cancel" },
      ...collections.map((c) => el("option", { value: c }, `${c} (${Object.values(queue).flatMap((q) => q.waiting).filter((w) => w.collection === c).length})`)));
    const go = el("button.small.danger", { onclick: async (e) => {
      e.target.disabled = true;
      await send("POST", "/api/jobs/cancel", { collection: pick.value });
      redraw();
    } }, "Cancel waiting jobs");
    rows.push(el("div.queue-lane", {}, el("strong", {}, "Collection"), pick, go));
  }
  return rows;
}

// The overnight window and the morning summary of the last one.
function overnightRow(night) {
  if (!night) return [];
  const when = night.window ? `${night.window}, ${night.open ? "open now" : "closed now"}` : "any time nothing else waits";
  const waiting = night.waiting ? `${night.waiting} overnight job${night.waiting === 1 ? "" : "s"} waiting` : "no overnight jobs waiting";
  const row = [el("strong", {}, "Overnight"), el("span", {}, when), el("span.muted", {}, waiting)];
  const last = night.last;
  if (last && (last.ran.length || last.waiting.length)) {
    const c = last.counts;
    const day = new Date(last.closed * 1000).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
    const parts = [`${c.done} done`, c.failed ? `${c.failed} failed` : null, c.cancelled ? `${c.cancelled} cancelled` : null].filter(Boolean);
    row.push(el("a" + (c.failed ? ".bad" : ""), { href: "#logs" }, `Last night (to ${day}): ${parts.join(", ")}`));
  }
  return [el("div.queue-lane", {}, ...row)];
}

function duration(s) {
  if (!s) return "unknown time";
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return h ? `${h} h ${m} min` : `${Math.max(m, 1)} min`;
}

// Places in line from the server's real run order (priority, then place), with a start estimate.
function queuePlaces(queue) {
  const places = {};
  for (const [lane, q] of Object.entries(queue)) {
    q.waiting.forEach((w, i) => {
      const when = w.held ? ", waits for the overnight window" : w.starts_in_s ? `, starts in about ${duration(w.starts_in_s)}` : "";
      places[w.id] = `${lane} lane, ${i === 0 ? "next" : `${ordinal(i + 1)} in line`}${when}`;
    });
  }
  return places;
}

// Each waiting job's place in its lane's line: oldest queued runs first.
// Jobs from before the two lanes have no lane and count as heavy.
function linePlaces(jobs) {
  const places = {};
  for (const lane of ["heavy", "light", "script"]) {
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

function card(job, place, redraw) {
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
  // A waiting tool run opens in its tool's form with its inputs; Save changes puts them back
  // on this job (same place in line) instead of queueing a new one.
  const edit = job.status === "queued" && job.kind === "tool" ? el("button.small", { type: "button", title: "Change its prompt or settings before it starts", onclick: () => {
    sessionStorage.setItem("forge-rerun", JSON.stringify({ tool: job.params.tool, inputs: job.params.inputs,
      collection: job.params.collection, label: job.params.label, person: job.params.person, edit: job.id }));
    location.hash = `#tools/${job.params.tool}`;
  } }, "Edit") : null;
  // A failed or cancelled tool run opens in its form with the same inputs, to fix and run again.
  const again = (job.status === "failed" || job.status === "cancelled") && job.kind === "tool" ? el("button.small", { type: "button", title: "Open its tool with the same inputs; change anything, then Run", onclick: () => {
    sessionStorage.setItem("forge-rerun", JSON.stringify({ tool: job.params.tool, inputs: job.params.inputs,
      collection: job.params.collection, label: job.params.label, person: job.params.person }));
    location.hash = `#tools/${job.params.tool}`;
  } }, "Run again") : null;
  const open = job.status === "running" || job.status === "queued";
  return el(`section.panel.job.${job.status}`, {},
    el("div.panel-head", {}, el("h3", {}, title(job)), el("span.pill" + status, {}, job.status),
      edit, again, open ? stop : remove),
    el("div.meta", {}, el("span", {}, when), took ? el("span", {}, took) : null, el("span", {}, `by ${job.who}`),
      el("a.job-id", { href: `#jobs/${job.id}`, title: "This job's own link; quote the id when asking about it" }, job.id),
      place ? el("span.line-place", {}, place) : null),
    job.status === "queued" ? lineControls(job, redraw) : null,
    job.kind === "tool" ? el("p.params", {}, Object.entries(job.params.inputs).map(([k, v]) => `${k}: ${String(v).slice(0, 80)}`).join("; ")) : null,
    job.status === "running" && job.log.length ? el("div.log", {}, job.log.slice(-3).join("\n")) : null,
    job.error ? el("p.error", {}, job.error.split("\n")[0]) : null,
    job.status === "failed" ? whyFailed(job) : null,
    job.memory ? el("p.machine.small", { title: "Peak while the job ran: the whole machine, then ForgeHorde and its tool processes, Ollama and the MLX model" }, memoryLine(job.memory)) : null,
    job.status === "done" ? outputs(job) : null);
}

// Signals a tool can end with: what they mean for whoever reads the card.
const SIGNALS = {
  "-15": "It was stopped from outside (a stop signal) a moment after it began, not by a mistake in its inputs. ForgeHorde records no cancel, so the likeliest cause is the Mac running short of memory. Run again once the machine has room.",
  "-9": "It was killed outright, usually because the Mac ran out of memory. Nothing in its inputs caused it. Run again once the machine has room.",
};
// A failed job's own record: plain words for a known cause, then its last log lines and the trace.
function whyFailed(job) {
  const code = /exit code (-?\d+)/.exec(job.error || "")?.[1];
  const tail = job.log.slice(-20).join("\n");
  return el("details.why-failed", {},
    el("summary", {}, "What went wrong"),
    SIGNALS[code] ? el("p", {}, SIGNALS[code]) : null,
    tail ? [el("h4", {}, "Last lines of its log"), el("div.log", {}, tail)] : null,
    job.trace ? [el("h4", {}, "Where ForgeHorde stopped"), el("div.log", {}, job.trace)] : null);
}

// A waiting job's priority and its place within that priority.
function lineControls(job, redraw) {
  const priority = el("select", { "aria-label": "Priority", title: "Urgent runs before everything else; overnight waits until nothing else is waiting", onchange: async (e) => {
    await send("POST", `/api/jobs/${job.id}/priority`, { priority: e.target.value });
    redraw();
  } }, ...[["urgent", "Urgent"], ["normal", "Normal"], ["overnight", "Overnight"]]
    .map(([v, label]) => el("option", { value: v, selected: (job.priority || "normal") === v }, label)));
  const move = (where, label) => el("button.small", { onclick: async (e) => {
    e.target.disabled = true;
    await send("POST", `/api/jobs/${job.id}/move`, { where });
    redraw();
  } }, label);
  priority.classList.add("priority");
  return el("div.line-controls", {}, priority, move("top", "To the top"), move("up", "Up"), move("down", "Down"), move("bottom", "To the bottom"));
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
  if (job.kind === "tool") return [job.params.label, job.params.collection].filter(Boolean).join(", ") || job.params.tool;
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
