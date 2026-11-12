// Roadmap: catalog/roadmap.json, sections of steps with a status each.
import { el, get, pageHead } from "./api.js";

const STATUS = { done: ".ok", now: ".warn", next: ".cool", later: "", idea: "" };

export async function render(view) {
  const road = await get("/api/roadmap");
  const steps = (road.sections || []).flatMap((s) => s.steps);
  const count = (st) => steps.filter((x) => x.status === st).length;
  view.append(pageHead("Roadmap", road.intro || "",
    el("div.road-counts", {}, ["done", "now", "next", "later", "idea"].filter(count).map((st) =>
      el("span.pill" + (STATUS[st] ?? ""), {}, `${count(st)} ${st}`)))));
  view.append(el("div.road", {}, (road.sections || []).map((s) => el("section.panel.road-section", {},
    el("h2", {}, s.title), s.why ? el("p.lede", {}, s.why) : null,
    el("ol.steps", {}, s.steps.map((step) => el(`li.step.${step.status}`, {},
      el("span.pill" + (STATUS[step.status] ?? ""), {}, step.status),
      el("div.step-text", {}, step.text, step.result ? el("p.road-result", {}, step.result) : null))))))));
}
