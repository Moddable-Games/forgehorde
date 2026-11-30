// Logs: everything that happened (Events) and every call made (Calls), in one
// place, so tool and chat pages can keep their own messages short.
import { el, get, pageHead, tabs } from "./api.js";

export async function render(view, [tab = "events"]) {
  view.append(pageHead("Logs", tab === "calls"
      ? "Every API and MCP call: who made it, how, what and the result. Request bodies are never kept."
      : "Jobs queued, started, finished and failed, plus chat, MCP and server errors, with their full detail. Refreshes every 5 s."),
    tabs([["#logs/events", "Events"], ["#logs/calls", "Calls"]], `#logs/${tab}`));
  const box = el("div", {});
  view.append(box);
  const draw = tab === "calls" ? () => calls(box) : () => eventsTab(box);
  await draw();
  const timer = setInterval(draw, 5000);
  return () => clearInterval(timer);
}

let levelFilter = "";

async function eventsTab(box) {
  const items = await get(`/api/logs?limit=400${levelFilter ? `&level=${levelFilter}` : ""}`);
  const open = new Set([...box.querySelectorAll("details[open]")].map((d) => d.dataset.key));
  const select = el("select", { "aria-label": "Level", onchange: (e) => { levelFilter = e.target.value; eventsTab(box); } },
    ["", "error", "warn", "info"].map((l) => el("option", { value: l, selected: l === levelFilter ? true : null }, l || "All levels")));
  const table = el("table.list", {},
    el("thead", {}, el("tr", {}, ["When", "Level", "Source", "What"].map((h) => el("th", {}, h)))),
    el("tbody", {}, items.map((e) => {
      const key = e.at + e.message;
      return el("tr", {},
        el("td.when.num", {}, e.at.replace("T", " ")),
        el("td", {}, el("span.pill" + ({ error: ".bad", warn: ".warn", info: "" }[e.level] ?? ""), {}, e.level)),
        el("td", {}, e.source),
        el("td", {}, e.message, e.job ? el("span.muted", {}, " (job ", el("a", { href: `#jobs/${e.job}` }, e.job), ")") : null,
          e.detail ? el("details", { "data-key": key, open: open.has(key) ? true : null },
            el("summary", {}, "Detail"), el("pre", {}, el("code", {}, e.detail))) : null));
    })));
  box.replaceChildren(el("div.log-tools", {}, el("span.label", {}, "Show"), select),
    items.length ? el("section.panel.flush", {}, el("div.scroll-x", {}, table)) : el("p.empty", {}, "Nothing logged at this level."));
}

async function calls(box) {
  const audit = await get("/api/audit?limit=300");
  box.replaceChildren(el("section.panel.flush", {}, el("div.scroll-x", {}, el("table.list", {},
    el("thead", {}, el("tr", {}, ["When", "Who", "Via", "Action", "Status", "ms"].map((h) => el("th", {}, h)))),
    el("tbody", {}, audit.map((a) => el("tr", {}, el("td.when.num", {}, a.at.replace("T", " ")), el("td", {}, a.who), el("td", {}, a.via),
      el("td", {}, a.action, a.detail ? el("div.muted.small", {}, a.detail) : null),
      el("td", {}, el("span.pill" + (a.status < 300 ? ".ok" : ".bad"), {}, a.status)), el("td.num", {}, a.ms))))))));
}
