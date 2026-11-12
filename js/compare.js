// Compare: one prompt to several models, answers side by side. Models answer
// one after another (each gets the whole machine, so their speeds compare),
// nothing is saved to disk, and "Copy all" gives the prompt and every answer
// as one Markdown digest.
//
// A run is not a job: it streams from Ollama or MLX directly. It lives here,
// outside the page, so leaving the page does not lose it: the stream carries
// on and coming back shows the answers so far (until the browser tab reloads).
import { el, get, pageHead, stream } from "./api.js";
import { absorb, bubble, copyButton, modelName } from "./message.js";
import { promptTools } from "./prompts.js";

let abort = null;
let session = null;   // {prompt, system, results, running, redraw}

const JOB_NAMES = { bench: "the coding bench", eval: "an evaluation", tool: "a tool", download: "a model download" };

export async function render(view) {
  const [models, prompts] = await Promise.all([get("/api/models"), get("/api/prompts")]);
  const handed = takeHanded();
  const prompt = el("textarea", { rows: 4, placeholder: "The message every ticked model answers" });
  prompt.value = handed.prompt || session?.prompt || "";
  const system = el("textarea", { rows: 1, placeholder: "Optional: how every model behaves, e.g. its role, tone and rules" });
  system.value = handed.system || session?.system || "";
  const presets = promptTools(system, prompts);
  const think = el("select", { "aria-label": "Reasoning" },
    el("option", { value: "off" }, "Thinking off"), el("option", { value: "on" }, "Thinking on"), el("option", { value: "default" }, "Model default"));
  const picks = el("div.checks", {}, models.map((m) => el("label", {},
    el("input", { type: "checkbox", value: m.id, checked: m.backend === "ollama" ? true : null }),
    modelName(m.id))));
  const grid = el("div.answers", {});
  const notice = el("p.small.notice", { hidden: true });
  const run = el("button.primary", { onclick: () => go() }, "Run");
  const stop = el("button", { disabled: true, onclick: () => abort?.abort() }, "Stop");
  const copyAll = copyButton(() => digest(session.prompt, session.system, session.results), "Copy all");
  copyAll.disabled = true;

  // Draw the session's answers into this page; called by the stream on every piece.
  const columns = new Map();
  const drawAll = () => {
    if (!session) return;
    for (const answer of session.results) {
      if (!columns.has(answer)) {
        const column = el("section.panel.answer", {});
        columns.set(answer, column);
        grid.append(column);
      }
      columns.get(answer).replaceChildren(head(answer.model), answerBody(answer));
    }
    run.disabled = session.running;
    stop.disabled = !session.running;
    copyAll.disabled = session.running;
  };

  view.append(
    pageHead("Compare", "One prompt to each ticked model in turn, answers side by side. Each model gets the machine to itself, so their speeds compare. A run carries on if you open another page, and is here when you come back; nothing is saved to disk."),
    el("section.panel.setup", {},
      el("label.field", {}, el("span.label", {}, "Prompt"), prompt),
      el("label.field", {}, el("span.label", {}, "System prompt"), system), presets.tools, presets.form,
      el("div.field", {}, el("span.label", {}, "Models"), picks),
      el("div.setup-actions", {}, run, stop, think, el("span.grow"), copyAll), notice),
    grid);
  prompt.focus();
  busyNotice(notice);
  if (session) {
    session.redraw = drawAll;
    drawAll();
  }
  // While a model is still to answer, tick the waiting clocks once a second.
  const clock = setInterval(() => {
    if (session?.results.some((a) => a.state === "asked" && !a.content && !a.thinking)) drawAll();
  }, 1000);
  return () => {
    clearInterval(clock);
    if (session?.redraw === drawAll) session.redraw = null;   // the stream carries on without a page
  };

  async function go() {
    const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
    if (!prompt.value.trim() || !chosen.length || session?.running) return;
    columns.clear();
    grid.replaceChildren();
    busyNotice(notice);
    abort = new AbortController();
    session = { prompt: prompt.value, system: system.value, running: true, redraw: drawAll,
      results: chosen.map((model) => ({ role: "assistant", content: "", thinking: "", model, stats: null, state: "waiting" })) };
    const own = session;
    const redraw = () => own.redraw?.();
    redraw();
    for (const answer of own.results) {
      if (abort.signal.aborted) {
        answer.state = "skipped";
        continue;
      }
      answer.state = "asked";
      answer.asked = Date.now();
      redraw();
      let queued = false;
      try {
        await stream("/api/chat", {
          model: answer.model, message: own.prompt, system: own.system, save: false,
          think: think.value === "default" ? null : think.value === "on",
        }, (piece) => {
          absorb(answer, piece);
          if (answer.content || answer.thinking) answer.state = "answering";   // not on the stream's opening message
          if (!queued) {
            queued = true;
            requestAnimationFrame(() => { queued = false; redraw(); });
          }
        }, abort.signal);
      } catch (e) {
        answer.error = e.name === "AbortError" ? "stopped" : e.message;
      }
      answer.state = "done";
      redraw();
    }
    own.running = false;
    redraw();
  }
}

// What a column shows: its turn still to come, the wait for a first word, or the answer.
function answerBody(answer) {
  if (answer.state === "waiting") return el("p.empty", {}, "Waiting for its turn");
  if (answer.state === "skipped") return el("p.empty", {}, "Not asked: the run was stopped");
  if (answer.state === "asked" && !answer.content && !answer.thinking) {
    const s = Math.round((Date.now() - answer.asked) / 1000);
    return el("p.empty", {}, `Loading the model and waiting for its first word: ${s} s`,
      s > 20 ? el("span.block.small", {}, "A model loading from disk, or another job holding the machine, can take a minute or more.") : null);
  }
  return bubble(answer);
}

// Say so when a heavy job holds the machine: answers then wait for it and come slowly.
async function busyNotice(notice) {
  try {
    const s = await get("/api/status");
    const running = (s.queue || []).find((j) => j.status === "running");
    notice.hidden = !running;
    if (running) notice.textContent = `Heads up: ${JOB_NAMES[running.kind] || running.kind} is running, so it holds the memory and the models. `
      + "Answers here will wait for it and come slowly; for fair speeds, compare when the Jobs page is quiet.";
  } catch {
    notice.hidden = true;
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
