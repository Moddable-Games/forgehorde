// Chat: a saved conversation per chat, any local model, a system prompt, and
// the model can be switched mid-conversation (each answer keeps its model).
import { el, get, stream } from "./api.js";
import { absorb, bubble } from "./message.js";
import { promptTools } from "./prompts.js";

let state = { convo: null, models: [], prompts: [], busy: false, abort: null };

export async function render(view, [cid]) {
  const [models, convos, prompts, corpora] = await Promise.all([get("/api/models"), get("/api/conversations"), get("/api/prompts"), get("/api/corpus")]);
  state.models = models;
  state.prompts = prompts;
  state.convo = cid ? await get(`/api/conversations/${cid}`) : null;

  const modelSelect = el("select", { id: "model", "aria-label": "Model" },
    models.map((m) => el("option", { value: m.id }, `${m.backend === "mlx" ? "MLX " : ""}${m.name}${m.params ? ` · ${m.params}` : ""}${m.size_gb ? ` · ${m.size_gb} GB` : ""}${m.downloaded === false ? " · not downloaded yet" : ""}`)));
  const saved = localPick();
  modelSelect.value = state.convo?.model || saved || models[0]?.id || "";

  const system = el("textarea", { id: "system", rows: 3, placeholder: "How the model behaves for the whole chat: its role, tone and rules. Sent before every message." });
  system.value = state.convo?.system || "";
  const presets = promptTools(system, prompts);
  // The system prompt folds away: the toolbar shows its first words.
  const sysBox = el("div.system-box", { hidden: true }, el("label.field", {}, el("span.label", {}, "System prompt"), system),
    presets.tools, presets.form);
  const sysPreview = el("span.sys-preview", {});
  const sysToggle = el("button.sys-toggle", { "aria-expanded": "false", onclick: () => {
    sysBox.hidden = !sysBox.hidden;
    sysToggle.setAttribute("aria-expanded", String(!sysBox.hidden));
    if (!sysBox.hidden) system.focus();
  } }, "System prompt", sysPreview);
  const preview = () => (sysPreview.textContent = system.value.trim() ? system.value.trim().slice(0, 60) : "none");
  system.addEventListener("input", preview);
  preview();
  const think = el("select", { id: "think", "aria-label": "Reasoning" },
    el("option", { value: "off" }, "Thinking off"), el("option", { value: "on" }, "Thinking on"), el("option", { value: "default" }, "Model default"));

  // Answer from a project's own files: each question first fetches its best passages.
  const searchIn = el("select", { id: "search-in", "aria-label": "Answer from" },
    el("option", { value: "" }, "No project files"),
    corpora.filter((c) => c.manifest).map((c) => el("option", { value: c.name }, `Answer from ${c.name} (${c.manifest.documents} files)`)));
  const lastCorpus = lastAsked(state)?.corpus;
  searchIn.value = lastCorpus || "";
  // The characters on the People page go with each question (server: conversations.cast_brief).
  const castBox = el("input", { type: "checkbox", checked: !!lastAsked(state)?.cast });
  // The model guides and runs ForgeHorde's tools itself (server: assistant.py; Ollama models with tools).
  const toolsBox = el("input", { type: "checkbox", checked: !!lastAsked(state)?.tools });
  const usesTools = el("label.chat-cast", { title: "The model looks things up, reads tool inputs and queues runs itself (Ollama models that call tools, such as qwen3.5:9b)" }, toolsBox, " Uses ForgeHorde");
  const knowsCast = el("label.chat-cast", { title: "Each question carries the People page: names, looks, rules (a hidden face, they/them)" }, castBox, " Knows the People");

  const messages = el("div.messages", { id: "messages" });
  const input = el("textarea", { id: "input", rows: 2, placeholder: "Your message (Enter sends, Shift+Enter for a new line)" });
  const sendButton = el("button.primary", { onclick: () => submit() }, "Send");
  const stopButton = el("button", { onclick: () => state.abort?.abort(), disabled: true }, "Stop");
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  });
  modelSelect.addEventListener("change", () => localSave(modelSelect.value));

  const side = el("aside.chat-side", {},
    el("button.primary", { onclick: () => (location.hash = "#chat") }, "New chat"),
    el("div.label", {}, "Saved chats"),
    convos.length ? convos.map((c) => el("a.convo-link" + (c.id === state.convo?.id ? ".on" : ""), { href: `#chat/${c.id}` },
      c.title, el("small", {}, `${c.model.replace(/^ollama:|^mlx:mlx-community\//, "")}, ${c.messages} messages`))) : el("p.empty", {}, "Chats you start are kept here."));

  view.append(el("div.chat", {}, side, el("section.chat-main", {},
    el("div.chat-toolbar", {}, modelSelect, think, searchIn, knowsCast, usesTools, sysToggle),
    sysBox,
    messages,
    el("div.composer", {}, input, el("div.composer-buttons", {}, sendButton, stopButton)))));
  if (!state.convo?.messages?.length) messages.append(el("p.empty", {},
    "Pick a model above and send a message. Each answer shows its model and speed; Compare sends the same prompt to several models."));

  // a saved answer shows the passages its question was given
  let asked = null;
  for (const m of state.convo?.messages || []) {
    if (m.role === "user") asked = m;
    const shown = m.role === "assistant" && asked?.context ? { ...m, sources: asked.context, search: asked.search, corpus: asked.corpus } : m;
    messages.append(bubble(shown, { system: state.convo.system }));
  }
  messages.scrollTop = messages.scrollHeight;
  input.focus();

  async function submit() {
    const text = input.value.trim();
    if (!text || state.busy) return;
    if (!modelSelect.value) return messages.append(el("p.error", {}, "No models yet: pull one with Ollama, then reload."));
    state.busy = true;
    sendButton.disabled = true;
    stopButton.disabled = false;
    input.value = "";
    messages.querySelector(":scope > .empty")?.remove();
    messages.append(bubble({ role: "user", content: text }, { system: system.value }));
    const answer = { role: "assistant", content: "", thinking: "", model: modelSelect.value, stats: null };
    messages.append(bubble(answer));
    state.abort = new AbortController();
    let queued = false;
    const body = {
      model: modelSelect.value, message: text, conversation_id: state.convo?.id || null, system: system.value,
      think: think.value === "default" ? null : think.value === "on",
      ...(searchIn.value ? { corpus: searchIn.value } : {}),
      ...(castBox.checked ? { cast: true } : {}),
      ...(toolsBox.checked ? { tools: true } : {}),
    };
    try {
      await stream("/api/chat", body, (piece) => {
        if (piece.conversation && !state.convo) {
          state.convo = { id: piece.conversation };
          history.replaceState(null, "", `#chat/${piece.conversation}`);
        }
        absorb(answer, piece);
        redraw();
      }, state.abort.signal);
    } catch (e) {
      answer.error = e.name === "AbortError" ? "stopped" : e.message;
    }
    draw();
    state.busy = false;
    sendButton.disabled = false;
    stopButton.disabled = true;
    input.focus();

    // At most one redraw per frame while tokens stream in.
    function redraw() {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        draw();
      });
    }

    function draw() {
      const nearBottom = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 80;
      messages.lastElementChild.replaceWith(bubble(answer));
      if (nearBottom) messages.scrollTop = messages.scrollHeight;
    }
  }
}

function localPick() {
  try { return localStorage.getItem("forge.model"); } catch { return null; }
}

function localSave(v) {
  try { localStorage.setItem("forge.model", v); } catch { /* private window */ }
}

// The latest question in the open chat (its corpus and cast settings carry on).
function lastAsked(state) {
  return [...(state.convo?.messages || [])].reverse().find((m) => m.role === "user");
}
