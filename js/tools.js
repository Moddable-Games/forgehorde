// Tools: a form for each tool, built from its tool.json inputs, so a new
// plug-in shows up here with no UI code.
import { el, get, link, pageHead, send, tabs } from "./api.js";
import { outputs } from "./jobs.js";
import { personBox } from "./person-pick.js";

// Tool types (each tool.json's category), most tools first: the second row of the
// nav. #tools/<type> opens a type's first tool; #tools/<id> opens one tool.
export function types(tools) {
  const count = {};
  tools.forEach((t) => (count[t.category] = (count[t.category] || 0) + 1));
  return Object.keys(count).sort((a, b) => count[b] - count[a] || a.localeCompare(b));
}

const LABELS = { "3d": "3D" };
export const typeLabel = (type) => type ? LABELS[type] || type[0].toUpperCase() + type.slice(1) : "Other";

export async function render(view, [arg]) {
  const [tools, recent] = await Promise.all([get("/api/tools"), get("/api/jobs").catch(() => [])]);
  const type = tools.find((t) => t.id === arg)?.category || (types(tools).includes(arg) ? arg : types(tools)[0]);
  const ofType = tools.filter((t) => t.category === type);
  const tool = ofType.find((t) => t.id === arg) || ofType[0];
  view.append(pageHead(type ? `${typeLabel(type)} tools` : "Tools", "Models wrapped as tools: fill in the form and run. Runs wait their turn on the one-at-a-time queue and stay on the Jobs page."));
  if (!tool) return view.append(el("p.empty", {}, "No tools installed. A tool is a folder in tools/ with a tool.json and a run.py (see Docs, Writing a tool)."));
  // Tools sharing a `group` (tool.json) sit under one tab, with a picker row for the ways in it
  // (Generate: Z-Image and Klein, Anima, SDXL, RD Flow 64); a tool without one is its own tab.
  const groupOf = (t) => t.group || t.name;
  const groups = [];
  for (const t of ofType) {
    const g = groups.find((x) => x.name === groupOf(t));
    if (g) g.tools.push(t); else groups.push({ name: groupOf(t), tools: [t] });
  }
  const mine = groups.find((g) => g.tools.includes(tool));
  view.append(tabs(groups.map((g) => [`#tools/${g.tools[0].id}`, g.name]), `#tools/${mine.tools[0].id}`));
  if (mine.tools.length > 1) {
    view.append(el("nav.tool-picker", { "aria-label": `${mine.name}: choose how` },
      mine.tools.map((t) => el("a" + (t === tool ? ".on" : ""), { href: `#tools/${t.id}`, title: t.model_name || "" }, t.pick || t.name))));
  }

  // "Run again" or "Send to a tool" on the Gallery page, or Edit on a waiting job (Jobs page),
  // leaves the inputs to start from.
  let pre = null;
  try { pre = JSON.parse(sessionStorage.getItem("forge-rerun") || "null"); } catch { /* ignore */ }
  if (pre?.tool === tool.id) sessionStorage.removeItem("forge-rerun"); else pre = null;
  const given = pre?.inputs || {};
  const editing = pre?.edit || null;   // a queued job's id: Save changes edits it instead of running anew
  if (editing) view.append(el("p.lede.tool-editing", {}, "Editing a run that is waiting in the queue. Save changes keeps its place; it can no longer change once it starts."));

  const { form, fields, collect } = buildForm(tool, given);
  // Optional grouping for the Gallery page: a collection (a trial, a batch) and
  // this run's label in it, so a collection can be compared prompt by model.
  const collection = el("input", { type: "text", maxlength: 80, placeholder: "for example Title screens", value: pre?.collection || "" });
  const label = el("input", { type: "text", maxlength: 80, placeholder: "for example rooftop", value: pre?.label || "" });
  form.append(el("div.tool-group", {},
    el("label.field", {}, el("span.label", {}, "Gallery collection"), collection),
    el("label.field", {}, el("span.label", {}, "Label in it"), label),
    el("span.hint", {}, "Optional. Runs in one collection can be compared prompt against model on the Gallery page.")));
  const result = el("div.tool-result", {});
  // tool.json "people": a Person box first, filling the form from the People page (js/person-pick.js).
  const person = tool.people ? personBox(fields, collection, pre?.person, !given.prompt) : null;
  if (person) form.prepend(person.node);
  const personId = () => person?.value() || (editing ? pre?.person : null) || null;
  if (!editing) form.append(compareBoard(tool, fields, collect, collection, label, result, personId));
  const run = el("button.primary", { onclick: async () => {
    const inputs = collect();
    // Inputs the form does not show (hidden ones a script set) stay as the waiting job had them.
    if (editing) Object.entries(given).forEach(([name, v]) => { if (!(name in fields)) inputs[name] = v; });
    run.disabled = true;
    result.replaceChildren(el("span.pill.warn", {}, "queued"));
    try {
      const body = { inputs, collection: collection.value.trim() || null, label: label.value.trim() || null, person: personId() };
      const job = editing ? await send("PUT", `/api/jobs/${editing}`, body) : await send("POST", `/api/tools/${tool.id}/run`, body);
      if (editing) {   // the same job, still waiting: say so and go back to the queue
        sessionStorage.removeItem("forge-rerun");
        result.replaceChildren(el("p", {}, "Changes saved. The run keeps its place in the queue. ", el("a", { href: "#jobs" }, "Back to the queue")));
        run.disabled = false;
        return;
      }
      follow(job.id, result, () => (run.disabled = false));
    } catch (e) {
      result.replaceChildren(el("p.error", {}, e.message));
      run.disabled = false;
    }
  } }, editing ? "Save changes" : "Run");
  form.append(el("div.row", {}, run, editing ? el("a.small", { href: "#jobs" }, "Back to the queue, unchanged") : null));

  view.append(el("div.tool-layout", {},
    el("section.panel.stack", {}, form, result),
    el("aside.panel.tool-about", {},
      el("h2", {}, tool.name), el("p", {}, tool.summary),
      el("dl", {},
        el("dt", {}, "Licence"), el("dd", {}, tool.licence || "not recorded"),
        tool.hosting?.length ? [el("dt", {}, "As a hosted service"), el("dd", {}, tool.hosting.map((h) =>
          el("div", { title: `${h.licence}. ${h.note}` }, `${h.model}: ${HOSTING[h.hosting]}`,
            h.hosting === "yes" ? null : el("div.hint", {}, h.note))))] : null,
        tool.source ? [el("dt", {}, "Source"), el("dd", {}, tool.source.split(/,\s*/).map((src) =>
          el("div", {}, link(src, src.replace(/^https?:\/\//, "")))))] : null,
        el("dt", {}, "Runs in"), el("dd", {}, `the ${tool.runtime || "forge"} Python environment`),
        lastRun(recent, tool.id)))));
}

// A tool's form, built from its tool.json inputs and starting from `given`: the Tools page's and
// the editors' (js/use-tool.js). Returns {form, fields, collect}: collect() is what a run sends.
export function buildForm(tool, given = {}) {
  const fields = {};
  const form = el("div.tool-form", {});
  const pickers = {};   // image input name -> its click stage (for a points input)
  for (const [name, spec] of Object.entries(tool.inputs || {})) {
    let input;
    if (["image", "audio", "video", "model"].includes(spec.type)) {
      const field = imageInput(spec, (url) => pickers[name]?.show(url), given[name]);
      fields[name] = { spec, value: field.value, node: field.node, set: field.set };
      form.append(field.node);
      continue;
    }
    if (spec.type === "points") {
      const stage = pointsInput(spec);
      pickers[spec.image] = stage;
      fields[name] = { spec, value: stage.value, node: stage.node };
      form.append(stage.node);
      continue;
    }
    if (spec.hidden) continue;   // kept for older callers, not shown
    if (spec.type === "multi") {   // ticked choices: every ticked one is used
      const start = [].concat(given[name] ?? spec.default ?? []).map(String);
      const boxes = spec.choices.map((c) => {
        const value = typeof c === "object" ? c.value : c;
        const box = el("input", { type: "checkbox", value: String(value), checked: start.includes(String(value)) });
        box.dataset.raw = JSON.stringify(value);
        return el("label.multi-choice", {}, box, " ", typeof c === "object" ? c.label : String(c));
      });
      // spec.other: a box for values of one's own beside the listed ones (comma-separated)
      const other = spec.other ? el("input.multi-other", { type: "text", inputmode: spec.other.type === "number" ? "decimal" : "text",
        placeholder: spec.other.placeholder || "Other: type values, comma-separated", "aria-label": `${spec.label || name}: other values` }) : null;
      const typed = () => (other?.value || "").split(",").map((v) => v.trim()).filter(Boolean)
        .map((v) => (spec.other.type === "number" ? Number(v) : v));
      const node = el("fieldset.field.multi", {}, el("legend.label", {}, spec.label || name),
        el("div.multi-choices", {}, boxes, other ? el("label.multi-choice.multi-other-wrap", {}, other) : null),
        spec.help ? el("span.hint", {}, spec.help) : null);
      fields[name] = { spec, node, value: () => boxes.map((b) => b.querySelector("input")).filter((b) => b.checked)
        .map((b) => JSON.parse(b.dataset.raw)).concat(typed()) };
      form.append(node);
      continue;
    }
    if (spec.choices) {
      input = el("select", {}, spec.choices.map((c) => typeof c === "object"
        ? el("option", { value: c.value }, c.label) : el("option", { value: c }, c)));
    } else if (spec.type === "number") {
      input = el("input", { type: "number", min: spec.min, max: spec.max, step: spec.step || "any" });
    } else if (spec.multiline) {
      input = el("textarea", { rows: 4, maxlength: spec.max_length });
    } else {
      input = el("input", { type: "text", maxlength: spec.max_length });
    }
    if (given[name] !== undefined) input.value = given[name];
    else if (spec.default !== undefined) input.value = spec.default;
    const meter = spec.max_tokens ? tokenMeter(spec, input, () => fields) : null;
    const node = el("label.field", {}, el("span.label", {}, spec.label || name), input,
      meter, spec.help ? el("span.hint", {}, spec.help) : null);
    fields[name] = { spec, node, input, value: () => (spec.type === "number" ? Number(input.value) : input.value) };
    form.append(node);
  }
  // show_when: {"<choice input>": [values]} shows a field only while every named choice has one of
  // those values (an engine's own settings, a mode's source sound); hidden fields are not sent.
  const showing = (spec) => Object.entries(spec.show_when || {}).every(([other, values]) =>
    !fields[other]?.input || values.map(String).includes(String(fields[other].input.value)));
  const refresh = () => Object.values(fields).forEach((f) => { if (f.node) f.node.hidden = !showing(f.spec); });
  Object.values(fields).forEach((f) => f.input?.addEventListener("change", refresh));
  refresh();
  const collect = () => {
    const inputs = {};
    for (const [name, { value, node }] of Object.entries(fields)) {
      if (node?.hidden) continue;
      const v = value();
      if (v !== null && v !== undefined) inputs[name] = v;
    }
    return inputs;
  };
  return { form, fields, collect };
}

// May other people be given a model over a service of ours (catalog/hosting.json)?
const HOSTING = { yes: "allowed", conditions: "allowed with conditions", no: "not allowed", unknown: "not known" };

// What the last finished run of this tool cost, to plan the next one.
function lastRun(jobs, toolId) {
  const job = jobs.find((j) => j.kind === "tool" && j.params?.tool === toolId && j.status === "done" && j.memory?.total_gb && !j.imported);
  if (!job) return null;
  const m = job.memory;
  return [el("dt", {}, "Last run"), el("dd.machine", {},
    `${(job.finished - job.started).toFixed(0)} s, memory peak ${m.peak_used_gb} of ${Math.round(m.total_gb)} GB`,
    m.swap_grew_gb >= 0.5 ? `, swap grew ${m.swap_grew_gb} GB` : "")];
}

// An image or audio input: pick a file, it uploads at once (POST /api/uploads)
// and the field's value is the upload id. `preset` (an upload id or
// job:<id>/<file>) starts it filled, as when the Gallery sends a file over.
function imageInput(spec, onImage, preset) {
  let id = preset || null;
  const sound = spec.type === "audio", video = spec.type === "video", model = spec.type === "model";
  const what = sound ? "a sound" : video ? "a video" : model ? "a 3D model" : "a picture";
  const status = el("span.hint", {}, preset ? `Using ${preset.startsWith("job:") ? `${what} from the gallery` : "an earlier upload"}. Pick a file to replace it.` : spec.help || "");
  const src = preset ? (preset.startsWith("job:") ? `/api/outputs/${preset.slice(4)}` : `/api/uploads/${preset}`) : null;
  const preview = sound ? el("audio.input-preview", { controls: true, preload: "none", hidden: !preset, src })
    : video ? el("video.input-preview", { controls: true, muted: true, loop: true, preload: "metadata", hidden: !preset, src })
    : model ? el("span.input-preview.hint", { hidden: true })   // a GLB has no preview here; the Scene editor shows it
    : el("img.input-preview", { alt: "", hidden: !preset, src });
  if (preset && !sound && !video && !model) setTimeout(() => onImage(preview.src));
  // set(src): fill it from elsewhere (the Person box), an upload id or job:<id>/<file>, as a preset would.
  const set = (v) => {
    id = v;
    file.value = "";
    preview.src = v.startsWith("job:") ? `/api/outputs/${v.slice(4)}` : `/api/uploads/${v}`;
    if (!model) preview.hidden = false;
    remove.hidden = false;
    status.textContent = `Using ${what} from ${v.startsWith("job:") ? "the gallery" : "an earlier upload"}. Pick a file to replace it.`;
    if (!sound && !video && !model) onImage(preview.src);
  };
  const file = el("input", { type: "file", accept: video ? "video/mp4,video/webm,.mp4,.webm" : sound ? "audio/wav,audio/x-wav,audio/mpeg,audio/flac,audio/ogg,.wav,.mp3,.flac,.ogg"
    : model ? "model/gltf-binary,.glb" : "image/png,image/jpeg,image/webp,image/gif" });
  // Remove: the input goes back to empty (nothing is sent for it), as if never filled in.
  const remove = el("button.small.ghost", { type: "button", hidden: !preset, onclick: () => {
    id = null;
    file.value = "";
    preview.removeAttribute("src");
    if (sound || video) preview.load();
    preview.hidden = true;
    remove.hidden = true;
    status.textContent = spec.help || "";
    if (!sound && !video && !model) onImage(null);
  } }, `Remove ${what}`);
  file.addEventListener("change", async () => {
    const f = file.files[0];
    if (!f) return;
    id = null;
    status.textContent = `Uploading ${f.name}…`;
    try {
      const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin",
        headers: { "content-type": f.type || "application/octet-stream" }, body: f });
      const body = await r.json();
      if (!r.ok) throw new Error(body.detail || r.statusText);
      id = body.id;
      status.textContent = `${f.name}, ${(f.size / 1e6).toFixed(2)} MB, uploaded`;
      const url = URL.createObjectURL(f);
      if (!model) { preview.src = url; preview.hidden = false; }
      remove.hidden = false;
      if (!sound && !video && !model) onImage(url);
    } catch (e) {
      status.textContent = `Upload failed: ${e.message}`;
    }
  });
  return { node: el("label.field", {}, el("span.label", {}, spec.label || (sound ? "Sound" : video ? "Video" : model ? "3D model" : "Image")), file, preview,
    el("div.row", {}, status, remove)), value: () => id, set };
}

// A points input: click the image to keep that part, shift-click to leave
// something out. Points are in the image's own pixels.
function pointsInput(spec) {
  const points = [];
  const img = el("img", { alt: "Click to place points" });
  const marks = el("div.pick-marks", {});
  const stage = el("div.pick-stage", { hidden: true }, img, marks);
  const count = el("span.hint", {}, "Pick an image first.");
  const clear = el("button.small", { type: "button", onclick: () => { points.length = 0; draw(); } }, "Clear clicks");
  const draw = () => {
    marks.replaceChildren(...points.map(([x, y, keep]) => {
      const dot = el("span.pick-dot" + (keep ? ".keep" : ".drop"), { title: keep ? "keep" : "leave out" });
      dot.style.left = `${(x / img.naturalWidth) * 100}%`;
      dot.style.top = `${(y / img.naturalHeight) * 100}%`;
      return dot;
    }));
    const keep = points.filter((p) => p[2]).length;
    count.textContent = points.length ? `${keep} to keep, ${points.length - keep} to leave out` : (spec.help || "Click the object.");
  };
  stage.addEventListener("click", (e) => {
    const r = img.getBoundingClientRect();
    const x = Math.round(((e.clientX - r.left) / r.width) * img.naturalWidth);
    const y = Math.round(((e.clientY - r.top) / r.height) * img.naturalHeight);
    if (points.length < (spec.max || 50)) points.push([x, y, e.shiftKey || e.altKey ? 0 : 1]);
    draw();
  });
  return {
    node: el("div.field", {}, el("span.label", {}, spec.label || "Points"), stage, el("div.row", {}, count, clear)),
    value: () => points.map((p) => [...p]),
    show(url) {
      points.length = 0;
      if (!url) { stage.hidden = true; img.removeAttribute("src"); count.textContent = "Pick an image first."; return; }
      img.src = url;
      stage.hidden = false;
      img.onload = draw;
    },
  };
}

// Compare board: the same inputs run across several models and/or several values of one other
// input (seed, strength, a style), every run in one collection. The Gallery's Compare view then
// lays them out: a row per value, a column per model.
const MAX_BOARD = 24;

function compareBoard(tool, fields, collect, collection, label, result, personId) {
  const shown = Object.entries(fields).filter(([, f]) => f.input && !f.node?.hidden);
  const modelField = shown.find(([name, f]) => name === "model" && f.spec.choices);
  const choiceLabel = (spec, v) => { const c = spec.choices.find((x) => String(typeof x === "object" ? x.value : x) === String(v)); return typeof c === "object" ? c.label : String(v); };
  const valueOf = (c) => (typeof c === "object" ? c.value : c);

  const models = modelField ? modelField[1].spec.choices.map((c) => {
    const box = el("input", { type: "checkbox", value: String(valueOf(c)) });
    return { box, node: el("label.multi-choice", {}, box, " ", typeof c === "object" ? c.label : String(c)) };
  }) : [];
  const varies = shown.filter(([name, f]) => name !== "model" && (f.spec.choices || f.spec.type === "number"));
  const vary = el("select", { "aria-label": "Also vary" }, el("option", { value: "" }, "Nothing else"),
    varies.map(([name, f]) => el("option", { value: name }, f.spec.label || name)));
  const values = el("input", { type: "text", placeholder: "Values, comma-separated", "aria-label": "Values" });
  const hint = el("span.hint", {});
  const count = el("span.muted", {});

  const picked = () => {
    const ms = models.filter((m) => m.box.checked).map((m) => m.box.value);
    const name = vary.value;
    const spec = name ? fields[name].spec : null;
    let vs = name ? values.value.split(",").map((v) => v.trim()).filter(Boolean) : [];
    if (spec?.type === "number") vs = vs.map(Number).filter((v) => !Number.isNaN(v));
    return { ms, name, spec, vs };
  };
  const update = () => {
    const name = vary.value, spec = name ? fields[name].spec : null;
    values.disabled = !name;
    values.placeholder = name ? "Values, comma-separated" : "Pick what to vary first";
    hint.textContent = !spec ? "" : spec.choices ? `One of: ${spec.choices.map(valueOf).join(", ")}`
      : `Numbers${spec.min != null ? ` from ${spec.min}` : ""}${spec.max != null ? ` to ${spec.max}` : ""}`;
    const { ms, vs } = picked();
    const n = Math.max(ms.length, 1) * Math.max(vs.length, 1);
    count.textContent = ms.length || vs.length ? `${n} run${n === 1 ? "" : "s"}${n > MAX_BOARD ? `: at most ${MAX_BOARD}` : ""}` : "";
  };
  vary.addEventListener("change", () => {
    const f = fields[vary.value];
    values.value = f ? String(f.value() ?? "") : "";
    update();
  });
  values.addEventListener("input", update);
  models.forEach((m) => m.box.addEventListener("change", update));

  const go = el("button", { type: "button", onclick: async () => {
    const { ms, name, spec, vs } = picked();
    if (!ms.length && !vs.length) return result.replaceChildren(el("p.error", {}, "Tick models or give values to vary."));
    if (spec?.choices) {
      const allowed = spec.choices.map((c) => String(valueOf(c)));
      const bad = vs.filter((v) => !allowed.includes(String(v)));
      if (bad.length) return result.replaceChildren(el("p.error", {}, `Not a choice of ${spec.label || name}: ${bad.join(", ")}`));
    }
    const runs = [];
    for (const m of ms.length ? ms : [null]) for (const v of vs.length ? vs : [null]) runs.push([m, v]);
    if (runs.length > MAX_BOARD) return result.replaceChildren(el("p.error", {}, `${runs.length} runs: a board is at most ${MAX_BOARD}.`));
    const stamp = new Date().toISOString().slice(0, 16).replace("T", " ");
    const board = collection.value.trim() || `Board: ${tool.name} ${stamp}`;
    const base = label.value.trim();
    go.disabled = true;
    try {
      for (const [m, v] of runs) {
        const inputs = collect();
        if (m !== null) inputs.model = m;
        if (v !== null) inputs[name] = v;
        const row = v === null ? base || "board" : `${base ? `${base}, ` : ""}${spec.label || name} ${spec.choices ? choiceLabel(spec, v) : v}`;
        await send("POST", `/api/tools/${tool.id}/run`, { inputs, collection: board, label: row, person: personId() });
      }
      try {   // open the Gallery on this collection, laid out as a table
        const g = JSON.parse(localStorage.getItem("forge-gallery") || "{}");
        localStorage.setItem("forge-gallery", JSON.stringify({ ...g, layout: "compare" }));
      } catch { /* private window */ }
      result.replaceChildren(el("p", {}, `${runs.length} runs queued in "${board}". `,
        el("a", { href: `#gallery/${encodeURIComponent(board)}` }, "Open the board"), " (results fill in as they finish), or ", el("a", { href: "#jobs" }, "watch the queue"), "."));
    } catch (e) {
      result.replaceChildren(el("p.error", {}, e.message));
    } finally { go.disabled = false; }
  } }, "Run the board");

  update();
  return el("details.compare-board", {},
    el("summary", {}, "Compare board"),
    el("div.tool-group", {}, el("span.hint", {}, "These settings run once for each model ticked and each value given, all in one Gallery collection, shown there as a table: a row per value, a column per model."),
    models.length ? el("fieldset.field.multi", {}, el("legend.label", {}, "Models"), el("div.multi-choices", {}, models.map((m) => m.node))) : null,
    varies.length ? el("label.field", {}, el("span.label", {}, "Also vary"), vary) : null,
    varies.length ? el("label.field", {}, el("span.label", {}, "Values"), values, hint) : null,
    el("div.row", {}, go, count)));
}

function follow(jobId, box, finished) {
  const timer = setInterval(async () => {
    const job = await get(`/api/jobs/${jobId}`);
    const working = job.status === "queued" || job.status === "running";
    box.replaceChildren(el("span.pill" + (working ? ".warn" : job.status === "done" ? ".ok" : ".bad"), {}, job.status), working && job.log.length ? el("div.log", {}, job.log.slice(-8).join("\n")) : null);
    if (job.status === "done" || job.status === "failed") {
      clearInterval(timer);
      finished();
      if (job.status === "failed") box.append(el("p.error", {}, `The tool stopped: ${job.error.split("\n")[0]}`),
        el("p.lede", {}, "The full log is on the ", el("a", { href: "#logs" }, "Logs page"), "."));
      else box.append(outputs(job));
    }
  }, 1500);
}


// A prompt's length in the model's own tokens, counted by the server as you type (a text input's
// "max_tokens" and "tokenizer" in tool.json, docs/PLUGINS.md). The words the model never reads are
// shown greyed under the box. "max_tokens_when" limits the count to some settings, e.g. only while
// an SDXL model is ticked: {"model": ["animagine", "illustrious"]} (choice or ticked boxes).
function tokenMeter(spec, input, fields) {
  const meter = el("span.token-meter", { "aria-live": "polite" });
  const applies = () => Object.entries(spec.max_tokens_when || {}).every(([other, values]) => {
    const f = fields()[other];
    if (!f) return true;
    const v = [].concat(f.value()).map(String);
    return v.some((x) => values.map(String).includes(x));
  });
  let timer = null, asked = 0;
  const update = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!input.value.trim() || !applies()) { meter.replaceChildren(); return; }
      const mine = ++asked;
      try {
        const r = await send("POST", "/api/tokens", { text: input.value, tokenizer: spec.tokenizer || "clip", limit: spec.max_tokens,
          before: spec.token_before || "", after: spec.token_after || "" });
        if (mine !== asked) return;   // a newer count is on its way
        const over = r.tokens > r.limit;
        meter.classList.toggle("over", over);
        const parts = [el("span.token-count", {}, `${r.tokens} of ${r.limit} tokens`
          + (r.added ? `, ${r.added} of them the tool's own words` : "") + ` (${r.counter}).`)];
        if (r.unread.trim()) parts.push(" The model never reads: ", el("span.token-unread", {}, r.unread.trim()));
        else if (r.added_unread) parts.push(" Your words fit; the tool's quality tags at the end are cut.");
        meter.replaceChildren(...parts);
      } catch { meter.replaceChildren(); }
    }, 300);
  };
  input.addEventListener("input", update);
  // a ticked model or a changed choice can switch the count on or off
  setTimeout(() => Object.keys(spec.max_tokens_when || {}).forEach((other) =>
    fields()[other]?.node?.addEventListener("change", update)), 0);
  update();
  return meter;
}
