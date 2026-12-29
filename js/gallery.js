// Gallery (Curate): every picture and sound a tool job made, as an inbox. Each file
// waits for a title, a description and tags, then is kept, filed with a person or
// place, archived or binned (curate.js). Filtered by status, tag, collection, model,
// tool and words; a collection (a trial, a batch) can be laid out as prompts against
// models. Any item can be run again with its own inputs, or used as a reference.
import { openPicture } from "./sprite.js";
import { openSound } from "./audio.js";
import { openMedia } from "./video.js";
import { openInDesign } from "./design.js";
import { el, get, link, pageHead, send } from "./api.js";
import { change, editor, selectionBar, statusTabs, tagList } from "./curate.js";
import { typeLabel } from "./tools.js";

const ALL = "";
let state = { q: "", collection: ALL, model: ALL, tool: ALL, kind: ALL, tag: ALL, status: "inbox", layout: "grid", checks: false };
const chosen = new Set();   // "<job>/<file>" of the files picked in choose mode
let choosing = false;
try { state = { ...state, ...JSON.parse(localStorage.getItem("forge-gallery") || "{}") }; } catch { /* private window */ }
const remember = () => { try { localStorage.setItem("forge-gallery", JSON.stringify(state)); } catch { /* ignore */ } };

// #gallery/<collection> opens a collection ("all" for every one);
// #gallery/<collection>/<job id> also opens that job's picture.
export async function render(view, [arg, jobId]) {
  const items = await get("/api/gallery");
  if (arg) state.collection = arg === "all" ? ALL : decodeURIComponent(arg);
  const choose = el("button", { type: "button", "aria-pressed": String(choosing), onclick: () => {
    choosing = !choosing;
    choose.setAttribute("aria-pressed", String(choosing));
    choose.textContent = choosing ? "Done choosing" : "Choose files";
    if (!choosing) chosen.clear();
    draw();
  } }, choosing ? "Done choosing" : "Choose files");
  view.append(pageHead("Gallery", "Everything the tools make lands in the inbox, newest first. Give each file a title, a description and tags, then keep it, file it with a person or place, or archive it. Archived files can be deleted for good. Choose files to do that to many at once.", choose));
  if (!items.length) return view.append(el("p.empty", {}, "Nothing yet. Pictures and sounds appear here when a tool job finishes."));

  const dialog = el("dialog.gallery-zoom", {});
  const body = el("div.gallery-body", {});
  const bar = el("div.gallery-bar.panel", {});
  const tabsRow = el("div", {});
  const selection = el("div", {});
  view.append(await tagList(), tabsRow, bar, selection, body, dialog);
  dialog.addEventListener("close", () => draw());   // a file curated in its details leaves or moves in the grid

  let note = "";
  const draw = (said) => {
    if (typeof said === "string") note = said;
    remember();
    const shown = filter(items);
    tabsRow.replaceChildren(statusTabs(items.filter((i) => state.checks || !i.checker), state.status, (s) => { state.status = s; chosen.clear(); draw(""); }));
    bar.replaceChildren(...controls(items, shown, draw));
    selection.replaceChildren(choosing ? selectionBar(chosen, shown, state.status, draw) : note ? el("p.small.curate-status", { role: "status" }, note) : "");
    if (!shown.length) return body.replaceChildren(el("p.empty", {}, state.status === "inbox" && !filtered()
      ? "The inbox is empty: everything has been curated." : "Nothing matches these filters."));
    const compare = state.layout === "compare" && state.collection && !choosing;
    body.replaceChildren(compare ? compareTable(shown, dialog) : grid(shown, dialog, draw));
  };
  draw();
  const linked = jobId && items.find((i) => i.job === jobId);
  if (linked) zoom(linked, dialog);
}

const filtered = () => !!(state.q || state.collection || state.model || state.tool || state.kind || state.tag);

function filter(items) {
  const words = state.q.toLowerCase().split(/\s+/).filter(Boolean);
  return items.filter((i) => (state.status === "all" ? i.status !== "deleted" : i.status === state.status)
    && (!state.tag || (i.tags || []).includes(state.tag))
    && (state.checks || !i.checker || (state.tool && state.tool === i.tool_name))
    && (!state.collection || i.collection === state.collection)
    && (!state.model || i.model === state.model) && (!state.tool || i.tool_name === state.tool)
    && (!state.kind || i.kind === state.kind)
    && words.every((w) => `${i.title || ""} ${i.description || ""} ${(i.tags || []).join(" ")} ${i.prompt || ""} ${i.label || ""} ${i.file}`.toLowerCase().includes(w)));
}

// One select per facet, each listing its values with counts among the items
// the other filters leave.
function controls(items, shown, draw) {
  const facet = (key, field, label, name) => {
    const others = items.filter((i) => {
      const keep = state[key];
      state[key] = ALL;
      const ok = filter([i]).length === 1;
      state[key] = keep;
      return ok;
    });
    const count = {};
    others.forEach((i) => { if (i[field]) count[i[field]] = (count[i[field]] || 0) + 1; });
    const select = el("select", { "aria-label": label, onchange: () => { state[key] = select.value; draw(); } },
      el("option", { value: ALL }, `${name} (${others.length})`),
      Object.keys(count).sort().map((v) => el("option", { value: v }, `${v} (${count[v]})`)));
    select.value = state[key] in count ? state[key] : ALL;
    if (select.value !== state[key]) state[key] = select.value;
    return el("label.field", {}, el("span.label", {}, label), select);
  };
  const search = el("input", { type: "search", placeholder: "Title, tags, description or prompt", value: state.q });
  // tags: a file can carry several, so counted per tag
  const others = items.filter((i) => { const keep = state.tag; state.tag = ALL; const ok = filter([i]).length === 1; state.tag = keep; return ok; });
  const tagCount = {};
  others.forEach((i) => (i.tags || []).forEach((t) => { tagCount[t] = (tagCount[t] || 0) + 1; }));
  const tagSelect = el("select", { "aria-label": "Tag", onchange: () => { state.tag = tagSelect.value; draw(); } },
    el("option", { value: ALL }, `All tags (${others.length})`),
    Object.keys(tagCount).sort().map((t) => el("option", { value: t }, `${t} (${tagCount[t]})`)));
  tagSelect.value = state.tag in tagCount ? state.tag : ALL;
  if (tagSelect.value !== state.tag) state.tag = tagSelect.value;
  search.addEventListener("input", () => { state.q = search.value; clearTimeout(search.t); search.t = setTimeout(draw, 200); });
  const layout = el("div.checks", { role: "group", "aria-label": "Layout" },
    ["grid", "compare"].map((v) => {
      const shown = state.layout === "compare" && state.collection ? "compare" : "grid";   // compare needs a collection
      const input = el("input", { type: "radio", name: "gallery-layout", value: v, checked: shown === v,
        disabled: v === "compare" && !state.collection, onchange: () => { state.layout = v; draw(); } });
      return el("label", { title: v === "compare" ? (state.collection ? "Prompts against models" : "Pick a collection first") : null }, input,
        v === "grid" ? "Grid" : "Compare");
    }));
  const total = shown.length;
  return [
    el("label.field.gallery-search", {}, el("span.label", {}, "Search"), search),
    el("label.field", {}, el("span.label", {}, "Tag"), tagSelect),
    facet("collection", "collection", "Collection", "All collections"),
    facet("model", "model", "Model", "All models"),
    facet("tool", "tool_name", "Tool", "All tools"),
    facet("kind", "kind", "Kind", "All kinds"),
    el("div.field.gallery-layout", {}, el("span.label", {}, "Layout"), layout),
    el("div.field", {}, el("span.label", {}, "Checks"), el("div.checks", {}, el("label", {
      title: "Reports and repaired copies from check tools such as the art check" },
      el("input", { type: "checkbox", checked: state.checks, onchange: (e) => { state.checks = e.target.checked; draw(); } }),
      "Show check outputs"))),
    el("p.muted.small.gallery-count", {}, `${total} ${total === 1 ? "item" : "items"}`,
      filtered() ? el("button.small", { type: "button", title: "Clear the collection, model, tool, kind and search filters",
        onclick: () => { Object.assign(state, { q: "", collection: ALL, model: ALL, tool: ALL, kind: ALL, tag: ALL }); draw(); } },
      `Show everything (${items.filter((i) => state.checks || !i.checker).length})`) : null),
  ];
}

const cost = (i) => [i.seconds != null ? `${Math.round(i.seconds)} s` : null, i.peak_gb ? `${i.peak_gb} GB` : null]
  .filter(Boolean).join(", ");

// A video tile shows a still and fetches nothing of the video until it is played: a browser
// opens six connections at a time, and a page of videos loading would hold them all.
const stills = new IntersectionObserver((seen) => seen.forEach(({ isIntersecting, target }) => {
  if (!isIntersecting) return;
  target.poster = target.dataset.still;
  stills.unobserve(target);
}), { rootMargin: "300px" });

function stillVideo(i) {
  const v = el("video", { controls: true, preload: "none", src: i.url, "data-still": i.url.replace("/api/outputs/", "/api/thumbs/") });
  stills.observe(v);
  return v;
}

function tile(i, dialog, caption = true, redraw = null) {
  const id = `${i.job}/${i.file}`;
  const open = () => (choosing && redraw ? (chosen.has(id) ? chosen.delete(id) : chosen.add(id), redraw()) : zoom(i, dialog));
  const media = i.kind === "image"
    ? el("button.gallery-thumb", { type: "button", onclick: open, "aria-label": choosing ? `Choose ${i.title || i.file}` : `Open ${i.file}` },
      el("img", { src: i.thumb, alt: i.prompt || i.file, loading: "lazy" }))
    : i.kind === "audio" ? el("audio", { controls: true, preload: "none", src: i.url })
    : i.kind === "scene" ? el("button.gallery-thumb.gallery-scene-thumb", { type: "button", onclick: open, "aria-label": `Open the 3D scene ${i.label || i.file}` },
      el("img", { src: i.thumb, alt: `Still of the 3D scene ${i.label || i.file}`, loading: "lazy",
        onerror: (e) => e.target.remove() }),   // no still (Chrome missing): the badge alone
      el("span.gallery-scene-badge", { title: "Open to turn, zoom and export" }, "3D"))
    : stillVideo(i);
  // in a comparison cell, sounds and videos still say which they are (take, voice)
  const which = !caption && i.kind !== "image" && i.variant ? el("figcaption.muted.small", {}, i.variant) : null;
  const pick = choosing && redraw ? el("label.curate-pick", {}, el("input", { type: "checkbox", checked: chosen.has(id),
    onchange: (e) => { e.target.checked ? chosen.add(id) : chosen.delete(id); redraw(); } }), el("span.sr-only", {}, `Choose ${i.title || i.file}`)) : null;
  return el("figure.gallery-tile" + (chosen.has(id) ? ".chosen" : ""), {}, pick, media, which, caption ? el("figcaption", {},
    i.title ? el("strong.curate-title", {}, i.title) : null,
    el(i.title ? "span" : "strong", {}, i.model), i.variant ? el("span", {}, i.variant) : null, el("span", { title: i.file }, i.label || i.file.split("/").pop()),
    i.tags?.length ? el("span.curate-tags", {}, i.tags.map((t) => el("span.curate-tag", {}, t))) : null,
    // runs with several results (four stems, two videos): which one this is
    i.label ? el("span.muted.small", {}, i.file.split("/").pop()) : null,
    el("span.machine", {}, cost(i)),
    i.parts?.length ? el("span.muted.small", {}, `+${i.parts.length} parts`) : null,
    !["image", "scene"].includes(i.kind) ? el("button.small", { type: "button", onclick: () => zoom(i, dialog) }, "Details") : null) : null);
}

function grid(items, dialog, redraw) {
  return el("div.gallery-grid", {}, items.map((i) => tile(i, dialog, true, redraw)));
}

// A collection as a table: one row per label (the prompt it tried), one column
// per model, models ordered by their median time.
function compareTable(items, dialog) {
  const median = (xs) => { const s = xs.filter((x) => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : null; };
  const models = [...new Set(items.map((i) => i.model))];
  const time = Object.fromEntries(models.map((m) => [m, median(items.filter((i) => i.model === m).map((i) => i.seconds))]));
  models.sort((a, b) => (time[a] ?? 1e9) - (time[b] ?? 1e9));
  const labels = [...new Set(items.map((i) => i.label || "(no label)"))];
  return el("div.scroll-x.panel.flush", {}, el("table.gallery-compare", {},
    el("thead", {}, el("tr", {}, el("th", {}, "Prompt"), models.map((m) => el("th", { scope: "col" }, m,
      el("span.machine", {}, time[m] != null ? `about ${Math.round(time[m])} s` : ""))))),
    el("tbody", {}, labels.map((label) => el("tr", {}, el("th", { scope: "row" }, label),
      models.map((m) => {
        const cell = items.filter((i) => (i.label || "(no label)") === label && i.model === m);
        return el("td", {}, cell.length ? cell.map((i) => tile(i, dialog, false)) : el("span.muted.small", {}, "not run"));
      }))))));
}

// How tools take this file: a run's output (job:<id>/<file>) or an upload id (People and Places
// hold pictures made anywhere, uploaded).
const refOf = (i) => i.upload || `job:${i.job}/${i.file}`;

// The details panel from another page (People, Places): a file's picture and sidebar in a
// dialog of its own. `src` is how the book stores it (job:<id>/<file> or an upload id); a run's
// output gets the whole Gallery item (curate it, how it was made), an upload just its uses.
// `extra` (a node) goes first in the sidebar: what the page knows about the file there.
export async function openDetails(src, { kind = "image", name = "", extra = null, onClose = null } = {}) {
  let i = null;
  if (src.startsWith("job:")) {
    const [job, ...rest] = src.slice(4).split("/");
    i = (await get(`/api/gallery?job=${encodeURIComponent(job)}`)).find((x) => x.job === job && x.file === rest.join("/"));
  }
  // an upload, or a run's file the Gallery does not list (its job was cleared away): the file and its uses
  i ||= { upload: src, kind, file: name || src, title: name,
    url: src.startsWith("job:") ? "/api/outputs/" + src.slice(4) : `/api/uploads/${encodeURIComponent(src)}` };
  const dialog = el("dialog.gallery-zoom", {});
  document.body.append(dialog);
  dialog.addEventListener("close", () => { dialog.remove(); onClose?.(); });
  zoom(i, dialog, extra);
}

// Every installed tool that takes this kind of file, as one list grouped by type: a new tool
// shows up here as soon as its tool.json has an image, audio or video input. Picking one opens
// its form with this file filled in (nothing runs until Run). A tool with two inputs of the
// kind (Parallax: picture, plate) is listed once per input.
let toolList = null;
const PICK_KEY = "forge-gallery-tool";
// Tools that start better with more than the file: a reference keeps the prompt and a model that
// takes references; a redraw keeps its own settings, anything else starts from its own prompt
// (the tool's default prompt describes the Knight, so it is never left in); a video to sprites.
const PREFILL = {
  "image-models": (i) => ({ ...(i.tool === "image-models" ? i.inputs : { prompt: i.prompt || "" }),
    model: i.tool === "image-models" && /Klein|Qwen/.test(i.model) ? i.inputs.model : "flux2-klein-4b" }),
  "anime-redraw": (i) => (i.tool === "anime-redraw" ? i.inputs : { prompt: i.prompt || "" }),
  "sprite-sheet": (i) => (i.kind === "video" ? { mode: "video" } : {}),
};
function toolPicker(i, rerun) {
  const select = el("select", { "aria-label": "Tool" }, el("option", { value: "" }, "Loading tools..."));
  const go = el("button.primary", { type: "button", disabled: true }, "Open the tool");
  const about = el("p.small.muted.gallery-tool-about");
  let choices = [];
  const show = () => {
    const c = choices[select.value];
    go.disabled = !c;
    about.textContent = c ? c.tool.summary || "" : "";
  };
  (toolList ||= get("/api/tools")).then((tools) => {
    choices = tools.flatMap((t) => Object.entries(t.inputs || {})
      .filter(([, spec]) => spec.type === i.kind && !spec.hidden)
      .map(([name, spec], k, all) => ({ tool: t, name, label: all.length > 1 ? `${t.name}, as ${(spec.label || name).toLowerCase()}` : t.name })));
    if (!choices.length) return select.replaceChildren(el("option", { value: "" }, `No tool takes ${i.kind === "audio" ? "a sound" : `a ${i.kind}`} yet`));
    const groups = {};
    choices.forEach((c, k) => (groups[c.tool.category] ||= []).push(el("option", { value: k }, c.label)));
    select.replaceChildren(el("option", { value: "" }, "Pick a tool..."),
      ...Object.entries(groups).sort(([a], [b]) => typeLabel(a).localeCompare(typeLabel(b)))
        .map(([type, opts]) => el("optgroup", { label: typeLabel(type) }, opts)));
    let last = null;
    try { last = localStorage.getItem(PICK_KEY); } catch { /* private window */ }
    const again = choices.findIndex((c) => `${c.tool.id}/${c.name}` === last);
    if (again >= 0) select.value = String(again);
    show();
  }).catch((e) => select.replaceChildren(el("option", { value: "" }, e.message)));
  select.addEventListener("change", show);
  go.addEventListener("click", () => {
    const c = choices[select.value];
    if (!c) return;
    try { localStorage.setItem(PICK_KEY, `${c.tool.id}/${c.name}`); } catch { /* ignore */ }
    // Prompt and settings carry over; the earlier run's other files (a second reference) and
    // its click points do not: the file sent is the only one filled in.
    const start = { ...(PREFILL[c.tool.id]?.(i) || {}) };
    Object.entries(c.tool.inputs || {}).forEach(([name, spec]) => {
      if (["image", "audio", "video", "model", "points"].includes(spec.type)) delete start[name];
    });
    rerun(c.tool.id, { ...start, [c.name]: refOf(i) });
  });
  return el("div.gallery-tool-pick.stack", {},
    el("h3", {}, "Send to a tool"),
    el("div.row", {}, select, go), about);
}

// The full picture with how it was made.
function zoom(i, dialog, extra = null) {
  const rerun = (tool, inputs) => {
    // Run again keeps the person the run drew; another tool gets only the picture
    sessionStorage.setItem("forge-rerun", JSON.stringify({ tool, inputs, collection: i.collection, label: i.label,
      person: tool === i.tool ? i.person : undefined }));
    dialog.close();
    location.hash = `#tools/${tool}`;
  };
  const date = i.made ? new Date(i.made * 1000).toLocaleString() : "";
  dialog.replaceChildren(el("div.gallery-zoom-inner", {},
    el("div.gallery-zoom-media", {}, i.kind === "image" ? el("img", { src: i.url, alt: i.prompt || i.file })
      : i.kind === "audio" ? el("audio", { controls: true, src: i.url })
      : i.kind === "scene" ? scene(i)
      : el("video", { controls: true, src: i.url })),
    // the sidebar scrolls on its own, so the picture stays in view: curate first, then
    // how it was made (details folded), what to make from it, and how to keep a copy
    el("div.gallery-zoom-about.stack", {},
      el("div.row.gallery-zoom-head", {}, el("h2.grow", {}, i.title || i.model, !i.title && i.variant ? `, ${i.variant}` : ""),
        el("button.ghost", { type: "button", onclick: () => dialog.close() }, "Close")),
      extra,
      sideTabs([
        i.job ? ["curate", "Curate", editor(i, () => dialog.close())] : null,
        i.job ? ["made", "Made", el("section.gallery-made.stack", {},
        el("p.small.muted", {}, i.model, i.variant ? `, ${i.variant}` : "", ` by ${i.tool_name}`, cost(i) ? `, ${cost(i)}` : ""),
        i.prompt ? el("p.gallery-prompt", {}, i.prompt) : null,   // the whole prompt: the tab has room for it
        el("dl.gallery-facts", {},
        el("dt", {}, "Tool"), el("dd", {}, i.tool_name),
        i.person ? [el("dt", {}, "Person"), el("dd", {}, el("a", { href: `#cast/${i.person}` }, i.person_name || i.person))] : null,
        i.seed != null ? [el("dt", {}, "Seed"), el("dd.num", {}, i.seed)] : null,
        cost(i) ? [el("dt", {}, "Took"), el("dd.machine", {}, cost(i))] : null,
        i.collection ? [el("dt", {}, "Collection"), el("dd", {}, i.collection, i.label ? `, ${i.label}` : "")] : null,
        refs(i.inputs),
        el("dt", {}, "Licence"), el("dd", {}, i.licence || "not recorded"),
        el("dt", {}, "Made"), el("dd", {}, date, i.imported ? " (brought in from a script run)" : ""),
        el("dt", {}, "Job"), el("dd", {}, el("code", {}, i.job)),
        parts(i.parts)))] : null,
        ["use", "Use", el("section.gallery-use.stack", {},
        i.kind === "scene" ? null : toolPicker(i, rerun),
        el("div.gallery-actions", {},
        !i.tool || /-editor$/.test(i.tool) ? null : el("button.primary", { type: "button", onclick: () => rerun(i.tool, i.inputs) }, "Run again"),   // editor renders have no tool to rerun
        // a "Picture to layers" result opens as a design: text, subject and background as layers
        i.tool === "design-layers" ? el("button.primary", { type: "button", onclick: async (e) => {
          e.target.disabled = true;
          try {
            const out = await send("POST", `/api/designs/from-job/${i.job}`, {});
            location.hash = `#design/${out.id}`;
          } catch (err) { e.target.disabled = false; e.target.textContent = err.message; }
        } }, "Open as a design") : null),
        el("h3", {}, "Open in an editor"),
        el("div.gallery-actions", {},
        i.kind === "image" ? el("button", { type: "button", onclick: () => openInDesign(`${refOf(i)}`, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Design") : null,
        i.kind === "image" ? el("button", { type: "button", onclick: () => openPicture(i.url, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Sprite") : null,
        i.kind === "scene" ? null : el("button", { type: "button", onclick: () => openMedia(`${refOf(i)}`, i.kind, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Video"),
        i.kind === "audio" ? el("button", { type: "button", onclick: () => openSound(`${refOf(i)}`, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Audio") : null,
        i.parts?.some((p) => p.kind === "page") ? link(i.parts.find((p) => p.kind === "page").url, "Open the web page") : null,
        i.kind === "scene" ? el("a", { href: i.url, target: "_blank", rel: "noopener" }, "Open in its own tab") : link(i.url, "Open the file")))],
        ["export", "Export", keepIt(i)],
      ].filter(Boolean)))));
  dialog.showModal();
}

// The sidebar's sections as tabs, one shown at a time; the last one picked opens next time.
const TAB_KEY = "forge-gallery-tab";
function sideTabs(list) {
  let current = "curate";
  try { current = localStorage.getItem(TAB_KEY) || current; } catch { /* private window */ }
  if (!list.some(([id]) => id === current)) current = list[0][0];
  const panels = list.map(([id, , body]) => el("div.gallery-tab-panel", { id: `gallery-tab-${id}`, role: "tabpanel", hidden: id !== current }, body));
  const buttons = list.map(([id, label]) => el("button", { type: "button", role: "tab", "aria-selected": String(id === current),
    "aria-controls": `gallery-tab-${id}`, onclick: () => {
      buttons.forEach((b, k) => b.setAttribute("aria-selected", String(list[k][0] === id)));
      panels.forEach((p, k) => { p.hidden = list[k][0] !== id; });
      try { localStorage.setItem(TAB_KEY, id); } catch { /* ignore */ }
    } }, label));
  return [el("div.gallery-tabs", { role: "tablist", "aria-label": "About this file" }, buttons), ...panels];
}

// A model-made page (the GLB coder's 3D scenes), live. It is code nobody has read, so it
// runs in a sandboxed frame with an opaque origin: no cookie, no /api, scripts only inline
// or from the local three.js (server/forge/pages.py sends the matching policy).
function scene(i) {
  return el("iframe.gallery-scene", { src: i.url, sandbox: "allow-scripts allow-downloads",
    title: `3D scene: ${i.label || i.file}`, referrerpolicy: "no-referrer", allow: "fullscreen" });
}

// ---- getting a file out: download it, or save it into a folder on this machine ----

const PLACE_KEY = "forge-save-place";
const baseName = (f) => f.split("/").pop();

function keepIt(i) {
  const panel = el("div.gallery-save", { hidden: true });
  const n = i.parts?.length || 0;
  return el("section.gallery-keep.stack", {},
    el("div.row", {},
      el("a.button", { href: i.url, download: baseName(i.file) }, "Download"),
      n ? el("a.button", { href: `/api/jobs/${i.job}/files.zip`, download: `${i.job}.zip`,
        title: "This file, its parts and their provenance in one zip" }, `Download with parts (${n})`) : null,
      !i.job ? null : el("button", { type: "button", "aria-expanded": "false", onclick: (e) => {
        panel.hidden = !panel.hidden;
        e.currentTarget.setAttribute("aria-expanded", String(!panel.hidden));
        if (!panel.hidden && !panel.childElementCount) savePanel(i, panel);
      } }, "Copy to a folder")),
    panel);
}

// Pick a place (Web projects, Desktop ...) and a folder inside it by clicking through;
// the file (and its parts, if asked) is copied there with provenance beside each one.
async function savePanel(i, panel) {
  let remembered = {};
  try { remembered = JSON.parse(localStorage.getItem(PLACE_KEY) || "{}"); } catch { /* private window */ }
  let list;
  try { list = await get("/api/places"); } catch (e) { panel.replaceChildren(el("p.bad", {}, e.message)); return; }
  if (!list.length) { panel.replaceChildren(el("p", {}, "No save places are set up (settings: save_places).")); return; }
  const st = { place: list.some((p) => p.name === remembered.place) ? remembered.place : list[0].name, path: remembered.path || "" };
  const place = el("select", { "aria-label": "Place", onchange: () => { st.place = place.value; st.path = ""; browse(); } },
    list.map((p) => el("option", { value: p.name, title: p.root }, p.name)));
  place.value = st.place;
  const where = el("p.gallery-save-where");
  const dirs = el("ul.gallery-save-dirs", { "aria-label": "Folders" });
  const filter = el("input", { type: "search", placeholder: "Filter folders", "aria-label": "Filter folders", oninput: () => drawDirs() });
  const fresh = el("input", { placeholder: "New folder (optional)", "aria-label": "New folder", maxlength: 120 });
  const withParts = i.parts?.length ? el("input", { type: "checkbox" }) : null;
  const replace = el("input", { type: "checkbox" });
  const status = el("p.gallery-save-status", { role: "status" });
  let found = { folders: [] };

  function drawDirs() {
    const q = filter.value.trim().toLowerCase();
    const shown = found.folders.filter((d) => !q || d.toLowerCase().includes(q));
    dirs.replaceChildren(
      st.path ? el("li", {}, el("button.small.ghost", { type: "button", onclick: () => { st.path = st.path.split("/").slice(0, -1).join("/"); browse(); } }, "Up one folder")) : null,
      ...shown.slice(0, 200).map((d) => el("li", {}, el("button.small.ghost", { type: "button", onclick: () => { st.path = st.path ? `${st.path}/${d}` : d; browse(); } }, d))),
      shown.length ? null : el("li.muted", {}, found.folders.length ? "No folder matches." : "No folders inside."));
  }

  async function browse() {
    filter.value = "";
    try {
      found = await get(`/api/places/${encodeURIComponent(st.place)}/folders?path=${encodeURIComponent(st.path)}`);
      st.path = found.path;
    } catch (e) {
      st.path = "";
      found = { folders: [], files: 0 };
      status.textContent = e.message;
    }
    const root = list.find((p) => p.name === st.place).root;
    where.replaceChildren("Into ", el("code", {}, st.path ? `${root}/${st.path}` : root), ` (${found.files ?? 0} files there)`);
    drawDirs();
  }

  async function save() {
    const files = [i.file, ...(withParts?.checked ? i.parts.map((p) => p.file) : [])];
    status.textContent = "Copying...";
    try {
      const r = await fetch("/api/places/save", { method: "POST", credentials: "same-origin", headers: { "content-type": "application/json" },
        body: JSON.stringify({ job: i.job, files, place: st.place, path: st.path, new_folder: fresh.value.trim(), replace: replace.checked }) });
      const done = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(done.detail || `not saved (${r.status})`);
      try { localStorage.setItem(PLACE_KEY, JSON.stringify({ place: st.place, path: st.path })); } catch { /* ignore */ }
      status.replaceChildren(`Copied ${done.files.length} file${done.files.length > 1 ? "s" : ""}, each with its provenance:`,
        el("ul", {}, done.files.map((f) => el("li", {}, el("code", {}, f)))));
      if (fresh.value.trim()) { fresh.value = ""; browse(); }
    } catch (e) {
      status.textContent = e.message;
    }
  }

  panel.replaceChildren(
    el("label.gallery-save-field", {}, "Place", place),
    where, filter, dirs, fresh,
    withParts ? el("label.sprite-check", {}, withParts, `With its parts (${i.parts.length})`) : null,
    el("label.sprite-check", { title: "Otherwise a file with the same name is kept and the new one is numbered" }, replace, "Replace files with the same name"),
    el("button.primary", { type: "button", onclick: save }, "Copy here"),
    status);
  browse();
}

// The run's other files (depth layers, maps, a web page): small, in the details only.
function parts(list) {
  if (!list?.length) return null;
  return [el("dt", {}, `Parts (${list.length})`),
    el("dd.gallery-refs", {}, list.map((p) => el("a", { href: p.url, target: "_blank", rel: "noopener", title: p.file },
      p.thumb ? el("img", { src: p.thumb, alt: p.file, loading: "lazy" }) : el("span.gallery-part", {}, p.file))))];
}

// Reference images a run was given (upload ids or job:<id>/<file>), shown small.
function refs(inputs) {
  const given = ["reference", "reference2", "structure", "image"].map((k) => inputs?.[k]).filter(Boolean);
  if (!given.length) return null;
  const src = (r) => (r.startsWith("job:") ? `/api/outputs/${r.slice(4)}` : `/api/uploads/${r}`);
  return [el("dt", {}, given.length > 1 ? "References" : "Reference"),
    el("dd.gallery-refs", {}, given.map((r) => el("a", { href: src(r), target: "_blank", rel: "noopener" },
      el("img", { src: src(r), alt: "Reference image" }))))];
}
