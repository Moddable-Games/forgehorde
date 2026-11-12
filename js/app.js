// Forge UI: one page per hash (#chat, #bench, ...), each its own module with
// a render(view) function. Adding a page = a module here and a nav link.
import { get } from "./api.js";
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

const PAGES = { chat, compare, bench, tools, jobs, research, roadmap, keys, logs, docs };
const view = document.getElementById("view");
let leave = null;

async function route() {
  const [name, ...rest] = (location.hash.slice(1) || "chat").split("/");
  const page = PAGES[name] || chat;
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.hash === `#${name}`));
  if (leave) leave();
  leave = null;
  view.replaceChildren();
  try {
    leave = (await page.render(view, rest)) || null;
  } catch (e) {
    view.replaceChildren(Object.assign(document.createElement("p"), { className: "error", textContent: e.message }));
  }
}

async function status() {
  const box = document.getElementById("status");
  try {
    const s = await get("/api/status");
    box.className = "status ok";
    box.textContent = `${s.models} models · ${s.tools} tools · ${s.ollama ? "Ollama up" : "Ollama down"}`;
    document.getElementById("version").textContent = s.version;
    const q = s.queue;
    const m = s.memory;
    const held = m.loaded.length ? ` · held: ${m.loaded.map((x) => `${x.name.replace(/^ollama:|^mlx:mlx-community\//, "")} ${x.gb} GB`).join(", ")}` : "";
    document.getElementById("queue").textContent = (q.length
      ? `${q.filter((j) => j.status === "running").length} running, ${q.filter((j) => j.status === "queued").length} queued`
      : "queue empty") + ` · memory ${m.used_gb} of ${m.total_gb} GB${m.swap_gb ? `, swap ${m.swap_gb} GB` : ""}${held}`;
  } catch (e) {
    box.className = "status bad";
    box.textContent = e.message.includes("Bearer") ? "not signed in: open Forge from 127.0.0.1" : "server unreachable";
  }
}

window.addEventListener("hashchange", route);
route();
status();
setInterval(status, 5000);
