// Evals: question sets with answers quoted from a corpus. One tab per set
// (#evals/<name>); for each, a scoreboard per model, quality against time, a
// form to queue a run, and every question with each model's reply for one
// mode at a time. Long replies show their answer and fold the reasoning away.
import { el, get, pageHead, send, tabs } from "./api.js";
import { qualityPanel } from "./eval-charts.js";

const short = (m) => m.replace(/^ollama:/, "");
const REASONING = 400;   // replies longer than this (characters) fold their reasoning

export async function render(view, [name]) {
  const sets = await get("/api/evals");
  if (!sets.length) {
    view.append(pageHead("Evals", "No evaluation sets yet: add catalog/eval/<name>.json."));
    return;
  }
  const set = sets.find((s) => s.name === name) || sets.find((s) => s.name === "moddable") || sets[0];
  const d = await get(`/api/evals/${set.name}`);
  const problems = Object.keys(d.problems).length;
  // models taken off this machine keep their scores, marked as removed
  const here = new Set((await get("/api/models").catch(() => [])).map((m) => m.id));
  view.append(
    pageHead("Evals", "How well each local model answers questions with a known answer, with and without the corpus."),
    tabs([...sets].sort((a, b) => (a.name !== "moddable") - (b.name !== "moddable"))
      .map((s) => [`#evals/${s.name}`, `${s.title} (${s.items})`]), `#evals/${set.name}`),
    el("p.small.muted.eval-about", {}, d.about),
    set.name === "moddable" ? ladder(await get("/api/ladder").catch(() => [])) : null,
    board(set, here),
    set.compare.length ? await qualityPanel(set.compare, set.items) : null,
    await runForm(set.name, problems, { ...set.embeddings, corpus: set.corpus }),
    questions(d));
}

// ---- scoreboard ------------------------------------------------------------

function board(set, here) {
  const check = Object.keys(set.problems).length;
  return el("section.panel.panel-pad", {},
    el("div.panel-head", {}, el("h2", {}, "Scores"),
      el("span.pill" + (check ? ".bad" : ".ok"), {}, check ? `${check} fail the check` : "every answer checked")),
    set.compare.length
      ? el("div.scroll-x", {}, el("table.list.board", {},
        el("thead", {}, el("tr", {}, el("th", {}, "Model"), el("th", {}, "Closed book"),
          el("th", {}, "Word search"), el("th", {}, "Word and meaning search"), el("th.num", {}, "Gain"))),
        el("tbody", {}, set.compare.map((r) => el("tr", {},
          el("td", {}, short(r.model), here.size && !here.has(r.model) ? gone() : null),
          score(r.closed), score(r.words), score(r.hybrid),
          el("td.num", {}, r.gain === null ? "" : (r.gain > 0 ? "+" : "") + r.gain))))))
      : el("p.empty", {}, "No model has run this set yet."),
    el("details.how", {}, el("summary.small", {}, "How runs are scored"),
      el("ul.small.muted", {},
        el("li", {}, "Closed book: the model answers from its training alone, with no Moddable material. It has no sources, so a right answer there is training or a guess; yes/no questions are a coin toss."),
        el("li", {}, "Word search: each question is sent with the corpus passages a word search (BM25) ranks top. Word and meaning search ranks them with a local embedding model as well."),
        el("li", {}, "Gain: the better search over closed book, which is what the corpus adds before any fine-tuning."),
        el("li", {}, "Points: a reply earns the share of the answer it gets. Both parts of a two-part answer, or every file of an engine fix, is 1 point; one of two is 0.5."),
        el("li", {}, "A reply counts only when it holds the quoted answer or an accepted wording as whole words; never when it says it does not know, or when it was cut off while still reasoning."))));
}

export function gone() {
  return el("span.pill.gone", { title: "No longer on this machine; its scores are kept for comparison" }, "removed");
}

function score(s) {
  if (!s) return el("td.muted.small", {}, "not run");
  const notes = [`fully right ${s.right}`];
  if (s.partly) notes.push(`partly ${s.partly}`);
  if (s.yes_no_of) notes.push(`yes/no ${s.yes_no_right} of ${s.yes_no_of}`);
  if (s.abstained) notes.push(`did not know ${s.abstained}`);
  if (s.no_answer) notes.push(`cut off ${s.no_answer}`);
  const td = el("td", {},
    el("span.board-points", {}, `${s.points}`, el("span.muted", {}, ` of ${s.of}`)),
    el("span.score", {}, scoreBar(s.points / s.of)),
    el("span.block.small.muted", {}, notes.join(", ")),
    el("span.block.small.muted", {}, timing(s)));
  if (s.found !== undefined) td.append(el("span.block.small.muted", {}, `answer in the passages ${s.found}`));
  td.title = `run ${new Date(s.at * 1000).toLocaleString()}`;
  return td;
}

function timing(s) {
  const total = s.seconds >= 90 ? `${Math.round(s.seconds / 60)} min` : `${Math.round(s.seconds)} s`;
  const tokens = s.tokens_out == null ? "" : `, ${Math.round(s.tokens_out / 100) / 10}k tokens out`;
  return `${total}${tokens}`;
}

function scoreBar(share) {
  const i = el("i");
  i.style.width = `${Math.round(share * 100)}%`;
  return i;
}

// ---- run form: folded away, since it is used far less than it is read past --

async function runForm(name, problems, embeddings) {
  const models = await get("/api/models").catch(() => []);
  const picks = el("div.checks", {}, models.filter((m) => m.downloaded !== false).map((m) =>
    el("label", {}, el("input", { type: "checkbox", value: m.id }), " ", short(m.id))));
  const note = el("p.small.muted", {}, "Runs queue behind any other heavy job; each model is unloaded after its turn.");
  const run = (retrieval, search, label) => el("button", { type: "button",
    disabled: problems > 0 || (search === "hybrid" && !embeddings.current), onclick: async () => {
      const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
      try {
        const job = await send("POST", `/api/evals/${name}/run`, { models: chosen, retrieval, search });
        note.replaceChildren("Queued as ", el("a", { href: `#jobs/${job.id}` }, job.id), ". Scores appear here when it finishes.");
      } catch (e) {
        note.replaceChildren(el("span.error", {}, e.message));
      }
    } }, label);
  const index = embeddings.current
    ? el("p.small.muted", {}, `Embedding index: ${embeddings.built.passages} passages with ${embeddings.model}.`)
    : el("p.small", {}, el("span.muted", {}, "Word and meaning search needs the embedding index (a heavy job, a few minutes). "),
      el("button.ghost", { type: "button", onclick: async (e) => {
        try {
          const job = await send("POST", `/api/corpus/${embeddings.corpus}/embed`, {});
          e.target.replaceWith(el("span", {}, "Queued as ", el("a", { href: `#jobs/${job.id}` }, job.id)));
        } catch (err) {
          note.replaceChildren(el("span.error", {}, err.message));
        }
      } }, "Build it"));
  return el("details.panel.panel-pad.run-form", {}, el("summary", {}, el("h2.inline", {}, "Run this set")),
    el("div.stack", {}, picks,
      el("div.row", {}, run(false, "words", "Run closed book"), run(true, "words", "Run with word search"),
        run(true, "hybrid", "Run with word and meaning search")), index, note));
}

// ---- questions -------------------------------------------------------------

function questions(d) {
  if (!d.modes.length) return el("p.empty", {}, "Replies appear here once a model has run the set.");
  let mode = d.modes.find((m) => m.id === "words")?.id || d.modes[0].id;
  const missesOnly = el("input", { type: "checkbox" });
  const list = el("ol.questions", {});
  const modeTabs = el("div.segmented", { role: "group", "aria-label": "Replies from" });
  const drawTabs = () => modeTabs.replaceChildren(...d.modes.map((m) => el("button" + (m.id === mode ? ".on" : ""),
    { type: "button", "aria-pressed": String(m.id === mode), onclick: () => { mode = m.id; drawTabs(); draw(); } },
    m.label[0].toUpperCase() + m.label.slice(1))));
  const draw = () => {
    const shown = d.items.filter((q) => !missesOnly.checked || Object.values(q.replies[mode] || {}).some((r) => r && !r.right));
    list.replaceChildren(...shown.map((q) => question(q, d.kind, q.replies[mode] || {}, d.models)));
    if (!shown.length) list.append(el("li.empty", {}, "Every model got every question right in this mode."));
  };
  missesOnly.addEventListener("change", draw);
  drawTabs();
  draw();
  return el("section.stack", {},
    el("div.row.question-bar", {}, el("h2", {}, "Questions"), modeTabs, el("span.grow"),
      el("label.small", {}, missesOnly, " Only questions a model missed")),
    list);
}

function question(q, kind, replies, models) {
  const answer = kind === "files" ? el("span.machine", {}, (q.files || []).join(", ")) : q.answer;
  // an engine issue is its title, then its text: the title shows, the text folds
  const [head, ...rest] = q.question.split(/\n\s*\n/);
  const body = rest.join("\n\n").trim();
  return el("li.panel.question", {},
    el("p.question-text", {}, kind === "files" && q.issue ? `#${q.issue} ${head}` : head),
    body ? el("details.small", {}, el("summary.muted", {}, kind === "files" ? "Issue text" : "More"),
      el("p.issue-text", {}, body)) : null,
    el("p.small", {}, el("span.muted", {}, kind === "files" ? "Fix changed: " : "Answer: "), answer),
    q.quote ? el("details.small", {}, el("summary.muted", {}, "Source"),
      el("blockquote", {}, q.quote), el("p.machine", {}, q.source)) : null,
    el("ul.plain.replies", {}, models.map((m) => reply(m, replies[m]))));
}

const PILL = { right: ".ok", wrong: ".bad", "partly right": ".warn" };

function reply(model, r) {
  if (!r) return el("li.reply", {}, el("span.pill", {}, "not asked"), el("span.machine", {}, short(model)));
  const label = r.verdict === "partly right" ? `partly (${Math.round(r.score * 100)}%)` : r.verdict;
  const { answer, reasoning } = split(r);
  return el("li.reply", {},
    el("span.pill" + (PILL[r.verdict] || ""), {}, label),
    el("span.machine", {}, short(model)),
    el("span.muted.small", {}, `${r.seconds} s`,
      r.found !== undefined ? (r.found ? ", answer in the passages" : ", answer not in the passages") : ""),
    el("div.reply-text", {}, answer,
      reasoning ? el("details.reasoning", {}, el("summary.small.muted", {}, `Reasoning (${words(reasoning)} words)`),
        el("div.reasoning-text", {}, reasoning)) : null));
}

// The answer to show and the reasoning to fold. A backend that keeps reasoning
// apart gives it as r.thinking; otherwise a long reply is the model thinking
// aloud, and its last paragraph is where it lands (or it never landed).
function split(r) {
  const text = (r.reply || r.error || "(no reply)").trim();
  if (r.thinking) return { answer: text, reasoning: r.thinking };
  const close = text.lastIndexOf("</think>");
  if (close >= 0) {   // reasoning in think tags inside the reply: the answer is what follows
    const after = text.slice(close + 8).trim();
    return { answer: after || el("em.muted", {}, "Reasoned, then gave no answer."), reasoning: text.slice(0, close).replace(/<\/?think>/g, "").trim() };
  }
  if (text.length <= REASONING) return { answer: text, reasoning: "" };
  if (r.verdict === "no answer") return { answer: el("em.muted", {}, "Cut off while still reasoning."), reasoning: text };
  const paras = text.split(/\n\s*\n/).filter((p) => p.trim());
  const last = paras.at(-1).trim();
  return { answer: last.length > REASONING ? last.slice(0, REASONING) + "…" : last, reasoning: text };
}

const words = (t) => t.split(/\s+/).filter(Boolean).length;

// The steps towards a model of a project's own, as one track.
function ladder(steps) {
  if (!steps.length) return null;
  const done = steps.filter((s) => s.done).length;
  return el("div.ladder", {},
    el("h3.label", {}, "Progress", el("span.machine", {}, ` · ${done} of ${steps.length} steps`)),
    el("ol.ladder-track", {}, steps.map((s) => el("li.rung" + (s.done ? ".done" : ""), {},
      el("span.rung-mark", { "aria-hidden": "true" }),
      el("strong", {}, s.step),
      el("span.small.muted", {}, s.evidence)))));
}
