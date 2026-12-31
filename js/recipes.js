// Recipes: saved chains of tools run on a batch, with an approval step where wanted
// (server/forge/recipes.py). #recipes lists them and their runs, #recipes/<id> starts a batch,
// #recipes/new and #recipes/edit/<id> build one, #recipes/run/<id> follows a run and is where
// the owner approves what waits.
import { el, get, pageHead, send } from "./api.js";

const STATE = {   // cell state -> [words, pill]
  waiting: ["waiting", ""], running: ["running", ".cool"], approve: ["look at this", ".warn"], done: ["done", ".ok"],
  skipped: ["skipped", ""], ended: ["not reached", ""], failed: ["failed", ".bad"], rejected: ["not used", ""], stopped: ["stopped", ""],
};
const MEDIA = ["image", "audio", "video", "model"];
const POLL_MS = 4000;
const fileUrl = (job, file) => `/api/outputs/${job}/${file.split("/").map(encodeURIComponent).join("/")}`;

export async function render(view, [arg, id]) {
  if (arg === "run") return runPage(view, id);
  const [recipes, tools] = await Promise.all([get("/api/recipes"), get("/api/tools")]);
  const nameOf = Object.fromEntries(tools.map((t) => [t.id, t.name]));
  if (arg === "new") return builder(view, null, tools);
  if (arg === "edit") return builder(view, recipes.find((r) => r.id === id), tools);
  const recipe = arg && recipes.find((r) => r.id === arg);
  return recipe ? batchPage(view, recipe, nameOf) : listPage(view, recipes, nameOf);
}

// "1 Cut out, then 2 Vectorise (you approve first)"
const stepList = (recipe, nameOf) => el("ol.recipe-steps", {}, recipe.steps.map((s) =>
  el("li", { title: nameOf[s.tool] || s.tool }, s.name || nameOf[s.tool] || s.tool, s.approve ? el("span.hint", {}, " you approve") : null)));

// ---- the list ----------------------------------------------------------------------------

async function listPage(view, recipes, nameOf) {
  const runs = await get("/api/recipe-runs").catch(() => []);
  view.append(pageHead("Recipes", "Chains of tools run on a batch: each step is an ordinary run in the queue, all of one stage before the next. Where a step asks for your approval, nothing goes on until you have picked.",
    el("a.button", { href: "#recipes/new" }, "New recipe")));
  if (runs.length) {
    view.append(el("h2", {}, "Runs"), el("ul.plain.recipe-runs", {}, runs.map((r) => el("li.panel", {},
      el("a", { href: `#recipes/run/${r.id}` }, r.collection),
      el("span.muted.small", {}, `${r.recipe}, ${r.items} item${r.items > 1 ? "s" : ""}`),
      el("span.recipe-counts", {}, Object.entries(r.counts).map(([s, n]) => el("span.pill" + STATE[s][1], {}, `${n} ${STATE[s][0]}`)))))));
  }
  view.append(runs.length ? el("h2", {}, "Recipes") : "", el("div.recipe-cards", {}, recipes.map((r) => el("section.panel.panel-pad.recipe-card", {},
    el("h3", {}, r.name), r.description ? el("p.small", {}, r.description) : null, stepList(r, nameOf),
    el("div.row", {}, el("a.button", { href: `#recipes/${r.id}` }, "Run on a batch"),
      el("a.small", { href: `#recipes/edit/${r.id}` }, r.shipped ? "Copy and change" : "Change"),
      r.shipped ? null : el("button.small.ghost.danger", { type: "button", onclick: async (e) => {
        if (!confirm(`Delete the recipe "${r.name}"? Its runs and their files stay.`)) return;
        await send("DELETE", `/api/recipes/${r.id}`);
        e.target.closest(".recipe-card").remove();
      } }, "Delete"))))));
}

// ---- starting a batch --------------------------------------------------------------------

async function batchPage(view, recipe, nameOf) {
  const { needs } = recipe;
  view.append(pageHead(recipe.name, recipe.description, el("a.button", { href: "#recipes" }, "All recipes")), stepList(recipe, nameOf));
  const status = el("p.small", { role: "status" });
  const form = el("section.panel.panel-pad.stack.recipe-batch", {});
  let items = () => [];
  if (needs.person) items = await peopleBox(form);
  else if (needs.file) items = await filesBox(form, needs.file, status);
  const lines = needs.text ? el("textarea", { rows: 6, placeholder: "One per line" }) : null;
  if (lines) form.append(el("label.field", {}, el("span.label", {}, needs.person || needs.file ? "A text for each, one per line in the same order" : "What to make, one per line"), lines));
  const collection = el("input", { type: "text", maxlength: 80, placeholder: `${recipe.name} and today's date` });
  const priority = el("select", {}, [["normal", "In turn"], ["urgent", "Before the rest"], ["overnight", "Overnight only"]].map(([v, l]) => el("option", { value: v }, l)));
  const go = el("button.primary", { type: "button", onclick: async () => {
    const texts = (lines?.value || "").split("\n").map((t) => t.trim()).filter(Boolean);
    const picked = items();
    const batch = needs.person || needs.file ? picked.map((x, i) => ({ ...x, text: texts[i] || "" })) : texts.map((text) => ({ text }));
    if (!batch.length) { status.textContent = "Nothing in the batch yet."; return; }
    go.disabled = true;
    try {
      const run = await send("POST", `/api/recipes/${recipe.id}/run`, { items: batch, collection: collection.value.trim() || null, priority: priority.value });
      location.hash = `#recipes/run/${run.id}`;
    } catch (e) { status.textContent = e.message; go.disabled = false; }
  } }, "Run");
  form.append(el("div.tool-group", {}, el("label.field", {}, el("span.label", {}, "Gallery collection"), collection),
    el("label.field", {}, el("span.label", {}, "When"), priority)), el("div.row", {}, go), status);
  view.append(form);
}

async function peopleBox(form) {
  const people = await get("/api/cast");
  const boxes = people.map((p) => el("label.multi-choice", {}, el("input", { type: "checkbox", value: p.id }), " ", p.name,
    p.rules?.hide_face ? el("span.hint", {}, " face never shown") : null));
  const all = el("button.small", { type: "button", onclick: () => boxes.forEach((b) => { b.querySelector("input").checked = true; }) }, "Everyone");
  form.append(el("fieldset.field.multi", {}, el("legend.label", {}, "Who"), el("div.multi-choices", {}, boxes), all));
  return () => boxes.map((b) => b.querySelector("input")).filter((b) => b.checked).map((b) => ({ person: b.value }));
}

const ACCEPT = { image: "image/png,image/jpeg,image/webp", audio: ".wav,.mp3,.flac,.ogg", video: ".mp4,.webm", model: ".glb" };

async function filesBox(form, kind, status) {
  const chosen = [];   // {file, label}
  const list = el("ul.plain.recipe-files", {});
  const draw = () => list.replaceChildren(...chosen.map((c) => el("li", {},
    kind === "image" ? el("img", { src: c.url, alt: "", loading: "lazy" }) : null, el("span", {}, c.label),
    el("button.small.ghost", { type: "button", "aria-label": `Take out ${c.label}`, onclick: () => { chosen.splice(chosen.indexOf(c), 1); draw(); } }, "Remove"))));
  const upload = el("input", { type: "file", multiple: true, accept: ACCEPT[kind], onchange: async () => {
    for (const file of [...upload.files]) {
      try {
        const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: file });
        const got = await r.json();
        if (!r.ok) throw new Error(got.detail || r.statusText);
        chosen.push({ file: got.id, url: `/api/uploads/${got.id}`, label: file.name.replace(/\.[^.]+$/, "").slice(0, 80) });
      } catch (e) { status.textContent = `${file.name}: ${e.message}`; }
    }
    upload.value = "";
    draw();
  } });
  const gallery = (await get("/api/gallery").catch(() => [])).filter((g) => g.kind === kind && g.collection && !g.checker);
  const names = [...new Set(gallery.map((g) => g.collection))];
  const from = el("select", { onchange: () => {
    for (const g of gallery.filter((x) => x.collection === from.value)) {
      const file = `job:${g.job}/${g.file}`;
      if (!chosen.some((c) => c.file === file)) chosen.push({ file, url: g.thumb || g.url, label: (g.title || g.label || g.file).slice(0, 80) });
    }
    from.value = "";
    draw();
  } }, el("option", { value: "" }, "Add everything in..."), names.map((n) => el("option", { value: n }, n)));
  form.append(el("div.tool-group", {}, el("label.field", {}, el("span.label", {}, "Upload"), upload),
    names.length ? el("label.field", {}, el("span.label", {}, "From a Gallery collection"), from) : null), list);
  return () => chosen.map(({ file, label }) => ({ file, label }));
}

// ---- a run -------------------------------------------------------------------------------

async function runPage(view, id) {
  const [first, tools] = await Promise.all([get(`/api/recipe-runs/${id}`), get("/api/tools")]);
  const nameOf = Object.fromEntries(tools.map((t) => [t.id, t.name]));
  const status = el("p.small", { role: "status" });
  const stopBtn = el("button.danger", { type: "button", onclick: () => act("stop", {}) }, "Stop");
  const removeBtn = el("button", { type: "button", onclick: async () => {
    if (!confirm("Remove this run from the list? Its files stay in the Gallery.")) return;
    try { await send("DELETE", `/api/recipe-runs/${id}`); location.hash = "#recipes"; } catch (e) { status.textContent = e.message; }
  } }, "Remove");
  view.append(pageHead(first.collection, `${first.recipe.name}, started ${new Date(first.created * 1000).toLocaleString()}.`,
    el("a.button", { href: `#gallery/${encodeURIComponent(first.collection)}` }, "In the Gallery"), stopBtn, removeBtn), status);
  const head = el("tr", {}, el("th", { scope: "col" }, ""), first.recipe.steps.map((s) => el("th", { scope: "col" }, s.name || nameOf[s.tool] || s.tool)));
  const body = el("tbody", {});
  view.append(el("div.recipe-scroll", {}, el("table.recipe-grid", {}, el("thead", {}, head), body)));
  const seen = new Map();   // "item/step" -> {sig, node}: an unchanged cell keeps its node (a playing sound, a picked file)
  const rows = first.items.map((item) => el("tr", {}, el("th", { scope: "row" }, item.label)));
  body.append(...rows);

  const draw = (run) => {
    stopBtn.hidden = run.status !== "running";
    removeBtn.hidden = run.status === "running";
    run.cells.forEach((row, i) => row.forEach((cell, n) => {
      const ended = cell.state === "waiting" && row.slice(0, n).some((c) => ["failed", "rejected"].includes(c.state));
      const shown = ended ? { ...cell, state: "ended" } : cell;
      const key = `${i}/${n}`, sig = JSON.stringify(shown), was = seen.get(key);
      if (was?.sig === sig) return;
      const node = el("td", {}, cellView(shown, (action, pick) => act("decide", { item: i, step: n, action, pick })));
      if (was) was.node.replaceWith(node); else rows[i].append(node);
      seen.set(key, { sig, node });
    }));
  };
  async function act(what, body_) {
    try { status.textContent = ""; draw(await send("POST", `/api/recipe-runs/${id}/${what}`, body_)); } catch (e) { status.textContent = e.message; }
  }
  draw(first);
  const poll = setInterval(async () => { try { draw(await get(`/api/recipe-runs/${id}`)); } catch { /* the next poll tries again */ } }, POLL_MS);
  return () => clearInterval(poll);
}

function preview(job, file) {
  const url = fileUrl(job, file);
  if (/\.(png|jpe?g|webp|gif|svg)$/i.test(file)) return el("a", { href: url, target: "_blank", rel: "noopener" }, el("img", { src: url, alt: file, loading: "lazy" }));
  if (/\.(wav|mp3|flac|ogg)$/i.test(file)) return el("audio", { controls: true, preload: "none", src: url });
  if (/\.(mp4|webm)$/i.test(file)) return el("video", { controls: true, preload: "metadata", src: url });
  return el("a", { href: url, download: file }, file);
}

function cellView(cell, act) {
  const [words, pill] = STATE[cell.state];
  const out = [el("div.recipe-state", {}, el("span.pill" + pill, {}, words), cell.job ? el("a.small", { href: `#jobs/${cell.job}` }, "Open the job") : null)];
  if (cell.error) out.push(el("p.small", {}, cell.error));
  if (cell.state === "approve") {
    let pick = cell.pick;
    const many = cell.files.length > 1;
    out.push(el("div.recipe-picks", {}, cell.files.map((f) => el("label.recipe-pick", {}, preview(cell.job, f),
      many ? el("span", {}, el("input", { type: "radio", name: cell.job, checked: f === pick, onchange: () => { pick = f; } }), " this one") : null))),
      el("div.row", {}, el("button.small.primary", { type: "button", onclick: () => act("approve", pick) }, "Approve"),
        el("button.small", { type: "button", onclick: () => act("again") }, "Another try"),
        el("button.small", { type: "button", onclick: () => act("reject") }, "Leave it out")));
  } else if (cell.state === "done") out.push(preview(cell.job, cell.pick));
  else if (cell.state === "failed" || cell.state === "rejected") out.push(el("button.small", { type: "button", onclick: () => act("again") }, "Try again"));
  return out;
}

// ---- building one ------------------------------------------------------------------------

function builder(view, from, tools) {
  view.append(pageHead(from ? (from.shipped ? `Copy of ${from.name}` : from.name) : "New recipe",
    "Pick the tools in order and where each takes its file from. A step's other settings come from the tool's defaults or from one of your earlier runs.",
    el("a.button", { href: "#recipes" }, "All recipes")));
  const byId = Object.fromEntries(tools.map((t) => [t.id, t]));
  const steps = structuredClone(from?.steps || [{ tool: "birefnet-cutout", takes: { image: "item" } }]);
  const name = el("input", { type: "text", maxlength: 80, value: from ? (from.shipped ? `${from.name} (mine)` : from.name) : "" });
  const about = el("textarea", { rows: 2, maxlength: 1000 }, from?.description || "");
  const list = el("ol.plain.recipe-build", {});
  const status = el("p.small", { role: "status" });
  let recent = [];
  get("/api/jobs").then((jobs) => { recent = jobs.filter((j) => j.kind === "tool" && j.status === "done"); draw(); }).catch(() => {});

  // Where a file input can come from, given the steps before it.
  const sources = (n, type) => [["", "nothing"], ["item", "the batch's own file"],
    ...(type === "image" ? [["person.picture", "the person's kept picture"]] : type === "audio" ? [["person.voice", "the person's voice"]] : []),
    ...steps.slice(0, n).map((s, i) => [`step.${i + 1}`, `what step ${i + 1} made (${s.name || byId[s.tool]?.name || s.tool})`])];

  function stepBox(step, n) {
    const tool = byId[step.tool];
    const spec = tool?.inputs || {};
    step.inputs ||= {}; step.takes ||= {};
    const pick = el("select", { "aria-label": `Tool of step ${n + 1}`, onchange: () => { steps[n] = { tool: pick.value, approve: step.approve }; draw(); } },
      tools.map((t) => el("option", { value: t.id, selected: t.id === step.tool }, t.name)));
    const files = Object.entries(spec).filter(([, s]) => MEDIA.includes(s.type) && !s.hidden).map(([key, s]) => {
      const options = sources(n, s.type);
      if (step.takes[key] && !options.some(([v]) => v === step.takes[key])) options.push([step.takes[key], step.takes[key]]);   // step.1:other.wav
      return el("label.field", {}, el("span.label", {}, `${s.label || key} from`), el("select", { onchange: (e) => {
        if (e.target.value) { step.takes[key] = e.target.value; delete step.inputs[key]; } else delete step.takes[key];
      } }, options.map(([v, l]) => el("option", { value: v, selected: v === (step.takes[key] || "") }, l))));
    });
    const texts = Object.entries(spec).filter(([key, s]) => s.type === "text" && !s.hidden && (s.required || key === "prompt" || step.inputs[key])).map(([key, s]) =>
      el("label.field", {}, el("span.label", {}, s.label || key), el("textarea", { rows: 2, maxlength: s.max_length, oninput: (e) => {
        if (e.target.value) step.inputs[key] = e.target.value; else delete step.inputs[key];
      } }, step.inputs[key] || ""), el("span.hint", {}, "{text} becomes the item's own line, {words} the person's description")));
    const past = recent.filter((j) => j.params.tool === step.tool).slice(0, 12);
    const said = Object.entries(step.inputs).filter(([k]) => spec[k] && spec[k].type !== "text").map(([k, v]) => `${spec[k].label || k}: ${v}`).join(", ");
    const settings = el("label.field", {}, el("span.label", {}, "Settings"), el("select", { onchange: (e) => {
      if (e.target.value === "keep") return;
      const job = past.find((j) => j.id === e.target.value);
      const words = Object.fromEntries(Object.entries(step.inputs).filter(([k]) => spec[k]?.type === "text"));
      step.inputs = { ...(job ? Object.fromEntries(Object.entries(job.params.inputs).filter(([k]) => spec[k] && !MEDIA.includes(spec[k].type))) : {}), ...words };
      draw();
    } }, el("option", { value: "keep" }, said ? "As they are" : "The tool's defaults"), said ? el("option", { value: "" }, "The tool's defaults") : null,
    past.map((j) => el("option", { value: j.id }, `as in ${j.params.label || j.id}`))), said ? el("span.hint", {}, said) : null);
    const ok = el("input", { type: "checkbox", checked: !!step.approve, onchange: () => { step.approve = ok.checked; } });
    return el("li.panel.panel-pad.stack", {}, el("div.row", {}, el("strong", {}, `Step ${n + 1}`), pick,
      el("button.small.ghost", { type: "button", disabled: steps.length < 2, onclick: () => { steps.splice(n, 1); draw(); } }, "Remove")),
    el("div.tool-group", {}, files, settings), texts, el("label.multi-choice", {}, ok, " I approve what it makes before the next step"));
  }
  const draw = () => list.replaceChildren(...steps.map(stepBox));
  draw();
  view.append(el("section.panel.panel-pad.stack", {}, el("label.field", {}, el("span.label", {}, "Name"), name),
    el("label.field", {}, el("span.label", {}, "What it is for"), about)), list,
  el("div.row", {}, el("button", { type: "button", onclick: () => {
    steps.push({ tool: steps.at(-1).tool, takes: {} }); draw();
  } }, "Add a step"), el("button.primary", { type: "button", onclick: async () => {
    try {
      const saved = await send("PUT", "/api/recipes", { recipe: { id: from && !from.shipped ? from.id : null, name: name.value, description: about.value, steps } });
      location.hash = `#recipes/${saved.id}`;
    } catch (e) { status.textContent = e.message; }
  } }, "Save")), status);
}
