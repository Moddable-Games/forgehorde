// Gallery: every picture and sound a tool job made, filtered by collection,
// model, tool and words in the prompt. A collection (a trial, a batch) can be
// laid out as prompts against models. Any item can be run again with its own
// inputs, or used as the reference image for a new picture.
import { openPicture } from "./sprite.js";
import { openSound } from "./audio.js";
import { openMedia } from "./video.js";
import { openInDesign } from "./design.js";
import { el, get, link, pageHead, send } from "./api.js";

const ALL = "";
let state = { q: "", collection: ALL, model: ALL, tool: ALL, kind: ALL, layout: "grid", checks: false };
try { state = { ...state, ...JSON.parse(localStorage.getItem("forge-gallery") || "{}") }; } catch { /* private window */ }
const remember = () => { try { localStorage.setItem("forge-gallery", JSON.stringify(state)); } catch { /* ignore */ } };

// #gallery/<collection> opens a collection ("all" for every one);
// #gallery/<collection>/<job id> also opens that job's picture.
export async function render(view, [arg, jobId]) {
  const items = await get("/api/gallery");
  if (arg) state.collection = arg === "all" ? ALL : decodeURIComponent(arg);
  view.append(pageHead("Gallery", "Everything the tools have made, newest first. Pick a collection to compare its prompts across models; open a picture to see how it was made, run it again or use it as a reference."));
  if (!items.length) return view.append(el("p.empty", {}, "Nothing yet. Pictures and sounds appear here when a tool job finishes."));

  const dialog = el("dialog.gallery-zoom", {});
  const body = el("div.gallery-body", {});
  const bar = el("div.gallery-bar.panel", {});
  view.append(bar, body, dialog);

  const draw = () => {
    remember();
    const shown = filter(items);
    bar.replaceChildren(...controls(items, shown, draw));
    if (!shown.length) return body.replaceChildren(el("p.empty", {}, "Nothing matches these filters."));
    const compare = state.layout === "compare" && state.collection;
    body.replaceChildren(compare ? compareTable(shown, dialog) : grid(shown, dialog));
  };
  draw();
  const linked = jobId && items.find((i) => i.job === jobId);
  if (linked) zoom(linked, dialog);
}

const filtered = () => !!(state.q || state.collection || state.model || state.tool || state.kind);

function filter(items) {
  const words = state.q.toLowerCase().split(/\s+/).filter(Boolean);
  return items.filter((i) => (state.checks || !i.checker || (state.tool && state.tool === i.tool_name))
    && (!state.collection || i.collection === state.collection)
    && (!state.model || i.model === state.model) && (!state.tool || i.tool_name === state.tool)
    && (!state.kind || i.kind === state.kind)
    && words.every((w) => `${i.prompt || ""} ${i.label || ""} ${i.file}`.toLowerCase().includes(w)));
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
  const search = el("input", { type: "search", placeholder: "Words in the prompt", value: state.q });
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
        onclick: () => { Object.assign(state, { q: "", collection: ALL, model: ALL, tool: ALL, kind: ALL }); draw(); } },
      `Show everything (${items.filter((i) => state.checks || !i.checker).length})`) : null),
  ];
}

const cost = (i) => [i.seconds != null ? `${Math.round(i.seconds)} s` : null, i.peak_gb ? `${i.peak_gb} GB` : null]
  .filter(Boolean).join(", ");

function tile(i, dialog, caption = true) {
  const media = i.kind === "image"
    ? el("button.gallery-thumb", { type: "button", onclick: () => zoom(i, dialog), "aria-label": `Open ${i.file}` },
      el("img", { src: i.thumb, alt: i.prompt || i.file, loading: "lazy" }))
    : i.kind === "audio" ? el("audio", { controls: true, preload: "none", src: i.url })
    : i.kind === "scene" ? el("button.gallery-thumb.gallery-scene-thumb", { type: "button", onclick: () => zoom(i, dialog), "aria-label": `Open the 3D scene ${i.label || i.file}` },
      el("img", { src: i.thumb, alt: `Still of the 3D scene ${i.label || i.file}`, loading: "lazy",
        onerror: (e) => e.target.remove() }),   // no still (Chrome missing): the badge alone
      el("span.gallery-scene-badge", { title: "Open to turn, zoom and export" }, "3D"))
    : el("video", { controls: true, preload: "metadata", src: i.url });
  // in a comparison cell, sounds and videos still say which they are (take, voice)
  const which = !caption && i.kind !== "image" && i.variant ? el("figcaption.muted.small", {}, i.variant) : null;
  return el("figure.gallery-tile", {}, media, which, caption ? el("figcaption", {},
    el("strong", {}, i.model), i.variant ? el("span", {}, i.variant) : null, el("span", { title: i.file }, i.label || i.file.split("/").pop()),
    // runs with several results (four stems, two videos): which one this is
    i.label ? el("span.muted.small", {}, i.file.split("/").pop()) : null,
    el("span.machine", {}, cost(i)),
    i.parts?.length ? el("span.muted.small", {}, `+${i.parts.length} parts`) : null,
    !["image", "scene"].includes(i.kind) ? el("button.small", { type: "button", onclick: () => zoom(i, dialog) }, "Details") : null) : null);
}

function grid(items, dialog) {
  return el("div.gallery-grid", {}, items.map((i) => tile(i, dialog)));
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

// The full picture with how it was made.
function zoom(i, dialog) {
  const rerun = (tool, inputs) => {
    sessionStorage.setItem("forge-rerun", JSON.stringify({ tool, inputs, collection: i.collection, label: i.label }));
    dialog.close();
    location.hash = `#tools/${tool}`;
  };
  // A new picture from this one: same prompt, a model that takes references.
  const asReference = () => rerun("image-models", {
    ...(i.tool === "image-models" ? i.inputs : { prompt: i.prompt || "" }),
    model: i.tool === "image-models" && /Klein|Qwen/.test(i.model) ? i.inputs.model : "flux2-klein-4b",
    reference: `job:${i.job}/${i.file}`,
  });
  const date = i.made ? new Date(i.made * 1000).toLocaleString() : "";
  dialog.replaceChildren(el("div.gallery-zoom-inner", {},
    el("div.gallery-zoom-media", {}, i.kind === "image" ? el("img", { src: i.url, alt: i.prompt || i.file })
      : i.kind === "audio" ? el("audio", { controls: true, src: i.url })
      : i.kind === "scene" ? scene(i)
      : el("video", { controls: true, src: i.url })),
    el("div.gallery-zoom-about.stack", {},
      el("div.row", {}, el("h2.grow", {}, i.model, i.variant ? `, ${i.variant}` : ""), el("button.ghost", { type: "button", onclick: () => dialog.close() }, "Close")),
      i.prompt ? el("p", {}, i.prompt) : null,
      el("dl.gallery-facts", {},
        el("dt", {}, "Tool"), el("dd", {}, i.tool_name),
        i.seed != null ? [el("dt", {}, "Seed"), el("dd.num", {}, i.seed)] : null,
        cost(i) ? [el("dt", {}, "Took"), el("dd.machine", {}, cost(i))] : null,
        i.collection ? [el("dt", {}, "Collection"), el("dd", {}, i.collection, i.label ? `, ${i.label}` : "")] : null,
        refs(i.inputs),
        el("dt", {}, "Licence"), el("dd", {}, i.licence || "not recorded"),
        el("dt", {}, "Made"), el("dd", {}, date, i.imported ? " (brought in from a script run)" : ""),
        el("dt", {}, "Job"), el("dd", {}, el("code", {}, i.job)),
        parts(i.parts)),
      el("div.row", {},
        /-editor$/.test(i.tool) ? null : el("button.primary", { type: "button", onclick: () => rerun(i.tool, i.inputs) }, "Run again"),   // editor renders have no tool to rerun
        i.kind === "image" ? el("button", { type: "button", onclick: asReference }, "Use as reference") : null,
        // a picture becomes a moving depth scene (video and web page)
        i.kind === "image" ? el("button", { type: "button", onclick: () => rerun("parallax", { image: `job:${i.job}/${i.file}` }) }, "Make a parallax scene") : null,
        i.kind === "image" ? el("button", { type: "button", onclick: () => rerun("sprite-sheet", { image: `job:${i.job}/${i.file}` }) }, "Make a sprite sheet") : null,
        i.kind === "image" ? el("button", { type: "button", onclick: () => openPicture(i.url, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Open in Sprite editor") : null,
        // a "Picture to layers" result opens as a design: text, subject and background as layers
        i.tool === "design-layers" ? el("button.primary", { type: "button", onclick: async (e) => {
          e.target.disabled = true;
          try {
            const out = await send("POST", `/api/designs/from-job/${i.job}`, {});
            location.hash = `#design/${out.id}`;
          } catch (err) { e.target.disabled = false; e.target.textContent = err.message; }
        } }, "Open as a design") : null,
        i.kind === "image" ? el("button", { type: "button", onclick: () => openInDesign(`job:${i.job}/${i.file}`, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Open in Design editor") : null,
        i.kind === "video" ? el("button", { type: "button", onclick: () => rerun("sprite-sheet", { video: `job:${i.job}/${i.file}`, mode: "video" }) }, "Make a sprite sheet") : null,
        // a sound feeds the audio tools: its parts, or its notes
        i.kind === "scene" ? null : el("button", { type: "button", onclick: () => openMedia(`job:${i.job}/${i.file}`, i.kind, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Open in Video editor"),
        i.kind === "audio" ? el("button", { type: "button", onclick: () => openSound(`job:${i.job}/${i.file}`, i.label || i.file.replace(/\.[^.]+$/, "")) }, "Open in Audio editor") : null,
        // a voice seeds new voices: the line spoken by someone who sounds close to it
        i.kind === "audio" ? el("button", { type: "button", onclick: () => rerun("voice-clone", { voice: `job:${i.job}/${i.file}` }) }, "New voice from this") : null,
        i.kind === "audio" ? el("button", { type: "button", onclick: () => rerun("stem-split", { audio: `job:${i.job}/${i.file}` }) }, "Split into stems") : null,
        i.kind === "audio" ? el("button", { type: "button", onclick: () => rerun("audio-notes", { audio: `job:${i.job}/${i.file}` }) }, "Turn into notes") : null,
        i.parts?.some((p) => p.kind === "page") ? link(i.parts.find((p) => p.kind === "page").url, "Open the web page") : null,
        i.kind === "scene" ? el("a", { href: i.url, target: "_blank", rel: "noopener" }, "Open in its own tab") : link(i.url, "Open the file")),
      keepIt(i))));
  dialog.showModal();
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
    el("h3", {}, "Keep it"),
    el("div.row", {},
      el("a.button", { href: i.url, download: baseName(i.file) }, "Download"),
      n ? el("a.button", { href: `/api/jobs/${i.job}/files.zip`, download: `${i.job}.zip`,
        title: "This file, its parts and their provenance in one zip" }, `Download with parts (${n})`) : null,
      el("button", { type: "button", "aria-expanded": "false", onclick: (e) => {
        panel.hidden = !panel.hidden;
        e.currentTarget.setAttribute("aria-expanded", String(!panel.hidden));
        if (!panel.hidden && !panel.childElementCount) savePanel(i, panel);
      } }, "Save to a folder")),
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
    status.textContent = "Saving...";
    try {
      const r = await fetch("/api/places/save", { method: "POST", credentials: "same-origin", headers: { "content-type": "application/json" },
        body: JSON.stringify({ job: i.job, files, place: st.place, path: st.path, new_folder: fresh.value.trim(), replace: replace.checked }) });
      const done = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(done.detail || `not saved (${r.status})`);
      try { localStorage.setItem(PLACE_KEY, JSON.stringify({ place: st.place, path: st.path })); } catch { /* ignore */ }
      status.replaceChildren(`Saved ${done.files.length} file${done.files.length > 1 ? "s" : ""}, each with its provenance:`,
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
    el("button.primary", { type: "button", onclick: save }, "Save here"),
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
