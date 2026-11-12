// Compare: one prompt to several models, answers side by side. Models answer
// one after another (each gets the whole machine, so their speeds compare),
// nothing is saved, and "Copy all" gives the prompt and every answer as one
// Markdown digest.
import { el, get, pageHead, stream } from "./api.js";
import { absorb, bubble, copyButton, modelName } from "./message.js";
import { promptTools } from "./prompts.js";

let abort = null;

export async function render(view) {
  const [models, prompts] = await Promise.all([get("/api/models"), get("/api/prompts")]);
  const handed = takeHanded();
  const prompt = el("textarea", { rows: 4, placeholder: "The message every ticked model answers" });
  prompt.value = handed.prompt || "";
  const system = el("textarea", { rows: 1, placeholder: "Optional: how every model behaves, e.g. its role, tone and rules" });
  system.value = handed.system || "";
  const presets = promptTools(system, prompts);
  const think = el("select", { "aria-label": "Reasoning" },
    el("option", { value: "off" }, "Thinking off"), el("option", { value: "on" }, "Thinking on"), el("option", { value: "default" }, "Model default"));
  const picks = el("div.checks", {}, models.map((m) => el("label", {},
    el("input", { type: "checkbox", value: m.id, checked: m.backend === "ollama" ? true : null }),
    modelName(m.id))));
  const grid = el("div.answers", {});
  const results = [];
  const run = el("button.primary", { onclick: () => go() }, "Run");
  const stop = el("button", { disabled: true, onclick: () => abort?.abort() }, "Stop");
  const copyAll = copyButton(() => digest(prompt.value, system.value, results), "Copy all");
  copyAll.disabled = true;

  view.append(
    pageHead("Compare", "One prompt to each ticked model in turn, answers side by side. Each model gets the machine to itself, so their speeds compare. Nothing is saved."),
    el("section.panel.setup", {},
      el("label.field", {}, el("span.label", {}, "Prompt"), prompt),
      el("label.field", {}, el("span.label", {}, "System prompt"), system), presets.tools, presets.form,
      el("div.field", {}, el("span.label", {}, "Models"), picks),
      el("div.setup-actions", {}, run, stop, think, el("span.grow"), copyAll)),
    grid);
  prompt.focus();

  async function go() {
    const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
    if (!prompt.value.trim() || !chosen.length) return;
    results.length = 0;
    grid.replaceChildren();
    run.disabled = true;
    stop.disabled = false;
    copyAll.disabled = true;
    abort = new AbortController();
    const columns = chosen.map((model) => {
      const answer = { role: "assistant", content: "", thinking: "", model, stats: null };
      results.push(answer);
      const column = el("section.panel.answer", {}, head(model), el("p.empty", {}, "Waiting for its turn"));
      grid.append(column);
      return { answer, column };
    });
    for (const { answer, column } of columns) {
      if (abort.signal.aborted) break;
      const draw = () => column.replaceChildren(head(answer.model), bubble(answer));
      draw();
      let queued = false;
      try {
        await stream("/api/chat", {
          model: answer.model, message: prompt.value, system: system.value, save: false,
          think: think.value === "default" ? null : think.value === "on",
        }, (piece) => {
          absorb(answer, piece);
          if (!queued) {
            queued = true;
            requestAnimationFrame(() => { queued = false; draw(); });
          }
        }, abort.signal);
      } catch (e) {
        answer.error = e.name === "AbortError" ? "stopped" : e.message;
      }
      draw();
    }
    run.disabled = false;
    stop.disabled = true;
    copyAll.disabled = false;
  }
}

function head(model) {
  return el("div.panel-head", {}, el("h3", {}, modelName(model)));
}

function digest(prompt, system, results) {
  const parts = [`## Prompt\n\n${prompt}`];
  if (system.trim()) parts.push(`## System prompt\n\n${system}`);
  for (const r of results) {
    const s = r.stats || {};
    const speed = [s.tokens_per_s && `${s.tokens_per_s} tok/s`, s.tokens && `${s.tokens} tokens`, s.seconds && `${s.seconds} s`].filter(Boolean).join(", ");
    parts.push(`## ${r.model.replace(/^ollama:/, "")}${speed ? ` (${speed})` : ""}\n\n${r.content || r.error || "(no answer)"}`);
  }
  return parts.join("\n\n");
}

function takeHanded() {
  try {
    const raw = sessionStorage.getItem("forge.compare");
    sessionStorage.removeItem("forge.compare");
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}
