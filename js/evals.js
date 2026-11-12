// Evals: question sets with answers quoted from a corpus. A scoreboard per
// model, a form to queue a run, and every question with each model's reply,
// so misses can be read rather than just counted.
import { el, get, pageHead, send } from "./api.js";
import { qualityPanel } from "./eval-charts.js";

export async function render(view, [name]) {
  const sets = await get("/api/evals");
  const set = sets.find((s) => s.name === name) || sets[0];
  if (!set) {
    view.append(pageHead("Evals", "No evaluation sets yet: add catalog/eval/<name>.json."));
    return;
  }
  const d = await get(`/api/evals/${set.name}`);
  const problems = Object.keys(d.problems).length;
  view.append(pageHead("Evals", d.about),
    el("div.eval-top", {}, board(set), await runForm(set.name, problems, { ...set.embeddings, corpus: set.corpus })),
    set.compare.length ? await qualityPanel(set.compare, set.items) : el("span"),
    questions(d));
}

function board(set) {
  const check = Object.keys(set.problems).length;
  return el("section.panel.panel-pad", {},
    el("div.panel-head", {}, el("h2", {}, `${set.name}: ${set.items} questions`),
      el("span.pill" + (check ? ".bad" : ".ok"), {}, check ? `${check} fail the check` : "every quote checked")),
    set.compare.length
      ? el("div.scroll-x", {}, el("table.list.board", {},
        el("thead", {}, el("tr", {}, el("th", {}, "Model"), el("th", {}, "Closed book"),
          el("th", {}, "Word search"), el("th", {}, "Word and meaning search"), el("th", {}, "Gain"),
          el("th", {}, "Time (closed / words / both)"))),
        el("tbody", {}, set.compare.map((r) => el("tr", {},
          el("td", {}, r.model.replace(/^ollama:/, "")),
          score(r.closed),
          score(r.words),
          score(r.hybrid),
          el("td.num", {}, r.gain === null ? "" : (r.gain > 0 ? "+" : "") + r.gain),
          el("td.num.small", {}, timing(r.closed), " / ", timing(r.words), " / ", timing(r.hybrid)))))))
      : el("p.empty", {}, "No model has run this set yet."),
    el("p.small.muted", {}, "Closed book: the model answers from its training alone, with no Moddable material. " +
      "Word search: each question is sent with the four corpus passages a word search (BM25) ranks top. " +
      "Word and meaning search: the same, ranked by word search and a local embedding model together. " +
      "Gain is the better search over closed book: what the corpus adds before any fine-tuning; a fine-tuned model will be its own row. " +
      "Points: a reply earns the share of the answer it gets (both parts of a two-part answer, or every file of an engine fix, is 1 point; one of two is 0.5). " +
      "Scoring is strict: a reply is right only when it contains the quoted answer or an accepted wording as whole words, " +
      "and never when it says it does not know or is reasoning cut off before an answer. " +
      "Closed book has no sources, so a right answer there is training or a guess: public games are in every model's training, and yes/no questions are a coin toss."));
}

function score(s) {
  if (!s) return el("td.muted.small", {}, "not run");
  const td = el("td.num", {}, `${s.points} of ${s.of} points`, el("span.score", {}, scoreBar(s.points / s.of)));
  const notes = [`fully right ${s.right}`];
  if (s.partly) notes.push(`partly right ${s.partly}`);
  if (s.yes_no_of) notes.push(`yes/no ${s.yes_no_right} of ${s.yes_no_of}`);
  if (s.abstained) notes.push(`said it did not know ${s.abstained}`);
  if (s.no_answer) notes.push(`no answer ${s.no_answer}`);
  td.append(el("span.block.small.muted", {}, notes.join("; ")));
  if (s.found !== undefined) {
    td.append(el("span.block.small.muted", {}, `answer in passages ${s.found}; missed anyway ${s.missed_with_answer}`));
  }
  td.title = `run ${new Date(s.at * 1000).toLocaleString()}`;
  return td;
}

function timing(s) {
  if (!s) return "-";
  const total = s.seconds >= 90 ? `${Math.round(s.seconds / 60)} min` : `${Math.round(s.seconds)} s`;
  const tokens = s.tokens_out == null ? "" : `, ${Math.round(s.tokens_out / 1000 * 10) / 10}k tokens out`;
  return `${total} (median ${s.median} s${tokens})`;
}

function scoreBar(share) {
  const i = el("i");
  i.style.width = `${Math.round(share * 100)}%`;
  return i;
}

async function runForm(name, problems, embeddings) {
  const models = await get("/api/models").catch(() => []);
  const picks = el("div.checks", {}, models.filter((m) => m.downloaded !== false).map((m) =>
    el("label", {}, el("input", { type: "checkbox", value: m.id }), " ", m.id.replace(/^ollama:/, ""))));
  const note = el("p.small.muted", {}, "Runs queue behind any other heavy job; each model is unloaded after its turn.");
  const run = (retrieval, search, label) => el("button", { type: "button",
    disabled: problems > 0 || (search === "hybrid" && !embeddings.current), onclick: async () => {
    const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
    try {
      const job = await send("POST", `/api/evals/${name}/run`, { models: chosen, retrieval, search });
      note.replaceChildren("Queued as ", el("a", { href: "#jobs" }, job.id), ". Scores appear here when it finishes.");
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
          e.target.replaceWith(el("span", {}, "Queued as ", el("a", { href: "#jobs" }, job.id)));
        } catch (err) {
          note.replaceChildren(el("span.error", {}, err.message));
        }
      } }, "Build it"));
  return el("section.panel.panel-pad.stack", {}, el("h2.label", {}, "Run the set"), picks,
    el("div.row", {}, run(false, "words", "Run closed book"), run(true, "words", "Run with word search"),
      run(true, "hybrid", "Run with word and meaning search")), index, note);
}

function questions(d) {
  const missesOnly = el("input", { type: "checkbox" });
  const list = el("ol.questions", {});
  const draw = () => list.replaceChildren(...d.items
    .filter((q) => !missesOnly.checked || Object.values(q.replies).some((r) => r && !r.right))
    .map((q) => el("li.panel.question", {},
      el("p", {}, el("strong", {}, q.question)),
      el("p.small", {}, el("span.label", {}, "Answer: "), q.answer),
      el("details", {}, el("summary.small.muted", {}, "Source quote"),
        el("blockquote.small", {}, q.quote), el("p.small.machine", {}, q.source)),
      Object.keys(q.replies).length ? el("ul.plain.replies", {}, Object.entries(q.replies).map(([m, r]) => el("li.small", {},
        el("span.pill" + (r ? (r.right ? ".ok" : r.verdict === "wrong" ? ".bad" : r.verdict === "partly right" ? ".warn" : "") : ""), {},
          r ? (r.verdict === "partly right" ? `partly right (${Math.round(r.score * 100)}%)` : r.verdict || (r.right ? "right" : "wrong")) : "not asked"),
        " ", el("span.machine", {}, m.replace(/^ollama:/, "")),
        r ? el("span.muted", {}, ` ${r.seconds} s`) : null,
        r && r.found !== undefined ? el("span.muted", {}, r.found ? ", answer was in the passages" : ", answer not in the passages") : null,
        r ? el("span.block", {}, r.reply || r.error || "(no reply)") : null))) : null)));
  missesOnly.addEventListener("change", draw);
  draw();
  return el("section.stack", {},
    el("div.row", {}, el("h2", {}, "Questions"), el("span.grow"),
      el("label.small", {}, missesOnly, " Only questions some model got wrong")),
    list);
}
