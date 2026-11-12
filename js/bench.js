// Coding bench: one task, several models, answers side by side with their
// speed and whether the task's tests passed.
import { el, get, send } from "./api.js";
import { render as md } from "./md.js";

export async function render(view, [runId]) {
  const [tasks, models, runs] = await Promise.all([get("/api/bench/tasks"), get("/api/models"), get("/api/bench/runs")]);
  const taskSelect = el("select", { "aria-label": "Task" }, tasks.map((t) => el("option", { value: t.id }, t.title)));
  const prompt = el("div.panel", {});
  const showTask = () => {
    const t = tasks.find((x) => x.id === taskSelect.value);
    prompt.replaceChildren(el("div.label", {}, "Prompt"), el("p", {}, t.prompt), t.notes ? el("p.lede", {}, t.notes) : null,
      el("details", {}, el("summary", {}, "Tests"), el("pre", {}, el("code", {}, t.tests))));
  };
  taskSelect.addEventListener("change", showTask);
  if (tasks.length) showTask();

  const picks = el("div.checks", {}, models.map((m) => el("label", {},
    el("input", { type: "checkbox", value: m.id, checked: m.backend === "ollama" ? true : null }),
    `${m.backend === "mlx" ? "MLX " : ""}${m.name}`)));
  const runTests = el("input", { type: "checkbox", checked: true });
  const message = el("p.lede", {});
  const start = el("button.primary", { onclick: async () => {
    const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
    try {
      const job = await send("POST", "/api/bench/run", { task: taskSelect.value, models: chosen, run_tests: runTests.checked });
      message.textContent = `Queued as job ${job.id}. Models answer one at a time; this page refreshes when it is done.`;
      watch(job.id);
    } catch (e) {
      message.textContent = e.message;
    }
  } }, "Run");

  view.append(
    el("div", {}, el("h1", {}, "Coding bench"),
      el("p.lede", {}, "The same task for each model in turn, then the task's tests on each answer. The tests run the model's code locally (separate Python, empty folder, 20 s limit; not a sandbox).")),
    el("div.row", {}, taskSelect, el("label.row", {}, runTests, "Run tests"), start),
    picks, message, prompt);

  const list = el("div.panel", {}, el("div.label", {}, "Past runs"),
    runs.length ? el("div.scroll-x", {}, el("table.list", {},
      el("tr", {}, el("th", {}, "When"), el("th", {}, "Task"), el("th", {}, "Results")),
      runs.map((r) => el("tr", {},
        el("td.num", {}, el("a", { href: `#bench/${r.id}` }, r.when)),
        el("td", {}, r.title),
        el("td", {}, r.results.map((x) => el("span.pill" + (x.passed ? ".ok" : x.passed === false ? ".bad" : ""), {},
          `${x.model.replace(/^ollama:/, "")} ${x.passed ? "pass" : x.passed === false ? "fail" : x.error ? "error" : ""} ${x.tokens_per_s ? x.tokens_per_s + " tok/s" : ""}`))))))) : el("p.empty", {}, "No runs yet."));
  view.append(list);

  if (runId) view.append(await showRun(runId));
}

async function showRun(runId) {
  const run = await get(`/api/bench/runs/${runId}`);
  return el("section", {}, el("h2", {}, `${run.title}, ${run.when}`),
    el("div.bench-grid", {}, run.results.map((r) => el("div.panel.bench-answer", {},
      el("div.row", {}, el("h3.grow", {}, r.model.replace(/^ollama:/, "")),
        r.tests ? el("span.pill" + (r.tests.passed ? ".ok" : ".bad"), {}, r.tests.passed ? "tests pass" : "tests fail") : null),
      el("div.lede.num", {}, [r.stats?.tokens_per_s && `${r.stats.tokens_per_s} tok/s`, r.stats?.tokens && `${r.stats.tokens} tokens`,
        `${r.wall_seconds} s`].filter(Boolean).join(" · ")),
      r.error ? el("p.error", {}, r.error) : md(r.answer),
      r.tests && !r.tests.passed ? el("details", {}, el("summary", {}, "Test output"), el("pre", {}, el("code", {}, r.tests.output))) : null))));
}

function watch(jobId) {
  const timer = setInterval(async () => {
    const job = await get(`/api/jobs/${jobId}`);
    if (job.status === "done" || job.status === "failed") {
      clearInterval(timer);
      location.hash = job.status === "done" ? `#bench/${job.result.run}` : "#jobs";
    }
  }, 3000);
}
