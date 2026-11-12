// Research cards: one per repo or dataset we are weighing up, from
// catalog/research/*.json. Licence, what it does, fit for the RPG work,
// effort to try, and what trying it would mean.
import { el, get, link, pageHead } from "./api.js";

const STATUS = { idea: "", reading: ".warn", trying: ".warn", adopted: ".ok", parked: "", rejected: ".bad" };

export async function render(view) {
  const cards = await get("/api/research");
  const filter = el("select", { "aria-label": "Filter" }, el("option", { value: "" }, "All areas"),
    [...new Set(cards.map((c) => c.area))].sort().map((a) => el("option", { value: a }, a)));
  const grid = el("div.cards", {});
  const draw = () => grid.replaceChildren(...cards.filter((c) => !filter.value || c.area === filter.value)
    .sort((a, b) => b.fit - a.fit || a.effort - b.effort).map(card));
  filter.addEventListener("change", draw);
  view.append(pageHead("Research", `${cards.length} repos and datasets that run fully on this machine, weighed up for our projects. Trials run sandboxed first; their comparison images are on the card. Fit and effort are out of five; best fit and least effort first. Licences were read from each repository.`, filter), grid);
  draw();
}

function meter(n) {
  return el("span.fit", { title: `${n} of 5` }, [1, 2, 3, 4, 5].map((i) => el("i" + (i <= n ? ".on" : ""))));
}

function card(c) {
  return el("article.panel.card", {},
    el("div.panel-head", {}, el("h3", {}, link(c.url, c.name)), el("span.pill" + (STATUS[c.status] ?? ""), {}, c.status)),
    el("p", {}, c.what),
    el("dl", {},
      el("dt", {}, "Licence"), el("dd", {}, c.licence),
      el("dt", {}, "Area"), el("dd", {}, c.area),
      el("dt", {}, "Fit"), el("dd", {}, meter(c.fit), " ", c.fit_why),
      el("dt", {}, "Effort"), el("dd", {}, meter(c.effort), " ", c.effort_why),
      c.needs ? [el("dt", {}, "Needs"), el("dd", {}, c.needs)] : null,
      c.checked ? [el("dt", {}, "Checked"), el("dd", {}, c.checked)] : null),
    (c.trials || []).length ? el("div.trial-shots", {}, c.trials.map((f) =>
      el("a", { href: `/trials/${f}`, target: "_blank", rel: "noopener" }, el("img", { src: `/trials/${f}`, alt: `Trial comparison: ${f.replace(/[-.]/g, " ")}`, loading: "lazy" })))) : null,
    c.next ? el("p.try", {}, el("strong", {}, c.status === "idea" ? "To try: " : "Next: "), c.next) : null);
}
