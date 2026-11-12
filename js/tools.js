// Tools: a form for each tool, built from its tool.json inputs, so a new
// plug-in shows up here with no UI code.
import { el, get, link, pageHead, send, tabs } from "./api.js";
import { outputs } from "./jobs.js";

export async function render(view, [toolId]) {
  const tools = await get("/api/tools");
  view.append(pageHead("Tools", "Models wrapped as tools: fill in the form and run. Runs wait their turn on the one-at-a-time queue and stay on the Jobs page."));
  const tool = tools.find((t) => t.id === toolId) || tools[0];
  if (!tool) return view.append(el("p.empty", {}, "No tools installed. A tool is a folder in tools/ with a tool.json and a run.py (see Docs, Writing a tool)."));
  view.append(tabs(tools.map((t) => [`#tools/${t.id}`, t.name]), `#tools/${tool.id}`));

  const fields = {};
  const form = el("div.tool-form", {});
  for (const [name, spec] of Object.entries(tool.inputs || {})) {
    let input;
    if (spec.choices) {
      input = el("select", {}, spec.choices.map((c) => typeof c === "object"
        ? el("option", { value: c.value }, c.label) : el("option", { value: c }, c)));
    } else if (spec.type === "number") {
      input = el("input", { type: "number", min: spec.min, max: spec.max, step: spec.step || "any" });
    } else if (spec.multiline) {
      input = el("textarea", { rows: 4, maxlength: spec.max_length });
    } else {
      input = el("input", { type: "text", maxlength: spec.max_length });
    }
    if (spec.default !== undefined) input.value = spec.default;
    fields[name] = { input, spec };
    form.append(el("label.field", {}, el("span.label", {}, spec.label || name), input,
      spec.help ? el("span.hint", {}, spec.help) : null));
  }
  const result = el("div.tool-result", {});
  const run = el("button.primary", { onclick: async () => {
    const inputs = {};
    for (const [name, { input, spec }] of Object.entries(fields)) inputs[name] = spec.type === "number" ? Number(input.value) : input.value;
    run.disabled = true;
    result.replaceChildren(el("span.pill.warn", {}, "queued"));
    try {
      const job = await send("POST", `/api/tools/${tool.id}/run`, { inputs });
      follow(job.id, result, () => (run.disabled = false));
    } catch (e) {
      result.replaceChildren(el("p.error", {}, e.message));
      run.disabled = false;
    }
  } }, "Run");
  form.append(el("div.row", {}, run));

  view.append(el("div.tool-layout", {},
    el("section.panel.stack", {}, form, result),
    el("aside.panel.tool-about", {},
      el("h2", {}, tool.name), el("p", {}, tool.summary),
      el("dl", {},
        el("dt", {}, "Licence"), el("dd", {}, tool.licence || "not recorded"),
        tool.source ? [el("dt", {}, "Source"), el("dd", {}, link(tool.source, tool.source.replace(/^https?:\/\//, "")))] : null,
        el("dt", {}, "Runs in"), el("dd", {}, `the ${tool.runtime || "forge"} Python environment`)))));
}

function follow(jobId, box, finished) {
  const timer = setInterval(async () => {
    const job = await get(`/api/jobs/${jobId}`);
    const working = job.status === "queued" || job.status === "running";
    box.replaceChildren(el("span.pill" + (working ? ".warn" : job.status === "done" ? ".ok" : ".bad"), {}, job.status), working && job.log.length ? el("div.log", {}, job.log.slice(-8).join("\n")) : null);
    if (job.status === "done" || job.status === "failed") {
      clearInterval(timer);
      finished();
      if (job.status === "failed") box.append(el("p.error", {}, `The tool stopped: ${job.error.split("\n")[0]}`),
        el("p.lede", {}, "The full log is on the ", el("a", { href: "#logs" }, "Logs page"), "."));
      else box.append(outputs(job));
    }
  }, 1500);
}
