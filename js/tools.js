// Tools: a form for each tool, built from its tool.json inputs, so a new
// plug-in shows up here with no UI code.
import { el, get, link, send } from "./api.js";
import { outputs } from "./jobs.js";

export async function render(view, [toolId]) {
  const tools = await get("/api/tools");
  view.append(el("div", {}, el("h1", {}, "Tools"),
    el("p.lede", {}, "Each tool is a plug-in folder (tools/<id>/tool.json + run.py). Runs go on the one-at-a-time queue; results land in Jobs.")));
  const tool = tools.find((t) => t.id === toolId) || tools[0];
  if (!tool) return view.append(el("p.empty", {}, "No tools installed."));
  view.append(el("div.row", {}, tools.map((t) => el("a.button" + (t.id === tool.id ? ".on" : ""), { href: `#tools/${t.id}` }, t.name))));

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
    form.append(el("label.field", {}, el("span.label", {}, spec.label || name), input));
  }
  const result = el("div.outputs", {});
  const run = el("button.primary", { onclick: async () => {
    const inputs = {};
    for (const [name, { input, spec }] of Object.entries(fields)) inputs[name] = spec.type === "number" ? Number(input.value) : input.value;
    run.disabled = true;
    result.replaceChildren(el("p.lede", {}, "Queued…"));
    try {
      const job = await send("POST", `/api/tools/${tool.id}/run`, { inputs });
      follow(job.id, result, () => (run.disabled = false));
    } catch (e) {
      result.replaceChildren(el("p.error", {}, e.message));
      run.disabled = false;
    }
  } }, "Run");
  form.append(el("div.row", {}, run));

  view.append(el("section.panel.tool-card", {},
    el("h2", {}, tool.name), el("p", {}, tool.summary),
    el("p.lede", {}, `Licence: ${tool.licence || "not recorded"}. `, tool.source ? link(tool.source, "Source") : null),
    form, result));
}

function follow(jobId, box, finished) {
  const timer = setInterval(async () => {
    const job = await get(`/api/jobs/${jobId}`);
    const working = job.status === "queued" || job.status === "running";
    box.replaceChildren(el("p.lede", {}, `${job.status}`), working && job.log.length ? el("div.log", {}, job.log.slice(-8).join("\n")) : null);
    if (job.status === "done" || job.status === "failed") {
      clearInterval(timer);
      finished();
      if (job.status === "failed") box.append(el("p.error", {}, `The tool stopped: ${job.error.split("\n")[0]}`),
        el("p.lede", {}, "The full log is on the ", el("a", { href: "#logs" }, "Logs page"), "."));
      else box.append(outputs(job));
    }
  }, 1500);
}
