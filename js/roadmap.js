// Roadmap: catalog/roadmap.json, sections of steps with a status each.
import { el, get } from "./api.js";

const STATUS = { done: ".ok", now: ".warn", next: "", later: "", idea: "" };

export async function render(view) {
  const road = await get("/api/roadmap");
  view.append(el("div", {}, el("h1", {}, "Roadmap"), el("p.lede", {}, road.intro || "")));
  view.append(el("div.road", {}, (road.sections || []).map((s) => el("section.panel.road-section", {},
    el("h2", {}, s.title), s.why ? el("p.lede", {}, s.why) : null,
    el("ol", {}, s.steps.map((step) => el("li", {}, step.text, el("span.pill" + (STATUS[step.status] ?? ""), {}, step.status),
      step.result ? el("p.road-result", {}, step.result) : null)))))));
}
