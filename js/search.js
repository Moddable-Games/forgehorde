// Search results (#search/<query>): every match across ForgeHorde, best first,
// with a row of kinds to narrow them (research, trial records, roadmap, jobs...).
// Each hit links to the page that shows it.
import { el, get, pageHead } from "./api.js";

export async function render(view, [encoded = ""]) {
  const q = decodeURIComponent(encoded);
  document.getElementById("search-input").value = q;
  if (!q.trim()) {
    view.append(pageHead("Search", "Type in the box at the top and press Enter. Press / anywhere to jump to it."));
    return;
  }
  const r = await get(`/api/search?q=${encodeURIComponent(q)}`);
  const head = pageHead("Search", r.total
    ? `${r.total} ${r.total === 1 ? "match" : "matches"} for “${q}”${r.total > r.hits.length ? `, best ${r.hits.length} shown` : ""}.`
    : `Nothing matches “${q}”. Every word has to appear, so try fewer words.`);
  view.append(head);
  if (!r.hits.length) return;

  const counts = {};
  r.hits.forEach((h) => (counts[h.kind] = (counts[h.kind] || 0) + 1));
  let kind = "";
  const list = el("ol.search-hits", {});
  const chips = el("div.segmented.search-kinds", { role: "group", "aria-label": "Show" });
  const words = q.toLowerCase().split(/\s+/).filter((w) => w.length > 1);
  const draw = () => {
    chips.replaceChildren(...[["", `All ${r.hits.length}`], ...Object.entries(counts).map(([k, n]) => [k, `${k} ${n}`])]
      .map(([k, label]) => el("button" + (k === kind ? ".on" : ""), { type: "button", "aria-pressed": String(k === kind),
        onclick: () => { kind = k; draw(); } }, label)));
    list.replaceChildren(...r.hits.filter((h) => !kind || h.kind === kind).map((h) => el("li", {},
      el("a.search-hit", { href: h.href },
        el("span.pill.cool", {}, h.kind),
        el("span.search-title", {}, marked(h.title, words)),
        h.snippet ? el("span.search-snippet.small.muted", {}, marked(h.snippet, words)) : null))));
  };
  draw();
  view.append(chips, list);
}

// The text with each query word wrapped in <mark>, built from text nodes only.
function marked(text, words) {
  if (!words.length) return text;
  const pattern = new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return text.split(pattern).map((part, i) => (i % 2 ? el("mark", {}, part) : part));
}
