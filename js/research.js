// Research cards: one per repo or dataset we are weighing up, from
// catalog/research/*.json. Licence, what it does, fit for the RPG work,
// effort to try, and what trying it would mean.
import { el, get, link } from "./api.js";

const STATUS = { idea: "", reading: ".warn", trying: ".warn", adopted: ".ok", parked: "", rejected: ".bad" };

export async function render(view) {
  const cards = await get("/api/research");
  const filter = el("select", { "aria-label": "Filter" }, el("option", { value: "" }, "All areas"),
    [...new Set(cards.map((c) => c.area))].sort().map((a) => el("option", { value: a }, a)));
  const grid = el("div.cards", {});
  const draw = () => grid.replaceChildren(...cards.filter((c) => !filter.value || c.area === filter.value)
    .sort((a, b) => b.fit - a.fit || a.effort - b.effort).map(card));
  filter.addEventListener("change", draw);
  view.append(el("div", {}, el("h1", {}, "Research"),
    el("p.lede", {}, "Repos and datasets to weigh up for the RPG work, before any trial. Fit and effort are out of five; sorted by fit, then least effort. Licences were read from each repository.")),
    el("div.row", {}, filter), grid);
  draw();
}

function meter(n) {
  return el("span.fit", { title: `${n} of 5` }, [1, 2, 3, 4, 5].map((i) => el("i" + (i <= n ? ".on" : ""))));
}

function card(c) {
  return el("article.panel.card", {},
    el("div.row", {}, el("h3.grow", {}, link(c.url, c.name)), el("span.pill" + (STATUS[c.status] ?? ""), {}, c.status)),
    el("p", {}, c.what),
    el("dl", {},
      el("dt", {}, "Licence"), el("dd", {}, c.licence),
      el("dt", {}, "Area"), el("dd", {}, c.area),
      el("dt", {}, "Fit"), el("dd", {}, meter(c.fit), " ", c.fit_why),
      el("dt", {}, "Effort"), el("dd", {}, meter(c.effort), " ", c.effort_why),
      c.needs ? [el("dt", {}, "Needs"), el("dd", {}, c.needs)] : null,
      c.checked ? [el("dt", {}, "Checked"), el("dd", {}, c.checked)] : null),
    c.next ? el("p.lede", {}, el("strong", {}, "To try: "), c.next) : null);
}
