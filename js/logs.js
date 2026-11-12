// Logs: everything that happened (Events) and every call made (Calls), in one
// place, so tool and chat pages can keep their own messages short.
import { el, get } from "./api.js";

export async function render(view, [tab = "events"]) {
  const tabs = el("div.doc-tabs", {},
    el("a.button" + (tab === "events" ? ".on" : ""), { href: "#logs/events" }, "Events"),
    el("a.button" + (tab === "calls" ? ".on" : ""), { href: "#logs/calls" }, "Calls"));
  view.append(el("div", {}, el("h1", {}, "Logs"),
    el("p.lede", {}, "Events: jobs queued, started, finished and failed, chat, MCP and server errors, with the full detail. Calls: the audit log of every API and MCP call (who, how, what, status), never request bodies.")),
    tabs);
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
    el("tr", {}, ["When", "Level", "Source", "What"].map((h) => el("th", {}, h))),
    items.map((e) => {
      const key = e.at + e.message;
      return el("tr", {},
        el("td.num", {}, e.at.replace("T", " ")),
        el("td", {}, el("span.pill" + ({ error: ".bad", warn: ".warn", info: "" }[e.level] ?? ""), {}, e.level)),
        el("td", {}, e.source),
        el("td", {}, e.message, e.job ? el("span.lede", {}, " · ", el("a", { href: "#jobs" }, e.job)) : null,
          e.detail ? el("details", { "data-key": key, open: open.has(key) ? true : null },
            el("summary", {}, "Detail"), el("pre", {}, el("code", {}, e.detail))) : null));
    }));
  box.replaceChildren(el("div.row", {}, select),
    items.length ? el("section.panel", {}, el("div.scroll-x", {}, table)) : el("p.empty", {}, "Nothing logged yet."));
}

async function calls(box) {
  const audit = await get("/api/audit?limit=300");
  box.replaceChildren(el("section.panel", {}, el("div.scroll-x", {}, el("table.list", {},
    el("tr", {}, ["When", "Who", "Via", "Action", "Status", "ms"].map((h) => el("th", {}, h))),
    audit.map((a) => el("tr", {}, el("td.num", {}, a.at.replace("T", " ")), el("td", {}, a.who), el("td", {}, a.via),
      el("td", {}, a.action, a.detail ? el("div.lede", {}, a.detail) : null),
      el("td", {}, el("span.pill" + (a.status < 300 ? ".ok" : ".bad"), {}, a.status)), el("td.num", {}, a.ms)))))));
}
