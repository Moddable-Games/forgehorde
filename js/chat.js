// Chat: a saved conversation per chat, any local model, a system prompt, and
// the model can be switched mid-conversation (each answer keeps its model).
import { el, get, stream } from "./api.js";
import { absorb, bubble } from "./message.js";

let state = { convo: null, models: [], prompts: [], busy: false, abort: null };

export async function render(view, [cid]) {
  const [models, convos, prompts] = await Promise.all([get("/api/models"), get("/api/conversations"), get("/api/prompts")]);
  state.models = models;
  state.prompts = prompts;
  state.convo = cid ? await get(`/api/conversations/${cid}`) : null;

  const modelSelect = el("select", { id: "model", "aria-label": "Model" },
    models.map((m) => el("option", { value: m.id }, `${m.backend === "mlx" ? "MLX " : ""}${m.name}${m.params ? ` · ${m.params}` : ""}${m.size_gb ? ` · ${m.size_gb} GB` : ""}${m.downloaded === false ? " · not downloaded yet" : ""}`)));
  const saved = localPick();
  modelSelect.value = state.convo?.model || saved || models[0]?.id || "";

  const system = el("textarea", { id: "system", rows: 1, placeholder: "System prompt (optional): how the model behaves for the whole chat, e.g. its role, tone and rules" });
  system.value = state.convo?.system || "";
  const presets = el("select", { "aria-label": "Saved system prompts", title: "Fills the system prompt box; sends nothing", onchange: (e) => {
    const p = prompts.find((x) => x.id === e.target.value);
    if (p) system.value = p.text;
    e.target.value = "";
  } }, el("option", { value: "" }, "Load a system prompt…"), prompts.map((p) => el("option", { value: p.id }, p.name)));
  const think = el("select", { id: "think", "aria-label": "Reasoning" },
    el("option", { value: "off" }, "Thinking off"), el("option", { value: "on" }, "Thinking on"), el("option", { value: "default" }, "Model default"));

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
    el("div.label", {}, "Saved"),
    convos.length ? convos.map((c) => el("a.convo-link" + (c.id === state.convo?.id ? ".on" : ""), { href: `#chat/${c.id}` },
      c.title, el("small", {}, `${c.model.replace(/^ollama:/, "")} · ${c.messages} messages`))) : el("p.empty", {}, "Nothing saved yet."));

  view.append(el("div.chat", {}, side, el("section.chat-main", {},
    el("div.chat-settings", {}, system, presets, modelSelect, think),
    messages,
    el("div.composer", {}, input, el("div.row", {}, sendButton, stopButton)))));

  for (const m of state.convo?.messages || []) messages.append(bubble(m, { system: state.convo.system }));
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
    messages.append(bubble({ role: "user", content: text }, { system: system.value }));
    const answer = { role: "assistant", content: "", thinking: "", model: modelSelect.value, stats: null };
    messages.append(bubble(answer));
    state.abort = new AbortController();
    let queued = false;
    const body = {
      model: modelSelect.value, message: text, conversation_id: state.convo?.id || null, system: system.value,
      think: think.value === "default" ? null : think.value === "on",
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
