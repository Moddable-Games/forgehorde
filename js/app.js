// ForgeHorde UI: one page per hash (#chat, #bench, ...), each its own module with
// a render(view) function. Pages sit in sections (the top nav: Chat, Tools, Gallery, Studio, Jobs, Tests, Notes, Admin); a section
// with several pages shows them as a row of tabs under the bar. Adding a page =
// a module here and an entry in SECTIONS.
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
import * as search from "./search.js";
import * as gallery from "./gallery.js";
import * as sprite from "./sprite.js";
import * as audio from "./audio.js";
import * as video from "./video.js";
import * as design from "./design.js";

const PAGES = { overview, chat, compare, bench, tools, gallery, sprite, audio, video, design, jobs, research, corpus, evals, roadmap, keys, logs, docs, search };

// section -> its pages, in tab order, with each page's tab label
const SECTIONS = {
  chat: [["chat", "Chat"], ["compare", "Compare"]],
  tools: [["tools", "Tools"]],     // second row: tool types (toolTypes below)
  gallery: [["gallery", "Gallery"]],
  studio: [["sprite", "Sprite editor"], ["audio", "Audio editor"], ["video", "Video editor"], ["design", "Design editor"]],   // our own editors for tool outputs, agents edit the same documents (roadmap 7)
  jobs: [["jobs", "Jobs"]],        // second row: filters (jobs.FILTERS)
  tests: [["evals", "Evals"], ["bench", "Workbench"]],
  notes: [["overview", "Overview"], ["roadmap", "Roadmap"], ["research", "Research"], ["corpus", "Corpus"]],
  admin: [["keys", "Keys"], ["logs", "Logs"], ["docs", "Docs"]],
};
const HOME = "chat";   // the page ForgeHorde opens on
const SECTION_OF = Object.fromEntries(Object.entries(SECTIONS).flatMap(([s, pages]) => pages.map(([p]) => [p, s])));

// The second row for a page: [href, label, on]. Most sections list their pages;
// Tools lists the tool types (one word each, so it scales as tools are added) and
// Jobs its filters.
async function secondRow(section, name, rest) {
  if (section === "tools") {
    const all = await toolList();
    const current = all.find((t) => t.id === rest[0])?.category || rest[0] || tools.types(all)[0];
    return tools.types(all).map((type) => [`#tools/${type}`, tools.typeLabel(type), type === current]);
  }
  if (section === "jobs") {
    const current = jobs.FILTERS.some(([f]) => f === rest[0]) ? rest[0] : "";
    return jobs.FILTERS.map(([f, label]) => [f ? `#jobs/${f}` : "#jobs", label, f === current]);
  }
  return SECTIONS[section].map(([p, label]) => [`#${p}`, label, p === name]);
}

let toolsCache = null;
const toolList = () => (toolsCache ||= get("/api/tools").catch(() => { toolsCache = null; return []; }));

async function drawNav(name, rest) {
  const section = SECTION_OF[name];
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.group === section));
  const sub = document.getElementById("subnav");
  const items = section ? await secondRow(section, name, rest) : [];
  sub.hidden = items.length < 2 && section !== "studio";   // Studio shows its tab row from the first editor on
  sub.replaceChildren(...items.map(([href, label, on]) =>
    el("a" + (on ? ".on" : ""), { href, "aria-current": on ? "page" : null }, label)));
}
const view = document.getElementById("view");
let leave = null;

async function route() {
  let [name, ...rest] = (location.hash.slice(1) || HOME).split("/");
  if (name === "studio") name = "sprite";   // the old Pixelorama tab's address
  const page = PAGES[name] || PAGES[HOME];
  drawNav(PAGES[name] ? name : HOME, PAGES[name] ? rest : []);
  const input = document.getElementById("search-input");
  if (name !== "search" && document.activeElement !== input) input.value = "";
  if (leave) leave();
  leave = null;
  view.replaceChildren();
  view.classList.toggle("full", page === chat || page === sprite || page === audio || page === video || page === design);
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
    // things waiting on you (reviews to decide): a count by the logo, linking to them
    const badge = document.getElementById("waiting");
    badge.hidden = !s.waiting;
    badge.textContent = s.waiting || "";
    badge.title = `${s.waiting} waiting on you: open the Overview under Notes`;
    badge.setAttribute("aria-label", badge.title);
    document.getElementById("version").textContent = s.version;
    document.getElementById("queue").textContent = `${s.models} models, ${s.tools} tools`;
  } catch (e) {
    gauge.classList.add("offline");
    label.textContent = e.message.includes("Bearer") ? "not signed in: open ForgeHorde from 127.0.0.1" : "server unreachable";
    sub.textContent = "";
  }
}

// Search: Enter opens the results page; "/" anywhere (outside a field) jumps to the box.
document.getElementById("search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = document.getElementById("search-input").value.trim();
  if (q) location.hash = `#search/${encodeURIComponent(q)}`;
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.target.closest("input, textarea, select, [contenteditable]")) return;
  e.preventDefault();
  document.getElementById("search-input").focus();
});

window.addEventListener("hashchange", route);
route();
status();
setInterval(status, 5000);
