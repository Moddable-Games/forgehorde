// Tools: a form for each tool, built from its tool.json inputs, so a new
// plug-in shows up here with no UI code.
import { el, get, link, pageHead, send, tabs } from "./api.js";
import { outputs } from "./jobs.js";

// Tool types (each tool.json's category), most tools first: the second row of the
// nav. #tools/<type> opens a type's first tool; #tools/<id> opens one tool.
export function types(tools) {
  const count = {};
  tools.forEach((t) => (count[t.category] = (count[t.category] || 0) + 1));
  return Object.keys(count).sort((a, b) => count[b] - count[a] || a.localeCompare(b));
}

export const typeLabel = (type) => type ? type[0].toUpperCase() + type.slice(1) : "Other";

export async function render(view, [arg]) {
  const [tools, recent] = await Promise.all([get("/api/tools"), get("/api/jobs").catch(() => [])]);
  const type = tools.find((t) => t.id === arg)?.category || (types(tools).includes(arg) ? arg : types(tools)[0]);
  const ofType = tools.filter((t) => t.category === type);
  const tool = ofType.find((t) => t.id === arg) || ofType[0];
  view.append(pageHead(type ? `${typeLabel(type)} tools` : "Tools", "Models wrapped as tools: fill in the form and run. Runs wait their turn on the one-at-a-time queue and stay on the Jobs page."));
  if (!tool) return view.append(el("p.empty", {}, "No tools installed. A tool is a folder in tools/ with a tool.json and a run.py (see Docs, Writing a tool)."));
  view.append(tabs(ofType.map((t) => [`#tools/${t.id}`, t.name]), `#tools/${tool.id}`));

  // "Run again" or "Use as reference" on the Gallery page leaves the inputs to start from.
  let pre = null;
  try { pre = JSON.parse(sessionStorage.getItem("forge-rerun") || "null"); } catch { /* ignore */ }
  if (pre?.tool === tool.id) sessionStorage.removeItem("forge-rerun"); else pre = null;
  const given = pre?.inputs || {};

  const fields = {};
  const form = el("div.tool-form", {});
  const pickers = {};   // image input name -> its click stage (for a points input)
  for (const [name, spec] of Object.entries(tool.inputs || {})) {
    let input;
    if (spec.type === "image" || spec.type === "audio" || spec.type === "video") {
      const field = imageInput(spec, (url) => pickers[name]?.show(url), given[name]);
      fields[name] = { spec, value: field.value };
      form.append(field.node);
      continue;
    }
    if (spec.type === "points") {
      const stage = pointsInput(spec);
      pickers[spec.image] = stage;
      fields[name] = { spec, value: stage.value };
      form.append(stage.node);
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
    fields[name] = { spec, value: () => (spec.type === "number" ? Number(input.value) : input.value) };
    form.append(el("label.field", {}, el("span.label", {}, spec.label || name), input,
      spec.help ? el("span.hint", {}, spec.help) : null));
  }
  // Optional grouping for the Gallery page: a collection (a trial, a batch) and
  // this run's label in it, so a collection can be compared prompt by model.
  const collection = el("input", { type: "text", maxlength: 80, placeholder: "for example Title screens", value: pre?.collection || "" });
  const label = el("input", { type: "text", maxlength: 80, placeholder: "for example rooftop", value: pre?.label || "" });
  form.append(el("div.tool-group", {},
    el("label.field", {}, el("span.label", {}, "Gallery collection"), collection),
    el("label.field", {}, el("span.label", {}, "Label in it"), label),
    el("span.hint", {}, "Optional. Runs in one collection can be compared prompt against model on the Gallery page.")));
  const result = el("div.tool-result", {});
  const run = el("button.primary", { onclick: async () => {
    const inputs = {};
    for (const [name, { value }] of Object.entries(fields)) {
      const v = value();
      if (v !== null && v !== undefined) inputs[name] = v;
    }
    run.disabled = true;
    result.replaceChildren(el("span.pill.warn", {}, "queued"));
    try {
      const job = await send("POST", `/api/tools/${tool.id}/run`,
        { inputs, collection: collection.value.trim() || null, label: label.value.trim() || null });
      follow(job.id, result, () => (run.disabled = false));
    } catch (e) {
      result.replaceChildren(el("p.error", {}, e.message));
      run.disabled = false;
    }
  } }, "Run");
  form.append(el("div.row", {}, run));

  view.append(el("div.tool-layout", {},
    el("section.panel.stack", {}, form, result),
    el("aside.panel.tool-about", {},
      el("h2", {}, tool.name), el("p", {}, tool.summary),
      el("dl", {},
        el("dt", {}, "Licence"), el("dd", {}, tool.licence || "not recorded"),
        tool.source ? [el("dt", {}, "Source"), el("dd", {}, tool.source.split(/,\s*/).map((src) =>
          el("div", {}, link(src, src.replace(/^https?:\/\//, "")))))] : null,
        el("dt", {}, "Runs in"), el("dd", {}, `the ${tool.runtime || "forge"} Python environment`),
        lastRun(recent, tool.id)))));
}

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
  const sound = spec.type === "audio", video = spec.type === "video";
  const what = sound ? "a sound" : video ? "a video" : "a picture";
  const status = el("span.hint", {}, preset ? `Using ${preset.startsWith("job:") ? `${what} from the gallery` : "an earlier upload"}. Pick a file to replace it.` : spec.help || "");
  const src = preset ? (preset.startsWith("job:") ? `/api/outputs/${preset.slice(4)}` : `/api/uploads/${preset}`) : null;
  const preview = sound ? el("audio.input-preview", { controls: true, preload: "none", hidden: !preset, src })
    : video ? el("video.input-preview", { controls: true, muted: true, loop: true, preload: "metadata", hidden: !preset, src })
    : el("img.input-preview", { alt: "", hidden: !preset, src });
  if (preset && !sound && !video) setTimeout(() => onImage(preview.src));
  const file = el("input", { type: "file", accept: video ? "video/mp4,video/webm,.mp4,.webm" : sound ? "audio/wav,audio/x-wav,audio/mpeg,audio/flac,audio/ogg,.wav,.mp3,.flac,.ogg"
    : "image/png,image/jpeg,image/webp,image/gif" });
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
      preview.src = url;
      preview.hidden = false;
      if (!sound && !video) onImage(url);
    } catch (e) {
      status.textContent = `Upload failed: ${e.message}`;
    }
  });
  return { node: el("label.field", {}, el("span.label", {}, spec.label || (sound ? "Sound" : video ? "Video" : "Image")), file, preview, status), value: () => id };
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
      img.src = url;
      stage.hidden = false;
      points.length = 0;
      img.onload = draw;
    },
  };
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
