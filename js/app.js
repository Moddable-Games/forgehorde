// ForgeHorde UI: one page per hash (#chat, #bench, ...), each its own module with
// a render(view) function. Adding a page = a module here and a nav link.
import { el, get } from "./api.js";
import * as chat from "./chat.js";
import * as compare from "./compare.js";
import * as bench from "./bench.js";
import * as tools from "./tools.js";
import * as jobs from "./jobs.js";
import * as research from "./research.js";
import * as roadmap from "./roadmap.js";
import * as keys from "./keys.js";
import * as logs from "./logs.js";
import * as docs from "./docs.js";
import * as overview from "./overview.js";
import * as corpus from "./corpus.js";
import * as evals from "./evals.js";

const PAGES = { overview, chat, compare, bench, tools, jobs, research, corpus, evals, roadmap, keys, logs, docs };
const view = document.getElementById("view");
let leave = null;

async function route() {
  const [name, ...rest] = (location.hash.slice(1) || "overview").split("/");
  const page = PAGES[name] || overview;
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.hash === `#${name}`));
  if (leave) leave();
  leave = null;
  view.replaceChildren();
  view.classList.toggle("full", page === chat);
  try {
    leave = (await page.render(view, rest)) || null;
  } catch (e) {
    view.replaceChildren(Object.assign(document.createElement("p"), { className: "error", textContent: e.message }));
  }
}

// The gauge: memory in use as a bar (other apps in grey, held models in
// blue), hotter past 85 %; under it, what is held and whether Ollama is up.
async function status() {
  const gauge = document.getElementById("gauge");
  const label = document.getElementById("gauge-label");
  const bar = document.getElementById("gauge-bar");
  const sub = document.getElementById("gauge-sub");
  try {
    const s = await get("/api/status");
    const m = s.memory;
    const pct = (gb) => `${Math.max(0, Math.min(100, (gb / m.total_gb) * 100)).toFixed(1)}%`;
    const held = m.loaded.reduce((n, x) => n + x.gb, 0);
    const other = Math.max(0, m.used_gb - held);
    gauge.classList.remove("offline");
    gauge.classList.toggle("hot", m.used_gb / m.total_gb > 0.85);
    label.replaceChildren(el("strong", {}, `${m.used_gb.toFixed(1)} GB`), ` of ${Math.round(m.total_gb)} in use`,
      m.swap_gb >= 0.5 ? `, ${m.swap_gb.toFixed(1)} GB swapped` : "");
    bar.replaceChildren(el("i.other", { style: null }), ...m.loaded.map((x) => el("i.model", { title: `${x.name} ${x.gb} GB` })));
    bar.firstChild.style.width = pct(other);
    m.loaded.forEach((x, i) => (bar.children[i + 1].style.width = pct(x.gb)));
    const q = s.queue;
    const running = q.filter((j) => j.status === "running").length;
    const queued = q.length - running;
    sub.replaceChildren(el("span.dot" + (s.ollama ? ".ok" : ".bad")), s.ollama ? "Ollama up" : "Ollama down",
      m.loaded.length ? `, holding ${m.loaded.map((x) => x.name.replace(/^ollama:|^mlx:mlx-community\//, "")).join(" and ")}` : ", no model held",
      q.length ? `, ${running} job running${queued ? `, ${queued} queued` : ""}` : "");
    document.getElementById("version").textContent = s.version;
    document.getElementById("queue").textContent = `${s.models} models, ${s.tools} tools`;
  } catch (e) {
    gauge.classList.add("offline");
    label.textContent = e.message.includes("Bearer") ? "not signed in: open ForgeHorde from 127.0.0.1" : "server unreachable";
    sub.textContent = "";
  }
}

window.addEventListener("hashchange", route);
route();
status();
setInterval(status, 5000);
