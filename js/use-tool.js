// Any tool on what is selected in an editor (a layer's picture, a clip): a dialog with the
// tools that take that kind of file, the tool's own form with the file already in it, and the
// results to put back as something new or in the old one's place. The run is an ordinary job.
import { el, get, send } from "./api.js";
import { buildForm, typeLabel } from "./tools.js";

const KIND_OF = [["image", /\.(png|jpe?g|webp)$/i], ["audio", /\.(wav|mp3|flac|ogg)$/i], ["video", /\.(mp4|webm)$/i]];
const kindOf = (file) => KIND_OF.find(([, re]) => re.test(file))?.[0] || null;
const LAST = "forge-use-tool-";   // the tool last used on each kind, in localStorage

// what: {src, kind: image | audio | video, name, collection}; takes: kinds the editor can place;
// add(src, kind, name): put it in as something new; replace(src): in place of the selected one.
export async function useTool({ src, kind, name, collection, takes = [kind], add, replace }) {
  const tools = (await get("/api/tools")).filter((t) => Object.values(t.inputs || {}).some((s) => s.type === kind && !s.hidden));
  const status = el("div.small", { role: "status" });
  const slot = el("div.use-tool-form", {});
  const results = el("div.use-tool-results", {});
  const run = el("button.primary", { type: "button", onclick: () => start() }, "Run");
  const groups = Map.groupBy(tools, (t) => t.category);
  const pick = el("select", { "aria-label": "Tool", onchange: () => show() }, [...groups].map(([type, list]) =>
    el("optgroup", { label: typeLabel(type) }, list.map((t) => el("option", { value: t.id }, t.name)))));
  let last = null;
  try { last = localStorage.getItem(LAST + kind); } catch { /* storage off */ }
  pick.value = tools.some((t) => t.id === last) ? last : tools[0].id;

  let form = null;
  const chosen = () => tools.find((t) => t.id === pick.value);
  function show() {
    const tool = chosen();
    const input = Object.entries(tool.inputs).find(([, s]) => s.type === kind && !s.hidden)[0];
    form = buildForm(tool, { [input]: src.replace(/^upload:/, "") });
    slot.replaceChildren(el("p.small", {}, tool.summary, tool.heavy ? el("strong", {}, " A heavy tool: it waits its turn and uses most of the memory.") : null), form.form);
    results.replaceChildren();
    status.textContent = "";
  }

  async function start() {
    const tool = chosen();
    run.disabled = true;
    results.replaceChildren();
    try {
      const job = await send("POST", `/api/tools/${tool.id}/run`, { inputs: form.collect(), collection: (collection || "").slice(0, 80) || null, label: `${tool.name}: ${name}`.slice(0, 80) });
      try { localStorage.setItem(LAST + kind, tool.id); } catch { /* storage off */ }
      status.replaceChildren(el("span.pill.warn", {}, "queued"), " You can close this: the result will also be in the Gallery.");
      let now = job;
      while (["queued", "running"].includes(now.status)) {
        await new Promise((r) => setTimeout(r, 1500));
        now = await get(`/api/jobs/${job.id}`);
        if (!box.isConnected) return;
        status.replaceChildren(el("span.pill.cool", {}, now.status), " ", now.log.at(-1) || "");
      }
      if (now.status !== "done") throw new Error(`The tool stopped: ${(now.error || now.status).split("\n")[0]}`);
      status.replaceChildren(el("span.pill.ok", {}, "done"), " ", now.result.text || "");
      const files = now.result.files.filter((f) => takes.includes(kindOf(f)));
      results.replaceChildren(...files.map((f) => card(job.id, f)));
      if (!files.length) status.append(" Nothing here fits the editor; ", el("a", { href: `#jobs/${job.id}` }, "see the run"), ".");
      results.scrollIntoView({ block: "nearest" });
    } catch (e) { status.replaceChildren(el("span.error", {}, e.message)); } finally { run.disabled = false; }
  }

  function card(job, file) {
    const url = `/api/outputs/${job}/${file.split("/").map(encodeURIComponent).join("/")}`, is = kindOf(file), ref = `job:${job}/${file}`;
    const act = (fn) => async () => { box.close(); await fn(); };
    return el("figure", {}, is === "image" ? el("img", { src: url, alt: file }) : el(is, { src: url, controls: true, preload: "metadata" }),
      el("figcaption.small", {}, file), el("div.row", {},
        el("button.small.primary", { type: "button", onclick: act(() => add(ref, is, `${name}, ${file.replace(/\.[^.]+$/, "")}`.slice(0, 80))) }, "Add"),
        replace && is === kind ? el("button.small", { type: "button", onclick: act(() => replace(ref)) }, "Replace") : null));
  }

  const box = el("dialog.use-tool", { "aria-label": "Use a tool" },
    el("header.row", {}, el("h2", {}, "Use a tool"), pick, el("button.small.ghost", { type: "button", onclick: () => box.close() }, "Close")),
    slot, el("div.row", {}, run, status), results);
  box.addEventListener("close", () => box.remove());
  box.addEventListener("keydown", (e) => e.stopPropagation());   // the editor's shortcuts stay out of the form
  show();
  document.body.append(box);
  box.showModal();
}

// The button that opens it, for an editor's inspector.
export const toolButton = (what, note) => el("button.small", { type: "button", title: "Run any tool on this and bring the result back here",
  onclick: () => useTool(what()).catch((e) => note(e.message, true)) }, "Use a tool");
