// One chat message, as Chat and Compare draw it, with Copy on every message
// and Compare on prompts (the same prompt to several models side by side).
import { el, send } from "./api.js";
import { render as md } from "./md.js";

// Applies one streamed piece from /api/chat to an answer being built.
export function absorb(answer, piece) {
  if (piece.replace) Object.assign(answer, piece.replace);
  if (piece.delta) answer.content += piece.delta;
  if (piece.thinking) answer.thinking += piece.thinking;
  if (piece.done) answer.stats = piece.done;
  if (piece.sources) Object.assign(answer, { sources: piece.sources, search: piece.search, corpus: piece.corpus });
  if (piece.error) {
    answer.error = piece.error;
    answer.errorCode = piece.code;
  }
  return answer;
}

export function copyButton(getText, label = "Copy") {
  const button = el("button.small.ghost", { type: "button", title: "Copy to the clipboard" }, label);
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(getText());
      button.textContent = "Copied";
    } catch {
      button.textContent = "Copy failed";
    }
    setTimeout(() => (button.textContent = label), 2000);
  });
  return button;
}

// Opens Compare with this prompt (and system prompt) filled in.
export function compareLink(prompt, system) {
  return el("button.small.ghost", { type: "button", title: "Send this prompt to several models", onclick: () => {
    try { sessionStorage.setItem("forge.compare", JSON.stringify({ prompt, system })); } catch { /* storage off */ }
    location.hash = "#compare";
  } }, "Compare");
}

export function bubble(m, { system = "" } = {}) {
  if (m.role === "user") {
    return el("div.msg.user-wrap", {},
      el("div.msg.user", {}, m.content),
      el("div.msg-actions", {}, copyButton(() => m.content), compareLink(m.content, system)));
  }
  const stats = m.stats;
  const speed = [stats?.tokens_per_s && `${stats.tokens_per_s} tok/s`, stats?.tokens && `${stats.tokens} tokens`,
    stats?.seconds && `${stats.seconds} s`].filter(Boolean).join(", ");
  const meta = el("span.meta", {}, el("span", {}, modelName(m.model)), speed ? el("span.machine", {}, speed) : null,
    stats?.thinks_regardless ? el("span", { title: "This model opens a think block whatever the switch says; its reasoning is under Thinking" }, "thinks regardless of the switch") : null);
  return el("div.msg.assistant", {},
    m.thinking ? el("details", {}, el("summary", {}, m.content ? "Thinking" : "Thinking…"), el("div", {}, m.thinking)) : null,
    el("div.body", {}, m.content ? md(m.content) : el("span.empty", {}, m.error ? "" : "…")),
    m.error ? el("p.error", {}, m.error) : null,
    m.errorCode === "not_downloaded" ? downloadButton(m.model) : null,
    m.sources?.length ? sources(m) : null,
    el("div.msg-actions", {}, meta, m.content ? copyButton(() => m.content) : null));
}

// The passages a corpus search gave the model, each openable to read what it saw.
function sources(m) {
  const how = m.search === "hybrid" ? "meaning and words" : "words";
  return el("details.sources", {}, el("summary", {}, `Sources: ${m.sources.length} passages from ${m.corpus || "the corpus"} (search by ${how})`),
    el("ol", {}, m.sources.map((s) => el("li", {}, el("details", {},
      el("summary", {}, el("code", {}, s.doc), el("span.muted.small", {}, ` passage ${s.n + 1}`)),
      el("pre.source-text", {}, s.text))))));
}

// For a model not on disk yet: queue its download (a job) and go to Jobs to watch it.
function downloadButton(model) {
  return el("button.primary", { type: "button", onclick: async (e) => {
    e.target.disabled = true;
    try {
      await send("POST", "/api/models/download", { model });
      location.hash = "#jobs";
    } catch (err) {
      e.target.replaceWith(el("p.error", {}, err.message));
    }
  } }, "Download it now");
}

// A model id as people say it: no backend prefix, no publisher.
export function modelName(id = "") {
  return id.replace(/^ollama:/, "").replace(/^mlx:(mlx-community\/)?/, "MLX ")
    .replace(/^remote:([^:]+):(.+)$/, "$2 on $1");
}
