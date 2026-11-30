// Coding bench: one task, several models, answers side by side with their
// speed and whether the task's tests passed.
import { el, get, pageHead, send } from "./api.js";
import { modelName } from "./message.js";
import { gone } from "./evals.js";
import { render as md } from "./md.js";
import { historyPanel } from "./history.js";

export async function render(view, [runId, suiteId]) {
  const [tasks, models, runs, suites] = await Promise.all([get("/api/bench/tasks"), get("/api/models"), get("/api/bench/runs"),
    get("/api/bench/suites")]);
  const taskSelect = el("select", { "aria-label": "Task" },
    el("option", { value: "all" }, `Every task (${tasks.length}): a scoreboard`),
    tasks.map((t) => el("option", { value: t.id }, t.title)));
  const prompt = el("div.task-prompt", {});
  const showTask = () => {
    const t = tasks.find((x) => x.id === taskSelect.value);
    if (!t) return prompt.replaceChildren(el("span.label", {}, "Every task, model by model"),
      el("p.small", {}, `Each ticked model answers all ${tasks.length} tasks before the next one loads; the scoreboard counts the tests each passes. Allow a few minutes per model.`),
      el("p.muted.small", {}, tasks.map((x) => x.title).join(", ")));
    prompt.replaceChildren(el("span.label", {}, "What each model is asked"), el("p", {}, t.prompt), t.notes ? el("p.lede.small", {}, t.notes) : null,
      el("details", {}, el("summary", {}, "Tests"), el("pre", {}, el("code", {}, t.tests))));
  };
  taskSelect.addEventListener("change", showTask);
  if (tasks.length) showTask();

  const picks = el("div.checks", {}, models.map((m) => el("label", {},
    el("input", { type: "checkbox", value: m.id, checked: m.backend === "ollama" ? true : null }),
    modelName(m.id))));
  const runTests = el("input", { type: "checkbox", checked: true });
  const message = el("p.lede.small", {});
  const start = el("button.primary", { onclick: async () => {
    const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
    try {
      const job = await send("POST", "/api/bench/run", { task: taskSelect.value, models: chosen, run_tests: runTests.checked });
      message.textContent = `Queued as job ${job.id}. Models answer one at a time; this page opens the result when it is done (progress on the Jobs page).`;
      watch(job.id);
    } catch (e) {
      message.textContent = e.message;
    }
  } }, "Run");

  view.append(
    pageHead("Workbench", `${tasks.length} coding tasks with tests. The same task goes to each model in turn, then its tests run on each answer (separate Python, empty folder, 20 s limit; not a sandbox).`),
    el("section.panel.setup", {},
      el("label.field", {}, el("span.label", {}, "Task"), taskSelect),
      prompt,
      el("div.field", {}, el("span.label", {}, "Models"), picks),
      el("div.setup-actions", {}, start, el("label.row.small", {}, runTests, "Run the tests on each answer"), message)));

  const list = el("section.panel.flush", {}, el("div.panel-head", {}, el("h2", {}, "Past runs")),
    runs.length ? el("div.scroll-x", {}, el("table.list", {},
      el("thead", {}, el("tr", {}, el("th", {}, "When"), el("th", {}, "Task"), el("th", {}, "Results"))),
      el("tbody", {}, runs.map((r) => el("tr", {},
        el("td.when.num", {}, el("a", { href: `#bench/${r.id}` }, r.when)),
        el("td", {}, r.title),
        el("td", {}, el("div.row", {}, r.results.map((x) => el("span.pill" + (x.passed ? ".ok" : x.passed === false ? ".bad" : ""), {},
          `${modelName(x.model)} ${x.passed ? "pass" : x.passed === false ? "fail" : x.error ? "error" : ""}${x.tokens_per_s ? ", " + x.tokens_per_s + " tok/s" : ""}`))))))))) : el("p.empty.panel-pad", {}, "No runs yet. Pick a task and models above."));
  const board = el("section.panel.flush", {}, el("div.panel-head", {}, el("h2", {}, "Scoreboards")),
    suites.length ? el("div.scroll-x", {}, el("table.list", {},
      el("thead", {}, el("tr", {}, el("th", {}, "When"), el("th", {}, "Tasks"), el("th", {}, "Best"))),
      el("tbody", {}, suites.map((sb) => el("tr", {},
        el("td.when.num", {}, el("a", { href: `#bench/suite/${sb.id}` }, sb.when)),
        el("td.num", {}, sb.tasks.length),
        el("td", {}, sb.board[0] ? `${modelName(sb.board[0].model)}, ${sb.board[0].passed} of ${sb.board[0].total}` : "")))))) :
      el("p.empty.panel-pad", {}, "No scoreboards yet. Pick \"Every task\" above."));

  if (runId === "suite" && suiteId) view.append(showSuite(suites.find((x) => x.id === suiteId), tasks, models));
  else if (runId) view.append(await showRun(runId));
  view.append(board, list, await historyPanel());
}

async function showRun(runId) {
  const run = await get(`/api/bench/runs/${runId}`);
  return el("section.stack", { id: "run" }, el("h2", {}, `${run.title}, ${run.when}`),
    el("div.answers", {}, run.results.map((r) => el("div.panel.answer", {},
      el("div.panel-head", {}, el("h3", {}, modelName(r.model)),
        r.tests ? el("span.pill" + (r.tests.passed ? ".ok" : ".bad"), {}, r.tests.passed ? "tests pass" : "tests fail") : null),
      el("div.machine.speed", {}, [r.stats?.tokens_per_s && `${r.stats.tokens_per_s} tok/s`, r.stats?.tokens && `${r.stats.tokens} tokens`,
        `${r.wall_seconds} s`].filter(Boolean).join(", ")),
      r.error ? el("p.error", {}, r.error) : md(r.answer),
      r.tests && !r.tests.passed ? el("details", {}, el("summary", {}, "Test output"), el("pre", {}, el("code", {}, r.tests.output))) : null))));
}

function showSuite(suite, tasks, models = []) {
  const here = new Set(models.map((m) => m.id));
  if (!suite) return el("p.error", {}, "No such scoreboard.");
  const title = (id) => tasks.find((t) => t.id === id)?.title || id;
  return el("section.panel.flush", { id: "suite" },
    el("div.panel-head", {}, el("h2", {}, `Scoreboard, ${suite.when}`), el("span.muted.small", {}, `${suite.tasks.length} tasks`)),
    el("div.scroll-x", {}, el("table.list.board", {},
      el("thead", {}, el("tr", {}, ["Model", "Tests passed", "", "Speed", "Time", "Failed"].map((h) => el("th", {}, h)))),
      el("tbody", {}, suite.board.map((b) => el("tr", {},
        el("td", {}, el("strong", {}, modelName(b.model)), here.size && !here.has(b.model) ? gone() : null),
        el("td.num", {}, `${b.passed} of ${b.total}`),
        el("td", {}, score(b.passed, b.total)),
        el("td.machine", {}, b.tokens_per_s ? `${b.tokens_per_s} tok/s` : ""),
        el("td.num", {}, `${Math.round(b.seconds)} s`),
        el("td.small", {}, b.failed.length ? b.failed.map((id, i) => [i ? ", " : "", el("a", { href: `#bench/${suite.id}-${id}` }, title(id))]) : "none")))))));
}

function score(passed, total) {
  const bar = el("span.score", { title: `${passed} of ${total}` }, el("i"));
  bar.firstChild.style.width = `${(passed / total) * 100}%`;
  return bar;
}

function watch(jobId) {
  const timer = setInterval(async () => {
    const job = await get(`/api/jobs/${jobId}`);
    if (job.status === "done" || job.status === "failed") {
      clearInterval(timer);
      location.hash = job.status !== "done" ? "#jobs" : job.result.suite ? `#bench/suite/${job.result.suite}` : `#bench/${job.result.run}`;
    }
  }, 3000);
}
