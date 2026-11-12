// Evals: question sets with answers quoted from a corpus. A scoreboard per
// model, a form to queue a run, and every question with each model's reply,
// so misses can be read rather than just counted.
import { el, get, pageHead, send } from "./api.js";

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
    el("div.eval-top", {}, board(set), await runForm(set.name, problems)),
    questions(d));
}

function board(set) {
  const check = Object.keys(set.problems).length;
  return el("section.panel.panel-pad", {},
    el("div.panel-head", {}, el("h2", {}, `${set.name}: ${set.items} questions`),
      el("span.pill" + (check ? ".bad" : ".ok"), {}, check ? `${check} fail the check` : "every quote checked")),
    set.scores.length
      ? el("div.scroll-x", {}, el("table.list.board", {},
        el("thead", {}, el("tr", {}, el("th", {}, "Model"), el("th", {}, "Mode"), el("th", {}, "Right"), el("th", {}, "Run"))),
        el("tbody", {}, set.scores.map((s) => el("tr", {},
          el("td", {}, s.model.replace(/^ollama:/, "")),
          el("td", {}, s.retrieval ? "with retrieval" : "closed book"),
          el("td.num", {}, `${s.right} of ${s.of}`, el("span.score", {}, scoreBar(s.right / s.of))),
          el("td.machine.small", {}, new Date(s.at * 1000).toLocaleString()))))))
      : el("p.empty", {}, "No model has run this set yet."),
    el("p.small.muted", {}, "Scoring is strict: a reply is right only when it contains the quoted answer or an accepted wording. Read the misses below."));
}

function scoreBar(share) {
  const i = el("i");
  i.style.width = `${Math.round(share * 100)}%`;
  return i;
}

async function runForm(name, problems) {
  const models = await get("/api/models").catch(() => []);
  const picks = el("div.checks", {}, models.filter((m) => m.downloaded !== false).map((m) =>
    el("label", {}, el("input", { type: "checkbox", value: m.id }), " ", m.id.replace(/^ollama:/, ""))));
  const note = el("p.small.muted", {}, "Runs queue behind any other heavy job; each model is unloaded after its turn.");
  const go = el("button", { type: "button", disabled: problems > 0, onclick: async () => {
    const chosen = [...picks.querySelectorAll("input:checked")].map((i) => i.value);
    try {
      const job = await send("POST", `/api/evals/${name}/run`, { models: chosen });
      note.replaceChildren("Queued as ", el("a", { href: "#jobs" }, job.id), ". Scores appear here when it finishes.");
    } catch (e) {
      note.replaceChildren(el("span.error", {}, e.message));
    }
  } }, "Run closed book");
  return el("section.panel.panel-pad.stack", {}, el("h2.label", {}, "Run the set"), picks, el("div.row", {}, go), note);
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
        el("span.pill" + (r ? (r.right ? ".ok" : ".bad") : ""), {}, r ? (r.right ? "right" : "wrong") : "not asked"),
        " ", el("span.machine", {}, m.replace(/^ollama:/, "")), r ? el("span.block", {}, r.reply || r.error || "(no reply)") : null))) : null)));
  missesOnly.addEventListener("change", draw);
  draw();
  return el("section.stack", {},
    el("div.row", {}, el("h2", {}, "Questions"), el("span.grow"),
      el("label.small", {}, missesOnly, " Only questions some model got wrong")),
    list);
}
