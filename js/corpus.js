// Corpus: what a Moddable model would learn from. Size, sources, licences and
// flags from the last build, then a word search with a reader beside it.
import { el, get, pageHead } from "./api.js";

export async function render(view, [name]) {
  const all = await get("/api/corpus");
  const c = all.find((x) => x.name === name) || all[0];
  if (!c) {
    view.append(pageHead("Corpus", "No corpus sources yet: add catalog/corpus/<name>.json."));
    return;
  }
  const m = c.manifest;
  view.append(pageHead("Corpus", `${c.about} Built by bin/corpus-build.py; rebuild after the repositories change.`));
  if (!m) {
    view.append(el("p.empty", {}, "Not built yet: run .venv/bin/python bin/corpus-build.py."));
    return;
  }
  view.append(el("div.corpus-top", {},
    el("section.panel.panel-pad", {},
      el("h2.label", {}, "Built ", new Date(m.built_at * 1000).toLocaleString()),
      el("p.corpus-total", {}, el("span.machine", {}, m.documents.toLocaleString()), " documents, ",
        el("span.machine", {}, `${(m.chars / 1e6).toFixed(1)} M`), " characters"),
      el("div.scroll-x", {}, el("table.list", {},
        el("thead", {}, el("tr", {}, el("th", {}, "Repository"), el("th", {}, "Visibility"), el("th", {}, "Documents"), el("th", {}, "Characters"), el("th", {}, "Commit"))),
        el("tbody", {}, Object.entries(m.repos).map(([r, x]) => el("tr", {},
          el("td", {}, r), el("td", {}, el("span.pill" + (x.visibility === "private" ? ".warn" : ""), {}, x.visibility)),
          el("td.num", {}, x.documents.toLocaleString()), el("td.num", {}, `${(x.chars / 1e6).toFixed(2)} M`),
          el("td.machine", {}, x.commit)))))),
      el("p.small.muted", {}, "Anything trained on a private repository stays private.")),
    el("section.panel.panel-pad", {},
      el("h2.label", {}, "Licences"),
      el("ul.plain.licences", {}, Object.entries(m.licences).map(([l, n]) => el("li", {}, el("span.machine", {}, String(n)), " ", l))),
      Object.keys(m.flagged || {}).length ? [
        el("h2.label", {}, "Flagged"),
        el("ul.plain", {}, Object.entries(m.flagged).map(([id, why]) => el("li.small", {}, el("span.pill.warn", {}, "NC"), " ", id, el("span.muted.block", {}, why.join("; "))))),
      ] : null)));
  view.append(search(c.name, Object.keys(m.repos), Object.keys(m.kinds)));
}

function search(name, repos, kinds) {
  const q = el("input", { type: "search", placeholder: "Words to find, e.g. castle throne", "aria-label": "Search the corpus" });
  const repo = el("select", { "aria-label": "Repository" }, el("option", { value: "" }, "All repositories"), repos.map((r) => el("option", { value: r }, r)));
  const kind = el("select", { "aria-label": "Kind" }, el("option", { value: "" }, "All kinds"), kinds.map((k) => el("option", { value: k }, k)));
  const results = el("div.hits", {});
  const reader = el("article.panel.reader", {}, el("p.empty", {}, "Pick a document to read it here."));
  let timer;
  const run = async () => {
    const params = new URLSearchParams({ q: q.value, repo: repo.value, kind: kind.value, limit: 40 });
    for (const [k, v] of [...params]) if (!v) params.delete(k);
    const r = await get(`/api/corpus/${name}/search?${params}`);
    results.replaceChildren(el("p.small.muted", {}, `${r.total.toLocaleString()} documents${r.total > r.results.length ? `, first ${r.results.length}` : ""}`),
      ...r.results.map((d) => el("button.hit", { type: "button", onclick: () => open(name, d.id, reader) },
        el("span.hit-path", {}, d.id), el("span.small.muted", {}, `${d.kind}, ${d.licence}`), el("span.small", {}, d.snippet))));
  };
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 250); });
  repo.addEventListener("change", run);
  kind.addEventListener("change", run);
  run();
  return el("section.corpus-search", {},
    el("div.row", {}, el("div.grow", {}, q), repo, kind),
    el("div.corpus-split", {}, results, reader));
}

async function open(name, id, reader) {
  const d = await get(`/api/corpus/${name}/doc?id=${encodeURIComponent(id)}`);
  reader.replaceChildren(
    el("div.panel-head", {}, el("h3", {}, d.path), el("span.pill", {}, d.kind)),
    el("div.meta", {}, el("span", {}, d.repo), el("span", {}, d.licence), d.attribution ? el("span", {}, d.attribution) : null,
      el("span.machine", {}, `${d.chars.toLocaleString()} characters`), el("span.machine", {}, d.commit)),
    el("pre.doc-text", {}, d.text));
}
